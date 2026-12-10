"""The cockpit server: one process, standard library only.

The site lives at the repository root, because GitHub Pages serves it from
there. The same files run under this server and on a static host: the page
falls back to ``snapshot.json`` when the API is absent.

Routes
------
``GET /``              the 3D cockpit
``GET /api/state``     one pipeline step as JSON
``GET /api/stream``    server-sent events, about 8 per second
``GET /api/route?q=``  deterministic tool routing + measured latency
``GET /api/bench``     compression and decoder numbers, computed once
``GET /api/seal``      seal a sample with a consent record, report the envelope
``GET /api/session``   regenerate the synthetic source (stage, intent)
"""

from __future__ import annotations

import json
import mimetypes
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .compress import measure, synthetic_encoder_state
from .decode import evaluate
from .pipeline import Pipeline, rotate_session
from .secure import Consent, peek, seal

ROOT = Path(__file__).resolve().parent.parent


def _bench_payload() -> dict:
    state = synthetic_encoder_state()
    rows = [measure(state, mode=m).as_dict() for m in ("ternary", "sparse", "lossless")]
    return {
        "compression": rows,
        "params": sum(int(v.size) for v in state.values()),
        "decoders": [evaluate("sleep", per_class=20), evaluate("intent", per_class=20)],
        "note": "synthetic encoder-shaped weights; not Meta's checkpoint",
    }


class App:
    def __init__(self, channels: int = 16, device: str = "eeg", seed: int = 0) -> None:
        self.pipeline = Pipeline(channels=channels, device=device, seed=seed)
        self._bench: dict | None = None
        self._lock = threading.Lock()

    def bench(self) -> dict:
        with self._lock:
            if self._bench is None:
                self._bench = _bench_payload()
            return self._bench


class Handler(BaseHTTPRequestHandler):
    app: App
    server_version = "mindmesh/0.1"

    def log_message(self, fmt: str, *args) -> None:  # quiet by default
        if os.environ.get("MINDMESH_LOG"):
            super().log_message(fmt, *args)

    # -- helpers -----------------------------------------------------------

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _static(self, path: str) -> None:
        rel = path.lstrip("/") or "index.html"
        target = (ROOT / rel).resolve()
        try:
            target.relative_to(ROOT.resolve())
        except ValueError:
            self.send_error(403)
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.exists():
            self.send_error(404)
            return
        ctype, _ = mimetypes.guess_type(str(target))
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # -- routes ------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        parsed = urlparse(self.path)
        path, query = parsed.path, parse_qs(parsed.query)

        if path.startswith("/api/"):
            return self._api(path, query)
        return self._static(path)

    def _api(self, path: str, query: dict) -> None:
        if path == "/api/health":
            return self._json({"ok": True, "encoder": "hash-stand-in"})

        if path == "/api/state":
            return self._json(self.app.pipeline.step())

        if path == "/api/route":
            q = (query.get("q") or [""])[0]
            if not q.strip():
                return self._json({"error": "missing q"}, 400)
            return self._json(self.app.pipeline.route(q))

        if path == "/api/bench":
            return self._json(self.app.bench())

        if path == "/api/session":
            stage = (query.get("stage") or [None])[0]
            intent = (query.get("intent") or [None])[0]
            rotate_session(self.app.pipeline, stage=stage, intent=intent)
            return self._json(
                {
                    "ok": True,
                    "stage": self.app.pipeline.session.stage,
                    "intent": self.app.pipeline.session.intent,
                }
            )

        if path == "/api/seal":
            subject = (query.get("subject") or ["demo-volunteer"])[0]
            purpose = (query.get("purpose") or ["research"])[0]
            consent = Consent(subject=subject, purpose=purpose)
            body = json.dumps({"demo": True, "channels": self.app.pipeline.channels}).encode()
            key = os.urandom(16).hex()
            blob = seal(body, consent, key)
            header = peek(blob)
            return self._json(
                {
                    "consent_digest": header["consent_digest"],
                    "subject": header["consent"]["subject"],
                    "purpose": header["consent"]["purpose"],
                    "payload_bytes": len(body),
                    "sealed_bytes": len(blob),
                    "overhead": round(len(blob) / len(body), 2),
                    "key": "discarded after the response",
                }
            )

        if path == "/api/stream":
            return self._stream()

        return self._json({"error": "not found"}, 404)

    def _stream(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        try:
            for event in self.app.pipeline.stream(steps=3600, delay=0.12):
                chunk = f"data: {json.dumps(event, separators=(',', ':'))}\n\n"
                self.wfile.write(chunk.encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:  # pragma: no cover - defensive
            try:
                self.wfile.write(f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n".encode())
                self.wfile.flush()
            except Exception:
                pass


def serve(host: str = "127.0.0.1", port: int = 8080, channels: int = 16, device: str = "eeg") -> None:
    app = App(channels=channels, device=device)
    handler = type("BoundHandler", (Handler,), {"app": app})
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.daemon_threads = True
    print(f"mindmesh cockpit: http://{host}:{port}  ({channels} channels, {device})")
    print("encoder: hash stand-in; install mindmesh[ubm] for Meta's Universal Brain Model")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()
        time.sleep(0.05)

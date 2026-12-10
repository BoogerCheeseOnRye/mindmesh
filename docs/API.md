[project](../README.md) · [cockpit](../index.html) · [paper](../paper/arxiv.html) · [documents](index.html)

# API

Seven HTTP routes, standard library only, no authentication. The cockpit reads
them; the tests call them; a script can call them the same way. This page is a
reference, not a claim of a stable public interface: the version is 0.1.

Start the server:

```bash
python -m mindmesh demo --host 127.0.0.1 --port 8080
```

Static files are served from the repository root, so `GET /` returns the cockpit.

## Routes

| route | returns | notes |
|---|---|---|
| `GET /api/health` | `{"ok": true, "encoder": "hash-stand-in"}` | the cockpit uses this to decide live or replay |
| `GET /api/state` | one pipeline event | one step, for a poller or a test |
| `GET /api/stream` | `text/event-stream` | about 8 events a second, one `data:` line each |
| `GET /api/route?q=` | routing result | `q` is required; empty `q` returns 400 |
| `GET /api/bench` | compression and decoder numbers | computed once per process, then cached |
| `GET /api/seal?subject=&purpose=` | envelope sizes and the consent digest | the key is random and discarded |
| `GET /api/session?stage=&intent=` | `{"ok": true, "stage": ..., "intent": ...}` | regenerates the synthetic source |

`stage` is one of `wake`, `light`, `deep`, `rem`. `intent` is one of `rest`,
`left`, `right`.

## The event dictionary

`GET /api/state` and every stream event carry the same fields. The cockpit reads
nothing else, so this dictionary is the contract between the Python and the
browser.

| field | type | meaning |
|---|---|---|
| `t` | float | unix time of the step |
| `device` | string | `eeg`, `meg`, `ieeg`, `fnirs` or `fmri` |
| `fs` | int | sample rate for that device |
| `channels` | int | electrode count, 16 by default |
| `positions` | `[channels][3]` | unit-sphere electrode positions |
| `edges` | `[n][2]` | graph edges as channel index pairs |
| `amplitude` | `[channels]` | mean absolute amplitude of the window |
| `filled` | `[channels]` | the geometry probe's reconstruction |
| `wedge` | `[k]` | channel indices held out of the fit |
| `residual` | float | RMS error between `filled` and `amplitude` |
| `sleep` | object | `{"label", "confidence", "proba"}` |
| `intent` | object | `{"label", "confidence", "proba"}` |
| `action` | string | `hold`, `strafe_left` or `strafe_right` |
| `tokens` | object | `{"patches": [{"mean","std","peak"}], "count"}` |
| `latency_ms` | float | time to build the step, measured |
| `encoder` | string | `hash-stand-in` or the real checkpoint name |

The action follows a gate: any intent confidence below `0.5` becomes `hold`.
That is deliberate. A control loop must fail to a safe action, and the log says
why.

## Routing result

```json
{
  "query": "what sleep stage is this",
  "selected": [{"tool": "decode_sleep", "score": 0.83}],
  "confidence": 0.83,
  "margin": 0.72,
  "latency_micros": 1949.1,
  "catalog_size": 10
}
```

Same text, same tools, same order, every time. No network, no model, no key.

## The tool catalogue

The tool surface is data. `mindmesh/catalogue.json` holds every tool and the ten
authored queries that the bench scores:

```json
{
  "name": "bci-surface",
  "version": 1,
  "tools": [
    {
      "name": "decode_sleep",
      "description": "Classify the current sleep stage: wake, light, deep or rem.",
      "triggers": ["sleep", "stage", "hypnogram"],
      "boost": "\\b(sleep|stage|hypnogram|rem)\\b",
      "boost_weight": 0.25,
      "runs_on": "cpu"
    }
  ],
  "demo_queries": [
    { "query": "what sleep stage is this", "expects": "decode_sleep" }
  ]
}
```

| field | required | meaning |
|---|---|---|
| `name` | yes | unique in the file; the identifier a result returns |
| `description` | yes | one sentence, embedded with the triggers to form the document |
| `triggers` | no | extra words that pull the document toward a request |
| `boost` | no | regex; each hit adds `boost_weight` up to two hits |
| `boost_weight` | no | default `0.25` |
| `runs_on` | no | default `cpu`; a label for a client, not a scheduler |
| `demo_queries` | no | `{query, expects}`, where `expects` must name a tool in the file |

The loader checks all of that and raises `ValueError` on a duplicate name, an
empty description, a regex that does not compile, or a query that expects a
missing tool. A bad catalogue fails at import, not at the first request.

To route over your own surface, keep the file and change nothing else:

```bash
python -m mindmesh route "check the electrode impedance" --catalogue my-tools.json
```

```python
from mindmesh import NeuroRouter

router = NeuroRouter.from_catalogue("my-tools.json")
router.route("check the electrode impedance").as_dict()
```

## Static host

On GitHub Pages there is no Python process, so `api/*` returns 404 and the page
loads `snapshot.json` instead: four recorded stages, the same bench rows, ten
recorded routing answers and one sealed record. The status dot turns amber and
says `recorded replay`. Everything else on the page works.

## Not claimed

- No authentication, no TLS, no rate limit. Bind to `127.0.0.1` unless you are
  on a network you control.
- No schema versioning. The version is 0.1 and the fields may change.
- No backpressure on the stream. A slow client is simply disconnected.

Author: BoogerCheeseOnRye, ORCID
[0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).

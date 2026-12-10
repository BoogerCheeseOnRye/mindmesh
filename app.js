// MindMesh cockpit. Live SSE when the Python server runs, recorded replay on
// a static host (GitHub Pages). One 3D sensor field, no build step.
const $ = (id) => document.getElementById(id);
const fmt = (v, d = 2) => (v === undefined || v === null ? "--" : Number(v).toFixed(d));

const state = {
  history: [],
  maxHist: 320,
  wedge: new Set(),
  lastPositions: null,
  live: false,
  snap: null,
  run: "deep",
  replayTimer: null,
};

// ---- three.js: local vendor first, CDN second -----------------------------
let THREE = null;
for (const url of ["./vendor/three.module.js", "https://unpkg.com/three@0.160.0/build/three.module.js"]) {
  try {
    THREE = await import(url);
    break;
  } catch (err) {
    THREE = null;
  }
}
if (!THREE) {
  $("scene").innerHTML =
    '<div class="fallback">3D engine not loaded.<br />Run: bash scripts/fetch_vendor.sh</div>';
}

const scene3 = (() => {
  if (!THREE) return null;
  const host = $("scene");
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(host.clientWidth, host.clientHeight || 320);
  host.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, (host.clientWidth || 1) / (host.clientHeight || 320), 0.1, 20);
  camera.position.set(0, 0.35, 3.1);

  const group = new THREE.Group();
  scene.add(group);

  const head = new THREE.Mesh(
    new THREE.SphereGeometry(1, 36, 26),
    new THREE.MeshBasicMaterial({ color: 0x8fa3ad, wireframe: true, transparent: true, opacity: 0.09 })
  );
  group.add(head);

  const equator = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(
      Array.from({ length: 96 }, (_, i) => {
        const a = (i / 96) * Math.PI * 2;
        return new THREE.Vector3(Math.cos(a) * 1.001, 0, Math.sin(a) * 1.001);
      })
    ),
    new THREE.LineBasicMaterial({ color: 0x38e0c0, transparent: true, opacity: 0.14 })
  );
  equator.rotation.x = Math.PI / 2;
  group.add(equator);

  const nodes = new THREE.Group();
  group.add(nodes);
  let edgeLines = null;
  let meshes = [];

  // pointer drag: no vendored controls needed
  let drag = false;
  let px = 0;
  let py = 0;
  let rotY = -0.35;
  let rotX = 0.18;
  host.addEventListener("pointerdown", (e) => { drag = true; px = e.clientX; py = e.clientY; });
  window.addEventListener("pointerup", () => { drag = false; });
  window.addEventListener("pointermove", (e) => {
    if (!drag) return;
    rotY += (e.clientX - px) * 0.006;
    rotX = Math.max(-0.9, Math.min(0.9, rotX + (e.clientY - py) * 0.005));
    px = e.clientX;
    py = e.clientY;
  });

  function resize() {
    const w = host.clientWidth || 1;
    const h = host.clientHeight || 320;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  window.addEventListener("resize", resize);
  setTimeout(resize, 60);

  function toVec(p) {
    const n = Math.hypot(p[0], p[1], p[2]) || 1;
    return new THREE.Vector3((p[0] / n) * 1.06, (p[2] / n) * 1.06, -(p[1] / n) * 1.06);
  }

  function build(event) {
    nodes.clear();
    meshes = [];
    const geo = new THREE.SphereGeometry(0.042, 12, 12);
    event.positions.forEach((p, i) => {
      const wedge = state.wedge.has(i);
      const mat = new THREE.MeshBasicMaterial({ color: wedge ? 0xffb85c : 0x38e0c0 });
      const m = new THREE.Mesh(geo, mat);
      m.position.copy(toVec(p));
      m.userData.base = m.position.clone();
      m.userData.wedge = wedge;
      nodes.add(m);
      meshes.push(m);
    });

    const pts = [];
    for (const [a, b] of event.edges) {
      pts.push(toVec(event.positions[a]), toVec(event.positions[b]));
    }
    if (edgeLines) {
      group.remove(edgeLines);
      edgeLines.geometry.dispose();
      edgeLines.material.dispose();
    }
    edgeLines = new THREE.LineSegments(
      new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineBasicMaterial({ color: 0x5c7cff, transparent: true, opacity: 0.35 })
    );
    group.add(edgeLines);
  }

  function update(event) {
    if (!meshes.length) build(event);
    const max = Math.max(...event.amplitude, 1e-6);
    event.amplitude.forEach((v, i) => {
      const m = meshes[i];
      if (!m) return;
      const t = Math.min(1, v / max);
      m.scale.setScalar(0.75 + t * 1.9);
      if (m.userData.wedge) {
        m.material.color.setRGB(1, 0.72 + 0.1 * t, 0.36);
      } else {
        m.material.color.setRGB(0.22 + 0.5 * t, 0.88, 0.78 - 0.3 * t);
      }
      const dir = m.userData.base.clone().normalize();
      m.position.copy(dir.multiplyScalar(1.06 + t * 0.05));
    });
    if (still) renderer.render(scene, camera);
  }

  // A reader who asks the system for less motion gets a still picture that
  // redraws when new numbers arrive, not a spinning one.
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function loop() {
    if (!still) requestAnimationFrame(loop);
    if (!still) {
      group.rotation.y += (rotY - group.rotation.y) * 0.08;
      group.rotation.x += (rotX - group.rotation.x) * 0.08;
      if (!drag) rotY += 0.0016;
    }
    renderer.render(scene, camera);
  }
  loop();
  return { update, still };
})();

// ---- 2D strip -------------------------------------------------------------
const strip = (() => {
  const canvas = $("strip");
  const ctx = canvas.getContext("2d");
  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = (canvas.clientWidth || 600) * dpr;
    canvas.height = 88 * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  window.addEventListener("resize", resize);
  resize();

  function draw() {
    const w = canvas.clientWidth || 600;
    const h = 88;
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(255,255,255,0.05)";
    ctx.lineWidth = 1;
    for (let i = 1; i < 4; i += 1) {
      ctx.beginPath();
      ctx.moveTo(0, (h / 4) * i);
      ctx.lineTo(w, (h / 4) * i);
      ctx.stroke();
    }
    if (state.history.length < 2) return;
    const series = (key, colour, dash) => {
      const vals = state.history.map((e) => e[key]);
      const max = Math.max(...vals, 1e-6);
      const min = Math.min(...vals, 0);
      ctx.beginPath();
      vals.forEach((v, i) => {
        const x = (i / Math.max(vals.length - 1, 1)) * w;
        const y = h - 8 - ((v - min) / (max - min || 1)) * (h - 16);
        i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      });
      ctx.strokeStyle = colour;
      ctx.lineWidth = 1.6;
      ctx.setLineDash(dash);
      ctx.stroke();
      ctx.setLineDash([]);
    };
    series("mean", "#38e0c0", []);
    series("wedgeMean", "#ffb85c", [5, 4]);
  }
  return { resize, draw };
})();

// ---- panels ---------------------------------------------------------------
function bars(el, entries, top) {
  el.innerHTML = "";
  const max = Math.max(...entries.map((e) => e[1]), 1e-6);
  for (const [name, value] of entries) {
    const row = document.createElement("div");
    row.className = "brow" + (top && name === top ? " top" : "");
    row.innerHTML = `<span class="name">${name}</span>
      <span class="track"><span class="fill"></span></span>
      <span class="val">${fmt(value, 2)}</span>`;
    el.appendChild(row);
    requestAnimationFrame(() => {
      row.querySelector(".fill").style.width = `${Math.max(1, (value / max) * 100)}%`;
    });
  }
}

function onEvent(event) {
  if (!event.positions && state.snap) {
    event.positions = state.snap.layout.positions;
    event.edges = state.snap.layout.edges;
  }
  if (!event.positions) return;
  const wedge = new Set(event.wedge);
  const wedgeChanged = wedge.size !== state.wedge.size || [...wedge].some((i) => !state.wedge.has(i));
  state.wedge = wedge;
  if (scene3 && (wedgeChanged || !state.lastPositions)) {
    state.lastPositions = event.positions;
  }
  if (scene3) scene3.update(event);

  $("latency").textContent = `${fmt(event.latency_ms, 2)} ms`;
  $("residual").textContent = `residual ${fmt(event.residual, 4)}`;
  $("intentLabel").textContent = event.intent.label;
  $("intentConf").textContent = `${fmt(event.intent.confidence * 100, 1)}% conf`;
  $("action").textContent = `-> ${event.action}`;
  $("sleepLabel").textContent = `${event.sleep.label} ${fmt(event.sleep.confidence * 100, 0)}%`;
  $("deviceLabel").textContent = `${event.device} · ${event.fs} Hz · ${event.channels} ch`;

  const intentEntries = Object.entries(event.intent.proba).sort((a, b) => b[1] - a[1]);
  const sleepEntries = Object.entries(event.sleep.proba).sort((a, b) => b[1] - a[1]);
  bars($("intentBars"), intentEntries, event.intent.label);
  bars($("sleepBars"), sleepEntries, event.sleep.label);

  const mean = event.amplitude.reduce((a, b) => a + b, 0) / event.amplitude.length;
  const wedgeMean = event.wedge.length
    ? event.wedge.reduce((a, i) => a + event.amplitude[i], 0) / event.wedge.length
    : mean;
  state.history.push({ mean, wedgeMean });
  if (state.history.length > state.maxHist) state.history.shift();
  strip.draw();

  const now = new Date();
  $("clock").textContent = now.toLocaleTimeString("en-GB", { hour12: false });
}

function setFooterNote() {
  const enc = state.snap && state.snap.meta ? state.snap.meta.encoder : "hash-stand-in";
  const mode = state.live ? "live stream" : "recorded replay";
  $("footerNote").innerHTML =
    `encoder: ${enc} · synthetic signals · ${mode} · ` +
    `<a href="./docs/index.html">docs</a> · ` +
    `<a href="https://github.com/BoogerCheeseOnRye/mindmesh#quick-start">run it locally</a>`;
}

// ---- live stream ----------------------------------------------------------
function connect() {
  const dot = $("dot");
  const text = $("statusText");
  const source = new EventSource("api/stream");
  source.onopen = () => { dot.className = "dot live"; text.textContent = "live"; };
  source.onmessage = (msg) => {
    try { onEvent(JSON.parse(msg.data)); } catch (err) { console.error(err); }
  };
  source.onerror = () => {
    dot.className = "dot down";
    text.textContent = "reconnecting";
  };
}

// ---- recorded replay (static host) ---------------------------------------
function startReplay() {
  if (state.replayTimer) clearInterval(state.replayTimer);
  const events = state.snap.runs[state.run] || [];
  let i = 0;
  state.history = [];
  const tick = () => {
    const raw = events[i % events.length];
    i += 1;
    if (!raw) return;
    onEvent({
      ...raw,
      device: state.snap.meta.device,
      fs: state.snap.meta.fs,
      channels: state.snap.meta.channels,
      positions: state.snap.layout.positions,
      edges: state.snap.layout.edges,
    });
  };
  tick();
  state.replayTimer = setInterval(tick, 220);
  $("dot").className = "dot replay";
  $("statusText").textContent = "recorded replay";
}

async function loadRecording() {
  try {
    const res = await fetch("./snapshot.json", { cache: "no-store" });
    if (!res.ok) throw new Error(`recording ${res.status}`);
    state.snap = await res.json();
  } catch (err) {
    $("scene").insertAdjacentHTML(
      "afterbegin",
      '<div class="fallback">No live server and no recording file.<br />Run: python -m mindmesh demo</div>'
    );
    $("statusText").textContent = "offline";
    $("dot").className = "dot down";
    return null;
  }
  setFooterNote();
  startReplay();
  renderBench(state.snap.bench);
  renderSeal(state.snap.seal);
  route($("routeInput").value || $("routeInput").placeholder);
  return state.snap;
}

// ---- routing --------------------------------------------------------------
function renderRoutes(rows, label) {
  const list = $("routes");
  list.innerHTML = "";
  const top = Math.max(...rows.map((s) => s.score), 1e-6);
  for (const row of rows) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="rname">${row.tool}</span>
      <span class="rscore">${fmt(row.score, 3)}</span>
      <span class="rtrack"><span class="rfill" style="width:${Math.max(2, (row.score / top) * 100)}%"></span></span>`;
    list.appendChild(li);
  }
  if (label) {
    $("routeLatency").textContent = label;
  }
}

function staticRoute(query) {
  const norm = (s) => s.toLowerCase().replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();
  const key = norm(query);
  const routes = state.snap.routes;
  if (routes[key]) return { data: routes[key], label: "recorded answer" };
  const words = new Set(key.split(" ").filter(Boolean));
  let best = null;
  let bestScore = 0;
  for (const [q, data] of Object.entries(routes)) {
    const other = new Set(norm(q).split(" "));
    let shared = 0;
    for (const w of words) if (other.has(w)) shared += 1;
    const score = shared / Math.max(words.size + other.size - shared, 1);
    if (score > bestScore) { bestScore = score; best = data; }
  }
  if (!best || bestScore < 0.15) return null;
  return { data: best, label: `closest recorded question (${Math.round(bestScore * 100)}% words)` };
}

async function route(query) {
  if (!query.trim()) return;
  if (!state.live) {
    if (!state.snap) return;
    const hit = staticRoute(query);
    if (!hit) {
      $("routes").innerHTML =
        '<li><span class="rname">no recorded answer</span><span class="rscore">local only</span></li>';
      $("routeLatency").textContent = "run python -m mindmesh demo to route your own text";
      return;
    }
    renderRoutes(hit.data.selected, hit.label);
    return;
  }
  const started = performance.now();
  const res = await fetch(`api/route?q=${encodeURIComponent(query)}`);
  const data = await res.json();
  renderRoutes(data.selected, `${fmt(performance.now() - started, 1)} ms round trip`);
}

// ---- seal and bench -------------------------------------------------------
function renderSeal(data) {
  $("sealText").innerHTML =
    `consent <strong>${data.consent_digest}</strong><br>` +
    `${data.payload_bytes} B -> ${data.sealed_bytes} B (${fmt(data.overhead, 2)}x)<br>` +
    `alg chacha20-poly1305 · key ${data.key}`;
}

function renderBench(data) {
  const rows = data.compression;
  const maxRatio = Math.max(...rows.map((r) => r.ratio), 1);
  $("compBars").innerHTML = "";
  for (const row of rows) {
    const div = document.createElement("div");
    div.className = "brow";
    div.innerHTML = `<span class="name">${row.mode}</span>
      <span class="track"><span class="fill" style="width:${(row.ratio / maxRatio) * 100}%"></span></span>
      <span class="val">${fmt(row.ratio, 1)}x</span>`;
    $("compBars").appendChild(div);
  }
  const row = document.createElement("div");
  row.className = "brow";
  row.innerHTML = `<span class="name">cosine</span><span class="track"></span>
    <span class="val">${fmt(rows[0].cosine, 3)}</span>`;
  $("compBars").appendChild(row);
}

async function loadBench() {
  if (!state.live) return;
  try {
    renderBench(await (await fetch("api/bench")).json());
  } catch (err) {
    $("compBars").textContent = "bench unavailable";
  }
}

// ---- controls -------------------------------------------------------------
$("routeForm").addEventListener("submit", (e) => {
  e.preventDefault();
  route($("routeInput").value || $("routeInput").placeholder);
});

$("stages").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-stage]");
  if (!btn) return;
  for (const b of $("stages").querySelectorAll(".chip")) b.classList.toggle("on", b === btn);
  state.run = btn.dataset.stage;
  state.history = [];
  if (!state.live) {
    startReplay();
    return;
  }
  await fetch(`api/session?stage=${btn.dataset.stage}`);
});

$("sealBtn").addEventListener("click", async () => {
  if (!state.live) {
    if (state.snap) renderSeal(state.snap.seal);
    return;
  }
  const res = await fetch("api/seal?subject=demo-volunteer&purpose=research");
  renderSeal(await res.json());
});

// ---- boot -----------------------------------------------------------------
(async () => {
  $("compBars").innerHTML = '<p class="body">loading weights...</p>';
  let live = false;
  try {
    const res = await fetch("api/health", { cache: "no-store" });
    live = res.ok;
  } catch (err) {
    live = false;
  }
  state.live = live;
  if (live) {
    connect();
    loadBench();
    route($("routeInput").value || $("routeInput").placeholder);
    fetch("api/health")
      .then((r) => r.json())
      .then((data) => {
        state.snap = { meta: { encoder: data.encoder } };
        setFooterNote();
      })
      .catch(() => {});
    setFooterNote();
  } else {
    await loadRecording();
  }
})();

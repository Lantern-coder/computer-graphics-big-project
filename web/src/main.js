import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";

const el = {
  status: document.getElementById("status"),
  messages: document.getElementById("messages"),
  examples: document.getElementById("examples"),
  form: document.getElementById("composer"),
  prompt: document.getElementById("prompt"),
  optimize: document.getElementById("optimize"),
  send: document.getElementById("send"),
  canvas: document.getElementById("canvas"),
  modelbar: document.getElementById("modelbar"),
  overlay: document.getElementById("overlay"),
  metrics: document.getElementById("metrics"),
  panel: document.getElementById("panel"),
  tabs: document.getElementById("tabs"),
};

/* ---------------- three.js ---------------- */
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0d1016);

const camera = new THREE.PerspectiveCamera(45, 1, 1, 20000);
camera.position.set(1600, 1200, 1600);

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
el.canvas.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.target.set(0, 300, 0);

scene.add(new THREE.AmbientLight(0xffffff, 0.75));
const sun = new THREE.DirectionalLight(0xffffff, 1.4);
sun.position.set(1200, 2000, 900);
scene.add(sun);
const fill = new THREE.DirectionalLight(0x9fb6ff, 0.5);
fill.position.set(-1200, 800, -900);
scene.add(fill);

const grid = new THREE.GridHelper(4000, 20, 0x2b3446, 0x1d2430);
scene.add(grid);

let currentMesh = null;
let currentRunId = null;
let optimizedUrl = null;
let showingOptimized = false;
let lastReport = null;

function resize() {
  const w = el.canvas.clientWidth || 800;
  const h = el.canvas.clientHeight || 600;
  renderer.setSize(w, h, true);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
window.addEventListener("resize", resize);
if (window.ResizeObserver) {
  new ResizeObserver(() => resize()).observe(el.canvas);
}

function tick() {
  requestAnimationFrame(tick);
  controls.update();
  renderer.render(scene, camera);
}

function frameObject(object) {
  const box = new THREE.Box3().setFromObject(object);
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const radius = Math.max(size.length() * 0.5 * 1.06, 1);
  const halfFovV = THREE.MathUtils.degToRad(camera.fov) / 2;
  const halfFovH = Math.atan(Math.tan(halfFovV) * camera.aspect);
  const dist = (radius / Math.sin(Math.min(halfFovV, halfFovH))) * 1.08;
  const dir = new THREE.Vector3(1, 0.82, 1).normalize();
  controls.target.copy(center);
  camera.position.copy(center).add(dir.multiplyScalar(dist));
  camera.near = Math.max(dist - radius * 2, radius / 1000);
  camera.far = dist + radius * 6;
  camera.updateProjectionMatrix();
  controls.update();
}

function loadStl(url, color = 0xd9c39a) {
  return new Promise((resolve, reject) => {
    new STLLoader().load(
      url,
      (geometry) => {
        if (currentMesh) {
          scene.remove(currentMesh);
          currentMesh.geometry.dispose();
          currentMesh.material.dispose();
        }
        geometry.computeVertexNormals();
        const material = new THREE.MeshStandardMaterial({
          color,
          metalness: 0.05,
          roughness: 0.62,
          flatShading: false,
        });
        currentMesh = new THREE.Mesh(geometry, material);
        // STL 单位是 mm，three 里直接按 mm 建场景
        currentMesh.position.y -= 0;
        scene.add(currentMesh);
        frameObject(currentMesh);
        resolve(true);
      },
      undefined,
      reject,
    );
  });
}

/* ---------------- 对话与调用 ---------------- */
function bubble(text, cls = "bot") {
  const div = document.createElement("div");
  div.className = `msg ${cls}`;
  div.innerHTML = text;
  el.messages.appendChild(div);
  el.messages.scrollTop = el.messages.scrollHeight;
  return div;
}

function step(text) {
  return bubble(text, "step");
}

async function callHealth() {
  try {
    const r = await fetch("/api/health");
    const d = await r.json();
    el.status.textContent = `LLM: ${d.llm}${d.llm_model ? " / " + d.llm_model : ""}　几何: ${d.geometry}`;
  } catch {
    el.status.textContent = "后端未启动（先运行 python -m structgen serve）";
  }
}

async function callExamples() {
  try {
    const r = await fetch("/api/examples");
    const d = await r.json();
    d.items.forEach((text) => {
      const b = document.createElement("button");
      b.textContent = text.slice(0, 14) + "…";
      b.title = text;
      b.onclick = () => {
        el.prompt.value = text;
      };
      el.examples.appendChild(b);
    });
  } catch {
    /* 后端没起就不显示示例 */
  }
}

const fmt = (v, digits = 2) => (typeof v === "number" ? v.toFixed(digits) : "—");

function renderMetrics(report) {
  const a = report.analysis || {};
  const o = report.optimize || {};
  const pass = a.passes;
  el.metrics.innerHTML = `
    <div>挠度 <b>${fmt(a.max_deflection_mm, 3)}</b> mm</div>
    <div>应力 <b>${fmt(a.max_stress_mpa, 2)}</b> MPa</div>
    <div>安全系数 <b class="${pass ? "good" : "warn"}">${fmt(a.safety_factor, 1)}</b> / 目标 ${fmt(a.target_safety, 1)}</div>
    <div>质量 <b>${fmt((o.mass_total_before_g || 0) / 1000, 2)}</b> → <b>${fmt((o.mass_total_after_g || 0) / 1000, 2)}</b> kg</div>
    <div>减重 <b class="${o.passes_mass ? "good" : "warn"}">${fmt(o.mass_reduction_pct, 1)}%</b>　挠度 <b class="${o.passes_deflection ? "good" : "warn"}">${o.deflection_change_pct >= 0 ? "+" : ""}${fmt(o.deflection_change_pct, 1)}%</b></div>
  `;
}

function renderModelBar() {
  if (!optimizedUrl) {
    el.modelbar.classList.add("hidden");
    el.modelbar.innerHTML = "";
    return;
  }
  el.modelbar.classList.remove("hidden");
  el.modelbar.innerHTML = `
    <span class="muted">优化件已生成（面板 2.5D 挤出）：</span>
    <button data-model="before" class="${showingOptimized ? "" : "active"}">原模型</button>
    <button data-model="after" class="${showingOptimized ? "active" : ""}">优化件（面板）</button>
  `;
}

el.modelbar.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-model]");
  if (!btn || !currentRunId) return;
  const which = btn.dataset.model;
  showingOptimized = which === "after";
  switchView("model");
  if (showingOptimized && optimizedUrl) {
    await loadStl(optimizedUrl, 0x86b7ff);
  } else {
    await loadStl(`/runs/${currentRunId}/model.stl`);
  }
  renderModelBar();
});

function renderPanel(data) {  const rep = data.report || {};
  const params = data.params || {};
  const check = rep.check || {};
  const ana = rep.analysis || {};
  const opt = rep.optimize || {};
  const kv = (label, value) => `<div class="kv"><span>${label}</span><span>${value}</span></div>`;
  const checks = (check.checks || [])
    .map(
      (c) =>
        `<div class="kv"><span>${c.name}</span><span class="badge ${c.ok ? "ok" : "bad"}">${c.ok ? "通过" : "失败"}</span></div>`,
    )
    .join("");

  el.panel.innerHTML = `
    <h4>解析出的参数</h4>
    <p>${(data.params_human || "").replace(/\n/g, "<br>")}</p>
    <pre>${JSON.stringify(params, null, 2)}</pre>
    <h4>校验结果</h4>
    ${checks || '<p class="muted">无</p>'}
    <h4>力学结论</h4>
    ${kv("最大挠度", fmt(ana.max_deflection_mm, 3) + " mm")}
    ${kv("允许挠度", fmt(ana.allowable_deflection_mm, 2) + " mm")}
    ${kv("最大应力", fmt(ana.max_stress_mpa, 2) + " MPa")}
    ${kv("最危险构件", ana.limiting_component || "—")}
    <h4>优化</h4>
    ${kv("体积分数", fmt(opt.volume_fraction_actual, 2))}
    ${kv("减重", fmt(opt.mass_reduction_pct, 1) + " %")}
    ${kv("挠度变化", fmt(opt.deflection_change_pct, 1) + " %")}
    <p class="muted">${opt.note || ""}</p>
    <h4>生成的代码（前 60 行）</h4>
    <pre id="codebox">加载中…</pre>
  `;
}

async function loadCode(runId) {
  try {
    const r = await fetch(`/runs/${runId}/model_code.py`);
    const text = await r.text();
    const box = el.panel.querySelector("#codebox");
    if (box) box.textContent = text.split("\n").slice(0, 60).join("\n");
  } catch {
    /* ignore */
  }
}

function switchView(view) {
  const isModel = view === "model";
  el.canvas.classList.toggle("hidden", !isModel);
  el.overlay.classList.toggle("hidden", isModel);
  [...el.tabs.children].forEach((b) => b.classList.toggle("active", b.dataset.view === view));
}

function showTab(view, runId) {
  switchView(view);
  if (!runId) return;
  if (view === "stress") {
    el.overlay.innerHTML = `<img src="/runs/${runId}/stress.png" alt="挠度云图" />`;
  } else if (view === "density") {
    el.overlay.innerHTML = `<img src="/runs/${runId}/optimize/density.png" alt="材料分布" />`;
  }
}

el.tabs.addEventListener("click", (e) => {
  const btn = e.target.closest("button");
  if (!btn) return;
  showTab(btn.dataset.view, el.panel.dataset.runId);
});

el.form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const prompt = el.prompt.value.trim();
  if (!prompt) return;
  bubble(prompt, "user");
  el.send.disabled = true;
  optimizedUrl = null;
  showingOptimized = false;
  renderModelBar();
  const pending = step("解析 → 建模 → 校验 → 力学 → 优化 …");

  const t0 = performance.now();
  try {
    const r = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, optimize: el.optimize.checked }),
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    pending.remove();

    (data.events || []).forEach((ev) => {
      const ok = ev.status === "ok" ? "✓" : ev.status === "fail" ? "✗" : "·";
      step(`${ok} ${ev.step}　${ev.detail || ""}`);
    });

    if (data.status !== "ok") {
      const qs = (data.report && data.report.parse && data.report.parse.clarify_questions) || [];
      const reason = (data.report && data.report.parse && data.report.parse.reject_reason) || "";
      bubble(
        `需要你补充信息（<strong>${data.status_label}</strong>）：<br>${qs.map((q) => "• " + q).join("<br>") || reason}`,
      );
      return;
    }

    const seconds = ((performance.now() - t0) / 1000).toFixed(1);
    bubble(`生成完成，用时 ${seconds} s。左图可拖动旋转，顶部可切换「原模型 / 优化件」，右上角可切云图与材料分布。`);
    currentRunId = data.run_id;
    lastReport = data.report || {};
    showingOptimized = false;
    const opt = lastReport.optimize || {};
    optimizedUrl = opt.optimized_stl ? `/runs/${data.run_id}/optimize/optimized_panel.stl` : null;
    renderModelBar();
    await loadStl(`/runs/${data.run_id}/model.stl`);
    renderMetrics(lastReport);
    renderPanel(data);
    el.panel.dataset.runId = data.run_id;
    switchView("model");
    loadCode(data.run_id);
  } catch (err) {
    pending.remove();
    bubble(`出错了：${err.message}`, "bot");
  } finally {
    el.send.disabled = false;
  }
});

/* ---------------- 复用已有结果（?run=<id>，演示兜底用） ---------------- */
async function loadExisting(runId) {
  const [report, params] = await Promise.all([
    fetch(`/api/runs/${runId}`).then((x) => {
      if (!x.ok) throw new Error(`HTTP ${x.status}`);
      return x.json();
    }),
    fetch(`/runs/${runId}/params.json`).then((x) => (x.ok ? x.json() : {})),
  ]);
  currentRunId = runId;
  lastReport = report;
  const opt = report.optimize || {};
  optimizedUrl = opt.optimized_stl ? `/runs/${runId}/optimize/optimized_panel.stl` : null;
  showingOptimized = new URLSearchParams(window.location.search).get("view") === "opt" && !!optimizedUrl;
  renderModelBar();
  await loadStl(
    showingOptimized ? optimizedUrl : `/runs/${runId}/model.stl`,
    showingOptimized ? 0x86b7ff : 0xd9c39a,
  );
  renderMetrics(report);
  renderPanel({ report, params, params_human: report.params_human || "" });
  el.panel.dataset.runId = runId;
  const tab = new URLSearchParams(window.location.search).get("tab");
  showTab(tab === "stress" || tab === "density" ? tab : "model", runId);
  loadCode(runId);
}

/* ---------------- 启动 ---------------- */
resize();
tick();
callHealth();
callExamples();
const initialRun = new URLSearchParams(window.location.search).get("run");
if (initialRun) {
  loadExisting(initialRun).catch((err) => bubble(`加载历史结果失败：${err.message}`, "bot"));
}

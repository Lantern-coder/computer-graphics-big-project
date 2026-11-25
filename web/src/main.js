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
  modifier: document.getElementById("modifier"),
  instruction: document.getElementById("instruction"),
  modify: document.getElementById("modify"),
  modelTitle: document.getElementById("modelTitle"),
  modelSubtitle: document.getElementById("modelSubtitle"),
  legendMax: document.getElementById("legendMax"),
  legendNote: document.getElementById("legendNote"),
  processPill: document.getElementById("processPill"),
  mainnav: document.getElementById("mainnav"),
  libraryBtn: document.getElementById("libraryBtn"),
  exportBtn: document.getElementById("exportBtn"),
  exportBtn2: document.getElementById("exportBtn2"),
  footerExport: document.getElementById("footerExport"),
  settingsBtn: document.getElementById("settingsBtn"),
  chatPanel: document.getElementById("chatPanel"),
  chatClose: document.getElementById("chatClose"),
  chatReopen: document.getElementById("chatReopen"),
  coachTip: document.getElementById("coachTip"),
  copyCode: document.getElementById("copyCode"),
  downloadCode: document.getElementById("downloadCode"),
  wireBtn: document.getElementById("wireBtn"),
  resetBtn: document.getElementById("resetBtn"),
  rotateBtn: document.getElementById("rotateBtn"),
  stressBtn: document.getElementById("stressBtn"),
  densityBtn: document.getElementById("densityBtn"),
  compareBtn: document.getElementById("compareBtn"),
  isoBtn: document.getElementById("isoBtn"),
  viewPresets: document.getElementById("viewPresets"),
  codebox: document.getElementById("codebox"),
  modal: document.getElementById("modal"),
  modalTitle: document.getElementById("modalTitle"),
  modalBody: document.getElementById("modalBody"),
  toast: document.getElementById("toast"),
  workspace: document.getElementById("workspace"),
};

/* ---------------- three.js ---------------- */
const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x07101d, 0.00016);

const camera = new THREE.PerspectiveCamera(42, 1, 1, 20000);
camera.position.set(1600, 1200, 1600);

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setClearColor(0x000000, 0);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
el.canvas.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.075;
controls.target.set(0, 300, 0);
controls.minDistance = 300;
controls.maxDistance = 12000;
controls.autoRotateSpeed = 0.75;

scene.add(new THREE.AmbientLight(0xffffff, 0.38));
scene.add(new THREE.HemisphereLight(0xcfe0ff, 0x101827, 0.55));
const sun = new THREE.DirectionalLight(0xffffff, 1.8);
sun.position.set(1200, 2400, 900);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.camera.near = 10;
sun.shadow.camera.far = 7000;
sun.shadow.camera.left = -2600;
sun.shadow.camera.right = 2600;
sun.shadow.camera.top = 2600;
sun.shadow.camera.bottom = -2600;
sun.shadow.bias = -0.0005;
scene.add(sun);
const fill = new THREE.DirectionalLight(0x9fb6ff, 0.65);
fill.position.set(-1200, 800, -900);
scene.add(fill);
const rim = new THREE.DirectionalLight(0x5eead4, 0.35);
rim.position.set(-800, 400, 1600);
scene.add(rim);

const grid = new THREE.GridHelper(4000, 24, 0x2a3d5c, 0x17263c);
grid.material.opacity = 0.55;
grid.material.transparent = true;
scene.add(grid);

const ground = new THREE.Mesh(
  new THREE.PlaneGeometry(6000, 6000),
  new THREE.ShadowMaterial({ color: 0x000000, opacity: 0.32 }),
);
ground.rotation.x = -Math.PI / 2;
ground.position.y = -0.5;
ground.receiveShadow = true;
scene.add(ground);

let currentMesh = null;
let currentRunId = null;
let optimizedUrl = null;
let showingOptimized = false;
let lastReport = null;
let lastParams = null;
let currentView = "model";
let wireframe = false;
let currentTint = undefined;
let viewState = { center: new THREE.Vector3(), dist: 1600, size: new THREE.Vector3(1000, 1000, 1000) };

const MATERIALS = {
  pine: { label: "原木", color: 0xd9c39a, metalness: 0.05, roughness: 0.62, opacity: 1 },
  metal: { label: "金属", color: 0xb9c2d0, metalness: 0.82, roughness: 0.28, opacity: 1 },
  resin: { label: "树脂", color: 0x8fd3ff, metalness: 0.12, roughness: 0.36, opacity: 0.86 },
};
let currentMaterial = "pine";

function meshMaterial(tint) {
  const m = MATERIALS[currentMaterial] || MATERIALS.pine;
  const mat = new THREE.MeshStandardMaterial({
    color: tint ?? m.color,
    metalness: m.metalness,
    roughness: m.roughness,
    transparent: m.opacity < 1,
    opacity: m.opacity,
    vertexColors: false,
  });
  mat.wireframe = wireframe;
  return mat;
}

function showNormalMaterial() {
  if (!currentMesh) return;
  currentMesh.material.dispose();
  currentMesh.material = meshMaterial(currentTint);
}

/* ---- 应力表面着色：按梁-板模型的量级做一个“示意”分布，数值仍看底栏 ---- */
const TURBO_STOPS = [
  [0.05, 0.02, 0.18],
  [0.11, 0.16, 0.55],
  [0.03, 0.48, 0.78],
  [0.08, 0.78, 0.72],
  [0.63, 0.92, 0.28],
  [0.98, 0.72, 0.10],
  [0.88, 0.12, 0.08],
];

function turboColor(t) {
  const x = Math.min(1, Math.max(0, t)) * (TURBO_STOPS.length - 1);
  const i = Math.min(TURBO_STOPS.length - 2, Math.floor(x));
  const k = x - i;
  const c0 = TURBO_STOPS[i];
  const c1 = TURBO_STOPS[i + 1];
  return new THREE.Color(
    c0[0] + (c1[0] - c0[0]) * k,
    c0[1] + (c1[1] - c0[1]) * k,
    c0[2] + (c1[2] - c0[2]) * k,
  );
}

function paintStressVertices(mesh) {
  const geo = mesh.geometry;
  geo.computeBoundingBox();
  const box = geo.boundingBox;
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const mat = new THREE.MeshStandardMaterial({ metalness: 0.24, roughness: 0.5 });
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uMin = { value: box.min.clone() };
    shader.uniforms.uMax = { value: box.max.clone() };
    shader.uniforms.uCenter = { value: center.clone() };
    shader.uniforms.uSize = { value: size.clone() };
    shader.vertexShader = `varying vec3 vObjPos;\n${shader.vertexShader.replace(
      "#include <begin_vertex>",
      "#include <begin_vertex>\n  vObjPos = position;",
    )}`;
    shader.fragmentShader = `
      varying vec3 vObjPos;
      uniform vec3 uMin;
      uniform vec3 uMax;
      uniform vec3 uCenter;
      uniform vec3 uSize;
      vec3 turbo(float t) {
        float x = clamp(t, 0.0, 1.0) * 6.0;
        vec3 c0 = vec3(0.05, 0.02, 0.18);
        vec3 c1 = vec3(0.11, 0.16, 0.55);
        vec3 c2 = vec3(0.03, 0.48, 0.78);
        vec3 c3 = vec3(0.08, 0.78, 0.72);
        vec3 c4 = vec3(0.63, 0.92, 0.28);
        vec3 c5 = vec3(0.98, 0.72, 0.10);
        vec3 c6 = vec3(0.88, 0.12, 0.08);
        if (x < 1.0) return mix(c0, c1, x);
        if (x < 2.0) return mix(c1, c2, x - 1.0);
        if (x < 3.0) return mix(c2, c3, x - 2.0);
        if (x < 4.0) return mix(c3, c4, x - 3.0);
        if (x < 5.0) return mix(c4, c5, x - 4.0);
        return mix(c5, c6, x - 5.0);
      }
      ${shader.fragmentShader.replace(
        "#include <color_fragment>",
        `#include <color_fragment>
        vec3 p = vObjPos;
        float sx = max(uSize.x, 1.0);
        float sy = max(uSize.y, 1.0);
        float sz = max(uSize.z, 1.0);
        float band = max(18.0, sz * 0.09);
        float s;
        if (p.z > uMax.z - band) {
          float rx = (p.x - uCenter.x) / (sx * 0.58);
          float ry = (p.y - uCenter.y) / (sy * 0.58);
          s = max(0.12, 1.0 - sqrt(rx * rx + ry * ry) * 0.92);
        } else {
          s = 0.12 + 0.55 * ((p.z - uMin.z) / sz);
        }
        diffuseColor.rgb = turbo(s);`,
      )}`;
  };
  mat.customProgramCacheKey = () => "woodflow-stress";
  mat.wireframe = wireframe;
  mesh.material.dispose();
  mesh.material = mat;
}

function applyStressColors(on) {
  if (!currentMesh) return;
  if (on) paintStressVertices(currentMesh);
  else showNormalMaterial();
}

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
  const radius = Math.max(size.length() * 0.5 * 1.04, 1);
  const halfFovV = THREE.MathUtils.degToRad(camera.fov) / 2;
  const halfFovH = Math.atan(Math.tan(halfFovV) * camera.aspect);
  const dist = (radius / Math.sin(Math.min(halfFovV, halfFovH))) * 1.02;
  const dir = new THREE.Vector3(1, 0.82, 1).normalize();
  viewState = { center: center.clone(), dist, size };
  controls.target.copy(center);
  camera.position.copy(center).add(dir.multiplyScalar(dist));
  camera.near = Math.max(dist - radius * 2, radius / 1000);
  camera.far = dist + radius * 6;
  camera.updateProjectionMatrix();
  controls.update();
  setPresetActive("iso");
}

function setPreset(name) {
  if (!currentMesh) return;
  const dirs = {
    iso: new THREE.Vector3(1, 0.82, 1),
    front: new THREE.Vector3(0, 0.28, 1),
    side: new THREE.Vector3(1, 0.4, 0.08),
    top: new THREE.Vector3(0.01, 1, 0.012),
  };
  const dir = (dirs[name] || dirs.iso).normalize();
  controls.target.copy(viewState.center);
  camera.position.copy(viewState.center).add(dir.multiplyScalar(viewState.dist));
  camera.updateProjectionMatrix();
  controls.update();
  setPresetActive(name);
}

function setPresetActive(name) {
  [...el.viewPresets.children].forEach((b) => b.classList.toggle("active", b.dataset.preset === name));
}

function loadStl(url, tint) {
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
        currentTint = tint;
        currentMesh = new THREE.Mesh(geometry, meshMaterial(tint));
        // STL 单位是 mm；几何是 Z 轴向上，转到 three 的 Y 轴向上
        currentMesh.rotation.x = -Math.PI / 2;
        currentMesh.castShadow = true;
        currentMesh.receiveShadow = true;
        scene.add(currentMesh);
        frameObject(currentMesh);
        if (currentView === "stress") paintStressVertices(currentMesh);
        resolve(true);
      },
      undefined,
      reject,
    );
  });
}

/* ---------------- 对话 ---------------- */
function bubble(text, cls = "bot") {
  const classes = cls.split(" ").filter(Boolean);
  const row = document.createElement("div");
  row.className = `msg-row ${classes.join(" ")}`;
  if (!classes.includes("step")) {
    const avatar = document.createElement("div");
    avatar.className = "msg-avatar";
    avatar.textContent = classes.includes("user") ? "你" : "W";
    row.appendChild(avatar);
  }
  const msg = document.createElement("div");
  msg.className = "msg";
  msg.innerHTML = text;
  row.appendChild(msg);
  el.messages.appendChild(row);
  el.messages.parentElement.scrollTop = el.messages.parentElement.scrollHeight;
  return row;
}

function step(text) {
  return bubble(text, "step");
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toast(text, ms = 2600) {
  el.toast.textContent = text;
  el.toast.classList.remove("hidden");
  window.clearTimeout(toast._timer);
  toast._timer = window.setTimeout(() => el.toast.classList.add("hidden"), ms);
}

async function callHealth() {
  try {
    const r = await fetch("/api/health");
    const d = await r.json();
    el.status.textContent = `LLM ${d.llm_model || d.llm} · ${d.geometry}`;
    el.status.title = `LLM: ${d.llm} / ${d.llm_model || "—"}　几何: ${d.geometry}`;
  } catch {
    el.status.textContent = "后端未启动";
    el.status.title = "先运行 python -m structgen serve";
  }
}

async function callExamples() {
  try {
    const r = await fetch("/api/examples");
    const d = await r.json();
    d.items.forEach((text, i) => {
      const b = document.createElement("button");
      b.className = "example-card";
      b.innerHTML = `<b>0${i + 1}</b><span>${escapeHtml(text)}</span>`;
      b.onclick = () => {
        el.prompt.value = text;
        el.prompt.focus();
      };
      el.examples.appendChild(b);
    });
  } catch {
    /* 后端没起就不显示示例 */
  }
}

const fmt = (v, digits = 2) => (typeof v === "number" ? v.toFixed(digits) : "—");
const TYPE_LABELS = { table: "餐桌", chair: "座椅", bridge: "小桥", shelf: "置物架" };
const MATERIAL_LABELS = { pine: "原木", metal: "金属", resin: "树脂" };
const CHECK_LABELS = {
  mesh_loadable: "网格可载入",
  watertight: "水密",
  winding_consistent: "法向一致",
  positive_volume: "体积为正",
  bbox_match: "包围盒匹配",
  single_shell: "单壳体",
  self_intersection: "无自相交",
  min_wall: "最小壁厚",
};

const ICONS = {
  ruler: '<svg viewBox="0 0 24 24"><path d="M4 17l13-13 3 3-13 13H4v-3z"/><path d="M14 7l3 3M11 10l3 3M8 13l3 3"/></svg>',
  weight: '<svg viewBox="0 0 24 24"><path d="M7 9h10l2 10H5L7 9z"/><circle cx="12" cy="6" r="2.4"/></svg>',
  leaf: '<svg viewBox="0 0 24 24"><path d="M20 4C10 4 5 9 5 17c0 2 1 3 2 3 8 0 13-5 13-16z"/><path d="M5 20c3-5 6-8 11-10"/></svg>',
  legs: '<svg viewBox="0 0 24 24"><path d="M4 6h16M6 6v14M10 6v14M14 6v14M18 6v14"/></svg>',
  layers: '<svg viewBox="0 0 24 24"><path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 12l9 5 9-5M3 16l9 5 9-5"/></svg>',
  bridge: '<svg viewBox="0 0 24 24"><path d="M3 17h18M5 17c0-6 4-9 7-9s7 3 7 9M9 17v-4M15 17v-4"/></svg>',
};

function specRows(params) {
  const p = params || {};
  if (p.type === "chair") {
    return [
      ["座宽", p.seat_width_mm, "mm"],
      ["载荷", p.load_kg, "kg"],
      ["材料", MATERIAL_LABELS[p.material] || p.material],
      ["腿数", p.leg_count, "条"],
      ["座厚", p.seat_thickness_mm, "mm"],
    ];
  }
  if (p.type === "bridge") {
    return [
      ["跨度", p.span_mm, "mm"],
      ["载荷", p.load_kg, "kg"],
      ["材料", MATERIAL_LABELS[p.material] || p.material],
      ["桥墩", p.pier_count, "个"],
      ["桥面厚", p.deck_thickness_mm, "mm"],
    ];
  }
  if (p.type === "shelf") {
    return [
      ["宽度", p.width_mm, "mm"],
      ["载荷", p.load_kg, "kg"],
      ["材料", MATERIAL_LABELS[p.material] || p.material],
      ["层数", p.levels, "层"],
      ["层板厚", p.board_thickness_mm, "mm"],
    ];
  }
  return [
    ["跨度", p.span_mm, "mm"],
    ["载荷", p.load_kg, "kg"],
    ["材料", MATERIAL_LABELS[p.material] || p.material],
    ["腿数", p.leg_count, "条"],
    ["板厚", p.top_thickness_mm, "mm"],
  ];
}

function updateSubtitle() {
  const p = lastParams || {};
  const tags = Array.isArray(p.style_tags) ? p.style_tags.filter(Boolean) : [];
  let text = tags.length
    ? tags.join(" · ")
    : `${p.load_kg ? `设计载荷 ${p.load_kg} kg · ` : ""}可校验 · 可优化`;
  if (showingOptimized) text += " · 2.5D 优化面板";
  el.modelSubtitle.textContent = text;
}

function renderHeading(data) {
  const p = data.params || {};
  lastParams = p;
  const type = TYPE_LABELS[p.type] || "结构";
  const material = MATERIAL_LABELS[p.material] || "原木";
  el.modelTitle.textContent = `${material}${type}`;
  updateSubtitle();
  document.title = `${el.modelTitle.textContent} · WoodFlow`;
}

function updateLegend(report) {
  const max = report && report.analysis && report.analysis.max_stress_mpa;
  el.legendMax.textContent = typeof max === "number" ? `${fmt(max, 2)} MPa` : "— MPa";
  el.legendNote.textContent = typeof max === "number" ? "梁-板模型 · 相对分布" : "示意";
}

function renderMetrics(report) {
  const a = report.analysis || {};
  const o = report.optimize || {};
  const b = report.build || {};
  const hasOpt = Boolean(o.optimized_stl) && o.mass_total_before_g != null;
  const massBefore = hasOpt ? o.mass_total_before_g / 1000 : (b.mass_g || a.mass_g || 0) / 1000;
  const massAfter = hasOpt ? o.mass_total_after_g / 1000 : null;
  const totalS = report.timing_ms && report.timing_ms.total ? report.timing_ms.total / 1000 : null;
  const checks = (report.check && report.check.checks) || [];
  const allOk = checks.length > 0 && checks.every((c) => c.ok);

  const massHtml = hasOpt
    ? `${fmt(massBefore, 2)} <i class="arrow">→</i> ${fmt(massAfter, 2)}`
    : fmt(massBefore, 2);
  const deflectionExtra = hasOpt
    ? `<em class="${o.passes_deflection ? "good" : "warn"}">${o.deflection_change_pct >= 0 ? "+" : ""}${fmt(o.deflection_change_pct, 1)}%</em>`
    : "";
  el.metrics.innerHTML = `
    <div class="metric"><span>质量</span><strong>${massHtml}</strong><small>kg</small></div>
    <div class="metric"><span>最大挠度</span><strong>${fmt(a.max_deflection_mm, 3)}</strong><small>mm</small>${deflectionExtra}</div>
    <div class="metric"><span>减重</span><strong class="${hasOpt ? "good" : ""}">${hasOpt ? fmt(o.mass_reduction_pct, 1) : "—"}</strong><small>%</small></div>
    <div class="metric"><span>安全系数</span><strong class="${a.passes ? "good" : "warn"}">${fmt(a.safety_factor, 1)}</strong><small>/ ${fmt(a.target_safety, 1)}</small></div>
    <div class="metric"><span>耗时</span><strong>${totalS == null ? "—" : fmt(totalS, 1)}</strong><small>s</small></div>
  `;

  el.processPill.className = "pill";
  if (checks.length && !allOk) {
    el.processPill.textContent = "校验未通过";
    el.processPill.classList.add("bad");
  } else if (hasOpt) {
    el.processPill.textContent = "结构优化完成";
  } else {
    el.processPill.textContent = "已生成 · 未优化";
    el.processPill.classList.add("neutral");
  }
  updateLegend(report);
}

function renderModelBar() {
  if (!currentRunId) {
    el.modelbar.classList.add("hidden");
    el.modelbar.innerHTML = "";
    return;
  }
  el.modelbar.classList.remove("hidden");
  updateSubtitle();
  const beforeBtn = `<button data-model="before" class="${showingOptimized ? "" : "active"}">原模型</button>`;
  const afterBtn = optimizedUrl
    ? `<button data-model="after" title="2.5D 拓扑优化面板" class="${showingOptimized ? "active" : ""}">优化面板</button>`
    : "";
  const toggle = beforeBtn + afterBtn;
  const mats = Object.entries(MATERIALS)
    .map(([key, m]) => `<button data-material="${key}" class="${currentMaterial === key ? "active" : ""}">${m.label}</button>`)
    .join("");
  el.densityBtn.disabled = !optimizedUrl;
  el.densityBtn.title = optimizedUrl ? "SIMP 材料分布" : "当前结果没有优化密度场";
  el.modelbar.innerHTML = `
    ${toggle}
    <span class="divider"></span>
    <span class="muted">外观</span>
    ${mats}
    <span class="spacer"></span>
    <button data-export>导出 STL</button>
  `;
}

function refreshMaterial() {
  if (!currentMesh) return;
  if (currentView === "stress") paintStressVertices(currentMesh);
  else showNormalMaterial();
}

function downloadStl() {
  if (!currentRunId) {
    toast("先生成一条结构，再导出 STL");
    return;
  }
  const optimized = showingOptimized && optimizedUrl;
  const url = optimized ? optimizedUrl : `/runs/${currentRunId}/model.stl`;
  const name = optimized ? "optimized_panel.stl" : "model.stl";
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  step(`已导出 ${name}（${optimized ? "优化件" : "原模型"}）`);
}

el.modelbar.addEventListener("click", async (e) => {
  const matBtn = e.target.closest("button[data-material]");
  if (matBtn) {
    currentMaterial = matBtn.dataset.material;
    refreshMaterial();
    renderModelBar();
    step(`外观切换为「${MATERIALS[currentMaterial].label}」（只改观感，力学仍按参数里的材料计算）`);
    return;
  }
  if (e.target.closest("button[data-export]")) {
    downloadStl();
    return;
  }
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

function renderPanel(data) {
  const rep = data.report || {};
  const params = data.params || {};
  const check = rep.check || {};
  const rows = specRows(params);
  const icons = ["ruler", "weight", "leaf", "legs", "layers"];
  const checks = (check.checks || [])
    .map(
      (c) =>
        `<div class="check-item"><span>${CHECK_LABELS[c.name] || c.name}</span><span class="badge ${c.ok ? "ok" : "bad"}">${c.ok ? "通过" : "失败"}</span></div>`,
    )
    .join("");

  el.panel.innerHTML = `
    <div class="param-list">
      ${rows
        .map(
          ([name, value, unit], i) => `
        <div class="param-row">
          <span class="param-icon">${ICONS[icons[i]] || ICONS.ruler}</span>
          <div>
            <div class="param-name">${name}</div>
            <div class="param-value">${value ?? "—"}${unit ? `<small>${unit}</small>` : ""}</div>
          </div>
        </div>`,
        )
        .join("")}
    </div>

    <div class="panel-section">
      <div class="section-title"><span>校验结果</span><small>${(check.checks || []).filter((c) => c.ok).length}/${(check.checks || []).length} 通过</small></div>
      <div class="checks">${checks || '<span class="muted">暂无校验数据</span>'}</div>
    </div>

    ${
      rep.modify
        ? `<div class="modify-box">
             <div class="section-title"><span>微调溯源</span><small>${escapeHtml(rep.modify.base_run_id || "")}</small></div>
             <div class="modify-inst">${escapeHtml(rep.modify.instruction || "—")}</div>
             <div class="modify-line">腿截面 ${rep.modify.from_mm} → ${rep.modify.to_mm} mm · 载荷保持 ${rep.modify.kept_load_kg} kg</div>
           </div>`
        : ""
    }
  `;
}

async function loadCode(runId) {
  if (!runId) return;
  try {
    const r = await fetch(`/runs/${runId}/model_code.py`);
    const text = await r.text();
    el.codebox.textContent = text.split("\n").slice(0, 70).join("\n");
  } catch {
    el.codebox.textContent = "代码加载失败";
  }
}

function switchView(view) {
  currentView = view;
  el.overlay.classList.toggle("hidden", view !== "density");
  el.overlay.classList.toggle("density-mode", view === "density");
  [...el.tabs.children].forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  el.stressBtn.classList.toggle("active", view === "stress");
  el.densityBtn.classList.toggle("active", view === "density");
  applyStressColors(view === "stress");
}

function showTab(view, runId) {
  if (view !== "model" && !runId) {
    toast("先生成一条结构，再切云图/材料分布");
    return;
  }
  if (view === "density" && !optimizedUrl) {
    toast("当前结果没有优化密度场，生成时勾选「拓扑优化」");
    return;
  }
  switchView(view);
  if (view === "stress") {
    updateLegend(lastReport);
  } else if (view === "density") {
    el.overlay.innerHTML = `<img src="/runs/${runId}/optimize/density.png" alt="材料分布" />`;
  }
}

el.tabs.addEventListener("click", (e) => {
  const btn = e.target.closest("button");
  if (!btn) return;
  showTab(btn.dataset.view, el.panel.dataset.runId);
});

function summaryBubble(data, seconds) {
  const p = data.params || {};
  const span = p.span_mm ?? p.seat_width_mm ?? p.width_mm ?? "—";
  const thickness =
    p.top_thickness_mm ?? p.seat_thickness_mm ?? p.deck_thickness_mm ?? p.board_thickness_mm ?? "—";
  const type = TYPE_LABELS[p.type] || "结构";
  const material = MATERIAL_LABELS[p.material] || "原木";
  bubble(
    `<div>已解析：跨度 <strong>${span} mm</strong> ｜ 载荷 <strong>${p.load_kg} kg</strong> ｜ 板厚 <strong>${thickness} mm</strong></div>
     <div class="msg-chips"><span>${type}</span><span>${material}</span><span>${seconds ? `生成 ${seconds} s` : "8 项校验"}</span></div>`,
    "bot summary",
  );
}

async function renderRun(data) {
  currentRunId = data.run_id;
  lastReport = data.report || {};
  showingOptimized = false;
  const opt = lastReport.optimize || {};
  optimizedUrl = opt.optimized_stl ? `/runs/${data.run_id}/optimize/optimized_panel.stl` : null;
  renderHeading(data);
  renderModelBar();
  await loadStl(`/runs/${data.run_id}/model.stl`);
  renderMetrics(lastReport);
  renderPanel(data);
  el.panel.dataset.runId = data.run_id;
  switchView("model");
  setNav("design");
  loadCode(data.run_id);
}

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
        "bot summary",
      );
      el.processPill.textContent = "需要澄清";
      el.processPill.className = "pill neutral";
      return;
    }

    const seconds = ((performance.now() - t0) / 1000).toFixed(1);
    await renderRun(data);
    summaryBubble(data, seconds);
  } catch (err) {
    pending.remove();
    bubble(`出错了：${err.message}`, "bot");
    el.processPill.textContent = "生成失败";
    el.processPill.className = "pill bad";
  } finally {
    el.send.disabled = false;
  }
});

/* ---------------- 约束式微调 ---------------- */
el.modifier.addEventListener("submit", async (e) => {
  e.preventDefault();
  const instruction = el.instruction.value.trim();
  if (!instruction) return;
  if (!currentRunId) {
    bubble("先跑一次生成，再对结果做微调。", "bot");
    return;
  }
  bubble(instruction, "user");
  el.modify.disabled = true;
  const pending = step("约束式微调：保持载荷与安全系数，重算截面并完整重跑…");
  try {
    const r = await fetch("/api/modify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ run_id: currentRunId, instruction }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`);
    pending.remove();
    (data.events || []).forEach((ev) => {
      const ok = ev.status === "ok" ? "✓" : ev.status === "fail" ? "✗" : "·";
      step(`${ok} ${ev.step}　${ev.detail || ""}`);
    });
    if (data.status !== "ok") {
      const qs = (data.report && data.report.parse && data.report.parse.clarify_questions) || [];
      bubble(`微调没有生效：${qs.join("；") || "参数不成立"}`, "bot");
      return;
    }
    await renderRun(data);
    const plan = data.modify_plan || {};
    if (plan.from_mm) {
      bubble(
        `微调完成：腿 ${plan.from_mm} → ${plan.to_mm} mm，载荷仍 ${plan.kept_load_kg} kg，` +
          `安全系数 ${Number(plan.safety_at_best).toFixed(1)}（目标 ${plan.target_safety ?? "—"}）。`,
        "bot summary",
      );
    } else {
      bubble("微调完成，结果已重新计算。", "bot summary");
    }
    el.instruction.value = "";
  } catch (err) {
    pending.remove();
    bubble(`微调失败：${err.message}`, "bot");
  } finally {
    el.modify.disabled = false;
  }
});

/* ---------------- 历史结果 / 模型库 ---------------- */
async function loadExisting(runId) {
  const [report, params] = await Promise.all([
    fetch(`/api/runs/${encodeURIComponent(runId)}`).then((x) => {
      if (!x.ok) throw new Error(`HTTP ${x.status}`);
      return x.json();
    }),
    fetch(`/runs/${runId}/params.json`).then((x) => (x.ok ? x.json() : {})),
  ]);
  currentRunId = runId;
  lastReport = report;
  if (report.status && report.status !== "ok") {
    const parse = report.parse || {};
    if (currentMesh) {
      scene.remove(currentMesh);
      currentMesh.geometry.dispose();
      currentMesh.material.dispose();
      currentMesh = null;
    }
    currentRunId = null;
    optimizedUrl = null;
    showingOptimized = false;
    el.modelbar.classList.add("hidden");
    el.modelbar.innerHTML = "";
    el.panel.innerHTML = '<div class="empty-state">这条记录没有可载入的模型。</div>';
    el.panel.dataset.runId = "";
    el.metrics.innerHTML = "";
    el.modelTitle.textContent = "未生成结构";
    el.modelSubtitle.textContent = "该记录需要补充信息，没有可载入的模型";
    const reason = parse.reject_reason || (parse.clarify_questions || []).join("；") || report.status;
    bubble(`这条记录没有模型（${report.status_label || report.status}）：${escapeHtml(reason)}`, "bot summary");
    el.processPill.textContent = "需要澄清";
    el.processPill.className = "pill neutral";
    return;
  }
  const opt = report.optimize || {};
  optimizedUrl = opt.optimized_stl ? `/runs/${runId}/optimize/optimized_panel.stl` : null;
  const qs = new URLSearchParams(window.location.search);
  const mat = qs.get("material");
  if (mat && MATERIALS[mat]) currentMaterial = mat;
  showingOptimized = qs.get("view") === "opt" && !!optimizedUrl;
  renderHeading({ params, report });
  renderModelBar();
  await loadStl(showingOptimized ? optimizedUrl : `/runs/${runId}/model.stl`, showingOptimized ? 0x86b7ff : undefined);
  renderMetrics(report);
  renderPanel({ report, params, params_human: report.params_human || "" });
  el.panel.dataset.runId = runId;
  const tab = qs.get("tab");
  showTab(tab === "stress" || tab === "density" ? tab : "model", runId);
  setNav("design");
  loadCode(runId);
}

/* ---------------- 弹窗 ---------------- */
function openModal(title, html) {
  el.modalTitle.textContent = title;
  el.modalBody.innerHTML = html;
  el.modal.classList.remove("hidden");
}
function closeModal() {
  el.modal.classList.add("hidden");
}

el.modal.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", closeModal));
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !el.modal.classList.contains("hidden")) closeModal();
});

async function openLibrary() {
  openModal("模型库", '<div class="modal-empty">正在读取最近生成记录…</div>');
  try {
    const r = await fetch("/api/runs?limit=30");
    const d = await r.json();
    const items = (d.items || []).filter((it) => it.status === "ok");
    if (!items.length) {
      el.modalBody.innerHTML = '<div class="modal-empty">还没有可载入的模型。先在左侧输入一句话。</div>';
      return;
    }
    el.modalBody.innerHTML = items
      .map((it) => {
        const when = it.mtime ? new Date(it.mtime * 1000).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";
        const type = TYPE_LABELS[it.type] || "结构";
        return `<button class="library-item" data-run="${escapeHtml(it.run_id)}">
          <span class="lib-icon">${ICONS.ruler}</span>
          <span class="lib-main">
            <span class="lib-title">${escapeHtml(it.prompt || it.run_id)}</span>
            <span class="lib-meta">${type} · ${it.load_kg ?? "—"} kg · ${it.mass_kg || "—"} kg${it.has_optimize ? ` · 减重 ${fmt(it.mass_reduction_pct, 0)}%` : ""} · ${when}</span>
          </span>
          <span class="lib-badge">${it.has_optimize ? "已优化" : "原模型"}</span>
        </button>`;
      })
      .join("");
  } catch (err) {
    el.modalBody.innerHTML = `<div class="modal-empty">读取失败：${escapeHtml(err.message)}</div>`;
  }
}

function openDocs() {
  const base = "https://github.com/Lantern-coder/computer-graphics-big-project";
  openModal(
    "文档",
    `<div class="docs-grid">
      <a class="doc-link" href="${base}/blob/main/README.md" target="_blank" rel="noopener"><strong>README</strong><span>10 分钟装好、示例提示词、验收表</span></a>
      <a class="doc-link" href="${base}/blob/main/docs/report.md" target="_blank" rel="noopener"><strong>项目报告</strong><span>方法、误差声明、失败案例、分工</span></a>
      <a class="doc-link" href="${base}/releases/tag/v1.0-demo" target="_blank" rel="noopener"><strong>演示视频</strong><span>3:12 一镜到底字幕版</span></a>
      <a class="doc-link" href="${base}/blob/main/docs/method.md" target="_blank" rel="noopener"><strong>方法说明</strong><span>梁-板近似与 2.5D 优化边界</span></a>
    </div>`,
  );
}

function openSettings() {
  openModal(
    "设置",
    `<div class="setting-row"><div><strong>显示地面网格</strong><span>关闭后只剩模型与阴影</span></div><button class="switch ${grid.visible ? "on" : ""}" data-setting="grid" aria-label="显示网格"></button></div>
     <div class="setting-row"><div><strong>自动旋转</strong><span>缓慢环绕，便于观察结构</span></div><button class="switch ${controls.autoRotate ? "on" : ""}" data-setting="rotate" aria-label="自动旋转"></button></div>
     <div class="setting-row"><div><strong>线框模式</strong><span>只看三角网格，检查几何</span></div><button class="switch ${wireframe ? "on" : ""}" data-setting="wire" aria-label="线框模式"></button></div>`,
  );
}

el.modalBody.addEventListener("click", (e) => {
  const item = e.target.closest("[data-run]");
  if (item) {
    closeModal();
    loadExisting(item.dataset.run).catch((err) => bubble(`加载历史结果失败：${err.message}`, "bot"));
    return;
  }
  const sw = e.target.closest("[data-setting]");
  if (!sw) return;
  const key = sw.dataset.setting;
  if (key === "grid") {
    grid.visible = !grid.visible;
    sw.classList.toggle("on", grid.visible);
  } else if (key === "rotate") {
    controls.autoRotate = !controls.autoRotate;
    sw.classList.toggle("on", controls.autoRotate);
    el.rotateBtn.classList.toggle("active", controls.autoRotate);
  } else if (key === "wire") {
    wireframe = !wireframe;
    if (currentMesh) currentMesh.material.wireframe = wireframe;
    sw.classList.toggle("on", wireframe);
    el.wireBtn.classList.toggle("active", wireframe);
  }
});

/* ---------------- 顶栏 / 工具条 ---------------- */
function setNav(name) {
  [...el.mainnav.children].forEach((b) => b.classList.toggle("active", b.dataset.nav === name));
}

el.mainnav.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-nav]");
  if (!btn) return;
  const nav = btn.dataset.nav;
  if (nav === "design") {
    setNav("design");
    switchView("model");
  } else if (nav === "analysis") {
    if (!currentRunId) {
      toast("先生成一条结构，才有云图");
      return;
    }
    setNav("analysis");
    showTab("stress", currentRunId);
  } else if (nav === "optimize") {
    if (!optimizedUrl) {
      toast("当前结果没有优化件，生成时勾选「拓扑优化」");
      return;
    }
    setNav("optimize");
    showingOptimized = true;
    switchView("model");
    await loadStl(optimizedUrl, 0x86b7ff);
    renderModelBar();
  } else if (nav === "docs") {
    setNav("docs");
    openDocs();
  }
});

el.libraryBtn.addEventListener("click", openLibrary);
el.settingsBtn.addEventListener("click", openSettings);
el.exportBtn.addEventListener("click", downloadStl);
el.exportBtn2.addEventListener("click", downloadStl);
el.footerExport.addEventListener("click", downloadStl);

el.rotateBtn.addEventListener("click", () => {
  controls.autoRotate = !controls.autoRotate;
  el.rotateBtn.classList.toggle("active", controls.autoRotate);
});
el.stressBtn.addEventListener("click", () => {
  if (currentView === "stress") switchView("model");
  else showTab("stress", currentRunId);
});
el.densityBtn.addEventListener("click", () => {
  if (currentView === "density") switchView("model");
  else showTab("density", currentRunId);
});
el.compareBtn.addEventListener("click", async () => {
  if (!optimizedUrl) {
    toast("当前结果没有优化件，生成时勾选「拓扑优化」");
    return;
  }
  showingOptimized = !showingOptimized;
  switchView("model");
  await loadStl(showingOptimized ? optimizedUrl : `/runs/${currentRunId}/model.stl`, showingOptimized ? 0x86b7ff : undefined);
  renderModelBar();
});
el.isoBtn.addEventListener("click", () => setPreset("iso"));
el.viewPresets.addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-preset]");
  if (btn) setPreset(btn.dataset.preset);
});
el.resetBtn.addEventListener("click", () => {
  if (currentMesh) {
    frameObject(currentMesh);
    setPreset("iso");
  }
});
el.wireBtn.addEventListener("click", () => {
  wireframe = !wireframe;
  if (currentMesh) currentMesh.material.wireframe = wireframe;
  el.wireBtn.classList.toggle("active", wireframe);
});

el.chatClose.addEventListener("click", () => {
  el.chatPanel.classList.add("hidden");
  el.workspace.classList.add("chat-collapsed");
  el.chatReopen.classList.remove("hidden");
});
el.chatReopen.addEventListener("click", () => {
  el.chatPanel.classList.remove("hidden");
  el.workspace.classList.remove("chat-collapsed");
  el.chatReopen.classList.add("hidden");
});
el.coachTip.addEventListener("click", () => {
  el.prompt.value =
    "做一张 1.2 米长、0.6 米深、承重 30 公斤、四条腿、极简风原木餐桌";
  el.prompt.focus();
});

el.copyCode.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(el.codebox.textContent || "");
    toast("代码已复制");
  } catch {
    toast("复制失败，请手动选择代码");
  }
});
el.downloadCode.addEventListener("click", () => {
  if (!currentRunId) {
    toast("先生成一条结构");
    return;
  }
  const a = document.createElement("a");
  a.href = `/runs/${currentRunId}/model_code.py`;
  a.download = "model_code.py";
  document.body.appendChild(a);
  a.click();
  a.remove();
});

/* ---------------- 启动 ---------------- */
resize();
tick();
el.densityBtn.disabled = true;
callHealth();
callExamples();
const initialRun = new URLSearchParams(window.location.search).get("run");
if (initialRun) {
  loadExisting(initialRun).catch((err) => bubble(`加载历史结果失败：${err.message}`, "bot"));
}

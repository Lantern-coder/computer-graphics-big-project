import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { toCreasedNormals, mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { FullScreenQuad } from "three/examples/jsm/postprocessing/Pass.js";
import { CSS2DObject, CSS2DRenderer } from "three/examples/jsm/renderers/CSS2DRenderer.js";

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
  volumeBtn: document.getElementById("volumeBtn"),
  volumePanel: document.getElementById("volumePanel"),
  volumeThreshold: document.getElementById("volumeThreshold"),
  volumeThresholdValue: document.getElementById("volumeThresholdValue"),
  volumeOpacity: document.getElementById("volumeOpacity"),
  volumeOpacityValue: document.getElementById("volumeOpacityValue"),
  volumeSteps: document.getElementById("volumeSteps"),
  volumeStepsValue: document.getElementById("volumeStepsValue"),
  volumeMeta: document.getElementById("volumeMeta"),
  volumeXray: document.getElementById("volumeXray"),
  volumeGradient: document.getElementById("volumeGradient"),
  volumePalette: document.getElementById("volumePalette"),
  sectionBtn: document.getElementById("sectionBtn"),
  sectionPanel: document.getElementById("sectionPanel"),
  sectionSlider: document.getElementById("sectionSlider"),
  sectionValue: document.getElementById("sectionValue"),
  sectionAxisLabel: document.getElementById("sectionAxisLabel"),
  sectionHint: document.getElementById("sectionHint"),
  sectionClose: document.getElementById("sectionClose"),
  sectionScan: document.getElementById("sectionScan"),
  blueprintBtn: document.getElementById("blueprintBtn"),
  envBtn: document.getElementById("envBtn"),
  envPanel: document.getElementById("envPanel"),
  envClose: document.getElementById("envClose"),
  ssaoToggle: document.getElementById("ssaoToggle"),
  blueprintSheet: document.getElementById("blueprintSheet"),
  bpTitle: document.getElementById("bpTitle"),
  bpNumber: document.getElementById("bpNumber"),
  bpDims: document.getElementById("bpDims"),
  bpScale: document.getElementById("bpScale"),
  bpDate: document.getElementById("bpDate"),
  bpScaleTrack: document.getElementById("bpScaleTrack"),
  bpScaleText: document.getElementById("bpScaleText"),
  stageInner: document.querySelector(".stage-inner"),
  stressProbe: document.getElementById("stressProbe"),
  stressProbeValue: document.getElementById("stressProbeValue"),
  processBtn: document.getElementById("processBtn"),
  processPanel: document.getElementById("processPanel"),
  processCanvas: document.getElementById("processCanvas"),
  processSlider: document.getElementById("processSlider"),
  processIter: document.getElementById("processIter"),
  processCompliance: document.getElementById("processCompliance"),
  processShape: document.getElementById("processShape"),
  processVerify: document.getElementById("processVerify"),
  processPlay: document.getElementById("processPlay"),
  processClose: document.getElementById("processClose"),
  processSupport: document.getElementById("processSupport"),
  processLoad: document.getElementById("processLoad"),
  processOffsetWrap: document.getElementById("processOffsetWrap"),
  processOffsetX: document.getElementById("processOffsetX"),
  processOffsetXValue: document.getElementById("processOffsetXValue"),
  processReoptimize: document.getElementById("processReoptimize"),
  processSupportLabel: document.getElementById("processSupportLabel"),
  processLoadLabel: document.getElementById("processLoadLabel"),
  legendTitle: document.getElementById("legendTitle"),
  legend: document.getElementById("legend"),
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
const orthoCamera = new THREE.OrthographicCamera(-1000, 1000, 1000, -1000, 1, 20000);
orthoCamera.position.copy(camera.position);

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setClearColor(0x000000, 0);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.92;
renderer.localClippingEnabled = true;
el.canvas.appendChild(renderer.domElement);

// 工程图尺寸标注使用 CSS2D，挂在与 WebGL 画布同一层级的独立 DOM 中。
const labelRenderer = new CSS2DRenderer();
labelRenderer.domElement.className = "blueprint-labels hidden";
labelRenderer.domElement.setAttribute("aria-hidden", "true");
el.stageInner.appendChild(labelRenderer.domElement);

// SSAO 使用独立的白色底画布，再用 CSS multiply 叠回主画布：
// 白底相乘不改变画面，暗部只来自环境光遮蔽，透明背景仍然保留。
// 这里用深度采样做轻量 SSAO（接触阴影），避免额外 normal pass 遮挡关系不稳的问题。
const aoRenderer = new THREE.WebGLRenderer({ antialias: false, alpha: false });
aoRenderer.setPixelRatio(1);
aoRenderer.setClearColor(0xffffff, 1);
aoRenderer.outputColorSpace = THREE.SRGBColorSpace;
aoRenderer.domElement.className = "ssao-canvas hidden";
el.canvas.appendChild(aoRenderer.domElement);

const aoDepthTexture = new THREE.DepthTexture(1, 1, THREE.UnsignedIntType);
aoDepthTexture.format = THREE.DepthFormat;
const aoDepthTarget = new THREE.WebGLRenderTarget(1, 1, {
  type: THREE.HalfFloatType,
  depthTexture: aoDepthTexture,
});
const aoScene = new THREE.Scene();
const aoDepthMaterial = new THREE.MeshDepthMaterial();
aoDepthMaterial.side = THREE.DoubleSide;
const aoQuadMaterial = new THREE.ShaderMaterial({
  uniforms: {
    tDepth: { value: aoDepthTexture },
    resolution: { value: new THREE.Vector2(1, 1) },
    cameraNear: { value: 1 },
    cameraFar: { value: 20000 },
    strength: { value: 0.95 },
    bias: { value: 0.0007 },
    range: { value: 0.06 },
    radius: { value: 8.0 },
  },
  vertexShader: `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = vec4(position.xy, 0.0, 1.0);
    }
  `,
  fragmentShader: `
    #include <packing>
    uniform sampler2D tDepth;
    uniform vec2 resolution;
    uniform float cameraNear;
    uniform float cameraFar;
    uniform float strength;
    uniform float bias;
    uniform float range;
    uniform float radius;
    varying vec2 vUv;

    float linearDepth(vec2 uv) {
      float depth = texture2D(tDepth, uv).x;
      float viewZ = perspectiveDepthToViewZ(depth, cameraNear, cameraFar);
      return viewZToOrthographicDepth(viewZ, cameraNear, cameraFar);
    }

    void main() {
      float depth = texture2D(tDepth, vUv).x;
      vec2 texel = 1.0 / resolution;
      if (depth >= 0.99999) {
        // 背景像素：只有半径内出现模型时，才给出一圈很轻的接触阴影，
        // 让物体与地面/舞台交界处有落地感，同时白底仍可被 multiply 保留透明背景。
        float nearest = 1.0;
        for (int i = 0; i < 8; i++) {
          float angle = float(i) * 0.785398;
          vec2 dir = vec2(cos(angle), sin(angle));
          for (int r = 1; r <= 3; r++) {
            vec2 uv = clamp(vUv + dir * texel * radius * float(r), 0.001, 0.999);
            nearest = min(nearest, linearDepth(uv));
          }
        }
        float contact = smoothstep(0.45, 0.92, nearest);
        gl_FragColor = vec4(vec3(1.0 - contact * 0.32), 1.0);
        return;
      }
      float center = linearDepth(vUv);
      float occlusion = 0.0;
      for (int i = 0; i < 8; i++) {
        float angle = float(i) * 0.785398;
        vec2 dir = vec2(cos(angle), sin(angle));
        for (int r = 1; r <= 3; r++) {
          vec2 uv = clamp(vUv + dir * texel * radius * float(r), 0.001, 0.999);
          float sampleLinear = linearDepth(uv);
          float diff = center - sampleLinear;
          if (diff > bias && diff < range) {
            occlusion += smoothstep(bias, bias + range * 0.5, diff);
          }
        }
      }
      float ao = clamp(1.0 - (occlusion / 24.0) * strength, 0.25, 1.0);
      gl_FragColor = vec4(vec3(ao), 1.0);
    }
  `,
  depthTest: false,
  depthWrite: false,
});
const aoQuad = new FullScreenQuad(aoQuadMaterial);

let aoMesh = null;
let ssaoEnabled = true;

const pmrem = new THREE.PMREMGenerator(renderer);
const roomEnvironment = new RoomEnvironment();
scene.environment = pmrem.fromScene(roomEnvironment, 0.04).texture;
scene.environmentIntensity = 0.5;
roomEnvironment.traverse((node) => {
  if (node.geometry) node.geometry.dispose();
  if (node.material) node.material.dispose();
});
pmrem.dispose();

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.075;
controls.target.set(0, 300, 0);
controls.minDistance = 300;
controls.maxDistance = 12000;
controls.autoRotateSpeed = 0.75;

function activeCamera() {
  return blueprintMode ? orthoCamera : camera;
}

function syncOrthoCamera() {
  const aspect = camera.aspect || 1;
  const distance = camera.position.distanceTo(controls.target);
  const height = 2 * Math.max(1, distance) * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2);
  orthoCamera.left = (-height * aspect) / 2;
  orthoCamera.right = (height * aspect) / 2;
  orthoCamera.top = height / 2;
  orthoCamera.bottom = -height / 2;
  orthoCamera.near = 0.1;
  orthoCamera.far = 20000;
  orthoCamera.position.copy(camera.position);
  orthoCamera.quaternion.copy(camera.quaternion);
  orthoCamera.updateProjectionMatrix();
  orthoCamera.updateMatrixWorld(true);
  return height;
}

function applyLightPreset(name, notify = false) {
  const preset = LIGHT_PRESETS[name] || LIGHT_PRESETS.studio;
  currentLightPreset = LIGHT_PRESETS[name] ? name : "studio";
  scene.environmentIntensity = preset.env;
  ambient.intensity = preset.ambient;
  hemi.intensity = preset.hemi;
  sun.intensity = preset.sun;
  sun.color.setHex(preset.sunColor);
  sun.shadow.radius = preset.shadowRadius;
  fill.intensity = preset.fill;
  fill.color.setHex(preset.fillColor);
  rim.intensity = preset.rim;
  rim.color.setHex(preset.rimColor);
  renderer.toneMappingExposure = preset.exposure;
  scene.fog.color.setHex(preset.fog);
  if (ground?.material) ground.material.opacity = preset.shadow;
  el.stageInner.classList.remove("light-overcast", "light-warm");
  if (preset.className) el.stageInner.classList.add(preset.className);
  el.envPanel?.querySelectorAll("[data-env]").forEach((button) => {
    button.classList.toggle("active", button.dataset.env === currentLightPreset);
  });
  if (notify) toast(`环境光：${name === "overcast" ? "阴天" : name === "warm" ? "暖光" : "工作室"}`);
  renderFrame();
}

const ambient = new THREE.AmbientLight(0xffffff, 0.24);
scene.add(ambient);
const hemi = new THREE.HemisphereLight(0xcfe0ff, 0x101827, 0.38);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffffff, 1.35);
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
sun.shadow.radius = 2;
scene.add(sun);
const fill = new THREE.DirectionalLight(0x9fb6ff, 0.45);
fill.position.set(-1200, 800, -900);
scene.add(fill);
const rim = new THREE.DirectionalLight(0x5eead4, 0.22);
rim.position.set(-800, 400, 1600);
scene.add(rim);

const LIGHT_PRESETS = {
  studio: {
    env: 0.5, ambient: 0.24, hemi: 0.38, sun: 1.35, fill: 0.45, rim: 0.22,
    sunColor: 0xffffff, fillColor: 0x9fb6ff, rimColor: 0x5eead4, exposure: 0.92,
    shadow: 0.32, shadowRadius: 2, fog: 0x07101d, className: "",
  },
  overcast: {
    env: 0.72, ambient: 0.5, hemi: 0.58, sun: 0.62, fill: 0.58, rim: 0.08,
    sunColor: 0xdbe8f3, fillColor: 0x9db9d8, rimColor: 0x93aebf, exposure: 1.02,
    shadow: 0.22, shadowRadius: 5, fog: 0x111a26, className: "light-overcast",
  },
  warm: {
    env: 0.46, ambient: 0.3, hemi: 0.3, sun: 1.22, fill: 0.34, rim: 0.16,
    sunColor: 0xffcf99, fillColor: 0xff9f6b, rimColor: 0xffe0b2, exposure: 0.95,
    shadow: 0.36, shadowRadius: 3, fog: 0x15100d, className: "light-warm",
  },
};
let currentLightPreset = "studio";

const SCENE_PRESETS = {
  none: { label: "无", className: "" },
  room: { label: "室内", className: "scene-room" },
  outdoor: { label: "户外", className: "scene-outdoor" },
  gallery: { label: "展厅", className: "scene-gallery" },
};
let currentScenePreset = "none";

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

function makeContactShadowTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");
  const gradient = ctx.createRadialGradient(128, 128, 10, 128, 128, 124);
  gradient.addColorStop(0, "rgba(0, 0, 0, 0.72)");
  gradient.addColorStop(0.45, "rgba(0, 0, 0, 0.32)");
  gradient.addColorStop(1, "rgba(0, 0, 0, 0)");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 256, 256);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

const contactShadow = new THREE.Mesh(
  new THREE.PlaneGeometry(1, 1),
  new THREE.MeshBasicMaterial({
    map: makeContactShadowTexture(),
    transparent: true,
    opacity: 0.5,
    depthWrite: false,
    toneMapped: false,
  }),
);
contactShadow.rotation.x = -Math.PI / 2;
contactShadow.position.y = -0.4;
contactShadow.raycast = () => {};
contactShadow.renderOrder = 1;
contactShadow.visible = false;
scene.add(contactShadow);

let currentMesh = null;
let stageEnvironment = null;
let ghostMesh = null;
let currentRunId = null;
let optimizedUrl = null;
let optimized3dUrl = null;
let optimized3dSupportUrl = null;
let optimized3dPanelUrl = null;
let optimized3dDensityUrl = null;
let optimized3dVolumeUrl = null;
let optimized3dVolumeMetaUrl = null;
let volumeMesh = null;
let volumeCage = null;
let volumeCap = null;
let volumeTexture = null;
let volumeMeta = null;
let volumeUniforms = null;
let volumeLoading = false;
let volumeThreshold = 0.3;
let volumeOpacity = 0.55;
let volumeSteps = 96;
let volumePalette = "density";
let volumeGradient = true;
let xrayMode = true;
const VOLUME_PALETTE_INDEX = { density: 0, heat: 1, amber: 2 };
let densityHistory = null;
let densityHistoryRun = null;
let processFrame = 0;
let processTimer = null;
let processOpen = false;
let boundaryOverlay = null;
let boundaryReoptimizing = false;
let showingOptimized = false;
let showing3d = false;
// 用户手动切换模型视图的序号；3D 任务完成时据此判断是否还能自动跳到 3D
let modelChoiceEpoch = 0;
let opt3dJobId = null;
let opt3dTimer = null;
let lastReport = null;
let lastParams = null;
let paramEditing = false;
let paramDraft = null;
let paramEditBusy = false;
let paramEditError = "";
let currentView = "model";
let wireframe = false;
let currentTint = undefined;
let viewState = { center: new THREE.Vector3(), dist: 1600, size: new THREE.Vector3(1000, 1000, 1000) };
let blueprintMode = false;
let blueprintReturnView = "model";
let blueprintEdges = null;
let blueprintDimGroup = null;
let blueprintHiddenEdges = null;
let blueprintCenterLines = null;
let sectionScanning = false;
let sectionScanRaf = 0;
let sectionScanStarted = 0;
let sectionScanPhase = 0;

const sectionPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
let sectionEnabled = false;
let sectionRatio = 0.55;
let sectionRange = null;
let sectionAxis = "y";
let sectionCapMesh = null;
let sectionCapSource = null;
let sectionCapKey = "";
let stressField = null;
let stressFieldLoading = null;

const MATERIALS = {
  pine: { label: "原木", color: 0xd9c39a, metalness: 0.05, roughness: 0.62, opacity: 1 },
  metal: { label: "金属", color: 0xb9c2d0, metalness: 0.82, roughness: 0.28, opacity: 1 },
  resin: { label: "树脂", color: 0x8fd3ff, metalness: 0.12, roughness: 0.36, opacity: 0.86 },
};
let currentMaterial = "pine";

function applyClipping(mat) {
  mat.clippingPlanes = sectionEnabled ? [sectionPlane] : [];
  mat.clipShadows = true;
  return mat;
}

/* ---------------- 预览背景环境 ----------------
   这些几何体只属于演示舞台：跟着模型包围盒生成，不参与 STL 导出、
   剖切等分析；切到工程图模式时整体隐藏。 */
function stageMaterial(color, options = {}) {
  return new THREE.MeshStandardMaterial({
    color,
    roughness: 0.88,
    metalness: 0.02,
    ...options,
  });
}

function addStageMesh(group, geometry, material, position, rotation = null) {
  const mesh = new THREE.Mesh(geometry, material);
  mesh.position.set(position[0], position[1], position[2]);
  if (rotation) mesh.rotation.set(rotation[0], rotation[1], rotation[2]);
  mesh.receiveShadow = true;
  mesh.castShadow = false;
  group.add(mesh);
  return mesh;
}

function makePlankTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#3a2b22";
  ctx.fillRect(0, 0, 512, 512);
  const row = 64;
  for (let i = 0; i < 8; i += 1) {
    ctx.fillStyle = i % 2 ? "#3c2c23" : "#473426";
    ctx.fillRect(0, i * row, 512, row);
    ctx.fillStyle = "rgba(18, 12, 9, 0.62)";
    ctx.fillRect(0, i * row, 512, 3);
    const joint = i % 2 ? 150 : 330;
    ctx.fillRect(joint, i * row, 3, row);
    for (let k = 0; k < 12; k += 1) {
      ctx.strokeStyle = `rgba(20, 13, 9, ${0.08 + (k % 3) * 0.03})`;
      ctx.beginPath();
      const y = i * row + 8 + k * 4.4;
      ctx.moveTo(0, y);
      ctx.bezierCurveTo(150, y + 3, 330, y - 3, 512, y + 1);
      ctx.stroke();
    }
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(7, 7);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
  return texture;
}

function buildRoomStage(group, center, size) {
  const spanX = Math.max(size.x, 500);
  const spanZ = Math.max(size.z, 500);
  const spanY = Math.max(size.y, 320);
  const roomW = Math.max(spanX * 3.2, 2200);
  const roomD = Math.max(spanZ * 3.2, 2200);
  const roomH = Math.max(spanY * 2.2, 1400);
  const floorY = 0;
  const backZ = center.z - roomD * 0.55;
  const sideX = center.x - roomW * 0.55;

  const plank = makePlankTexture();
  const floorMat = stageMaterial(0xffffff, { map: plank, roughness: 0.94 });
  const wallMat = stageMaterial(0x323b47, { roughness: 0.92 });
  const wallMat2 = stageMaterial(0x29323d, { roughness: 0.95 });
  const rugMat = stageMaterial(0x513d30, { roughness: 1 });
  const woodMat = stageMaterial(0x60452c, { roughness: 0.7 });
  const frameMat = stageMaterial(0x111820, { roughness: 0.65, metalness: 0.25 });
  const glassMat = stageMaterial(0x58798d, {
    roughness: 0.35, metalness: 0, emissive: 0x29485c, emissiveIntensity: 0.55,
  });

  addStageMesh(
    group,
    new THREE.PlaneGeometry(roomW * 1.8, roomD * 2.2),
    floorMat,
    [center.x, floorY, center.z + roomD * 0.15],
    [-Math.PI / 2, 0, 0],
  );
  addStageMesh(
    group,
    new THREE.PlaneGeometry(Math.max(spanX * 1.95, 720), Math.max(spanZ * 1.95, 720)),
    rugMat,
    [center.x, 0.025, center.z],
    [-Math.PI / 2, 0, 0],
  );
  addStageMesh(
    group,
    new THREE.PlaneGeometry(roomW, roomH),
    wallMat,
    [center.x, roomH / 2, backZ],
    null,
  );
  addStageMesh(
    group,
    new THREE.PlaneGeometry(roomD * 1.25, roomH),
    wallMat2,
    [sideX, roomH / 2, center.z],
    [0, Math.PI / 2, 0],
  );
  addStageMesh(
    group,
    new THREE.BoxGeometry(roomW, 30, 18),
    woodMat,
    [center.x, 15, backZ + 12],
  );

  // 后墙上的窗，给室内一个自然的光源方向。
  const winW = roomW * 0.26;
  const winH = roomH * 0.4;
  const winX = center.x + roomW * 0.08;
  const winY = roomH * 0.6;
  const winZ = backZ + 2;
  addStageMesh(group, new THREE.PlaneGeometry(winW, winH), glassMat, [winX, winY, winZ]);
  const bar = 20;
  addStageMesh(group, new THREE.BoxGeometry(winW + bar * 2, bar, 16), frameMat, [winX, winY + winH / 2, winZ + 7]);
  addStageMesh(group, new THREE.BoxGeometry(winW + bar * 2, bar, 16), frameMat, [winX, winY - winH / 2, winZ + 7]);
  addStageMesh(group, new THREE.BoxGeometry(bar, winH + bar * 2, 16), frameMat, [winX - winW / 2, winY, winZ + 7]);
  addStageMesh(group, new THREE.BoxGeometry(bar, winH + bar * 2, 16), frameMat, [winX + winW / 2, winY, winZ + 7]);
  addStageMesh(group, new THREE.BoxGeometry(bar, winH, 12), frameMat, [winX, winY, winZ + 10]);
  addStageMesh(group, new THREE.BoxGeometry(winW, bar, 12), frameMat, [winX, winY, winZ + 10]);
  addStageMesh(
    group,
    new THREE.BoxGeometry(winW + bar * 3, 26, 70),
    woodMat,
    [winX, winY - winH / 2 - bar, winZ + 32],
  );
  const windowLight = new THREE.PointLight(0xbfd8e6, 0.75, roomW * 0.7, 0);
  windowLight.position.set(winX, winY, winZ + 160);
  group.add(windowLight);

  // 后墙边的矮柜和挂画，补一点“房子里”的尺度感。
  addStageMesh(
    group,
    new THREE.BoxGeometry(roomW * 0.22, 250, 220),
    woodMat,
    [center.x - roomW * 0.27, 125, backZ + 120],
  );
  const artW = roomW * 0.14;
  const artH = roomH * 0.18;
  addStageMesh(
    group,
    new THREE.BoxGeometry(artW + 22, artH + 22, 12),
    frameMat,
    [center.x + roomW * 0.31, roomH * 0.5, backZ + 9],
  );
  addStageMesh(
    group,
    new THREE.PlaneGeometry(artW, artH),
    stageMaterial(0x416775, { roughness: 0.8 }),
    [center.x + roomW * 0.31, roomH * 0.5, backZ + 16],
  );
}

function buildOutdoorStage(group, center, size) {
  const spanX = Math.max(size.x, 500);
  const spanZ = Math.max(size.z, 500);
  const span = Math.max(spanX, spanZ, size.y, 500);
  const groundMat = stageMaterial(0x263528, { roughness: 1 });
  const stoneMat = stageMaterial(0x474a42, { roughness: 0.96 });
  const trunkMat = stageMaterial(0x3b2c22, { roughness: 1 });
  const leafMat = stageMaterial(0x2d5038, { roughness: 1 });
  const hedgeMat = stageMaterial(0x203b2b, { roughness: 1 });
  const rockMat = stageMaterial(0x3f4541, { roughness: 1 });

  const skyMat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    toneMapped: false,
    uniforms: {
      topColor: { value: new THREE.Color(0x0a1624) },
      bottomColor: { value: new THREE.Color(0x536d7d) },
      offset: { value: 1200 },
      exponent: { value: 0.72 },
    },
    vertexShader: `
      varying vec3 vWorld;
      void main() {
        vec4 world = modelMatrix * vec4(position, 1.0);
        vWorld = world.xyz;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 topColor;
      uniform vec3 bottomColor;
      uniform float offset;
      uniform float exponent;
      varying vec3 vWorld;
      void main() {
        float h = normalize(vWorld + vec3(0.0, offset, 0.0)).y;
        gl_FragColor = vec4(mix(bottomColor, topColor, pow(max(h, 0.0), exponent)), 1.0);
      }
    `,
  });
  const sky = new THREE.Mesh(new THREE.SphereGeometry(span * 8, 24, 12), skyMat);
  sky.position.set(center.x, 0, center.z);
  sky.renderOrder = -1;
  group.add(sky);

  addStageMesh(
    group,
    new THREE.PlaneGeometry(span * 3, span * 3),
    groundMat,
    [center.x, -0.5, center.z],
    [-Math.PI / 2, 0, 0],
  );
  addStageMesh(
    group,
    new THREE.BoxGeometry(spanX * 1.7, 10, spanZ * 1.7),
    stoneMat,
    [center.x, -5, center.z],
  );

  // 后方的绿篱给户外一个明确的背景层次，树冠从绿篱上方露出来。
  const hedgeH = span * 0.28;
  const hedgeW = span * 3.1;
  const hedgeZ = center.z - span * 1.05;
  addStageMesh(
    group,
    new THREE.BoxGeometry(hedgeW, hedgeH, span * 0.22),
    hedgeMat,
    [center.x, hedgeH / 2 - 0.5, hedgeZ],
  );
  for (let i = 0; i < 8; i += 1) {
    const x = center.x - hedgeW * 0.5 + (i + 0.5) * (hedgeW / 8);
    const y = hedgeH * (0.86 + (i % 3) * 0.08) - 0.5;
    addStageMesh(
      group,
      new THREE.SphereGeometry(span * (0.1 + (i % 2) * 0.025), 8, 6),
      leafMat,
      [x, y, hedgeZ + (i % 2 ? 18 : -10)],
    );
  }

  // 树都放在模型后方，避免从默认视角挡住家具。
  for (let i = 0; i < 8; i += 1) {
    const angle = Math.PI * 1.04 + (i / 8) * Math.PI * 0.9;
    const radius = span * 1.18 + (i % 3) * span * 0.22;
    const treeH = span * (0.5 + (i % 4) * 0.1);
    const x = center.x + Math.cos(angle) * radius;
    const z = center.z + Math.sin(angle) * radius;
    const y = -0.5;
    addStageMesh(
      group,
      new THREE.CylinderGeometry(treeH * 0.018, treeH * 0.028, treeH * 0.72, 6),
      trunkMat,
      [x, y + treeH * 0.36, z],
    );
    addStageMesh(
      group,
      new THREE.ConeGeometry(treeH * 0.22, treeH * 0.8, 7),
      leafMat,
      [x, y + treeH * 0.68, z],
    );
    addStageMesh(
      group,
      new THREE.ConeGeometry(treeH * 0.15, treeH * 0.58, 7),
      leafMat,
      [x, y + treeH * 0.98, z],
    );
  }

  for (let i = 0; i < 4; i += 1) {
    const angle = Math.PI * 1.5 + i * 0.4;
    const radius = span * 1.1 + (i % 2) * span * 0.2;
    addStageMesh(
      group,
      new THREE.DodecahedronGeometry(span * 0.035, 0),
      rockMat,
      [center.x + Math.cos(angle) * radius, span * 0.018, center.z + Math.sin(angle) * radius],
      [0, i * 0.7, 0],
    );
  }
}

function buildGalleryStage(group, center, size) {
  const spanX = Math.max(size.x, 500);
  const spanZ = Math.max(size.z, 500);
  const spanY = Math.max(size.y, 320);
  const roomW = Math.max(spanX * 3, 2000);
  const roomD = Math.max(spanZ * 3, 2000);
  const roomH = Math.max(spanY * 2.1, 1200);
  const backZ = center.z - roomD * 0.5;
  const sideX = center.x - roomW * 0.5;
  const floorY = -26;

  const floorMat = stageMaterial(0x30343a, { roughness: 0.82 });
  const wallMat = stageMaterial(0x3c424b, { roughness: 0.9 });
  const wallMat2 = stageMaterial(0x30363e, { roughness: 0.92 });
  const platformMat = stageMaterial(0x4a5059, { roughness: 0.78 });
  const panelMat = stageMaterial(0x27323c, { roughness: 0.9 });
  const frameMat = stageMaterial(0x141b22, { roughness: 0.7, metalness: 0.2 });

  addStageMesh(
    group,
    new THREE.PlaneGeometry(roomW * 1.7, roomD * 1.8),
    floorMat,
    [center.x, floorY, center.z + roomD * 0.1],
    [-Math.PI / 2, 0, 0],
  );
  addStageMesh(
    group,
    new THREE.BoxGeometry(spanX * 1.55, 52, spanZ * 1.55),
    platformMat,
    [center.x, floorY + 26, center.z],
  );
  addStageMesh(
    group,
    new THREE.PlaneGeometry(roomW, roomH),
    wallMat,
    [center.x, roomH / 2 + floorY, backZ],
  );
  addStageMesh(
    group,
    new THREE.PlaneGeometry(roomD * 1.2, roomH),
    wallMat2,
    [sideX, roomH / 2 + floorY, center.z],
    [0, Math.PI / 2, 0],
  );

  const panelW = roomW * 0.56;
  const panelH = roomH * 0.48;
  addStageMesh(
    group,
    new THREE.BoxGeometry(panelW + 30, panelH + 30, 14),
    frameMat,
    [center.x, roomH * 0.5 + floorY, backZ + 9],
  );
  addStageMesh(
    group,
    new THREE.PlaneGeometry(panelW, panelH),
    panelMat,
    [center.x, roomH * 0.5 + floorY, backZ + 17],
  );
  addStageMesh(
    group,
    new THREE.BoxGeometry(panelW * 0.96, 8, 10),
    stageMaterial(0x3f6170, { roughness: 0.6 }),
    [center.x, roomH * 0.5 + floorY - panelH * 0.28, backZ + 24],
  );
}

function disposeStageEnvironment() {
  if (!stageEnvironment) return;
  scene.remove(stageEnvironment);
  const materials = new Set();
  const textures = new Set();
  stageEnvironment.traverse((node) => {
    if (node.geometry) node.geometry.dispose();
    if (node.material) {
      const list = Array.isArray(node.material) ? node.material : [node.material];
      list.forEach((material) => {
        materials.add(material);
        if (material.map) textures.add(material.map);
        if (material.emissiveMap) textures.add(material.emissiveMap);
      });
    }
  });
  materials.forEach((material) => material.dispose());
  textures.forEach((texture) => texture.dispose());
  stageEnvironment = null;
}

function rebuildStageEnvironment() {
  disposeStageEnvironment();
  if (currentScenePreset === "none" || !currentMesh) return;
  currentMesh.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(currentMesh);
  if (box.isEmpty()) return;
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const group = new THREE.Group();
  group.name = "stage-environment";
  if (currentScenePreset === "room") buildRoomStage(group, center, size);
  else if (currentScenePreset === "outdoor") buildOutdoorStage(group, center, size);
  else if (currentScenePreset === "gallery") buildGalleryStage(group, center, size);
  if (currentScenePreset === "outdoor") {
    const span = Math.max(size.x, size.z, size.y, 500);
    camera.far = Math.max(camera.far, span * 20);
    camera.updateProjectionMatrix();
  }
  scene.add(group);
  stageEnvironment = group;
  stageEnvironment.visible = !blueprintMode && currentView !== "volume";
}

function applyScenePreset(name, notify = false) {
  const preset = SCENE_PRESETS[name] || SCENE_PRESETS.none;
  currentScenePreset = SCENE_PRESETS[name] ? name : "none";
  el.stageInner.classList.remove("scene-room", "scene-outdoor", "scene-gallery");
  if (preset.className) el.stageInner.classList.add(preset.className);
  grid.visible = currentScenePreset === "none";
  ground.visible = currentScenePreset === "none";
  el.envPanel?.querySelectorAll("[data-scene]").forEach((button) => {
    button.classList.toggle("active", button.dataset.scene === currentScenePreset);
  });
  rebuildStageEnvironment();
  if (notify) toast(`背景环境：${preset.label}`);
  renderFrame();
}

const WOOD_FUNCTIONS = `
  float wfHash(vec3 p) {
    p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
  }
  float wfNoise(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(mix(wfHash(i + vec3(0,0,0)), wfHash(i + vec3(1,0,0)), f.x),
          mix(wfHash(i + vec3(0,1,0)), wfHash(i + vec3(1,1,0)), f.x), f.y),
      mix(mix(wfHash(i + vec3(0,0,1)), wfHash(i + vec3(1,0,1)), f.x),
          mix(wfHash(i + vec3(0,1,1)), wfHash(i + vec3(1,1,1)), f.x), f.y), f.z
    );
  }
  float wfFbm(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
      v += a * wfNoise(p);
      p *= 2.02;
      a *= 0.5;
    }
    return v;
  }
`;

function applyWoodGrain(mat) {
  mat.onBeforeCompile = (shader) => {
    let frag = shader.fragmentShader;
    frag = frag.replace(
      "#include <color_fragment>",
      `#include <color_fragment>
      vec3 wp = vWoodPos * 0.012;
      float grainNoise = wfFbm(wp);
      float warp = wfFbm(wp * 2.3 + vec3(0.0, 1.7, 0.0));
      float bands = 0.5 + 0.5 * sin((vWoodPos.x * 0.35 + vWoodPos.z * 0.08) * 0.10 + warp * 7.0);
      float rings = smoothstep(0.70, 0.96, bands);
      float tone = 0.94 - 0.16 * rings + 0.03 * (grainNoise - 0.5);
      diffuseColor.rgb *= vec3(tone, tone * 0.97, tone * 0.88);`,
    );
    frag = frag.replace(
      "#include <roughnessmap_fragment>",
      `#include <roughnessmap_fragment>
      roughnessFactor = clamp(roughnessFactor + (grainNoise - 0.5) * 0.12, 0.0, 1.0);`,
    );
    shader.vertexShader = `varying vec3 vWoodPos;\n${shader.vertexShader.replace(
      "#include <begin_vertex>",
      "#include <begin_vertex>\n  vWoodPos = position;",
    )}`;
    shader.fragmentShader = `varying vec3 vWoodPos;\n${WOOD_FUNCTIONS}\n${frag}`;
  };
  mat.customProgramCacheKey = () => "woodflow-wood-v1";
}

function meshMaterial(tint) {
  const m = MATERIALS[currentMaterial] || MATERIALS.pine;
  const mat = new THREE.MeshStandardMaterial({
    color: tint ?? m.color,
    metalness: m.metalness,
    roughness: m.roughness,
    transparent: m.opacity < 1,
    opacity: m.opacity,
    vertexColors: false,
    envMapIntensity: currentMaterial === "metal" ? 1.0 : 0.72,
  });
  applyClipping(mat);
  if (currentMaterial === "pine" && tint === undefined) applyWoodGrain(mat);
  mat.wireframe = wireframe;
  if (tint === 0x5eead4) {
    mat.emissive = new THREE.Color(0x0b4a44);
    mat.emissiveIntensity = 0.45;
  }
  return mat;
}

function showNormalMaterial() {
  if (!currentMesh) return;
  currentMesh.material.dispose();
  currentMesh.material = meshMaterial(currentTint);
  currentMesh.renderOrder = 0;
}

function applyXrayMaterial() {
  if (!currentMesh) return;
  currentMesh.material.dispose();
  // 半透明琥珀木壳：不写深度，只提供轮廓与环境反射，让内部密度体可见。
  const mat = new THREE.MeshStandardMaterial({
    color: 0xc98a52,
    metalness: 0.02,
    roughness: 0.34,
    transparent: true,
    opacity: 0.10,
    depthWrite: false,
    side: THREE.FrontSide,
    blending: THREE.NormalBlending,
    envMapIntensity: 0.9,
  });
  applyClipping(mat);
  mat.emissive = new THREE.Color(0x6b2f0c);
  mat.emissiveIntensity = 0.55;
  mat.wireframe = wireframe;
  currentMesh.material = mat;
  currentMesh.renderOrder = 9;
}

function disposeBlueprintAnnotations() {
  for (const obj of [blueprintHiddenEdges, blueprintCenterLines, blueprintDimGroup]) {
    if (!obj) continue;
    obj.removeFromParent();
    obj.traverse((node) => {
      if (node.isCSS2DObject) node.element?.remove();
      if (node.geometry) node.geometry.dispose();
      if (node.material) node.material.dispose();
    });
  }
  blueprintHiddenEdges = null;
  blueprintCenterLines = null;
  blueprintDimGroup = null;
  if (labelRenderer?.domElement) labelRenderer.domElement.classList.add("hidden");
  if (el.blueprintSheet) {
    el.blueprintSheet.classList.add("hidden");
    el.blueprintSheet.setAttribute("hidden", "");
    el.blueprintSheet.setAttribute("aria-hidden", "true");
  }
}

function disposeBlueprintEdges() {
  if (blueprintEdges) {
    blueprintEdges.removeFromParent();
    blueprintEdges.geometry.dispose();
    blueprintEdges.material.dispose();
    blueprintEdges = null;
  }
  disposeBlueprintAnnotations();
}

function blueprintLineMaterial(color, opacity = 0.9, dashed = false) {
  const mat = dashed
    ? new THREE.LineDashedMaterial({
      color, transparent: true, opacity, toneMapped: false,
      dashSize: 12, gapSize: 7, depthTest: false, depthWrite: false,
    })
    : new THREE.LineBasicMaterial({
      color, transparent: true, opacity, toneMapped: false,
      depthTest: false, depthWrite: false,
    });
  mat.clippingPlanes = sectionEnabled ? [sectionPlane] : [];
  mat.clipShadows = true;
  return mat;
}

function addBlueprintLine(group, points, material) {
  const geometry = new THREE.BufferGeometry().setFromPoints(points);
  const line = new THREE.Line(geometry, material);
  line.renderOrder = 3;
  line.raycast = () => {};
  group.add(line);
  return line;
}

function addDimensionLabel(group, position, text) {
  const node = document.createElement("div");
  node.className = "blueprint-dim-label";
  node.textContent = text;
  const label = new CSS2DObject(node);
  label.position.copy(position);
  group.add(label);
}

function buildBlueprintAnnotations() {
  if (!currentMesh) return;
  disposeBlueprintAnnotations();
  currentMesh.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(currentMesh);
  if (box.isEmpty()) return;
  const min = box.min;
  const max = box.max;
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const pad = Math.max(24, Math.max(size.x, size.z, size.y) * 0.05);
  const group = new THREE.Group();
  group.name = "blueprint-dimensions";
  scene.add(group);
  blueprintDimGroup = group;

  const dimMat = blueprintLineMaterial(0x93c5fd, 0.82);
  const tickMat = blueprintLineMaterial(0x93c5fd, 0.62);
  const widthY = min.y - pad;
  const frontZ = max.z + pad;
  const rightX = max.x + pad;

  // 长度尺寸：沿 X，置于模型前下方
  addBlueprintLine(group, [
    new THREE.Vector3(min.x, widthY, frontZ),
    new THREE.Vector3(max.x, widthY, frontZ),
  ], dimMat);
  addBlueprintLine(group, [
    new THREE.Vector3(min.x, widthY - pad * 0.28, frontZ),
    new THREE.Vector3(min.x, widthY + pad * 0.28, frontZ),
  ], tickMat);
  addBlueprintLine(group, [
    new THREE.Vector3(max.x, widthY - pad * 0.28, frontZ),
    new THREE.Vector3(max.x, widthY + pad * 0.28, frontZ),
  ], tickMat);
  addDimensionLabel(group, new THREE.Vector3(center.x, widthY - pad * 0.42, frontZ), `L ${Math.round(size.x)} mm`);

  // 深度尺寸：沿 Z，置于模型右下方
  addBlueprintLine(group, [
    new THREE.Vector3(rightX, widthY, min.z),
    new THREE.Vector3(rightX, widthY, max.z),
  ], dimMat);
  addBlueprintLine(group, [
    new THREE.Vector3(rightX - pad * 0.28, widthY, min.z),
    new THREE.Vector3(rightX + pad * 0.28, widthY, min.z),
  ], tickMat);
  addBlueprintLine(group, [
    new THREE.Vector3(rightX - pad * 0.28, widthY, max.z),
    new THREE.Vector3(rightX + pad * 0.28, widthY, max.z),
  ], tickMat);
  addDimensionLabel(group, new THREE.Vector3(rightX + pad * 0.36, widthY - pad * 0.42, center.z), `D ${Math.round(size.z)} mm`);

  // 高度尺寸：沿 Y，置于模型右前方
  addBlueprintLine(group, [
    new THREE.Vector3(rightX, min.y, frontZ),
    new THREE.Vector3(rightX, max.y, frontZ),
  ], dimMat);
  addBlueprintLine(group, [
    new THREE.Vector3(rightX - pad * 0.28, min.y, frontZ),
    new THREE.Vector3(rightX + pad * 0.28, min.y, frontZ),
  ], tickMat);
  addBlueprintLine(group, [
    new THREE.Vector3(rightX - pad * 0.28, max.y, frontZ),
    new THREE.Vector3(rightX + pad * 0.28, max.y, frontZ),
  ], tickMat);
  addDimensionLabel(group, new THREE.Vector3(rightX + pad * 0.32, center.y, frontZ + pad * 0.3), `H ${Math.round(size.y)} mm`);

  // 隐藏线：把边线做虚线并关闭深度测试，形成技术图里穿透表面的虚线层。
  const hiddenGeo = new THREE.EdgesGeometry(currentMesh.geometry, 18);
  hiddenGeo.applyMatrix4(currentMesh.matrixWorld);
  blueprintHiddenEdges = new THREE.LineSegments(hiddenGeo, blueprintLineMaterial(0x7dd3fc, 0.2, true));
  blueprintHiddenEdges.computeLineDistances();
  blueprintHiddenEdges.renderOrder = 2;
  blueprintHiddenEdges.raycast = () => {};
  scene.add(blueprintHiddenEdges);

  // 中心线：顶面中心十字，点划线用短虚线近似。
  const topY = max.y + Math.max(2, pad * 0.08);
  const halfX = size.x / 2 + pad;
  const halfZ = size.z / 2 + pad;
  blueprintCenterLines = new THREE.Group();
  const centerMat = blueprintLineMaterial(0x67e8f9, 0.55, true);
  const crossX = addBlueprintLine(blueprintCenterLines, [
    new THREE.Vector3(center.x - halfX, topY, center.z),
    new THREE.Vector3(center.x + halfX, topY, center.z),
  ], centerMat);
  const crossZ = addBlueprintLine(blueprintCenterLines, [
    new THREE.Vector3(center.x, topY, center.z - halfZ),
    new THREE.Vector3(center.x, topY, center.z + halfZ),
  ], centerMat);
  crossX.computeLineDistances();
  crossZ.computeLineDistances();
  blueprintCenterLines.renderOrder = 4;
  scene.add(blueprintCenterLines);

  labelRenderer.domElement.classList.remove("hidden");
  renderFrame();
}

function updateBlueprintSheet() {
  if (!blueprintMode || !currentMesh) return;
  if (el.blueprintSheet) {
    el.blueprintSheet.classList.remove("hidden");
    el.blueprintSheet.removeAttribute("hidden");
    el.blueprintSheet.setAttribute("aria-hidden", "false");
  }
  const box = new THREE.Box3().setFromObject(currentMesh);
  if (box.isEmpty()) return;
  const size = box.getSize(new THREE.Vector3());
  const stageWidth = el.canvas.clientWidth || 1;
  const orthoWidth = Math.max(1, orthoCamera.right - orthoCamera.left);
  const pxPerMm = stageWidth / orthoWidth;
  const scaleTarget = 118;
  const niceScales = [25, 50, 100, 200, 300, 500, 1000, 2000];
  const nice = niceScales.reduce((best, candidate) => (
    Math.abs(candidate * pxPerMm - scaleTarget) < Math.abs(best * pxPerMm - scaleTarget)
      ? candidate
      : best
  ), niceScales[0]);
  if (el.bpScaleTrack) {
    el.bpScaleTrack.style.flex = `0 0 ${Math.min(170, Math.max(42, nice * pxPerMm))}px`;
  }
  if (el.bpScaleText) el.bpScaleText.textContent = `${nice} mm`;
  if (el.bpScale) el.bpScale.textContent = `1 : ${Math.max(1, Math.round(1 / Math.max(pxPerMm, 0.0001)))}`;
  if (el.bpDims) el.bpDims.textContent = `${Math.round(size.x)} × ${Math.round(size.z)} × ${Math.round(size.y)}`;
  if (el.bpTitle) el.bpTitle.textContent = showingOptimized ? "2.5D 面板 · 拓扑优化" : "承重结构 · 原模型";
  if (el.bpNumber) {
    const number = String(currentRunId || "WF").replace(/[^0-9A-Za-z]/g, "").slice(-10) || "WF";
    el.bpNumber.textContent = `WF-${number}`;
  }
  if (el.bpDate) el.bpDate.textContent = new Date().toISOString().slice(0, 10);
}

function applyBlueprintVisual() {
  if (!currentMesh) return;
  currentMesh.material.dispose();
  const mat = new THREE.MeshStandardMaterial({
    color: 0xeaf7ff,
    metalness: 0.02,
    roughness: 0.86,
    emissive: 0x0b2a42,
    emissiveIntensity: 0.18,
  });
  mat.clippingPlanes = sectionEnabled ? [sectionPlane] : [];
  mat.clipShadows = true;
  currentMesh.material = mat;
  if (blueprintEdges?.parent !== currentMesh) {
    const edgeMat = new THREE.LineBasicMaterial({
      color: 0x22d3ee,
      transparent: true,
      opacity: 1,
      toneMapped: false,
    });
    edgeMat.clippingPlanes = sectionEnabled ? [sectionPlane] : [];
    edgeMat.polygonOffset = true;
    edgeMat.polygonOffsetFactor = -1;
    edgeMat.polygonOffsetUnits = -1;
    blueprintEdges = new THREE.LineSegments(new THREE.EdgesGeometry(currentMesh.geometry, 18), edgeMat);
    blueprintEdges.renderOrder = 1;
    blueprintEdges.raycast = () => {};
    currentMesh.add(blueprintEdges);
  }
  buildBlueprintAnnotations();
  updateBlueprintSheet();
  renderFrame();
}

function setBlueprintMode(on, restore = true) {
  if (on && !currentMesh) {
    toast("先生成或载入一个模型，再使用工程图模式");
    return;
  }
  if (blueprintMode === Boolean(on)) return;
  if (on && wireframe) {
    wireframe = false;
    el.wireBtn.classList.remove("active");
  }
  if (on && currentView !== "model") {
    blueprintReturnView = currentView;
    switchView("model");
  }
  blueprintMode = Boolean(on);
  el.stageInner.classList.toggle("blueprint-mode", blueprintMode);
  el.blueprintBtn.classList.toggle("active", blueprintMode);
  if (blueprintMode) {
    hideStressProbe();
    syncOrthoCamera();
    applyBlueprintVisual();
    return;
  }
  disposeBlueprintEdges();
  if (!restore) {
    showNormalMaterial();
    renderFrame();
    return;
  }
  if (blueprintReturnView === "stress" && stressViewGuardMessage() === "") {
    blueprintReturnView = "model";
    showTab("stress", currentRunId);
    return;
  }
  blueprintReturnView = "model";
  if (currentView === "stress" && stressFieldUsable()) applyStressColors(true);
  else showNormalMaterial();
  renderFrame();
}

/* ---- 应力表面着色：只使用 2.5D 面板真实相对 Mises 场，原模型不再绘制示意 ---- */
function disposeStressField() {
  if (stressField?.texture) stressField.texture.dispose();
  stressField = null;
  stressFieldLoading = null;
}

async function ensureStressField(runId) {
  if (!runId || !lastReport?.optimize?.stress_field_bin) return null;
  if (stressField?.runId === runId) return stressField;
  if (stressFieldLoading?.runId === runId) return stressFieldLoading.promise;

  const promise = (async () => {
    const metaRes = await fetch(cacheBust(`/runs/${runId}/optimize/stress_field.json`));
    if (!metaRes.ok) throw new Error("没有应力场元数据");
    const meta = await metaRes.json();
    const binRes = await fetch(cacheBust(`/runs/${runId}/optimize/stress_field.bin`));
    if (!binRes.ok) throw new Error("没有应力场二进制");
    const bytes = new Uint8Array(await binRes.arrayBuffer());
    const ny = Number(meta.shape?.[0]);
    const nx = Number(meta.shape?.[1]);
    if (!nx || !ny || bytes.length !== nx * ny) throw new Error("应力场尺寸与元数据不一致");
    const texture = new THREE.DataTexture(bytes, nx, ny, THREE.RedFormat, THREE.UnsignedByteType);
    texture.minFilter = THREE.LinearFilter;
    texture.magFilter = THREE.LinearFilter;
    texture.wrapS = THREE.ClampToEdgeWrapping;
    texture.wrapT = THREE.ClampToEdgeWrapping;
    texture.unpackAlignment = 1;
    texture.flipY = false;
    texture.needsUpdate = true;
    if (stressField?.texture) stressField.texture.dispose();
    stressField = { runId, meta, texture, bytes, nx, ny };
    return stressField;
  })();

  stressFieldLoading = { runId, promise };
  try {
    return await promise;
  } catch {
    disposeStressField();
    return null;
  } finally {
    if (stressFieldLoading?.promise === promise) stressFieldLoading = null;
  }
}

function stressFieldAvailable() {
  return Boolean(
    lastReport?.optimize?.stress_field_bin &&
      optimizedUrl &&
      optimizedUrl.includes("optimized_panel.stl"),
  );
}

function stressFieldUsable() {
  return Boolean(stressField && showingOptimized && currentMesh && stressFieldAvailable());
}

const probeRaycaster = new THREE.Raycaster();
const probePointer = new THREE.Vector2();
const probeLocal = new THREE.Vector3();

function hideStressProbe() {
  if (el.stressProbe) el.stressProbe.classList.add("hidden");
}

function updateStressProbe(event) {
  if (currentView !== "stress" || blueprintMode || !stressFieldUsable() || stressField?.runId !== currentRunId) {
    hideStressProbe();
    return;
  }
  const rect = renderer.domElement.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  probePointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
  probePointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
  probeRaycaster.setFromCamera(probePointer, camera);
  const hits = probeRaycaster.intersectObject(currentMesh, false);
  if (!hits.length) {
    hideStressProbe();
    return;
  }
  const domain = stressField.meta?.domain_mm;
  if (!domain || domain.length !== 2) {
    hideStressProbe();
    return;
  }
  probeLocal.copy(hits[0].point);
  currentMesh.worldToLocal(probeLocal);
  const u = THREE.MathUtils.clamp(probeLocal.x / domain[0] + 0.5, 0, 0.999999);
  const v = THREE.MathUtils.clamp(probeLocal.y / domain[1] + 0.5, 0, 0.999999);
  const ix = Math.floor(u * stressField.nx);
  const iy = Math.floor(v * stressField.ny);
  const value = Math.round((stressField.bytes[iy * stressField.nx + ix] / 255) * 100);
  if (el.stressProbe && el.stressProbeValue) {
    const host = el.stageInner?.getBoundingClientRect();
    el.stressProbeValue.textContent = `${value}%`;
    el.stressProbe.style.left = `${event.clientX - (host?.left || 0)}px`;
    el.stressProbe.style.top = `${event.clientY - (host?.top || 0)}px`;
    el.stressProbe.classList.remove("hidden");
  }
}

function stressViewGuardMessage() {
  if (!optimizedUrl) return "原模型没有真实应力场，请先运行拓扑优化，再切到 2.5D 面板查看";
  if (!stressFieldAvailable()) return "当前结果没有可用的应力场，请重新运行 2.5D 拓扑优化";
  if (!showingOptimized) return "请切到 2.5D 面板查看真实应力场";
  return "";
}

function preparePanelStressUv(mesh, meta) {
  const geo = mesh.geometry;
  const pos = geo.getAttribute("position");
  const domain = meta?.domain_mm;
  if (!pos || !domain || domain.length !== 2) return false;
  const uv = new Float32Array(pos.count * 2);
  for (let i = 0; i < pos.count; i += 1) {
    uv[i * 2] = THREE.MathUtils.clamp(pos.getX(i) / domain[0] + 0.5, 0, 1);
    uv[i * 2 + 1] = THREE.MathUtils.clamp(pos.getY(i) / domain[1] + 0.5, 0, 1);
  }
  geo.setAttribute("stressUv", new THREE.BufferAttribute(uv, 2));
  return true;
}

function paintStressVertices(mesh) {
  if (!stressFieldUsable() || !preparePanelStressUv(mesh, stressField.meta)) {
    showNormalMaterial();
    return;
  }
  const mat = new THREE.MeshStandardMaterial({ metalness: 0.12, roughness: 0.62, envMapIntensity: 0.45 });
  mat.toneMapped = false;
  applyClipping(mat);
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uStress = { value: stressField.texture };
    shader.vertexShader = `varying vec2 vStressUv;
      attribute vec2 stressUv;
      ${shader.vertexShader.replace(
        "#include <begin_vertex>",
        "#include <begin_vertex>\n  vStressUv = stressUv;",
      )}`;
    shader.fragmentShader = `
      varying vec2 vStressUv;
      uniform sampler2D uStress;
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
        diffuseColor.rgb = turbo(texture2D(uStress, vStressUv).r);`,
      )}`;
  };
  mat.customProgramCacheKey = () => "woodflow-stress-v3";
  mat.wireframe = wireframe;
  mesh.material.dispose();
  mesh.material = mat;
}

function applyStressColors(on) {
  if (!currentMesh) return;
  if (on && stressFieldUsable()) paintStressVertices(currentMesh);
  else {
    showNormalMaterial();
    hideStressProbe();
  }
  renderFrame();
}

function disposeSSAOMesh() {
  if (!aoMesh) return;
  aoMesh.removeFromParent();
  aoMesh.material.dispose();
  aoMesh = null;
}

function syncSSAOMesh() {
  if (!ssaoEnabled || blueprintMode || currentView === "volume" || !currentMesh || !currentMesh.visible) {
    if (aoRenderer?.domElement) aoRenderer.domElement.classList.add("hidden");
    return false;
  }
  if (!aoMesh || aoMesh.geometry !== currentMesh.geometry) {
    disposeSSAOMesh();
    aoMesh = new THREE.Mesh(currentMesh.geometry, new THREE.MeshBasicMaterial());
    aoMesh.matrixAutoUpdate = false;
    aoMesh.frustumCulled = false;
    aoMesh.raycast = () => {};
    aoScene.add(aoMesh);
  }
  currentMesh.updateMatrixWorld(true);
  aoMesh.matrix.copy(currentMesh.matrixWorld);
  aoMesh.matrixWorldNeedsUpdate = true;
  aoRenderer.domElement.classList.remove("hidden");
  return true;
}

function renderSSAOOverlay() {
  if (!syncSSAOMesh()) return;
  camera.updateMatrixWorld(true);
  aoRenderer.setRenderTarget(aoDepthTarget);
  aoRenderer.setClearColor(0xffffff, 1);
  aoRenderer.clear();
  aoScene.overrideMaterial = aoDepthMaterial;
  aoRenderer.render(aoScene, camera);
  aoScene.overrideMaterial = null;

  const uniforms = aoQuadMaterial.uniforms;
  uniforms.cameraNear.value = camera.near;
  uniforms.cameraFar.value = camera.far;
  aoRenderer.setRenderTarget(null);
  aoRenderer.setClearColor(0xffffff, 1);
  aoRenderer.clear();
  aoQuad.render(aoRenderer);
}

function setSSAOEnabled(on) {
  ssaoEnabled = Boolean(on);
  if (el.ssaoToggle) el.ssaoToggle.checked = ssaoEnabled;
  if (!ssaoEnabled && aoRenderer?.domElement) aoRenderer.domElement.classList.add("hidden");
  renderFrame();
}

function updateContactShadow() {
  if (!currentMesh) {
    contactShadow.visible = false;
    return;
  }
  currentMesh.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(currentMesh);
  if (box.isEmpty()) {
    contactShadow.visible = false;
    return;
  }
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  contactShadow.visible = !blueprintMode && currentMesh.visible;
  contactShadow.position.set(center.x, box.min.y + 0.04, center.z);
  contactShadow.scale.set(Math.max(1, size.x * 1.35), Math.max(1, size.z * 1.35), 1);
  contactShadow.material.opacity = LIGHT_PRESETS[currentLightPreset]?.shadow === 0.22 ? 0.34 : 0.5;
}

function renderFrame() {
  const cameraForFrame = activeCamera();
  if (blueprintMode) syncOrthoCamera();
  if (stageEnvironment) stageEnvironment.visible = !blueprintMode && currentView !== "volume";
  renderer.render(scene, cameraForFrame);
  updateContactShadow();
  renderSSAOOverlay();
  if (blueprintMode) {
    updateBlueprintSheet();
    labelRenderer.setSize(el.canvas.clientWidth || 1, el.canvas.clientHeight || 1);
    labelRenderer.render(scene, cameraForFrame);
    labelRenderer.domElement.classList.remove("hidden");
  } else if (labelRenderer?.domElement) {
    labelRenderer.domElement.classList.add("hidden");
  }
}

function resize() {
  const w = el.canvas.clientWidth || 800;
  const h = el.canvas.clientHeight || 600;
  renderer.setSize(w, h, true);
  const aoW = Math.max(1, Math.round(w * 0.7));
  const aoH = Math.max(1, Math.round(h * 0.7));
  aoRenderer.setSize(aoW, aoH, false);
  aoDepthTarget.setSize(aoW, aoH);
  aoQuadMaterial.uniforms.resolution.value.set(aoW, aoH);
  labelRenderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  if (blueprintMode) syncOrthoCamera();
  renderFrame();
}
window.addEventListener("resize", resize);
if (window.ResizeObserver) {
  new ResizeObserver(() => resize()).observe(el.canvas);
}

function tick() {
  requestAnimationFrame(tick);
  controls.update();
  renderFrame();
}

function frameObject(object) {
  const objects = Array.isArray(object) ? object.filter(Boolean) : [object];
  if (!objects.length) return;
  const box = new THREE.Box3();
  for (const item of objects) box.expandByObject(item);
  if (box.isEmpty()) return;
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
  rebuildStageEnvironment();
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

function refreshSectionRange() {
  if (!currentMesh) {
    sectionRange = null;
    return;
  }
  currentMesh.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(currentMesh);
  if (box.isEmpty()) {
    sectionRange = null;
    return;
  }
  const size = box.getSize(new THREE.Vector3());
  // 扁平 2.5D 面板沿长度方向竖切，避免水平切在俯视时看不出变化；高件仍水平切。
  sectionAxis = size.y < Math.max(size.x, size.z) * 0.35 ? "x" : "y";
  sectionRange = sectionAxis === "x"
    ? { min: box.min.x, max: box.max.x }
    : { min: box.min.y, max: box.max.y };
  if (el.sectionAxisLabel) el.sectionAxisLabel.textContent = sectionAxis === "x" ? "位置" : "高度";
  if (el.sectionHint) {
    el.sectionHint.textContent = sectionAxis === "x"
      ? "沿竖直面切开面板，检查内部拓扑；仅影响显示，不改变导出网格。"
      : "沿水平面切开模型，检查内部结构；仅影响显示，不改变导出网格。";
  }
}

function applySectionToMaterials() {
  for (const mesh of [currentMesh, ghostMesh]) {
    if (!mesh) continue;
    const materials = Array.isArray(mesh.material) ? [...mesh.material] : [mesh.material];
    for (const child of mesh.children || []) {
      if (child.material) materials.push(child.material);
    }
    for (const mat of materials) {
      if (!mat) continue;
      mat.clippingPlanes = sectionEnabled ? [sectionPlane] : [];
      mat.clipShadows = true;
      mat.needsUpdate = true;
    }
  }
  for (const group of [blueprintHiddenEdges, blueprintCenterLines, blueprintDimGroup]) {
    if (!group) continue;
    group.traverse((node) => {
      if (!node.material) return;
      node.material.clippingPlanes = sectionEnabled ? [sectionPlane] : [];
      node.material.needsUpdate = true;
    });
  }
}

function disposeSectionCapMesh() {
  if (sectionCapMesh) {
    scene.remove(sectionCapMesh);
    sectionCapMesh.geometry.dispose();
    sectionCapMesh.material.dispose();
    sectionCapMesh = null;
  }
  sectionCapSource = null;
  sectionCapKey = "";
}

function ensureSectionCapMesh() {
  if (sectionCapMesh) return sectionCapMesh;
  const mat = new THREE.MeshStandardMaterial({
    color: 0x4f8aa8,
    metalness: 0.18,
    roughness: 0.5,
    envMapIntensity: 0.7,
    side: THREE.DoubleSide,
  });
  sectionCapMesh = new THREE.Mesh(new THREE.BufferGeometry(), mat);
  sectionCapMesh.renderOrder = 2;
  sectionCapMesh.visible = false;
  sectionCapMesh.frustumCulled = false;
  scene.add(sectionCapMesh);
  return sectionCapMesh;
}

function sectionBasis() {
  if (sectionAxis === "x") {
    return {
      origin: (cut) => new THREE.Vector3(cut, 0, 0),
      u: new THREE.Vector3(0, 1, 0),
      v: new THREE.Vector3(0, 0, -1),
      n: new THREE.Vector3(-1, 0, 0),
    };
  }
  return {
    origin: (cut) => new THREE.Vector3(0, cut, 0),
    u: new THREE.Vector3(0, 0, 1),
    v: new THREE.Vector3(-1, 0, 0),
    n: new THREE.Vector3(0, -1, 0),
  };
}

function loopArea(loop) {
  let sum = 0;
  for (let i = 0, j = loop.length - 1; i < loop.length; j = i++) {
    sum += loop[j][0] * loop[i][1] - loop[i][0] * loop[j][1];
  }
  return sum * 0.5;
}

function pointInLoop(point, loop) {
  const [px, py] = point;
  let inside = false;
  for (let i = 0, j = loop.length - 1; i < loop.length; j = i++) {
    const [xi, yi] = loop[i];
    const [xj, yj] = loop[j];
    if ((yi > py) !== (yj > py) && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) {
      inside = !inside;
    }
  }
  return inside;
}

// 用三角形与剖切面的交线缝合出截面轮廓，再三角化；不依赖 stencil，切口是真实实心面。
function buildSectionCapGeometry(cut) {
  if (!currentMesh) return null;
  const geo = currentMesh.geometry;
  const pos = geo.getAttribute("position");
  if (!pos) return null;
  currentMesh.updateMatrixWorld(true);
  const world = currentMesh.matrixWorld;
  const basis = sectionBasis();
  const hitEps = 1e-4;
  const segments = [];
  const index = geo.getIndex();
  const triCount = index ? index.count / 3 : pos.count / 3;
  const a = new THREE.Vector3();
  const b = new THREE.Vector3();
  const c = new THREE.Vector3();

  const addHit = (p, q, dp, dq, hits) => {
    if (Math.abs(dp - dq) < 1e-9) return;
    if (Math.abs(dp) < hitEps) hits.push(p.clone());
    else if (Math.abs(dq) < hitEps) hits.push(q.clone());
    else if (dp * dq < 0) hits.push(p.clone().lerp(q, dp / (dp - dq)));
  };

  for (let t = 0; t < triCount; t += 1) {
    const ia = index ? index.getX(t * 3) : t * 3;
    const ib = index ? index.getX(t * 3 + 1) : t * 3 + 1;
    const ic = index ? index.getX(t * 3 + 2) : t * 3 + 2;
    a.fromBufferAttribute(pos, ia).applyMatrix4(world);
    b.fromBufferAttribute(pos, ib).applyMatrix4(world);
    c.fromBufferAttribute(pos, ic).applyMatrix4(world);
    const da = sectionPlane.distanceToPoint(a);
    const db = sectionPlane.distanceToPoint(b);
    const dc = sectionPlane.distanceToPoint(c);
    if (Math.abs(da) < hitEps && Math.abs(db) < hitEps && Math.abs(dc) < hitEps) continue;
    const hits = [];
    addHit(a, b, da, db, hits);
    addHit(b, c, db, dc, hits);
    addHit(c, a, dc, da, hits);
    const unique = [];
    for (const p of hits) {
      if (!unique.some((q) => q.distanceToSquared(p) < 1e-6)) unique.push(p);
    }
    if (unique.length < 2) continue;
    let p0 = unique[0];
    let p1 = unique[1];
    let best = p0.distanceToSquared(p1);
    for (let i = 0; i < unique.length; i += 1) {
      for (let j = i + 1; j < unique.length; j += 1) {
        const d = unique[i].distanceToSquared(unique[j]);
        if (d > best) {
          best = d;
          p0 = unique[i];
          p1 = unique[j];
        }
      }
    }
    if (best < 1e-6) continue;
    segments.push({
      a: { u: p0.dot(basis.u), v: p0.dot(basis.v) },
      b: { u: p1.dot(basis.u), v: p1.dot(basis.v) },
    });
  }

  if (!segments.length) return null;
  const quantum = 1e-3;
  const nodes = new Map();
  const edges = [];
  const keyOf = (p) => `${Math.round(p.u / quantum)},${Math.round(p.v / quantum)}`;
  for (const seg of segments) {
    const ka = keyOf(seg.a);
    const kb = keyOf(seg.b);
    if (ka === kb) continue;
    let na = nodes.get(ka);
    if (!na) {
      na = { u: seg.a.u, v: seg.a.v, adj: [] };
      nodes.set(ka, na);
    }
    let nb = nodes.get(kb);
    if (!nb) {
      nb = { u: seg.b.u, v: seg.b.v, adj: [] };
      nodes.set(kb, nb);
    }
    const edge = { a: na, b: nb, used: false };
    na.adj.push(edge);
    nb.adj.push(edge);
    edges.push(edge);
  }

  const loops = [];
  for (const first of edges) {
    if (first.used) continue;
    const loop = [];
    let edge = first;
    let node = first.a;
    let closed = false;
    for (let guard = 0; guard <= edges.length && edge && !edge.used; guard += 1) {
      edge.used = true;
      loop.push([node.u, node.v]);
      node = edge.a === node ? edge.b : edge.a;
      if (node === first.a) {
        closed = true;
        break;
      }
      const next = node.adj.find((candidate) => !candidate.used);
      if (!next) break;
      edge = next;
    }
    if (closed && loop.length >= 3) {
      const firstPoint = loop[0];
      const lastPoint = loop[loop.length - 1];
      if (Math.hypot(firstPoint[0] - lastPoint[0], firstPoint[1] - lastPoint[1]) < 0.01) loop.pop();
      if (loop.length >= 3) loops.push(loop);
    }
  }
  if (!loops.length) return null;

  const areas = loops.map((loop) => loopArea(loop));
  const infos = loops.map((loop, i) => {
    let parent = -1;
    let parentArea = Infinity;
    for (let j = 0; j < loops.length; j += 1) {
      if (i === j) continue;
      const area = Math.abs(areas[j]);
      if (area <= Math.abs(areas[i]) + 1e-4) continue;
      if (area < parentArea && pointInLoop(loop[0], loops[j])) {
        parent = j;
        parentArea = area;
      }
    }
    return { loop, parent };
  });

  const geoms = [];
  for (let i = 0; i < infos.length; i += 1) {
    if (infos[i].parent !== -1 || Math.abs(areas[i]) < 0.01) continue;
    const shape = new THREE.Shape();
    const points = infos[i].loop;
    shape.moveTo(points[0][0], points[0][1]);
    for (let k = 1; k < points.length; k += 1) shape.lineTo(points[k][0], points[k][1]);
    shape.closePath();
    for (let j = 0; j < infos.length; j += 1) {
      if (infos[j].parent !== i) continue;
      const holePoints = infos[j].loop;
      const hole = new THREE.Path();
      hole.moveTo(holePoints[0][0], holePoints[0][1]);
      for (let k = 1; k < holePoints.length; k += 1) hole.lineTo(holePoints[k][0], holePoints[k][1]);
      hole.closePath();
      shape.holes.push(hole);
    }
    const part = new THREE.ShapeGeometry(shape);
    const matrix = new THREE.Matrix4().makeBasis(basis.u, basis.v, basis.n);
    matrix.setPosition(basis.origin(cut));
    part.applyMatrix4(matrix);
    geoms.push(part);
  }
  if (!geoms.length) return null;
  const merged = mergeGeometries(geoms, false);
  for (const part of geoms) part.dispose();
  return merged;
}

function updateSectionCap() {
  if (!sectionEnabled || !sectionRange || !currentMesh) {
    if (sectionCapMesh) sectionCapMesh.visible = false;
    return;
  }
  const cap = ensureSectionCapMesh();
  const cut = sectionRange.min + (sectionRange.max - sectionRange.min) * sectionRatio;
  const key = `${sectionAxis}:${cut.toFixed(4)}:${currentMesh.uuid}`;
  const cutColor = blueprintMode
    ? 0x0b3a4a
    : currentView === "stress" || showingOptimized
      ? 0x3f7f9e
      : currentMaterial === "metal"
        ? 0x7b8794
        : currentMaterial === "resin"
          ? 0x5d9fbd
          : 0x8c7654;
  cap.material.color.setHex(cutColor);
  cap.material.needsUpdate = true;
  if (sectionCapSource === currentMesh && sectionCapKey === key) {
    cap.visible = true;
    return;
  }
  const geometry = buildSectionCapGeometry(cut);
  if (!geometry) {
    cap.visible = false;
    return;
  }
  cap.geometry.dispose();
  cap.geometry = geometry;
  cap.visible = true;
  sectionCapSource = currentMesh;
  sectionCapKey = key;
}

function updateSectionPlane() {
  if (!sectionEnabled || !sectionRange) {
    if (sectionCapMesh) sectionCapMesh.visible = false;
    applySectionToMaterials();
    return;
  }
  const cut = sectionRange.min + (sectionRange.max - sectionRange.min) * sectionRatio;
  // 法线朝向切口外，保留 cut 以下/左侧的部分；只影响显示，不改模型。
  if (sectionAxis === "x") {
    sectionPlane.normal.set(-1, 0, 0);
  } else {
    sectionPlane.normal.set(0, -1, 0);
  }
  sectionPlane.constant = cut;
  applySectionToMaterials();
  updateSectionCap();
}

function resetSectionRatioForMesh() {
  if (!sectionRange) return;
  const span = sectionRange.max - sectionRange.min;
  // 扁平面板竖切在中间；高件默认在顶面下方 5mm 切开（如桌面）。
  sectionRatio = sectionAxis === "x" ? 0.55 : 1 - Math.min(0.12, 5 / Math.max(span, 1));
  setSectionRatio(sectionRatio);
}

function setSectionEnabled(on) {
  if (on && !currentMesh) {
    toast("先生成或载入一个模型，再使用剖切");
    return;
  }
  if (!on) stopSectionScan();
  sectionEnabled = Boolean(on);
  el.sectionBtn.classList.toggle("active", sectionEnabled);
  if (el.sectionPanel) {
    el.sectionPanel.classList.toggle("hidden", !sectionEnabled);
    el.sectionPanel.toggleAttribute("hidden", !sectionEnabled);
  }
  if (sectionEnabled) {
    refreshSectionRange();
    resetSectionRatioForMesh();
    updateSectionCap();
  } else {
    if (sectionCapMesh) sectionCapMesh.visible = false;
    applySectionToMaterials();
  }
}

function stopSectionScan() {
  sectionScanning = false;
  if (sectionScanRaf) {
    cancelAnimationFrame(sectionScanRaf);
    sectionScanRaf = 0;
  }
  if (el.sectionScan) {
    el.sectionScan.textContent = "自动扫描";
    el.sectionScan.classList.remove("active");
  }
}

function toggleSectionScan() {
  if (sectionScanning) {
    stopSectionScan();
    return;
  }
  if (!sectionEnabled) setSectionEnabled(true);
  if (!sectionEnabled) return;
  sectionScanning = true;
  sectionScanStarted = performance.now();
  const panelMode = Boolean(showingOptimized && optimizedUrl?.includes("optimized_panel.stl"));
  const scanMin = panelMode ? 0.55 : 0.06;
  const scanMax = 0.94;
  const scanCenter = (scanMin + scanMax) / 2;
  const scanAmp = (scanMax - scanMin) / 2;
  sectionScanPhase = Math.acos(
    Math.max(-1, Math.min(1, (scanCenter - sectionRatio) / scanAmp)),
  );
  if (el.sectionScan) {
    el.sectionScan.textContent = "停止扫描";
    el.sectionScan.classList.add("active");
  }
  let lastTick = 0;
  const step = (now) => {
    if (!sectionScanning) return;
    if (now - lastTick >= 40) {
      lastTick = now;
      const phase = sectionScanPhase + ((now - sectionScanStarted) / 1000) * (Math.PI * 2 / 5);
      const ratio = scanCenter - scanAmp * Math.cos(phase);
      setSectionRatio(ratio);
    }
    sectionScanRaf = requestAnimationFrame(step);
  };
  sectionScanRaf = requestAnimationFrame(step);
}

function setSectionRatio(value) {
  sectionRatio = Math.min(1, Math.max(0, Number(value) || 0));
  if (el.sectionSlider) el.sectionSlider.value = String(sectionRatio);
  if (el.sectionValue) el.sectionValue.textContent = `${Math.round(sectionRatio * 100)}%`;
  updateSectionPlane();
  renderFrame();
}

function cacheBust(url) {
  return `${url}${url.includes("?") ? "&" : "?"}_=${Date.now()}`;
}

function loadStl(url, tint) {
  stopSectionScan();
  return new Promise((resolve, reject) => {
    new STLLoader().load(
      url,
      (geometry) => {
        disposeBoundaryOverlay();
        disposeGhostMesh();
        disposeBlueprintEdges();
        disposeSSAOMesh();
        disposeSectionCapMesh();
        if (currentMesh) {
          scene.remove(currentMesh);
          currentMesh.geometry.dispose();
          currentMesh.material.dispose();
        }
        geometry.computeVertexNormals();
        geometry = toCreasedNormals(geometry, THREE.MathUtils.degToRad(34));
        currentTint = tint;
        currentMesh = new THREE.Mesh(geometry, meshMaterial(tint));
        // STL 单位是 mm；几何是 Z 轴向上，转到 three 的 Y 轴向上
        currentMesh.rotation.x = -Math.PI / 2;
        currentMesh.castShadow = true;
        currentMesh.receiveShadow = true;
        currentMesh.visible = currentView !== "volume";
        scene.add(currentMesh);
        frameObject(currentMesh);
        updateContactShadow();
        if (sectionEnabled) {
          refreshSectionRange();
          resetSectionRatioForMesh();
        }
        renderFrame();
        if (blueprintMode) applyBlueprintVisual();
        else if (currentView === "stress") applyStressColors(true);
        if (processOpen && showingOptimized) attachBoundaryOverlay();
        resolve(true);
      },
      undefined,
      reject,
    );
  });
}

/* ---------------- SIMP 过程回放 + 设计域/边界/载荷 ---------------- */
const SUPPORT_LABELS = { auto: "结构默认", corners: "四角固支", ends: "两端固支", piers: "桥墩支承" };
const LOAD_LABELS = { auto: "结构默认", center: "中心集中载荷", uniform: "全板均布载荷", offset: "偏置集中载荷" };

function fillBoundarySelect(select, items, value) {
  if (!select) return;
  select.innerHTML = items.map(([key, label]) => `<option value="${key}">${label}</option>`).join("");
  select.value = items.some(([key]) => key === value) ? value : items[0][0];
}

function boundaryType() {
  return String(lastParams?.type || lastReport?.params?.type || "");
}

function populateBoundaryControls() {
  const type = boundaryType();
  const bc = lastReport?.optimize?.boundary_conditions || {};
  const support = bc.supports || "auto";
  const load = bc.load || "auto";
  const supportItems = type === "bridge"
    ? [["auto", "桥墩支承（默认）"], ["piers", "桥墩支承"], ["ends", "两端固支"], ["corners", "四角固支"]]
    : [["auto", "四角固支（默认）"], ["corners", "四角固支"], ["ends", "两端固支"]];
  const loadItems = [["auto", "按结构默认"], ["center", "中心集中"], ["uniform", "全板均布"], ["offset", "偏置集中"]];
  fillBoundarySelect(el.processSupport, supportItems, support === "four_corners" ? "corners" : support);
  fillBoundarySelect(el.processLoad, loadItems, load);
  const offset = Number(bc.load_offset_normalized?.[0] || 0);
  if (el.processOffsetX) el.processOffsetX.value = String(offset);
  if (el.processOffsetXValue) el.processOffsetXValue.textContent = offset.toFixed(2);
  updateBoundaryLabels();
}

function updateBoundaryLabels() {
  const support = el.processSupport?.value || "auto";
  const load = el.processLoad?.value || "auto";
  const type = boundaryType();
  const displaySupport = support === "auto" ? (type === "bridge" ? "桥墩支承" : "四角固支") : SUPPORT_LABELS[support];
  const displayLoad = load === "auto" ? "中心集中载荷" : LOAD_LABELS[load];
  if (el.processSupportLabel) el.processSupportLabel.textContent = displaySupport;
  if (el.processLoadLabel) el.processLoadLabel.textContent = displayLoad;
  const isOffset = load === "offset";
  if (el.processOffsetWrap) {
    el.processOffsetWrap.classList.toggle("hidden", !isOffset);
    if (isOffset) el.processOffsetWrap.removeAttribute("hidden");
    else el.processOffsetWrap.setAttribute("hidden", "");
  }
}

function updateProcessVerification(report) {
  if (!el.processVerify) return;
  const o = report?.optimize || {};
  if (o.reanalysis_pass == null && o.mesh_min_feature_mm == null) {
    el.processVerify.textContent = "二次校核 — · 最小杆宽 —";
    return;
  }
  const pass = o.reanalysis_pass === true ? "通过" : o.reanalysis_pass === false ? "未通过" : "—";
  const error = o.reanalysis_error_pct == null ? "—" : `${fmt(o.reanalysis_error_pct, 1)}%`;
  const minWidth = o.mesh_min_feature_mm == null ? "—" : `${fmt(o.mesh_min_feature_mm, 1)} mm`;
  const deflectionWarn =
    o.passes_deflection === false && o.deflection_change_pct != null
      ? ` · 挠度 ${fmt(o.deflection_change_pct, 1)}% 超限`
      : "";
  el.processVerify.textContent = `二次校核 ${pass}（${error}） · 最小杆宽 ${minWidth}${deflectionWarn}`;
}

async function reoptimizeBoundary() {
  if (!currentRunId || boundaryReoptimizing) return;
  const support = el.processSupport?.value || "auto";
  const load = el.processLoad?.value || "auto";
  const offsetX = Number(el.processOffsetX?.value || 0);
  const region = Number(lastReport?.optimize?.load_region ?? 0.3);
  boundaryReoptimizing = true;
  el.processReoptimize.disabled = true;
  el.processReoptimize.textContent = "重算中…";
  try {
    const res = await fetch(`/api/runs/${encodeURIComponent(currentRunId)}/reoptimize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        boundary: {
          supports: support,
          load,
          load_region: region,
          load_offset_x: offsetX,
          load_offset_y: 0,
        },
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    const runId = currentRunId;
    await loadExisting(runId);
    if (optimizedUrl) await openProcess();
    const opt = data.report?.optimize || {};
    if (opt.passes_deflection === false) {
      toast(
        `边界已更新，但挠度 ${fmt(opt.deflection_change_pct, 1)}% 超过 +10% 目标；` +
          "桥面均布等极端工况请改用中心集中或调整厚度/参数",
      );
    } else {
      toast("边界/载荷已更新，2.5D 面板已重算");
    }
  } catch (err) {
    toast(`重算失败：${err.message || "未知错误"}`);
  } finally {
    boundaryReoptimizing = false;
    el.processReoptimize.disabled = false;
    el.processReoptimize.textContent = "应用并重算";
  }
}

async function loadDensityHistory(runId, opt) {
  if (densityHistoryRun === runId && densityHistory) return densityHistory;
  densityHistory = null;
  densityHistoryRun = runId;
  try {
    const metaRes = await fetch(cacheBust(`/runs/${runId}/optimize/density_hist.json`));
    if (!metaRes.ok) throw new Error("没有过程帧");
    const meta = await metaRes.json();
    const binRes = await fetch(cacheBust(`/runs/${runId}/optimize/density_hist.bin`));
    if (!binRes.ok) throw new Error("过程帧二进制缺失");
    const data = new Uint8Array(await binRes.arrayBuffer());
    const frames = Number(meta.shape?.[0]);
    const ny = Number(meta.shape?.[1]);
    const nx = Number(meta.shape?.[2]);
    if (!frames || !nx || !ny || data.length !== frames * nx * ny) {
      throw new Error("过程帧尺寸与元数据不一致");
    }
    densityHistory = { ...meta, data, frames, nx, ny };
    el.processShape.textContent = `${nx}×${ny} · ${frames} 帧`;
    return densityHistory;
  } catch {
    densityHistory = null;
    return null;
  }
}

async function refreshProcessAvailability() {
  if (!currentRunId || !optimizedUrl || !lastReport?.optimize?.density_hist_json) {
    el.processBtn.disabled = true;
    return;
  }
  const hist = await loadDensityHistory(currentRunId, lastReport?.optimize || {});
  const available = Boolean(hist && hist.frames > 1);
  el.processBtn.disabled = !available;
  el.processBtn.title = available
    ? "SIMP 迭代回放 + 设计域 / 边界 / 载荷"
    : "这条历史记录没有过程帧；重新生成后可用";
}

function densityColor(t) {
  const stops = [
    [0.0, 8, 17, 32],
    [0.22, 13, 74, 110],
    [0.5, 37, 99, 235],
    [0.74, 34, 211, 238],
    [1.0, 167, 243, 208],
  ];
  const x = Math.min(1, Math.max(0, t)) * (stops.length - 1);
  const i = Math.min(stops.length - 2, Math.floor(x));
  const k = x - i;
  const a = stops[i];
  const b = stops[i + 1];
  return [
    Math.round(a[1] + (b[1] - a[1]) * k),
    Math.round(a[2] + (b[2] - a[2]) * k),
    Math.round(a[3] + (b[3] - a[3]) * k),
  ];
}

function drawDensityFrame(index) {
  if (!densityHistory) return;
  const { nx, ny, data } = densityHistory;
  const off = index * nx * ny;
  const tmp = document.createElement("canvas");
  tmp.width = nx;
  tmp.height = ny;
  const tctx = tmp.getContext("2d");
  const image = tctx.createImageData(nx, ny);
  for (let y = 0; y < ny; y += 1) {
    for (let x = 0; x < nx; x += 1) {
      const v = data[off + y * nx + x] / 255;
      const [r, g, b] = densityColor(v);
      const p = ((ny - 1 - y) * nx + x) * 4;
      image.data[p] = r;
      image.data[p + 1] = g;
      image.data[p + 2] = b;
      image.data[p + 3] = 255;
    }
  }
  tctx.putImageData(image, 0, 0);
  const ctx = el.processCanvas.getContext("2d");
  ctx.clearRect(0, 0, el.processCanvas.width, el.processCanvas.height);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(tmp, 0, 0, el.processCanvas.width, el.processCanvas.height);
}

function setProcessFrame(index) {
  if (!densityHistory) return;
  const last = densityHistory.frames - 1;
  processFrame = Math.max(0, Math.min(last, Number(index) || 0));
  el.processSlider.value = String(processFrame);
  const iter = densityHistory.iterations?.[processFrame] ?? processFrame;
  el.processIter.textContent = String(iter);
  const comp = iter > 0 ? densityHistory.compliance_history?.[iter - 1] : null;
  el.processCompliance.textContent = `柔度 ${comp == null ? "—" : fmt(comp, 3)}`;
  el.processShape.textContent = `${densityHistory.nx}×${densityHistory.ny} · ${densityHistory.frames} 帧`;
  drawDensityFrame(processFrame);
}

function stopProcessPlayback() {
  if (processTimer != null) {
    window.clearInterval(processTimer);
    processTimer = null;
  }
  if (el.processPlay) el.processPlay.textContent = "▶ 播放";
}

function toggleProcessPlayback() {
  if (!densityHistory) return;
  if (processTimer != null) {
    stopProcessPlayback();
    return;
  }
  if (processFrame >= densityHistory.frames - 1) setProcessFrame(0);
  el.processPlay.textContent = "⏸ 暂停";
  processTimer = window.setInterval(() => {
    if (!densityHistory) {
      stopProcessPlayback();
      return;
    }
    if (processFrame >= densityHistory.frames - 1) {
      stopProcessPlayback();
      return;
    }
    setProcessFrame(processFrame + 1);
  }, 150);
}

function disposeBoundaryOverlay() {
  if (!boundaryOverlay) return;
  if (boundaryOverlay.parent) boundaryOverlay.parent.remove(boundaryOverlay);
  boundaryOverlay.traverse((obj) => {
    if (obj.geometry) obj.geometry.dispose();
    if (obj.material) {
      if (Array.isArray(obj.material)) obj.material.forEach((m) => m.dispose());
      else obj.material.dispose();
    }
  });
  boundaryOverlay = null;
}

function attachBoundaryOverlay() {
  disposeBoundaryOverlay();
  if (!processOpen || !currentMesh || !showingOptimized) return;
  const o = lastReport?.optimize || {};
  const bc = o.boundary_conditions || {};
  const a = Number(o.domain_mm?.[0]) || 1000;
  const b = Number(o.domain_mm?.[1]) || 500;
  const t = Number(o.thickness_after_mm) || 20;
  const supportType = bc.supports === "four_corners" ? "corners" : (bc.supports || o.supports || "corners");
  const supportPositions = Array.isArray(bc.support_positions_normalized)
    ? bc.support_positions_normalized
    : [];
  const loadType = bc.load || o.load || "center";
  const loadOffset = Array.isArray(bc.load_offset_normalized) ? bc.load_offset_normalized : [0, 0];
  const group = new THREE.Group();
  group.name = "boundary-overlay";
  group.renderOrder = 12;

  const edgeGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(a, b, t));
  const edge = new THREE.LineSegments(
    edgeGeo,
    new THREE.LineBasicMaterial({ color: 0x22d3ee, transparent: true, opacity: 0.7, depthTest: false }),
  );
  edge.position.set(0, 0, t / 2);
  edge.renderOrder = 12;
  group.add(edge);

  const supportMat = new THREE.MeshBasicMaterial({ color: 0x60a5fa, depthTest: false });
  if (supportType === "corners") {
    const supportGeo = new THREE.CylinderGeometry(5.5, 5.5, 14, 10);
    for (const x of [-a / 2, a / 2]) {
      for (const y of [-b / 2, b / 2]) {
        const marker = new THREE.Mesh(supportGeo, supportMat);
        marker.rotation.x = Math.PI / 2;
        marker.position.set(x, y, 0);
        marker.renderOrder = 13;
        group.add(marker);
      }
    }
  } else {
    // 两端 / 桥墩是沿宽度方向的一条支承线，不再画成两个角点。
    const xs = supportType === "ends" ? [-a / 2, a / 2] : supportPositions.map((p) => (Number(p) - 0.5) * a);
    for (const x of xs) {
      const bar = new THREE.Mesh(new THREE.BoxGeometry(8, b * 0.9, 7), supportMat);
      bar.position.set(x, 0, 0);
      bar.renderOrder = 13;
      group.add(bar);
    }
  }

  const arrowLen = Math.min(90, Math.max(45, t * 1.25));
  const loadXs = loadType === "uniform"
    ? Array.from({ length: 9 }, (_, i) => a * (-0.4 + i * 0.1))
    : Array.from({ length: 5 }, (_, i) => a * (-0.22 + i * 0.11));
  const baseY = loadType === "offset" ? (Number(loadOffset[1]) || 0) * b : 0;
  for (const x of loadXs) {
    const centerX = loadType === "offset" ? (Number(loadOffset[0]) || 0) * a + x : x;
    const arrow = new THREE.ArrowHelper(
      new THREE.Vector3(0, 0, -1),
      new THREE.Vector3(centerX, baseY, t + arrowLen),
      arrowLen,
      0xfb7185,
      arrowLen * 0.26,
      arrowLen * 0.16,
    );
    arrow.renderOrder = 13;
    group.add(arrow);
  }
  currentMesh.add(group);
  boundaryOverlay = group;
}

async function openProcess() {
  if (processOpen) {
    closeProcess();
    return;
  }
  if (!currentRunId || !optimizedUrl) {
    toast("当前结果没有 2.5D 优化面板，生成时勾选「拓扑优化」");
    return;
  }
  try {
    if (!showingOptimized) {
      modelChoiceEpoch += 1;
      showing3d = false;
      showingOptimized = true;
      switchView("model");
      await loadStl(cacheBust(optimizedUrl), 0x5a8fc4);
      renderModelBar();
      renderMetrics(lastReport);
    }
  } catch (err) {
    toast(`优化面板加载失败：${err.message || "未知错误"}`);
    return;
  }
  const meta = await loadDensityHistory(currentRunId, lastReport?.optimize || {});
  if (!meta) {
    toast("这条历史记录没有过程帧；重新生成一次后即可回放");
    return;
  }
  processOpen = true;
  el.processPanel.classList.remove("hidden");
  el.processPanel.removeAttribute("hidden");
  el.processBtn.classList.add("active");
  populateBoundaryControls();
  updateProcessVerification(lastReport);
  el.processSlider.max = String(meta.frames - 1);
  setProcessFrame(meta.frames - 1);
  attachBoundaryOverlay();
  renderFrame();
}

function closeProcess() {
  processOpen = false;
  el.processPanel?.classList.add("hidden");
  el.processPanel?.setAttribute("hidden", "");
  el.processBtn.classList.remove("active");
  stopProcessPlayback();
  disposeBoundaryOverlay();
  renderFrame();
}

function disposeGhostMesh() {
  if (!ghostMesh) return;
  scene.remove(ghostMesh);
  ghostMesh.geometry.dispose();
  ghostMesh.material.dispose();
  ghostMesh = null;
}

function loadGhostStl(url) {
  return new Promise((resolve, reject) => {
    new STLLoader().load(
      url,
      (geometry) => {
        disposeGhostMesh();
        geometry.computeVertexNormals();
        geometry = toCreasedNormals(geometry, THREE.MathUtils.degToRad(34));
        const material = new THREE.MeshStandardMaterial({
          color: 0xb9c9d6,
          metalness: 0.05,
          roughness: 0.72,
          transparent: true,
          opacity: 0.16,
          depthWrite: false,
          side: THREE.DoubleSide,
          envMapIntensity: 0.7,
        });
        applyClipping(material);
        ghostMesh = new THREE.Mesh(geometry, material);
        ghostMesh.rotation.x = -Math.PI / 2;
        ghostMesh.renderOrder = 8;
        ghostMesh.visible = currentView !== "volume" && showing3d && !wireframe;
        scene.add(ghostMesh);
        resolve(true);
      },
      undefined,
      reject,
    );
  });
}

async function load3dComposite() {
  if (!optimized3dUrl) return;
  // 四类概念件均已把支撑列补齐到地面和面板下缘，直接显示完整单件。
  await loadStl(cacheBust(optimized3dUrl), 0xc8a97e);
}

/* ---------------- 3D 密度体渲染（WebGL2 Data3DTexture + ray marching） ---------------- */
const VOLUME_VERTEX_SHADER = `
  precision highp float;
  uniform vec3 uSize;
  uniform mat4 uInvModel;
  varying vec3 vLocal;
  varying vec3 vCamLocal;

  void main() {
    vec3 local = position;
    vLocal = vec3(
      local.x / max(uSize.x, 0.001) + 0.5,
      local.y / max(uSize.y, 0.001) + 0.5,
      local.z / max(uSize.z, 0.001)
    );
    vec3 cam = (uInvModel * vec4(cameraPosition, 1.0)).xyz;
    vCamLocal = vec3(
      cam.x / max(uSize.x, 0.001) + 0.5,
      cam.y / max(uSize.y, 0.001) + 0.5,
      cam.z / max(uSize.z, 0.001)
    );
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const VOLUME_FRAGMENT_SHADER = `
  precision highp float;
  precision highp sampler3D;
  varying vec3 vLocal;
  varying vec3 vCamLocal;
  uniform sampler3D uVolume;
  uniform float uThreshold;
  uniform float uOpacity;
  uniform float uSteps;
  uniform float uPalette;
  uniform float uGradient;
  uniform float uXray;
  uniform vec3 uVoxelCount;

  vec3 densityPalette(float t) {
    float x = clamp(t, 0.0, 1.0) * 6.0;
    vec3 c0 = vec3(0.02, 0.03, 0.10);
    vec3 c1 = vec3(0.03, 0.15, 0.38);
    vec3 c2 = vec3(0.03, 0.36, 0.66);
    vec3 c3 = vec3(0.05, 0.62, 0.82);
    vec3 c4 = vec3(0.10, 0.86, 0.78);
    vec3 c5 = vec3(0.35, 0.98, 0.86);
    vec3 c6 = vec3(0.50, 0.96, 0.90);
    if (x < 1.0) return mix(c0, c1, x);
    if (x < 2.0) return mix(c1, c2, x - 1.0);
    if (x < 3.0) return mix(c2, c3, x - 2.0);
    if (x < 4.0) return mix(c3, c4, x - 3.0);
    if (x < 5.0) return mix(c4, c5, x - 4.0);
    return mix(c5, c6, x - 5.0);
  }

  vec3 heatPalette(float t) {
    float x = clamp(t, 0.0, 1.0);
    vec3 c0 = vec3(0.01, 0.02, 0.08);
    vec3 c1 = vec3(0.14, 0.05, 0.36);
    vec3 c2 = vec3(0.72, 0.08, 0.28);
    vec3 c3 = vec3(1.00, 0.48, 0.08);
    vec3 c4 = vec3(1.00, 0.96, 0.78);
    if (x < 0.25) return mix(c0, c1, x / 0.25);
    if (x < 0.55) return mix(c1, c2, (x - 0.25) / 0.30);
    if (x < 0.82) return mix(c2, c3, (x - 0.55) / 0.27);
    return mix(c3, c4, (x - 0.82) / 0.18);
  }

  vec3 amberPalette(float t) {
    float x = clamp(t, 0.0, 1.0);
    vec3 c0 = vec3(0.03, 0.015, 0.006);
    vec3 c1 = vec3(0.22, 0.10, 0.03);
    vec3 c2 = vec3(0.62, 0.34, 0.12);
    vec3 c3 = vec3(0.96, 0.72, 0.36);
    vec3 c4 = vec3(1.00, 0.95, 0.78);
    if (x < 0.25) return mix(c0, c1, x / 0.25);
    if (x < 0.55) return mix(c1, c2, (x - 0.25) / 0.30);
    if (x < 0.82) return mix(c2, c3, (x - 0.55) / 0.27);
    return mix(c3, c4, (x - 0.82) / 0.18);
  }

  vec3 transfer(float t) {
    vec3 c = vec3(0.0);
    if (uPalette < 0.5) c = densityPalette(t);
    else if (uPalette < 1.5) c = heatPalette(t);
    else c = amberPalette(t);
    return c;
  }

  float safeDir(float v) {
    if (abs(v) < 1e-6) return v < 0.0 ? -1e-6 : 1e-6;
    return v;
  }

  bool intersectBox(vec3 ro, vec3 rd, out float t0, out float t1) {
    vec3 inv = 1.0 / vec3(safeDir(rd.x), safeDir(rd.y), safeDir(rd.z));
    vec3 tmin = (vec3(0.0) - ro) * inv;
    vec3 tmax = (vec3(1.0) - ro) * inv;
    vec3 lo = min(tmin, tmax);
    vec3 hi = max(tmin, tmax);
    t0 = max(max(lo.x, lo.y), lo.z);
    t1 = min(min(hi.x, hi.y), hi.z);
    return t1 > max(t0, 0.0);
  }

  float gradientNormal(vec3 p, out vec3 n) {
    vec3 coord = clamp(p, 0.0, 1.0) * uVoxelCount;
    ivec3 c = ivec3(floor(coord));
    ivec3 hi = ivec3(uVoxelCount) - 1;
    ivec3 lo = ivec3(0);
    float xp = texelFetch(uVolume, clamp(c + ivec3(1, 0, 0), lo, hi), 0).r;
    float xm = texelFetch(uVolume, clamp(c - ivec3(1, 0, 0), lo, hi), 0).r;
    float yp = texelFetch(uVolume, clamp(c + ivec3(0, 1, 0), lo, hi), 0).r;
    float ym = texelFetch(uVolume, clamp(c - ivec3(0, 1, 0), lo, hi), 0).r;
    float zp = texelFetch(uVolume, clamp(c + ivec3(0, 0, 1), lo, hi), 0).r;
    float zm = texelFetch(uVolume, clamp(c - ivec3(0, 0, 1), lo, hi), 0).r;
    vec3 grad = vec3(xp - xm, yp - ym, zp - zm);
    float len = length(grad);
    if (len < 0.004) {
      n = normalize(vec3(0.35, -0.25, 0.80));
      return 0.0;
    }
    n = -grad / len;
    return len;
  }

  void main() {
    vec3 ro = vCamLocal;
    vec3 rd = normalize(vLocal - vCamLocal);
    float t0;
    float t1;
    if (!intersectBox(ro, rd, t0, t1)) discard;
    t0 = max(t0, 0.0);
    float span = max(t1 - t0, 0.0001);
    float dt = span / max(uSteps, 1.0);
    vec3 accum = vec3(0.0);
    float alpha = 0.0;

    for (int i = 0; i < 160; i++) {
      if (float(i) >= uSteps || alpha > 0.95) break;
      float t = t0 + (float(i) + 0.5) * dt;
      vec3 p = ro + rd * t;
      float d = textureLod(uVolume, p, 0.0).r;
      float level = clamp((d - uThreshold) / max(1.0 - uThreshold, 0.001), 0.0, 1.0);
      vec3 n = vec3(0.35, -0.25, 0.80);
      float glen = 0.0;
      if (uGradient > 0.5 || uXray > 0.5) glen = gradientNormal(p, n);
      float a = smoothstep(uThreshold, min(uThreshold + 0.10, 0.98), d);
      a *= uOpacity * (0.28 + 0.72 * level);
      if (uXray > 0.5) a *= 0.025 + 0.11 * smoothstep(0.02, 0.28, glen);
      if (a > 0.001) {
        vec3 c = transfer(level);
        if (uGradient > 0.5) {
          vec3 viewDir = normalize(vCamLocal - p);
          float key = max(dot(n, normalize(vec3(-0.45, -0.70, 0.55))), 0.0);
          float head = max(dot(n, viewDir), 0.0);
          float shade = 0.25 + 0.40 * key + 0.40 * head;
          c *= clamp(0.40 + 0.95 * shade, 0.55, 1.45);
          c += vec3(0.08, 0.14, 0.16) * pow(1.0 - head, 3.0) * level;
        }
        c = mix(c, vec3(1.0, 0.98, 0.90), 0.18 * smoothstep(0.78, 1.0, level));
        accum += (1.0 - alpha) * c * a;
        alpha += (1.0 - alpha) * a;
        if (uXray > 0.5) alpha = min(alpha, 0.60);
      }
    }

    if (alpha <= 0.002) discard;
    gl_FragColor = vec4(accum / max(alpha, 1e-4), alpha);
  }
`;

function disposeVolumeMesh() {
  if (volumeMesh) {
    scene.remove(volumeMesh);
    volumeMesh.traverse((obj) => {
      if (obj.geometry) obj.geometry.dispose();
      if (obj.material) obj.material.dispose();
    });
  }
  if (volumeTexture) volumeTexture.dispose();
  volumeMesh = null;
  volumeCage = null;
  volumeCap = null;
  volumeTexture = null;
  volumeMeta = null;
  volumeUniforms = null;
}

function buildVolumeMesh(texture, meta) {
  disposeVolumeMesh();
  const [a, b, c] = (meta.domain_mm || [1000, 500, 1000]).map(Number);
  const shape = (meta.shape || [1, 1, 1]).map((v) => Math.max(Number(v), 1));
  const geometry = new THREE.BoxGeometry(a, b, c, 1, 1, 1);
  // 与 STL 一致：模型坐标 z 从 0 到高度，再整体旋转到 three 的 Y 轴向上。
  geometry.translate(0, 0, c / 2.0);
  volumeUniforms = {
    uVolume: { value: texture },
    uSize: { value: new THREE.Vector3(a, b, c) },
    uInvModel: { value: new THREE.Matrix4() },
    uThreshold: { value: volumeThreshold },
    uOpacity: { value: volumeOpacity },
    uSteps: { value: volumeSteps },
    uPalette: { value: VOLUME_PALETTE_INDEX[volumePalette] ?? 0 },
    uGradient: { value: volumeGradient ? 1.0 : 0.0 },
    uXray: { value: xrayMode ? 1.0 : 0.0 },
    uVoxelCount: { value: new THREE.Vector3(shape[0], shape[1], shape[2]) },
  };
  const material = new THREE.ShaderMaterial({
    uniforms: volumeUniforms,
    vertexShader: VOLUME_VERTEX_SHADER,
    fragmentShader: VOLUME_FRAGMENT_SHADER,
    transparent: true,
    depthWrite: false,
    depthTest: true,
    side: THREE.BackSide,
    blending: THREE.NormalBlending,
    toneMapped: false,
  });
  volumeMesh = new THREE.Mesh(geometry, material);
  volumeMesh.rotation.x = -Math.PI / 2;
  volumeMesh.renderOrder = 2;
  volumeMesh.visible = currentView === "volume";
  volumeMesh.userData.runId = currentRunId;
  scene.add(volumeMesh);
  volumeMesh.updateMatrixWorld(true);
  volumeUniforms.uInvModel.value.copy(volumeMesh.matrixWorld).invert();

  const cage = new THREE.LineSegments(
    new THREE.EdgesGeometry(geometry),
    new THREE.LineBasicMaterial({ color: 0x5eead4, transparent: true, opacity: 0.16, depthWrite: false }),
  );
  cage.renderOrder = 3;
  volumeMesh.add(cage);
  volumeCage = cage;

  // 顶面板的淡色“切片”只作空间参照，不参与密度体本身。
  const panels = {
    table: lastParams?.top_thickness_mm,
    chair: lastParams?.seat_thickness_mm,
    bridge: lastParams?.deck_thickness_mm,
  };
  const capT = Number(panels[lastParams?.type] || 0);
  if (capT > 0 && capT < c * 0.5) {
    const cap = new THREE.Mesh(
      new THREE.BoxGeometry(a, b, capT, 1, 1, 1),
      new THREE.MeshStandardMaterial({
        color: 0x9fc6ff,
        metalness: 0.08,
        roughness: 0.55,
        transparent: true,
        opacity: 0.16,
        depthWrite: false,
      }),
    );
    cap.position.set(0, 0, c + capT / 2);
    cap.renderOrder = 1;
    cap.visible = !xrayMode;
    volumeMesh.add(cap);
    volumeCap = cap;
  }

  volumeTexture = texture;
  volumeMeta = meta;
}

function volumeMetaText(meta) {
  if (!meta) return "—";
  const shape = (meta.shape || []).join("×");
  const voxel = (meta.voxel_mm || []).map((v) => fmt(Number(v), 0)).join("×");
  const threshold = fmt(Number(meta.threshold ?? 0), 2);
  const regularized = lastReport?.optimize3d?.density_display === "shelf_regularized" ? " · 规则化展示" : "";
  const palette = { density: "密度青蓝", heat: "热力橙红", amber: "木色琥珀" }[volumePalette] || "密度青蓝";
  const mode = `${volumeGradient ? "梯度光照" : "普通光照"} · ${palette}${xrayMode ? " · X-Ray 木壳" : ""}`;
  return `网格 ${shape} · 体素 ${voxel} mm · 阈值 ${threshold}${regularized} · ${mode}`;
}

async function loadVolumeData(runId) {
  if (!optimized3dVolumeUrl || !optimized3dVolumeMetaUrl) {
    throw new Error("这条 3D 结果没有导出密度体，请重新计算 3D");
  }
  if (volumeMesh && volumeMesh.userData.runId === runId) return;
  if (!renderer.capabilities.isWebGL2) {
    throw new Error("当前浏览器不支持 WebGL2 sampler3D");
  }
  const [metaRes, binRes] = await Promise.all([
    fetch(cacheBust(optimized3dVolumeMetaUrl)),
    fetch(cacheBust(optimized3dVolumeUrl)),
  ]);
  if (!metaRes.ok) throw new Error(`密度体元数据 HTTP ${metaRes.status}`);
  if (!binRes.ok) throw new Error(`密度体数据 HTTP ${binRes.status}`);
  const meta = await metaRes.json();
  const bytes = new Uint8Array(await binRes.arrayBuffer());
  const shape = (meta.shape || []).map(Number);
  if (shape.length !== 3 || shape.some((v) => !Number.isInteger(v) || v <= 0)) {
    throw new Error("密度体 shape 非法");
  }
  const count = shape[0] * shape[1] * shape[2];
  if (bytes.length !== count) {
    throw new Error(`密度体字节数 ${bytes.length} 与 shape ${shape.join("×")} 不匹配`);
  }
  const texture = new THREE.Data3DTexture(bytes, shape[0], shape[1], shape[2]);
  texture.format = THREE.RedFormat;
  texture.type = THREE.UnsignedByteType;
  texture.minFilter = THREE.LinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.wrapS = THREE.ClampToEdgeWrapping;
  texture.wrapT = THREE.ClampToEdgeWrapping;
  texture.wrapR = THREE.ClampToEdgeWrapping;
  texture.generateMipmaps = false;
  texture.unpackAlignment = 1;
  texture.needsUpdate = true;

  volumeThreshold = Math.max(0, Math.min(0.9, Number(meta.threshold ?? 0.3)));
  buildVolumeMesh(texture, meta);
  syncVolumeControlState();
  if (el.volumeThreshold) el.volumeThreshold.value = String(volumeThreshold);
  if (el.volumeThresholdValue) el.volumeThresholdValue.textContent = fmt(volumeThreshold, 2);
  if (el.volumeMeta) el.volumeMeta.textContent = volumeMetaText(meta);
  updateVolumeUniforms();
}

function updateVolumeUniforms() {
  if (!volumeUniforms) return;
  volumeUniforms.uThreshold.value = volumeThreshold;
  volumeUniforms.uOpacity.value = volumeOpacity;
  volumeUniforms.uSteps.value = volumeSteps;
  volumeUniforms.uPalette.value = VOLUME_PALETTE_INDEX[volumePalette] ?? 0;
  volumeUniforms.uGradient.value = volumeGradient ? 1.0 : 0.0;
  volumeUniforms.uXray.value = xrayMode ? 1.0 : 0.0;
  if (el.volumeThresholdValue) el.volumeThresholdValue.textContent = fmt(volumeThreshold, 2);
  if (el.volumeOpacityValue) el.volumeOpacityValue.textContent = fmt(volumeOpacity, 2);
  if (el.volumeStepsValue) el.volumeStepsValue.textContent = String(Math.round(volumeSteps));
  if (el.volumeMeta) el.volumeMeta.textContent = volumeMetaText(volumeMeta);
  updateVolumeLegend();
  renderFrame();
}

function updateVolumeLegend() {
  el.legend.classList.add("volume-mode");
  el.legend.classList.remove("optimized-mode", "no-field");
  if (el.legendTitle) el.legendTitle.textContent = "材料密度";
  if (el.legendNote) {
    const palette = { density: "密度青蓝", heat: "热力橙红", amber: "木色琥珀" }[volumePalette] || "密度青蓝";
    el.legendNote.textContent = `${volumeGradient ? "梯度光照" : "体渲染"} · ${palette}${xrayMode ? " · X-Ray" : ""}`;
  }
  if (el.legendMax) el.legendMax.textContent = "1.00";
  const first = el.legend.querySelector(".legend-scale span");
  if (first) first.textContent = "0";
}

function syncVolumeControlState() {
  el.volumePalette?.querySelectorAll("[data-volume-palette]").forEach((btn) => {
    const active = btn.dataset.volumePalette === volumePalette;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
  el.volumeGradient?.classList.toggle("active", volumeGradient);
  el.volumeGradient?.setAttribute("aria-pressed", String(volumeGradient));
  el.volumeXray?.classList.toggle("active", xrayMode);
  el.volumeXray?.setAttribute("aria-pressed", String(xrayMode));
}

function setVolumePalette(palette) {
  if (!(palette in VOLUME_PALETTE_INDEX)) return;
  volumePalette = palette;
  syncVolumeControlState();
  updateVolumeUniforms();
}

function setVolumeGradient(on) {
  volumeGradient = Boolean(on);
  syncVolumeControlState();
  updateVolumeUniforms();
}

function setXrayMode(on) {
  xrayMode = Boolean(on);
  syncVolumeControlState();
  if (currentView !== "volume") return;
  if (!currentMesh || !volumeMesh) return;
  if (volumeCap) volumeCap.visible = !xrayMode;
  if (xrayMode) {
    currentMesh.visible = true;
    applyXrayMaterial();
  } else {
    currentMesh.visible = false;
    showNormalMaterial();
  }
  frameObject(xrayMode ? [currentMesh, volumeMesh] : volumeMesh);
  updateVolumeUniforms();
}

function updateOptimizedLegend() {
  el.legend.classList.remove("volume-mode", "no-field");
  el.legend.classList.add("optimized-mode");
  if (el.legendTitle) el.legendTitle.textContent = showing3d ? "3D 概念件" : "2.5D 优化件";
  if (el.legendNote) {
    el.legendNote.textContent = showing3d
      ? "完整木色概念件 · 非受力云图"
      : "面板拓扑 · 非受力云图";
  }
  if (el.legendMax) el.legendMax.textContent = "—";
  const first = el.legend.querySelector(".legend-scale span");
  if (first) first.textContent = "0";
}

async function showVolume(runId = currentRunId) {
  if (!runId) {
    toast("先生成一条结构，再打开 3D 密度体渲染");
    return;
  }
  if (!optimized3dVolumeUrl || !optimized3dVolumeMetaUrl) {
    toast("这条 3D 结果没有导出密度体；重新计算 3D 后会生成 density_3d.bin");
    return;
  }
  if (volumeLoading) return;
  volumeLoading = true;
  try {
    if (!volumeMesh || volumeMesh.userData.runId !== runId) {
      await loadVolumeData(runId);
    }
    if (currentRunId !== runId) return;
    if (!showing3d) {
      showing3d = true;
      showingOptimized = false;
      if (optimized3dUrl) {
        await load3dComposite();
      }
    }
    switchView("volume");
    renderModelBar();
    renderMetrics(lastReport);
    frameObject(xrayMode && currentMesh ? [currentMesh, volumeMesh] : volumeMesh);
    setNav("optimize");
    const shape = (volumeMeta && volumeMeta.shape ? volumeMeta.shape : []).join("×");
    step(`3D 密度体渲染：${shape} 体素 · R8 3D texture · 光线步进`);
  } catch (err) {
    toast(`体渲染加载失败：${err.message || "未知错误"}`);
  } finally {
    volumeLoading = false;
  }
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
const MATERIAL_LABELS = { pine: "原木", oak: "橡木", pla: "树脂", aluminum: "铝合金", metal: "金属", resin: "树脂" };
// 外观预览键 → 结构材料键（决定是否提示"仅预览"）
const PREVIEW_TO_STRUCT = { pine: "pine", metal: "aluminum", resin: "pla" };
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

const PARAM_FIELDS = {
  span_mm: { min: 600, max: 3000, step: 10 }, depth_mm: { min: 200, max: 1500, step: 10 },
  height_mm: { min: 20, max: 2200, step: 10 }, seat_height_mm: { min: 250, max: 650, step: 5 },
  seat_width_mm: { min: 250, max: 700, step: 5 }, seat_depth_mm: { min: 250, max: 700, step: 5 },
  back_height_mm: { min: 200, max: 700, step: 5 }, width_mm: { min: 200, max: 1500, step: 10 },
  levels: { min: 2, max: 6, step: 1 }, leg_count: { options: [4, 6] }, pier_count: { options: [2, 4] },
  leg_section_mm: { min: 15, max: 120, step: 1 }, top_thickness_mm: { min: 8, max: 80, step: 1 },
  seat_thickness_mm: { min: 8, max: 60, step: 1 }, board_thickness_mm: { min: 8, max: 50, step: 1 },
  load_kg: { min: 1, max: 2000, step: 5 }, stretcher: { options: [true, false] },
  truss: { options: [true, false] }, material: { options: ["pine", "oak", "pla", "aluminum"] },
};

function specRows(params) {
  const p = params || {};
  const rows = [];
  const push = (name, value, unit, icon, kind, field) => {
    rows.push({ name, value, unit, icon, kind, field, rawValue: field ? p[field] : value, ...(PARAM_FIELDS[field] || {}) });
  };
  if (p.type === "chair") {
    push("座高", p.seat_height_mm, "mm", "ruler", null, "seat_height_mm");
    push("座宽", p.seat_width_mm, "mm", "ruler", null, "seat_width_mm");
    push("座深", p.seat_depth_mm, "mm", "ruler", null, "seat_depth_mm");
    push("载荷", p.load_kg, "kg", "weight", null, "load_kg");
    push("材料", MATERIAL_LABELS[p.material] || p.material, "", "leaf", "material", "material");
    push("腿截面", p.leg_section_mm, "mm", "legs", "leg", "leg_section_mm");
    push("座厚", p.seat_thickness_mm, "mm", "layers", null, "seat_thickness_mm");
    push("靠背高", p.back_height_mm, "mm", "layers", null, "back_height_mm");
  } else if (p.type === "bridge") {
    push("跨度", p.span_mm, "mm", "ruler", null, "span_mm");
    push("桥宽", p.width_mm, "mm", "ruler", null, "width_mm");
    push("桥高", p.height_mm, "mm", "layers", null, "height_mm");
    push("载荷", p.load_kg, "kg", "weight", null, "load_kg");
    push("材料", MATERIAL_LABELS[p.material] || p.material, "", "leaf", "material", "material");
    push("桥墩", p.pier_count, "个", "bridge", null, "pier_count");
    push("桥面厚", p.top_thickness_mm, "mm", "layers", null, "top_thickness_mm");
    push("侧桁架", p.truss ? "有" : "无", "", "layers", null, "truss");
  } else if (p.type === "shelf") {
    push("宽度", p.width_mm, "mm", "ruler", null, "width_mm");
    push("进深", p.depth_mm, "mm", "ruler", null, "depth_mm");
    push("高度", p.height_mm, "mm", "layers", null, "height_mm");
    push("层数", p.levels, "层", "layers", null, "levels");
    push("载荷", p.load_kg, "kg", "weight", null, "load_kg");
    push("材料", MATERIAL_LABELS[p.material] || p.material, "", "leaf", "material", "material");
    push("层板厚", p.board_thickness_mm, "mm", "layers", null, "board_thickness_mm");
  } else if (p.type === "table") {
    push("跨度", p.span_mm, "mm", "ruler", null, "span_mm");
    push("进深", p.depth_mm, "mm", "ruler", null, "depth_mm");
    push("桌高", p.height_mm, "mm", "layers", null, "height_mm");
    push("载荷", p.load_kg, "kg", "weight", null, "load_kg");
    push("材料", MATERIAL_LABELS[p.material] || p.material, "", "leaf", "material", "material");
    push("腿数", p.leg_count, "条", "legs", null, "leg_count");
    push("腿截面", p.leg_section_mm, "mm", "legs", "leg", "leg_section_mm");
    push("板厚", p.top_thickness_mm, "mm", "layers", null, "top_thickness_mm");
    push("横撑", p.stretcher ? "有" : "无", "", "layers", null, "stretcher");
  }
  if (currentMaterial && p.material && PREVIEW_TO_STRUCT[currentMaterial] !== p.material) {
    rows.push({ name: "外观（仅预览）", value: MATERIALS[currentMaterial].label, unit: "未参与计算", icon: "leaf", kind: "preview" });
  }
  return rows;
}

function conceptType() {
  return String(lastParams?.type || lastReport?.params?.type || "").toLowerCase();
}

function concept3dSupportLabel(kind = conceptType()) {
  if (kind === "shelf") return "层板 + 四角支撑";
  if (kind === "table") return "桌面 + 腿位支撑";
  if (kind === "chair") return "座面/靠背 + 腿位支撑";
  if (kind === "bridge") return "桥面 + 墩位支撑";
  return "面板 + 支撑";
}

function updateSubtitle() {
  const p = lastParams || {};
  const tags = Array.isArray(p.style_tags) ? p.style_tags.filter(Boolean) : [];
  let text = tags.length
    ? tags.join(" · ")
    : `${p.load_kg ? `设计载荷 ${p.load_kg} kg · ` : ""}可校验 · 可优化`;
  if (showing3d) {
    text += " · 3D 概念优化（粗体素 · 不可制造 · 非减重结论）";
    text += ` · ${concept3dSupportLabel()}`;
  } else if (showingOptimized) text += " · 2.5D 优化面板";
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

function updateLegend() {
  const field = currentView === "stress" && stressFieldUsable();
  el.legend.classList.remove("volume-mode", "optimized-mode");
  el.legend.classList.toggle("no-field", !field);
  if (field) {
    if (el.legendTitle) el.legendTitle.textContent = "Mises 应力";
    if (el.legendNote) el.legendNote.textContent = "2D · P99 截断 · 相对量";
    if (el.legendMax) el.legendMax.textContent = "100%";
  } else {
    if (el.legendTitle) el.legendTitle.textContent = "无应力场";
    if (el.legendNote) {
      el.legendNote.textContent = optimizedUrl
        ? "切到 2.5D 面板查看真实场"
        : "原模型无应力场 · 先运行优化";
    }
    if (el.legendMax) el.legendMax.textContent = "—";
  }
  const first = el.legend.querySelector(".legend-scale span");
  if (first) first.textContent = "0";
}

function renderMetrics(report) {
  const a = report.analysis || {};
  const o = report.optimize || {};
  const o3 = report.optimize3d || {};
  const b = report.build || {};
  const has3d = showing3d && o3.mass_after_g != null;
  const hasOpt = showingOptimized && Boolean(o.optimized_stl) && o.mass_total_before_g != null;
  const panelOnly = hasOpt && !has3d && o.mass_panel_before_g != null && o.mass_panel_after_g != null;
  const massBefore = has3d
    ? o3.mass_before_g / 1000
    : hasOpt
      ? (panelOnly ? o.mass_panel_before_g : o.mass_total_before_g) / 1000
      : (b.mass_g || a.mass_g || 0) / 1000;
  const massAfter = has3d
    ? o3.mass_after_g / 1000
    : hasOpt
      ? (panelOnly ? o.mass_panel_after_g : o.mass_total_after_g) / 1000
      : null;
  const totalS = has3d && Number.isFinite(Number(o3.solve_elapsed_s))
    ? Number(o3.solve_elapsed_s)
    : report.timing_ms && report.timing_ms.total
      ? report.timing_ms.total / 1000
      : null;
  const timeLabel = has3d ? "3D 求解" : "耗时";
  const checks = (report.check && report.check.checks) || [];
  const allOk = checks.length > 0 && checks.every((c) => c.ok);

  const massHtml = massAfter != null
    ? `${fmt(massBefore, 2)} <i class="arrow">→</i> ${fmt(massAfter, 2)}`
    : fmt(massBefore, 2);
  const deflectionValue = has3d ? "—" : fmt(a.max_deflection_mm, 3);
  const safetyValue = has3d ? "—" : fmt(a.safety_factor, 1);
  const deflectionExtra = has3d
    ? `<em class="warn">3D 未计算</em>`
    : hasOpt
      ? `<em class="${o.passes_deflection ? "good" : "warn"}">${o.deflection_change_pct >= 0 ? "+" : ""}${fmt(o.deflection_change_pct, 1)}%</em>`
      : "";
  const safetyExtra = has3d
    ? `<small>3D 未校核</small>`
    : `<small>/ ${fmt(a.target_safety, 1)}</small>`;
  const change = has3d
    ? o3.mass_change_pct
    : hasOpt && massBefore > 0 && massAfter != null
      ? (massAfter / massBefore - 1) * 100
      : null;
  const changeLabel = has3d ? "3D 材料变化" : hasOpt ? "质量变化" : "优化";
  const changeClass = change == null ? "" : has3d ? "caution" : change <= 0 ? "good" : "warn";
  el.metrics.innerHTML = `
    <div class="metric"><span>${panelOnly ? "面板质量" : "质量"}</span><strong>${massHtml}</strong><small>kg</small></div>
    <div class="metric"><span>最大挠度</span><strong>${deflectionValue}</strong><small>mm</small>${deflectionExtra}</div>
    <div class="metric"><span>${changeLabel}</span><strong class="${changeClass}">${
      change == null ? "—" : `${change > 0 ? "+" : ""}${fmt(change, 1)}`
    }</strong><small>%</small></div>
    <div class="metric"><span>安全系数</span><strong class="${has3d ? "" : a.passes ? "good" : "warn"}">${safetyValue}</strong>${safetyExtra}</div>
    <div class="metric"><span>${timeLabel}</span><strong>${totalS == null ? "—" : fmt(totalS, 1)}</strong><small>s</small></div>
  `;

  el.processPill.className = "pill";
  if (checks.length && !allOk) {
    el.processPill.textContent = "校验未通过";
    el.processPill.classList.add("bad");
  } else if (has3d) {
    el.processPill.textContent = "3D 材料分布已生成";
  } else if (hasOpt) {
    el.processPill.textContent = "2.5D 面板已生成";
  } else {
    el.processPill.textContent = o.optimized_stl || o3.mass_after_g ? "已生成 · 原模型" : "已生成 · 未优化";
    el.processPill.classList.add("neutral");
  }
  updateLegend();
  if (currentView === "volume") updateVolumeLegend();
  else if (currentView === "model" && (showing3d || showingOptimized)) updateOptimizedLegend();
}

function renderModelBar() {
  if (!currentRunId) {
    el.modelbar.classList.add("hidden");
    el.modelbar.innerHTML = "";
    el.volumeBtn.hidden = true;
    el.volumeBtn.disabled = true;
    el.processBtn.disabled = true;
    return;
  }
  el.modelbar.classList.remove("hidden");
  updateSubtitle();
  const beforeBtn = `<button data-model="before" class="${!showingOptimized && !showing3d ? "active" : ""}">原模型</button>`;
  const after2dBtn = optimizedUrl
    ? `<button data-model="after2d" title="2.5D 拓扑优化面板（只展示优化后的桌面/座面零件）" class="${showingOptimized ? "active" : ""}">2.5D 面板</button>`
    : "";
  const canRun3d = Boolean(lastReport && (lastReport.status === "ok" || !lastReport.status));
  const after3dBtn = canRun3d
    ? `<button data-model="after3d" title="${
        optimized3dUrl
          ? "3D 概念体素件（含保留面板；粗体素，不可制造）"
          : "按需计算 3D 概念体素件（约 1–2 分钟）"
      }" class="${showing3d ? "active" : ""}" ${opt3dJobId ? "disabled" : ""}>${
        opt3dJobId ? "3D 计算中" : "3D 概念"
      }</button>`
    : "";
  const canOptimizeHere = Boolean(
    lastReport?.status === "ok" &&
      !optimizedUrl &&
      lastParams &&
      Object.keys(lastParams).length,
  );
  const optimizeHereBtn = canOptimizeHere
    ? `<button data-optimize-run title="对当前已生成模型补跑 2.5D 拓扑优化，不重新解析提示词">运行拓扑优化</button>`
    : "";
  const toggle = beforeBtn + after2dBtn + after3dBtn + optimizeHereBtn;
  const mats = Object.entries(MATERIALS)
    .map(([key, m]) => `<button data-material="${key}" class="${currentMaterial === key ? "active" : ""}">${m.label}</button>`)
    .join("");
  el.densityBtn.disabled = !(optimizedUrl || optimized3dUrl);
  el.densityBtn.title = showing3d && optimized3dDensityUrl
    ? "3D 概念 SIMP 密度投影（粗体素）"
    : optimizedUrl
      ? "2.5D SIMP 材料分布"
      : "当前结果没有优化密度场";
  el.stressBtn.title = stressFieldAvailable()
    ? "查看 2.5D 面板的相对 Mises 应力场"
    : stressViewGuardMessage();
  el.processBtn.disabled = !optimizedUrl;
  el.processBtn.title = optimizedUrl ? "SIMP 迭代回放 + 设计域 / 边界 / 载荷" : "当前结果没有 2.5D 优化过程";
  el.volumeBtn.hidden = !optimized3dVolumeUrl;
  el.volumeBtn.disabled = !optimized3dVolumeUrl;
  el.volumeBtn.title = optimized3dVolumeUrl
    ? "打开 3D 概念密度体渲染（粗体素，不是制造件）"
    : "先运行 3D 概念优化";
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
  if (blueprintMode) applyBlueprintVisual();
  else if (currentView === "volume" && xrayMode) applyXrayMaterial();
  else if (currentView === "stress") applyStressColors(true);
  else showNormalMaterial();
  updateSectionCap();
}

async function optimizeCurrentRun(btn) {
  if (!currentRunId) return;
  const runId = currentRunId;
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = "优化中…";
  try {
    const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/reoptimize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ boundary: {} }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    await loadExisting(runId);
    if (!optimizedUrl) throw new Error("优化完成，但没有找到优化面板文件");
    if (!showingOptimized) {
      showingOptimized = true;
      await loadStl(cacheBust(optimizedUrl), 0x5a8fc4);
    }
    renderModelBar();
    renderMetrics(lastReport);
    switchView("model");
    bubble("已在当前模型上补跑 2.5D 拓扑优化，并切换到优化面板。", "bot summary");
  } catch (err) {
    if (btn.isConnected) {
      btn.disabled = false;
      btn.textContent = label;
    }
    toast(`拓扑优化失败：${err.message || "未知错误"}`);
  }
}

function downloadStl() {
  if (!currentRunId) {
    toast("先生成一条结构，再导出 STL");
    return;
  }
  const use3d = showing3d && optimized3dUrl;
  const optimized = !use3d && showingOptimized && optimizedUrl;
  const url = use3d ? optimized3dUrl : optimized ? optimizedUrl : `/runs/${currentRunId}/model.stl`;
  const isAssembly = optimized && optimizedUrl.includes("optimized_assembly");
  const name = use3d ? "optimized_3d.stl" : isAssembly ? "optimized_assembly.stl" : optimized ? "optimized_panel.stl" : "model.stl";
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  step(`已导出 ${name}（${use3d ? "3D 概念体素件（含保留面板，不可制造）" : isAssembly ? "2.5D 完整优化装配" : optimized ? "2.5D 优化面板" : "原模型"}）`);
}

el.modelbar.addEventListener("click", async (e) => {
  const optimizeRunBtn = e.target.closest("button[data-optimize-run]");
  if (optimizeRunBtn) {
    await optimizeCurrentRun(optimizeRunBtn);
    return;
  }
  const matBtn = e.target.closest("button[data-material]");
  if (matBtn) {
    const key = matBtn.dataset.material;
    if (key === currentMaterial) return;
    currentMaterial = key;
    refreshMaterial();
    renderModelBar();
    renderPanel({ report: lastReport, params: lastParams });
    step(`外观预览：${MATERIALS[key].label}（仅观感，未参与计算；要真换材料请在微调框输入「换成${MATERIALS[key].label}」）`);
    return;
  }
  if (e.target.closest("button[data-export]")) {
    downloadStl();
    return;
  }
  const btn = e.target.closest("button[data-model]");
  if (!btn || !currentRunId) return;
  const which = btn.dataset.model;
  if (which === "after3d" && !optimized3dUrl) {
    await start3d();
    return;
  }
  const prevShowingOptimized = showingOptimized;
  const prevShowing3d = showing3d;
  modelChoiceEpoch += 1;
  showingOptimized = which === "after2d";
  showing3d = which === "after3d";
  if (!showingOptimized) closeProcess();
  switchView("model");
  try {
    if (showing3d && optimized3dUrl) {
      await load3dComposite();
    } else if (showingOptimized && optimizedUrl) {
      await loadStl(cacheBust(optimizedUrl), 0x5a8fc4);
    } else {
      await loadStl(cacheBust(`/runs/${currentRunId}/model.stl`));
    }
  } catch (err) {
    showingOptimized = prevShowingOptimized;
    showing3d = prevShowing3d;
    renderModelBar();
    renderMetrics(lastReport);
    toast(`模型切换失败：${err.message || "未知错误"}`);
    return;
  }
  renderModelBar();
  renderMetrics(lastReport);
});

function renderParamControl(row) {
  const disabled = paramEditBusy ? "disabled" : "";
  const value = row.rawValue ?? "";
  if (row.options) {
    const options = row.options.map((option) => {
      const label = row.field === "material"
        ? MATERIAL_LABELS[option] || option
        : typeof option === "boolean"
          ? option ? "有" : "无"
          : option;
      return `<option value="${option}" ${String(option) === String(value) ? "selected" : ""}>${label}</option>`;
    }).join("");
    return `<select class="param-input" data-param-field="${row.field}" ${disabled}>${options}</select>`;
  }
  return `<input class="param-input" data-param-field="${row.field}" type="number" value="${escapeHtml(String(value))}" min="${row.min ?? ""}" max="${row.max ?? ""}" step="${row.step ?? "any"}" ${disabled} />`;
}

function renderPanel(data) {
  const rep = data.report || {};
  const params = paramEditing && paramDraft ? paramDraft : data.params || {};
  const check = rep.check || {};
  const rows = specRows(params);
  const modify = rep.modify || {};
  const o3 = rep.optimize3d || {};
  const o3done = o3.status === "done" && o3.mass_after_g != null;
  const o3running = Boolean(opt3dJobId);
  const canRun3d = Boolean(currentRunId) && (rep.status === "ok" || !rep.status);
  const kind = String(params.type || params.kind || "").toLowerCase();
  const isShelf = kind === "shelf";
  const shelfBoards = Number(o3.preserved_panels) || 4;
  const o3change = Number(o3.mass_change_pct);
  const o3hasChange = Number.isFinite(o3change);
  const o3massBefore = Number(o3.mass_before_g);
  const o3massAfter = Number(o3.mass_after_g);
  const o3elapsed = Number(o3.solve_elapsed_s);
  const o3button = o3running ? "3D 计算中…" : o3done ? "重新计算 3D 概念" : "运行 3D 概念优化";
  const conceptSupport = concept3dSupportLabel(kind);
  const o3title = isShelf
    ? "3D 概念优化（保留层板）"
    : kind === "chair"
      ? "3D 概念优化（保留座面/靠背）"
      : kind === "bridge"
        ? "3D 概念优化（保留桥面）"
        : "3D 概念优化（保留桌面）";
  const geometryKnown = o3done && o3.mesh_body_count != null;
  const geometryOk = geometryKnown && o3.mesh_connected === true && o3.mesh_grounded === true;
  const o3bodies = Number(o3.mesh_body_count);
  const o3parts = Number(o3.mesh_parts);
  const geometryText = geometryKnown
    ? geometryOk
      ? "单件连通并落地"
      : `几何自检：${Number.isFinite(o3bodies) ? o3bodies : "—"} 个连通体 / ${Number.isFinite(o3parts) ? o3parts : "—"} 个部件，最低 z=${fmt(o3.mesh_min_z_mm, 1)} mm`
    : "几何连通性未记录";
  const o3copy = isShelf
    ? `保留 ${shelfBoards} 层板；四角支撑沿高度补齐到地面与板下缘，再与层板并成单件。粗体素概念件，不可制造，也不代表减重。`
    : kind === "chair"
      ? "保留座面/靠背；椅腿按四条腿位取列，补齐到地面与座面下缘，再与座面并成单件。粗体素概念件，不可制造，也不代表减重。"
      : kind === "bridge"
        ? "保留桥面；桥墩按墩位取整宽列，补齐到地面与桥面下缘，再与桥面并成单件。粗体素概念件，不可制造，也不代表减重。"
        : "保留桌面；桌腿按真实腿位取列，补齐到地面与桌面下缘，再与桌面并成单件。粗体素概念件，不可制造，也不代表减重。";
  const o3warning = o3done
    ? `<div class="opt3d-warning">${
        geometryKnown && !geometryOk
          ? `几何自检未通过：${geometryText}。当前结果只作概念示意。`
          : o3hasChange && o3change > 0
            ? isShelf
              ? "质量增加：层板保留，支撑为粗体素，不能当作减重结论。"
              : "质量增加：粗体素结果不能当作减重结论。"
            : "质量减少也不等于可制造减重：粗体素未平滑。"
      }</div>`
    : "";
  const o3hint = `支撑列 ${o3.support_columns_count ?? "—"} 个 · ${
    geometryKnown && !geometryOk ? "几何自检未通过，仅作概念示意" : "不可制造，也不代表减重"
  }。`;
  const o3metrics = o3done
    ? `<div class="opt3d-metrics">
         <span>质量 ${fmt(Number.isFinite(o3massBefore) ? o3massBefore / 1000 : null, 2)} → ${fmt(
           Number.isFinite(o3massAfter) ? o3massAfter / 1000 : null,
           2,
         )} kg</span>
         <b class="${o3hasChange && o3change > 0 ? "warn" : "neutral"}">${o3hasChange ? `${o3change > 0 ? "+" : ""}${fmt(o3change, 1)}%` : "—"}</b>
       </div>
       <div class="opt3d-line">网格 ${(o3.grid || []).join("×")} · ${o3.elements ?? "—"} 单元 · ${o3.dof ?? "—"} DOF · ${fmt(
         Number.isFinite(o3elapsed) ? o3elapsed : null,
         1,
       )} s</div>
       ${o3warning}`
    : "";
  const o3statusText = o3running
    ? "3D 后台计算中，完成后会显示真实质量变化。"
    : o3done
      ? geometryKnown
        ? geometryOk
          ? "已生成；单件连通并落地。"
          : `已生成；${geometryText}。`
        : "已生成；粗体素概念件。"
      : "默认不跑 3D；只有点这个按钮才开始计算，粗网格约 1–2 分钟。";
  const checks = (check.checks || [])
    .map(
      (c) =>
        `<div class="check-item"><span>${CHECK_LABELS[c.name] || c.name}</span><span class="badge ${c.ok ? "ok" : "bad"}">${c.ok ? "通过" : "失败"}</span></div>`,
    )
    .join("");

  el.panel.innerHTML = `
    <div class="section-title param-section-title"><span>结构参数</span>${
      currentRunId && !paramEditing ? '<button class="param-edit-btn" data-edit-params>编辑参数</button>' : ""
    }</div>
    <div class="param-list ${paramEditing ? "editing" : ""}">
      ${rows
        .map((row) => {
          let value = row.value ?? "—";
          let unit = row.unit || "";
          let tag = "";
          if (row.kind === "leg" && modify.param === "leg_section_mm" && modify.from_mm != null) {
            value = `${modify.from_mm} → ${modify.to_mm}`;
            unit = "mm";
            tag = `<small class="param-tag">已微调</small>`;
          }
          if (row.kind === "material" && modify.param === "material" && modify.from_material) {
            value = `${MATERIAL_LABELS[modify.from_material] || modify.from_material} → ${
              MATERIAL_LABELS[modify.to_material] || modify.to_material
            }`;
            unit = "";
            tag = `<small class="param-tag">已重算</small>`;
          }
          const valueHtml = paramEditing && row.field
            ? `${renderParamControl(row)}${unit ? `<small>${unit}</small>` : ""}`
            : `${escapeHtml(String(value))}${unit ? `<small>${unit}</small>` : ""}${tag}`;
          return `
        <div class="param-row">
          <span class="param-icon">${ICONS[row.icon] || ICONS.ruler}</span>
          <div>
            <div class="param-name">${row.name}</div>
            <div class="param-value">${valueHtml}</div>
          </div>
        </div>`;
        })
        .join("")}
    </div>

    ${paramEditing ? `
      <div class="param-edit-actions">
        <p>修改后另存为新 run，原记录保留。未改动载荷时沿用原承重约束。</p>
        ${paramEditError ? `<div class="param-edit-error">${escapeHtml(paramEditError)}</div>` : ""}
        <div><button data-cancel-params ${paramEditBusy ? "disabled" : ""}>取消</button><button class="primary" data-apply-params ${paramEditBusy ? "disabled" : ""}>${paramEditBusy ? "重算中…" : "应用并重算"}</button></div>
      </div>` : ""}

    <div class="panel-section">
      <div class="section-title"><span>校验结果</span><small>${(check.checks || []).filter((c) => c.ok).length}/${(check.checks || []).length} 通过</small></div>
      <div class="checks">${checks || '<span class="muted">暂无校验数据</span>'}</div>
    </div>

    ${
      currentRunId && rep.status !== "clarify" && rep.status !== "reject"
        ? `<div class="panel-section opt3d-section">
             <div class="section-title"><span>${o3title}</span><small>粗体素 · 不可制造</small></div>
             <p class="opt3d-copy">${o3copy}</p>
             <button class="opt3d-btn" data-opt3d ${!canRun3d || o3running ? "disabled" : ""}>${o3button}<small>粗网格 · 约 1–2 分钟</small></button>
             ${
               o3done
                 ? `<button class="opt3d-btn volume-open-btn" data-opt3d-view>查看 3D 概念<small>${conceptSupport}</small></button>`
                 : ""
             }
             ${o3metrics}
             <div class="opt3d-status" id="opt3dStatus">${o3statusText}</div>
             ${o3done ? `<div class="opt3d-hint">${o3hint}</div>` : ""}
           </div>`
        : ""
    }

    ${
      rep.param_edit
        ? `<div class="modify-box param-edit-box">
             <div class="section-title"><span>参数卡编辑</span><small>${escapeHtml(rep.param_edit.base_run_id || "")}</small></div>
             <div class="modify-inst">${Object.entries(rep.param_edit.changes || {})
               .map(([key, change]) => `${escapeHtml(key)}：${escapeHtml(String(change.from ?? "—"))} → ${escapeHtml(String(change.to ?? "—"))}`)
               .join(" · ") || "参数已重算"}</div>
             <div class="modify-line">另存为新 run，原记录保留${
               rep.param_edit.kept_load_kg != null ? ` · 载荷保持 ${rep.param_edit.kept_load_kg} kg` : ""
             }</div>
           </div>`
        : ""
    }

    ${
      rep.modify
        ? `<div class="modify-box">
             <div class="section-title"><span>微调溯源</span><small>${escapeHtml(rep.modify.base_run_id || "")}</small></div>
             <div class="modify-inst">${escapeHtml(rep.modify.instruction || "—")}</div>
             <div class="modify-line">${
               rep.modify.param === "material"
                 ? `材料 ${MATERIAL_LABELS[rep.modify.from_material] || rep.modify.from_material} → ${
                     MATERIAL_LABELS[rep.modify.to_material] || rep.modify.to_material
                   } · 载荷保持 ${rep.modify.kept_load_kg} kg`
                 : `${rep.modify.param === "board_thickness_mm" ? "层板/侧板厚度" : "腿截面"}${rep.modify.direction === "thicker" ? "加粗" : "变细"} ${rep.modify.from_mm} → ${
                     rep.modify.to_mm
                   } mm · 载荷保持 ${rep.modify.kept_load_kg} kg`
             }</div>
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

function set3dStatus(text, warn = false) {
  const box = document.getElementById("opt3dStatus");
  if (box) {
    box.textContent = text;
    box.classList.toggle("warn", warn);
  }
}

function abandon3dPolling() {
  window.clearInterval(opt3dTimer);
  opt3dTimer = null;
  opt3dJobId = null;
}

async function apply3dResult(result, runId = currentRunId, autoSwitch = true) {
  if (!runId || runId !== currentRunId || !result) return;
  lastReport = lastReport || {};
  lastReport.optimize3d = result;
  optimized3dUrl = `/runs/${runId}/optimize3d/optimized_3d.stl`;
  optimized3dSupportUrl = result.support_stl ? `/runs/${runId}/optimize3d/optimized_3d_support.stl` : null;
  optimized3dPanelUrl = result.panel_stl ? `/runs/${runId}/optimize3d/optimized_3d_panels.stl` : null;
  optimized3dDensityUrl = `/runs/${runId}/optimize3d/density_3d.png`;
  const hasVolume = Boolean(result.density_volume && result.density_volume.bin);
  optimized3dVolumeUrl = hasVolume ? `/runs/${runId}/optimize3d/density_3d.bin` : null;
  optimized3dVolumeMetaUrl = hasVolume ? `/runs/${runId}/optimize3d/density_3d.json` : null;
  if (!hasVolume) disposeVolumeMesh();
  if (autoSwitch) {
    showing3d = true;
    showingOptimized = false;
  }
  renderModelBar();
  renderMetrics(lastReport);
  renderPanel({ report: lastReport, params: lastParams });
  el.panel.dataset.runId = currentRunId;
  const grid = (result.grid || []).join("×");
  if (!autoSwitch) {
    set3dStatus("3D 已生成；当前视图保持不变，点「3D 概念」查看");
    step(
      `3D 概念优化：${grid} 体素 · 质量 ${fmt(result.mass_before_g / 1000, 2)} → ${fmt(
        result.mass_after_g / 1000,
        2,
      )} kg（${result.mass_change_pct > 0 ? "+" : ""}${fmt(result.mass_change_pct, 1)}%）· ${fmt(
        result.solve_elapsed_s,
        0,
      )} s（保留当前视图）`,
    );
    return;
  }
  await load3dComposite();
  switchView("model");
  setNav("optimize");
  const change = Number(result.mass_change_pct);
  set3dStatus(
    Number.isFinite(change) && change > 0
      ? `3D 概念结果已生成：质量 ${fmt(result.mass_before_g / 1000, 2)} → ${fmt(
          result.mass_after_g / 1000,
          2,
        )} kg（+${fmt(change, 1)}%）。粗体素结果反而增重，不能当作减重结论。`
      : `3D 概念结果已生成：质量 ${fmt(result.mass_before_g / 1000, 2)} → ${fmt(
          result.mass_after_g / 1000,
          2,
        )} kg（${change > 0 ? "+" : ""}${fmt(change, 1)}%）。粗体素，不可制造。`,
    Number.isFinite(change) && change > 0,
  );
  step(
    `3D 概念优化：${grid} 体素 · 质量 ${fmt(result.mass_before_g / 1000, 2)} → ${fmt(
      result.mass_after_g / 1000,
      2,
    )} kg（${result.mass_change_pct > 0 ? "+" : ""}${fmt(result.mass_change_pct, 1)}%）· ${fmt(
      result.solve_elapsed_s,
      0,
    )} s`,
  );
}

async function show3dResult() {
  if (!currentRunId || !optimized3dUrl) {
    toast("这条记录还没有 3D 概念结果，先运行一次 3D 概念优化");
    return;
  }
  modelChoiceEpoch += 1;
  showingOptimized = false;
  showing3d = true;
  closeProcess();
  switchView("model");
  await load3dComposite();
  renderModelBar();
  renderMetrics(lastReport);
  renderPanel({ report: lastReport, params: lastParams });
}

function poll3d(jobId, runId = currentRunId, choiceEpoch = modelChoiceEpoch) {
  window.clearInterval(opt3dTimer);
  opt3dTimer = window.setInterval(async () => {
    if (currentRunId !== runId) {
      window.clearInterval(opt3dTimer);
      opt3dTimer = null;
      opt3dJobId = null;
      return;
    }
    try {
      const r = await fetch(`/api/optimize3d/${encodeURIComponent(jobId)}`);
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);
      if (currentRunId !== runId) {
        window.clearInterval(opt3dTimer);
        opt3dTimer = null;
        opt3dJobId = null;
        return;
      }
      if (d.status === "done") {
        window.clearInterval(opt3dTimer);
        opt3dTimer = null;
        opt3dJobId = null;
        await apply3dResult(d.result, runId, modelChoiceEpoch === choiceEpoch);
      } else if (d.status === "error") {
        window.clearInterval(opt3dTimer);
        opt3dTimer = null;
        opt3dJobId = null;
        renderModelBar();
        renderPanel({ report: lastReport, params: lastParams });
        set3dStatus(`3D 计算失败：${d.error || "未知错误"}`, true);
      } else {
        const p = d.progress || {};
        set3dStatus(
          `3D 后台计算：${p.iter || 0}/${p.maxiter || "—"} 次迭代 · 柔度 ${fmt(p.compliance, 3)} · ${fmt(
            p.elapsed_s,
            0,
          )} s`,
        );
      }
    } catch (err) {
      window.clearInterval(opt3dTimer);
      opt3dTimer = null;
      opt3dJobId = null;
      renderModelBar();
      renderPanel({ report: lastReport, params: lastParams });
      set3dStatus(`3D 状态查询失败：${err.message}`, true);
    }
  }, 1500);
}

async function start3d() {
  if (!currentRunId) {
    toast("先生成一条结构，再跑 3D 概念优化");
    return;
  }
  if (opt3dJobId) return;
  const runId = currentRunId;
  const choiceEpoch = modelChoiceEpoch;
  const btns = document.querySelectorAll('[data-opt3d], button[data-model="after3d"]');
  btns.forEach((b) => {
    b.disabled = true;
  });
  set3dStatus("正在提交 3D 概念任务…");
  try {
    const r = await fetch(`/api/runs/${encodeURIComponent(runId)}/optimize3d`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ force: Boolean(lastReport?.optimize3d?.status === "done") }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);
    if (currentRunId !== runId) return;
    if (d.status === "done" && d.result) {
      await apply3dResult(d.result, runId, modelChoiceEpoch === choiceEpoch);
      return;
    }
    opt3dJobId = d.job_id;
    renderPanel({ report: lastReport, params: lastParams });
    renderModelBar();
    set3dStatus("已排队，等待 3D 求解…");
    poll3d(d.job_id, runId, choiceEpoch);
  } catch (err) {
    if (currentRunId !== runId) return;
    opt3dJobId = null;
    btns.forEach((b) => {
      if (b.isConnected) b.disabled = false;
    });
    renderModelBar();
    renderPanel({ report: lastReport, params: lastParams });
    set3dStatus(`3D 启动失败：${err.message}`, true);
  }
}

function paramErrorText(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg || item.message || JSON.stringify(item)).join("；");
  }
  if (detail && Array.isArray(detail.errors)) {
    return `${detail.message || "参数校验失败"}：${detail.errors
      .map((item) => `${item.path || "参数"} ${item.expected || ""}`.trim())
      .join("；")}`;
  }
  return detail ? JSON.stringify(detail) : "未知错误";
}

function startParamEdit() {
  if (!currentRunId || !lastParams) {
    toast("当前没有可编辑的参数");
    return;
  }
  paramEditing = true;
  paramDraft = JSON.parse(JSON.stringify(lastParams));
  paramEditError = "";
  paramEditBusy = false;
  renderPanel({ report: lastReport, params: lastParams });
}

function updateParamDraft(input) {
  const field = input.dataset.paramField;
  if (!field || !paramDraft) return;
  let value = input.value;
  if (input.tagName === "SELECT") {
    if (field === "stretcher" || field === "truss") value = value === "true";
    else if (field === "leg_count" || field === "pier_count" || field === "levels") value = parseInt(value, 10);
  } else {
    value = value === "" ? null : Number(value);
    if (field === "leg_count" || field === "pier_count" || field === "levels") value = parseInt(value, 10);
  }
  paramDraft[field] = value;
}

function cancelParamEdit() {
  paramEditing = false;
  paramDraft = null;
  paramEditError = "";
  paramEditBusy = false;
  renderPanel({ report: lastReport, params: lastParams });
}

async function applyParamEdit() {
  if (!paramDraft || paramEditBusy || !currentRunId) return;
  const baseRunId = currentRunId;
  paramEditBusy = true;
  paramEditError = "";
  renderPanel({ report: lastReport, params: lastParams });
  try {
    const res = await fetch(`/api/runs/${encodeURIComponent(baseRunId)}/params`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ params: paramDraft, optimize: el.optimize.checked }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(paramErrorText(data.detail));
    paramEditing = false;
    paramDraft = null;
    paramEditBusy = false;
    await renderRun(data);
    const changes = Object.keys((data.report && data.report.param_edit && data.report.param_edit.changes) || {});
    bubble(
      `参数卡编辑已重算：${changes.length} 项变更，已另存为新记录（原记录保留）。`,
      "bot summary",
    );
    step(`参数卡编辑：${changes.join("、") || "参数已更新"}`);
  } catch (err) {
    paramEditBusy = false;
    paramEditError = err.message || "参数重算失败";
    renderPanel({ report: lastReport, params: lastParams });
  }
}

el.panel.addEventListener("click", async (e) => {
  if (e.target.closest("[data-edit-params]")) {
    startParamEdit();
    return;
  }
  if (e.target.closest("[data-cancel-params]")) {
    cancelParamEdit();
    return;
  }
  if (e.target.closest("[data-apply-params]")) {
    await applyParamEdit();
    return;
  }
  if (e.target.closest("[data-opt3d-view]")) {
    show3dResult().catch((err) => toast(`3D 概念视图加载失败：${err.message || "未知错误"}`));
    return;
  }
  if (e.target.closest("[data-opt3d]")) start3d();
  if (e.target.closest("[data-volume]")) showVolume();
});
el.panel.addEventListener("input", (e) => {
  const input = e.target.closest("[data-param-field]");
  if (input) updateParamDraft(input);
});
el.panel.addEventListener("change", (e) => {
  const input = e.target.closest("[data-param-field]");
  if (input) updateParamDraft(input);
});

function switchView(view) {
  if (view !== "model" && blueprintMode) setBlueprintMode(false, false);
  if (view !== "model") stopSectionScan();
  if (view !== "stress") hideStressProbe();
  if (view !== "model" && processOpen) closeProcess();
  currentView = view;
  const isVolume = view === "volume";
  el.overlay.classList.toggle("hidden", view !== "density");
  el.overlay.classList.toggle("density-mode", view === "density");
  [...el.tabs.children].forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  el.stressBtn.classList.toggle("active", view === "stress");
  el.densityBtn.classList.toggle("active", view === "density");
  el.volumeBtn.classList.toggle("active", isVolume);
  if (el.volumePanel) {
    el.volumePanel.hidden = !isVolume;
    el.volumePanel.classList.toggle("hidden", !isVolume);
  }
  if (currentMesh) {
    const xray = isVolume && xrayMode;
    currentMesh.visible = !isVolume || xray;
    currentMesh.renderOrder = xray ? 9 : 0;
  }
  if (ghostMesh) ghostMesh.visible = !isVolume && showing3d && !wireframe;
  if (volumeMesh) volumeMesh.visible = isVolume;
  if (volumeCage) volumeCage.visible = isVolume;
  if (volumeCap) volumeCap.visible = isVolume && !xrayMode;
  if (blueprintMode && view === "model") applyBlueprintVisual();
  else if (isVolume) {
    if (xrayMode) applyXrayMaterial();
    else showNormalMaterial();
  } else applyStressColors(view === "stress");
  if (isVolume) updateVolumeLegend();
  else if (view === "model" && (showing3d || showingOptimized)) updateOptimizedLegend();
  else updateLegend();
  updateSectionCap();
  updateContactShadow();
  renderFrame();
}

function showTab(view, runId) {
  if (view !== "model" && !runId) {
    toast("先生成一条结构，再切云图/材料分布");
    return;
  }
  if (view === "volume") {
    showVolume(runId);
    return;
  }
  if (view === "density" && !optimizedUrl && !optimized3dUrl) {
    toast("当前结果没有优化密度场，生成时勾选「拓扑优化」");
    return;
  }
  if (view === "stress") {
    const reason = stressViewGuardMessage();
    if (reason) {
      toast(reason);
      return;
    }
  }
  switchView(view);
  if (view === "stress") {
    updateLegend();
    if (showingOptimized && currentRunId) {
      ensureStressField(currentRunId).then((field) => {
        if (!field || currentView !== "stress") return;
        applyStressColors(true);
        updateLegend();
      });
    }
  } else if (view === "density") {
    const img = showing3d && optimized3dDensityUrl ? optimized3dDensityUrl : `/runs/${runId}/optimize/density.png`;
    el.overlay.innerHTML = `<img src="${img}" alt="材料分布" />`;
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
  abandon3dPolling();
  currentRunId = data.run_id;
  lastReport = data.report || {};
  paramEditing = false;
  paramDraft = null;
  paramEditError = "";
  paramEditBusy = false;
  showingOptimized = false;
  showing3d = false;
  closeProcess();
  densityHistory = null;
  densityHistoryRun = null;
  disposeStressField();
  disposeVolumeMesh();
  disposeGhostMesh();
  const opt = lastReport.optimize || {};
  const opt3d = lastReport.optimize3d || {};
  optimizedUrl = opt.optimized_panel_stl || opt.optimized_stl
    ? `/runs/${data.run_id}/optimize/optimized_panel.stl`
    : opt.optimized_assembly_stl
      ? `/runs/${data.run_id}/optimize/optimized_assembly.stl`
      : null;
  optimized3dUrl = opt3d.status === "done" && opt3d.optimized_stl ? `/runs/${data.run_id}/optimize3d/optimized_3d.stl` : null;
  optimized3dSupportUrl = optimized3dUrl && opt3d.support_stl ? `/runs/${data.run_id}/optimize3d/optimized_3d_support.stl` : null;
  optimized3dPanelUrl = optimized3dUrl && opt3d.panel_stl ? `/runs/${data.run_id}/optimize3d/optimized_3d_panels.stl` : null;
  optimized3dDensityUrl = optimized3dUrl ? `/runs/${data.run_id}/optimize3d/density_3d.png` : null;
  const hasVolume = Boolean(opt3d.status === "done" && opt3d.density_volume && opt3d.density_volume.bin);
  optimized3dVolumeUrl = hasVolume ? `/runs/${data.run_id}/optimize3d/density_3d.bin` : null;
  optimized3dVolumeMetaUrl = hasVolume ? `/runs/${data.run_id}/optimize3d/density_3d.json` : null;
  renderHeading(data);
  renderModelBar();
  refreshProcessAvailability();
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
  optimized3dUrl = null;
  optimized3dSupportUrl = null;
  optimized3dPanelUrl = null;
  optimized3dDensityUrl = null;
  optimized3dVolumeUrl = null;
  optimized3dVolumeMetaUrl = null;
  closeProcess();
  densityHistory = null;
  densityHistoryRun = null;
  disposeStressField();
  disposeVolumeMesh();
  disposeGhostMesh();
  showingOptimized = false;
  showing3d = false;
  paramEditing = false;
  paramDraft = null;
  paramEditError = "";
  paramEditBusy = false;
  opt3dJobId = null;
  window.clearInterval(opt3dTimer);
  opt3dTimer = null;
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
    if (plan.param === "material" && plan.to_material) {
      bubble(
        `微调完成：材料 ${MATERIAL_LABELS[plan.from_material] || plan.from_material} → ` +
          `${MATERIAL_LABELS[plan.to_material] || plan.to_material}，` +
          `质量与安全系数已按新材料重算。`,
        "bot summary",
      );
    } else if (plan.from_mm) {
      const dirLabel = plan.direction === "thicker" ? "加粗" : "变细";
      bubble(
        `微调完成（${dirLabel}）：腿 ${plan.from_mm} → ${plan.to_mm} mm，载荷仍 ${plan.kept_load_kg} kg，` +
          `腿部安全系数 ${Number(plan.safety_at_best).toFixed(1)}（目标 ${plan.target_safety ?? "—"}）。` +
          (plan.cap_reason ? `（${plan.cap_reason}）` : ""),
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
  abandon3dPolling();
  paramEditing = false;
  paramDraft = null;
  paramEditError = "";
  paramEditBusy = false;
  closeProcess();
  densityHistory = null;
  densityHistoryRun = null;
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
      disposeBlueprintEdges();
      scene.remove(currentMesh);
      currentMesh.geometry.dispose();
      currentMesh.material.dispose();
      currentMesh = null;
    }
    if (blueprintMode) setBlueprintMode(false);
    stopSectionScan();
    disposeSectionCapMesh();
    currentRunId = null;
    optimizedUrl = null;
    optimized3dUrl = null;
    optimized3dSupportUrl = null;
    optimized3dPanelUrl = null;
    optimized3dDensityUrl = null;
    optimized3dVolumeUrl = null;
    optimized3dVolumeMetaUrl = null;
    disposeVolumeMesh();
    disposeGhostMesh();
    showingOptimized = false;
    showing3d = false;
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
  const opt3d = report.optimize3d || {};
  optimizedUrl = opt.optimized_panel_stl || opt.optimized_stl
    ? `/runs/${runId}/optimize/optimized_panel.stl`
    : opt.optimized_assembly_stl
      ? `/runs/${runId}/optimize/optimized_assembly.stl`
      : null;
  optimized3dUrl = opt3d.status === "done" && opt3d.optimized_stl ? `/runs/${runId}/optimize3d/optimized_3d.stl` : null;
  optimized3dSupportUrl = optimized3dUrl && opt3d.support_stl ? `/runs/${runId}/optimize3d/optimized_3d_support.stl` : null;
  optimized3dPanelUrl = optimized3dUrl && opt3d.panel_stl ? `/runs/${runId}/optimize3d/optimized_3d_panels.stl` : null;
  optimized3dDensityUrl = optimized3dUrl ? `/runs/${runId}/optimize3d/density_3d.png` : null;
  const hasVolume = Boolean(opt3d.status === "done" && opt3d.density_volume && opt3d.density_volume.bin);
  optimized3dVolumeUrl = hasVolume ? `/runs/${runId}/optimize3d/density_3d.bin` : null;
  optimized3dVolumeMetaUrl = hasVolume ? `/runs/${runId}/optimize3d/density_3d.json` : null;
  if (!hasVolume) disposeVolumeMesh();
  const qs = new URLSearchParams(window.location.search);
  const mat = qs.get("material");
  if (mat && MATERIALS[mat]) currentMaterial = mat;
  showing3d = qs.get("view") === "opt3d" && !!optimized3dUrl;
  showingOptimized = !showing3d && qs.get("view") === "opt" && !!optimizedUrl;
  renderHeading({ params, report });
  renderModelBar();
  refreshProcessAvailability();
  if (showing3d) {
    await load3dComposite();
  } else {
    await loadStl(showingOptimized ? optimizedUrl : `/runs/${runId}/model.stl`, showingOptimized ? 0x5a8fc4 : undefined);
  }
  renderMetrics(report);
  renderPanel({ report, params, params_human: report.params_human || "" });
  el.panel.dataset.runId = runId;
  const tab = qs.get("tab");
  showTab(tab === "stress" || tab === "density" || tab === "volume" ? tab : "model", runId);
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
    if (ghostMesh) ghostMesh.visible = showing3d && !wireframe && currentView !== "volume";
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
    if (!optimizedUrl && !optimized3dUrl) {
      toast("当前结果没有优化件，生成时勾选「拓扑优化」，或先跑 3D 概念优化");
      return;
    }
    setNav("optimize");
    modelChoiceEpoch += 1;
    showing3d = !optimizedUrl && !!optimized3dUrl;
    showingOptimized = !showing3d && !!optimizedUrl;
    switchView("model");
    if (showing3d) await load3dComposite();
    else await loadStl(cacheBust(optimizedUrl), 0x5a8fc4);
    renderModelBar();
    renderMetrics(lastReport);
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
  if (currentView === "stress") {
    switchView("model");
    return;
  }
  const openStress = async () => {
    if (!showingOptimized && optimizedUrl && stressFieldAvailable()) {
      showing3d = false;
      showingOptimized = true;
      await loadStl(cacheBust(optimizedUrl), 0x5a8fc4);
      renderModelBar();
      renderMetrics(lastReport);
    }
    showTab("stress", currentRunId);
  };
  openStress().catch((err) => toast(`应力云图加载失败：${err.message || "未知错误"}`));
});
el.densityBtn.addEventListener("click", () => {
  if (currentView === "density") switchView("model");
  else showTab("density", currentRunId);
});
el.processBtn.addEventListener("click", () => {
  openProcess().catch((err) => toast(`优化过程加载失败：${err.message || "未知错误"}`));
});
el.processClose.addEventListener("click", closeProcess);
el.processSlider.addEventListener("input", (e) => {
  stopProcessPlayback();
  setProcessFrame(Number(e.target.value));
});
el.processPlay.addEventListener("click", toggleProcessPlayback);
el.processSupport?.addEventListener("change", updateBoundaryLabels);
el.processLoad?.addEventListener("change", updateBoundaryLabels);
el.processOffsetX?.addEventListener("input", (e) => {
  if (el.processOffsetXValue) el.processOffsetXValue.textContent = Number(e.target.value).toFixed(2);
});
el.processReoptimize?.addEventListener("click", () => {
  reoptimizeBoundary().catch((err) => toast(`重算失败：${err.message || "未知错误"}`));
});
el.sectionBtn?.addEventListener("click", () => setSectionEnabled(!sectionEnabled));
el.sectionClose?.addEventListener("click", () => setSectionEnabled(false));
el.sectionSlider?.addEventListener("input", (e) => {
  stopSectionScan();
  setSectionRatio(e.target.value);
});
el.sectionScan?.addEventListener("click", toggleSectionScan);
el.blueprintBtn?.addEventListener("click", () => setBlueprintMode(!blueprintMode));
el.envBtn?.addEventListener("click", () => {
  const open = el.envPanel.classList.contains("hidden");
  el.envPanel.classList.toggle("hidden", !open);
  el.envPanel.toggleAttribute("hidden", !open);
  el.envBtn.classList.toggle("active", open);
});
el.envClose?.addEventListener("click", () => {
  el.envPanel.classList.add("hidden");
  el.envPanel.setAttribute("hidden", "");
  el.envBtn.classList.remove("active");
});
el.envPanel?.querySelectorAll("[data-env]").forEach((button) => {
  button.addEventListener("click", () => applyLightPreset(button.dataset.env, true));
});
el.envPanel?.querySelectorAll("[data-scene]").forEach((button) => {
  button.addEventListener("click", () => applyScenePreset(button.dataset.scene, true));
});
el.ssaoToggle?.addEventListener("change", (event) => setSSAOEnabled(event.target.checked));
document.addEventListener("pointerdown", (event) => {
  if (!el.envPanel || el.envPanel.classList.contains("hidden")) return;
  if (el.envPanel.contains(event.target) || el.envBtn?.contains(event.target)) return;
  el.envPanel.classList.add("hidden");
  el.envPanel.setAttribute("hidden", "");
  el.envBtn?.classList.remove("active");
});
renderer.domElement.addEventListener("pointermove", updateStressProbe);
renderer.domElement.addEventListener("pointerleave", hideStressProbe);
el.volumeBtn.addEventListener("click", () => {
  if (currentView === "volume") switchView("model");
  else showVolume(currentRunId);
});
el.volumeThreshold.addEventListener("input", (e) => {
  volumeThreshold = Number(e.target.value);
  updateVolumeUniforms();
});
el.volumeOpacity.addEventListener("input", (e) => {
  volumeOpacity = Number(e.target.value);
  updateVolumeUniforms();
});
el.volumeSteps.addEventListener("input", (e) => {
  volumeSteps = Number(e.target.value);
  updateVolumeUniforms();
});
el.volumePalette?.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-volume-palette]");
  if (btn) setVolumePalette(btn.dataset.volumePalette);
});
el.volumeGradient?.addEventListener("click", () => setVolumeGradient(!volumeGradient));
el.volumeXray?.addEventListener("click", () => setXrayMode(!xrayMode));
el.compareBtn.addEventListener("click", async () => {
  if (!optimizedUrl) {
    toast("当前结果没有 2.5D 优化面板，生成时勾选「拓扑优化」");
    return;
  }
  const next2d = !showingOptimized;
  modelChoiceEpoch += 1;
  showing3d = false;
  showingOptimized = next2d;
  if (!showingOptimized) closeProcess();
  switchView("model");
  await loadStl(
    cacheBust(showingOptimized ? optimizedUrl : `/runs/${currentRunId}/model.stl`),
    showingOptimized ? 0x5a8fc4 : undefined,
  );
  renderModelBar();
  renderMetrics(lastReport);
});
el.isoBtn.addEventListener("click", () => setPreset("iso"));
el.viewPresets.addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-preset]");
  if (btn) setPreset(btn.dataset.preset);
});
el.resetBtn.addEventListener("click", () => {
  if (currentMesh) {
    frameObject(ghostMesh ? [currentMesh, ghostMesh] : currentMesh);
    setPreset("iso");
  }
});
el.wireBtn.addEventListener("click", () => {
  if (blueprintMode) {
    toast("工程图模式自带特征边线，退出后再切线框");
    return;
  }
  wireframe = !wireframe;
  if (currentMesh) currentMesh.material.wireframe = wireframe;
  if (ghostMesh) ghostMesh.visible = showing3d && !wireframe && currentView !== "volume";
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
applyLightPreset("studio");
applyScenePreset("none");
if (el.ssaoToggle) el.ssaoToggle.checked = ssaoEnabled;
resize();

tick();
el.densityBtn.disabled = true;
el.processBtn.disabled = true;
callHealth();
callExamples();
const initialRun = new URLSearchParams(window.location.search).get("run");
if (initialRun) {
  loadExisting(initialRun).catch((err) => bubble(`加载历史结果失败：${err.message}`, "bot"));
}



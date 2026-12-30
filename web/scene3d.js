import * as THREE from "./vendor/three.module.min.js";
import { OrbitControls } from "./vendor/OrbitControls.js";

const COURSE_HEX = {
  "CS 301": 0x355b7e,
  "MATH 240": 0x2f6449,
  "COGS 210": 0xb14e36,
  "ENG 195": 0xa56f20,
};

const COURSE_CSS = {
  "CS 301": "#2F4F6F",
  "MATH 240": "#2D5A43",
  "COGS 210": "#A8442E",
  "ENG 195": "#96631B",
};

const FALLBACK_COLORS = [0x355b7e, 0x2f6449, 0xb14e36, 0xa56f20, 0x62517d];

const CAMERA_PRESETS = {
  overview: { pos: new THREE.Vector3(3.6, 4.3, 4.7), target: new THREE.Vector3(0.0, 0.15, -0.15) },
  today: { pos: new THREE.Vector3(-1.85, 2.95, 3.15), target: new THREE.Vector3(-1.92, 0.14, 0.05) },
  board: { pos: new THREE.Vector3(0.0, 4.45, 4.15), target: new THREE.Vector3(0.0, 0.12, -0.05) },
  top: { pos: new THREE.Vector3(0.0, 6.4, 0.75), target: new THREE.Vector3(0.0, 0.0, -0.05) },
};

function colorForCourse(course) {
  const key = (course || "").trim().toUpperCase();
  if (COURSE_HEX[key]) return COURSE_HEX[key];
  let sum = 0;
  for (let i = 0; i < key.length; i += 1) sum += key.charCodeAt(i);
  return FALLBACK_COLORS[sum % FALLBACK_COLORS.length];
}

function cssForCourse(course) {
  const key = (course || "").trim().toUpperCase();
  return COURSE_CSS[key] || "#2F4F6F";
}

function timeToMinutes(hhmm) {
  const [h, m] = (hhmm || "08:30").split(":").map(Number);
  return (h || 0) * 60 + (m || 0);
}

function wrapLines(ctx, text, maxWidth, maxLines) {
  const words = String(text || "").split(/\s+/);
  const lines = [];
  let current = "";
  for (const word of words) {
    const test = current ? `${current} ${word}` : word;
    if (ctx.measureText(test).width > maxWidth && current) {
      lines.push(current);
      current = word;
      if (lines.length === maxLines - 1) break;
    } else {
      current = test;
    }
  }
  if (current) lines.push(current);
  if (lines.length === maxLines && words.length > 0) {
    const last = lines[maxLines - 1];
    if (ctx.measureText(last).width > maxWidth) {
      lines[maxLines - 1] = `${last.slice(0, 18)}…`;
    }
  }
  return lines.slice(0, maxLines);
}

function makeLabelTexture(topText, bottomText, bgColor, accentHex, textColor = "#11100E", anisotropy = 4) {
  const canvas = document.createElement("canvas");
  canvas.width = 640;
  canvas.height = 280;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = bgColor;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Bold left accent stripe
  ctx.fillStyle = accentHex;
  ctx.fillRect(0, 0, 22, canvas.height);

  // Crisp outer border
  ctx.strokeStyle = "rgba(17,16,14,0.28)";
  ctx.lineWidth = 6;
  ctx.strokeRect(3, 3, canvas.width - 6, canvas.height - 6);

  ctx.fillStyle = accentHex;
  ctx.font = "800 50px ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace";
  ctx.fillText(topText.slice(0, 20), 40, 76);

  ctx.fillStyle = textColor;
  ctx.font = "800 46px system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";
  const lines = wrapLines(ctx, bottomText, canvas.width - 70, 2);
  lines.forEach((line, i) => {
    ctx.fillText(line, 40, 152 + i * 56);
  });

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = anisotropy;
  return tex;
}

function makeHeaderTexture(dayShort, dateNum, isToday, anisotropy = 4) {
  const canvas = document.createElement("canvas");
  canvas.width = 384;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = isToday ? "#2D5A43" : "#E5DEC9";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.strokeStyle = isToday ? "#193828" : "rgba(17,16,14,0.25)";
  ctx.lineWidth = 6;
  ctx.strokeRect(3, 3, canvas.width - 6, canvas.height - 6);

  ctx.fillStyle = isToday ? "#FFFFFF" : "#11100E";
  ctx.font = "800 48px ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace";
  ctx.textAlign = "center";
  ctx.fillText(`${dayShort} ${dateNum}`, canvas.width / 2, 80);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = anisotropy;
  return tex;
}

function makeTaskCardTexture(task, accentHex, anisotropy = 4) {
  const canvas = document.createElement("canvas");
  canvas.width = 480;
  canvas.height = 540;
  const ctx = canvas.getContext("2d");

  const isDone = task.status === "Done";
  ctx.fillStyle = isDone ? "#EBF1EC" : "#FFFFFF";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Top course header bar
  ctx.fillStyle = isDone ? "#5A7B67" : accentHex;
  ctx.fillRect(0, 0, canvas.width, 102);

  ctx.strokeStyle = "rgba(17,16,14,0.28)";
  ctx.lineWidth = 8;
  ctx.strokeRect(4, 4, canvas.width - 8, canvas.height - 8);

  ctx.fillStyle = "#FFFFFF";
  ctx.font = "800 42px ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace";
  ctx.fillText(`${task.course}`, 30, 66);

  // Priority tag right
  ctx.textAlign = "right";
  ctx.font = "800 34px ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace";
  ctx.fillText(isDone ? "DONE" : String(task.priority || "").toUpperCase(), canvas.width - 30, 64);
  ctx.textAlign = "left";

  // Bold title
  ctx.fillStyle = isDone ? "#4F5E54" : "#11100E";
  ctx.font = "800 48px system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";
  const lines = wrapLines(ctx, task.title, canvas.width - 60, 4);
  lines.forEach((line, idx) => {
    ctx.fillText(line, 30, 184 + idx * 64);
  });

  // Footer due & minutes
  ctx.fillStyle = "#E8E2D5";
  ctx.fillRect(8, canvas.height - 92, canvas.width - 16, 84);
  ctx.fillStyle = "#11100E";
  ctx.font = "800 34px ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace";
  ctx.fillText(`DUE ${task.due_date.slice(5)} · ${task.remaining_minutes}M`, 30, canvas.height - 38);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = anisotropy;
  return tex;
}

function makeWoodTexture(anisotropy = 4) {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#6B4E37";
  ctx.fillRect(0, 0, 512, 512);
  for (let y = 0; y < 512; y += 4) {
    const shade = (Math.sin(y * 0.08) + Math.cos(y * 0.03)) * 8;
    ctx.fillStyle = shade > 0 ? "rgba(255,235,210,0.045)" : "rgba(20,12,6,0.06)";
    ctx.fillRect(0, y, 512, 3);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(2, 2);
  tex.anisotropy = anisotropy;
  return tex;
}

function makeBlotterTexture(anisotropy = 4) {
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = 700;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = "#F8F5EE";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Subtle outer stitching/rule
  ctx.strokeStyle = "#DED7C8";
  ctx.lineWidth = 8;
  ctx.strokeRect(14, 14, canvas.width - 28, canvas.height - 28);

  // Horizontal hour guide rules matching block layout
  ctx.strokeStyle = "#EAE3D5";
  ctx.lineWidth = 2;
  const labels = ["09:00", "12:00", "15:00", "18:00"];
  labels.forEach((lbl, idx) => {
    const y = 145 + idx * 140;
    ctx.beginPath();
    ctx.moveTo(76, y);
    ctx.lineTo(canvas.width - 42, y);
    ctx.stroke();

    ctx.fillStyle = "#8C8476";
    ctx.font = "700 20px ui-monospace, monospace";
    ctx.fillText(lbl, 22, y + 6);
  });

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = anisotropy;
  return tex;
}

export class CampusDeskScene {
  constructor(container, { onSelectBlock, onSelectTask } = {}) {
    this.container = container;
    this.onSelectBlock = onSelectBlock || (() => {});
    this.onSelectTask = onSelectTask || (() => {});
    this.blockMeshes = [];
    this.taskCardMeshes = [];
    this.headerMeshes = [];
    this.hoveredId = null;
    this.selectedId = null;
    this.selectedTaskId = null;
    this.lampMode = false;
    this.contextLost = false;

    this.camTargetGoal = CAMERA_PRESETS.overview.target.clone();
    this.camPosGoal = CAMERA_PRESETS.overview.pos.clone();
    this.isAnimatingCamera = false;

    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2(-99, -99);
    this.needsRender = true;
    this.shadowDirty = true;
    this.settleFrames = 24;
    this.shadowThrottle = 0;
    this.lastTime = performance.now();

    this._initThree();
    this._buildDeskEnvironment();
    this._bindEvents();
    this._animate();
  }

  requestRender(updateShadow = false, keepAliveFrames = 14) {
    this.needsRender = true;
    this.settleFrames = Math.max(this.settleFrames, keepAliveFrames);
    if (updateShadow) this.shadowDirty = true;
  }

  _responsiveFov(aspect) {
    if (aspect >= 1.1) return 38;
    return Math.min(58, Math.round(38 / Math.max(0.66, aspect * 0.94)));
  }

  _initThree() {
    const w = this.container.clientWidth || 800;
    const h = this.container.clientHeight || 600;
    const aspect = w / h;
    const dpr = window.devicePixelRatio || 1;
    const isLowPower = w < 700 || (navigator.hardwareConcurrency || 4) <= 4;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xefeae0);

    this.camera = new THREE.PerspectiveCamera(this._responsiveFov(aspect), aspect, 0.1, 60);
    this.camera.position.copy(w < 700 ? CAMERA_PRESETS.board.pos : CAMERA_PRESETS.overview.pos);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: "high-performance",
    });
    this.renderer.setSize(w, h);
    this.renderer.setPixelRatio(Math.min(dpr, 2.5));
    this.maxAnisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy() || 1);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.toneMapping = THREE.NoToneMapping;
    this.container.appendChild(this.renderer.domElement);

    this.renderer.domElement.addEventListener("webglcontextlost", (e) => {
      e.preventDefault();
      this.contextLost = true;
    });
    this.renderer.domElement.addEventListener("webglcontextrestored", () => {
      this.contextLost = false;
      this.requestRender(true);
    });

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.1;
    this.controls.rotateSpeed = 0.85;
    this.controls.zoomSpeed = 1.45;
    this.controls.panSpeed = 1.05;
    this.controls.minPolarAngle = 0.22;
    this.controls.maxPolarAngle = Math.PI / 2.35;
    this.controls.minAzimuthAngle = -Math.PI / 2.5;
    this.controls.maxAzimuthAngle = Math.PI / 2.5;
    this.controls.minDistance = 2.2;
    this.controls.maxDistance = 8.4;
    this.controls.enablePan = true;
    this.controls.screenSpacePanning = false;
    this.controls.touches = {
      ONE: THREE.TOUCH.ROTATE,
      TWO: THREE.TOUCH.DOLLY_PAN,
    };
    this.controls.target.copy(w < 700 ? CAMERA_PRESETS.board.target : CAMERA_PRESETS.overview.target);

    this.controls.addEventListener("start", () => {
      this.isAnimatingCamera = false;
      this.controls.enableDamping = true;
      this.requestRender(false, 20);
    });
    this.controls.addEventListener("change", () => {
      this.requestRender();
    });

    // Studio Daylight + Warm Desk Lamp Rig
    this.hemiLight = new THREE.HemisphereLight(0xfffaf0, 0xd8cfc0, 1.1);
    this.scene.add(this.hemiLight);

    this.sunLight = new THREE.DirectionalLight(0xfff7ea, 1.45);
    this.sunLight.position.set(4.2, 7.5, 4.4);
    this.sunLight.castShadow = true;
    const sunShadowRes = isLowPower ? 512 : 1024;
    this.sunLight.shadow.mapSize.set(sunShadowRes, sunShadowRes);
    this.sunLight.shadow.camera.near = 1;
    this.sunLight.shadow.camera.far = 18;
    this.sunLight.shadow.camera.left = -5.2;
    this.sunLight.shadow.camera.right = 5.2;
    this.sunLight.shadow.camera.top = 5.2;
    this.sunLight.shadow.camera.bottom = -5.2;
    this.sunLight.shadow.bias = -0.0006;
    this.scene.add(this.sunLight);

    this.lampSpot = new THREE.SpotLight(0xffcf87, 0, 12, Math.PI / 3.4, 0.55, 1.2);
    this.lampSpot.position.set(-3.15, 2.55, -1.6);
    this.lampSpot.target.position.set(-0.2, 0.0, 0.15);
    this.lampSpot.castShadow = false;
    this.lampSpot.shadow.mapSize.set(512, 512);
    this.scene.add(this.lampSpot);
    this.scene.add(this.lampSpot.target);
  }

  _buildDeskEnvironment() {
    // Walnut Desk Slab with wood grain
    const desk = new THREE.Mesh(
      new THREE.BoxGeometry(9.6, 0.36, 6.2),
      new THREE.MeshStandardMaterial({
        map: makeWoodTexture(this.maxAnisotropy),
        roughness: 0.72,
        metalness: 0.04,
      })
    );
    desk.position.set(0, -0.22, -0.1);
    desk.receiveShadow = true;
    this.scene.add(desk);

    // Subtle Studio Floor Shadow Catcher
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 40),
      new THREE.ShadowMaterial({ opacity: 0.12 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -0.41;
    floor.receiveShadow = true;
    this.scene.add(floor);

    // Warm Cream Blotter Pad with subtle time grid
    const blotter = new THREE.Mesh(
      new THREE.BoxGeometry(5.8, 0.04, 3.95),
      new THREE.MeshStandardMaterial({
        map: makeBlotterTexture(this.maxAnisotropy),
        roughness: 0.9,
      })
    );
    blotter.position.set(0, -0.02, 0.1);
    blotter.receiveShadow = true;
    blotter.castShadow = true;
    this.scene.add(blotter);

    // Walnut Upright Task-Card Holder Rail behind the blotter
    const rail = new THREE.Mesh(
      new THREE.BoxGeometry(5.4, 0.09, 0.36),
      new THREE.MeshStandardMaterial({ color: 0x4f3827, roughness: 0.65 })
    );
    rail.position.set(0, 0.02, -2.26);
    rail.castShadow = true;
    rail.receiveShadow = true;
    this.scene.add(rail);

    // 5-Day Lane Divider Ribs
    const ribMat = new THREE.MeshStandardMaterial({ color: 0xdfd8c9, roughness: 0.85 });
    for (let i = 0; i <= 5; i += 1) {
      const x = -2.45 + i * 0.98;
      const rib = new THREE.Mesh(new THREE.BoxGeometry(0.025, 0.025, 3.32), ribMat);
      rib.position.set(x, 0.012, 0.25);
      rib.receiveShadow = true;
      this.scene.add(rib);
    }

    // Dynamic Groups
    this.boardGroup = new THREE.Group();
    this.scene.add(this.boardGroup);

    this.taskRackGroup = new THREE.Group();
    this.scene.add(this.taskRackGroup);

    // Selection indicator frame on the blotter
    this.selectionRing = new THREE.Mesh(
      new THREE.BoxGeometry(0.94, 0.014, 0.34),
      new THREE.MeshBasicMaterial({ color: 0x2d5a43, transparent: true, opacity: 0.32 })
    );
    this.selectionRing.visible = false;
    this.selectionRing.position.y = 0.009;
    this.scene.add(this.selectionRing);

    // Brass & Cream Desk Lamp (Back-left)
    const brassMat = new THREE.MeshStandardMaterial({ color: 0xc29b59, metalness: 0.72, roughness: 0.3 });
    const creamMat = new THREE.MeshStandardMaterial({ color: 0xf5efe2, roughness: 0.65 });
    const lampGroup = new THREE.Group();
    lampGroup.position.set(-3.75, -0.04, -1.75);

    const base = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.46, 0.08, 32), brassMat);
    base.position.y = 0.04;
    base.castShadow = true;
    lampGroup.add(base);

    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.045, 2.25, 16), brassMat);
    stem.position.y = 1.15;
    stem.castShadow = true;
    lampGroup.add(stem);

    const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.032, 0.92, 16), brassMat);
    arm.position.set(0.32, 2.38, 0.14);
    arm.rotation.z = -Math.PI / 3.1;
    arm.rotation.y = -0.35;
    arm.castShadow = true;
    lampGroup.add(arm);

    const shade = new THREE.Mesh(new THREE.ConeGeometry(0.36, 0.42, 28, 1, true), creamMat);
    shade.position.set(0.68, 2.45, 0.22);
    shade.rotation.z = -0.32;
    shade.castShadow = true;
    lampGroup.add(shade);

    this.bulbMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.11, 16, 16),
      new THREE.MeshStandardMaterial({ color: 0xfff3d4, emissive: 0xffb85c, emissiveIntensity: 0.15 })
    );
    this.bulbMesh.position.set(0.66, 2.32, 0.22);
    lampGroup.add(this.bulbMesh);
    this.scene.add(lampGroup);

    // Ceramic Coffee Mug + Cork Coaster (Right edge)
    const coaster = new THREE.Mesh(
      new THREE.CylinderGeometry(0.34, 0.34, 0.03, 28),
      new THREE.MeshStandardMaterial({ color: 0xb9966e, roughness: 0.9 })
    );
    coaster.position.set(3.65, -0.025, 0.95);
    coaster.receiveShadow = true;
    this.scene.add(coaster);

    const mug = new THREE.Mesh(
      new THREE.CylinderGeometry(0.24, 0.22, 0.46, 28),
      new THREE.MeshStandardMaterial({ color: 0xebe4d5, roughness: 0.5 })
    );
    mug.position.set(3.65, 0.22, 0.95);
    mug.castShadow = true;
    mug.receiveShadow = true;
    this.scene.add(mug);

    const coffee = new THREE.Mesh(
      new THREE.CylinderGeometry(0.21, 0.21, 0.02, 24),
      new THREE.MeshStandardMaterial({ color: 0x3a2417, roughness: 0.25 })
    );
    coffee.position.set(3.65, 0.43, 0.95);
    this.scene.add(coffee);

    // Stacked Academic Notebooks (Back-right)
    const book1 = new THREE.Mesh(
      new THREE.BoxGeometry(1.15, 0.13, 1.55),
      new THREE.MeshStandardMaterial({ color: 0x2f4f6f, roughness: 0.78 })
    );
    book1.position.set(3.75, 0.025, -1.35);
    book1.rotation.y = -0.14;
    book1.castShadow = true;
    book1.receiveShadow = true;
    this.scene.add(book1);

    const book2 = new THREE.Mesh(
      new THREE.BoxGeometry(1.02, 0.1, 1.4),
      new THREE.MeshStandardMaterial({ color: 0xa8442e, roughness: 0.78 })
    );
    book2.position.set(3.72, 0.14, -1.38);
    book2.rotation.y = 0.08;
    book2.castShadow = true;
    book2.receiveShadow = true;
    this.scene.add(book2);
  }

  _disposeGroup(group) {
    while (group.children.length > 0) {
      const child = group.children.pop();
      group.remove(child);
      child.traverse((node) => {
        if (node.geometry) node.geometry.dispose();
        if (node.material) {
          const mats = Array.isArray(node.material) ? node.material : [node.material];
          mats.forEach((m) => {
            if (!m) return;
            if (m.map) m.map.dispose();
            m.dispose();
          });
        }
      });
    }
  }

  setScheduleData(horizonDays, blocks, dayStart = "08:30", dayEnd = "21:30", tasks = []) {
    const prevById = new Map();
    const prevByKey = new Map();
    for (const oldGroup of this.blockMeshes) {
      const b = oldGroup.userData.block;
      const snap = { x: oldGroup.position.x, y: oldGroup.position.y, z: oldGroup.position.z };
      if (b?.id != null) prevById.set(b.id, snap);
      if (b) {
        const key = `${b.course}|${b.title}|${b.block_type}`;
        if (!prevByKey.has(key)) prevByKey.set(key, []);
        prevByKey.get(key).push(snap);
      }
    }

    this._disposeGroup(this.boardGroup);
    this._disposeGroup(this.taskRackGroup);
    this.blockMeshes = [];
    this.taskCardMeshes = [];
    this.headerMeshes = [];

    // 1. Day Header Tiles
    const dayIndexMap = new Map();
    horizonDays.forEach((iso, idx) => {
      dayIndexMap.set(iso, idx);
      const dt = new Date(`${iso}T12:00:00`);
      const dayLabel = idx === 0 ? "TODAY" : dt.toLocaleDateString("en-US", { weekday: "short" }).toUpperCase();
      const dateNum = dt.getDate().toString();
      const headerMat = new THREE.MeshStandardMaterial({
        map: makeHeaderTexture(dayLabel, dateNum, idx === 0, this.maxAnisotropy),
        roughness: 0.72,
      });
      const header = new THREE.Mesh(new THREE.BoxGeometry(0.88, 0.045, 0.34), headerMat);
      header.position.set(-1.96 + idx * 0.98, 0.024, -1.58);
      header.castShadow = true;
      header.receiveShadow = true;
      this.boardGroup.add(header);
      this.headerMeshes.push(header);
    });

    // 2. Stepped 3D Study & Class Cards on the Board
    const minStart = timeToMinutes(dayStart);
    const minEnd = Math.max(minStart + 120, timeToMinutes(dayEnd));
    const span = minEnd - minStart;
    const zTop = -1.24;
    const zSpan = 3.04;

    blocks.forEach((block, index) => {
      const colIdx = dayIndexMap.get(block.block_date);
      if (colIdx === undefined) return;

      const sMin = Math.max(minStart, timeToMinutes(block.start_time));
      const eMin = Math.min(minEnd, Math.max(sMin + 25, timeToMinutes(block.end_time)));
      const fracStart = (sMin - minStart) / span;
      const fracLen = (eMin - sMin) / span;

      const depth = Math.max(0.32, fracLen * zSpan - 0.03);
      const width = 0.88;
      const isClass = block.block_type === "Class";
      const isDone = block.status === "Completed";
      const isSkipped = block.status === "Skipped";

      let baseHeight = isClass ? 0.06 : block.energy === "Deep" ? 0.16 : 0.11;
      if (isDone) baseHeight = 0.05;
      if (isSkipped) baseHeight = 0.04;

      const baseHex = isClass ? 0x8b8478 : colorForCourse(block.course);
      const accentCss = isClass ? "#635F57" : cssForCourse(block.course);
      const topBg = isClass ? "#ECE7DC" : isDone ? "#E4EDE7" : isSkipped ? "#EAE6DE" : "#FFFEFA";

      const cardGroup = new THREE.Group();

      // Colored 3D Base Pedestal
      const plinthMat = new THREE.MeshStandardMaterial({
        color: isDone ? 0x6f8d7b : isSkipped ? 0xb5afa3 : baseHex,
        roughness: 0.52,
      });
      const plinth = new THREE.Mesh(new THREE.BoxGeometry(width, baseHeight, depth), plinthMat);
      plinth.position.y = baseHeight / 2;
      plinth.castShadow = true;
      plinth.receiveShadow = true;
      cardGroup.add(plinth);

      // Raised & Tilted 3D Paper Card Cap
      const topTex = makeLabelTexture(
        `${block.start_time} ${block.course}`,
        block.title,
        topBg,
        accentCss,
        isDone ? "#2D5A43" : "#11100E",
        this.maxAnisotropy
      );
      const capEdgeMat = new THREE.MeshStandardMaterial({ color: 0xe6dfd2, roughness: 0.7 });
      const capFaceMat = new THREE.MeshStandardMaterial({ map: topTex, roughness: 0.62 });
      const capH = 0.042;
      const cardCap = new THREE.Mesh(
        new THREE.BoxGeometry(width - 0.04, capH, depth - 0.03),
        [capEdgeMat, capEdgeMat, capFaceMat, capEdgeMat, capEdgeMat, capEdgeMat]
      );
      cardCap.position.y = baseHeight + capH / 2;
      if (!isClass && !isDone && !isSkipped) {
        cardCap.rotation.x = -0.09; // Subtle tilt toward viewer like a 3D desk card
      }
      cardCap.castShadow = true;
      cardCap.receiveShadow = true;
      cardGroup.add(cardCap);

      // Raised 3D Status Stud on top-right corner
      const studColor = isDone ? 0x2d5a43 : isClass ? 0x7d766a : block.energy === "Deep" ? 0xa8442e : 0xc29b59;
      const stud = new THREE.Mesh(
        new THREE.CylinderGeometry(0.036, 0.042, 0.028, 16),
        new THREE.MeshStandardMaterial({ color: studColor, roughness: 0.4, metalness: 0.2 })
      );
      stud.position.set(width / 2 - 0.09, baseHeight + capH + 0.012, -depth / 2 + 0.08);
      cardGroup.add(stud);

      const x = -1.96 + colIdx * 0.98;
      const z = zTop + fracStart * zSpan + depth / 2;
      const restY = 0.005;

      const key = `${block.course}|${block.title}|${block.block_type}`;
      const prev =
        prevById.get(block.id) ||
        (prevByKey.get(key)?.length ? prevByKey.get(key).shift() : null);

      if (prev) {
        cardGroup.position.set(prev.x, prev.y, prev.z);
      } else {
        cardGroup.position.set(x, restY + 0.14 + (index % 4) * 0.02, z);
      }

      cardGroup.userData = {
        kind: "block",
        block,
        targetX: x,
        targetZ: z,
        depth,
        restY,
      };
      cardGroup.traverse((n) => {
        n.userData.cardRoot = cardGroup;
      });

      this.boardGroup.add(cardGroup);
      this.blockMeshes.push(cardGroup);
    });

    // 3. Upright 3D Task Cards Standing in the Back Desk Rail
    const displayTasks = tasks.slice(0, 5);
    const startX = -((displayTasks.length - 1) * 1.04) / 2;
    displayTasks.forEach((task, i) => {
      const accentHex = cssForCourse(task.course);
      const cardTex = makeTaskCardTexture(task, accentHex, this.maxAnisotropy);
      const edgeMat = new THREE.MeshStandardMaterial({ color: 0xe3dccd, roughness: 0.72 });
      const faceMat = new THREE.MeshStandardMaterial({ map: cardTex, roughness: 0.6 });

      const tGroup = new THREE.Group();
      const cardMesh = new THREE.Mesh(
        new THREE.BoxGeometry(0.84, 0.94, 0.045),
        [edgeMat, edgeMat, edgeMat, edgeMat, faceMat, edgeMat]
      );
      cardMesh.castShadow = true;
      cardMesh.receiveShadow = true;
      tGroup.add(cardMesh);

      const tx = startX + i * 1.04;
      const ty = 0.51;
      const tz = -2.26;
      tGroup.position.set(tx, ty, tz);
      tGroup.rotation.x = -0.22; // Leaning gently back in the walnut rack
      tGroup.userData = {
        kind: "task",
        task,
        restY: ty,
      };
      tGroup.traverse((n) => {
        n.userData.cardRoot = tGroup;
      });

      this.taskRackGroup.add(tGroup);
      this.taskCardMeshes.push(tGroup);
    });

    this.requestRender(true, 45);
  }

  selectBlockById(blockId) {
    this.selectedId = blockId;
    this.selectedTaskId = null;
    this.requestRender(false, 25);
  }

  selectTaskById(taskId) {
    this.selectedTaskId = taskId;
    this.selectedId = null;
    this.requestRender(false, 25);
  }

  setCameraPreset(name) {
    const preset = CAMERA_PRESETS[name];
    if (!preset) return;
    this.camPosGoal.copy(preset.pos);
    this.camTargetGoal.copy(preset.target);
    this.isAnimatingCamera = true;
    this.controls.enableDamping = false;
    this.requestRender(false, 50);
  }

  zoomStep(factor) {
    const offset = this.camera.position.clone().sub(this.controls.target);
    const nextLen = THREE.MathUtils.clamp(offset.length() * factor, this.controls.minDistance, this.controls.maxDistance);
    offset.setLength(nextLen);
    this.camPosGoal.copy(this.controls.target).add(offset);
    this.camTargetGoal.copy(this.controls.target);
    this.isAnimatingCamera = true;
    this.controls.enableDamping = false;
    this.requestRender(false, 30);
  }

  resetView() {
    const isNarrow = (this.container.clientWidth || 800) < 700;
    this.setCameraPreset(isNarrow ? "board" : "overview");
  }

  toggleLampMode() {
    this.lampMode = !this.lampMode;
    if (this.lampMode) {
      this.scene.background.setHex(0x28231d);
      this.hemiLight.intensity = 0.34;
      this.sunLight.intensity = 0.28;
      this.sunLight.castShadow = false;
      this.lampSpot.intensity = 18.5;
      this.lampSpot.castShadow = true;
      this.bulbMesh.material.emissiveIntensity = 1.8;
    } else {
      this.scene.background.setHex(0xefeae0);
      this.hemiLight.intensity = 1.1;
      this.sunLight.intensity = 1.45;
      this.sunLight.castShadow = true;
      this.lampSpot.intensity = 0;
      this.lampSpot.castShadow = false;
      this.bulbMesh.material.emissiveIntensity = 0.15;
    }
    this.requestRender(true);
    return this.lampMode;
  }

  _bindEvents() {
    this._onResize = () => {
      const w = this.container.clientWidth || 800;
      const h = this.container.clientHeight || 600;
      const aspect = w / h;
      this.camera.aspect = aspect;
      this.camera.fov = this._responsiveFov(aspect);
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h);
      this.requestRender();
    };
    window.addEventListener("resize", this._onResize);
    if (typeof ResizeObserver !== "undefined") {
      this._resizeObserver = new ResizeObserver(() => this._onResize());
      this._resizeObserver.observe(this.container);
    }

    const dom = this.renderer.domElement;
    let downPos = { x: 0, y: 0 };
    const activePointers = new Set();
    let multiTouchGesture = false;
    let lastHoverCheck = 0;

    const getInteractiveTargets = () => [...this.blockMeshes, ...this.taskCardMeshes];

    const resolveRoot = (hits) => {
      if (!hits.length) return null;
      return hits[0].object.userData.cardRoot || hits[0].object;
    };

    dom.addEventListener("pointermove", (e) => {
      if (activePointers.size > 0 || e.pointerType === "touch") return;
      const now = performance.now();
      if (now - lastHoverCheck < 36) return;
      lastHoverCheck = now;

      const rect = dom.getBoundingClientRect();
      this.pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      this.raycaster.setFromCamera(this.pointer, this.camera);
      const root = resolveRoot(this.raycaster.intersectObjects(getInteractiveTargets(), true));
      const nextHover = root?.userData?.block ? `b:${root.userData.block.id}` : root?.userData?.task ? `t:${root.userData.task.id}` : null;
      if (nextHover !== this.hoveredId) {
        this.hoveredId = nextHover;
        this.requestRender();
      }
      this.container.style.cursor = nextHover ? "pointer" : "grab";
    });

    dom.addEventListener("pointerdown", (e) => {
      activePointers.add(e.pointerId);
      if (activePointers.size > 1) multiTouchGesture = true;
      downPos = { x: e.clientX, y: e.clientY };
    });

    dom.addEventListener("pointerup", (e) => {
      activePointers.delete(e.pointerId);
      const wasMulti = multiTouchGesture;
      if (activePointers.size === 0) multiTouchGesture = false;
      if (wasMulti) return;

      const dist = Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y);
      const tapThreshold = e.pointerType === "touch" ? 16 : 8;
      if (dist > tapThreshold) return;

      const rect = dom.getBoundingClientRect();
      this.pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      this.raycaster.setFromCamera(this.pointer, this.camera);
      const root = resolveRoot(this.raycaster.intersectObjects(getInteractiveTargets(), true));
      if (root?.userData?.block) {
        this.selectedId = root.userData.block.id;
        this.selectedTaskId = null;
        this.hoveredId = null;
        this.onSelectBlock(root.userData.block);
      } else if (root?.userData?.task) {
        this.selectedTaskId = root.userData.task.id;
        this.selectedId = null;
        this.hoveredId = null;
        this.onSelectTask(root.userData.task);
      } else {
        this.selectedId = null;
        this.selectedTaskId = null;
        this.hoveredId = null;
        this.onSelectBlock(null);
      }
      this.requestRender();
    });

    dom.addEventListener("pointercancel", (e) => {
      activePointers.delete(e.pointerId);
      if (activePointers.size === 0) multiTouchGesture = false;
    });
  }

  _animate() {
    requestAnimationFrame(() => this._animate());

    const now = performance.now();
    const dt = Math.min(0.05, (now - this.lastTime) / 1000);
    this.lastTime = now;

    if (this.isAnimatingCamera) {
      const camAlpha = 1 - Math.exp(-8.5 * dt);
      this.camera.position.lerp(this.camPosGoal, camAlpha);
      this.controls.target.lerp(this.camTargetGoal, camAlpha);
      this.controls.update();
      this.needsRender = true;
      if (
        this.camera.position.distanceTo(this.camPosGoal) < 0.015 &&
        this.controls.target.distanceTo(this.camTargetGoal) < 0.015
      ) {
        this.camera.position.copy(this.camPosGoal);
        this.controls.target.copy(this.camTargetGoal);
        this.isAnimatingCamera = false;
        this.controls.enableDamping = true;
        this.controls.update();
      }
    }

    const posAlpha = 1 - Math.exp(-12 * dt);
    let anyMoving = false;
    let selectedMesh = null;

    for (const group of this.blockMeshes) {
      const { block, targetX, targetZ, restY } = group.userData;
      const isSelected = block.id === this.selectedId;
      const isHovered = this.hoveredId === `b:${block.id}`;
      if (isSelected) selectedMesh = group;

      const targetY = isSelected ? restY + 0.14 : isHovered ? restY + 0.07 : restY;
      const targetScale = isSelected ? 1.04 : isHovered ? 1.02 : 1.0;

      const dx = targetX - group.position.x;
      const dy = targetY - group.position.y;
      const dz = targetZ - group.position.z;
      const ds = targetScale - group.scale.x;

      if (Math.abs(dx) > 0.001 || Math.abs(dy) > 0.001 || Math.abs(dz) > 0.001 || Math.abs(ds) > 0.001) {
        group.position.x += dx * posAlpha;
        group.position.y += dy * posAlpha;
        group.position.z += dz * posAlpha;
        const nextScale = group.scale.x + ds * posAlpha;
        group.scale.set(nextScale, 1, nextScale);
        anyMoving = true;
      } else if (
        group.position.x !== targetX ||
        group.position.y !== targetY ||
        group.position.z !== targetZ ||
        group.scale.x !== targetScale
      ) {
        group.position.set(targetX, targetY, targetZ);
        group.scale.set(targetScale, 1, targetScale);
        anyMoving = true;
        this.shadowDirty = true;
      }
    }

    for (const tGroup of this.taskCardMeshes) {
      const { task, restY } = tGroup.userData;
      const isSelected = task.id === this.selectedTaskId;
      const isHovered = this.hoveredId === `t:${task.id}`;
      const targetY = isSelected ? restY + 0.18 : isHovered ? restY + 0.09 : restY;
      const dy = targetY - tGroup.position.y;
      if (Math.abs(dy) > 0.001) {
        tGroup.position.y += dy * posAlpha;
        anyMoving = true;
      } else if (tGroup.position.y !== targetY) {
        tGroup.position.y = targetY;
        anyMoving = true;
      }
    }

    if (selectedMesh) {
      const targetRingZ = (selectedMesh.userData.depth + 0.08) / 0.34;
      if (!this.selectionRing.visible) {
        this.selectionRing.visible = true;
        this.selectionRing.position.x = selectedMesh.userData.targetX;
        this.selectionRing.position.z = selectedMesh.userData.targetZ;
        this.selectionRing.scale.z = targetRingZ;
      } else {
        this.selectionRing.position.x += (selectedMesh.userData.targetX - this.selectionRing.position.x) * posAlpha;
        this.selectionRing.position.z += (selectedMesh.userData.targetZ - this.selectionRing.position.z) * posAlpha;
        this.selectionRing.scale.z += (targetRingZ - this.selectionRing.scale.z) * posAlpha;
      }
    } else {
      this.selectionRing.visible = false;
    }

    let controlsMoving = false;
    if (!this.isAnimatingCamera) {
      controlsMoving = this.controls.update();
      // Keep 2-finger pan bounded to the desk area so you can never lose the board
      this.controls.target.x = THREE.MathUtils.clamp(this.controls.target.x, -2.1, 2.1);
      this.controls.target.y = THREE.MathUtils.clamp(this.controls.target.y, 0.0, 0.45);
      this.controls.target.z = THREE.MathUtils.clamp(this.controls.target.z, -1.9, 1.3);
    }

    if (anyMoving) {
      this.needsRender = true;
      this.shadowThrottle += 1;
      if (this.shadowThrottle >= 4) {
        this.shadowDirty = true;
        this.shadowThrottle = 0;
      }
    } else if (this.shadowThrottle > 0) {
      this.shadowDirty = true;
      this.shadowThrottle = 0;
    }

    if (controlsMoving || this.settleFrames > 0) {
      this.needsRender = true;
      if (this.settleFrames > 0) this.settleFrames -= 1;
    }

    if (this.needsRender && !this.contextLost) {
      if (this.shadowDirty) {
        this.renderer.shadowMap.needsUpdate = true;
        this.shadowDirty = false;
      }
      this.renderer.render(this.scene, this.camera);
      this.needsRender = false;
    }
  }
}

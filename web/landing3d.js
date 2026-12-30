import * as THREE from "./vendor/three.module.min.js";

const COURSE_DATA = [
  { code: "CS 301", title: "Graph Lab", time: "13:30", hex: 0x355b7e, css: "#2F4F6F" },
  { code: "COGS 210", title: "Ch. 4 Reading", time: "11:35", hex: 0xb14e36, css: "#A8442E" },
  { code: "MATH 240", title: "Linear Algebra", time: "14:40", hex: 0x2f6449, css: "#2D5A43" },
  { code: "ENG 195", title: "API Peer Review", time: "16:00", hex: 0xa56f20, css: "#96631B" },
];

function makeCardTexture(course, title, time, accentCss, anisotropy = 4) {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 240;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = "#FFFEFA";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.fillStyle = accentCss;
  ctx.fillRect(0, 0, 20, canvas.height);

  ctx.strokeStyle = "rgba(17,16,14,0.22)";
  ctx.lineWidth = 6;
  ctx.strokeRect(3, 3, canvas.width - 6, canvas.height - 6);

  ctx.fillStyle = accentCss;
  ctx.font = "800 40px ui-monospace, 'SFMono-Regular', Menlo, monospace";
  ctx.fillText(`${time} · ${course}`, 38, 72);

  ctx.fillStyle = "#141310";
  ctx.font = "800 46px system-ui, -apple-system, 'Segoe UI', sans-serif";
  ctx.fillText(title.slice(0, 18), 38, 154);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = anisotropy;
  return tex;
}

function makeUprightCardTexture(course, title, tag, accentCss, anisotropy = 4) {
  const canvas = document.createElement("canvas");
  canvas.width = 420;
  canvas.height = 500;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.fillStyle = accentCss;
  ctx.fillRect(0, 0, canvas.width, 96);

  ctx.strokeStyle = "rgba(17,16,14,0.24)";
  ctx.lineWidth = 8;
  ctx.strokeRect(4, 4, canvas.width - 8, canvas.height - 8);

  ctx.fillStyle = "#FFFFFF";
  ctx.font = "800 38px ui-monospace, Menlo, monospace";
  ctx.fillText(course, 28, 62);

  ctx.textAlign = "right";
  ctx.font = "800 30px ui-monospace, Menlo, monospace";
  ctx.fillText(tag, canvas.width - 28, 60);
  ctx.textAlign = "left";

  ctx.fillStyle = "#141310";
  ctx.font = "800 44px system-ui, -apple-system, 'Segoe UI', sans-serif";
  const words = title.split(" ");
  let line = "";
  let y = 180;
  for (const w of words) {
    const test = line ? `${line} ${w}` : w;
    if (ctx.measureText(test).width > canvas.width - 56) {
      ctx.fillText(line, 28, y);
      line = w;
      y += 58;
    } else {
      line = test;
    }
  }
  if (line) ctx.fillText(line, 28, y);

  ctx.fillStyle = "#EFEAE0";
  ctx.fillRect(8, canvas.height - 84, canvas.width - 16, 76);
  ctx.fillStyle = "#2D5A43";
  ctx.font = "800 30px ui-monospace, Menlo, monospace";
  ctx.fillText("50 MIN · AUTO-BLOCKED", 28, canvas.height - 34);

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
    const shade = Math.sin(y * 0.08) + Math.cos(y * 0.03);
    ctx.fillStyle = shade > 0 ? "rgba(255,235,210,0.045)" : "rgba(20,12,6,0.055)";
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

// Keyframes along scroll (0.0 -> 1.0)
const SCROLL_STAGES = [
  { t: 0.0, cam: [2.8, 3.1, 5.2], look: [0.4, 0.35, 0.0], deskRotY: -0.22, lamp: 0.2 },
  { t: 0.32, cam: [-3.4, 3.8, 4.4], look: [0.0, 0.25, -0.2], deskRotY: 0.28, lamp: 0.4 },
  { t: 0.68, cam: [0.0, 5.6, 2.2], look: [0.0, 0.1, -0.15], deskRotY: 0.0, lamp: 0.6 },
  { t: 1.0, cam: [2.2, 2.5, 4.6], look: [-0.2, 0.4, -0.2], deskRotY: -0.35, lamp: 1.0 },
];

export class Landing3DScene {
  constructor(container) {
    this.container = container;
    this.scrollProgress = 0;
    this.pointerX = 0;
    this.pointerY = 0;
    this.disrupted = false;
    this.lastTime = performance.now();
    this.blocks = [];
    this.orbitNodes = [];
    this.uprightCards = [];

    this._init();
    this._buildHeroDiorama();
    this._bindEvents();
    this._animate();
  }

  _init() {
    const w = this.container.clientWidth || window.innerWidth;
    const h = this.container.clientHeight || window.innerHeight;
    const dpr = window.devicePixelRatio || 1;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xf4efe6);

    this.camera = new THREE.PerspectiveCamera(w < 700 ? 48 : 38, w / h, 0.1, 60);
    this.camera.position.set(2.8, 3.1, 5.2);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    this.renderer.setSize(w, h);
    this.renderer.setPixelRatio(Math.min(dpr, 2.0));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.toneMapping = THREE.NoToneMapping;
    this.maxAnisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy() || 1);
    this.container.appendChild(this.renderer.domElement);

    // Lighting
    this.hemiLight = new THREE.HemisphereLight(0xfffaf0, 0xd9cfc0, 1.12);
    this.scene.add(this.hemiLight);

    this.sunLight = new THREE.DirectionalLight(0xfff8ec, 1.35);
    this.sunLight.position.set(4.5, 8.0, 4.5);
    this.sunLight.castShadow = true;
    const res = w < 700 ? 512 : 1024;
    this.sunLight.shadow.mapSize.set(res, res);
    this.sunLight.shadow.camera.left = -5.5;
    this.sunLight.shadow.camera.right = 5.5;
    this.sunLight.shadow.camera.top = 5.5;
    this.sunLight.shadow.camera.bottom = -5.5;
    this.sunLight.shadow.bias = -0.0006;
    this.scene.add(this.sunLight);

    this.lampSpot = new THREE.SpotLight(0xffcb7d, 0, 12, Math.PI / 3.2, 0.6, 1.1);
    this.lampSpot.position.set(-2.4, 2.4, -1.2);
    this.lampSpot.target.position.set(0.2, 0.1, 0.1);
    this.scene.add(this.lampSpot);
    this.scene.add(this.lampSpot.target);

    this.worldGroup = new THREE.Group();
    this.scene.add(this.worldGroup);
  }

  _buildHeroDiorama() {
    // Ground studio shadow catcher
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(32, 32),
      new THREE.ShadowMaterial({ opacity: 0.12 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -0.45;
    floor.receiveShadow = true;
    this.worldGroup.add(floor);

    // Sculpted Walnut Desk Platform
    const desk = new THREE.Mesh(
      new THREE.BoxGeometry(6.8, 0.28, 4.6),
      new THREE.MeshStandardMaterial({
        map: makeWoodTexture(this.maxAnisotropy),
        roughness: 0.7,
        metalness: 0.05,
      })
    );
    desk.position.set(0, -0.2, 0);
    desk.castShadow = true;
    desk.receiveShadow = true;
    this.worldGroup.add(desk);

    // Warm Cream Paper Blotter
    const blotter = new THREE.Mesh(
      new THREE.BoxGeometry(5.0, 0.04, 3.2),
      new THREE.MeshStandardMaterial({ color: 0xf8f5ee, roughness: 0.9 })
    );
    blotter.position.set(0, -0.04, 0.22);
    blotter.receiveShadow = true;
    blotter.castShadow = true;
    this.worldGroup.add(blotter);

    // Lane Divider Ribs (5 days)
    const ribMat = new THREE.MeshStandardMaterial({ color: 0xddd6c6, roughness: 0.85 });
    for (let i = 0; i <= 5; i += 1) {
      const rib = new THREE.Mesh(new THREE.BoxGeometry(0.025, 0.02, 2.75), ribMat);
      rib.position.set(-2.2 + i * 0.88, -0.01, 0.25);
      this.worldGroup.add(rib);
    }

    // 3D Stepped Schedule Cards across the 5 lanes
    const slots = [
      { col: 0, z: -0.55, course: COURSE_DATA[1], shiftedCol: 0, shiftedZ: 0.15 },
      { col: 0, z: 0.25, course: COURSE_DATA[0], shiftedCol: 0, shiftedZ: 0.88 },
      { col: 1, z: -0.25, course: COURSE_DATA[2], shiftedCol: 1, shiftedZ: -0.25 },
      { col: 1, z: 0.58, course: COURSE_DATA[0], shiftedCol: 2, shiftedZ: -0.45 },
      { col: 2, z: 0.1, course: COURSE_DATA[3], shiftedCol: 3, shiftedZ: 0.2 },
      { col: 3, z: -0.4, course: COURSE_DATA[2], shiftedCol: 3, shiftedZ: -0.4 },
      { col: 4, z: 0.3, course: COURSE_DATA[1], shiftedCol: 4, shiftedZ: 0.3 },
    ];

    slots.forEach((slot, idx) => {
      const g = new THREE.Group();
      const baseH = idx % 2 === 0 ? 0.14 : 0.1;
      const plinth = new THREE.Mesh(
        new THREE.BoxGeometry(0.76, baseH, 0.62),
        new THREE.MeshStandardMaterial({ color: slot.course.hex, roughness: 0.5 })
      );
      plinth.position.y = baseH / 2;
      plinth.castShadow = true;
      plinth.receiveShadow = true;
      g.add(plinth);

      const tex = makeCardTexture(
        slot.course.code,
        slot.course.title,
        slot.course.time,
        slot.course.css,
        this.maxAnisotropy
      );
      const edgeMat = new THREE.MeshStandardMaterial({ color: 0xe6dfd2, roughness: 0.7 });
      const faceMat = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.58 });
      const cap = new THREE.Mesh(
        new THREE.BoxGeometry(0.72, 0.04, 0.58),
        [edgeMat, edgeMat, faceMat, edgeMat, edgeMat, edgeMat]
      );
      cap.position.y = baseH + 0.022;
      cap.rotation.x = -0.1;
      cap.castShadow = true;
      cap.receiveShadow = true;
      g.add(cap);

      const nx = -1.76 + slot.col * 0.88;
      const sx = -1.76 + slot.shiftedCol * 0.88;
      g.position.set(nx, 0.0, slot.z);
      g.userData = {
        normalPos: new THREE.Vector3(nx, 0.0, slot.z),
        shiftedPos: new THREE.Vector3(sx, 0.0, slot.shiftedZ),
        phase: idx * 0.8,
      };
      this.worldGroup.add(g);
      this.blocks.push(g);
    });

    // Fanned Upright 3D Task Cards along the back of the desk
    const cardConfigs = [
      { course: "COGS 210", title: "Chapter 4 Summary", tag: "URGENT", css: "#A8442E", x: -1.45, ry: 0.16 },
      { course: "CS 301", title: "Shortest-Path Lab", tag: "HIGH", css: "#2F4F6F", x: -0.48, ry: 0.06 },
      { course: "MATH 240", title: "Linear Algebra Sheet 6", tag: "HIGH", css: "#2D5A43", x: 0.48, ry: -0.06 },
      { course: "ENG 195", title: "API Spec Peer Review", tag: "NORMAL", css: "#96631B", x: 1.45, ry: -0.16 },
    ];
    cardConfigs.forEach((cfg, idx) => {
      const tex = makeUprightCardTexture(cfg.course, cfg.title, cfg.tag, cfg.css, this.maxAnisotropy);
      const edgeMat = new THREE.MeshStandardMaterial({ color: 0xe3dccd, roughness: 0.7 });
      const faceMat = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.58 });
      const card = new THREE.Mesh(
        new THREE.BoxGeometry(0.78, 0.92, 0.045),
        [edgeMat, edgeMat, edgeMat, edgeMat, faceMat, edgeMat]
      );
      card.position.set(cfg.x, 0.46, -1.65);
      card.rotation.set(-0.22, cfg.ry, 0);
      card.castShadow = true;
      card.receiveShadow = true;
      card.userData = { baseY: 0.46, phase: idx * 1.1 };
      this.worldGroup.add(card);
      this.uprightCards.push(card);
    });

    // Brass & Cream Desk Lamp (Back-left)
    const brass = new THREE.MeshStandardMaterial({ color: 0xc29b59, metalness: 0.75, roughness: 0.28 });
    const cream = new THREE.MeshStandardMaterial({ color: 0xf4ede0, roughness: 0.62 });
    const lamp = new THREE.Group();
    lamp.position.set(-2.75, -0.05, -1.4);

    const base = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.4, 0.08, 28), brass);
    base.position.y = 0.04;
    base.castShadow = true;
    lamp.add(base);

    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.04, 1.9, 14), brass);
    stem.position.y = 0.98;
    stem.castShadow = true;
    lamp.add(stem);

    const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.028, 0.78, 14), brass);
    arm.position.set(0.28, 2.04, 0.14);
    arm.rotation.z = -Math.PI / 3;
    arm.rotation.y = -0.35;
    lamp.add(arm);

    const shade = new THREE.Mesh(new THREE.ConeGeometry(0.32, 0.36, 24, 1, true), cream);
    shade.position.set(0.6, 2.1, 0.22);
    shade.rotation.z = -0.32;
    shade.castShadow = true;
    lamp.add(shade);

    this.bulbMat = new THREE.MeshStandardMaterial({
      color: 0xfff2d2,
      emissive: 0xffb85c,
      emissiveIntensity: 0.25,
    });
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.1, 14, 14), this.bulbMat);
    bulb.position.set(0.58, 1.98, 0.22);
    lamp.add(bulb);
    this.worldGroup.add(lamp);

    // Ceramic Coffee Mug + Brass Ring Satellites orbiting softly
    const mug = new THREE.Mesh(
      new THREE.CylinderGeometry(0.2, 0.18, 0.4, 24),
      new THREE.MeshStandardMaterial({ color: 0xeae3d4, roughness: 0.48 })
    );
    mug.position.set(2.85, 0.14, 0.85);
    mug.castShadow = true;
    this.worldGroup.add(mug);

    // Subtle floating brass geometric nodes representing AI tool-calling orbit
    const nodeGeo = new THREE.OctahedronGeometry(0.09, 0);
    const nodeMat = new THREE.MeshStandardMaterial({ color: 0x2d5a43, roughness: 0.35, metalness: 0.3 });
    for (let i = 0; i < 4; i += 1) {
      const node = new THREE.Mesh(nodeGeo, nodeMat);
      node.castShadow = true;
      node.userData = { angleOffset: (i * Math.PI) / 2, radius: 3.1, y: 0.75 + (i % 2) * 0.35 };
      this.worldGroup.add(node);
      this.orbitNodes.push(node);
    }
  }

  setDisrupted(isDisrupted) {
    this.disrupted = Boolean(isDisrupted);
  }

  _bindEvents() {
    window.addEventListener("resize", () => {
      const w = this.container.clientWidth || window.innerWidth;
      const h = this.container.clientHeight || window.innerHeight;
      this.camera.aspect = w / h;
      this.camera.fov = w < 700 ? 48 : 38;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h);
    });

    window.addEventListener(
      "pointermove",
      (e) => {
        const w = window.innerWidth || 1;
        const h = window.innerHeight || 1;
        this.pointerX = (e.clientX / w - 0.5) * 2;
        this.pointerY = (e.clientY / h - 0.5) * 2;
      },
      { passive: true }
    );

    const updateScroll = () => {
      const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      this.scrollProgress = Math.max(0, Math.min(1, window.scrollY / maxScroll));
    };
    window.addEventListener("scroll", updateScroll, { passive: true });
    updateScroll();
  }

  _sampleStage(t) {
    for (let i = 0; i < SCROLL_STAGES.length - 1; i += 1) {
      const a = SCROLL_STAGES[i];
      const b = SCROLL_STAGES[i + 1];
      if (t >= a.t && t <= b.t) {
        const local = (t - a.t) / (b.t - a.t);
        const smooth = local * local * (3 - 2 * local);
        return {
          cam: [
            THREE.MathUtils.lerp(a.cam[0], b.cam[0], smooth),
            THREE.MathUtils.lerp(a.cam[1], b.cam[1], smooth),
            THREE.MathUtils.lerp(a.cam[2], b.cam[2], smooth),
          ],
          look: [
            THREE.MathUtils.lerp(a.look[0], b.look[0], smooth),
            THREE.MathUtils.lerp(a.look[1], b.look[1], smooth),
            THREE.MathUtils.lerp(a.look[2], b.look[2], smooth),
          ],
          deskRotY: THREE.MathUtils.lerp(a.deskRotY, b.deskRotY, smooth),
          lamp: THREE.MathUtils.lerp(a.lamp, b.lamp, smooth),
        };
      }
    }
    return SCROLL_STAGES[SCROLL_STAGES.length - 1];
  }

  _animate() {
    requestAnimationFrame(() => this._animate());

    const now = performance.now();
    const dt = Math.min(0.05, (now - this.lastTime) / 1000);
    const timeSec = now * 0.001;
    this.lastTime = now;

    const stage = this._sampleStage(this.scrollProgress);
    const alpha = 1 - Math.exp(-5.5 * dt);

    // Smooth camera choreography + subtle pointer parallax
    const targetCamX = stage.cam[0] + this.pointerX * 0.45;
    const targetCamY = stage.cam[1] - this.pointerY * 0.28;
    const targetCamZ = stage.cam[2];

    this.camera.position.x += (targetCamX - this.camera.position.x) * alpha;
    this.camera.position.y += (targetCamY - this.camera.position.y) * alpha;
    this.camera.position.z += (targetCamZ - this.camera.position.z) * alpha;
    this.camera.lookAt(stage.look[0], stage.look[1], stage.look[2]);

    // Gentle desk rotation
    const targetRotY = stage.deskRotY + this.pointerX * 0.08;
    this.worldGroup.rotation.y += (targetRotY - this.worldGroup.rotation.y) * alpha;

    // Warm desk lamp transition as user scrolls deeper
    this.lampSpot.intensity = stage.lamp * 14.0;
    this.bulbMat.emissiveIntensity = 0.25 + stage.lamp * 1.4;

    // Animate 3D blocks (hover breath + live disruption shift!)
    const blockAlpha = 1 - Math.exp(-7 * dt);
    for (const g of this.blocks) {
      const goal = this.disrupted ? g.userData.shiftedPos : g.userData.normalPos;
      const hoverY = Math.sin(timeSec * 1.6 + g.userData.phase) * 0.014;
      g.position.x += (goal.x - g.position.x) * blockAlpha;
      g.position.z += (goal.z - g.position.z) * blockAlpha;
      g.position.y += (goal.y + hoverY - g.position.y) * blockAlpha;
    }

    // Gentle float on upright 3D task cards
    for (const card of this.uprightCards) {
      card.position.y = card.userData.baseY + Math.sin(timeSec * 1.3 + card.userData.phase) * 0.016;
    }

    // Orbiting AI agent satellite nodes
    for (const node of this.orbitNodes) {
      const a = timeSec * 0.35 + node.userData.angleOffset;
      node.position.set(
        Math.cos(a) * node.userData.radius,
        node.userData.y + Math.sin(timeSec * 1.8 + a) * 0.08,
        Math.sin(a) * (node.userData.radius * 0.68)
      );
      node.rotation.y = a * 2;
      node.rotation.x = timeSec * 0.7;
    }

    this.renderer.render(this.scene, this.camera);
  }
}

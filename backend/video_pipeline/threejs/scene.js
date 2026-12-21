// What-If (zack-d-style) 3D scene renderer — vendored Three.js r180.
//
// Fixed core from the skill: same stylised man/woman (white t-shirts,
// jeans, red/brown shoes), flat teal/cyan studio alternating with one
// location (coast), subject 60-90% of frame height, locked camera
// with a slow push-in only, hard cuts between beats (separate
// segments), scale trick (giant key object vs tiny human),
// transformation in place in the same framing, silent, zero text.
//
// Rendering budget (512 MB prod tier, SwiftShader): Lambert materials,
// no shadow maps (blob shadows), no MSAA (rendered ~540 wide and
// upscaled by ffmpeg, which also softens edges), low segment counts.
// Driven by render.py: window.__scene.renderFrames(spec, w, h, n)
// returns JPEG data URLs; nothing here fetches the network.
import * as THREE from 'three';

const renderer = new THREE.WebGLRenderer({
  antialias: false, preserveDrawingBuffer: true, powerPreference: 'low-power',
});
renderer.setPixelRatio(1);
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.body.appendChild(renderer.domElement);

const clamp01 = (v) => Math.min(1, Math.max(0, v));
const smooth = (a, b, v) => { const t = clamp01((v - a) / (b - a)); return t * t * (3 - 2 * t); };
const lerp = (a, b, t) => a + (b - a) * t;
function rng(seed) { let s = seed >>> 0 || 1; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }
const mat = (color, opts = {}) => new THREE.MeshPhongMaterial({ color, shininess: 28, specular: 0x333333, ...opts });

function gradientTexture(top, bottom) {
  const c = document.createElement('canvas'); c.width = 4; c.height = 256;
  const g = c.getContext('2d'); const grad = g.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0, top); grad.addColorStop(1, bottom);
  g.fillStyle = grad; g.fillRect(0, 0, 4, 256);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function blobShadow(rx, rz, opacity = 0.28) {
  const m = new THREE.Mesh(
    new THREE.CircleGeometry(1, 24),
    new THREE.MeshBasicMaterial({ color: 0x02141c, transparent: true, opacity, depthWrite: false }));
  m.rotation.x = -Math.PI / 2; m.scale.set(rx, rz, 1); m.position.y = 0.012;
  return m;
}

// ---------------------------------------------------------------------
// The same two stylised models in every video: white tee, jeans,
// red (man) / brown (woman) shoes. Big head, smooth plastic look.
// ---------------------------------------------------------------------
function buildCharacter(gender) {
  const woman = gender === 'woman';
  const skin = mat(woman ? 0xc68863 : 0x9c6642);
  const hairMat = mat(woman ? 0x4a2c17 : 0x14100d);
  const tee = mat(0xf7f7f2);
  const jeans = mat(0x2b4c9b);
  const shoes = mat(woman ? 0x7a3b22 : 0xc23b2e);
  const root = new THREE.Group();
  const body = new THREE.Group(); root.add(body);

  // Legs (jeans) + shoes.
  for (const side of [-1, 1]) {
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.13, 1.25, 10), jeans);
    leg.position.set(0.19 * side, 0.72, 0); leg.rotation.z = 0.05 * side; body.add(leg);
    const shoe = new THREE.Mesh(new THREE.SphereGeometry(0.17, 12, 8), shoes);
    shoe.scale.set(0.95, 0.55, 1.7); shoe.position.set(0.22 * side, 0.09, 0.1); body.add(shoe);
    const sole = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.07, 0.52), mat(0xf2ede4));
    sole.position.set(0.22 * side, 0.035, 0.1); body.add(sole);
  }
  // Torso: white t-shirt (tapered cylinder + shoulder cap + hem).
  // Wave 115: the tee ends at the waist (hem above the belt) instead
  // of covering the hips like a tunic; high segment counts keep the
  // shoulder/neckline intersection smooth (it read scalloped).
  const torso = new THREE.Mesh(new THREE.CylinderGeometry(0.40, 0.35, 0.92, 24), tee);
  torso.position.y = 1.99; torso.scale.z = 0.72; body.add(torso);
  const shoulders = new THREE.Mesh(new THREE.SphereGeometry(0.42, 24, 16), tee);
  shoulders.position.y = 2.40; shoulders.scale.set(1, 0.58, 0.72); body.add(shoulders);
  const hem = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.37, 0.10, 24), tee);
  hem.position.y = 1.56; hem.scale.z = 0.72; body.add(hem);
  // Jeans pelvis fills the hip gap the shorter tee exposes.
  const pelvis = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.33, 0.36, 20), jeans);
  pelvis.position.y = 1.35; pelvis.scale.z = 0.72; body.add(pelvis);
  // Ribbed crew collar: a thin shaded ring hugging the neck base,
  // not the fat torus that scalloped across the chest.
  const collar = new THREE.Mesh(new THREE.TorusGeometry(0.155, 0.032, 10, 24), mat(0xe6e6da));
  collar.position.y = 2.54; collar.rotation.x = Math.PI / 2; collar.scale.z = 0.82; body.add(collar);
  const belt = new THREE.Mesh(new THREE.CylinderGeometry(0.375, 0.375, 0.09, 20), mat(0x3a2a1c));
  belt.position.y = 1.44; belt.scale.z = 0.72; body.add(belt);
  const buckle = new THREE.Mesh(new THREE.BoxGeometry(0.13, 0.07, 0.03), mat(0xd9a441, { emissive: 0x4a3000 }));
  buckle.position.set(0, 1.44, 0.28); body.add(buckle);
  const pocket = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.18, 0.02), mat(0xe8e8de));
  pocket.position.set(-0.2, 2.14, 0.28); body.add(pocket);

  // Arms: shoulder pivot -> sleeve, upper arm, elbow pivot -> forearm, hand.
  const arms = {};
  for (const side of [-1, 1]) {
    const shoulder = new THREE.Group(); shoulder.position.set(0.52 * side, 2.34, 0.06);
    const sleeve = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.145, 0.30, 14), tee);
    sleeve.position.y = -0.12; shoulder.add(sleeve);
    const upper = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.1, 0.52, 10), skin);
    upper.position.y = -0.42; shoulder.add(upper);
    const elbow = new THREE.Group(); elbow.position.y = -0.68; shoulder.add(elbow);
    const fore = new THREE.Mesh(new THREE.CylinderGeometry(0.095, 0.085, 0.5, 10), skin);
    fore.position.y = -0.24; elbow.add(fore);
    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.13, 10, 8), skin);
    hand.position.y = -0.54; hand.scale.set(0.85, 1.15, 0.9); elbow.add(hand);
    const thumb = new THREE.Mesh(new THREE.SphereGeometry(0.05, 8, 6), skin);
    thumb.position.set(-0.1 * side, -0.48, 0.06); elbow.add(thumb);
    body.add(shoulder);
    arms[side < 0 ? 'L' : 'R'] = { shoulder, elbow };
  }

  // Neck + head + hair + face.
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.15, 0.24, 10), skin);
  neck.position.y = 2.58; body.add(neck);
  const headG = new THREE.Group(); headG.position.y = 2.98; body.add(headG);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.42, 20, 16), skin);
  head.scale.set(0.92, 1.05, 0.95); headG.add(head);
  const nose = new THREE.Mesh(new THREE.SphereGeometry(0.07, 8, 6), skin);
  nose.position.set(0, -0.05, 0.4); headG.add(nose);
  const eyes = [];
  for (const side of [-1, 1]) {
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.045, 8, 6), mat(0x1a1210));
    eye.position.set(0.15 * side, 0.06, 0.38); headG.add(eye); eyes.push(eye);
    const brow = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.03, 0.03), hairMat);
    brow.position.set(0.15 * side, 0.18, 0.39); brow.rotation.z = -0.15 * side; headG.add(brow);
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.09, 8, 6), skin);
    ear.position.set(0.39 * side, -0.02, 0); headG.add(ear);
  }
  for (const side of [-1, 1]) { // cheek blush — reads at small scale
    const cheek = new THREE.Mesh(new THREE.SphereGeometry(0.07, 8, 6),
      mat(0xd98a6a, { transparent: true, opacity: 0.55 }));
    cheek.position.set(0.24 * side, -0.12, 0.34); cheek.scale.z = 0.35; headG.add(cheek);
  }
  const mouth = new THREE.Mesh(new THREE.TorusGeometry(0.09, 0.018, 6, 12, Math.PI), mat(0x7a3b2e));
  mouth.position.set(0, -0.2, 0.38); mouth.rotation.z = Math.PI; headG.add(mouth);
  const hair = new THREE.Mesh(new THREE.SphereGeometry(0.45, 22, 16), hairMat);
  hair.scale.set(0.97, woman ? 1.05 : 0.88, 0.98);
  hair.position.set(0, woman ? 0.12 : 0.16, -0.09); headG.add(hair);
  // Face opening: push a skin-coloured cap slightly forward/down is
  // fiddly; instead the hair sphere sits high/back so the face shows.
  if (woman) {
    // Wave 115: hair falls BEHIND the shoulders as one wide back
    // panel with thin side locks behind the jaw — the old front
    // strands at z=0.08 read as detached earmuffs/pigtails.
    const back = new THREE.Mesh(new THREE.CapsuleGeometry(0.36, 0.95, 6, 14), hairMat);
    back.position.set(0, -0.58, -0.42); back.scale.set(1.12, 1, 0.5); headG.add(back);
    for (const side of [-1, 1]) {
      const lock = new THREE.Mesh(new THREE.CapsuleGeometry(0.085, 0.62, 4, 10), hairMat);
      lock.position.set(0.37 * side, -0.48, -0.16);
      lock.rotation.z = -0.06 * side; headG.add(lock);
    }
  }
  root.add(blobShadow(0.62, 0.4));
  return { root, body, headG, arms, eyes };
}

// Pose = [shoulderL.z, elbowL.x, shoulderR.z, elbowR.x, head.x]
const POSES = {
  stand:    [-0.14, -0.06, 0.14, -0.06, 0, 0, 0, 0],
  point_up: [0.16, -0.18, 2.62, -0.1, -0.34, 0, -0.03, 0],
  look_up:  [-0.2, -0.08, 0.2, -0.08, -0.42, 0, -0.05, 0],
  shrug:    [-0.85, -0.9, 0.85, -0.9, 0.06, 0.08, 0, 0],
  hold:     [0.55, -1.25, -0.55, -1.25, -0.12, 0, 0.04, 0],
  wave:     [0.16, -0.18, 2.82, -0.3, -0.08, -0.06, 0, 0],
  celebrate:[-2.5, -0.15, 2.5, -0.15, -0.3, 0, 0, 0],
  think:    [0.62, -2.5, -0.2, -0.5, 0.22, 0.14, 0.05, -0.55],
  push:     [0.34, -0.22, -0.34, -0.22, 0.05, 0, 0.16, -1.35],
};
function applyPose(ch, poseName, mixPose, mix, t) {
  const a = POSES[poseName] || POSES.stand;
  const b = POSES[mixPose] || a;
  const v = a.map((x, i) => lerp(x, b[i], mix));
  const sway = Math.sin(t * Math.PI * 2) * 0.035;
  ch.arms.L.shoulder.rotation.z = v[0] + sway;
  ch.arms.L.shoulder.rotation.x = v[7] || 0;
  ch.arms.R.shoulder.rotation.x = v[7] || 0;
  ch.arms.L.elbow.rotation.x = v[1];
  ch.arms.R.shoulder.rotation.z = v[2] - sway;
  ch.arms.R.elbow.rotation.x = v[3] + (poseName === 'wave' ? Math.sin(t * Math.PI * 6) * 0.4 : 0);
  if (poseName === 'celebrate') { // both arms pump, little hops
    const pump = Math.sin(t * Math.PI * 6) * 0.22;
    ch.arms.L.shoulder.rotation.z -= pump; ch.arms.R.shoulder.rotation.z += pump;
  }
  if (poseName === 'point_up') ch.arms.R.shoulder.rotation.z += Math.sin(t * Math.PI * 4) * 0.05;
  ch.headG.rotation.x = v[4] + (poseName === 'think' ? Math.sin(t * Math.PI * 2) * 0.04 : 0);
  ch.headG.rotation.z = (v[5] || 0);
  const hop = poseName === 'celebrate' ? Math.abs(Math.sin(t * Math.PI * 6)) * 0.09 : 0;
  ch.body.position.y = Math.abs(Math.sin(t * Math.PI * 2)) * 0.03 + hop; // idle bob
  ch.body.rotation.z = Math.sin(t * Math.PI * 2) * 0.012;
  ch.body.rotation.x = (v[6] || 0); // lean into push / back on look_up
  const blink = (t % 0.28) > 0.265 ? 0.12 : 1;
  ch.eyes.forEach((e) => { e.scale.y = blink; });
}

// ---------------------------------------------------------------------
// Key objects.
// ---------------------------------------------------------------------
function buildMoon(rand) {
  const g = new THREE.Group();
  const moon = new THREE.Mesh(new THREE.SphereGeometry(1, 28, 20),
    mat(0xd9dee3, { emissive: 0x555c63 }));
  g.add(moon);
  for (let i = 0; i < 16; i++) { // craters on the camera hemisphere
    const th = rand() * Math.PI * 2, ph = Math.acos(rand() * 0.95);
    const r = 0.06 + rand() * 0.13;
    const crater = new THREE.Mesh(new THREE.CircleGeometry(r, 12), mat(0xaab2ba));
    const p = new THREE.Vector3(
      Math.sin(ph) * Math.cos(th), Math.cos(ph), Math.sin(ph) * Math.sin(th));
    if (p.z < 0.15) p.z = Math.abs(p.z) + 0.15;
    p.normalize();
    crater.position.copy(p).multiplyScalar(1.005);
    crater.lookAt(p.clone().multiplyScalar(2));
    g.add(crater);
  }
  const glow = new THREE.Mesh(new THREE.SphereGeometry(1.22, 20, 14),
    new THREE.MeshBasicMaterial({ color: 0xbfe3ff, transparent: true, opacity: 0.14, depthWrite: false }));
  g.add(glow);
  return g;
}

function buildEarth(rand) {
  const g = new THREE.Group();
  const tilt = new THREE.Group(); tilt.rotation.z = 0.41; g.add(tilt); // 23.5°
  const earth = new THREE.Mesh(new THREE.SphereGeometry(1, 28, 20), mat(0x1c6fc4));
  tilt.add(earth);
  const land = [0x3d9e4d, 0x67b34a, 0xc2a35c];
  for (let i = 0; i < 13; i++) { // continent blobs, camera hemisphere
    const th = rand() * Math.PI * 2, ph = Math.acos(1 - rand() * 1.5);
    const blob = new THREE.Mesh(new THREE.SphereGeometry(0.11 + rand() * 0.19, 10, 8),
      mat(land[i % land.length]));
    const p = new THREE.Vector3(
      Math.sin(ph) * Math.cos(th), Math.cos(ph), Math.sin(ph) * Math.sin(th));
    if (p.z < 0.1) p.z = Math.abs(p.z) + 0.1;
    p.normalize();
    blob.position.copy(p).multiplyScalar(0.97);
    blob.scale.set(1.15, 0.8, 0.28);
    blob.lookAt(p.clone().multiplyScalar(2));
    tilt.add(blob);
  }
  for (const s of [-1, 1]) { // ice caps
    const cap = new THREE.Mesh(new THREE.SphereGeometry(0.34, 12, 8), mat(0xf4fbff));
    cap.position.y = 0.93 * s; cap.scale.y = 0.4; tilt.add(cap);
  }
  const axis = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 2.9, 6), mat(0xf2ede4));
  tilt.add(axis);
  const atmo = new THREE.Mesh(new THREE.SphereGeometry(1.05, 24, 16),
    new THREE.MeshBasicMaterial({ color: 0x6fd3ff, transparent: true, opacity: 0.16, depthWrite: false }));
  g.add(atmo);
  g.userData.tilt = tilt;
  return g;
}

function buildSun() {
  const g = new THREE.Group();
  const core = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 18),
    mat(0xffa726, { emissive: 0xcc6a00 }));
  g.add(core);
  const glow = new THREE.Mesh(new THREE.SphereGeometry(1.3, 20, 14),
    new THREE.MeshBasicMaterial({ color: 0xffd54f, transparent: true, opacity: 0.22, depthWrite: false }));
  g.add(glow);
  const rays = new THREE.Group();
  for (let i = 0; i < 12; i++) {
    const ray = new THREE.Mesh(new THREE.ConeGeometry(0.11, 0.62, 6),
      mat(0xffc94d, { emissive: 0x996600 }));
    const a = (i / 12) * Math.PI * 2;
    ray.position.set(Math.cos(a) * 1.42, Math.sin(a) * 1.42, -0.1);
    ray.rotation.z = a - Math.PI / 2;
    rays.add(ray);
  }
  g.add(rays); g.userData.rays = rays;
  return g;
}

function buildOcean(rand) {
  const g = new THREE.Group();
  const geo = new THREE.PlaneGeometry(22, 7.5, 40, 14);
  const water = new THREE.Mesh(geo, mat(0x1477b8, { emissive: 0x06324e }));
  water.rotation.x = -Math.PI / 2 + 0.16;
  water.position.set(0, 0.32, -3.6);
  g.add(water);
  g.userData.water = water;
  g.userData.base = geo.attributes.position.array.slice();
  g.userData.foam = [];
  for (let i = 0; i < 3; i++) { // foam arcs at the shore
    const foam = new THREE.Mesh(
      new THREE.TorusGeometry(1.5 + i * 0.45, 0.03, 6, 36, Math.PI * 0.9),
      mat(0xf4fbff));
    foam.rotation.x = Math.PI / 2; foam.rotation.z = Math.PI * 1.05;
    foam.scale.set(1.35, 0.5, 1);
    foam.position.set(0.35, 0.3 + i * 0.09, -1.7 - i * 0.45);
    foam.userData.baseZ = foam.position.z;
    foam.userData.baseY = foam.position.y;
    g.add(foam);
    g.userData.foam.push(foam);
  }
  return g;
}

function buildCoin() {
  const g = new THREE.Group();
  const coin = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 0.16, 28),
    mat(0xf2b73c, { emissive: 0x6e4a00 }));
  coin.rotation.x = Math.PI / 2; g.add(coin);
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.78, 0.06, 8, 32), mat(0xffd873));
  ring.position.z = 0.09; g.add(ring);
  const star = new THREE.Mesh(new THREE.OctahedronGeometry(0.34), mat(0xffe9a8));
  star.scale.z = 0.35; star.position.z = 0.1; g.add(star);
  return g;
}

function buildIce(rand) {
  const g = new THREE.Group();
  const iceMat = mat(0xbfe9ff, { emissive: 0x2c5a78, transparent: true, opacity: 0.92 });
  const main = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 0), iceMat);
  main.scale.y = 1.25; g.add(main);
  for (let i = 0; i < 5; i++) {
    const shard = new THREE.Mesh(new THREE.ConeGeometry(0.22, 0.9, 6), iceMat);
    const a = (i / 5) * Math.PI * 2;
    shard.position.set(Math.cos(a) * 0.95, -0.55, Math.sin(a) * 0.5);
    shard.rotation.z = Math.cos(a) * 0.5;
    g.add(shard);
  }
  const puddle = new THREE.Mesh(new THREE.CircleGeometry(1.25, 24),
    new THREE.MeshBasicMaterial({ color: 0x2e7fb8, transparent: true, opacity: 0.0, depthWrite: false }));
  puddle.rotation.x = -Math.PI / 2; puddle.position.y = -1.28;
  g.add(puddle); g.userData.puddle = puddle;
  return g;
}


function buildFlame(rand) {
  const g = new THREE.Group();
  const layers = [[1.0, 0xe85d1f, 0x7a2a00], [0.72, 0xf59b23, 0x8a4d00], [0.44, 0xffd54f, 0x997a00]];
  g.userData.flames = [];
  for (const [sc, col, em] of layers) {
    const f = new THREE.Mesh(new THREE.ConeGeometry(0.52 * sc, 2.05 * sc, 12),
      mat(col, { emissive: em, transparent: true, opacity: 0.94 }));
    f.position.y = 0.55 * sc + (1 - sc) * 0.55; f.scale.z = 0.72;
    g.add(f); g.userData.flames.push(f);
  }
  for (const side of [-1, 1]) { // side licks break the cone silhouette
    const lick = new THREE.Mesh(new THREE.ConeGeometry(0.26, 1.05, 10),
      mat(0xf59b23, { emissive: 0x8a4d00, transparent: true, opacity: 0.92 }));
    lick.position.set(0.48 * side, 0.28, -0.05);
    lick.rotation.z = -0.42 * side; lick.scale.z = 0.7;
    g.add(lick); g.userData.flames.push(lick);
  }
  for (let i = 0; i < 7; i++) { // embers
    const e = new THREE.Mesh(new THREE.SphereGeometry(0.05, 6, 5),
      mat(0xffc94d, { emissive: 0xcc7700 }));
    e.position.set((rand() - 0.5) * 1.3, rand() * 1.5 - 0.2, 0.3); g.add(e);
  }
  const log = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.13, 1.25, 8), mat(0x5a3a22));
  log.rotation.z = Math.PI / 2; log.rotation.y = 0.4; log.position.y = -0.62; g.add(log);
  const log2 = log.clone(); log2.rotation.y = -0.5; log2.position.y = -0.55; g.add(log2);
  return g;
}

function buildTree(rand) {
  const g = new THREE.Group();
  const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.26, 1.5, 10), mat(0x6b4423));
  trunk.position.y = -0.55; g.add(trunk);
  const greens = [0x2e8b47, 0x3da35d, 0x57b86a];
  const blobs = [[0, 0.75, 0, 0.95], [-0.62, 0.35, 0.1, 0.62], [0.62, 0.4, -0.05, 0.66], [0.1, 1.25, 0, 0.6]];
  blobs.forEach(([x, y, z, r], i) => {
    const b = new THREE.Mesh(new THREE.SphereGeometry(r, 14, 10), mat(greens[i % 3]));
    b.position.set(x, y, z); g.add(b);
  });
  for (let i = 0; i < 8; i++) { // fruit dots
    const a = rand() * Math.PI * 2;
    const fruit = new THREE.Mesh(new THREE.SphereGeometry(0.07, 8, 6), mat(0xe23b2e));
    fruit.position.set(Math.cos(a) * 0.85, 0.45 + rand() * 0.8, Math.abs(Math.sin(a)) * 0.6);
    g.add(fruit);
  }
  return g;
}

function buildRocket() {
  const g = new THREE.Group();
  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.48, 1.7, 16), mat(0xf2f4f6));
  g.add(body);
  const nose = new THREE.Mesh(new THREE.ConeGeometry(0.42, 0.75, 16), mat(0xe23b2e));
  nose.position.y = 1.22; g.add(nose);
  const win = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.17, 0.06, 14), mat(0x1c6fc4, { emissive: 0x0a2e52 }));
  win.rotation.x = Math.PI / 2; win.position.set(0, 0.45, 0.43); g.add(win);
  const stripe = new THREE.Mesh(new THREE.CylinderGeometry(0.49, 0.49, 0.18, 16), mat(0xe23b2e));
  stripe.position.y = -0.55; g.add(stripe);
  for (let i = 0; i < 3; i++) {
    const a = (i / 3) * Math.PI * 2 + 0.5;
    const fin = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.65, 0.42), mat(0xe23b2e));
    fin.position.set(Math.cos(a) * 0.52, -0.75, Math.sin(a) * 0.52);
    fin.rotation.y = -a; g.add(fin);
  }
  const flame = new THREE.Mesh(new THREE.ConeGeometry(0.3, 0.95, 12),
    mat(0xf59b23, { emissive: 0xcc6600, transparent: true, opacity: 0.95 }));
  flame.rotation.x = Math.PI; flame.position.y = -1.35; g.add(flame);
  g.userData.flames = [flame];
  return g;
}

function buildClock() {
  const g = new THREE.Group();
  const rim = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 0.16, 28), mat(0x2b4c9b));
  rim.rotation.x = Math.PI / 2; g.add(rim);
  const face = new THREE.Mesh(new THREE.CylinderGeometry(0.88, 0.88, 0.18, 28), mat(0xfdfdf8));
  face.rotation.x = Math.PI / 2; g.add(face);
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    const tick = new THREE.Mesh(new THREE.BoxGeometry(0.05, i % 3 === 0 ? 0.16 : 0.09, 0.03), mat(0x222222));
    tick.position.set(Math.sin(a) * 0.72, Math.cos(a) * 0.72, 0.11); tick.rotation.z = -a; g.add(tick);
  }
  const hour = new THREE.Group(); const hh = new THREE.Mesh(new THREE.BoxGeometry(0.09, 0.5, 0.03), mat(0x222222));
  hh.position.y = 0.2; hour.add(hh); hour.position.z = 0.12; g.add(hour);
  const min = new THREE.Group(); const mh = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.75, 0.03), mat(0xe23b2e));
  mh.position.y = 0.32; min.add(mh); min.position.z = 0.13; g.add(min);
  const pin = new THREE.Mesh(new THREE.SphereGeometry(0.08, 10, 8), mat(0xe23b2e));
  pin.position.z = 0.14; g.add(pin);
  g.userData.hands = { hour, min };
  return g;
}

function buildMagnet() {
  const g = new THREE.Group();
  const red = mat(0xd92b2b, { emissive: 0x4a0000 });
  const silver = mat(0xd7dde3);
  const arc = new THREE.Mesh(new THREE.TorusGeometry(0.62, 0.24, 12, 24, Math.PI), red);
  g.add(arc);
  for (const side of [-1, 1]) {
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.85, 12), red);
    leg.position.set(0.62 * side, -0.42, 0); g.add(leg);
    const tip = new THREE.Mesh(new THREE.CylinderGeometry(0.245, 0.245, 0.34, 12), silver);
    tip.position.set(0.62 * side, -0.72, 0); g.add(tip);
  }
  g.rotation.z = Math.PI; // poles down, classic U
  g.userData.arc = arc;
  return g;
}

// Wave 20 objects: car / house / heart (topic-carry subjects).
function buildCar() {
  const g = new THREE.Group();
  const paint = mat(0xe23b2e, { emissive: 0x330000 });
  const body = new THREE.Mesh(new THREE.BoxGeometry(2.1, 0.55, 1.0), paint);
  body.position.y = -0.25; g.add(body);
  const cabin = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.55, 0.92), mat(0x9fd4ee, { emissive: 0x123a52 }));
  cabin.position.set(-0.08, 0.28, 0); g.add(cabin);
  const roof = new THREE.Mesh(new THREE.BoxGeometry(1.25, 0.1, 0.98), paint);
  roof.position.set(-0.08, 0.6, 0); g.add(roof);
  for (const [x, z] of [[-0.72, 0.52], [0.72, 0.52], [-0.72, -0.52], [0.72, -0.52]]) {
    const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.16, 16), mat(0x1c1c22));
    wheel.rotation.x = Math.PI / 2; wheel.position.set(x, -0.58, z); g.add(wheel);
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.18, 12), mat(0xd7dde3));
    hub.rotation.x = Math.PI / 2; hub.position.set(x, -0.58, z); g.add(hub);
  }
  for (const z of [-0.32, 0.32]) {
    const light = new THREE.Mesh(new THREE.SphereGeometry(0.1, 10, 8),
      mat(0xffe9a3, { emissive: 0xaa7700 }));
    light.position.set(1.06, -0.18, z); g.add(light);
  }
  return g;
}

function buildHouse() {
  const g = new THREE.Group();
  const walls = new THREE.Mesh(new THREE.BoxGeometry(1.7, 1.35, 1.3), mat(0xf4e3c2));
  walls.position.y = -0.35; g.add(walls);
  const roof = new THREE.Mesh(new THREE.ConeGeometry(1.45, 0.85, 4), mat(0xb84a32));
  roof.rotation.y = Math.PI / 4; roof.scale.z = 0.78;
  roof.position.y = 0.75; g.add(roof);
  const door = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.78, 0.06), mat(0x6b4226));
  door.position.set(-0.35, -0.62, 0.68); g.add(door);
  for (const x of [0.42]) {
    const win = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.5, 0.06),
      mat(0xffe9a3, { emissive: 0x664d00 }));
    win.position.set(x, -0.2, 0.68); g.add(win);
  }
  const chimney = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.7, 0.3), mat(0x9a9aa2));
  chimney.position.set(0.55, 0.95, 0); g.add(chimney);
  return g;
}

function buildHeart() {
  const g = new THREE.Group();
  const red = mat(0xd92b4a, { emissive: 0x4a0010 });
  for (const x of [-0.42, 0.42]) {
    const lobe = new THREE.Mesh(new THREE.SphereGeometry(0.52, 18, 14), red);
    lobe.position.set(x, 0.32, 0); g.add(lobe);
  }
  const point = new THREE.Mesh(new THREE.ConeGeometry(0.68, 1.3, 18), red);
  point.rotation.x = Math.PI; point.scale.z = 0.72;
  point.position.y = -0.38; g.add(point);
  g.userData.heart = true;
  return g;
}

function buildSparkles(rand, n = 42) {
  const pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    pos[i * 3] = (rand() - 0.5) * 5.5;
    pos[i * 3 + 1] = rand() * 4.6 + 0.3;
    pos[i * 3 + 2] = -1.5 - rand() * 2.5;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  return new THREE.Points(geo, new THREE.PointsMaterial({
    color: 0xfff3b0, size: 0.07, transparent: true, opacity: 0.5 }));
}

function buildStars(rand, n = 220) {
  const pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    pos[i * 3] = (rand() - 0.5) * 22;
    pos[i * 3 + 1] = rand() * 9 + 0.6;
    pos[i * 3 + 2] = -6.5 - rand() * 2;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const stars = new THREE.Points(geo, new THREE.PointsMaterial({
    color: 0xffffff, size: 0.055, transparent: true, opacity: 0,
  }));
  return stars;
}

// ---------------------------------------------------------------------
// Scene assembly per spec.
// ---------------------------------------------------------------------
let current = null;

function disposeScene(scene) {
  scene.traverse((o) => {
    if (o.geometry) o.geometry.dispose();
    if (o.material) { (Array.isArray(o.material) ? o.material : [o.material])
      .forEach((m) => { if (m.map) m.map.dispose(); m.dispose(); }); }
  });
}

function load(spec, width, height) {
  if (current) disposeScene(current.scene);
  renderer.setSize(width, height);
  const rand = rng(spec.seed || 7);
  const scene = new THREE.Scene();
  const night = spec.setting === 'night_studio';
  const coast = spec.setting === 'coast';
  // Wave 20 locations: space / garden / city join coast as the ONE
  // non-studio location (skill rhythm unchanged).
  const space = spec.setting === 'space';
  const garden = spec.setting === 'garden';
  const city = spec.setting === 'city';
  const dark = night || space;

  const wallTex = gradientTexture(
    dark ? '#050d24' : coast ? '#8fd4ee' : garden ? '#a8dcb0'
      : city ? '#b8c9d9' : '#17a2b8',
    dark ? '#123a5e' : coast ? '#e8f7fd' : garden ? '#e6f7df'
      : city ? '#e8eef4' : '#0e7490');
  const wallMat = new THREE.MeshBasicMaterial({ map: wallTex });
  const wall = new THREE.Mesh(new THREE.PlaneGeometry(30, 18), wallMat);
  wall.position.set(0, 5.5, -7); scene.add(wall);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(30, 18),
    mat(dark ? 0x0d2c44 : coast ? 0xd9b380 : garden ? 0x5da85f
      : city ? 0x8b98a5 : 0x0b6478));
  floor.rotation.x = -Math.PI / 2; floor.position.z = 1; scene.add(floor);
  if (coast) { // wet-sand band where the tide works
    const wet = new THREE.Mesh(new THREE.PlaneGeometry(30, 2.4), mat(0xb9925e));
    wet.rotation.x = -Math.PI / 2; wet.position.set(0, 0.01, -1.9); scene.add(wet);
    if (spec.effect !== 'tide_drop') {
      // Wave 115 coast sea backdrop: non-tide coast beats (eclipse,
      // wobble) showed sand and sky with no sea at all. A horizon
      // water band + foam shoreline + wave lines behind the stage
      // disc. The tide beat keeps its own animated ocean instead, so
      // the retreat still reads as the sea leaving.
      const sea = new THREE.Mesh(new THREE.PlaneGeometry(30, 6.0),
        mat(0x1a86c4, { emissive: 0x0a3a5c }));
      sea.rotation.x = -Math.PI / 2; sea.position.set(0, 0.05, -5.55);
      scene.add(sea);
      const foamLine = new THREE.Mesh(new THREE.PlaneGeometry(30, 0.18),
        mat(0xf4fbff));
      foamLine.rotation.x = -Math.PI / 2;
      foamLine.position.set(0, 0.065, -2.62); scene.add(foamLine);
      for (const [wz, wOpacity] of [[-3.4, 0.55], [-4.5, 0.4], [-5.7, 0.3]]) {
        const waveLine = new THREE.Mesh(new THREE.PlaneGeometry(30, 0.09),
          new THREE.MeshBasicMaterial({ color: 0xeaf7ff, transparent: true,
            opacity: wOpacity, depthWrite: false }));
        waveLine.rotation.x = -Math.PI / 2;
        waveLine.position.set(0, 0.07, wz); scene.add(waveLine);
      }
    }
  }
  scene.fog = new THREE.Fog(dark ? 0x0a1e3c : coast ? 0xcfeefb
    : garden ? 0xd8f2d0 : city ? 0xdbe5ee : 0x0e7490, 13, 26);
  if (garden) { // backdrop trees + bushes, flat silhouettes
    for (let i = 0; i < 7; i++) {
      const x = -6 + i * 2 + (rand() - 0.5);
      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.16, 1.6, 8), mat(0x6b4226));
      trunk.position.set(x, 0.8, -4.6 - rand()); scene.add(trunk);
      const crown = new THREE.Mesh(new THREE.SphereGeometry(0.95 + rand() * 0.5, 12, 10),
        mat(i % 2 ? 0x2e7d46 : 0x3f9e57));
      crown.position.set(x, 2.3 + rand() * 0.7, -4.6 - rand()); scene.add(crown);
    }
  }
  if (city) { // skyline silhouettes with lit windows
    for (let i = 0; i < 8; i++) {
      const hgt = 2.2 + rand() * 3.2;
      const tower = new THREE.Mesh(new THREE.BoxGeometry(1.3, hgt, 1),
        mat(i % 2 ? 0x5b7186 : 0x71879c));
      tower.position.set(-6.5 + i * 1.85, hgt / 2, -5.2); scene.add(tower);
      for (let wy = 0.7; wy < hgt - 0.3; wy += 0.65) {
        const win = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.3, 0.05),
          mat(0xffe9a3, { emissive: 0x665500 }));
        win.position.set(-6.5 + i * 1.85 + (rand() - 0.5) * 0.6, wy, -4.68);
        scene.add(win);
      }
    }
    const road = new THREE.Mesh(new THREE.PlaneGeometry(30, 2.2), mat(0x3c4652));
    road.rotation.x = -Math.PI / 2; road.position.set(0, 0.015, 1.9);
    scene.add(road);
  }

  const hemi = new THREE.HemisphereLight(0xffffff, 0x1c4a5e, night ? 0.75 : 1.15);
  scene.add(hemi);
  const key = new THREE.DirectionalLight(0xffffff, night ? 1.1 : 1.9);
  key.position.set(3.5, 6, 5); scene.add(key);
  const fill = new THREE.DirectionalLight(0xbfe9ff, 0.55);
  fill.position.set(-4, 3, 4); scene.add(fill);

  const stars = buildStars(rand);
  stars.material.opacity = dark ? 0.95 : 0;
  scene.add(stars);
  // Wave 16 set dressing: stage disc + backdrop arch + sparkles —
  // depth without breaking the flat-studio core.
  const disc = new THREE.Mesh(new THREE.CircleGeometry(2.6, 36),
    mat(dark ? 0x123a5e : coast ? 0xe3c493 : garden ? 0x74c476
      : city ? 0xa7b6c4 : 0x0f7d94));
  disc.rotation.x = -Math.PI / 2; disc.position.set(0, 0.008, 0.2); scene.add(disc);
  if (coast || garden || city) { // location stage ring; studio stays flat
    const ring = new THREE.Mesh(new THREE.TorusGeometry(2.6, 0.035, 8, 48),
      mat(0xf4f0e5, { emissive: 0x333026 }));
    ring.rotation.x = Math.PI / 2; ring.position.set(0, 0.02, 0.2); scene.add(ring);
  }
  const sparkles = buildSparkles(rand);
  scene.add(sparkles);

  // Character: fixed core, scale trick via spec.character.scale.
  const ch = buildCharacter(spec.character?.gender || 'man');
  const tiny = spec.character?.scale === 'tiny';
  const giant = spec.character?.scale === 'giant';
  const charScale = tiny ? 0.46 : giant ? 1.35 : 1.0;
  ch.root.scale.setScalar(charScale);
  const charX = spec.effect === 'question' ? -0.42 : tiny ? -0.98 : -0.64;
  ch.root.position.set(charX, 0, tiny ? 0.9 : 0.35);
  ch.root.rotation.y = tiny ? 0.35 : 0.14;
  if (spec.character?.present !== false) scene.add(ch.root);

  // Key object placement: giant behind/above a tiny human (scale
  // trick), or human-scale beside a normal character.
  const builders = { moon: buildMoon, earth: buildEarth, sun: buildSun,
                     ocean: buildOcean, coin: buildCoin, ice: buildIce,
                     flame: buildFlame, tree: buildTree, rocket: buildRocket,
                     clock: buildClock, magnet: buildMagnet,
                     car: buildCar, house: buildHouse, heart: buildHeart };
  let obj = null, objBase = { x: 0.56, y: 3.0, z: -0.7, s: 0.92 };
  if (spec.key_object && spec.key_object !== 'none' && builders[spec.key_object]) {
    obj = builders[spec.key_object](rand);
    if (spec.key_object === 'ocean') objBase = { x: 0, y: 0, z: 0, s: 1 };
    else if (tiny) objBase = { x: 0.42, y: 3.25, z: -1.15, s: 1.22 };
    else if (spec.effect === 'question') objBase = { x: 0.74, y: 4.05, z: -1.3, s: 0.62 };
    else if (spec.effect === 'hold' || spec.character?.pose === 'hold') {
      objBase = { x: charX + 0.15, y: 2.15, z: 1.05, s: 0.52 };
    }
    const scaleCap = { tree: 0.68, rocket: 0.78, flame: 0.9, car: 0.82,
                       house: 0.85, sun: 0.72, earth: 0.8, moon: 0.82,
                       coin: 0.85, clock: 0.85, magnet: 0.85, heart: 0.85,
                       ice: 0.8 }[spec.key_object];
    if (scaleCap) objBase.s = Math.min(objBase.s, tiny ? scaleCap * 1.6 : scaleCap);
    obj.position.set(objBase.x, objBase.y, objBase.z);
    obj.scale.setScalar(objBase.s);
    scene.add(obj);
    if (spec.key_object !== 'ocean') {
      const sh = blobShadow(1.1 * objBase.s, 0.5 * objBase.s, 0.2);
      sh.position.x = objBase.x; sh.position.z = objBase.z + 0.4;
      scene.add(sh);
    }
  }
  // Eclipse needs the sun behind the moon; seasons needs a sun to arc.
  let sun = null;
  if (spec.effect === 'eclipse_gone' || spec.effect === 'seasons') {
    sun = buildSun();
    sun.position.set(objBase.x, objBase.y + 0.25, objBase.z - 1.6);
    sun.scale.setScalar(spec.effect === 'seasons' ? 0.7 : 0.85);
    scene.add(sun);
  }
  // Tide beat keeps a small moon whose pull is leaving.
  let tideMoon = null;
  if (spec.effect === 'tide_drop') {
    tideMoon = buildMoon(rand);
    tideMoon.position.set(1.05, 4.35, -2.6); tideMoon.scale.setScalar(0.68);
    scene.add(tideMoon);
  }

  const camSpec = {
    medium: { y: 2.1, z: 8.0, look: 2.0 },
    close: { y: 2.35, z: 6.3, look: 2.2 },
    wide: { y: 2.3, z: 10.2, look: 2.25 },
    low: { y: 1.15, z: 8.4, look: 2.55 },
  }[spec.camera] || { y: 2.1, z: 8.0, look: 2.0 };
  const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 60);

  current = { scene, camera, spec, ch, obj, objBase, sun, tideMoon, stars, sparkles, dup: null,
              hemi, key, wall, wallMat, floor, camSpec, charScale, charX };
  return current;
}

function renderFrame(t) {
  const c = current; if (!c) throw new Error('no scene loaded');
  const { spec, ch, obj, objBase } = c;
  const p = smooth(0.3, 0.72, t); // transformation in place, mid-shot
  const wave = Math.sin(t * Math.PI * 2);

  // Camera: locked-off + slow push-in only (skill zoom rules).
  const push = 1 - 0.045 * t;
  c.camera.position.set(0, c.camSpec.y, c.camSpec.z * push);
  c.camera.lookAt(0, c.camSpec.look, 0);

  ch.root.position.x = c.charX;
  let pose = spec.character?.pose || 'stand';
  let mixPose = pose, mix = 0;
  if (obj) {
    obj.position.set(objBase.x, objBase.y + wave * 0.05, objBase.z);
    obj.scale.setScalar(objBase.s);
    obj.rotation.set(0, 0, 0);
    switch (spec.effect) {
      case 'vanish':
        obj.scale.setScalar(Math.max(0.001, objBase.s * (1 - p)));
        obj.position.y = objBase.y + p * 0.5;
        mixPose = 'shrug'; mix = p; break;
      case 'shrink':
        obj.scale.setScalar(objBase.s * lerp(1, 0.34, p)); break;
      case 'grow':
        obj.scale.setScalar(objBase.s * lerp(0.55, 1.25, p));
        mixPose = 'look_up'; mix = p; break;
      case 'darken': {
        obj.scale.setScalar(Math.max(0.001, objBase.s * (1 - p)));
        c.hemi.intensity = lerp(1.15, 0.32, p);
        c.key.intensity = lerp(1.9, 0.45, p);
        const dim = lerp(1, 0.16, p);
        c.wallMat.color.setScalar(dim);
        if (c.floor) {
          if (!c.floorBase) c.floorBase = c.floor.material.color.clone();
          c.floor.material.color.copy(c.floorBase).multiplyScalar(dim);
        }
        c.stars.material.opacity = p * 0.95;
        mixPose = 'shrug'; mix = p; break;
      }
      case 'eclipse_gone': // moon slides off the sun, light returns
        obj.position.x = objBase.x + lerp(-0.15, 1.75, p);
        obj.position.y = objBase.y + 0.25 + p * 0.7;
        obj.scale.setScalar(objBase.s * lerp(1.05, 0.8, p));
        c.hemi.intensity = lerp(0.55, 1.15, p);
        c.key.intensity = lerp(0.8, 1.9, p);
        mixPose = 'point_up'; mix = p; break;
      case 'tide_drop': { // ocean retreats + drops, moon pull leaves
        const water = obj.userData.water;
        if (!water) { obj.scale.setScalar(objBase.s * lerp(1, 0.4, p)); break; }
        water.position.y = lerp(0.32, -0.25, p);
        water.position.z = lerp(-3.6, -5.6, p);
        const pos = water.geometry.attributes.position;
        const base = obj.userData.base;
        for (let i = 0; i < pos.count; i++) {
          const x = base[i * 3], y = base[i * 3 + 1];
          pos.array[i * 3 + 2] = Math.sin(x * 1.1 + t * Math.PI * 4 + y) * 0.09 * (1 - p * 0.7);
        }
        pos.needsUpdate = true;
        // Foam follows the retreating water (Wave 115: arcs were
        // stranded on dry sand after the tide dropped).
        for (const foam of obj.userData.foam || []) {
          foam.position.z = foam.userData.baseZ - p * 1.9;
          foam.position.y = foam.userData.baseY - p * 0.22;
        }
        if (c.tideMoon) c.tideMoon.scale.setScalar(0.68 * lerp(1, 0.25, p));
        mixPose = 'shrug'; mix = p; break;
      }
      case 'wobble': { // tilt oscillation grows — no stabilizer
        const amp = lerp(0.06, 0.55, p);
        obj.position.x = objBase.x + Math.sin(t * Math.PI * 5) * 0.16 * p;
        if (obj.userData.tilt) obj.userData.tilt.rotation.z = 0.41 + Math.sin(t * Math.PI * 5) * amp;
        obj.rotation.y = t * 0.7;
        break;
      }
      case 'stabilize': { // wobble damps to the steady 23.5°
        const amp = lerp(0.4, 0.0, p);
        if (obj.userData.tilt) obj.userData.tilt.rotation.z = 0.41 + Math.sin(t * Math.PI * 5) * amp;
        obj.rotation.y = t * 0.45;
        mixPose = 'point_up'; mix = p; break;
      }
      case 'seasons': { // tilt swings, sun arcs side to side
        if (obj.userData.tilt) obj.userData.tilt.rotation.z = lerp(0.05, 0.72, p);
        obj.rotation.y = t * 1.1;
        if (c.sun) {
          c.sun.position.x = objBase.x + lerp(-1.9, 1.9, p);
          c.sun.position.y = objBase.y + 0.95 + Math.sin(p * Math.PI) * 0.55;
        }
        break;
      }
      case 'orbit':
        obj.rotation.y = t * 0.9;
        if (obj.userData.rays) obj.userData.rays.rotation.z = t * 0.5;
        break;
      case 'freeze': {
        obj.scale.setScalar(objBase.s * lerp(0.45, 1.12, p));
        c.key.color.setHSL(0.58, 0.5, lerp(1, 0.82, p));
        if (!c.frost) {
          c.frost = new THREE.Mesh(new THREE.IcosahedronGeometry(1.18, 1),
            new THREE.MeshBasicMaterial({ color: 0xcfeeff, transparent: true,
              opacity: 0, depthWrite: false }));
          c.scene.add(c.frost);
        }
        c.frost.position.copy(obj.position);
        c.frost.scale.setScalar(obj.scale.x);
        c.frost.material.opacity = p * 0.38;
        if (obj.userData.hands) { // frozen time: hands stop dead
          obj.userData.hands.min.rotation.z = -0.7;
          obj.userData.hands.hour.rotation.z = -2.4;
        }
        ch.root.position.x = c.charX + Math.sin(t * Math.PI * 22) * 0.012 * p; // shiver
        break;
      }
      case 'melt':
        obj.scale.set(objBase.s * lerp(1, 1.15, p), objBase.s * lerp(1, 0.22, p), objBase.s);
        obj.position.y = objBase.y - p * objBase.s * 0.75;
        if (obj.userData.puddle) obj.userData.puddle.material.opacity = p * 0.75;
        break;
      case 'burst': { // scale-pop + sparkle flare, object survives smaller
        const pop = p < 0.5 ? lerp(1, 1.45, p * 2) : lerp(1.45, 0.62, (p - 0.5) * 2);
        obj.scale.setScalar(objBase.s * pop);
        obj.rotation.y = Math.sin(p * Math.PI) * 0.55;
        if (c.sparkles) c.sparkles.material.opacity = 0.5 + p * 0.5;
        mixPose = 'celebrate'; mix = p; break;
      }
      case 'drop': { // falls with a bounce, character watches it land
        const fall = p * p;
        const bounce = p > 0.82 ? Math.abs(Math.sin((p - 0.82) / 0.18 * Math.PI)) * 0.22 * (1 - p) : 0;
        obj.position.y = lerp(objBase.y, 1.05, fall) + bounce;
        obj.rotation.z = p * 0.5;
        break;
      }
      case 'duplicate': { // second copy slides out — scale/count trick
        if (!c.dup) { c.dup = obj.clone(); c.scene.add(c.dup); }
        c.dup.visible = p > 0.05;
        c.dup.position.set(objBase.x + lerp(0, 1.05, p), objBase.y + 0.42 * p + wave * 0.05, objBase.z - 0.45);
        c.dup.scale.setScalar(objBase.s * lerp(0.2, 0.92, p));
        obj.position.x = objBase.x - lerp(0, 0.55, p);
        mixPose = 'celebrate'; mix = p; break;
      }
      case 'float_up': // rocket/flame rises, gentle sway
        obj.position.y = objBase.y + lerp(-0.7, 0.85, p);
        obj.position.x = objBase.x + Math.sin(t * Math.PI * 3) * 0.06;
        obj.rotation.z = Math.sin(t * Math.PI * 3) * 0.05;
        break;
      case 'flip': // gravity/reversal: object turns upside down in place
        obj.rotation.z = Math.PI * p;
        obj.position.y = objBase.y + Math.sin(p * Math.PI) * 0.55;
        break;
      case 'question':
        obj.position.y = objBase.y + wave * 0.09;
        obj.rotation.y = Math.sin(t * Math.PI) * 0.35;
        break;
      default: // present
        obj.rotation.y = Math.sin(t * Math.PI) * 0.22;
        if (obj.userData.rays) obj.userData.rays.rotation.z = t * 0.4;
    }
    if (c.sun && c.sun.userData.rays) c.sun.userData.rays.rotation.z = t * 0.45;
  }
  if (obj && obj.userData.flames) {
    obj.userData.flames.forEach((f, i) => {
      const fl = 1 + Math.sin(t * Math.PI * (7 + i * 2.3)) * 0.09;
      f.scale.set(fl, 2 - fl > 0 ? 1 + (fl - 1) * 1.6 : 1, f.scale.z);
      f.rotation.y = t * (1.2 + i * 0.5);
    });
  }
  if (obj && obj.userData.heart) {
    const beat = 1 + Math.max(0, Math.sin(t * Math.PI * 6)) * 0.09;
    obj.scale.setScalar(objBase.s * beat);
  }
  if (obj && obj.userData.hands && spec.effect !== 'freeze') {
    obj.userData.hands.min.rotation.z = -t * Math.PI * 4;
    obj.userData.hands.hour.rotation.z = -0.8 - t * Math.PI / 3;
  }
  if (c.sparkles && spec.effect !== 'burst') {
    c.sparkles.material.opacity = 0; // flat studio: no ambient sparkles
  }
  applyPose(ch, pose, mixPose, mix, t);
  renderer.render(c.scene, c.camera);
}

window.__scene = {
  version: 'threejs-r180-whatif-4-wave39',
  renderFrames(spec, width, height, count, quality = 0.88) {
    load(spec, width, height);
    const frames = [];
    for (let i = 0; i < count; i++) {
      renderFrame(count === 1 ? 0.5 : i / (count - 1));
      frames.push(renderer.domElement.toDataURL('image/jpeg', quality));
    }
    return frames;
  },
  renderStill(spec, width, height, t = 0.55) {
    load(spec, width, height);
    renderFrame(t);
    return renderer.domElement.toDataURL('image/jpeg', 0.9);
  },
};
window.__sceneReady = true;

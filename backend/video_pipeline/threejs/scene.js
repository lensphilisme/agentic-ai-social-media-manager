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
const mat = (color, opts = {}) => new THREE.MeshLambertMaterial({ color, ...opts });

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
  const torso = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.36, 1.05, 14), tee);
  torso.position.y = 1.88; torso.scale.z = 0.72; body.add(torso);
  const shoulders = new THREE.Mesh(new THREE.SphereGeometry(0.43, 14, 10), tee);
  shoulders.position.y = 2.38; shoulders.scale.set(1, 0.62, 0.72); body.add(shoulders);
  const hem = new THREE.Mesh(new THREE.CylinderGeometry(0.38, 0.4, 0.16, 14), tee);
  hem.position.y = 1.38; hem.scale.z = 0.72; body.add(hem);

  // Arms: shoulder pivot -> sleeve, upper arm, elbow pivot -> forearm, hand.
  const arms = {};
  for (const side of [-1, 1]) {
    const shoulder = new THREE.Group(); shoulder.position.set(0.52 * side, 2.34, 0.06);
    const sleeve = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.15, 0.34, 10), tee);
    sleeve.position.y = -0.14; shoulder.add(sleeve);
    const upper = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.1, 0.52, 10), skin);
    upper.position.y = -0.42; shoulder.add(upper);
    const elbow = new THREE.Group(); elbow.position.y = -0.68; shoulder.add(elbow);
    const fore = new THREE.Mesh(new THREE.CylinderGeometry(0.095, 0.085, 0.5, 10), skin);
    fore.position.y = -0.24; elbow.add(fore);
    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.13, 10, 8), skin);
    hand.position.y = -0.54; hand.scale.set(0.85, 1.15, 0.9); elbow.add(hand);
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
  const mouth = new THREE.Mesh(new THREE.TorusGeometry(0.09, 0.018, 6, 12, Math.PI), mat(0x7a3b2e));
  mouth.position.set(0, -0.2, 0.38); mouth.rotation.z = Math.PI; headG.add(mouth);
  const hair = new THREE.Mesh(new THREE.SphereGeometry(0.45, 18, 14), hairMat);
  hair.scale.set(0.96, woman ? 1.12 : 0.92, 0.98);
  hair.position.set(0, woman ? 0.1 : 0.14, -0.07); headG.add(hair);
  // Face opening: push a skin-coloured cap slightly forward/down is
  // fiddly; instead the hair sphere sits high/back so the face shows.
  if (woman) {
    const back = new THREE.Mesh(new THREE.CapsuleGeometry(0.34, 0.85, 6, 12), hairMat);
    back.position.set(0, -0.55, -0.44); back.scale.z = 0.48; headG.add(back);
    for (const side of [-1, 1]) {
      const strand = new THREE.Mesh(new THREE.CapsuleGeometry(0.11, 0.6, 4, 8), hairMat);
      strand.position.set(0.4 * side, -0.42, 0.08); headG.add(strand);
    }
  }
  root.add(blobShadow(0.62, 0.4));
  return { root, body, headG, arms, eyes };
}

// Pose = [shoulderL.z, elbowL.x, shoulderR.z, elbowR.x, head.x]
const POSES = {
  stand:    [0.16, -0.18, -0.16, -0.18, 0],
  point_up: [0.16, -0.18, -2.75, -0.12, -0.34],
  look_up:  [0.3, -0.3, -0.3, -0.3, -0.42],
  shrug:    [1.15, -0.55, -1.15, -0.55, 0.06],
  hold:     [0.55, -1.25, -0.55, -1.25, -0.12],
  wave:     [0.16, -0.18, -2.9, -0.35, -0.08],
};
function applyPose(ch, poseName, mixPose, mix, t) {
  const a = POSES[poseName] || POSES.stand;
  const b = POSES[mixPose] || a;
  const v = a.map((x, i) => lerp(x, b[i], mix));
  const sway = Math.sin(t * Math.PI * 2) * 0.035;
  ch.arms.L.shoulder.rotation.z = v[0] + sway;
  ch.arms.L.elbow.rotation.x = v[1];
  ch.arms.R.shoulder.rotation.z = v[2] - sway;
  ch.arms.R.elbow.rotation.x = v[3] + (poseName === 'wave' ? Math.sin(t * Math.PI * 6) * 0.4 : 0);
  ch.headG.rotation.x = v[4];
  ch.body.position.y = Math.abs(Math.sin(t * Math.PI * 2)) * 0.03; // idle bob
  ch.body.rotation.z = Math.sin(t * Math.PI * 2) * 0.012;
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
  const geo = new THREE.PlaneGeometry(16, 6.5, 40, 14);
  const water = new THREE.Mesh(geo, mat(0x1477b8, { emissive: 0x06324e }));
  water.rotation.x = -Math.PI / 2 + 0.34;
  water.position.set(0, 0.55, -3.1);
  g.add(water);
  g.userData.water = water;
  g.userData.base = geo.attributes.position.array.slice();
  for (let i = 0; i < 3; i++) { // foam arcs at the shore
    const foam = new THREE.Mesh(
      new THREE.TorusGeometry(1.5 + i * 0.45, 0.03, 6, 36, Math.PI * 0.9),
      mat(0xf4fbff));
    foam.rotation.x = Math.PI / 2; foam.rotation.z = Math.PI * 1.05;
    foam.scale.set(1.35, 0.5, 1);
    foam.position.set(0.35, 0.3 + i * 0.09, -1.7 - i * 0.45);
    g.add(foam);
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

  const wallTex = gradientTexture(
    night ? '#0a1e3c' : coast ? '#8fd4ee' : '#17a2b8',
    night ? '#123a5e' : coast ? '#e8f7fd' : '#0e7490');
  const wall = new THREE.Mesh(new THREE.PlaneGeometry(30, 18),
    new THREE.MeshBasicMaterial({ map: wallTex }));
  wall.position.set(0, 5.5, -7); scene.add(wall);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(30, 18),
    mat(night ? 0x0d2c44 : coast ? 0xd9b380 : 0x0b6478));
  floor.rotation.x = -Math.PI / 2; floor.position.z = 1; scene.add(floor);
  if (coast) { // wet-sand band where the tide works
    const wet = new THREE.Mesh(new THREE.PlaneGeometry(30, 3.4), mat(0xb9925e));
    wet.rotation.x = -Math.PI / 2; wet.position.set(0, 0.01, -1.6); scene.add(wet);
  }
  scene.fog = new THREE.Fog(night ? 0x0a1e3c : coast ? 0xcfeefb : 0x0e7490, 13, 26);

  const hemi = new THREE.HemisphereLight(0xffffff, 0x1c4a5e, night ? 0.75 : 1.15);
  scene.add(hemi);
  const key = new THREE.DirectionalLight(0xffffff, night ? 1.1 : 1.9);
  key.position.set(3.5, 6, 5); scene.add(key);
  const fill = new THREE.DirectionalLight(0xbfe9ff, 0.55);
  fill.position.set(-4, 3, 4); scene.add(fill);

  const stars = buildStars(rand);
  stars.material.opacity = night ? 0.95 : 0;
  scene.add(stars);

  // Character: fixed core, scale trick via spec.character.scale.
  const ch = buildCharacter(spec.character?.gender || 'man');
  const tiny = spec.character?.scale === 'tiny';
  const giant = spec.character?.scale === 'giant';
  const charScale = tiny ? 0.52 : giant ? 1.35 : 1.0;
  ch.root.scale.setScalar(charScale);
  const charX = spec.effect === 'question' ? -0.42 : tiny ? -0.98 : -0.64;
  ch.root.position.set(charX, 0, tiny ? 0.9 : 0.35);
  ch.root.rotation.y = tiny ? 0.35 : 0.14;
  if (spec.character?.present !== false) scene.add(ch.root);

  // Key object placement: giant behind/above a tiny human (scale
  // trick), or human-scale beside a normal character.
  const builders = { moon: buildMoon, earth: buildEarth, sun: buildSun,
                     ocean: buildOcean, coin: buildCoin, ice: buildIce };
  let obj = null, objBase = { x: 0.68, y: 3.0, z: -0.7, s: 0.92 };
  if (spec.key_object && spec.key_object !== 'none' && builders[spec.key_object]) {
    obj = builders[spec.key_object](rand);
    if (spec.key_object === 'ocean') objBase = { x: 0, y: 0, z: 0, s: 1 };
    else if (tiny) objBase = { x: 0.5, y: 3.3, z: -1.15, s: 1.38 };
    else if (spec.effect === 'question') objBase = { x: 0.74, y: 4.05, z: -1.3, s: 0.62 };
    else if (spec.effect === 'hold' || spec.character?.pose === 'hold') {
      objBase = { x: charX + 0.15, y: 2.15, z: 1.05, s: 0.52 };
    }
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
    sun.scale.setScalar(spec.effect === 'seasons' ? 0.7 : 1.08);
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

  current = { scene, camera, spec, ch, obj, objBase, sun, tideMoon, stars,
              hemi, key, wall, camSpec, charScale, charX };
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
      case 'darken':
        obj.scale.setScalar(Math.max(0.001, objBase.s * (1 - p)));
        c.hemi.intensity = lerp(1.15, 0.32, p);
        c.key.intensity = lerp(1.9, 0.45, p);
        c.stars.material.opacity = p * 0.95;
        mixPose = 'shrug'; mix = p; break;
      case 'eclipse_gone': // moon slides off the sun, light returns
        obj.position.x = objBase.x + lerp(-0.15, 2.6, p);
        obj.position.y = objBase.y + 0.25 + p * 0.7;
        obj.scale.setScalar(objBase.s * lerp(1.05, 0.8, p));
        c.hemi.intensity = lerp(0.55, 1.15, p);
        c.key.intensity = lerp(0.8, 1.9, p);
        mixPose = 'point_up'; mix = p; break;
      case 'tide_drop': { // ocean retreats + drops, moon pull leaves
        const water = obj.userData.water;
        water.position.y = lerp(0.55, -0.1, p);
        water.position.z = lerp(-3.1, -5.2, p);
        const pos = water.geometry.attributes.position;
        const base = obj.userData.base;
        for (let i = 0; i < pos.count; i++) {
          const x = base[i * 3], y = base[i * 3 + 1];
          pos.array[i * 3 + 2] = Math.sin(x * 1.1 + t * Math.PI * 4 + y) * 0.09 * (1 - p * 0.7);
        }
        pos.needsUpdate = true;
        if (c.tideMoon) c.tideMoon.scale.setScalar(0.68 * lerp(1, 0.25, p));
        mixPose = 'shrug'; mix = p; break;
      }
      case 'wobble': { // tilt oscillation grows — no stabilizer
        const amp = lerp(0.06, 0.42, p);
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
          c.sun.position.y = objBase.y + 1.5 + Math.sin(p * Math.PI) * 0.9;
        }
        break;
      }
      case 'orbit':
        obj.rotation.y = t * 0.9;
        if (obj.userData.rays) obj.userData.rays.rotation.z = t * 0.5;
        break;
      case 'freeze':
        obj.scale.setScalar(objBase.s * lerp(0.45, 1.12, p));
        c.key.color.setHSL(0.58, 0.5, lerp(1, 0.82, p));
        ch.root.position.x = c.charX + Math.sin(t * Math.PI * 22) * 0.012 * p; // shiver
        break;
      case 'melt':
        obj.scale.set(objBase.s * lerp(1, 1.15, p), objBase.s * lerp(1, 0.22, p), objBase.s);
        obj.position.y = objBase.y - p * objBase.s * 0.75;
        if (obj.userData.puddle) obj.userData.puddle.material.opacity = p * 0.75;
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
  applyPose(ch, pose, mixPose, mix, t);
  renderer.render(c.scene, c.camera);
}

window.__scene = {
  version: 'threejs-r180-whatif-1',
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

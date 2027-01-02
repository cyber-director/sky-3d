// Sky in 3D. Two scenes: the sky seen from Earth (camera at the origin) and a local scene around one object (units: parsecs).
import * as THREE from 'three';
import { build, HALF } from './views.js';
import { gasPicture, GAS, hubbleMix, chipColour, VERSION } from './gas.js';
import { summarise, drawChart, scaleBar, lyShort } from './analysis.js';

const $ = id => document.getElementById(id);
const DEG = Math.PI / 180, LY = 3.26156;
const REDUCED = matchMedia('(prefers-reduced-motion: reduce)').matches;
const KIND = { galaxy: ['Galaxy', '#c9b8ff'], open: ['Open star cluster', '#8fd3ff'], nebula: ['Nebula', '#ff8fa6'] };
const HOME_FOV = 70;

const renderer = new THREE.WebGLRenderer({ canvas: $('gl'), antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
const loader = new THREE.TextureLoader();
const texture = src => loader.loadAsync(src);
THREE.ColorManagement.enabled = false;
renderer.outputColorSpace = THREE.LinearSRGBColorSpace;           // pictures go to the screen unchanged

// Equatorial direction in three.js space: +y is the north celestial pole, RA grows to the left seen from inside.
const dirOf = (ra, dec) => new THREE.Vector3(Math.cos(dec * DEG) * Math.cos(ra * DEG), Math.sin(dec * DEG), -Math.cos(dec * DEG) * Math.sin(ra * DEG));

// ---------------- sky ----------------
const sky = new THREE.Scene(), skyCam = new THREE.PerspectiveCamera(HOME_FOV, 1, 0.1, 500);
const skyMat = new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: { map: { value: null }, ha: { value: null }, mixHa: { value: 0 } },
  vertexShader: `varying vec3 v; void main(){ v = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `uniform sampler2D map, ha; uniform float mixHa; varying vec3 v;
    void main(){ vec3 d = normalize(v); float ra = atan(-d.z, d.x) / 6.28318530718; float dec = asin(clamp(d.y, -1.0, 1.0)) / 3.14159265359;
      vec2 uv = vec2(fract(0.5 - ra), 0.5 + dec); vec3 c = texture2D(map, uv).rgb;
      gl_FragColor = vec4(mix(c, c * 0.35 + vec3(1.0, 0.27, 0.22) * texture2D(ha, uv).r, mixHa), 1.0); }` });
sky.add(new THREE.Mesh(new THREE.SphereGeometry(100, 96, 64), skyMat));

const patches = new Map();
function patch(o, canvas) {                  // sharp close-up laid on the sky where the object is
  const file = o.file;
  if (!patches.has(file)) {
    for (const [f, p] of patches) { if (patches.size < 6) break; sky.remove(p.mesh); p.mesh.material.uniforms.map.value?.dispose(); p.mesh.geometry.dispose(); p.mesh.material.dispose(); patches.delete(f); }
    const half = 99 * Math.tan(o.fov * DEG / 2);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(2 * half, 2 * half), new THREE.ShaderMaterial({ transparent: true, depthTest: false,
      uniforms: { map: { value: null }, a: { value: 0 } },
      vertexShader: `varying vec2 u; void main(){ u = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform sampler2D map; uniform float a; varying vec2 u;
        void main(){ vec2 e = min(u, 1.0 - u); vec3 c = texture2D(map, u).rgb;
          gl_FragColor = vec4(c, a * smoothstep(0.0, 0.18, min(e.x, e.y)) * smoothstep(0.0, 0.04, max(c.r, max(c.g, c.b)))); }` }));
    const n = dirOf(o.ra, o.dec), east = new THREE.Vector3(-Math.sin(o.ra * DEG), 0, -Math.cos(o.ra * DEG));
    const right = east.clone().negate(), back = n.clone().negate(), up = new THREE.Vector3().crossVectors(back, right);
    m.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(right, up, back));
    m.position.copy(n).multiplyScalar(99); m.visible = false;
    const p = { mesh: m, want: 0 }; patches.set(file, p);
    const t = new THREE.CanvasTexture(canvas); m.material.uniforms.map.value = t; m.visible = true; sky.add(m);
  }
  for (const [f, p] of patches) p.want = f === file ? 1 : 0;
  patches.get(file).mesh.material.uniforms.map.value.image = canvas; patches.get(file).mesh.material.uniforms.map.value.needsUpdate = true;
}

// ---------------- state ----------------
const S = { mode: 'sky', yaw: 84 * DEG, pitch: 5 * DEG, fov: HOME_FOV, fly: null, sel: null };
let objects = [], measured = {}, measuredIn;      // depth maps from Gaia central values (tools/measure.py)
const view = { ra: () => ((S.yaw / DEG) % 360 + 360) % 360, dec: () => S.pitch / DEG };

function flyTo(ra, dec, fov, secs, done) {
  const a = dirOf(view.ra(), view.dec()), b = dirOf(ra, dec);
  S.fly = { a, b, f0: S.fov, f1: fov, t: 0, secs: REDUCED ? 0.01 : secs, done };
}
function stepFly(dt) {
  const f = S.fly; if (!f) return;
  f.t = Math.min(1, f.t + dt / f.secs);
  const k = f.t * f.t * (3 - 2 * f.t), turn = Math.min(1, k * 1.5);      // turn first, then finish zooming
  const q = new THREE.Quaternion().setFromUnitVectors(f.a, f.b), v = f.a.clone().applyQuaternion(new THREE.Quaternion().slerp(q, turn));
  S.yaw = Math.atan2(-v.z, v.x); S.pitch = Math.asin(Math.max(-1, Math.min(1, v.y)));
  S.fov = f.f0 * Math.pow(f.f1 / f.f0, k);
  if (f.t === 1) { S.fly = null; f.done && f.done(); }
}

// ---------------- distances in words ----------------
const round = x => Number(x.toPrecision(3)).toLocaleString('en-US');
const lyText = pc => { const v = pc * LY; return v >= 1e6 ? round(v / 1e6) + ' million light-years' : round(v) + ' light-years'; };
const pcText = pc => pc >= 1e6 ? round(pc / 1e6) + ' Mpc' : pc >= 1e4 ? round(pc / 1e3) + ' kpc' : round(pc) + ' pc';
function card(o) {
  $('card').hidden = false; $('viewUI').hidden = true;
  $('cName').textContent = o.common && o.common !== o.name ? `${o.name} · ${o.common}` : o.name;
  $('cKind').textContent = KIND[o.kind][0];
  const range = o.lo == null ? 'no error published with this value' : lyText(o.lo) === lyText(o.hi) ? 'published values agree closely' : `likely between ${lyText(o.lo)} and ${lyText(o.hi)}`;
  const width = o.size ? `<br>About ${lyText(o.dist * o.size / 60 * DEG)} across.` : o.kind === 'nebula' ? `<br>This picture spans ${lyText(o.dist * o.fov * DEG)}.` : '';
  $('cDist').innerHTML = `<b>${lyText(o.dist)}</b> away (${pcText(o.dist)})<br><span class="dim">${range}</span>${width}`;
  $('cSrc').textContent = 'Distance: ' + o.source + '.' + (o.nmeas > 1 ? ' The range is the middle 68% of those values.' : '') + (o.press ? ` Picture: ${o.press}.` : '');
  $('cNote').textContent = 'Flying in…'; $('cStar').textContent = ''; $('card').scrollTop = 0;
}

async function select(o) {
  leaveView();
  S.sel = o; S.mode = 'object'; card(o); $('back').hidden = false; $('q').blur(); $('bSkyHa').hidden = true; $('gasUI').hidden = true;
  $('title').textContent = o.common || o.name; $('sub').textContent = '';
  const end = 2 * Math.atan(Math.tan(o.fov * DEG / 2) / Math.min(1, innerWidth / innerHeight)) / DEG;
  const cut = o.view === 'cut', first = !Object.keys(o.gases || {}).length || (o.start === 'photo' && o.photo !== false) ? 'photo' : 'natural';
  skeleton(true);
  const loaded = Promise.all([gasPicture(o, first), o.view === 'stars' ? fetch(`data/stars/${o.name}.json`).then(ok)
    : o.field ? fetch(`data/depth/${o.file}.json`, { cache: 'no-cache' }).then(ok) : null,
    cut ? gasPicture({ ...o, file: o.file + '_sky' }, first) : null, cut ? texture(`img/${o.file}_cut.png?v=${VERSION}`) : null])
    .then(all => { if (S.sel === o) patch(o, all[0].canvas); return all; });
  loaded.catch(() => {});
  flyTo(o.ra, o.dec, end, 2.4, async () => {
    try {
      let [pic, data, behind, mask] = await loaded;
      await measuredIn;
      if (o.view === 'stars') {                                              // just the named bright stars
        const main = data.stars.filter(s => s[10]);
        if (main.length > 4) data = { meta: { ...data.meta, main: true, median_err: main.map(s => s[4]).sort((a, b) => a - b)[main.length >> 1] }, stars: main };   // bright stars are measured less sharply
      }
      if (S.sel !== o || S.mode !== 'object') return;
      const map = new THREE.CanvasTexture(pic.canvas);
      const cover = k => o.gases[k].cover, full = pic.keys.filter(k => cover(k) >= 0.7);
      G.pic = pic; G.map = map; G.on = new Set(full.length ? full : pic.keys);
      G.palette = first;
      if (first === 'natural') await Promise.all([pic.paint(G.on, first), behind?.paint(G.on, first)]);
      if (S.sel !== o || S.mode !== 'object') return;
      G.behind = behind; G.sky = behind && new THREE.CanvasTexture(behind.canvas);
      const m = o.view !== 'cut' && data?.scale && measured[o.file];       // the Pillars keep their traced columns
      if (m) data = { ...data, n: m.n, z: m.z.map(v => v * data.scale), lit: null, bulge: null, note: null, measured: m };
      enterView(o, build(m ? { ...o, view: 'surface' } : o, map, data, behind && { sky: G.sky, cut: mask }));
      skeleton(false); gasUI();
    } catch (e) { console.error(e); if (S.sel === o) { skeleton(false); $('cNote').textContent = 'The 3D view could not be loaded. Check your connection and select it again.'; } }
  });
}
function home() {
  if (!S.sel) return;
  leaveView(); skeleton(false);
  S.mode = 'sky'; S.sel = null; for (const p of patches.values()) p.want = 0;
  $('card').hidden = true; $('back').hidden = true; $('title').textContent = 'Sky in 3D'; $('sub').textContent = 'Drag to look around. Tap an object to fly to it.';
  $('bSkyHa').hidden = false;
  flyTo(view.ra(), view.dec(), HOME_FOV, 1.4);
}

// ---------------- gases ----------------
const G = { pic: null, map: null, behind: null, sky: null, on: new Set(), palette: 'natural' };
async function repaint() {
  const o = S.sel, { pic, map, behind, sky, palette } = G, on = new Set(G.on);
  gasUI(); $('gasUI').classList.add('busy');
  try {
    const done = await Promise.all([pic.paint(on, palette), behind?.paint(on, palette)]);
    if (S.sel !== o || done[0] === false) return;
    map.needsUpdate = true; if (behind) sky.needsUpdate = true;
    patch(o, pic.canvas);                                  // the close-up on the sky follows
  } catch (e) { console.error(e); $('gasNote').textContent = 'That picture could not be loaded. Check your connection and try again.'; }
  $('gasUI').classList.remove('busy');
}
function skeleton(on) {
  $('cSkel').hidden = !on; $('dSkel').hidden = !on;
  if (on) { $('depth').hidden = false; $('depth').classList.add('waiting'); } else $('depth').classList.remove('waiting');
  if (!on && !V) $('depth').hidden = true;
}
function gasUI() {
  const keys = G.pic.keys, box = $('gases'), mix = hubbleMix(keys);
  $('gasUI').hidden = !keys.length && !S.sel.jwst;
  $('p_natural').hidden = !keys.length; $('p_hubble').hidden = !mix;
  if (mix) $('p_hubble').textContent = `Hubble palette (${mix.name})`;
  box.replaceChildren(...keys.map(k => {
    const picture = G.palette === 'photo' || G.palette === 'jwst';
    const b = document.createElement('button'), on = !picture && G.on.has(k), c = chipColour(k, G.palette, keys);
    b.type = 'button'; b.dataset.gas = k; b.setAttribute('aria-pressed', on); b.style.setProperty('--c', `rgb(${c})`);
    b.append(document.createElement('i'), `${GAS[k].label} ${GAS[k].symbol}`);
    b.onclick = () => { if (picture) { G.palette = 'natural'; G.on = new Set([k]); } else G.on.has(k) ? G.on.delete(k) : G.on.add(k); repaint(); };
    return b;
  }));
  $('p_photo').hidden = S.sel.photo === false; $('p_jwst').hidden = !S.sel.jwst;
  for (const p of ['natural', 'hubble', 'photo', 'jwst']) $('p_' + p).setAttribute('aria-pressed', G.palette === p);
  const source = s => s === 'release' ? 'the colour channels of the release' : s.includes('HST') ? 'Hubble' : s.includes('NSNS') ? 'the Northern Sky Narrowband Survey' : s.includes('SHS') ? 'the SuperCOSMOS Hα Survey' : 'VPHAS+';
  const surveys = [...new Set(keys.map(k => source(S.sel.gases[k].survey)))];
  const partial = keys.filter(k => S.sel.gases[k].cover < 0.9 && S.sel.gases[k].survey !== 'release').map(k => GAS[k].label.toLowerCase());
  $('gasNote').textContent = G.palette === 'jwst' ? `Infrared picture from JWST. ${S.sel.jwstCredit ? S.sel.jwstCredit + '. Where Webb did not look, the usual photo shows through, dimmed.' : ''}`
    : G.palette === 'photo' ? '' : keys.length ? `Filter pictures from ${surveys.join(' and ')}. ${G.palette === 'hubble' ? 'One filter per colour, each brightened on its own.' : 'Gases are mixed at their relative strengths where one survey took them all.'}`
    + (partial.length ? ` Data for ${partial.join(', ')} covers only part of the frame.` : '') : '';
}
for (const p of ['natural', 'hubble', 'photo', 'jwst']) $('p_' + p).onclick = () => { G.palette = p; if (p !== 'photo' && p !== 'jwst' && !G.on.size) G.on = new Set(G.pic.keys); repaint(); };

// ---------------- the 3D view of one object ----------------
const local = new THREE.Scene(), cam = new THREE.PerspectiveCamera(45, 1, 0.1, 4000);
const C = { yaw: 0, pitch: 0, dist: 30, t: 0, lift: 0, fix: 0, wantFix: false, bars: true, big: 1, img: true, flip: 1, sel: -1, touched: false, stretch: 1, tint: false, trueDepth: false };
let V = null;
const NOTE = {
  disc: ['Modelled shape', 'The galaxy is drawn as a thin flat disc, tilted as its outline suggests. The outline cannot say which edge is nearer, so try flipping it. Stars in front of the galaxy get tilted with it.'],
  filled: ['Modelled shape', 'Drawn as a rounded shell of gas, the sort a dying or exploded star throws off: only the near side is drawn. The depth is a model, not a measurement.'],
  cut: ['Estimated shape', 'Columns cut out along a hand-traced outline. Depth from brightness: a lit rim glows brighter the nearer it is to the lighting stars, and the dark sides we see put the columns in front of them. An estimate, not a measurement. The sky behind is raised by its brightness, as an illustration.'],
  surface: ['Estimated shape', 'Depth from brightness: gas nearer the lighting star glows brighter, which gives each point its distance from that star. Except for Orion, the overall scale of the depth is assumed. An estimate, not a measurement.'],
  relief: ['Modelled shape', 'Drawn as one surface with brighter gas raised. Depth here is an illustration worked out from the picture, not a measurement.'],
};
function viewText() {
  const o = S.sel, map3d = V.data?.measured, k = map3d ? 'surface' : o.view, m = V.data?.meta;
  let note, label;
  if (k !== 'stars') {
    [label, note] = NOTE[k];
    if (V.data?.note) { label = 'Modelled shape'; note = V.data.note; }
    if (map3d) { label = 'Gaia central values, errors assumed zero';
      note = `The picture is split into ${map3d.k} × ${map3d.k} tiles. Each tile sits at the distance where the dust dimming of its stars jumps, taking all ${map3d.stars.toLocaleString('en-US')} stars’ values as exact. <b>All measurement errors are assumed to be zero</b>, so much of the relief may be noise. It traces dust, not the glowing gas.`; }
    if (o.field) note += ' Gaia stars are drawn with error lines: blue in front, yellow level with the nebula, red behind, their depth squeezed to fit.';
  } else {
    label = 'Measured by Gaia';
    note = C.wantFix ? `Estimate, not a new measurement: each star is pulled towards the cluster centre by how poor its measurement is, assuming the cluster is as deep as it is wide (${m.depth.toFixed(1)} pc spread).`
      : `Each dot is a member star at its parallax distance, and its orange line is the 1-sigma error (typically ${m.median_err.toFixed(1)} pc, against a cluster about ${m.depth.toFixed(1)} pc in radius).`;
    if (m.main) note = `The ${V.data.stars.length} main stars, out of ${m.n.toLocaleString('en-US')} members. ` + note;
    if (!C.wantFix && m.median_err > 2 * m.depth) note += ' The errors are far larger than the cluster, so the stretched shape is measurement noise.';
  }
  if (k === 'stars' && V.squeeze > 1.2) note += ` <b>Depth is squeezed ${Number(V.squeeze.toPrecision(2))}× to fit the screen.</b>`;
  $('cNote').innerHTML = `<b>${label}.</b> ${note}`;
  const has = { bFix: k === 'stars', bBars: k === 'stars', bBig: k === 'stars', bFlip: k === 'disc', bImg: k !== 'stars', bEarth: true, bDepth: k !== 'stars', bTrue: k !== 'stars' };
  const on = { bFix: C.wantFix, bBars: C.bars, bBig: C.big > 1, bFlip: C.flip < 0, bImg: C.img, bDepth: C.tint, bTrue: C.trueDepth };
  for (const id in has) { $(id).hidden = !has[id]; if (id in on) $(id).setAttribute('aria-pressed', on[id]); }
}
function starText() {
  const s = V.data?.stars[C.sel];
  $('cStar').innerHTML = s ? `<b>${s[10] || 'Gaia ' + s[9]}</b><br>measured ${s[3].toFixed(1)} ± ${s[4].toFixed(2)} pc · corrected ${s[5].toFixed(1)} ± ${s[6].toFixed(2)} pc · brightness G ${s[7].toFixed(1)}` : '';
}
function enterView(o, v) {
  V = v; S.mode = 'view'; local.add(v.group);
  Object.assign(C, { yaw: 0, pitch: 0, t: 0, lift: 0, fix: 0, wantFix: false, bars: true, big: 1, img: true, flip: 1, sel: -1, touched: false, tint: false, trueDepth: false });
  C.dist = HALF / (Math.tan(22.5 * DEG) * Math.min(1, innerWidth / innerHeight));      // same framing as the last sky view
  C.home = C.dist;
  $('viewUI').hidden = false;
  $('sub').textContent = 'Drag to turn. Scroll or pinch to zoom.' + (o.view === 'stars' ? ' Tap a star.' : '');
  analyse(o, v); viewText();
}
// ---------------- depth analysis ----------------
const pcPerUnit = o => o.dist * o.fov * DEG / (2 * HALF);
function analyse(o, v) {
  const stars = o.view === 'stars', unit = stars ? 1 : pcPerUnit(o);
  const a = summarise(stars ? v.data.stars.map(s => [o.dist - s[3], 1]) : v.samples().map(([z, w]) => [z * unit, w]));
  V.analysis = a; $('depth').hidden = !a;
  if (!a) return;
  // shallow shapes are stretched until they can be seen; the factor is always shown
  // measured maps can be far deeper than wide: those are squeezed to fit, by a factor that is shown too
  V.exaggerate = stars ? 1 : Math.max(v.data?.measured ? 0 : 1, Math.min(4, 0.6 * HALF / Math.max(a.thick / unit, 1e-3)));
  if (v.data?.measured) C.stretch = V.exaggerate;
  if (!stars) { V.zn = a.near / unit; V.zf = a.far / unit; V.mid = ['disc', 'cloud'].includes(o.view) ? 0 : (a.near + a.far) / 2 / unit; }
  const kind = stars ? 'Measured by Gaia. Measurement errors add to the spread.' : v.data?.measured
    ? 'From Gaia central values. All measurement errors assumed zero.' : (o.view === 'surface' && !v.data.note) || o.view === 'cut'
    ? 'Estimated from brightness and stars. Not a measurement.' : 'From a shape model, for illustration only. Not a measurement.';
  const count = c => v.data?.stars?.filter(s => s[5] === c).length;
  const span = i => { const q = v.data.stars.map(s => s[i]); return Math.max(...q) - Math.min(...q); };
  const width = stars ? o.dist * Math.max(span(0), span(1)) : o.dist * o.fov * DEG;
  const rows = [['Near side', `${lyShort(a.front)} closer`], ['Far side', `${lyShort(a.back)} farther`], [stars ? 'Depth' : v.data?.measured ? 'Dust depth' : 'Gas depth', lyShort(a.thick)],
    ['Width', lyShort(width)], ['Depth ÷ width', (a.thick / width).toFixed(2)]];
  if (o.field && v.data?.stars) rows.push(['Stars front / level / behind', `${count(-1)} / ${count(0)} / ${count(1)}`]);
  $('dKind').textContent = kind;
  $('dRows').replaceChildren(...rows.flatMap(([k, val]) => { const t = document.createElement('dt'), d = document.createElement('dd'); t.textContent = k; d.textContent = val; return [t, d]; }));
  drawChart($('dChart'), a);
  $('cDist').innerHTML = `<b>${lyShort(a.thick)}</b> deep: the near side is ${lyShort(a.front)} closer than the middle, the far side ${lyShort(a.back)} farther.<br><span class="dim">Middle is ${lyText(v.data?.measured?.dist ?? o.dist)} from us.${v.data?.measured ? ' Errors assumed zero.' : ''}</span>`;
}
function leaveView() {
  if (!V) return;
  local.remove(V.group); V.dispose(); V = null; $('starNames').replaceChildren(); $('viewUI').hidden = true; $('depth').hidden = true; if (S.mode === 'view') S.mode = 'object';
}
const corner = new THREE.Vector3();
function nameStars() {
  const box = $('starNames'), P = V.points.geometry.attributes.position.array, taken = [];
  if (!box.children.length) box.append(...V.data.stars.map(s => { const t = document.createElement('span'); t.textContent = s[10]; return t; }));
  cam.updateMatrixWorld();
  V.data.stars.forEach((s, i) => {
    corner.fromArray(P, i * 3).project(cam);
    const x = (corner.x + 1) / 2 * innerWidth + 10; let y = (1 - corner.y) / 2 * innerHeight - 8;
    while (taken.some(([a, b]) => Math.abs(a - x) < 60 && Math.abs(b - y) < 14)) y += 14;   // Atlas and Pleione sit almost on top of each other
    taken.push([x, y]); box.children[i].style.transform = `translate(${x}px, ${y}px)`;
  });
}
function stepView(dt) {
  C.t += REDUCED ? 10 : dt;
  const k = x => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
  C.lift = k((C.t - 0.2) / 1.6);
  // turned on opening, then rocked gently: the movement is what shows the depth
  if (!C.touched) { const t = k((C.t - 0.2) / 2.8), rock = REDUCED ? 0 : 0.22 * Math.sin(Math.max(0, C.t - 3) * 0.7); C.yaw = (0.7 * t + rock) * (V.turn || 1); C.pitch = 0.2 * t; }
  const want = C.trueDepth ? 1 : V.exaggerate || 1;
  C.stretch += (want - C.stretch) * (1 - Math.exp(-dt * 5));
  V.tint?.(C.tint, V.zn, V.zf);
  V.group.rotation.z = (S.sel.roll || 0) * DEG * k((C.t - 0.2) / 1.6);   // turn to the published way up
  C.fix += ((C.wantFix ? 1 : 0) - C.fix) * (1 - Math.exp(-dt * 4));
  V.apply(C);
  if (V.data?.meta?.main) nameStars();
  if (V.analysis) {
    scaleBar($('dBar').firstElementChild, $('dBar').lastElementChild, innerHeight * cam.zoom / (2 * Math.tan(22.5 * DEG) * C.dist) / pcPerUnit(S.sel) * (S.sel.view === 'stars' ? pcPerUnit(S.sel) * V.unitsPerPc : 1));
    $('dStretch').textContent = S.sel.view === 'stars' ? (V.squeeze > 1.2 ? `Depth drawn squeezed ${Number(V.squeeze.toPrecision(2))}×.` : 'Depth drawn to scale.')
      : want > 1.05 ? `Depth drawn stretched ${Number(want.toPrecision(2))}× so it can be seen.`
      : want < 0.95 ? `Depth drawn squeezed ${Number((1 / want).toPrecision(2))}× to fit the screen.` : 'Depth drawn to true scale.';
  }
  // the object sits in the middle of the screen, shrunk a little if the side panels would cover much of it
  const box = $('card').getBoundingClientRect(), stacked = innerWidth < 560, ease = k((C.t - 0.2) / 1.6);
  const side = Math.max(box.right, $('depth').hidden || innerWidth < 760 ? 0 : innerWidth - $('depth').getBoundingClientRect().left);
  const fit = stacked ? 1 : Math.max(1, Math.min(1.6, Math.min(innerWidth, innerHeight) / (1.15 * Math.max(1, innerWidth - 2 * side))));
  cam.zoom = (1 + (1 / fit - 1) * ease) * (1 + ((V.zoom || 1) - 1) * ease);
  cam.setViewOffset(innerWidth, innerHeight, 0, stacked ? (innerHeight - box.top) / 2 * ease : 0, innerWidth, innerHeight);
  // turn about the middle of the gas, not the flat sheet it started as, or it swings off to one side
  const mid = (V.mid || 0) * C.lift * C.stretch;
  cam.position.set(C.dist * Math.sin(C.yaw) * Math.cos(C.pitch), C.dist * Math.sin(C.pitch), mid + C.dist * Math.cos(C.yaw) * Math.cos(C.pitch));
  cam.lookAt(0, 0, mid);
  if (!['stars', 'disc', 'cloud'].includes(S.sel.view)) {                  // perspective enlarges the near edge: re-centre on what is seen
    cam.updateMatrixWorld();
    const seen = [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([x, y]) => corner.set(x * HALF, y * HALF, mid).applyEuler(V.group.rotation).project(cam).clone());
    const centre = a => (Math.min(...a) + Math.max(...a)) / 2;
    cam.setViewOffset(innerWidth, innerHeight, centre(seen.map(q => q.x)) * innerWidth / 2 * ease, cam.view.offsetY - centre(seen.map(q => q.y)) * innerHeight / 2 * ease, innerWidth, innerHeight);
  }
}
$('bFix').onclick = () => { C.wantFix = !C.wantFix; viewText(); };
$('bBars').onclick = () => { C.bars = !C.bars; viewText(); };
$('bBig').onclick = () => { C.big = C.big > 1 ? 1 : 5; C.bars = true; viewText(); };
$('bFlip').onclick = () => { C.flip = -C.flip; viewText(); };
$('bImg').onclick = () => { C.img = !C.img; viewText(); };
$('bDepth').onclick = () => { C.tint = !C.tint; viewText(); };
$('bTrue').onclick = () => { C.trueDepth = !C.trueDepth; viewText(); };
$('bEarth').onclick = () => { C.touched = true; C.yaw = 0; C.pitch = 0; };

// ---------------- input ----------------
const cv = $('gl'), pointers = new Map(); let moved = 0, pinch = 0;
const zoom = f => { if (S.mode === 'view') C.dist = Math.max(3, Math.min(Math.max(250, 3 * C.home), C.dist * f)); else if (S.mode === 'sky') { S.fly = null; S.fov = Math.max(0.3, Math.min(100, S.fov * f)); } };
function drag(dx, dy) {
  if (S.mode === 'view') { C.touched = true; C.yaw -= dx * 0.006; C.pitch = Math.max(-1.45, Math.min(1.45, C.pitch + dy * 0.006)); return; }
  if (S.mode !== 'sky') return;
  const k = S.fov * DEG / innerHeight; S.fly = null; S.yaw += dx * k / Math.max(0.2, Math.cos(S.pitch)); S.pitch = Math.max(-1.55, Math.min(1.55, S.pitch + dy * k));
}
cv.addEventListener('pointerdown', e => { cv.setPointerCapture(e.pointerId); pointers.set(e.pointerId, [e.clientX, e.clientY]); if (pointers.size === 1) moved = 0; else moved = 99; pinch = 0; });
cv.addEventListener('pointermove', e => {
  const p = pointers.get(e.pointerId); if (!p) return;
  const dx = e.clientX - p[0], dy = e.clientY - p[1]; pointers.set(e.pointerId, [e.clientX, e.clientY]); moved += Math.abs(dx) + Math.abs(dy);
  if (pointers.size === 1) { if (moved > 4) drag(dx, dy); }
  else { const [a, b] = [...pointers.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch && d) zoom(pinch / d); pinch = d; }
});
const up = e => { if (!pointers.delete(e.pointerId)) return; pinch = 0; if (e.type === 'pointerup' && !pointers.size && moved < 8) pickStar(e.clientX, e.clientY); };
cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
cv.addEventListener('wheel', e => { e.preventDefault(); zoom(Math.exp(e.deltaY * 0.0012)); }, { passive: false });
addEventListener('keydown', e => {
  if (e.key === 'Escape') return home();
  if (e.target === $('q')) return;
  const a = { ArrowLeft: [40, 0], ArrowRight: [-40, 0], ArrowUp: [0, 40], ArrowDown: [0, -40] }[e.key];
  if (a) { e.preventDefault(); drag(...a); } else if (e.key === '+' || e.key === '=') zoom(0.85); else if (e.key === '-') zoom(1.18);
});
function pickStar(x, y) {
  if (S.mode !== 'view' || !V.points) return;
  const P = V.points.geometry.attributes.position.array, v = new THREE.Vector3(); let best = -1, bd = 18 * 18;
  V.data.stars.forEach((s, i) => { v.fromArray(P, i * 3).project(cam); const d = ((v.x + 1) / 2 * innerWidth - x) ** 2 + ((1 - v.y) / 2 * innerHeight - y) ** 2; if (d < bd) { bd = d; best = i; } });
  C.sel = best; C.touched = true; starText();
}
$('back').onclick = home;
$('bSkyHa').onclick = async () => {
  const u = skyMat.uniforms;
  if (!u.ha.value) { const t = await texture('img/sky_ha.jpg'); t.minFilter = THREE.LinearFilter; t.generateMipmaps = false; u.ha.value = t; }
  u.mixHa.value = u.mixHa.value ? 0 : 1; $('bSkyHa').setAttribute('aria-pressed', !!u.mixHa.value);
};
const plain = t => t.toLowerCase().replace(/[\s·'’]+/g, '');
function find(q) {
  const n = plain(q); if (!n) return;
  const names = o => [o.name, o.common, o.name + o.common].map(plain);
  const start = o => plain(o.common || o.name).startsWith(n);
  return objects.find(o => names(o).includes(n)) || objects.find(start) || (n.length > 3 ? objects.find(o => names(o).some(x => x.includes(n))) : undefined);
}
$('find').onsubmit = e => { e.preventDefault(); const o = find($('q').value); if (o) { select(o); $('q').value = ''; $('q').setCustomValidity(''); } else { $('q').setCustomValidity('Nothing by that name here.'); $('q').reportValidity(); } };
$('q').addEventListener('input', e => { $('q').setCustomValidity(''); if (e.inputType === 'insertReplacementText' || !e.inputType) $('find').requestSubmit(); });

// ---------------- markers ----------------
const tmp = new THREE.Vector3();
function placeMarks() {
  const show = S.mode === 'sky', taken = [];
  for (const o of objects) {
    tmp.copy(o.v).multiplyScalar(90); tmp.applyMatrix4(skyCam.matrixWorldInverse);
    let on = show && tmp.z < 0;
    if (on) { tmp.applyMatrix4(skyCam.projectionMatrix); on = Math.abs(tmp.x) < 1.05 && Math.abs(tmp.y) < 1.05; }
    o.el.hidden = !on; if (!on) continue;
    const x = (tmp.x + 1) / 2 * innerWidth, y = (1 - tmp.y) / 2 * innerHeight;
    o.el.style.transform = `translate(${x - 12}px, ${y}px) translateY(-50%)`;
    const label = (o.common || !/^M\d/.test(o.name) || S.fov < 25) && !taken.some(([a, b]) => Math.abs(a - x) < 110 && Math.abs(b - y) < 15);
    if (label) taken.push([x, y]); o.el.classList.toggle('label', !!label);
  }
}

// ---------------- frame ----------------
let last = performance.now();
function resize() {
  renderer.setSize(innerWidth, innerHeight, false);
  skyCam.aspect = cam.aspect = innerWidth / innerHeight; skyCam.updateProjectionMatrix(); cam.updateProjectionMatrix();
}
addEventListener('resize', resize);
function frame(now) {
  const dt = Math.min((now - last) / 1000, 0.05); last = now;
  if (S.mode === 'view') { stepView(dt); renderer.render(local, cam); }
  else {
    stepFly(dt);
    for (const p of patches.values()) if (p.mesh.visible) { const u = p.mesh.material.uniforms.a; u.value += (p.want - u.value) * (1 - Math.exp(-dt * 2.5)); }
    skyCam.fov = S.fov; skyCam.updateProjectionMatrix(); skyCam.lookAt(dirOf(view.ra(), view.dec())); skyCam.updateMatrixWorld();
    renderer.render(sky, skyCam);
  }
  placeMarks();
}

const ok = r => { if (!r.ok) throw new Error(`${r.url}: ${r.status}`); return r.json(); };
(async () => {
  try {
    loading(45, 'Loading the object list and the sky…');
    resize();
    const small = renderer.capabilities.maxTextureSize < 8192 || Math.min(screen.width, screen.height) < 700;
    const skyFrom = async src => { const t = await texture(`${src}?v=${VERSION}`); t.minFilter = THREE.LinearFilter; t.generateMipmaps = false; return t; };
    measuredIn = fetch('data/measured.json', { cache: 'no-cache' }).then(ok).then(m => { measured = m; }).catch(() => {});
    // a small preview of the sky first, then sharper ones as they arrive
    [objects, skyMat.uniforms.map.value] = await Promise.all([fetch('data/objects.json').then(ok), skyFrom('img/sky_1k.jpg')]);
    loading(100, 'Ready');
    (async () => { for (const src of small ? ['img/sky_4k.jpg'] : ['img/sky_4k.jpg', 'img/sky.jpg']) { const t = await skyFrom(src); skyMat.uniforms.map.value.dispose(); skyMat.uniforms.map.value = t; } })().catch(e => console.warn(e));
    for (const o of objects) {
      o.v = dirOf(o.ra, o.dec);
      o.el = document.createElement('button'); o.el.type = 'button'; o.el.className = 'mark'; o.el.style.setProperty('--c', KIND[o.kind][1]);
      o.el.innerHTML = `<i></i><span>${o.common || o.name}</span>`; o.el.setAttribute('aria-label', `${o.name} ${o.common}`); o.el.onclick = () => select(o);
      $('marks').append(o.el);
      $('names').append(new Option(o.common && o.common !== o.name ? `${o.name} · ${o.common}` : o.name));
    }
    $('msg').hidden = true; renderer.setAnimationLoop(frame);
    window.__app = { S, C, G, select, home, find, objects, renderer, ready: true };
  } catch (err) { console.error(err); loadFailed(err.message); }
})();

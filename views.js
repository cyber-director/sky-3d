// 3D views of one object. Scene frame: x to the right as seen from Earth (west), y north, z towards Earth.
// The object's picture is 2 * HALF units wide, so every view starts out looking exactly like the sky.
import * as THREE from 'three';

export const HALF = 10;
const DEG = Math.PI / 180;

// Additive shader for anything painted with the picture: black sky disappears by itself.
function pictureMaterial(map, { opacity = 1, points = 0, solid = null } = {}) {   // solid: { cut } covers what is behind it
  return new THREE.ShaderMaterial({ transparent: true, depthWrite: !!solid, depthTest: !!solid, blending: solid ? THREE.NormalBlending : THREE.AdditiveBlending, side: THREE.DoubleSide,
    defines: solid ? (solid.cut ? { SOLID: 1, CUT: 1 } : { SOLID: 1 }) : {},
    uniforms: { tint: { value: 0 }, zn: { value: 1 }, zf: { value: -1 }, cut: { value: solid?.cut ?? null }, map: { value: map }, lift: { value: 0 }, flip: { value: 1 }, persp: { value: 0 }, gain: { value: opacity }, px: { value: points } },
    vertexShader: `attribute float depth; attribute float mask; uniform float lift, flip, persp, px; varying vec2 u; varying float m, d;
      void main(){ u = uv; m = mask; d = depth; float z = depth * lift * flip; vec4 mv = modelViewMatrix * vec4(position.xy * (1.0 - z * persp), position.z + z, 1.0);
        gl_Position = projectionMatrix * mv; gl_PointSize = px * 40.0 / -mv.z; }`,
    fragmentShader: `uniform sampler2D map, cut; uniform float gain, px, tint, zn, zf; varying vec2 u; varying float m, d;
      void main(){ float a = m * gain; if (px > 0.0) { float r = length(gl_PointCoord - 0.5); if (r > 0.5) discard; a *= smoothstep(0.5, 0.1, r); }
        vec3 c = texture2D(map, u).rgb;
        #ifdef CUT
          if (texture2D(cut, u).r < 0.12) discard;
        #endif
        #ifdef SOLID
          a *= smoothstep(0.0, 0.04, max(c.r, max(c.g, c.b)));   // the empty corners of a turned picture
          if (a < 0.01) discard;
        #endif
        if (tint > 0.0) {                                   // depth colours: blue far, red near
          float t = clamp((d - zf) / max(zn - zf, 1e-4), 0.0, 1.0) * 3.0;
          vec3 k = t < 1.0 ? mix(vec3(0.2, 0.35, 1.0), vec3(0.16, 0.86, 0.7), t) : t < 2.0 ? mix(vec3(0.16, 0.86, 0.7), vec3(0.98, 0.86, 0.24), t - 1.0) : mix(vec3(0.98, 0.86, 0.24), vec3(1.0, 0.27, 0.2), t - 2.0);
          c = mix(c, k * (0.15 + 1.2 * dot(c, vec3(0.3, 0.6, 0.1))), tint);
        }
        ${solid ? 'if (!gl_FrontFacing) c *= 0.25;               // from behind it would read as a mirror image: leave a shadow' : ''}
        gl_FragColor = vec4(c, a); }` });
}
const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

// a grid over the picture with a depth and a mask worked out for every vertex
function sheet(n, map, fn, opts) {
  const g = new THREE.PlaneGeometry(2 * HALF, 2 * HALF, n, n), p = g.attributes.position;
  const depth = new Float32Array(p.count), mask = new Float32Array(p.count);
  for (let i = 0; i < p.count; i++) [depth[i], mask[i]] = fn(p.getX(i), p.getY(i));
  g.setAttribute('depth', new THREE.BufferAttribute(depth, 1)); g.setAttribute('mask', new THREE.BufferAttribute(mask, 1));
  const m = new THREE.Mesh(g, pictureMaterial(map, opts)); m.frustumCulled = false; return m;
}
const edge = (x, y) => smooth(0, 0.25 * HALF, HALF - Math.max(Math.abs(x), Math.abs(y)));

// picture brightness on an n x n grid, smoothed; used by the modelled views
function brightness(image, n) {
  const c = document.createElement('canvas'); c.width = c.height = n;
  const x = c.getContext('2d', { willReadFrequently: true }); x.filter = 'blur(6px)'; x.drawImage(image, 0, 0, n, n);
  const d = x.getImageData(0, 0, n, n).data, out = new Float32Array(n * n);
  for (let i = 0; i < n * n; i++) out[i] = (0.3 * d[4 * i] + 0.6 * d[4 * i + 1] + 0.1 * d[4 * i + 2]) / 255;
  return { n, at: (px, py) => out[Math.round((HALF - py) / (2 * HALF) * (n - 1)) * n + Math.round((px + HALF) / (2 * HALF) * (n - 1))] };
}
// radius of the object in scene units, from its catalogue size (arcmin) and the width of the picture (degrees)
const radiusOf = o => o.size ? Math.max(1.5, Math.min(0.9 * HALF, HALF * (o.size / 60) / o.fov)) : HALF / 1.8;

// ---------------- galaxies ----------------
// A thin tilted disc: every point of the picture is pushed along the line of sight until it lies in the disc.
function disc(o, map) {
  const q = Math.min(1, o.minor / o.size), q0 = 0.2;
  const inc = Math.min(80 * DEG, Math.acos(Math.sqrt(Math.max(q * q - q0 * q0, 0) / (1 - q0 * q0))));
  const pa = (o.pa || 0) * DEG, A = radiusOf(o), major = [-Math.sin(pa), Math.cos(pa)], minor = [Math.cos(pa), Math.sin(pa)];
  const mesh = sheet(220, map, (x, y) => {
    const u = x * major[0] + y * major[1], v = x * minor[0] + y * minor[1];
    const rho = Math.hypot(u, v / Math.max(Math.cos(inc), 0.17)) / A;
    return [v * Math.tan(inc) * (1 - smooth(1.3, 1.8, rho)), (1 - smooth(1.05, 1.5, rho)) * edge(x, y)];
  });
  const t = Math.tan(inc), open = yaw => Math.abs(-t * Math.cos(pa) * Math.sin(yaw) * 0.98 - t * Math.sin(pa) * 0.2 + Math.cos(yaw) * 0.98);
  return { meshes: [mesh], turn: open(0.8) >= open(-0.8) ? 1 : -1 };
}
// ---------------- nebulae ----------------
// Planetary nebulae and supernova remnants.
// how far the glow reaches: the outermost ring whose average brightness stands clearly above the sky
function glowRadius(map) {
  const B = brightness(map.image, 200), ring = r => { let s = 0; for (let k = 0; k < 48; k++) s += B.at(r * Math.cos(k * Math.PI / 24), r * Math.sin(k * Math.PI / 24)); return s / 48; };
  const sky = ring(0.95 * HALF); let core = 0, R = 2;
  for (let r = 0; r < 0.6 * HALF; r += 0.2) core = Math.max(core, ring(r));
  for (let r = 0.4; r < 0.8 * HALF; r += 0.2) if (ring(r) > sky + 0.25 * (core - sky)) R = r;
  return R;
}
// A rounded shell: the picture curved towards us. Only the near side: a second copy behind would show as a mirror image.
function filled(o, map) {
  const A = Math.min(1.15 * glowRadius(map), 0.85 * HALF), B = brightness(map.image, 200);
  const mesh = sheet(200, map, (x, y) => [0.4 * A * Math.max(0, 1 - (x * x + y * y) / (1.44 * A * A)) ** 2 * (0.7 + 0.6 * B.at(x, y)) + 0.12 * HALF * B.at(x, y) * edge(x, y), edge(x, y)], { solid: {} });
  return { meshes: [mesh], overlay: true };
}
// Bright star-forming nebulae: one gently raised surface, brighter gas nearer. No overall bowl: from the side it reads as a dome.
function relief(o, map) {
  const A = Math.max(4, radiusOf(o) * 1.2), B = brightness(map.image, 200);
  const mesh = sheet(240, map, (x, y) => [0.22 * A * (B.at(x, y) - 0.35), edge(x, y)], { solid: {} });   // solid: see-through folds glare
  return { meshes: [mesh], overlay: true };
}
// Dust columns: cut out of the picture and set in front of the sky, which has them painted over.
function cutout(o, map, { sky, cut }, f) {
  const n = 320, c = document.createElement('canvas'); c.width = c.height = n;
  const x = c.getContext('2d', { willReadFrequently: true }); x.filter = 'blur(2px)'; x.drawImage(cut.image, 0, 0, n, n);
  const d = x.getImageData(0, 0, n, n).data;
  const height = (px, py) => d[4 * (Math.round((HALF - py) / (2 * HALF) * (n - 1)) * n + Math.round((px + HALF) / (2 * HALF) * (n - 1)))] / 255;
  // the sky behind the columns, raised by its own brightness: an illustration
  const glow = brightness(sky.image, 200), far = Math.min(...f.z) - 0.18 * HALF;
  const behind = sheet(200, sky, (px, py) => [far + 0.22 * HALF * glow.at(px, py) * edge(px, py), 1], { solid: {} });
  behind.userData.backdrop = true;
  const grid = (a, px, py) => a[Math.round((HALF - py) / (2 * HALF) * (f.n - 1)) * f.n + Math.round((px + HALF) / (2 * HALF) * (f.n - 1))];
  // a front and a back, meeting at the outline, so each column has some body
  const [columns, rear] = [1, -1].map(side => sheet(n, map, (px, py) => [grid(f.z, px, py) + side * grid(f.bulge, px, py), 1], { solid: { cut } }));
  columns.renderOrder = 1;
  const field = fieldStars(f);
  return { meshes: [behind, rear, columns, ...field.meshes], overlay: true,
    update(c) {
      for (const m of [behind, rear, columns]) { const u = m.material.uniforms; u.lift.value = c.lift * c.stretch; u.flip.value = 1; u.persp.value = 1 / c.home; u.gain.value = c.img ? c.lift : 1; m.visible = u.gain.value > 0.001; }
      field.update(c);
    } };
}

// ---------------- depth estimated from brightness and stars (tools/depth.py) ----------------
// A star's depth can be hundreds of times the nebula's, so it is squeezed logarithmically. Order and side stay true.
const squeeze = pc => Math.sign(pc) * 1.2 * HALF * Math.asinh(Math.abs(pc)) / Math.asinh(300);
function surface(o, map, f) {
  const n = f.n, at = (px, py) => f.z[Math.round((HALF - py) / (2 * HALF) * (n - 1)) * n + Math.round((px + HALF) / (2 * HALF) * (n - 1))];
  const mesh = sheet(n - 1, map, (x, y) => [at(x, y), edge(x, y)], { solid: {} });     // a cloud face: hides what is behind it
  const field = fieldStars(f);
  mesh.frustumCulled = false;
  return { meshes: [mesh, ...field.meshes], overlay: true,
    update(c) {
      const u = mesh.material.uniforms; u.lift.value = c.lift * c.stretch; u.flip.value = 1; u.persp.value = 1 / c.home; u.gain.value = c.img ? c.lift : 1;
      field.update(c);
    } };
}
// Gaia stars of the field with their distance errors, placed by how far in front of or behind the nebula they are
function fieldStars(f) {
  const pos = [], col = [], size = [], line = [], lineCol = [];
  const put = (x, y, z) => [x * f.scale, y * f.scale, z];
  for (const [x, y, d, lo, hi, cls, g, bp] of f.stars) {
    const c = starColour(bp).toArray(), tint = cls < 0 ? [0.55, 0.8, 1] : cls > 0 ? [1, 0.55, 0.35] : [1, 0.85, 0.55];
    pos.push(...put(x, y, squeeze(f.dist - d))); col.push(...c); size.push(Math.max(2, 10 - 0.55 * (g - 6)));
    line.push(...put(x, y, squeeze(f.dist - lo)), ...put(x, y, squeeze(f.dist - hi))); lineCol.push(...tint, ...tint);
  }
  if (f.lit) { pos.push(f.lit[0], f.lit[1], 0); col.push(0.7, 0.85, 1); size.push(16); }          // the star that lights the cloud
  const attr = (a, k) => new THREE.Float32BufferAttribute(a, k);
  const pg = new THREE.BufferGeometry().setAttribute('position', attr([...pos], 3)).setAttribute('size', attr(size, 1)).setAttribute('col', attr(col, 3));
  const points = new THREE.Points(pg, dot('size', `varying vec3 c; void main(){ float r = length(gl_PointCoord - 0.5); if (r > 0.5) discard; gl_FragColor = vec4(c, smoothstep(0.5, 0.2, r)); }`));
  const lg = new THREE.BufferGeometry().setAttribute('position', attr([...line], 3)).setAttribute('color', attr(lineCol, 3));
  const bars = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.13, depthWrite: false, depthTest: false }));
  // like the gas, stars are shrunk or spread with depth so that from Earth they sit where the sky shows them
  const lineUp = (geo, flat, lift, persp) => { const P = geo.attributes.position; for (let i = 0; i < P.count; i++) { const z = flat[3 * i + 2] * lift, k = 1 - z * persp; P.setXYZ(i, flat[3 * i] * k, flat[3 * i + 1] * k, z); } P.needsUpdate = true; };
  points.frustumCulled = bars.frustumCulled = false;
  return { meshes: [bars, points], update(c) {
    lineUp(pg, pos, c.lift, 1 / c.home); lineUp(lg, line, c.lift, 1 / c.home);
    points.visible = bars.visible = c.lift > 0.02;
  } };
}

// ---------------- star clusters ----------------
const starColour = bp => { const t = Math.max(0, Math.min(1, (bp ?? 1.2) / 2.6)); return new THREE.Color('#9fc4ff').lerp(new THREE.Color('#fff4e0'), Math.min(1, t * 2)).lerp(new THREE.Color('#ff9d5c'), Math.max(0, t * 2 - 1)); };
const dot = (size, frag) => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, depthTest: false, uniforms: { px: { value: Math.min(devicePixelRatio, 2) } },
  vertexShader: `attribute float size; attribute vec3 col; uniform float px; varying vec3 c;
    void main(){ c = col; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); gl_PointSize = ${size} * px; }`, fragmentShader: frag });
const buffer = (n, k) => new THREE.BufferAttribute(new Float32Array(n * k), k);

function stars(o, data) {
  const { meta, stars: list } = data, n = list.length, D = meta.D, tanHalf = Math.tan(meta.fov * DEG / 2);
  const k = HALF / (D * tanHalf);                         // scene units per parsec, across the sky
  // how deep the bulk of the stars and their error lines reach; squeezed if that does not fit the screen
  const reach = list.map(s => Math.abs(s[3] - D) + s[4]).sort((a, b) => a - b)[Math.floor(0.9 * (n - 1))] * k;
  const zoom = meta.main ? 3.5 : 1, room = 14 / zoom;
  const kz = reach > room ? k * room / reach : k;
  const g = new THREE.BufferGeometry(), size = buffer(n, 1), col = buffer(n, 3);
  list.forEach((s, i) => { size.array[i] = Math.max(3, 15 - 0.85 * (s[7] - (meta.n > 300 ? 3 : 6))); starColour(s[8]).toArray(col.array, i * 3); });
  g.setAttribute('position', buffer(n, 3)); g.setAttribute('size', size); g.setAttribute('col', col);
  const points = new THREE.Points(g, dot('size', `varying vec3 c; void main(){ float r = length(gl_PointCoord - 0.5); if (r > 0.5) discard; gl_FragColor = vec4(c, smoothstep(0.5, 0.2, r)); }`));
  const lg = new THREE.BufferGeometry().setAttribute('position', buffer(n * 2, 3));
  const bars = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ color: '#ffb46b', transparent: true, opacity: meta.median_err > 2 * meta.depth ? 0.14 : n > 400 ? 0.3 : 0.55, depthWrite: false, depthTest: false }));
  const mark = new THREE.Points(new THREE.BufferGeometry().setAttribute('position', buffer(1, 3)),
    dot('24.0', `void main(){ float r = length(gl_PointCoord - 0.5); if (r > 0.48 || r < 0.38) discard; gl_FragColor = vec4(1.0); }`));
  mark.visible = false;
  // a star at distance d: at lift 0 it sits on the flat picture, at lift 1 at its own distance
  const at = (s, d, lift) => { const flat = D / s[2], w = flat + (d - flat) * lift; return [s[0] * w * k, s[1] * w * k, (D - s[2] * d) * kz * lift]; };
  function update(c) {
    const P = g.attributes.position.array, L = lg.attributes.position.array;
    list.forEach((s, i) => {
      const d = s[3] + (s[5] - s[3]) * c.fix, e = (s[4] + (s[6] - s[4]) * c.fix) * c.big;
      P.set(at(s, d, c.lift), i * 3);
      L.set(at(s, d - e, c.lift), i * 6); L.set(at(s, d + e, c.lift), i * 6 + 3);
    });
    g.attributes.position.needsUpdate = lg.attributes.position.needsUpdate = true;
    bars.visible = c.bars && c.lift > 0.02;
    mark.visible = c.sel >= 0;
    if (mark.visible) { mark.geometry.attributes.position.array.set(P.subarray(c.sel * 3, c.sel * 3 + 3)); mark.geometry.attributes.position.needsUpdate = true; }
  }
  const meshes = [bars, points, mark];
  meshes.forEach(m => { m.frustumCulled = false; });
  return { meshes, update, points, squeeze: k / kz, unitsPerPc: k, zoom };
}

// builds the view; every view has meshes in a group, an update(controls) and a dispose()
export function build(o, map, data, layers) {
  const made = o.view === 'surface' ? surface(o, map, data) : o.view === 'cut' ? cutout(o, map, layers, data) : o.view === 'stars' ? stars(o, data) : o.view === 'disc' ? disc(o, map)
    : o.view === 'filled' ? filled(o, map) : relief(o, map);
  const back = sheet(40, map, (x, y) => [0, edge(x, y)]), group = new THREE.Group();     // the flat picture, as seen from Earth
  back.renderOrder = -1; group.add(back, ...made.meshes);
  // views without their own star drawing still get the field's Gaia stars
  const extra = o.field && data && !['surface', 'cut', 'stars'].includes(o.view) ? fieldStars(data) : null;
  if (extra) group.add(...extra.meshes);
  // how deep the gas is, pixel by pixel: [depth in scene units towards us, how bright that pixel is]
  function samples() {
    const B = brightness(map.image, 200), out = [];
    for (const m of made.meshes) {
      const g = m.geometry, d = g.getAttribute?.('depth'), w = g.getAttribute?.('mask'), p = g.getAttribute?.('position');
      if (!d || m.userData.backdrop) continue;
      const step = Math.max(1, Math.floor(d.count / 12000)), cutMap = m.material.uniforms.cut?.value;
      let inside = null;
      if (cutMap) { const c = document.createElement('canvas'); c.width = c.height = 200; const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(cutMap.image, 0, 0, 200, 200); const px = x.getImageData(0, 0, 200, 200).data;
        inside = (a, b) => px[4 * (Math.round((HALF - b) / (2 * HALF) * 199) * 200 + Math.round((a + HALF) / (2 * HALF) * 199))] > 40; }
      for (let i = 0; i < d.count; i += step) {
        const x = p.getX(i), y = p.getY(i);
        if (Math.max(Math.abs(x), Math.abs(y)) > HALF || (inside && !inside(x, y))) continue;
        const weight = w.getX(i) * B.at(x, y);
        if (weight > 0.04) out.push([d.getX(i), weight]);
      }
    }
    return out;
  }
  const tint = (on, near, far) => group.traverse(x => { const u = x.material?.uniforms; if (u?.tint && x !== back) { u.tint.value = on ? 1 : 0; u.zn.value = near; u.zf.value = far; } });
  return Object.assign(made, { group, data, samples, tint,
    apply(c) {
      extra?.update(c);
      back.material.uniforms.gain.value = c.img ? 1 - c.lift : 0;
      if (made.update) made.update(c);
      else for (const m of made.meshes) {                 // the model fades in as the flat picture fades out
        const u = m.material.uniforms; m.userData.gain ??= u.gain.value;
        u.lift.value = c.lift * c.stretch; u.flip.value = c.flip; u.persp.value = made.overlay ? 1 / c.home : 0; u.gain.value = m.userData.gain * (c.img ? c.lift : 1); m.visible = u.gain.value > 0.001;
      }
    },
    dispose() { group.traverse(x => { x.geometry?.dispose(); x.material?.dispose(); }); map.dispose(); layers?.sky.dispose(); layers?.cut.dispose(); } });
}

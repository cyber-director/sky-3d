// Pictures taken through single-gas filters, coloured and added together on a canvas.
export const GAS = {
  ha: { label: 'Hydrogen', symbol: 'Hα', natural: [255, 75, 85] },
  nii: { label: 'Nitrogen', symbol: 'N II', natural: [255, 95, 60] },
  oiii: { label: 'Oxygen', symbol: 'O III', natural: [40, 230, 200] },
  sii: { label: 'Sulphur', symbol: 'S II', natural: [215, 30, 55] },
};
// The Hubble palette needs hydrogen and oxygen at least. With sulphur it is SHO (sulphur red, hydrogen green, oxygen
// blue; nitrogen sits with hydrogen); without it, HOO (hydrogen red, oxygen green and blue).
export function hubbleMix(keys) {
  if (!keys.includes('ha') || !keys.includes('oiii')) return null;
  return keys.includes('sii') ? { name: 'SHO', ha: [0, 1, 0], nii: [0, 1, 0], oiii: [0, 0, 1], sii: [1, 0, 0] }
    : { name: 'HOO', ha: [1, 0, 0], nii: [1, 0, 0], oiii: [0, 1, 1] };
}
export const chipColour = (k, palette, keys) => palette === 'hubble' ? hubbleMix(keys)[k].map(c => c * 235) : GAS[k].natural;

// files are fetched once and then come from the browser's cache; VERSION changes when pictures are rebuilt
export const VERSION = '3';
const cache = new Map();
const load = src => {
  if (!cache.has(src)) cache.set(src, new Promise((ok, fail) => {
    const i = new Image(); i.onload = () => ok(i);
    i.onerror = () => { cache.delete(src); fail(new Error('could not load ' + src)); };
    i.src = `${src}?v=${VERSION}`;
  }));
  return cache.get(src);
};

// returns { canvas, keys, paint(on, palette) }. palette is 'natural', 'hubble', 'photo' or 'jwst'.
// paint() fetches only what that palette needs, so opening an object downloads one picture, not all of them.
export async function gasPicture(o, first = 'natural') {
  const keys = Object.keys(GAS).filter(k => o.gases && k in o.gases);
  const canvas = document.createElement('canvas'), ctx = canvas.getContext('2d', { willReadFrequently: true });
  const gray = {};
  let size = 0, latest = 0;
  const draw = im => { if (!size) size = canvas.width = canvas.height = im.naturalWidth; ctx.drawImage(im, 0, 0, size, size); };
  async function layer(k) {
    if (gray[k]) return;
    const im = await load(`img/${o.file}_${k}.jpg`);
    draw(im);
    const d = ctx.getImageData(0, 0, size, size).data, g = new Uint8Array(size * size);
    for (let i = 0; i < g.length; i++) g[i] = d[4 * i];
    gray[k] = g;
  }
  // resolves to false if a later paint() overtook this one
  async function paint(on, palette) {
    const turn = ++latest;
    if (palette === 'jwst' || palette === 'photo' || !keys.length) {
      const im = await load(palette === 'jwst' ? `img/${o.file}_jwst.jpg` : `img/${o.file}.jpg`);
      if (turn !== latest) return false;
      draw(im); return true;
    }
    const used = keys.filter(k => on.has(k));
    for (const k of used) await layer(k);
    if (!size) draw(await load(`img/${o.file}.jpg`));
    if (turn !== latest) return false;
    const out = ctx.createImageData(size, size), d = out.data, n = size * size;
    for (let i = 3; i < d.length; i += 4) d[i] = 255;
    if (palette === 'hubble') {                      // one filter per colour channel, each at its own strength
      const mix = hubbleMix(keys), share = [0, 1, 2].map(c => used.reduce((t, k) => t + mix[k][c], 0));
      for (const k of used) for (let c = 0; c < 3; c++) if (mix[k][c]) { const v = gray[k], f = mix[k][c] / share[c]; for (let i = 0; i < n; i++) d[4 * i + c] += v[i] * f; }
    } else {                                         // natural: back to linear light, each gas at its real strength
      const K = o.k ?? 5, A = Math.asinh(K), strong = Math.max(1e-6, ...used.map(k => o.gases[k].w ?? 1));
      const sum = new Float32Array(3 * n);
      for (const k of used) {
        const v = gray[k], w = (o.gases[k].w ?? 1) / strong, lin = new Float32Array(256);
        for (let i = 0; i < 256; i++) lin[i] = Math.sinh(i / 255 * A) / K * w;
        const [r, g, b] = GAS[k].natural;
        for (let i = 0; i < n; i++) { const x = lin[v[i]]; sum[3 * i] += r * x; sum[3 * i + 1] += g * x; sum[3 * i + 2] += b * x; }
      }
      for (let i = 0; i < n; i++) {                  // one stretch for the total, so the colour stays true
        const top = Math.max(sum[3 * i], sum[3 * i + 1], sum[3 * i + 2]) / 255;
        if (top <= 0) continue;
        const f = Math.min(1, Math.asinh(K * top) / A) / top;
        d[4 * i] = sum[3 * i] * f; d[4 * i + 1] = sum[3 * i + 1] * f; d[4 * i + 2] = sum[3 * i + 2] * f;
      }
    }
    ctx.putImageData(out, 0, 0);
    return true;
  }
  await paint(new Set(keys), first);
  return { canvas, keys, paint };
}

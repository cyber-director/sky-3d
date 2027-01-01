// Pictures taken through single-gas filters, coloured and added together on a canvas.
export const GAS = {
  ha: { label: 'Hydrogen', symbol: 'Hα', natural: [255, 70, 55], hubble: [40, 230, 90] },
  nii: { label: 'Nitrogen', symbol: 'N II', natural: [255, 130, 70], hubble: [190, 190, 60] },
  oiii: { label: 'Oxygen', symbol: 'O III', natural: [30, 215, 190], hubble: [60, 120, 255] },
  sii: { label: 'Sulphur', symbol: 'S II', natural: [190, 30, 80], hubble: [255, 55, 40] },
};
const FRESH = Date.now();       // a rebuilt picture keeps its name: never show the browser's old copy
const load = src => new Promise((ok, fail) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => fail(new Error('could not load ' + src)); i.src = `${src}?v=${FRESH}`; });

// returns { canvas, keys, paint(on, palette) }. palette is 'natural', 'hubble', 'photo' or 'jwst'.
export async function gasPicture(o) {
  const keys = Object.keys(GAS).filter(k => o.gases && k in o.gases);
  const [photo, jwst, ...layers] = await Promise.all([load(`img/${o.file}.jpg`), o.jwst ? load(`img/${o.file}_jwst.jpg`) : null, ...keys.map(k => load(`img/${o.file}_${k}.jpg`))]);
  const size = photo.width, canvas = document.createElement('canvas'); canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  const gray = layers.map(im => { ctx.drawImage(im, 0, 0, size, size); const d = ctx.getImageData(0, 0, size, size).data, g = new Uint8Array(size * size); for (let i = 0; i < g.length; i++) g[i] = d[4 * i]; return g; });
  function paint(on, palette) {
    if (palette === 'jwst') return ctx.drawImage(jwst, 0, 0, size, size);
    if (palette === 'photo' || !keys.length) return ctx.drawImage(photo, 0, 0);
    const out = ctx.createImageData(size, size), d = out.data;
    for (let i = 3; i < d.length; i += 4) d[i] = 255;
    const sum = [0, 1, 2].map(c => keys.reduce((t, k) => t + GAS[k][palette][c], 0)), dim = Math.min(1, 330 / Math.max(...sum));
    keys.forEach((k, n) => {
      if (!on.has(k)) return;
      const [r, g, b] = GAS[k][palette].map(c => c * dim), v = gray[n];
      // Uint8ClampedArray stops at 255 by itself
      for (let i = 0, j = 0; i < v.length; i++, j += 4) if (v[i]) { const a = v[i] / 255; d[j] += r * a; d[j + 1] += g * a; d[j + 2] += b * a; }
    });
    ctx.putImageData(out, 0, 0);
  }
  paint(new Set(keys), 'natural');
  return { canvas, keys, paint };
}

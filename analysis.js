// Depth analysis of the object on screen: how far its near and far sides are, drawn as a chart with a scale bar.
const LY = 3.2616;
export const lyShort = pc => { const v = Math.abs(pc) * LY; return v >= 1000 ? `${Math.round(v).toLocaleString('en-US')} ly` : `${Number(v.toPrecision(2))} ly`; };
// near (red) to far (blue); the same ramp as the "Depth colours" shader
const ramp = t => `rgb(${[[50, 90, 255], [40, 220, 180], [250, 220, 60], [255, 70, 50]].reduce((out, c, i, a) => {
  const s = t * (a.length - 1); return i === Math.min(a.length - 2, Math.floor(s)) ? c.map((v, k) => Math.round(v + (a[i + 1][k] - v) * (s - i))) : out; }, null)})`;

// samples: [[depth towards us in pc, weight]]. Returns depths at the near edge, middle and far edge.
export function summarise(samples) {
  if (!samples.length) return null;
  const s = [...samples].sort((a, b) => a[0] - b[0]), total = s.reduce((t, x) => t + x[1], 0);
  const at = q => { let sum = 0; for (const [z, w] of s) if ((sum += w) >= q * total) return z; return s[s.length - 1][0]; };
  const far = at(0.02), mid = at(0.5), near = at(0.98);
  const bins = new Array(36).fill(0);
  for (const [z, w] of s) if (z >= far && z <= near) bins[Math.min(35, Math.floor((near - z) / Math.max(near - far, 1e-9) * 36))] += w;
  return { far, mid, near, front: near - mid, back: mid - far, thick: near - far, bins };
}

export function drawChart(canvas, a) {
  const x = canvas.getContext('2d'), W = canvas.width, H = canvas.height, top = Math.max(...a.bins);
  x.clearRect(0, 0, W, H);
  a.bins.forEach((v, i) => { x.fillStyle = ramp(1 - i / 35); const h = Math.round(v / top * (H - 2)); x.fillRect(i * W / 36, H - h, W / 36 - 1, h); });
  x.fillStyle = '#eceae4'; x.fillRect(Math.round((a.near - a.mid) / Math.max(a.thick, 1e-9) * W), 0, 1, H);   // the middle
}

// a round length that is about 90 pixels long
export function scaleBar(bar, label, pxPerPc) {
  const ly = 90 / pxPerPc * LY, p = 10 ** Math.floor(Math.log10(ly)), nice = (ly / p >= 5 ? 5 : ly / p >= 2 ? 2 : 1) * p;
  bar.style.width = `${Math.round(nice / LY * pxPerPc)}px`;
  label.textContent = `${nice.toLocaleString('en-US', { maximumSignificantDigits: 2 })} light-years across`;
}

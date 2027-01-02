"""Depth maps from Gaia DR4 central values, ALL MEASUREMENT ERRORS ASSUMED TO BE ZERO.

For each tile of a nebula's picture, find the distance at which the stars' dust dimming (A0) jumps, taking every
parallax and dimming value as exact. That distance is the depth of the tile. It maps dust, not glowing gas, and the
bumps are mostly noise wherever Gaia's errors exceed the nebula's size. Writes data/measured.json.
    python3 tools/measure.py
"""
import json, math, os, sys, time
import numpy as np
from scipy import ndimage
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B

N, MIN_STARS = 64, 25          # grid written for the app; fewest stars a tile may be fitted from
ASSUMPTION = "All measurement errors are assumed to be zero."


def stars(o):
    """(x west, y north in degrees, distance pc, dimming mag) of every usable star over the picture."""
    limits = [""] if o["fov"] <= 0.8 else [" AND g.phot_g_mean_mag<17", " AND g.phot_g_mean_mag<15.5"]   # wide fields are huge
    for limit in limits * 2:
        q = ("SELECT g.ra,g.dec,g.parallax,g.parallax_error,g.ruwe,g.phot_g_mean_mag,a.azero_gspphot,h.azero_esphs "
             "FROM gaiadr4.gaia_source AS g LEFT OUTER JOIN gaiadr4.ap_xp AS a ON a.source_id=g.source_id "
             "LEFT OUTER JOIN gaiadr4.ap_hot AS h ON h.source_id=g.source_id WHERE 1=CONTAINS(POINT('ICRS',g.ra,g.dec),"
             f"CIRCLE('ICRS',{o['ra']},{o['dec']},{o['fov'] * 0.71:.4f})) AND g.parallax_over_error>3{limit}")
        try:
            rows = B.gaia(f"measure_{o['file']}.csv", q)
            break
        except (RuntimeError, OSError) as err:
            print(f"    Gaia did not answer ({str(err)[:40]}), trying again", flush=True)
            time.sleep(45)
    else:
        return None
    out = []
    for s in rows:
        a = s["azero_gspphot"] or s["azero_esphs"]
        plx = float(s["parallax"]) + B.ZP
        x = -(float(s["ra"]) - o["ra"]) * math.cos(math.radians(o["dec"]))
        y = float(s["dec"]) - o["dec"]
        if a and plx > 0 and max(abs(x), abs(y)) <= o["fov"] / 2:
            out.append((x, y, 1000 / plx, float(a)))
    return np.array(out).reshape(-1, 4)


def step(d, a, lo, hi):
    """Distance in lo..hi where dimming jumps up, from exact values. None if no jump, or if it runs into a limit."""
    order = np.argsort(d)
    d, a = d[order], a[order]
    best = None
    for i in range(8, len(d) - 8):
        cut = (d[i - 1] + d[i]) / 2
        if not lo <= cut <= hi:
            continue
        front, back = np.median(a[:i]), np.median(a[i:])
        if back <= front:
            continue
        cost = np.abs(a[:i] - front).sum() + np.abs(a[i:] - back).sum()
        if best is None or cost < best[0]:
            best = (cost, cut)
    edge = 0.02 * (hi - lo)
    return None if best is None or not lo + edge < best[1] < hi - edge else best[1]


def depth_map(s, o):
    """Finest tiling (6 x 6, else 3 x 3) with at least half its tiles fitted, smoothed onto an N x N north-up grid."""
    x, y, d, a = s.T
    lo, hi, half = 0.6 * o["dist"], 1.5 * o["dist"], o["fov"] / 2
    whole = step(d, a, lo, hi)
    for k in (6, 3):
        got = np.full((k, k), np.nan)
        for row in range(k):                                  # row 0 is north
            for col in range(k):
                t = ((np.minimum(((x + half) / o["fov"] * k).astype(int), k - 1) == col)
                     & (np.minimum(((half - y) / o["fov"] * k).astype(int), k - 1) == row))
                if t.sum() >= MIN_STARS:
                    got[row, col] = step(d[t], a[t], lo, hi) or np.nan
        fitted = int(np.isfinite(got).sum())
        if fitted >= k * k / 2:
            near = ndimage.distance_transform_edt(np.isnan(got), return_distances=False, return_indices=True)
            full = got[near[0], near[1]]
            return dict(grid=ndimage.zoom(full, N / k, order=1, grid_mode=True, mode="nearest"), k=k, fitted=fitted,
                        dist=whole or float(np.nanmedian(got)))
    return None


def main():
    objs = json.load(open(os.path.join(B.ROOT, "data", "objects.json")))
    path = os.path.join(B.ROOT, "data", "measured.json")
    out = json.load(open(path)) if os.path.exists(path) else {}
    print(ASSUMPTION, flush=True)
    for o in objs:
        name = o.get("common") or o["name"]
        if o["kind"] != "nebula" or not o.get("dist"):
            continue
        if o["dist"] > 5000:
            print(f"  {name}: too far for parallax", flush=True)
            continue
        s = stars(o)
        m = None if s is None or len(s) < 3 * MIN_STARS else depth_map(s, o)
        if m is None:
            print(f"  {name}: no map ({'Gaia failed' if s is None else f'{len(s)} stars, too few for a map'})", flush=True)
            continue
        away = m.pop("grid") - m["dist"]
        # the same rule on dimming values dealt out at random: what this method draws when there is nothing to see
        mixed = depth_map(np.c_[s[:, :3], np.random.default_rng(0).permutation(s[:, 3])], o)
        spread = float(np.ptp(away))
        out[o["file"]] = dict(n=N, k=m["k"], tiles=m["fitted"], stars=len(s), dist=round(m["dist"], 1),
                              z=[round(float(-v), 1) for v in away.ravel()])            # pc, positive towards us
        json.dump(out, open(path, "w"), separators=(",", ":"), allow_nan=False)
        width = o["dist"] * math.radians(o["fov"])
        print(f"  {name}: dust at {m['dist']:.0f} pc, {m['k']}x{m['k']} tiles ({m['fitted']} fitted), {len(s)} stars, "
              f"depth {spread:.0f} pc on a width of {width:.1f} pc; shuffled data gives "
              f"{'no map' if mixed is None else f'{np.ptp(mixed['grid']):.0f} pc'}", flush=True)
    print(f"{len(out)} measured maps. {ASSUMPTION}")


if __name__ == "__main__":
    main()

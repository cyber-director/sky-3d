"""Depth estimated from brightness and Gaia stars. An estimate, not a measurement.

Brightness: a cloud face lit by one hot star glows as 1/r^2, r being its 3D distance from that star.
So r = r0 * sqrt(B0 / B). The sky gives the sideways offset rho, and Pythagoras gives the depth sqrt(r^2 - rho^2),
behind the star. r0, the star-to-cloud distance along our line of sight, comes from the literature.

Stars: Gaia DR4 parallaxes say which stars are in front of the nebula, level with it or behind it, with errors.
"""
import json, math, os, shutil, sys, time
import numpy as np
from astropy.io import fits
from PIL import Image, ImageDraw
from scipy import ndimage
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B
import press

HALF = 10                       # half the picture's width in scene units, as in views.js
# the star that lights the cloud (ra, dec), its distance to the cloud behind it (pc), and its name
LIT = {"Orion Nebula": (83.81860, -5.38968, 0.25, "theta1 Orionis C")}
# other nebulae with a known lighting star (ra, dec, name). No published gap is used for these: the scale is assumed.
ALSO = {"M43": (83.8807, -5.2674, "NU Orionis"), "Eagle Nebula": (274.6518, -13.8007, "HD 168076"),
        "Lagoon Nebula": (270.9180, -24.3786, "Herschel 36"), "Tarantula Nebula": (84.6766, -69.1008, "the cluster R136"),
        "Horsehead Nebula": (84.6865, -2.6001, "sigma Orionis"), "Rosette Nebula": (97.9812, 4.9429, "HD 46150"),
        "North America Nebula": (314.1450, 44.9248, "HD 199579"), "Bubble Nebula": (350.1855, 61.1944, "BD+60 2522"),
        "Crescent Nebula": (303.0271, 38.3550, "WR 136"), "Elephant's Trunk": (324.7402, 57.4889, "HD 206267"),
        "Cone Nebula": (100.2444, 9.8958, "S Monocerotis"), "Heart Nebula": (38.1770, 61.4562, "HD 15558"),
        "Soul Nebula": (42.7840, 60.4177, "HD 17505"), "California Nebula": (59.7413, 35.7910, "xi Persei"),
        "Carina Nebula": (161.1877, -59.5648, "HD 93250"),
        "Mystic Mountain": (161.1877, -59.5648, "HD 93250")}
GRID = 256
# dust columns lit from outside the picture: the hottest star of the lighting cluster (ra, dec, name)
COLUMNS = {"Pillars of Creation": (274.6517, -13.8007, "HD 168076, the hottest star of NGC 6611")}


def brightness(path):
    """Linear hydrogen brightness, north up, with stars removed and dark dust lanes bridged."""
    d = np.nan_to_num(fits.getdata(path).astype(np.float32))[::-1]
    d = np.clip(d - np.percentile(d, 1), 0, None)
    d = ndimage.zoom(d, GRID / d.shape[0], order=1)
    d = ndimage.grey_opening(ndimage.median_filter(d, 5), size=5)        # stars are small bright dots
    d = ndimage.grey_closing(d, size=13)                                  # thin dark lanes are dust in front, not holes
    return ndimage.gaussian_filter(d, 2.5)


def surface(name, o, path):
    ra, dec, r0, label = LIT[name]
    width = o["dist"] * math.radians(o["fov"])                           # pc across the picture
    east = (ra - o["ra"]) * math.cos(math.radians(o["dec"]))
    sx, sy = -east / o["fov"] * width, (dec - o["dec"]) / o["fov"] * width       # pc, x west, y north
    x, y = np.meshgrid(np.linspace(-width / 2, width / 2, GRID), np.linspace(width / 2, -width / 2, GRID))
    rho = np.hypot(x - sx, y - sy)
    b = brightness(path)
    b0 = np.percentile(b[rho < 0.15], 90)
    r = r0 * np.sqrt(b0 / np.maximum(b, b0 / 400))
    behind = np.sqrt(np.maximum(r ** 2 - rho ** 2, (0.6 * r0) ** 2))
    deepest = 0.3 * width                                                # faint gas says little: do not let it run away
    behind = deepest * np.tanh(behind / deepest)
    z = -ndimage.gaussian_filter(behind, 4)                              # pc, positive towards us
    return z, width, (sx, sy), label


def any_surface(name, o):
    """The same rule as surface(), for nebulae with no published star-to-cloud gap: the brightest gas is taken to be
    1.15 times its distance on the sky from the star, and never closer than 7% of the picture."""
    ra, dec, label = ALSO[name]
    width = o["dist"] * math.radians(o["fov"])
    sx = -(ra - o["ra"]) * math.cos(math.radians(o["dec"])) / o["fov"] * width
    sy = (dec - o["dec"]) / o["fov"] * width
    x, y = np.meshgrid(np.linspace(-width / 2, width / 2, GRID), np.linspace(width / 2, -width / 2, GRID))
    rho = np.hypot(x - sx, y - sy)
    survey = (o["gases"].get("ha") or {}).get("survey", "")
    end = "" if "HST" in survey else "_ns2" if "DR0_2" in survey else "_wide"
    path = os.path.join(B.ROOT, "raw", "fits", f"{o['file']}_ha{end}.fits")
    if survey and os.path.exists(path):
        b = brightness(path)
    else:                                                                # no filter data: the photo's own brightness
        im = Image.open(os.path.join(B.ROOT, "img", o["file"] + ".jpg")).convert("L").resize((GRID, GRID), Image.LANCZOS)
        a = ndimage.grey_opening(np.asarray(im, np.float32) / 255, size=5) ** 2.2
        b = ndimage.gaussian_filter(ndimage.grey_closing(a, size=13), 2.5)
    bright = b >= np.percentile(b, 95)
    k = 1.15 * np.median(np.maximum(rho[bright], 0.07 * width)) * np.sqrt(np.median(b[bright]))
    r = k / np.sqrt(np.maximum(b, np.median(b[bright]) / 400))
    behind = np.sqrt(np.maximum(r ** 2 - rho ** 2, (0.05 * width) ** 2))
    deepest = 0.22 * width
    z = -ndimage.gaussian_filter(deepest * np.tanh(behind / deepest), 6)
    return z, width, (sx, sy), label


def stars(o, width, limit=300):
    """[x, y (pc), distance, nearest, farthest (pc from us), class -1 front / 0 level / 1 behind, G, colour]"""
    rows = B.cone(f"field_{o['file']}.csv", o["ra"], o["dec"], o["fov"] * 0.71,
                  f"parallax_over_error>5 AND ruwe<1.4 AND phot_g_mean_mag<{17 if o['fov'] < 0.8 else 12}", 1500)   # wide fields: bright stars only, or Gaia gives up
    keep = os.path.join(B.ROOT, "data", "gaia")                          # the field's stars travel with the project
    os.makedirs(keep, exist_ok=True)
    shutil.copy(os.path.join(B.ROOT, "raw", f"field_{o['file']}.csv"), os.path.join(keep, o["file"] + ".csv"))
    out = []
    for s in rows:
        plx, err = float(s["parallax"]) + B.ZP, math.hypot(float(s["parallax_error"]), B.FLOOR)
        x = -(float(s["ra"]) - o["ra"]) * math.cos(math.radians(o["dec"])) / o["fov"] * width
        y = (float(s["dec"]) - o["dec"]) / o["fov"] * width
        if abs(x) > width / 2 or abs(y) > width / 2 or plx - err <= 0:
            continue
        d, lo, hi = 1000 / plx, 1000 / (plx + err), 1000 / (plx - err)
        cls = 0 if abs(plx - 1000 / o["dist"]) < max(3 * err, 0.12) else -1 if d < o["dist"] else 1
        out.append([round(x, 3), round(y, 3), round(d, 1), round(lo, 1), round(hi, 1), cls,
                    round(float(s["phot_g_mean_mag"]), 2), round(float(s["bp_rp"] or 1.2), 2)])
        if len(out) == limit:                                            # brightest first
            break
    return out


def columns(name, o):
    """Depth of the cut-out columns. A lit rim glows as 1/r^2, so its brightness gives its distance r from the star.
    The sky gives the sideways part rho, so the column is sqrt(r^2 - rho^2) from the star's plane. We see the dark
    sides of the columns, so they stand on our side of the star. The brightest rim is taken to be 1.1 rho away."""
    ra, dec, label = COLUMNS[name]
    width = o["dist"] * math.radians(o["fov"])
    sx = -(ra - o["ra"]) * math.cos(math.radians(o["dec"])) / o["fov"] * width
    sy = (dec - o["dec"]) / o["fov"] * width
    load = lambda p: np.asarray(Image.open(os.path.join(B.ROOT, "img", p)).convert("L").resize((GRID, GRID), Image.LANCZOS), np.float32) / 255
    cut, light = load(o["file"] + "_cut.png"), load(o["file"] + "_ha.jpg")
    mask = cut > 0.12
    light = ndimage.grey_opening(ndimage.median_filter(light, 3), size=5) ** 2.2           # stars out, back to linear light
    rim = mask & ~ndimage.binary_erosion(mask, iterations=4)
    x, y = np.meshgrid(np.linspace(-width / 2, width / 2, GRID), np.linspace(width / 2, -width / 2, GRID))
    rho = np.hypot(x - sx, y - sy)
    top = rim & (light >= np.percentile(light[rim], 95))
    r = 1.1 * np.median(rho[top]) * np.sqrt(np.median(light[top]) / np.maximum(light, 1e-4))
    front = np.minimum(np.sqrt(np.maximum(r ** 2 - rho ** 2, 0)), 1.5 * rho)              # pc from the star's plane; faint rims capped
    # one straight trend per column: pixel by pixel the brightness is far too noisy to be a shape
    away = []
    for line in press.TRACE[name]["cores"]:
        src = press.source(name)
        k = src.width / 900
        drawn = Image.new("L", src.size)
        ImageDraw.Draw(drawn).line([(px * k, py * k) for px, py in line], fill=255, width=int(8 * k))
        core = np.asarray(press.place(name, drawn.convert("RGB"), GRID).convert("L")) > 60
        away.append(ndimage.distance_transform_edt(~core))
    away = np.array(away)
    owner = away.argmin(0)
    planes = []
    for n in range(len(away)):
        part = rim & (owner == n)
        t, v = (x * (x - sx) + y * (y - sy))[part], front[part]                            # position along the column
        t = np.hypot(x - sx, y - sy)[part]                                                 # = distance on the sky from the star
        v = np.clip(v, *np.percentile(v, [20, 80]))
        slope, base = np.polyfit(t, v, 1)
        slope = float(np.clip(slope, -0.15, 0.15))
        planes.append((slope, float(np.median(v - slope * t))))
        print(f"    column {n + 1}: {np.median(v):.2f} pc in front of the star's plane, leaning {slope:+.2f}")
    w = np.exp(-(away - away.min(0)) / 6)                                                  # blend where columns join
    z = sum(w[n] * (s * rho + b) for n, (s, b) in enumerate(planes)) / w.sum(0)
    z = ndimage.gaussian_filter(z - np.median(z[mask]), 4)
    z = 0.16 * width * np.tanh(z / (0.16 * width))
    bulge = 0.045 * width * ndimage.gaussian_filter(np.clip((cut - 0.25) / 0.75, 0, 1), 2)
    return z, width, (sx, sy), label, bulge


def wall(name, o):
    """The wall of a cavity seen from the side (the Cosmic Cliffs): the gas below the ridge stands in front, the open
    cavity above it lies far back. The ridge is found in the picture: where blue sky turns to warm dust."""
    src = press.source(name)
    size = (1000, round(1000 * src.height / src.width))
    a = np.asarray(src.resize(size, Image.LANCZOS), np.float32) / 255
    warm = ndimage.gaussian_filter(a[..., 0] - a[..., 2], 5) > 0.02
    run = ndimage.uniform_filter1d(warm.astype(float), 60, axis=0, origin=-30)          # still warm 60 rows further down
    ridge = ndimage.median_filter(np.argmax((run > 0.75) & warm, axis=0), 75)
    below = np.arange(size[1])[:, None] - ridge[None, :]                                # pixels below the ridge
    face = np.clip((below + 20) / 110, 0, 1)
    face = face * face * (3 - 2 * face)
    light = ndimage.grey_opening(ndimage.median_filter(a.mean(2), 5), size=7)            # stars out
    light = ndimage.gaussian_filter(light, 28)                               # only the broad masses: fine detail makes spikes
    rel = -0.07 + face * (0.09 + 0.07 * np.clip(below / size[1], 0, 1) + 0.09 * (light - np.median(light[below > 0])))
    rel = ndimage.gaussian_filter(rel, 9)                                                # fraction of the picture's width
    # onto the app's north-up grid, carrying values past the edge of the frame so it does not fold
    code = Image.fromarray(np.uint8(np.clip((rel + 0.25) * 510, 1, 255)))
    g = np.asarray(press.place(name, code.convert("RGB"), GRID).convert("L"), np.float32)
    inside = ndimage.binary_erosion(g > 0, iterations=2)
    near = ndimage.distance_transform_edt(~inside, return_distances=False, return_indices=True)
    g = g[near[0], near[1]] / 510 - 0.25
    return g * o["dist"] * math.radians(o["fov"])


WALLS = {"Cosmic Cliffs": "Drawn as the wall of a cavity: hot young stars above the picture have hollowed out the space "
         "shown in blue, so it is set far back, and the dust below the ridge stands forward. The ridge is found from the "
         "picture's colours. How far forward is an illustration, not a measurement."}


def build(name, o):
    """Writes data/depth/<file>.json: Gaia stars for every nebula, and a depth grid where there is a rule for one."""
    z = star = label = r0 = bulge = None
    if name in COLUMNS:
        z, width, star, label, bulge = columns(name, o)
    elif name in LIT:
        z, width, star, label = surface(name, o, os.path.join(B.ROOT, "raw", "fits", f"{o['file']}_ha_ns2.fits"))
        r0 = LIT[name][2]
    elif name in WALLS:
        width = o["dist"] * math.radians(o["fov"])
        z = wall(name, o)
    elif name in ALSO:
        z, width, star, label = any_surface(name, o)
        if np.percentile(z, 95) - np.percentile(z, 5) < 0.03 * width:      # the rule gave a flat sheet: do not use it
            z = star = None
    else:
        width = o["dist"] * math.radians(o["fov"])
    scale = 2 * HALF / width                                             # scene units per parsec: true scale
    for attempt in range(5):
        try:
            field = stars(o, width)
            break
        except RuntimeError:                                             # Gaia sometimes aborts a good query
            if attempt == 4:
                raise
            time.sleep(30)
    flat = lambda a: None if a is None else [round(float(v), 2) for v in (a * scale).ravel()]
    os.makedirs(os.path.join(B.ROOT, "data", "depth"), exist_ok=True)
    json.dump(dict(note=WALLS.get(name), n=GRID, z=flat(z), bulge=flat(bulge), scale=scale, dist=o["dist"], width=width, r0=r0, stars=field,
                   lit=None if star is None else [round(star[0] * scale, 2), round(star[1] * scale, 2), label]),
              open(os.path.join(B.ROOT, "data", "depth", o["file"] + ".json"), "w"), separators=(",", ":"), allow_nan=False)
    counts = [sum(s[5] == c for s in field) for c in (-1, 0, 1)]
    how = "no depth rule" if z is None else f"depth {z.min():.2f} to {z.max():.2f} pc"
    print(f"  {name}: {how}, width {width:.2f} pc; stars front/level/behind {counts}", flush=True)
    return z is not None


def apply(o, name):
    """Give one nebula its stars and, where possible, its estimated depth."""
    has_depth = build(name, o)
    o["field"] = True
    rel = next((n for n in (o["common"], o["name"]) if n in press.PRESS), None)
    if rel and rel != "Pillars of Creation" and abs(press.info(rel)["north"]) > 20:
        o["roll"] = round(press.info(rel)["north"], 1)                    # show it the way up its release was published
    if name in COLUMNS:
        o["view"] = "cut"
    elif has_depth:
        o["view"] = "surface"
    elif name in ALSO:
        o["view"] = "relief"


def main():
    path = os.path.join(B.ROOT, "data", "objects.json")
    objs = json.load(open(path))
    for o in objs:
        if o["kind"] == "nebula" and o.get("dist"):
            try:
                apply(o, o["common"] if o["common"] in (*LIT, *ALSO, *WALLS) else o["name"])
                json.dump(objs, open(path, "w"), separators=(",", ":"), allow_nan=False)
            except Exception as err:
                print("  !", o["name"], err, flush=True)


if __name__ == "__main__":
    main()

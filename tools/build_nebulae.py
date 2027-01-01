"""Nebulae and famous views only, with one picture per gas.
Reads raw/objects_all.json (from build_data.py) and raw/probe.log; writes data/objects.json, data/depth/ and the pictures."""
import json, os, re, subprocess, sys, urllib.parse
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from astropy.io import fits
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B
import depth
import pillars_fits
import press
import probe

ROOT = B.ROOT
# stars that light a nebula: (name, ra, dec). Positions only pick the Gaia source; the distance comes from Gaia.
STAR = {"Horsehead Nebula": ("sigma Ori", 84.6865, -2.6001), "Rosette Nebula": ("HD 46150", 97.9812, 4.9429),
        "North America Nebula": ("HD 199579", 314.1450, 44.9248), "Bubble Nebula": ("BD+60 2522", 350.1855, 61.1944),
        "Crescent Nebula": ("WR 136", 303.0271, 38.3550), "Elephant's Trunk": ("HD 206267", 324.7402, 57.4889),
        "Cone Nebula": ("S Mon", 100.2444, 9.8958), "Heart Nebula": ("HD 15558", 38.1770, 61.4562),
        "Soul Nebula": ("HD 17505", 42.7840, 60.4177), "California Nebula": ("xi Per", 59.7413, 35.7910),
        "Carina Nebula": ("HD 93250", 161.1877, -59.5648), "Cosmic Cliffs": ("HD 93250", 161.1877, -59.5648),
        "Mystic Mountain": ("HD 93250", 161.1877, -59.5648)}
PLANETARY = ["Helix Nebula", "Cat's Eye Nebula", "Butterfly Nebula", "Southern Ring", "Eskimo Nebula"]
HOLLOW = ["Crab Nebula", "Ring Nebula", "Dumbbell Nebula", "Little Dumbbell", "Owl Nebula"] + [p for p in PLANETARY if p != "Butterfly Nebula"]   # two-lobed, not a ball           # not the Veil: its frame holds only one side of the remnant
SAME = {"Pillars of Creation": "Eagle Nebula"}            # shares its parent's distance
EXTRA_KEEP = ["M78", "M31", "M51", "M104", "M45"]
GASES = {"ha": "hst_ha", "nii": "hst_nii", "oiii": "hst_oiii", "sii": "hst_sii"}

# Northern Sky Narrowband Survey: seamless, about 6 arcsec per pixel, north of about -20 degrees
NSNS = {g: "simg.de/P/NSNS/DR0_2/" + k for g, k in (("ha", "halpha"), ("oiii", "oiii"), ("sii", "sii"))}
SEAMLESS = ["Orion Nebula", "M43", "Eagle Nebula", "Omega Nebula", "Horsehead Nebula", "Rosette Nebula", "Veil Nebula",
            "North America Nebula", "Crescent Nebula", "Elephant's Trunk", "Cone Nebula", "Heart Nebula", "Soul Nebula",
            "California Nebula", "Flame Nebula"]
ADD = {"Dumbbell Nebula": ["ha", "oiii"], "Owl Nebula": ["ha", "oiii"], "Crab Nebula": ["ha"]}   # small: only where Hubble has nothing
# looked at by eye: these came out as noise or blotches
NOISY = {"Omega Nebula": ["sii"], "Eagle Nebula": ["sii"], "Crescent Nebula": ["sii"], "Elephant's Trunk": ["sii"],
         "Horsehead Nebula": ["oiii"], "M43": ["oiii"], "Cone Nebula": ["sii"],
         "Helix Nebula": ["ha", "nii", "oiii", "sii"]}     # Hubble pieces only: black and white blocks
CURVE = {"Orion Nebula": 30, "M43": 12,      # very bright cores need a stronger stretch
         "Horsehead Nebula": 1, "Elephant's Trunk": 1.2, "Cone Nebula": 1.5}     # dark shapes on bright gas need a gentler one
PANSTARRS = "CDS/P/PanSTARRS/DR1/color-z-zg-g"   # much less burnt out than DSS2, north of -30 degrees
HOLES = ["Carina Nebula"]                     # VPHAS+ has blank squares here: patch them from SuperCOSMOS
# open on the photo: the gas pictures are very patchy or much coarser than it
START_PHOTO = ["Helix Nebula", "Dumbbell Nebula", "Owl Nebula", "Bubble Nebula"]

# published distances in parsecs (value, low, high, source) where no suitable star is in Gaia
PUBLISHED = {"Veil Nebula": (725, 710, 740, "Fesen et al. 2021, from Gaia parallaxes of stars in and behind the remnant"),
             "Cat's Paw": (1350, 1220, 1500, "Chibueze et al. 2014, maser parallax"),
             "Butterfly Nebula": (1170, 1030, 1310, "Meaburn et al. 2008, from the growth of the nebula"),
             "Little Dumbbell": (780, 780, 1040, "published estimates, which disagree (about 780 to 1,040 pc)")}
# NGC 3324 has no lighting star in the table above that belongs to it: say whose distance this is
NOTES = {"Cosmic Cliffs": "Gaia DR4 parallax of HD 93250, a star in the neighbouring Carina Nebula, taken to be at a similar distance"}
YOUNG = ["Horsehead Nebula", "Flame Nebula"]     # Orion B: measure from the young stars there

slug = lambda name: "".join(c for c in name if c.isalnum())


def image(hips, ra, dec, fov, fmt, path, size=1024):
    q = dict(hips=hips, width=size, height=size, projection="TAN", coordsys="icrs", fov=fov, ra=ra, dec=dec, format=fmt)
    url = B.HIPS + "?" + urllib.parse.urlencode(q)
    note = os.path.join(ROOT, "raw", "urls", os.path.basename(path) + ".url")   # what a cached file was made from
    plain = lambda u: re.sub(r"(width|height)=\d+&", "", u)     # a bigger cached copy of the same view will do
    same = os.path.exists(path) and (not os.path.exists(note) or plain(open(note).read()) == plain(url))
    os.makedirs(os.path.dirname(note), exist_ok=True)
    if not same:
        b = B.get(url, timeout=400).read()
        open(path + ".part", "wb").write(b)
        os.replace(path + ".part", path)
    open(note, "w").write(url)
    return path


def stretch(path, k=5):
    """FITS to 8-bit: sky level removed, then an arcsinh curve so faint gas and bright cores both show."""
    d = fits.open(path)[0].data.astype(np.float32)
    ok = np.isfinite(d) & (d != 0)
    lo, hi = np.percentile(d[ok], [8, 99.7])
    v = np.arcsinh(k * np.clip(np.where(ok, d, lo) - lo, 0, None) / max(hi - lo, 1e-9)) / np.arcsinh(k)
    return Image.fromarray((np.clip(v[::-1], 0, 1) * 255).astype(np.uint8), "L"), float(ok.mean())   # FITS rows run upwards


def fill(path, spare):
    """Copy of a FITS picture with its blank pixels taken from a second survey, put on the same brightness scale."""
    with fits.open(path) as h:
        d, head = h[0].data.astype(np.float32), h[0].header.copy()
    e = fits.getdata(spare).astype(np.float32)
    good = np.isfinite(d) & (d != 0)
    both = good & np.isfinite(e) & (e != 0)
    q = [20, 80]
    (a, b), (c, f) = np.percentile(d[both], q), np.percentile(e[both], q)
    d = np.where(good, d, (e - c) * (b - a) / max(f - c, 1e-9) + a)
    out = path[:-5] + "_filled.fits"
    fits.writeto(out, d, head, overwrite=True)
    return out


def layers(t):
    """Download every gas picture one target has."""
    name, q, fov = t
    ra, dec = probe.position(q)
    if name in press.PRESS:                               # the official picture sets the view
        ra, dec, fov = press.frame(name)
    got, out = {}, {}
    for line in open(os.path.join(ROOT, "raw", "probe.log")):
        if line.startswith(name.ljust(22)):
            got = {k: float(v) for k, v in (p.split("=") for p in line[22:].split())}
    best = max((got.get(k, 0) for k in GASES.values()), default=0)
    want = {g: probe.SURVEYS[k] for g, k in GASES.items() if got.get(k, 0) >= min(0.6, max(0.25, 0.8 * best))}
    wide = any(got.get(k, 0) >= 0.9 for k in ("nsns", "vphas", "shs", "iphas"))
    if wide and best < 0.4:                               # only scraps from Hubble: a whole-frame picture is better
        want = {}
    if got.get("hst_ha", 0) < 0.8 or "ha" not in want:    # a whole-frame hydrogen picture beats a patchy one
        for k in ("nsns", "vphas", "shs", "iphas"):
            if got.get(k, 0) >= 0.9:
                want["ha"] = probe.SURVEYS[k]
                break
    if name in SEAMLESS:
        want = dict(NSNS)
    for g in ADD.get(name, []):
        want[g] = NSNS[g]
    for g in NOISY.get(name, []):
        want.pop(g, None)
    if name in press.SPLIT:                               # the release itself is one filter per colour
        want = {}
    for g, hips in want.items():
        try:
            f = image(hips, ra, dec, fov, "fits", size=640 if "DR0_2" in hips else 1024, path=os.path.join(ROOT, "raw", "fits", f"{slug(name)}_{g}{'' if 'HST' in hips else '_ns2' if 'DR0_2' in hips else '_wide'}.fits"))
            if g == "ha" and name in HOLES:
                f = fill(f, image(probe.SURVEYS["shs"], ra, dec, fov, "fits", os.path.join(ROOT, "raw", "fits", f"{slug(name)}_{g}_shs.fits")))
            pic, cover = stretch(f, CURVE.get(name, 5))
            pic.save(os.path.join(ROOT, "img", f"{slug(name)}_{g}.jpg"), quality=90)
            out[g] = dict(survey=hips, cover=round(cover, 2))
        except Exception as err:
            print("   !", name, g, err, flush=True)
    path = os.path.join(ROOT, "img", slug(name) + ".jpg")
    if name in press.PRESS:
        pillars = name == pillars_fits.NAME
        pic = press.place(name, press.source(name), pillars_fits.SIZE if pillars else press.SIZE)
        pic.save(path, quality=90)
        for g, channel in press.SPLIT.get(name, {}).items():
            one = pic.getchannel(channel)
            one.save(os.path.join(ROOT, "img", f"{slug(name)}_{g}.jpg"), quality=90)
            out[g] = dict(survey="release", cover=round(float((np.asarray(one.resize((256, 256))) > 0).mean()), 2))
        if pillars:                                       # plus JWST from FITS, then the cut-out
            pillars_fits.jwst()                           # -I: system OpenCV, not the broken one in ~/.local
            subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "cutout.py"), name, slug(name)], check=True)
    else:
        note = os.path.join(ROOT, "raw", "urls", slug(name) + ".jpg.url")
        if not (os.path.exists(note) and "PanSTARRS" in open(note).read()):
            image("CDS/P/DSS2/color", ra, dec, fov, "jpg", path)
            burnt = (np.asarray(Image.open(path).convert("L")) > 245).mean()
            if (burnt > 0.03 or name in START_PHOTO) and dec > -30 and name != "Helix Nebula":   # Pan-STARRS is too faint there
                try:
                    image(PANSTARRS, ra, dec, fov, "jpg", path)
                except Exception as err:
                    print("   ! photo", name, err, flush=True)
    print(f"{name}: {', '.join(out) or 'photo only'}", flush=True)
    return dict(name=name, ra=round(ra, 5), dec=round(dec, 5), fov=fov, gases=out)


def star_distance(name, ra, dec, label):
    rows = B.cone(f"star_{slug(label)}.csv", ra, dec, 6 / 3600, "parallax_over_error>8 AND phot_g_mean_mag<13", 5)
    if not rows:
        return {}
    p, e = float(rows[0]["parallax"]) + B.ZP, float(rows[0]["parallax_error"])
    e = float(np.hypot(e * (B.WIDEN if float(rows[0]["ruwe"] or 99) >= 1.15 else 1), B.FLOOR))
    return dict(dist=1000 / p, lo=1000 / (p + e), hi=1000 / (p - e), source=f"Gaia DR4 parallax of {label}, a star that lights the nebula")


def main():
    old = json.load(open(os.path.join(ROOT, "raw", "objects_all.json")))
    by = {o["common"] or o["name"]: o for o in old}
    by.update({o["name"]: o for o in old})
    with ThreadPoolExecutor(8) as ex:
        made = list(ex.map(layers, probe.T))
    objs = []
    for m in made:
        name = m["name"]
        prev = dict(by.get(name, {}))
        o = dict(prev, name=prev.get("name", name), common=name if prev else "", kind="nebula", file=slug(name), **{k: m[k] for k in ("ra", "dec", "fov", "gases")})
        o.pop("size", None)
        o["photo"] = bool(np.asarray(Image.open(os.path.join(ROOT, "img", slug(name) + ".jpg")).convert("L")).std() > 10)        # a blank photo is not worth offering
        o["view"] = "filled" if name in HOLLOW else "relief"        # depth.apply may change this
        o.pop("start", None)
        if name in press.PRESS:
            o["press"] = press.info(name)["credit"]
        if os.path.exists(os.path.join(ROOT, "img", slug(name) + "_jwst.jpg")):
            o["jwst"] = True
        if name in START_PHOTO or name in press.PRESS:
            o["start"] = "photo"
        if name in SAME:
            o.update({k: by[SAME[name]][k] for k in ("dist", "lo", "hi", "source", "nmeas") if k in by[SAME[name]]})
        elif name == "Tarantula Nebula":
            o.update({k: by["LMC"][k] for k in ("dist", "lo", "hi", "source", "nmeas") if k in by["LMC"]})
        elif not prev and name in STAR:
            label, ra, dec = STAR[name]
            o.update(star_distance(name, ra, dec, label))
        elif not prev and name in PLANETARY:
            tmp = dict(ra=o["ra"], dec=o["dec"], n=slug(name))
            B.central_star(tmp)
            o.update({k: tmp[k] for k in ("dist", "lo", "hi", "source") if k in tmp})
        if name in PUBLISHED:
            d, lo, hi, source = PUBLISHED[name]
            o.update(dist=d, lo=lo, hi=hi, source=source)
        elif name in YOUNG:
            tmp = dict(ra=o["ra"], dec=o["dec"], n=slug(name))
            B.young_stars(tmp)
            o.update({k: tmp[k] for k in ("dist", "lo", "hi", "source") if k in tmp})
        if name in NOTES:
            o["source"] = NOTES[name]
        print(f"  {name}: {round(o['dist']) if 'dist' in o else 'no distance'}", flush=True)
        if o.get("dist"):                                  # Gaia stars, and depth from brightness where possible
            depth.apply(o, name)
        objs.append(o)
    for key in EXTRA_KEEP:
        o = dict(by[key], file=by[key]["name"].replace(" ", ""), gases={})
        if o["kind"] == "nebula":                          # M78: stars too
            o.pop("size", None)
            depth.apply(o, key)
        objs.append(o)
    json.dump(objs, open(os.path.join(ROOT, "data", "objects.json"), "w"), separators=(",", ":"), allow_nan=False)
    print(len(objs), "objects;", sum(bool(o["gases"]) for o in objs), "with gas layers")


if __name__ == "__main__":
    main()

"""How strong each gas picture is relative to the others, so "Natural colours" can keep their proportions.
Each gas picture was brightened on its own; this records the brightness range it was stretched from (w, relative to the
object's strongest gas) and the stretch used (k) in data/objects.json. Filters from one survey are compared directly;
where an object mixes surveys they cannot be, and hydrogen is taken as the strongest.
    python3 tools/weights.py
"""
import json, os, sys
import numpy as np
from astropy.io import fits
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B
from build_nebulae import CURVE


def span(o, gas, survey):
    end = "" if "HST" in survey else "_ns2" if "DR0_2" in survey else "_wide"
    path = os.path.join(B.ROOT, "raw", "fits", f"{o['file']}_{gas}{end}.fits")
    if gas == "ha" and os.path.exists(path[:-5] + "_filled.fits"):
        path = path[:-5] + "_filled.fits"
    d = fits.getdata(path).astype(float)
    lo, hi = np.percentile(d[np.isfinite(d) & (d != 0)], [8, 99.7])      # the range build_nebulae.stretch used
    return hi - lo


def main():
    path = os.path.join(B.ROOT, "data", "objects.json")
    objs = json.load(open(path))
    for o in objs:
        gases = {g: v for g, v in o.get("gases", {}).items() if v["survey"] != "release"}
        if not gases:
            continue
        name = o.get("common") or o["name"]
        kinds = {"HST" if "HST" in v["survey"] else v["survey"].split("/")[-2] for v in gases.values()}
        if len(kinds) == 1:
            s = {g: span(o, g, v["survey"]) for g, v in gases.items()}
            w = {g: x / max(s.values()) for g, x in s.items()}
        else:
            w = {g: 1.0 if g == "ha" else 0.3 for g in gases}
        for g in gases:
            o["gases"][g]["w"] = round(float(w[g]), 3)
        o["k"] = CURVE.get(name, 5)
        print(name, {g: o["gases"][g]["w"] for g in gases})
    json.dump(objs, open(path, "w"), separators=(",", ":"), allow_nan=False)


if __name__ == "__main__":
    main()

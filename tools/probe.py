"""Which gas surveys cover each target, and how much of the frame. Writes raw/probe.log."""
import csv, io, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from astropy.io import fits
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import build_data as B

# name, SIMBAD id or (ra, dec), field width in degrees
T = [("Crab Nebula", "M 1", .12), ("M43", (83.8917, -5.2667), .25), ("Orion Nebula", "M 42", 1.0), ("Pillars of Creation", (274.7162, -13.8275), .055), ("Eagle Nebula", "M 16", .6),
     ("Lagoon Nebula", "M 8", .8), ("Omega Nebula", "M 17", .3), ("Trifid Nebula", "M 20", .35), ("Ring Nebula", "M 57", .045),
     ("Dumbbell Nebula", "M 27", .17), ("Little Dumbbell", "M 76", .07), ("Owl Nebula", "M 97", .09), ("Horsehead Nebula", (85.245, -2.458), .3),
     ("Carina Nebula", "NGC 3372", .2), ("Cosmic Cliffs", (159.21, -58.62), .12), ("Mystic Mountain", (161.0, -59.5), .055), ("Helix Nebula", "NGC 7293", .35),
     ("Cat's Eye Nebula", "NGC 6543", .012), ("Butterfly Nebula", "NGC 6302", .05), ("Southern Ring", "NGC 3132", .03), ("Eskimo Nebula", "NGC 2392", .018),
     ("Tarantula Nebula", (84.6767, -69.1008), .25), ("Rosette Nebula", (97.98, 4.93), 1.6), ("Veil Nebula", (311.5, 30.7), 1.2),
     ("North America Nebula", (314.7, 44.4), 2.5), ("Bubble Nebula", "NGC 7635", .1), ("Crescent Nebula", "NGC 6888", .4),
     ("Elephant's Trunk", (323.9, 57.5), .7), ("Cone Nebula", (100.27, 9.89), .6), ("Heart Nebula", (38.2, 61.45), 2.5),
     ("Soul Nebula", (43.0, 60.4), 2.2), ("Cat's Paw", "NGC 6334", .6), ("California Nebula", (60.2, 36.4), 2.8), ("Flame Nebula", "NGC 2024", .3)]
SURVEYS = {"hst_ha": "CDS/P/HST/Halpha", "hst_nii": "CDS/P/HST/NII", "hst_oiii": "CDS/P/HST/OIII", "hst_sii": "CDS/P/HST/SIII",
           "iphas": "CDS/P/IPHAS/DR2/halpha", "vphas": "CDS/P/VPHAS/DR4/Halpha", "shs": "CDS/P/SHS",
           "nsns": "simg.de/P/NSNS/DR0_1/halpha"}


def position(q):
    """(ra, dec) in degrees, from the saved OpenNGC table."""
    if not isinstance(q, str):
        return q
    cat, num = q.split()
    for r in csv.DictReader(open(B.ROOT + "/raw/openngc.csv"), delimiter=";"):
        if (cat == "M" and r["M"] == f"{int(num):03d}" and r["Type"] != "Dup") or (cat == "NGC" and r["Name"] == f"NGC{int(num):04d}"):
            h, m, sec = map(float, r["RA"].split(":"))
            sign = -1 if r["Dec"][0] == "-" else 1
            d, am, asec = map(float, r["Dec"][1:].split(":"))
            return 15 * (h + m / 60 + sec / 3600), sign * (d + am / 60 + asec / 3600)
    raise KeyError(q)


def cover(args):
    hips, ra, dec, fov = args
    q = dict(hips=hips, width=128, height=128, projection="TAN", coordsys="icrs", fov=fov, ra=ra, dec=dec, format="fits")
    try:
        req = urllib.request.Request("https://alasky.cds.unistra.fr/hips-image-services/hips2fits?" + urllib.parse.urlencode(q), headers=B.UA)
        d = fits.open(io.BytesIO(urllib.request.urlopen(req, timeout=90).read()))[0].data
        return float((np.isfinite(d) & (d != 0)).mean())
    except Exception as err:
        print("   !", hips, getattr(err, "code", err), file=sys.stderr, flush=True)
        return 0.0


if __name__ == "__main__":
    with ThreadPoolExecutor(8) as ex, open(B.ROOT + "/raw/probe.log", "w") as log:
        for name, q, fov in T:
            ra, dec = position(q)
            use = {k: h for k, h in SURVEYS.items() if not (k in ("iphas", "nsns") and dec < -5) and not (k in ("shs", "vphas") and dec > 5)}
            got = dict(zip(use, ex.map(cover, [(h, ra, dec, fov) for h in use.values()])))
            print(f"{name:22s} " + " ".join(f"{k}={v:.2f}" for k, v in got.items() if v > .02), file=log, flush=True)

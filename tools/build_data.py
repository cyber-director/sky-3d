"""The Messier objects the app uses, plus the LMC, from SIMBAD, Gaia DR4, OpenNGC and CDS DSS2.
Writes raw/objects_all.json (read by build_nebulae.py), data/stars/M45.json and the galaxy and M45/M78 pictures.
    python3 tools/build_data.py
Raw downloads are cached in raw/."""
import csv, http.client, io, json, os, time, urllib.parse, urllib.request
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
UA = {"User-Agent": "sky3d-build/0.1"}
SIMBAD = "https://simbad.harvard.edu/simbad/sim-tap/sync"
GAIA = "https://gea.esac.esa.int/tap-server/tap/async"
HIPS = "https://alasky.cds.unistra.fr/hips-image-services/hips2fits"


def get(url, data=None, timeout=300):
    """Fetch with retries; the whole answer is read before returning."""
    body = urllib.parse.urlencode(data).encode() if data else None
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=UA), timeout=timeout) as r:
                out = io.BytesIO(r.read()); out.geturl = lambda u=r.geturl(): u
                return out
        except (OSError, http.client.HTTPException) as err:
            if k == 5 or getattr(err, "code", 0) in (400, 404):
                raise
            time.sleep(5 * (k + 1))


def cached(name, fn):
    p = os.path.join(ROOT, "raw", name)
    if not os.path.exists(p):
        b = fn()
        open(p, "wb").write(b)
    return open(p, "rb").read()


def tap_rows(b):
    return list(csv.DictReader(io.StringIO(b.decode()), delimiter="\t"))


def simbad(name, q):
    def run():
        for k in range(5):
            try:
                return get(SIMBAD, dict(request="doQuery", lang="adql", format="tsv", query=q), 120).read()
            except OSError:
                time.sleep(5 * (k + 1))
        raise RuntimeError("SIMBAD not answering")
    return tap_rows(cached(name, run))


def gaia(name, q):
    def run():
        job = get(GAIA, dict(REQUEST="doQuery", LANG="ADQL", FORMAT="csv", PHASE="RUN", QUERY=q)).geturl()
        for _ in range(300):
            phase = get(job + "/phase").read().decode().strip()
            if phase == "COMPLETED":
                return get(job + "/results/result").read()
            if phase in ("ERROR", "ABORTED"):
                raise RuntimeError(phase + " " + job)
            time.sleep(3)
        raise RuntimeError("timeout " + job)
    return list(csv.DictReader(io.StringIO(cached(name, run).decode())))


def cutout(path, ra, dec, fov, w, h=None, proj="TAN"):
    if os.path.exists(path):
        return
    q = dict(hips="CDS/P/DSS2/color", width=w, height=h or w, projection=proj, coordsys="icrs",
             fov=round(fov, 4), ra=ra, dec=dec, format="jpg")
    b = get(HIPS + "?" + urllib.parse.urlencode(q)).read()
    assert b[:2] == b"\xff\xd8", b[:200]
    open(path, "wb").write(b)


UNIT = {"pc": 1.0, "kpc": 1e3, "mpc": 1e6}
MESSIER = [1, 8, 16, 17, 20, 27, 31, 42, 43, 45, 51, 57, 78, 97, 104]
NEBULAE = {1, 8, 16, 17, 20, 27, 42, 43, 57, 78, 97}
PICTURES = {31, 45, 51, 78, 104}                  # kept as they are; build_nebulae.py makes the other pictures


def distances(values):
    """Middle value of the published distances, with the middle 68% as the range."""
    lo, mid, hi = np.percentile(values, [16, 50, 84])
    return dict(dist=float(mid), lo=float(lo), hi=float(hi), nmeas=len(values))


def listed(n):
    return f"median of {n} published values (SIMBAD)" if n > 1 else "one published value (SIMBAD), no error listed"


NAMES = {1: "Crab Nebula", 8: "Lagoon Nebula", 16: "Eagle Nebula", 17: "Omega Nebula", 20: "Trifid Nebula",
         27: "Dumbbell Nebula", 31: "Andromeda Galaxy", 42: "Orion Nebula", 45: "Pleiades", 51: "Whirlpool Galaxy",
         57: "Ring Nebula", 97: "Owl Nebula", 104: "Sombrero Galaxy"}


def messier():
    ids = ",".join(f"'M {n:>3}'" for n in MESSIER)
    base = simbad("messier_basic.tsv", "SELECT i.id, b.ra, b.dec, b.galdim_majaxis, b.plx_value, b.pmra, b.pmdec "
                  f"FROM ident i JOIN basic b ON i.oidref=b.oid WHERE i.id IN ({ids})")
    by = {}
    for r in simbad("messier_dist.tsv", "SELECT i.id, d.dist, d.unit, d.bibcode "
                    f"FROM ident i JOIN mesDistance d ON d.oidref=i.oidref WHERE i.id IN ({ids})"):
        u = UNIT.get(r["unit"].strip().strip('"').lower())
        if u and r["dist"]:
            by.setdefault(r["id"], []).append((float(r["dist"]) * u, int(r["bibcode"].strip('"')[:4])))
    objs, guess = [], {}
    for r in base:
        n = int(r["id"].strip('"')[1:])
        kind = "nebula" if n in NEBULAE else "open" if n == 45 else "galaxy"
        o = dict(n=n, name=f"M{n}", kind=kind, common=NAMES.get(n, ""), ra=round(float(r["ra"]), 5),
                 dec=round(float(r["dec"]), 5), size=float(r["galdim_majaxis"]) if r["galdim_majaxis"] else None)
        m = by.get(r["id"], [])
        recent = [d for d, y in m if y >= 2005]
        use = recent if len(recent) >= 3 else [d for d, _ in m]
        if use:
            o.update(distances(use), source=listed(len(use)))
            if len(use) == 1:
                del o["lo"], o["hi"]                       # one published value: we have no error for it
        objs.append(o)
        guess[n] = r
    return sorted(objs, key=lambda o: o["n"]), guess


def lmc():
    """The Large Magellanic Cloud: the Tarantula Nebula lies in it and takes its distance."""
    v = [float(r["dist"]) * UNIT[r["unit"].strip().strip('"').lower()] for r in simbad(
         "xd_LMC.tsv", "SELECT d.dist, d.unit FROM ident i JOIN mesDistance d ON d.oidref=i.oidref WHERE i.id='NAME LMC'") if r["dist"]]
    return dict(n=None, name="LMC", common="Large Magellanic Cloud", kind="galaxy", **distances(v), source=listed(len(v)))


ZP, FLOOR, WIDEN = 0.046, 0.02, 1.3       # DR4 tentative zero point; shared error; widening for RUWE >= 1.15
BRIGHT = {"Alcyone": (56.8712, 24.1051), "Atlas": (57.2906, 24.0534), "Electra": (56.2189, 24.1133),
          "Maia": (56.4567, 24.3678), "Merope": (56.5816, 23.9483), "Taygeta": (56.3021, 24.4673), "Pleione": (57.2967, 24.1367),
          "Celaeno": (56.2008, 24.2896), "Asterope": (56.4770, 24.5545)}
COLS = "source_id,ra,dec,parallax,parallax_error,pmra,pmdec,phot_g_mean_mag,ruwe,bp_rp"


def cone(name, ra, dec, radius_deg, where, top=20000):
    return gaia(name, f"SELECT TOP {top} {COLS} FROM gaiadr4.gaia_source WHERE 1=CONTAINS(POINT('ICRS',ra,dec),"
                f"CIRCLE('ICRS',{ra},{dec},{radius_deg:.4f})) AND {where} ORDER BY phot_g_mean_mag")


class Stars:
    """Columns of a Gaia result, and unit vectors in the frame (west-positive x, north y, towards-centre n)."""
    def __init__(self, rows, ra0, dec0):
        f = lambda k: np.array([float(r[k]) if r[k] not in ("", "null") else np.nan for r in rows])
        for k in COLS.split(",")[1:]:
            setattr(self, k, f(k))
        self.id = np.array([r["source_id"] for r in rows])
        a, d, a0, d0 = np.radians(self.ra), np.radians(self.dec), np.radians(ra0), np.radians(dec0)
        n = np.c_[np.cos(d) * np.cos(a), np.cos(d) * np.sin(a), np.sin(d)].reshape(-1, 3)
        east = np.array([-np.sin(a0), np.cos(a0), 0])
        north = np.array([-np.sin(d0) * np.cos(a0), -np.sin(d0) * np.sin(a0), np.cos(d0)])
        n0 = np.array([np.cos(d0) * np.cos(a0), np.cos(d0) * np.sin(a0), np.sin(d0)])
        self.dirs = np.c_[-(n @ east), n @ north, n @ n0]


R = lambda x, k=3: None if np.isnan(x) else round(float(x), k)


def rows_out(s, idx, r, e, d, u, names={}):
    return [[*(R(v, 7) for v in s.dirs[i]), R(r[j]), R(e[j]), R(d[j]), R(u[j]), R(s.phot_g_mean_mag[i], 2),
             R(s.bp_rp[i], 2), str(s.id[i]), names.get(int(i), "")] for j, i in enumerate(idx)]


def fit_members(s, keep):
    """Cluster distance from the chosen stars, then each star measured and corrected."""
    idx = np.where(keep)[0]
    p = s.parallax[idx] + ZP
    sig = np.where(s.ruwe[idx] < 1.15, 1, WIDEN) * s.parallax_error[idx]
    s2 = 0.0
    for _ in range(50):                                  # weighted mean with the cluster's own parallax spread
        w = 1 / (sig**2 + s2); mean = (w * p).sum() / w.sum()
        s2 = max((w**2 * ((p - mean)**2 - sig**2)).sum() / (w**2).sum(), 0.0)
    D = 1000 / mean
    D_err = 1000 * float(np.hypot(np.sqrt(1 / w.sum()), FLOOR)) / mean**2
    sky = D * s.dirs[idx, :2]
    t = float(np.mean(1.4826 * np.median(np.abs(sky - np.median(sky, 0)), 0)))   # robust spread on one sky axis
    r, e = 1000 / p, 1000 * sig / p**2
    wt = t**2 / (t**2 + e**2)
    return idx, r, e, D + wt * (r - D), np.sqrt(wt) * e, D, D_err, t


def pleiades(o, guess):
    """Member stars of M45: parallax and motion in common."""
    plx, pm = float(guess["plx_value"]), np.array([float(guess["pmra"]), float(guess["pmdec"])])
    D0, radius = 1000 / plx, 4.0
    half = max(0.12 * plx, 0.08)
    rows = cone("oc45_all.csv", o["ra"], o["dec"], radius,
                f"parallax BETWEEN {plx - half:.4f} AND {plx + half:.4f} AND parallax_over_error>5 AND (ruwe<1.4 OR phot_g_mean_mag<7) AND phot_g_mean_mag<18")   # bright doubles (Taygeta) fit poorly
    s = Stars(rows, o["ra"], o["dec"])
    tol = max(5.0 / (4.74 * D0 / 1000), 0.25)            # members move together to within about 5 km/s
    for _ in range(4):
        keep = np.hypot(s.pmra - pm[0], s.pmdec - pm[1]) < tol
        pm = np.array([np.median(s.pmra[keep]), np.median(s.pmdec[keep])])
        med = np.median(s.parallax[keep])
        keep = keep & (np.abs(s.parallax - med) < np.maximum(3 * s.parallax_error, 0.07 * med))
    idx, r, e, d, u, D, D_err, t = fit_members(s, keep)
    names = {}
    for name, (bra, bdec) in BRIGHT.items():
        sep = np.hypot((s.ra - bra) * np.cos(np.radians(bdec)), s.dec - bdec) * 3600
        if sep.min() < 5: names[int(sep.argmin())] = name
    meta = dict(mode="open", ra=o["ra"], dec=o["dec"], fov=round(2 * radius, 3), D=R(D, 1), D_err=R(D_err, 1),
                depth=R(t, 2), n=len(idx), median_err=R(np.median(e), 2))
    return dict(meta=meta, stars=rows_out(s, idx, r, e, d, u, names))


def central_star(o):
    """Planetary nebulae: the distance of the blue star in the middle."""
    rows = cone(f"pn{o['n']}.csv", o["ra"], o["dec"], 8 / 3600, "parallax_over_error>5 AND bp_rp<0.6")
    if not rows:
        return
    b = min(rows, key=lambda r: float(r["bp_rp"]))
    p, e = float(b["parallax"]) + ZP, float(b["parallax_error"]) * (WIDEN if float(b["ruwe"] or 99) >= 1.15 else 1)
    o.update(dist=1000 / p, lo=1000 / (p + e), hi=1000 / (p - e), source=f"Gaia DR4 parallax of the central star ({b['source_id']})")
    o.pop("nmeas", None)


def young_stars(o):
    """Orion's nebulae: published values disagree, so use the parallaxes of the young stars inside them."""
    rows = cone(f"yso{o['n']}.csv", o["ra"], o["dec"], 0.15,
                "parallax BETWEEN 2.1 AND 3.0 AND parallax_over_error>10 AND ruwe<1.15 AND phot_g_mean_mag<17")
    if len(rows) < 5:
        return
    p = np.array([float(r["parallax"]) for r in rows]) + ZP
    plx = float(np.median(p))
    err = float(np.hypot(1.4826 * np.median(np.abs(p - plx)) * 1.25 / np.sqrt(len(p)), FLOOR))
    o.update(dist=1000 / plx, lo=1000 / (plx + err), hi=1000 / (plx - err),
             source=f"Gaia DR4 parallaxes of {len(p)} stars seen within the nebula")
    o.pop("nmeas", None)


def openngc(objs):
    """Sizes of the nebulae, and the shape and tilt of the galaxies."""
    t = cached("openngc.csv", lambda: get("https://raw.githubusercontent.com/mattiaverga/OpenNGC/master/database_files/NGC.csv").read()).decode()
    by_m = {int(r["M"]): r for r in csv.DictReader(io.StringIO(t), delimiter=";") if r["M"] and r["Type"] not in ("Dup", "NonEx")}
    for o in objs:
        r = by_m.get(o["n"])
        if not r or not r["MajAx"]:
            continue
        if o["kind"] == "nebula":                          # SIMBAD sometimes gives only the bright core
            o["size"] = max(o.get("size") or 0, float(r["MajAx"]))
        elif o["kind"] == "galaxy" and r["MinAx"]:
            o.update(size=float(r["MajAx"]), minor=float(r["MinAx"]), pa=float(r["PosAng"] or 0))


def main():
    os.makedirs(os.path.join(ROOT, "raw"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "data", "stars"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "img"), exist_ok=True)
    objs, guess = messier()
    openngc(objs)
    for o in objs:
        n = o["n"]
        if n in (27, 57, 97):
            central_star(o)
        if n in (42, 43, 78):
            young_stars(o)
        o["view"] = "stars" if n == 45 else "disc" if o["kind"] == "galaxy" else "relief"
        o["fov"] = 8.0 if n == 45 else round(min(max((o.get("size") or 10) * 1.8 / 60, 0.3), 14), 3)
        if n == 45:
            data = pleiades(o, guess[n])
            m = data["meta"]
            o.update(dist=m["D"], lo=m["D"] - m["D_err"], hi=m["D"] + m["D_err"], source=f"Gaia DR4 parallaxes of {m['n']} member stars")
            o.pop("nmeas", None)
            json.dump(data, open(os.path.join(ROOT, "data", "stars", "M45.json"), "w"), separators=(",", ":"), allow_nan=False)
        if n in PICTURES:
            cutout(os.path.join(ROOT, "img", o["name"] + ".jpg"), o["ra"], o["dec"], o["fov"], 2048 if n == 45 else 1024)
    objs.append(lmc())
    json.dump(objs, open(os.path.join(ROOT, "raw", "objects_all.json"), "w"), separators=(",", ":"), allow_nan=False)
    print(len(objs), "objects")


if __name__ == "__main__":
    main()

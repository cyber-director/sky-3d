"""The Pillars in JWST NIRCam infrared, from FITS cut out by CDS in the same north-up frame as the Hubble release.
(CDS also offers Hubble filter cutouts, but they mix cameras and show patches, so the Hubble gases come from the
release's own colour channels.) Downloads are kept in raw/full/."""
import os, sys, urllib.parse
import numpy as np
from astropy.io import fits
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B
import press

NAME, FILE = "Pillars of Creation", "PillarsofCreation"
SIZE = int(os.environ.get("PILLARS_SIZE", 2048))      # 4096 is the most a typical graphics card takes: 67 MB a filter
FULL = os.path.join(press.ROOT, "raw", "full")
# the two JWST NIRCam filters offered as FITS cutouts, each given a colour
JWST = {"JWST/F200W": (40, 140, 220), "JWST/F444W": (235, 120, 35)}


def resample(survey):
    """The survey's FITS cutout of exactly the app's frame, north up. NaN where it has no data."""
    ra, dec, fov = press.frame(NAME)
    path = os.path.join(FULL, f"{survey.replace('/', '_')}_{SIZE}.fits")
    if not os.path.exists(path):
        q = dict(hips="CDS/P/" + survey, width=SIZE, height=SIZE, projection="TAN", coordsys="icrs", fov=fov, ra=ra, dec=dec, format="fits")
        os.makedirs(FULL, exist_ok=True)
        print(f"  downloading {survey} at {SIZE} px", flush=True)
        b = B.get(B.HIPS + "?" + urllib.parse.urlencode(q), timeout=1800).read()
        open(path + ".part", "wb").write(b)
        os.replace(path + ".part", path)
    d = np.array(fits.getdata(path), dtype=np.float32)
    d[d == 0] = np.nan
    return d[::-1]                                           # FITS rows run upwards


def stretch(a, k=8):
    ok = np.isfinite(a)
    lo, hi = np.percentile(a[ok][::7], [1, 99.4])
    v = np.arcsinh(k * np.clip(np.where(ok, a, lo) - lo, 0, None) / (hi - lo)) / np.arcsinh(k)
    return np.clip(v, 0, 1).astype(np.float32), float(ok.mean())


def save(a, name):
    Image.fromarray(a).save(os.path.join(press.ROOT, "img", name), quality=90)


def jwst():
    rgb = np.zeros((SIZE, SIZE, 3), np.float32)
    for survey, colour in JWST.items():
        v, cover = stretch(resample(survey), 5)
        rgb += v[..., None] * (np.array(colour, np.float32) / 255)
        print(f"  {survey}: covers {cover:.0%}", flush=True)
    rgb /= np.maximum(np.array([sum(c[i] for c in JWST.values()) for i in range(3)], np.float32) / 255, 1)
    save((np.clip(rgb, 0, 1) * 255).astype(np.uint8), f"{FILE}_jwst.jpg")


if __name__ == "__main__":
    jwst()

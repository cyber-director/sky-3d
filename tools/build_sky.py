"""img/sky.jpg, img/sky_4k.jpg (Mellinger optical panorama) and img/sky_ha.jpg (Finkbeiner all-sky H-alpha, from FITS)."""
import io, sys, urllib.parse
import numpy as np
from astropy.io import fits
from PIL import Image
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import build_data as B
Image.MAX_IMAGE_PIXELS = None


def fetch(hips, w, fmt):
    q = dict(hips=hips, width=w, height=w // 2, projection="CAR", coordsys="icrs", fov=360, ra=0, dec=0, format=fmt)
    return B.get(B.HIPS + "?" + urllib.parse.urlencode(q), timeout=600).read()


big = Image.open(io.BytesIO(fetch("CDS/P/Mellinger/color", 8192, "jpg"))).convert("RGB")
big.save(B.ROOT + "/img/sky.jpg", quality=92)
big.resize((4096, 2048), Image.LANCZOS).save(B.ROOT + "/img/sky_4k.jpg", quality=92, progressive=True)
big.resize((1024, 512), Image.LANCZOS).save(B.ROOT + "/img/sky_1k.jpg", quality=80)   # shown while the others load
ha = fits.open(io.BytesIO(fetch("CDS/P/Finkbeiner", 2048, "fits")))[0].data.astype(np.float32)
ha = np.nan_to_num(ha)
lo, hi = np.percentile(ha, [40, 99.7])
v = np.arcsinh(np.clip(ha - lo, 0, None) / (hi - lo) * 15) / np.arcsinh(15)
# hips2fits FITS rows run bottom to top
Image.fromarray((np.clip(v[::-1], 0, 1) * 255).astype(np.uint8), "L").save(B.ROOT + "/img/sky_ha.jpg", quality=90)
print("sky done", ha.shape, float(lo), float(hi))

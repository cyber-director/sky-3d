"""JWST pictures from official ESA/Webb releases, warped onto each object's north-up frame using the position, field
of view and rotation given on the release page, or, for releases whose page does not give them, from the copies of
Webb outreach pictures that CDS Strasbourg has already placed on the sky. Where Webb did not look, the usual photo
shows through, dimmed.
Writes img/<file>_jwst.jpg and marks the object in data/objects.json.
    python3 tools/jwst.py
"""
import io, json, math, os, sys, urllib.parse
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B
import press

SIZE, LEAST = 1024, 0.05          # output pixels; smallest share of the frame worth offering
# releases whose page gives position, field and rotation; one is used only if it really falls inside the object's frame
WEBB = {"SouthernRing": "weic2207b", "HorseheadNebula": "weic2411a", "M104": "weic2427a"}
CDS = ["CrabNebula", "RingNebula", "TarantulaNebula", "M51"]          # already placed on the sky by CDS
CDS_CREDIT = "NASA, ESA, CSA and STScI (ESA/Webb outreach picture, placed on the sky by CDS)"


def from_release(o, ident):
    """(picture, mask of where Webb looked, credit) warped onto the object's frame, or None."""
    info = press.read_page("webb", ident)
    reach = (info["w"] + info["h"]) / 2 / 60 / 2 + o["fov"] / 2          # degrees
    if math.hypot((info["ra"] - o["ra"]) * math.cos(math.radians(o["dec"])), info["dec"] - o["dec"]) > reach:
        return None
    src = press.fetch("webb", ident)
    square = (o["ra"], o["dec"], o["fov"])
    white = Image.new("RGB", src.size, (255, 255, 255))
    return press.warp(info, square, src, SIZE), press.warp(info, square, white, SIZE).convert("L"), info["credit"]


def from_cds(o):
    q = dict(hips="CDS/P/JWST/EPO", width=SIZE, height=SIZE, projection="TAN", coordsys="icrs", fov=o["fov"],
             ra=o["ra"], dec=o["dec"], format="png")
    im = Image.open(io.BytesIO(B.get(B.HIPS + "?" + urllib.parse.urlencode(q), timeout=600).read())).convert("RGBA")
    return im.convert("RGB"), im.getchannel("A"), CDS_CREDIT


def main():
    path = os.path.join(press.ROOT, "data", "objects.json")
    objs = json.load(open(path))
    for o in objs:
        ident = WEBB.get(o["file"])
        if not ident and o["file"] not in CDS:
            continue
        try:
            got = from_release(o, ident) if ident else from_cds(o)
            if not got:
                print(f"{o['file']}: {ident} is elsewhere on the sky", flush=True)
                continue
            pic, seen, credit = got
            share = sum(seen.histogram()[128:]) / SIZE ** 2
            if share < LEAST:
                print(f"{o['file']}: covers only {share:.0%} of the frame", flush=True)
                continue
            photo = Image.open(os.path.join(press.ROOT, "img", o["file"] + ".jpg")).convert("RGB").resize((SIZE, SIZE))
            Image.composite(pic, photo.point(lambda v: v * 0.3), seen).save(
                os.path.join(press.ROOT, "img", o["file"] + "_jwst.jpg"), quality=88, progressive=True)
            o["jwst"] = True
            o["jwstCredit"] = credit
            json.dump(objs, open(path, "w"), separators=(",", ":"), allow_nan=False)
            print(f"{o['file']}: covers {share:.0%}", flush=True)
        except Exception as err:
            print(f"{o['file']}: failed: {str(err)[:80]}", flush=True)


if __name__ == "__main__":
    main()

"""Cut the dust columns out of a release, so they can stand in front of the sky in 3D. Run with: python3 -I
Writes img/<file>_cut.png (black = sky, brighter = column, nearer), img/<file>_sky.jpg (the sky with the
columns painted over) and img/<file>_sky_<gas>.jpg. The outlines are traced by hand; the depth is a model."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv2
import numpy as np
from PIL import Image
import press

def mask_of(a, trace):
    m = np.full(a.shape[:2], cv2.GC_BGD, np.uint8)
    cv2.fillPoly(m, [np.array(trace["outline"], np.int32)], cv2.GC_PR_FGD)
    ring = cv2.dilate((m == cv2.GC_PR_FGD).astype(np.uint8), np.ones((41, 41)))
    m[(ring == 1) & (m == cv2.GC_BGD)] = cv2.GC_PR_BGD
    for line in trace["cores"]:
        cv2.polylines(m, [np.array(line, np.int32)], False, cv2.GC_FGD, 14)
    cv2.grabCut(a, m, None, np.zeros((1, 65)), np.zeros((1, 65)), 8, cv2.GC_INIT_WITH_MASK)
    fg = np.isin(m, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    _, lab, st, _ = cv2.connectedComponentsWithStats(fg)
    return (lab == 1 + st[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)


def main(name, file):
    src = press.source(name)
    w = 900
    small = src.resize((w, round(w * src.height / src.width)), Image.LANCZOS)
    a = np.array(small)[..., ::-1].copy()
    fg = mask_of(a, press.TRACE[name])

    # thickness: rounded towards the middle of each column
    d = cv2.distanceTransform(np.pad(fg, ((0, 1), (0, 0)), mode="edge"), cv2.DIST_L2, 5)[:fg.shape[0]]
    R = 0.06 * w
    rnd = np.sqrt(np.clip(1 - (1 - np.minimum(d, R) / R) ** 2, 0, 1)).astype(np.float32)
    cut = (fg * (64 + 191 * cv2.GaussianBlur(rnd, (0, 0), 3))).astype(np.uint8)
    press.place(name, Image.fromarray(cut).convert("RGB"), 1024).convert("L").save(os.path.join(press.ROOT, "img", file + "_cut.png"))

    # the sky behind: columns (with their bright rims) filled in from around them
    hole = cv2.dilate(fg, np.ones((17, 17))) * 255
    sky = Image.fromarray(cv2.inpaint(a, hole, 9, cv2.INPAINT_TELEA)[..., ::-1])
    sky = press.place(name, sky, 1024)
    sky.save(os.path.join(press.ROOT, "img", file + "_sky.jpg"), quality=90)
    # the same for each gas and for JWST, from their own pictures
    cut1 = np.array(Image.open(os.path.join(press.ROOT, "img", file + "_cut.png")))
    gone = cv2.dilate((cut1 > 30).astype(np.uint8) * 255, np.ones((19, 19)))
    for layer in list(press.SPLIT.get(name, {})) + ["jwst"]:
        p = os.path.join(press.ROOT, "img", f"{file}_{layer}.jpg")
        if os.path.exists(p):
            im = np.array(Image.open(p).resize((1024, 1024), Image.LANCZOS))
            Image.fromarray(cv2.inpaint(im, gone, 9, cv2.INPAINT_TELEA)).save(os.path.join(press.ROOT, "img", f"{file}_sky_{layer}.jpg"), quality=90)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

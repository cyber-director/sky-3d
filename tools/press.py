"""Official release pictures (ESA/Hubble, ESA/Webb, ESO), turned north-up so they line up with the sky.
Position, field of view and orientation are read from each release page."""
import html, json, math, os, re, urllib.error, urllib.request
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "raw", "press")
SITES = {"hubble": ("https://esahubble.org/images/{}/", "https://cdn.esahubble.org/archives/images/{}/{}.jpg"),
         "webb": ("https://esawebb.org/images/{}/", "https://cdn.esawebb.org/archives/images/{}/{}.jpg"),
         "eso": ("https://www.eso.org/public/images/{}/", "https://cdn.eso.org/images/{}/{}.jpg")}
PRESS = {"Pillars of Creation": ("hubble", "heic1501a"), "Mystic Mountain": ("hubble", "heic1007a"),
         "Carina Nebula": ("hubble", "heic0707a"), "Cosmic Cliffs": ("webb", "weic2205a"),
         "Cat's Eye Nebula": ("hubble", "heic0414a"), "Butterfly Nebula": ("hubble", "heic0910h"),
         "Tarantula Nebula": ("hubble", "heic1206a"), "Orion Nebula": ("hubble", "heic0601a"),
         "M43": ("hubble", "heic0601a"), "Lagoon Nebula": ("eso", "eso0936a"),
         "Omega Nebula": ("eso", "eso0925a"), "Trifid Nebula": ("eso", "eso0930a"),
         "Crab Nebula": ("hubble", "heic0515a"), "Ring Nebula": ("hubble", "heic1310a"), "Eagle Nebula": ("eso", "eso0926a"),
         "Horsehead Nebula": ("eso", "eso0202a"), "Bubble Nebula": ("hubble", "heic1608a"), "Helix Nebula": ("eso", "eso0907a"),
         "Eskimo Nebula": ("hubble", "heic9910a"), "Southern Ring": ("hubble", "opo9839a")}
CROP = {"M43": (83.880, -5.268, 0.17)}           # cut this view (ra, dec, degrees) out of a bigger release
# releases whose red, green and blue are each one gas filter
SPLIT = {"Pillars of Creation": {"ha": 1, "oiii": 2, "sii": 0}, "Mystic Mountain": {"ha": 1, "oiii": 2, "sii": 0}}
SIZE = 2048
# traced on the release scaled to 900 px wide: a generous outline, and lines that are certainly column
TRACE = {"Pillars of Creation": dict(
    outline=[[240,190],[300,135],[375,115],[430,150],[415,200],[360,215],[335,330],[350,380],[390,400],[385,440],[420,545],[450,480],[455,390],[475,320],[520,250],[555,245],[565,330],[545,430],[550,470],[600,440],[605,390],[650,395],[630,450],[660,550],[610,600],[595,700],[640,740],[650,840],[720,940],[200,940],[240,800],[245,720],[290,730],[260,690],[205,640],[200,560],[225,500],[230,420],[260,340],[230,310],[260,240]],
    cores=[[[300,190],[310,300],[285,420],[280,600],[300,750],[330,900]], [[530,290],[490,420],[480,560],[500,700],[450,880]], [[625,410],[620,500],[640,540]]])}


def _get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "sky3d"}), timeout=600).read()


def info(name):
    return read_page(*PRESS[name])


def read_page(site, ident):
    """Position, field of view, orientation and credit of one release page."""
    path = os.path.join(CACHE, ident + ".json")
    os.makedirs(CACHE, exist_ok=True)
    if not os.path.exists(path):
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", _get(SITES[site][0].format(ident)).decode("utf8", "ignore"))))
        h, m, s = map(float, re.search(r"Position \(RA\): (\d+) (\d+) ([\d.]+)", t).groups())
        sign, d, am, asec = re.search(r"Position \(Dec\): (-?)(\d+)° ?(\d+)' ([\d.]+)", t).groups()
        dec = (int(d) + int(am) / 60 + float(asec) / 3600) * (-1 if sign else 1)
        w, hh = map(float, re.search(r"Field of view: ([\d.]+) x ([\d.]+) arcminutes", t).groups())
        angle, side = re.search(r"Orientation: North is ([\d.]+)° (left|right) of vertical", t).groups()
        credit = re.search(r"Credit: (.{3,800}?) (?:Usage of|Id:|Type:|About the)", t)
        json.dump(dict(ra=(h + m / 60 + s / 3600) * 15, dec=dec, w=w, h=hh, north=float(angle) * (1 if side == "left" else -1),
                       credit=re.sub(r" ([,;.:)])", r"\1", credit.group(1).removesuffix(" More Information").strip()) if credit else site), open(path, "w"))
    return json.load(open(path))


def frame(name):
    """(ra, dec, fov in degrees) of the north-up square the app will show."""
    if name in CROP:
        return CROP[name]
    i = info(name)
    a = math.radians(i["north"])
    side = max(i["w"] * abs(math.cos(a)) + i["h"] * abs(math.sin(a)), i["w"] * abs(math.sin(a)) + i["h"] * abs(math.cos(a)))
    return i["ra"], i["dec"], round(side / 60, 4)


def source(name):
    return fetch(*PRESS[name])


def fetch(site, ident):
    path = os.path.join(CACHE, ident + ".jpg")
    if not os.path.exists(path):
        read_page(site, ident)
        try:
            b = _get(SITES[site][1].format("publicationjpg", ident))
        except urllib.error.HTTPError:                      # some releases only have the full-size file
            b = _get(SITES[site][1].format("large", ident))
        open(path + ".part", "wb").write(b)
        os.replace(path + ".part", path)
    Image.MAX_IMAGE_PIXELS = None
    return Image.open(path).convert("RGB")


def place(name, pic, size=SIZE):
    """Resample any picture on the release's own pixel grid into the north-up square. Outside it is black."""
    return warp(info(name), frame(name), pic, size)


def warp(i, square, pic, size):
    """Warp a picture with the position, scale and rotation of i into the north-up square (ra, dec, fov)."""
    ra, dec, fov = square
    out = fov * 60 / size                                    # arcmin per output pixel
    k = min(1.0, (i["w"] / pic.width) / out * 1.2)           # shrink first, so detail does not alias
    if k < 1:
        pic = pic.resize((round(pic.width * k), round(pic.height * k)), Image.LANCZOS)
    s = pic.width / i["w"]                                   # source pixels per arcmin
    a = math.radians(i["north"])
    n = (-math.sin(a), -math.cos(a))                         # north and east as pixel directions
    e = (n[1], -n[0])
    de, dn = (ra - i["ra"]) * math.cos(math.radians(i["dec"])) * 60, (dec - i["dec"]) * 60
    cx, cy = pic.width / 2 + s * (de * e[0] + dn * n[0]), pic.height / 2 + s * (de * e[1] + dn * n[1])
    m = s * out
    return pic.transform((size, size), Image.AFFINE,
                         (-m * e[0], -m * n[0], cx + m * size / 2 * (e[0] + n[0]),
                          -m * e[1], -m * n[1], cy + m * size / 2 * (e[1] + n[1])), resample=Image.BICUBIC)

# Sky in 3D

A three.js sky map of nebulae, three galaxies and the Pleiades. Click an object, fly in, turn it in 3D, switch gases on
and off and read its depth analysis. A static site with no build step.

Run locally: `python3 -m http.server`, then open the printed address.

Hosting: any static host works. For GitHub Pages: push, then Settings → Pages → Deploy from a branch → `main`, `/ (root)`.

## How much is measured
Gaia star distances are measurements. Gas depth is not: it is an estimate or an illustration, and each card says which.

| Objects | Shape |
|---|---|
| Pleiades | the nine main stars at their Gaia DR4 parallax distances, with error bars |
| Orion | brightness (a lit face glows as 1/r²), scaled by a star-to-cloud distance entered from memory, **not yet checked** |
| Other nebulae with a lighting star in the frame | the same rule, overall scale assumed |
| Pillars of Creation | hand-traced columns, one brightness trend each |
| Cosmic Cliffs | modelled cavity wall, ridge found from the picture's colours |
| Planetary nebulae, Crab | rounded near side |
| The rest | brighter gas raised |
| M31, M51, M104 | tilted thin disc; which edge is nearer is unknown |

## Layout
- `index.html`, `style.css`, `app.js` (sky, fly-in, controls), `views.js` (3D shapes), `gas.js` (gas layers),
  `analysis.js` (depth panel), `vendor/` (three.js 0.170)
- `data/` object list, depth grids, star lists (`data/gaia/` is the raw Gaia selection behind each nebula field)
- `img/` pictures
- `tools/` the scripts that make `data/` and `img/`

## Rebuilding
Needs numpy, scipy, astropy, Pillow and system OpenCV (for the Pillars cut-out). Downloads are cached in `raw/`, which is
not committed. Run in order:

1. `python3 tools/build_data.py` – catalogue, distances, Pleiades members
2. `python3 tools/probe.py` – which gas surveys cover each target
3. `python3 tools/build_nebulae.py` – pictures, gas layers, depth and stars
4. `python3 tools/build_sky.py` – whole-sky panorama and hydrogen map

`tools/depth.py` redoes only depth and stars; `press.py`, `pillars_fits.py` and `cutout.py` are used by step 3.

## Gases
Hydrogen (Hα), nitrogen (N II), oxygen (O III) and sulphur (S II). Each is brightened on its own, so compare shapes, not
strengths. "Hubble palette" maps sulphur to red, hydrogen to green, oxygen to blue.

## Distances
Gaia DR4 (+0.046 mas zero point, tentative, arXiv:2612.30241) where a star lights or sits in the object. Published values
for Veil (Fesen et al. 2021), Cat's Paw (Chibueze et al. 2014), Butterfly (Meaburn et al. 2008) and Little Dumbbell.
Otherwise the median of values in SIMBAD.

## Credits
Famous pictures: ESA/Hubble, ESA/Webb and ESO releases (CC BY 4.0; credit shown on each card). Whole sky: Mellinger
panorama (© Axel Mellinger). Hydrogen: Finkbeiner Hα. Gas filters: Hubble, VPHAS+, SuperCOSMOS, Northern Sky Narrowband
Survey. Other photos: DSS2, Pan-STARRS1. Survey data served by CDS Strasbourg. Catalogues: SIMBAD, OpenNGC (CC BY-SA 4.0),
ESA Gaia DR4. Drawn with three.js (MIT). Each source has its own reuse terms.

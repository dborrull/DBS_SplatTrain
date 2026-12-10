# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Image work for set photos in an HDR dataset, in a Nuke terminal (Non-commercial OK):

"C:/Program Files/Nuke17.1v1/Nuke17.1.exe" --nc -t tools/DBS_hdr_images.py <jobs.json>

jobs.json: {"ocio": {root knobs}, "preview": [[src, dst.png], ...], "undistort": [{...}, ...]}
- ocio: the shot script's colour management (dbs_colour.json in the dataset): set first.
- preview: any image -> 8-bit sRGB PNG (the OCIO role texture_paint), for COLMAP, which reads
  8-bit images only.
Every image is read with its colour space set, not the Read's default (in Nuke's ACES configs a
PNG/JPG defaults to the matte_paint role, which is not sRGB): EXR as scene_linear, the rest as
sRGB (texture_paint).
- undistort: {"src", "dst" (.exr), "dist": [f, cx, cy, k, w, h] (COLMAP SIMPLE_RADIAL),
  "pin": [f, cx, cy, w, h] (the PINHOLE camera COLMAP's image_undistorter gave the photo)}:
  the photo undistorted in float, the way image_undistorter does it, written as linear EXR in
  scene_linear (half float). A JPG/PNG/TIFF is read as sRGB, so it lands in scene_linear too,
  in scene_linear's gamut.

Nodes are reused (their knobs change per image): 6 Node objects, under Non-commercial's ~10.
"""

import json
import os
import sys

import nuke

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nuke"))
from dbs_splattrain import colour  # noqa: E402


def fwd(p):
    return p.replace("\\", "/")


def load(read, path, srgb):
    read["file"].fromUserText(fwd(path))
    read["colorspace"].setValue(colour.SCENE_LINEAR if path.lower().endswith(".exr") else srgb)


def main():
    with open(sys.argv[1]) as f:
        jobs = json.load(f)
    colour.set_root_ocio(nuke.root(), jobs.get("ocio", {}))     # the shot script's config
    print("DBS: OCIO config:", nuke.root()["OCIO_config"].value())
    read = nuke.nodes.Read()
    png = nuke.nodes.Write(file_type="png", channels="rgb")
    srgb = colour.pick_srgb(png["colorspace"].values())
    if srgb is None:
        sys.exit("DBS: no sRGB colour space in this OCIO config")
    png["colorspace"].setValue(srgb)
    png.setInput(0, read)
    for src, dst in jobs.get("preview", []):
        load(read, src, srgb)
        png["file"].setValue(fwd(dst))
        nuke.execute(png, 1, 1)
        print("DBS: preview %s" % dst)

    und = jobs.get("undistort", [])
    if not und:
        return
    # Output pixel (Nuke: x right, y up, centres at +0.5) -> COLMAP undistorted image coords
    # (y down) -> normalised -> SIMPLE_RADIAL -> distorted COLMAP coords -> STMap's 0-1 (y up).
    const = nuke.nodes.Constant(channels="rgb")
    expr = nuke.nodes.Expression()
    expr.setInput(0, const)
    for k in ("pf", "pcx", "pcy", "ph", "df", "dcx", "dcy", "dk", "dw", "dh"):
        expr.addKnob(nuke.Double_Knob(k, k))
    xn = "((x+0.5)-pcx)/pf"
    yn = "((ph-(y+0.5))-pcy)/pf"
    rad = "(1+dk*(%s*%s+%s*%s))" % (xn, xn, yn, yn)
    expr["expr0"].setValue("(df*%s*%s+dcx)/dw" % (xn, rad))
    expr["expr1"].setValue("(dh-(df*%s*%s+dcy))/dh" % (yn, rad))
    expr["expr2"].setValue("0")
    st = nuke.nodes.STMap(uv="rgb")
    st.setInput(0, read)
    st.setInput(1, expr)
    exr = nuke.nodes.Write(file_type="exr", channels="rgb")
    exr["colorspace"].setValue(colour.SCENE_LINEAR)
    exr["datatype"].setValue("16 bit half")
    exr.setInput(0, st)
    for i, j in enumerate(und):
        f, cx, cy, k, w, h = j["dist"]
        pf, pcx, pcy, pw, ph = j["pin"]
        fmt = "%d %d 1 DBS_photo_%d" % (int(pw), int(ph), i)
        nuke.addFormat(fmt)
        const["format"].setValue("DBS_photo_%d" % i)
        for key, v in (("pf", pf), ("pcx", pcx), ("pcy", pcy), ("ph", ph), ("df", f), ("dcx", cx),
                       ("dcy", cy), ("dk", k), ("dw", w), ("dh", h)):
            expr[key].setValue(float(v))
        load(read, j["src"], srgb)
        if read.width() != int(w) or read.height() != int(h):
            sys.exit("DBS: %s is %dx%d, COLMAP saw %dx%d" % (j["src"], read.width(), read.height(), w, h))
        exr["file"].setValue(fwd(j["dst"]))
        nuke.execute(exr, 1, 1)
        print("DBS: undistorted %s" % j["dst"])


main()

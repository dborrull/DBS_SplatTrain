# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Nuke side of DBS_SplatMatte: a matte of what FieldShapes hold in a splat.

'make matte' reads the FieldShapes on the red / green / blue inputs by name (Tcl: no Node objects,
for Nuke Non-commercial), writes a matte splat with Nuke's python.exe (tools/DBS_splat_matte.py,
about a second) and the node renders it through 'cam'."""

import glob
import json
import os
import re

import nuke

from . import splat_ply
from .nuke_ui import (SplatError, _finished, _fwd, _guard, _input_name, _lines, _log, _python, _root_path,
                      _run_async, _running, _set_status, _tail, _temp_dir, ROOT)
from .template import matte_template

TOOL = os.path.join(ROOT, "tools", "DBS_splat_matte.py")
CHANNELS = ("red", "green", "blue")
INPUTS = {"red": 1, "green": 2, "blue": 3}       # input 0 is cam
NUMBERS = ("radius", "height", "minor_radius", "top_radius")


def create_matte():
    """Paste a DBS_SplatMatte. With a DBS_SplatTrain node selected, it takes its splat and its
    camera."""
    splat, cam = "", None
    try:
        names = nuke.tcl("selected_nodes").split()
    except Exception:
        names = []
    for name in names:
        if nuke.exists(name + ".splat_file") and nuke.exists(name + ".trainer"):
            splat = nuke.tcl("value %s.splat_file" % name).strip()
            cam = _input_name(name, 1)
            break
    text = matte_template(_fwd(splat))
    text = text.replace("push $cut_paste_input\n", "push [node %s]\n" % cam if cam else "push 0\n", 1)
    path = os.path.join(_temp_dir(), "DBS_SplatMatte_node.nk")
    with open(path, "w") as f:
        f.write(text)
    nuke.nodePaste(path)


def _tcl(name, knob):
    """A knob's value at the current frame. '.knob.' because 'value Node.height' would be the
    node's picture height, not its 'height' knob."""
    return nuke.tcl("value %s.knob.%s" % (name, knob))


def _shape(name):
    """The FieldShape 'name' as the matte writer wants it (at the current frame)."""
    try:
        cls = nuke.tcl("class %s" % name)
    except Exception:
        cls = ""
    if cls != "FieldShape":
        raise SplatError("%s is a %s: connect a FieldShape (the one in the GeoDeletePoints' mask)."
                         % (name.split(".")[-1], cls or "node"))
    s = {"shape": _tcl(name, "shape"), "matrix": None}
    for k in NUMBERS:
        s[k] = float(_tcl(name, k))
    s["bounds"] = [float(v) for v in _tcl(name, "bounds").split()]
    s["point_a"] = [float(v) for v in _tcl(name, "point_a").split()]
    s["point_b"] = [float(v) for v in _tcl(name, "point_b").split()]
    from .splat_matte import matrix_from_rows
    try:
        s["matrix"] = matrix_from_rows(_tcl(name, "matrix"))
    except ValueError as e:
        raise SplatError("could not read the transform of %s: %s" % (name, e))
    return s


def _next_name(splat, node_name):
    """splat_30000.ply -> splat_30000_DBS_SplatMatte1_v<n>.ply, a new name each time (a GeoImport
    re-reads a file only when its path changes)."""
    root = os.path.splitext(splat)[0] + "_" + node_name + "_v"
    used = [int(m.group(1)) for m in (re.search(r"_v(\d+)\.ply$", f) for f in glob.glob(root + "*.ply")) if m]
    return "%s%d.ply" % (root, max(used + [0]) + 1)


@_guard
def make_matte(node):
    splat = node["splat_file"].value().strip()
    if not splat or not os.path.isfile(splat):
        raise SplatError("Pick the splat in 'splat' first (the .ply the render uses).")
    name = node.fullName()
    shapes, used = [], []
    for c in CHANNELS:
        src = _input_name(name, INPUTS[c])
        shapes.append(_shape(src) if src else None)
        if src:
            used.append("%s: %s" % (c, src.split(".")[-1]))
    if not any(shapes):
        raise SplatError("Connect a FieldShape to 'red' (the shape whose splats make the matte).")
    old = node["matte_file"].value().strip()
    dst = _next_name(splat, node.name())
    job = os.path.join(_temp_dir(), "DBS_SplatMatte_%s.json" % node.name())
    with open(job, "w") as f:
        json.dump({"src": splat, "dst": dst, "shapes": shapes}, f)
    log = os.path.join(_temp_dir(), "DBS_SplatMatte_%s.log" % node.name())
    _running(node, "Making the matte...", ", ".join(used), None, "making matte")

    def done(code, sec):
        if code != 0 or not os.path.isfile(dst):
            why = [l for l in _tail(log).splitlines() if l.startswith("DBS:")]
            _set_status(node, "<font color=orange>matte failed: %s</font>"
                        % _lines(why[-1][5:] if why else "see " + _fwd(log)), "matte failed")
            _log("matte failed:\n" + _tail(log))
            return
        node["matte_file"].setValue(_fwd(dst))
        _show(node)
        if old and old != _fwd(dst) and os.path.isfile(old) and re.search(r"_v\d+\.ply$", old):
            try:
                os.remove(old)                              # the previous matte of this node
            except OSError:
                pass
        said = [l for l in _tail(log).splitlines() if l.startswith("DBS: inside")]
        detail = said[-1][len("DBS: inside the shapes: "):].split(", in ")[0] if said else ""
        _finished(node, "matte ready: %s" % detail, "matte")

    _run_async(node, _python() + [TOOL, job], log, done)


def _show(node):
    """The node renders 'matte' when it holds an existing file."""
    path = node["matte_file"].value().strip()
    ok = bool(path) and os.path.isfile(path)
    target = _root_path(node.fullName().rpartition(".")[0], node.name() + ".DBS_Matte")
    if ok and nuke.exists(target):
        try:
            if nuke.tcl("value %s.file" % target) != path:
                nuke.knob(target + ".file", path)
        except Exception as e:
            _log("could not update %s: %s" % (target, e))
    node["dbs_ready"].setValue(ok)
    _info(node)


def _info(node):
    for file_knob, info_knob in (("splat_file", "splat_info"), ("matte_file", "matte_info")):
        path = node[file_knob].value().strip()
        if not path:
            text = " "
        elif not os.path.isfile(path):
            text = "<font color=orange>file not found</font>"
        else:
            text = "<small>%s</small>" % splat_ply.describe(path)
        node[info_knob].setValue(text)


def matte_knob_changed(node, knob):
    name = knob.name()
    if name == "matte_file":
        _show(node)
    elif name in ("splat_file", "showPanel"):
        _info(node)

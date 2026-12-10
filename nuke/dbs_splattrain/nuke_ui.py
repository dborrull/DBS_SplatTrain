# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Nuke side of DBS_SplatTrain: the node's buttons.

Nuke Non-commercial allows 10 Python Node objects per session, so every button works from the
node it belongs to (nuke.thisNode()) and reaches everything else by name (Tcl and knob paths).
The heavy work runs in separate processes, so Nuke stays usable:
  export: a Nuke terminal (`-t`) runs tools/DBS_export_shot.py on the saved script
  train:  Postshot (postshot-cli.exe), Spirula (spirula.exe) or Brush (brush_app.exe) trains on
          the exported dataset
  proxy:  Nuke's python.exe runs tools/DBS_decimate_splat.py (a lighter copy for the viewer)
Their progress is shown under the buttons and in the node's label."""

import glob
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import nuke

from . import colour, dataset, postshot, spirula, splat_ply
from .colour import SRGB_ROLE
from .template import node_template

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXPORTER = os.path.join(ROOT, "tools", "DBS_export_shot.py")
DEFAULT_BRUSH = os.path.join(ROOT, "bin", "brush-v0.3.0", "brush_app.exe")
DECIMATOR = os.path.join(ROOT, "tools", "DBS_decimate_splat.py")
PHOTO_ADDER = os.path.join(ROOT, "tools", "DBS_add_photos.py")
DEFAULT_COLMAP = os.path.join(ROOT, "bin", "colmap-4.2.1", "bin", "colmap.exe")
PASSTHROUGH = ("Dot", "NoOp", "PostageStamp")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0      # CREATE_NO_WINDOW
PROGRESS_EXPORTS = 20      # Brush writes this many .ply during training: they show the progress

_jobs = {}                 # node full name -> running subprocess.Popen
_stopped = set()           # node full names whose job 'stop' killed: their on_done is skipped


class SplatError(Exception):
    pass


def _log(msg):
    print("[DBS_SplatTrain] %s" % msg)


def _fwd(p):
    return p.replace("\\", "/")


# ---- node creation ------------------------------------------------------------------------

NO_TRAINER = ("No trainer found: run install.bat in the DBS_SplatTrain folder (it gets Spirula and "
              "Brush), or install Postshot Studio. Their paths are in the Settings tab.")


def create_node():
    brush = DEFAULT_BRUSH if os.path.isfile(DEFAULT_BRUSH) else ""
    colmap = DEFAULT_COLMAP if os.path.isfile(DEFAULT_COLMAP) else ""
    ps = postshot.find_cli()
    sp = spirula.bundled(ROOT)
    trainer = "Postshot" if ps else ("Spirula" if sp else "Brush")
    status = "" if (brush or ps or sp) else "<font color=orange>%s</font>" % _lines(NO_TRAINER)
    text = node_template(_fwd(brush), SRGB_ROLE, *_script_range(), colmap=_fwd(colmap),
                         postshot=ps, status=status, spirula=sp, trainer=trainer)
    path = os.path.join(_temp_dir(), "DBS_SplatTrain_node.nk")
    with open(path, "w") as f:
        f.write(text)
    nuke.nodePaste(path)


def _script_range():
    """(first, last) of Project Settings, read through Tcl (no Node object)."""
    try:
        return int(nuke.tcl("value root.first_frame")), int(nuke.tcl("value root.last_frame"))
    except Exception:
        return 0, 0


def _temp_dir():
    import tempfile
    return tempfile.gettempdir()


# ---- reading the graph by name (no Node objects) ------------------------------------------

# ---- the programs: checked before a step starts, with what to do -------------------------

def _brush_path(node):
    return node["brush"].value().strip() or DEFAULT_BRUSH


def _postshot_path(node):
    cli = node["postshot"].value().strip() if "postshot" in node.knobs() else ""
    return cli or postshot.find_cli()


def _spirula_path(node):
    exe = node["spirula"].value().strip() if "spirula" in node.knobs() else ""
    return exe or spirula.bundled(ROOT)


def _colmap_path(node):
    return node["colmap"].value().strip() or DEFAULT_COLMAP


def _check_trainer(node):
    if _trainer(node) == "Postshot":
        cli = _postshot_path(node)
        if not cli or not os.path.isfile(cli):
            raise SplatError("Postshot not found. Install Postshot (its command line needs a Studio "
                             "licence) and set 'postshot' in the Settings tab, or pick Spirula or Brush as "
                             "the trainer.")
    elif _trainer(node) == "Spirula":
        exe = _spirula_path(node)
        if not exe or not os.path.isfile(exe):
            raise SplatError("Spirula not found. Run install.bat in the DBS_SplatTrain folder and say yes "
                             "to Spirula, or set 'spirula' in the Settings tab.")
    elif not os.path.isfile(_brush_path(node)):
        raise SplatError("Brush not found (%s). Run install.bat in the DBS_SplatTrain folder, or set "
                         "'brush' in the Settings tab." % _fwd(_brush_path(node)))


def _hdr(node):
    return "hdr" in node.knobs() and bool(node["hdr"].value())


def _check_hdr(node):
    """HDR trains only with Spirula, and on the shot's frames only (photos are sRGB JPGs)."""
    if not _hdr(node):
        return
    if _trainer(node) != "Spirula":
        raise SplatError("HDR (EXR) trains only with Spirula: pick Spirula as the trainer, or turn HDR off.")
    if _photos_dir(node):
        raise SplatError("HDR does not take set photos yet: clear 'photos folder', or turn HDR off.")


def _n_images(data):
    return len(glob.glob(os.path.join(data, "images", "*.png")) +
               glob.glob(os.path.join(data, "images", "*.exr")))


def _check_colmap(node):
    if _photos_dir(node) and not os.path.isfile(_colmap_path(node)):
        raise SplatError("COLMAP not found (%s): it places the set photos. Run install.bat and say yes "
                         "to COLMAP, or set 'colmap' in the Settings tab, or clear 'photos folder'."
                         % _fwd(_colmap_path(node)))


def _disabled(name):
    try:
        return nuke.tcl("value %s.disable" % name) in ("1", "true")
    except Exception:
        return False


def _input_name(node_name, i):
    """Full name of input i of a node, through Dots, or None."""
    try:
        name = nuke.tcl("full_name [input %s %d]" % (node_name, i))
    except Exception:
        return None
    for _ in range(20):
        if not name or name == "0":
            return None
        try:
            cls = nuke.tcl("class %s" % name)
        except Exception:
            return None
        if cls not in PASSTHROUGH:
            return name
        try:
            name = nuke.tcl("full_name [input %s 0]" % name)
        except Exception:
            return None
    return None


def _work_dir(node):
    d = node["work_dir"].value().strip()
    if d:
        return d
    try:
        script = nuke.scriptName()
    except Exception:
        raise SplatError("Save the script first: the export reads it from disk.")
    return _fwd(os.path.join(os.path.dirname(script), "DBS_SplatTrain", node.name()))


def _set_status(node, text, state=None):
    def _do():
        try:
            node["status"].setValue(text)
            if state is not None:
                node["dbs_state"].setValue(state)
        except Exception:
            pass            # the node was deleted
    if threading.current_thread() is threading.main_thread():
        _do()
    else:
        nuke.executeInMainThread(_do)


RUN_COLOUR = "#f0b030"      # a step running: amber, big
DONE_COLOUR = "#8fd08f"     # finished: green


def _bar(pct, width=24):
    k = int(round(max(0, min(100, pct)) * width / 100.0))
    return u"\u2588" * k + u"\u2591" * (width - k)


def _running(node, title, detail="", pct=None, state=None):
    """A step running, easy to see: big amber title, a progress bar when the % is known, the
    detail (time, what it is doing) under it."""
    html = '<font size=4 color="%s"><b>%s</b></font>' % (RUN_COLOUR, title)
    if pct is not None:
        html += '<br><font color="%s">%s</font>  <b>%d%%</b>' % (RUN_COLOUR, _bar(pct), pct)
    if detail:
        html += "<br>" + detail
    _set_status(node, html, state)


def _finished(node, text, state=None):
    _set_status(node, '<font size=4 color="%s"><b>%s</b></font>' % (DONE_COLOUR, text), state)


def _busy(node):
    p = _jobs.get(node.fullName())
    return p is not None and p.poll() is None


def _tail(path, n=12):
    try:
        with open(path, "r", errors="replace") as f:
            lines = [l.rstrip() for l in f if l.strip()]
        return "\n".join(lines[-n:])
    except OSError:
        return ""


def _run_async(node, cmd, log_path, on_done, on_poll=None):
    """Start cmd without a console window, its output to log_path; on_done(code, seconds) runs in
    Nuke's main thread when it ends; on_poll(seconds) runs in the waiting thread every 5 s.
    It runs in the log's folder: Brush writes its GPU autotune cache to target/ in its working
    folder, and Nuke's own (Program Files) is read-only, so Brush would crash on start."""
    log = open(log_path, "w")
    _log(subprocess.list2cmdline(cmd))
    p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                         cwd=os.path.dirname(log_path))
    key = node.fullName()
    _jobs[key] = p
    _stopped.discard(key)
    t0 = time.time()

    def _wait():
        while p.poll() is None:
            time.sleep(5)
            if on_poll is not None and p.poll() is None:
                on_poll(time.time() - t0)
        log.close()
        code, sec = p.returncode, time.time() - t0
        if key in _stopped:                  # stopped by hand: 'stopped' stays, no 'failed'
            _stopped.discard(key)
            return
        nuke.executeInMainThread(lambda: on_done(code, sec))

    threading.Thread(target=_wait, daemon=True).start()


def _guard(fn):
    def wrapper(node, *a, **k):
        try:
            if _busy(node):
                raise SplatError("Busy: wait for the current step to finish, or press stop.")
            return fn(node, *a, **k)
        except SplatError as e:
            _set_status(node, "<font color=orange>%s</font>" % _lines(str(e)))
            nuke.message("DBS_SplatTrain:\n" + str(e))
    wrapper.__name__ = fn.__name__
    return wrapper


def _lines(text):
    """A long message on several lines in the panel (a Text knob does not wrap)."""
    return re.sub(r"([.:]) (?=[A-Z])", r"\1<br>", text)


def _minutes(sec):
    return "%.1f min" % (sec / 60.0) if sec >= 60 else "%d s" % sec


# ---- 1. export ----------------------------------------------------------------------------

def _swapped(log):
    """', 23 blurry ones swapped' from the export log's 'skip blurry frames' line, else ''."""
    try:
        with open(log) as f:
            for line in f:
                m = re.search(r"skip blurry frames: (\d+) of", line)
                if m:
                    return ", %s blurry ones swapped" % m.group(1)
    except OSError:
        pass
    return ""


def _start_export(node, then=None):
    name = node.fullName()
    plate, cam = _input_name(name, 0), _input_name(name, 1)
    points, mask = _input_name(name, 2), _input_name(name, 3)
    if not plate or not cam:
        raise SplatError("Connect the plate to 'plate' and the tracked camera to 'cam'.")
    for what, n in (("plate", plate), ("cam", cam), ("points", points), ("mask", mask)):
        if n and _disabled(n):
            raise SplatError("The node on '%s' (%s) is disabled: enable it, or disconnect it." % (what, n))
    try:
        script = nuke.scriptName()
    except Exception:
        raise SplatError("Save the script first: the export reads it from disk.")
    if nuke.modified():
        nuke.scriptSave()                     # the export reads the script from disk
    out = _work_dir(node)
    data = os.path.join(out, "dataset")
    if os.path.isdir(data):
        shutil.rmtree(data)                   # no frames left over from an earlier export
    if not os.path.isdir(out):
        os.makedirs(out)
    cmd = [nuke.EXE_PATH] + (["--nc"] if nuke.env.get("nc") else []) + [
        "-t", EXPORTER, script, plate, cam, data, "--step=%d" % max(1, int(node["step"].value()))]
    first, last = int(node["first"].value()), int(node["last"].value())
    if first:
        cmd.append("--first=%d" % first)
    if last:
        cmd.append("--last=%d" % last)
    if points:
        cmd.append("--points=%s" % points)
    if mask:
        cmd.append("--mask=%s" % mask)
    if "skip_blurry" in node.knobs() and node["skip_blurry"].value():
        cmd.append("--sharpest")
    if _hdr(node):
        cmd.append("--hdr")
    log = os.path.join(out, "export.log")
    step = max(1, int(node["step"].value()))
    expected = len(range(first, last + 1, step)) if first and last >= first else 0
    skip = "skip_blurry" in node.knobs() and node["skip_blurry"].value()
    _running(node, "Exporting frames and cameras...", "starting Nuke in the background", 0 if expected else None,
             "exporting")

    def poll(sec):
        n = _n_images(data)
        m = len(glob.glob(os.path.join(data, "masks", "*")))
        if m:
            what = "masks: %d%s" % (m, " / %d" % expected if expected else "")
            pct = 100 * m // expected if expected else None
        else:
            what = "frames: %d%s" % (n, " / %d" % expected if expected else "")
            if not n and skip:
                what = "measuring sharpness to skip blurry frames"
            pct = (100 * n // expected if expected else None) if n else (0 if expected else None)
        _running(node, "Exporting frames and cameras...", "%s, %s" % (what, _minutes(sec)),
                 min(100, pct) if pct is not None else None, "exporting")

    def done(code, sec):
        n = _n_images(data)
        ok = code == 0 and n > 0 and os.path.isfile(os.path.join(data, "sparse", "0", "images.bin"))
        if not ok:
            why = [l[5:] for l in _tail(log, 40).splitlines() if l.startswith("DBS: ") and "?" in l]
            _set_status(node, "<font color=orange>export failed: %s</font>"
                        % (why[-1] if why else "see " + _fwd(log)), "export failed")
            _log("export failed:\n" + _tail(log))
            return
        swapped = _swapped(log)
        _finished(node, "exported %d frames in %s%s" % (n, _minutes(sec), swapped), "exported %d frames" % n)
        try:
            if _photos_dir(node):
                _start_photos(node, then)            # the photos, then 'then'
            elif then is not None:
                then(node)
        except SplatError as e:
            _set_status(node, "<font color=orange>%s</font>" % e)

    _run_async(node, cmd, log, done, poll)


# ---- set photos (COLMAP) ------------------------------------------------------------------

def _photos_dir(node):
    """The 'photos' folder (a file picked in it counts as its folder), or '' (frames only)."""
    if "photos_dir" not in node.knobs():
        return ""
    d = node["photos_dir"].value().strip()
    if d and os.path.isfile(d):
        d = os.path.dirname(d)
    return d.rstrip("/\\")


def _start_photos(node, then=None):
    photos = _photos_dir(node)
    if not os.path.isdir(photos):
        raise SplatError("Photos folder not found: %s" % photos)
    _check_colmap(node)
    colmap = _colmap_path(node)
    out = _work_dir(node)
    data = os.path.join(out, "dataset")
    cmd = _python() + [PHOTO_ADDER, data, photos, "--colmap=%s" % colmap]
    log = os.path.join(out, "photos.log")
    _running(node, "Placing the photos with COLMAP...", "a few minutes", None, "placing photos")

    def poll(sec):
        last = [l for l in _tail(log, 40).splitlines() if l.startswith("DBS:")]
        step = last[-1][5:] if last else "starting"
        _running(node, "Placing the photos with COLMAP...", "%s, %s" % (step, _minutes(sec)), None,
                 "placing photos")

    def done(code, sec):
        text = _tail(log, 400)
        placed = re.search(r"photos placed: (\d+) of (\d+)", text)
        if code != 0 or not placed:
            why = [l[5:] for l in text.splitlines() if l.startswith("DBS:")]
            _set_status(node, "<font color=orange>photos failed: %s (see %s)</font>"
                        % (why[-1] if why else "error", _fwd(log)), "photos failed")
            _log("photos failed:\n" + _tail(log))
            return
        _finished(node, "photos placed: %s of %s in %s" % (placed.group(1), placed.group(2), _minutes(sec)),
                    "%s photos" % placed.group(1))
        if then is not None:
            try:
                then(node)
            except SplatError as e:
                _set_status(node, "<font color=orange>%s</font>" % e)

    _run_async(node, cmd, log, done, poll)


@_guard
def export(node):
    _check_hdr(node)
    _check_colmap(node)                       # the photos follow the export
    _start_export(node)


# ---- 2. train -----------------------------------------------------------------------------

def _trainer(node):
    return node["trainer"].value() if "trainer" in node.knobs() else "Brush"


def _trained(node, path, steps, sec, then, who):
    """A training ended with 'path': show it, clear the old proxy, then 'then'."""
    node["splat_file"].setValue(_fwd(path))
    if "proxy_file" in node.knobs():
        node["proxy_file"].setValue("")       # a proxy of the previous splat
    _show(node)
    _finished(node, "trained %d steps with %s in %s" % (steps, who, _minutes(sec)), "trained")
    if then is not None:
        try:
            then(node)
        except SplatError as e:
            _set_status(node, "<font color=orange>%s</font>" % e)


def _start_train(node, then=None):
    out = _work_dir(node)
    data = os.path.join(out, "dataset")
    if not os.path.isfile(os.path.join(data, "sparse", "0", "images.bin")):
        raise SplatError("Nothing exported yet: press '1. export' first.")
    _check_hdr(node)
    linear = dataset.images_colour(data).get("images") == "linear"
    if linear != _hdr(node):
        raise SplatError("The exported frames are %s, but HDR is %s: press '1. export' again."
                         % ("linear EXR" if linear else "sRGB PNG", "on" if _hdr(node) else "off"))
    if _trainer(node) == "Postshot":
        return _start_train_postshot(node, out, data, then)
    if _trainer(node) == "Spirula":
        return _start_train_spirula(node, out, data, then)
    _check_trainer(node)
    brush = _brush_path(node)
    steps = max(100, int(node["steps"].value()))
    exports = os.path.join(out, "splats")
    if not os.path.isdir(exports):
        os.makedirs(exports)
    for old in glob.glob(os.path.join(exports, "progress_*.ply")):
        os.remove(old)
    every = max(1, steps // PROGRESS_EXPORTS)
    cmd = [brush, data, "--total-steps", str(steps), "--export-every", str(every),
           "--export-path", exports, "--export-name", "progress_{iter}.ply",
           "--eval-every", str(10 ** 9), "--max-resolution", str(int(node["max_res"].value()))]
    max_splats, sh = _splat_knobs(node)
    if max_splats > 0:
        cmd += ["--max-splats", str(max_splats)]
    cmd += ["--sh-degree", str(sh)]
    log = os.path.join(out, "train.log")
    _running(node, "Training with Brush...", "starting", 0, "training 0%")

    def poll(sec):
        done_iters = [int(m.group(1)) for m in
                      (re.search(r"progress_(\d+)\.ply$", f) for f in os.listdir(exports)) if m]
        it = max(done_iters) if done_iters else 0
        for i in done_iters:                 # keep only the newest: each one can be 100 MB
            if i < it:
                try:
                    os.remove(os.path.join(exports, "progress_%d.ply" % i))
                except OSError:
                    pass
        pct = 100 * it // steps
        if it:
            left = ", about %s left" % _minutes(sec * (steps - it) / float(it))
        else:
            left = ", first estimate at %d%%" % (100 // PROGRESS_EXPORTS)
        _running(node, "Training with Brush...", "%d / %d steps, %s%s" % (it, steps, _minutes(sec), left),
                 pct, "training %d%%" % pct)

    def done(code, sec):
        final = os.path.join(exports, "progress_%d.ply" % steps)
        if code != 0 or not os.path.isfile(final):
            _set_status(node, "<font color=orange>training failed: see %s</font>" % _fwd(log), "training failed")
            _log("training failed:\n" + _tail(log))
            return
        name = os.path.join(exports, "splat_%d.ply" % steps)
        if os.path.exists(name):
            os.remove(name)
        os.rename(final, name)
        for f in glob.glob(os.path.join(exports, "progress_*.ply")):
            os.remove(f)
        _trained(node, name, steps, sec, then, "Brush")

    _run_async(node, cmd, log, done, poll)


def _splat_knobs(node):
    """(max splats, 0 = the trainer's own limit; SH degree 0-3), for every trainer. Nodes made
    before these knobs: no limit, degree 3, as they trained then."""
    knobs = node.knobs()
    max_splats = max(0, int(node["max_splats"].value())) if "max_splats" in knobs else 0
    sh = int(node["sh_degree"].value()) if "sh_degree" in knobs else 3
    return max_splats, min(3, max(0, sh))


def _start_train_postshot(node, out, data, then=None):
    """Postshot Studio's command line on the same dataset (see postshot.py for what was checked).
    Its progress is read from the log, where it rewrites one line."""
    _check_trainer(node)
    cli = _postshot_path(node)
    steps = max(1000, int(node["steps"].value()))
    max_splats, sh = _splat_knobs(node)
    knobs = node.knobs()
    photo_comp = bool(node["photo_comp"].value()) if "photo_comp" in knobs else False
    profile = node["ps_profile"].value() if "ps_profile" in knobs else "Splat3"
    aa = bool(node["anti_aliasing"].value()) if "anti_aliasing" in knobs else False
    exports = os.path.join(out, "splats")
    if not os.path.isdir(exports):
        os.makedirs(exports)
    name = os.path.join(exports, "splat_postshot_%d.ply" % steps)
    part = os.path.join(exports, "splat_postshot_%d_training.ply" % steps)  # the old splat stays
    if os.path.exists(part):                                                # until this one ends
        os.remove(part)
    cmd = postshot.command(cli, data, part, steps, int(node["max_res"].value()),
                           max(1000, max_splats) if max_splats > 0 else 0, photo_comp, profile, aa, False, sh)
    log = os.path.join(out, "train.log")
    _running(node, "Training with Postshot...", "starting (it reads the images first)", 0, "training 0%")

    def poll(sec):
        pct, left = postshot.progress(log)
        _running(node, "Training with Postshot...", "%s%s" % (_minutes(sec),
                 ", about %s left" % left if left else ""), pct, "training %d%%" % pct)

    def done(code, sec):
        if code != 0 or not os.path.isfile(part):
            text = postshot.log_text(log)
            lic = re.search(r"(?i)licen[cs]e|activation|login", text)
            why = "Postshot Studio licence needed (its command line)" if lic else "see %s" % _fwd(log)
            _set_status(node, "<font color=orange>training failed: %s</font>" % why, "training failed")
            _log("training failed:\n" + text[-1500:])
            return
        try:
            os.replace(part, name)
        except OSError as e:                 # e.g. the old one open elsewhere: keep the new name
            _log("could not rename %s: %s" % (part, e))
            name_ok = part
        else:
            name_ok = name
        _trained(node, name_ok, steps, sec, then, "Postshot")

    _run_async(node, cmd, log, done, poll)


def _start_train_spirula(node, out, data, then=None):
    """Spirula Studio on the same dataset (see spirula.py for what was checked). It writes a run
    folder; the splat is moved out of it as splat_spirula_<steps>.ply when training ends, so the
    old splat stays until the new one is done."""
    _check_trainer(node)
    exe = _spirula_path(node)
    steps = max(100, int(node["steps"].value()))
    max_splats, sh = _splat_knobs(node)
    exports = os.path.join(out, "splats")
    if not os.path.isdir(exports):
        os.makedirs(exports)
    gamut = dataset.images_colour(data).get("gamut") if _hdr(node) else None
    kind = "spirula" + (colour.HDR_TAG if gamut else "")    # splat_spirula_hdr_<steps>.ply: linear colours
    run = "%s_%d_training" % (kind, steps)
    if os.path.isdir(os.path.join(exports, run)):
        shutil.rmtree(os.path.join(exports, run), ignore_errors=True)
    cmd = spirula.command(exe, data, exports, run, steps, int(node["max_res"].value()), max_splats, sh,
                          hdr_gamut=gamut)
    log = os.path.join(out, "train.log")
    who = "Spirula (HDR)" if gamut else "Spirula"
    _running(node, "Training with %s..." % who, "starting (it reads the images first)", 0, "training 0%")

    def poll(sec):
        pct, left = spirula.progress(log)
        _running(node, "Training with %s..." % who, "%s%s" % (_minutes(sec),
                 ", about %s left" % left if left else ""), pct, "training %d%%" % pct)

    def done(code, sec):
        part = spirula.result(exports, run)
        if code != 0 and os.path.isfile(part) and spirula.completed(exports, run):
            _log("Spirula exited with code %d after the training completed: splat kept" % code)
            code = 0
        if code != 0 or not os.path.isfile(part):
            _set_status(node, "<font color=orange>training failed: see %s</font>" % _fwd(log), "training failed")
            _log("training failed:\n" + spirula.log_text(log)[-1500:])
            return
        name = os.path.join(exports, "splat_%s_%d.ply" % (kind, steps))
        try:
            os.replace(part, name)
        except OSError as e:                 # e.g. the old one open elsewhere: use it where it is
            _log("could not move %s: %s" % (part, e))
            name = part
        else:
            shutil.rmtree(os.path.join(exports, run), ignore_errors=True)
        _trained(node, name, steps, sec, then, who)

    _run_async(node, cmd, log, done, poll)


@_guard
def train(node):
    _start_train(node)


# ---- showing the splat --------------------------------------------------------------------

def _show(node):
    """The node shows the splat as soon as 'splat' holds an existing file (after training, a .ply
    picked by hand, or a proxy): no load button. Without one, the plate passes through."""
    path = node["splat_file"].value().strip()
    node["dbs_loaded"].setValue(bool(path) and os.path.isfile(path))
    if node["dbs_loaded"].value():
        _apply_splat(node)
    update_info(node)


def _load(node):
    """The '3. load' button of nodes made before 0.1.0's automatic loading."""
    path = node["splat_file"].value().strip()
    if not path:
        found = sorted(glob.glob(os.path.join(_work_dir(node), "splats", "splat_*.ply")), key=os.path.getmtime)
        if not found:
            raise SplatError("No splat yet: train first, or pick a .ply in 'splat'.")
        path = _fwd(found[-1])
        node["splat_file"].setValue(path)
    if not os.path.isfile(path):
        raise SplatError("File not found: %s" % path)
    _show(node)
    _set_status(node, "loaded %s" % os.path.basename(path), "splat loaded")


@_guard
def load(node):
    _load(node)


# ---- 3D setup -----------------------------------------------------------------------------

def _nk_quote(s):
    return '"%s"' % s.replace("\\", "/").replace('"', '\\"')


@_guard
def create_3d(node):
    """Paste GeoImport (the splat) -> SplatRender (through the node's camera) -> OCIOColorSpace
    (sRGB -> scene_linear) to the right of the node, so the splat can be edited in 3D (Field
    nodes, GeoDeletePoints between GeoImport and SplatRender). Connects by 'push [node ...]'
    and pastes with nothing selected: no Node objects besides this one."""
    path = _active_splat(node)[0]
    if not path or not os.path.isfile(path):
        raise SplatError("No splat to put in 3D: train and load first, or pick a .ply in 'splat'.")
    name = node.fullName()
    parent = name.rpartition(".")[0]
    geo = "DBS_Splat3D"
    i = 0
    while nuke.exists(_root_path(parent, geo)):   # its own name, so 'use proxy' can find it
        i += 1
        geo = "DBS_Splat3D%d" % i
    cam = _input_name(name, 1)
    try:
        x, y = int(float(nuke.tcl("value %s.xpos" % name))), int(float(nuke.tcl("value %s.ypos" % name)))
    except Exception:
        x, y = 0, 0
    text = """%(cam)sset N_cam [stack 0]
 GeoImport {
  inputs 0
  file %(file)s
  label "splat from %(node)s\\nedit here (Field nodes, GeoDeletePoints)"
  name %(geo)s
  xpos %(x)d
  ypos %(y0)d
 }
set N_scene [stack 0]
push $N_scene
push $N_cam
push 0
 SplatRender {
  inputs 3
  name DBS_SplatRender
  xpos %(x)d
  ypos %(y1)d
 }
 OCIOColorSpace {
  in_colorspace %(srgb)s
  out_colorspace scene_linear
  label "splat colours are %(what)s"
  name %(geo)s_colour
  xpos %(x)d
  ypos %(y2)d
 }
""" % dict(cam="push [node %s]\n" % cam if cam else "push 0\n", node=node.name(),
           file=_nk_quote(path), geo=geo,
           srgb=colour.splat_colorspace(path), what="linear" if colour.splat_is_linear(path) else "sRGB",
           x=x + 250, y0=y - 120, y1=y - 20, y2=y + 30)
    tmp = os.path.join(_temp_dir(), "DBS_SplatTrain_3d.nk")
    with open(tmp, "w") as f:
        f.write(text)
    # A button runs inside the Group: paste next to the node, in its parent (root or a group).
    nuke.tcl("in %s {source {%s}}" % (parent or "root", _fwd(tmp)))
    if "dbs_3d" in node.knobs():
        full = (parent + "." if parent else "") + geo
        node["dbs_3d"].setValue(" ".join(node["dbs_3d"].value().split() + [full]))
    _set_status(node, "3D setup created next to the node: %s" % geo)


def _root_path(parent, name):
    """'root.Group1.Name': names that resolve the same from inside a group (where buttons run)."""
    return "root." + (parent + "." if parent else "") + name


# ---- proxy and info -----------------------------------------------------------------------

def _python():
    """Nuke's own python.exe (next to Nuke.exe), else Nuke in terminal mode."""
    exe = os.path.join(os.path.dirname(nuke.EXE_PATH), "python.exe" if sys.platform == "win32" else "python3")
    return [exe] if os.path.isfile(exe) else [nuke.EXE_PATH, "-t"]


def _proxy_count(node):
    size = node["proxy_size"].value()
    if size == "custom":
        return max(1000, int(node["proxy_custom"].value()))
    return splat_ply.PRESETS[size]


@_guard
def make_proxy(node):
    src = node["splat_file"].value().strip()
    if not src or not os.path.isfile(src):
        raise SplatError("No splat to make a proxy of: train and load first, or pick a .ply in 'splat'.")
    keep = _proxy_count(node)
    try:
        total = splat_ply.count(src)
    except (OSError, splat_ply.PlyError) as e:
        raise SplatError(str(e))
    if keep >= total:
        raise SplatError("The splat has {:,} splats: a {:,} proxy would not be lighter.".format(total, keep))
    out = splat_ply.decimated_name(src, keep)
    cmd = _python() + [DECIMATOR, src, "--keep=%d" % keep, "--out=%s" % out]
    log = os.path.join(os.path.dirname(src), "proxy.log")
    _running(node, "Making a {:,}-splat proxy...".format(keep), "a few seconds", None, "making proxy")

    def done(code, sec):
        if code != 0 or not os.path.isfile(out):
            _set_status(node, "<font color=orange>proxy failed: see %s</font>" % _fwd(log), "proxy failed")
            _log("proxy failed:\n" + _tail(log))
            return
        node["proxy_file"].setValue(_fwd(out))
        node["use_proxy"].setValue(True)
        _show(node)
        _finished(node, "proxy written in %s: %s" % (_minutes(sec), os.path.basename(out)), "proxy ready")

    _run_async(node, cmd, log, done)


def _info(path):
    path = path.strip()
    if not path:
        return " "
    if not os.path.isfile(path):
        return "<font color=orange>file not found</font>"
    return "<small>%s</small>" % splat_ply.describe(path)


def update_info(node):
    """Splat count and size of 'splat' and 'proxy' under them (reads only the .ply header)."""
    for file_knob, info_knob in (("splat_file", "splat_info"), ("proxy_file", "proxy_info")):
        if info_knob in node.knobs():
            node[info_knob].setValue(_info(node[file_knob].value()))


def _active_splat(node):
    """(path, is the proxy): the proxy when 'use proxy' is on and it exists, else 'splat'."""
    if "use_proxy" in node.knobs() and node["use_proxy"].value():
        proxy = node["proxy_file"].value().strip()
        if proxy and os.path.isfile(proxy):
            return proxy, True
    return node["splat_file"].value().strip(), False


def _apply_splat(node):
    """Put the active splat in the node's GeoImport and in its 3D setups. A new path is enough
    for a GeoImport to re-read it; pressing its 'reload' would fail while the viewer renders
    ("I'm already executing something else"). By name only: no Node objects."""
    path, proxy = _active_splat(node)
    parent = node.fullName().rpartition(".")[0]
    inside = _root_path(parent, node.name())
    targets = [(inside + ".DBS_Splat", inside + ".DBS_FromSRGB")]
    if "dbs_3d" in node.knobs():
        targets += [("root." + t, "root." + t + "_colour") for t in node["dbs_3d"].value().split()]
    cs = colour.splat_colorspace(path)       # sRGB, or scene_linear for an HDR splat
    for t, c in targets:
        if not nuke.exists(t):
            continue
        try:
            if nuke.tcl("value %s.file" % t) != path:
                nuke.knob(t + ".file", path)
            if nuke.exists(c) and nuke.tcl("value %s.in_colorspace" % c) != cs:
                nuke.knob(c + ".in_colorspace", cs)
        except Exception as e:
            _log("could not update %s: %s" % (t, e))
    if "dbs_mode" in node.knobs():
        node["dbs_mode"].setValue("proxy" if proxy else "")


def knob_changed(node, knob):
    name = knob.name()
    if name in ("splat_file", "proxy_file", "use_proxy"):
        _show(node)
    elif name == "proxy_size":
        node["proxy_custom"].setVisible(knob.value() == "custom")
    elif name == "trainer":
        _trainer_knobs(node)
    elif name == "showPanel":
        update_info(node)
        node["proxy_custom"].setVisible(node["proxy_size"].value() == "custom")
        _trainer_knobs(node)


def _trainer_knobs(node):
    """Postshot's own knobs show only when it is the trainer; HDR only with Spirula."""
    on = _trainer(node) == "Postshot"
    for k in ("grp_postshot", "grp_postshot_end", "div_postshot", "ps_profile", "anti_aliasing", "photo_comp"):
        if k in node.knobs():
            node[k].setVisible(on)
    if "hdr" in node.knobs():
        node["hdr"].setVisible(_trainer(node) == "Spirula")


# ---- all, stop ----------------------------------------------------------------------------

@_guard
def run_all(node):
    _check_trainer(node)                      # before the export: no minutes lost
    _check_hdr(node)
    _check_colmap(node)
    _start_export(node, then=_start_train)      # training shows the splat when it ends


def stop(node):
    p = _jobs.get(node.fullName())
    if p is None or p.poll() is not None:
        _set_status(node, "nothing running")
        return
    _stopped.add(node.fullName())
    p.kill()
    _set_status(node, '<font size=4 color=orange><b>stopped</b></font>', "stopped")


# ---- menu ---------------------------------------------------------------------------------

ICON = "DBS_SplatTrain.png"   # next to DBS_SplatTrain.py (in the plugin path), + @2x
MATTE_ICON = "DBS_SplatMatte.png"


def install_menu():
    """DBS_SplatTrain and DBS_SplatMatte under the DBS button in the Nodes toolbar (with David's
    other tools), and in Nodes > 3D."""
    cmd = "import DBS_SplatTrain; DBS_SplatTrain.create_node()"
    matte = "import DBS_SplatTrain; DBS_SplatTrain.create_matte()"
    tb = nuke.menu("Nodes").findItem("DBS") or nuke.menu("Nodes").addMenu("DBS", icon=ICON)
    tb.addCommand("DBS_SplatTrain", cmd, icon=ICON)
    tb.addCommand("DBS_SplatMatte", matte, icon=MATTE_ICON)
    nuke.menu("Nodes").addMenu("3D").addCommand("DBS_SplatTrain", cmd, icon=ICON)
    nuke.menu("Nodes").addMenu("3D").addCommand("DBS_SplatMatte", matte, icon=MATTE_ICON)

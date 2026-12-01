# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Spirula Studio as the trainer: its command line and its progress (plain Python).

Spirula Studio (github.com/harry7557558/spirula-studio, GPL-3.0, free) is a separate program:
install.bat downloads it into bin/, and the node only runs spirula.exe, as it runs Brush.
Checked with v2026.11.27 on the exported park dataset (80 frames, 30000 steps, 300000 splats):
11.2 min on an RTX 4060 Ti (Postshot about 5, Brush about 20), sharper than Postshot, and the
masked lamppost came out clean.
- it reads the dataset's folders as they are: images/, sparse/0 (the track cameras and the
  tracker points as the starting splats) and masks/ (black = ignored, white = kept, as in Brush);
- --scene-center none keeps the track's world (its scene_transform.json is the identity);
- --disable-viewer 1: otherwise it serves a web viewer on port 7007 and keeps running after
  training;
- --calib-correction off, --use-calib-warp 0: by default it refines the cameras' calibration
  (and warps it on a 9x9 grid), so the splat fits its corrected cameras and, rendered through the
  track camera in Nuke, lands up to ~4 px off in the corners. Measured on 10 held-out park frames
  (2026-12-01): 19.0 dB / SSIM 0.58 with it off, 18.0 dB / 0.48 with it on, Postshot 18.0 / 0.47.
  Its per-image exposure and colour (ppisp, bilateral grid) stay on: off was not better;
- it trains on every image (eval_mode 'all': nothing held out);
- it writes its own log to <dataset>/logs, and the run to <output prefix>/<run name>/<run name>.ply
  (with a .tar checkpoint, config.json and scene_transform.json beside it).
It also reads EXR in float and can train linear (HDR) splats (preset 'hdr', ACEScg): not used yet,
the export writes sRGB PNGs.
"""

import glob
import os
import re

VERSION = "2026.11.27"


def bundled(root):
    """spirula.exe in the repo's bin/ (the newest spirula-* folder), or ''."""
    found = sorted(glob.glob(os.path.join(root, "bin", "spirula-*", "spirula.exe")))
    return found[-1].replace("\\", "/") if found else ""


def command(exe, data, out_dir, run_name, steps, max_res, max_splats, sh_degree=3):
    """The spirula train command for an exported dataset. The splat lands in
    out_dir/run_name/run_name.ply. max_splats 0 = Spirula's own limit (1000000)."""
    cmd = [exe, "train", "3dgs", "--lang", "en", "--data", data,
           "--output-dir-prefix", out_dir, "--output-dir-name", run_name,
           "--num-iterations", str(int(steps)),
           "--scene-center", "none", "--disable-viewer", "1",
           "--calib-correction", "off", "--use-calib-warp", "0",
           "--max-resolution", str(int(max_res)),
           "--sh-degree", str(min(3, max(0, int(sh_degree))))]
    if max_splats > 0:
        cmd += ["--cap-max", str(int(max_splats))]
    return cmd


def result(out_dir, run_name):
    return os.path.join(out_dir, run_name, run_name + ".ply")


_STEP = re.compile(r"step\s+(\d+)/(\d+)\s+\(\s*(\d+)%\).*?ETA ([0-9:]+)")


def progress(log_path):
    """(percent, 'remaining' text or '') from the end of a spirula train log."""
    try:
        with open(log_path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 4096))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return 0, ""
    m = _STEP.findall(text)
    if not m:
        return 0, ""
    pct, eta = int(m[-1][2]), m[-1][3]
    h, mi, s = (int(x) for x in (eta.split(":") + ["0", "0"])[:3])
    sec = h * 3600 + mi * 60 + s
    left = ("%d min" % round(sec / 60.0)) if sec >= 90 else ("%d s" % sec)
    return pct, left


def log_text(log_path):
    """The log without its step lines, to show what went wrong."""
    try:
        with open(log_path, "rb") as f:
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    lines = [l.strip() for l in re.split(r"[\r\n]+", text)]
    return "\n".join(l for l in lines if l and not l.startswith("step "))

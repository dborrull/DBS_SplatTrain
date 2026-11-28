# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Postshot (Jawset) as the trainer: the postshot-cli command line and its progress (plain Python).

Needs Postshot Studio: its command line, postshot-cli.exe, does not run on the free licence.
Checked with Postshot v1.1.69 on the exported datasets:
- it reads the dataset's folders as they are: images/, sparse/0 (the track cameras and the tracker
  points as the starting splats) and masks/;
- masks: black = ignored, as in Brush ('occluders' mode), so the export's masks work unchanged.
  Images without a mask (set photos) are trained whole;
- --no-recenter-points keeps the track's world: the splat lines up with the camera, as Brush's;
- Postshot makes many small, opaque splats (883k in 3000 steps on the park shot, Brush 327k in
  30000), so a decimated proxy leaves holes: the number of splats is capped while training instead
  (--max-num-splats), which Postshot spreads well.
Options in the node's Postshot section: profile (Splat3, Splat MCMC, Splat ADC), anti-aliasing
(on by default: the sharpest on the park shot), photometric compensation. The sky model
(--create-sky-model) is left out of the node: on the park shot it added streaks at the top edges
and blurred the buildings; tools/DBS_train_postshot.py --sky still has it.
"""

import os
import re

DEFAULT_CLI = "C:/Program Files/Jawset Postshot/bin/postshot-cli.exe"
PROFILES = ("Splat3", "Splat MCMC", "Splat ADC")


def find_cli():
    """postshot-cli.exe in its usual place, or ''."""
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramW6432", ""), "C:/Program Files"):
        if base:
            p = os.path.join(base, "Jawset Postshot", "bin", "postshot-cli.exe")
            if os.path.isfile(p):
                return p.replace("\\", "/")
    return ""


def command(cli, data, out_ply, steps, max_res, max_splats, photo_comp=False, profile="Splat3",
            anti_aliasing=False, sky=False, sh_degree=3):
    """The postshot-cli train command for an exported dataset. steps: training steps (Postshot
    counts in thousands: 30000 -> 30); max_splats: number of splats (Postshot: thousands; 0 =
    Postshot's own limit; the 'Splat ADC' profile has no cap and ignores it)."""
    cmd = [cli, "train", "-i", os.path.join(data, "images"), os.path.join(data, "sparse", "0")]
    masks = os.path.join(data, "masks")
    if os.path.isdir(masks) and os.listdir(masks):
        cmd += ["--import-masks", masks, "--mask-mode", "occluders"]
    if profile not in PROFILES:
        profile = "Splat3"
    cmd += ["-p", profile, "--no-recenter-points",
            "-s", str(max(1, int(round(steps / 1000.0)))),
            "--max-image-size", str(int(max_res)),
            "--max-sh-degree", str(min(3, max(0, int(sh_degree)))),
            "--photo-comp", "true" if photo_comp else "false",
            "--anti-aliasing", "true" if anti_aliasing else "false"]
    if max_splats > 0:
        cmd += ["--max-num-splats", str(max(1, int(round(max_splats / 1000.0))))]
    if sky:
        cmd += ["--create-sky-model"]
    cmd += ["--export-splat", out_ply]
    return cmd


def log_text(log_path):
    """A postshot-cli log without its progress line (rewritten with carriage returns), to show
    what went wrong."""
    try:
        with open(log_path, "rb") as f:
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    lines = [l.strip() for l in re.split(r"[\r\n]+", text)]
    return "\n".join(l for l in lines if l and not l.startswith("Training Radiance Field"))


_PCT = re.compile(r"Training Radiance Field: (\d+)%")
_LEFT = re.compile(r"Remaining: ([^,]+),")


def progress(log_path):
    """(percent, 'remaining' text or '') from the end of a postshot-cli log. It rewrites one line
    with carriage returns, so the last match in the file is the newest."""
    try:
        with open(log_path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 4096))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return 0, ""
    pct = _PCT.findall(text)
    left = _LEFT.findall(text)
    return (int(pct[-1]) if pct else 0), (left[-1].strip() if left else "")

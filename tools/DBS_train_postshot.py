# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Train an exported dataset with Postshot (Studio licence) and time it (plain Python).

python tools/DBS_train_postshot.py <dataset_dir> [--steps 30000] [--max-splats 300000]
    [--max-resolution 1920] [--photo-comp] [--profile "Splat MCMC"] [--anti-aliasing] [--sky]
    [--postshot "C:/Program Files/Jawset Postshot/bin/postshot-cli.exe"]

Writes <dataset_dir>_exports/splat_postshot_<steps>[_mcmc|_adc][_aa][_sky].ply, in the track's
world (as Brush's).
"""

import argparse
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nuke"))
from dbs_splattrain import postshot  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--steps", type=int, default=30000)
    ap.add_argument("--max-splats", type=int, default=300000)
    ap.add_argument("--max-resolution", type=int, default=1920)
    ap.add_argument("--photo-comp", action="store_true")
    ap.add_argument("--profile", default="Splat3", choices=postshot.PROFILES)
    ap.add_argument("--anti-aliasing", action="store_true")
    ap.add_argument("--sky", action="store_true")
    ap.add_argument("--sh-degree", type=int, default=3)
    ap.add_argument("--postshot", default=postshot.find_cli() or postshot.DEFAULT_CLI)
    a = ap.parse_args()
    data = os.path.abspath(a.dataset)
    export = data.rstrip("\\/") + "_exports"
    if not os.path.isdir(export):
        os.makedirs(export)
    tag = {"Splat MCMC": "_mcmc", "Splat ADC": "_adc"}.get(a.profile, "")
    tag += ("_aa" if a.anti_aliasing else "") + ("_sky" if a.sky else "")
    ply = os.path.join(export, "splat_postshot_%d%s.ply" % (a.steps, tag))
    cmd = postshot.command(a.postshot, data, ply, a.steps, a.max_resolution, a.max_splats, a.photo_comp,
                           a.profile, a.anti_aliasing, a.sky, a.sh_degree)
    print("DBS:", subprocess.list2cmdline(cmd))
    t0 = time.time()
    res = subprocess.run(cmd, cwd=export)
    print("DBS: Postshot exit %d in %.1f min" % (res.returncode, (time.time() - t0) / 60.0))
    print("DBS: %s %s" % (ply, "OK" if os.path.isfile(ply) else "missing"))
    sys.exit(res.returncode)


if __name__ == "__main__":
    main()

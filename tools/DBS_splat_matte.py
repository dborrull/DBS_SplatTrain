# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Write a matte splat (plain Python 3; the DBS_SplatMatte node runs it with Nuke's python.exe).

python tools/DBS_splat_matte.py job.json

job.json: {"src": splat.ply, "dst": matte.ply, "shapes": [shape or null, ...]} with up to three
shapes (red, green, blue), each the FieldShape's parameters and its "matrix" (16 floats,
column-major). See nuke/dbs_splattrain/splat_matte.py.
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nuke"))
from dbs_splattrain import splat_matte, splat_ply  # noqa: E402


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1]) as f:
        job = json.load(f)
    t0 = time.time()
    try:
        counts, total = splat_matte.write_matte(job["src"], job["dst"], job["shapes"])
    except (OSError, ValueError, splat_ply.PlyError) as e:
        sys.exit("DBS: %s" % e)
    inside = ", ".join("%s %d" % (c, n) for c, n, s in zip(("red", "green", "blue"), counts, job["shapes"]) if s)
    print("DBS: inside the shapes: %s of %d splats, in %.1f s -> %s" % (inside, total, time.time() - t0, job["dst"]))


if __name__ == "__main__":
    main()

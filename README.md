![DBS_SplatTrain: Gaussian splats from your camera track, in Nuke](docs/images/banner_v3.jpg)

# DBS_SplatTrain

By David Borrull, VFX compositor. MIT licence (see LICENSE). Provisional name.

Nuke node: train a Gaussian splat from a shot that is already tracked in
Nuke, and bring it back aligned with the track camera.

```
Nuke     render every Nth frame (+ masks of what moves), CameraTracker camera per frame,
         tracker point cloud -> COLMAP binary (sparse/0) or transforms.json
  -> Postshot, Spirula or Brush (separate process, command line) trains the splat -> .ply
  -> Nuke 17 splat node, in the track's world
```

## Install

Requirements: **Nuke 17** (its splat nodes, GeoImport and SplatRender; Non-commercial works),
**Windows**, a trainer (Postshot Studio, Spirula or Brush, below) and a GPU that runs it (tested on an
NVIDIA RTX 4060 Ti, 8 GB). Nothing to install in Python: the node uses Nuke's own. Only tested
on Windows so far.

**Quick install:** get DBS_SplatTrain (step 1 below), then double-click **`install.bat`** in its
folder. It adds the node to Nuke's `menu.py` (keeping a copy of the old one as
`menu.py.bak_DBS_SplatTrain`, and never adding it twice), offers to download the free trainer
Spirula Studio (88 MB) into `bin/`, then asks about Brush v0.3.0 (159 MB, the fallback: say no
unless Spirula does not run on your machine) and COLMAP (only for set photos). It runs with Nuke 17's
own Python, found in `C:/Program Files/Nuke17*`. Restart Nuke and you are done.
**`uninstall.bat`** takes the lines out of `menu.py` again (lines you added by hand are left
alone; it tells you which they are). Spirula, Brush and COLMAP stay in `bin/` until you delete the folder.

**Trainer.** The node runs one of three trainers, whichever is installed:
[Postshot](https://www.jawset.com/) (needs a **Studio** licence: the free one does not run its
command line), [Spirula Studio](https://github.com/harry7557558/spirula-studio) or
[Brush](https://github.com/ArthurBrussee/brush) (both free and open source). Install Postshot as
usual: the node finds its command line, `postshot-cli.exe`, in `C:/Program Files/Jawset Postshot/bin`
(or set it in the **Settings** tab, `postshot`). `install.bat` gets Spirula for you, and Brush
if you want it too (for example if Spirula does not run on your machine).

Or by hand:

1. **Get DBS_SplatTrain.** On GitHub, **Code > Download ZIP** (or the zip of a release) and
   unzip it anywhere, e.g. `C:/nuke_tools/DBS_SplatTrain`. Or
   `git clone https://github.com/dborrull/DBS_SplatTrain`.
2. **Get a trainer.** Spirula: from the [Spirula Studio v2026.11.27 release](https://github.com/harry7557558/spirula-studio/releases/tag/v2026.11.27),
   download `spirula-2026.11.27-windows-vulkan-x86_64.zip` (88 MB) and unzip it so that the
   program ends up at `DBS_SplatTrain/bin/spirula-2026.11.27/spirula.exe` (or set the node's
   **Settings** tab, `spirula`). Only if Spirula does not run on your machine, Brush v0.3.0: from the [Brush v0.3.0 release](https://github.com/ArthurBrussee/brush/releases/tag/v0.3.0),
   download `brush-app-x86_64-pc-windows-msvc.zip` (159 MB) and unzip it so that the program ends
   up at `DBS_SplatTrain/bin/brush-v0.3.0/brush_app.exe`. Elsewhere works too: set its path in the
   node's **Settings** tab (`brush`).
   Optional, only for set photos: from the [COLMAP 4.2.1 release](https://github.com/colmap/colmap/releases/tag/4.2.1),
   download `colmap-x64-windows-cuda.zip` (415 MB, NVIDIA; `nocuda` otherwise) and unzip it into
   `DBS_SplatTrain/bin/colmap-4.2.1/` (so that `bin/colmap-4.2.1/bin/colmap.exe` exists), or set
   the node's **Settings** tab (`colmap`).
3. **Tell Nuke where it is.** Open (or create) `menu.py` in your `.nuke` folder
   (`C:/Users/<you>/.nuke/menu.py` on Windows) and add, with your own path:

   ```python
   nuke.pluginAddPath("C:/nuke_tools/DBS_SplatTrain/nuke")
   import DBS_SplatTrain
   DBS_SplatTrain.install_menu()
   ```

4. **Restart Nuke.** The node is in the Nodes toolbar under **DBS > DBS_SplatTrain** (and in
   **3D**).

Use Brush v0.3.0: later versions changed their command line (see Brush notes below).

## Use

<p>
  <img src="docs/images/panel_training.png" width="49%" alt="The panel while Postshot trains: progress bar and time left">
  <img src="docs/images/panel.png" width="49%" alt="The panel after training: the splat loaded">
</p>

1. Connect the plate to `plate`, the tracked camera to `cam`, the CameraTracker's point cloud to
   `points` (CameraTrackerPointCloud or, in the new 3D system, GeoCameraTrackerPoints) and, if something moves, a roto of it (alpha) to `mask`. The plate must be
   undistorted (the cameras are pinhole).
2. Save the script: the export reads it from disk (the node saves it again if it has changes).
3. Press **Export + Train**. Progress shows under the buttons and in the node's label;
   Nuke stays usable. `stop` ends the current step.
4. When training ends, the node outputs the splat rendered through `cam`, in the working colour
   space (`show splat` off: the plate passes through). There is no load button: the node shows
   whatever `.ply` is in `splat`, so picking one by hand shows it too.

**skip blurry frames** (in the **advanced** group, on by default): in each group of N frames, the export takes the sharpest
one instead of the first, so frames with motion blur from fast camera moves stay out of the
training. The sharpness is measured on edges, so it only compares frames next to each other
(a checked tablecloth is "sharper" than a white wall). It adds about 30 s for 400 frames.

### Set photos

Still photos of the set (sharper than the video, from other places) can train together with the
frames: put them in a folder and set it in **photos folder** (the folder, or any photo in it; subfolders are left out). After the export, COLMAP places them in the
track's world without moving the track cameras, the dataset gets the photos it could place (the
status says e.g. `photos placed: 35 of 49`) and COLMAP's denser points, and training uses both.
Placing them takes a few minutes (2.5 min for 140 frames and 49 photos on an RTX 4060 Ti).

- Shoot the photos with one lens (all the same zoom), ideally the same light and exposure as the
  video: Brush does not even out exposure, so darker photos make the splat a bit darker there.
- Each photo needs enough in common with the video or other photos. A close-up of a cushion
  alone is not placed; take a wider one of the same place first.
- Photos are not masked: keep moving things out of them.
- JPG, PNG, TIFF or EXR. COLMAP reads 8-bit images only, so Nuke makes 8-bit sRGB copies of
  EXRs for it (a Nuke terminal, in the script's OCIO config). An EXR photo is read as
  `scene_linear`: export it that way (from DaVinci Resolve, for example, in the same colour
  space as the plate). With **HDR** on, every placed photo is undistorted by Nuke in float and
  trained as linear EXR, so EXR photos keep their highlights; JPGs come in as linear too, but
  clipped at 1.
- In a first indoor test (15 s phone video, 49 photos, 35 placed), video + photos was 1.5 to
  2.5 dB better on the track frames, with less motion-blur smear and sharper detail; the splat
  was about 4 times bigger (650k splats) and took twice as long to train.

### Trainer: Postshot, Spirula or Brush

**trainer** picks the program that trains the splat, on the same dataset (frames, track cameras,
tracker points, masks, set photos), and the splat comes back the same way, in the track's world.

New nodes pick Postshot when `postshot-cli.exe` is found, else Spirula, else Brush; change it
in **trainer** at any time.

- **Postshot** (needs Postshot Studio). A closed **postshot options** group shows, only for it:
  - **profile**: Splat3 (Postshot's default), Splat MCMC (spreads the splats another way) or
    Splat ADC (the classic method; no cap, so it ignores max splats).
  - **anti-aliasing** (off by default): Nuke's SplatRender has no anti-aliasing filter. It widens
    every splat a little but does not lower its opacity to match, so a splat trained with
    anti-aliasing renders in Nuke with its small splats bigger and more opaque than trained. Turn it
    on only if the splat will be rendered in a program that applies anti-aliasing.
  - **photo compensation**: evens out exposure between frames and set photos.
- **Spirula** (free, open source; `install.bat` gets it). The node runs it with its
  calibration correction off: on (Spirula's default), it refines the cameras while training, so
  its splat fits those cameras instead of the track's and lands up to ~4 px off in the corners in
  Nuke. Only Spirula shows **HDR (EXR)**, in **advanced** (see Colour).
- **Brush** (free, open source; `install.bat` gets it if you say yes): for example if Spirula
  does not run on your machine.

For every trainer:

- **max splats**: the most splats training may create (300000 by default, light in the viewer;
  1000000+ for the finest detail; 0 = the trainer's own limit). Postshot makes many small splats,
  so a proxy made afterwards leaves holes: cap them here instead.
- **SH degree**: how much a splat's colour changes with the viewing angle (shine, reflections).
  3 is full; 0 is one colour per splat, about 4 times lighter, fine for background splats.

Or step by step: **1. export** (frames every N, cameras, tracker points, then the photos if any), **2. train**. Files go to `work folder` (Settings tab), by default
`<script folder>/DBS_SplatTrain/<node name>/`: `dataset/`, `splats/splat_<steps>.ply`,
`export.log`, `train.log` (with photos also `colmap/` and `photos.log`).

The export takes about 1 min for 80 frames at 1920x1080 (RTX 4060 Ti). Training takes from a
few minutes to half an hour, depending on the trainer, the GPU, the number of frames and steps.

The node outputs an image, so the splat itself is not in the 3D viewer. **create 3D setup** puts
it next to the node as GeoImport -> SplatRender (through the same camera) -> OCIOColorSpace, to
see and edit it in 3D: e.g. to remove part of it, a GeoDeletePoints between GeoImport and
SplatRender with a FieldShape in its mask.

![The node with a roto on 'mask', and the 3D setup next to it](docs/images/graph.png)

![Left: the plate. Right: the trained splat in Nuke's 3D viewer](docs/images/viewer.jpg)

A mask is for things that move: Brush ignores those pixels and learns the background from the
frames where it is visible. It does not remove a static object (e.g. a lamppost masked in every
frame): nothing is learned behind it, and a soft ghost stays where it was. Delete that in the 3D
setup, or clean the plate in 2D before training.

### Matte: DBS_SplatMatte

A matte of what a FieldShape holds in the splat, through the track camera: e.g. the tree you
deleted with a GeoDeletePoints, to treat it in 2D. **DBS > DBS_SplatMatte** (select the
DBS_SplatTrain node first: it takes its splat and connects its camera). Connect the FieldShape
(the one in the GeoDeletePoints' mask) to `red` and press **make matte** (about a second).

It renders the splat itself, with the splats inside the shape white and all the others opaque
black: whatever stands in front of the shape (a bench before the tree) cuts the matte, and the
edges are as soft as the splat. It holds exactly the splats that GeoDeletePoints deletes
(checked against it for every shape: sphere, ellipsoid, box, cylinder, cone, torus, line segment,
plane, with any transform).

- Output: the matte in `red` and in alpha. `green` and `blue` take two more FieldShapes, one
  matte per channel.
- The shapes are read at the current frame: press **make matte** again after moving one.
- The matte splat goes next to the splat (`splat_30000_DBS_SplatMatte1_v1.ply`, one colour per
  splat, about 4 times lighter); a new one replaces the node's previous one.

Without the node: SplatRender can also output a position pass and normals (`position_channels`,
`normal_channels`), so a P-matte (a PMask gizmo, for example) on them works too, and for solid
things (a bench, a wall) it is enough. Those passes keep one position per pixel, the front one,
so on soft, see-through things (leaves, grass, edges) the matte can come out noisy or hard;
DBS_SplatMatte picks the splats in 3D and keeps the splat's own soft edges there.

### Proxy

Under `splat` the panel shows how many splats it has and the file size. A splat of 300k splats or
more makes the 3D viewer slow: **make proxy** writes a lighter copy next to it with the size as a
suffix (`splat_30000_500k.ply`, never over the original), keeping the most visible splats
(opacity x area). Sizes: 500k, 100k or custom. **use proxy** swaps it in, in the node and in
the 3D setups it made, and the node's label says `proxy`: renders use it too, so turn it off for
the final render. It takes under a second for 300k splats; 100k keeps the picture
but loses the finest detail (grass).

The proxy knobs are on nodes created from this version on: older nodes keep working without them.

### Colour

Brush learns from sRGB PNGs. The export writes the plate through the OCIO role `texture_paint`
(sRGB in Nuke's default and ACES configs) and the node turns the rendered splat back from it to
`scene_linear`, so it matches the plate in any working space. 8-bit sRGB clips at 1: sky, lamps
and reflections above it come out flat in the splat.

**HDR (EXR)**, Spirula only (in **advanced**): the export writes the plate as linear EXR (half
float) in `scene_linear`, and Spirula trains a linear splat in the same gamut (ACEScg in Nuke's
ACES configs, linear Rec.709 in nuke-default). It comes back in `scene_linear` with no
conversion, and it can hold values above 1, but strong highlights come out lower than in the
plate (see below). Its file is `splat_spirula_hdr_<steps>.ply`; the `_hdr` in
the name is how the node and its 3D setups know not to turn it back from sRGB.

- Set the plate's Read to the right colour space first (camera log, ACES, linear...): the plate
  must look right in the viewer before the export.
- Turning HDR on or off needs a new export.
- Spirula keeps the images in RAM for it (about 1 GB per 40 frames at 1920x1080): with its disk
  cache, v2026.11.27 crashes on exit after an EXR training (the splat is written first).
- Checked on the park shot (a phone clip, so nothing above 1): same colours as the sRGB path,
  within 2 %.
- Highlights, checked on a backlit Nikon ZR shot (ACEScg EXR from DaVinci Resolve, 28 % of the
  pixels above 1, sky median 4.2; a short test: 10 frames from a fixed camera, 5000 steps): mid
  tones come back right, but the sky came back at a median of 1.1 (2.0 at the brightest). Part
  of it is Spirula's per-image brightness correction (bilateral grid), which takes up highlights
  while training: with it off the sky reached 1.5. Not yet checked with more steps or a moving
  camera. So HDR keeps more than 8-bit sRGB (which stops at 1), but not the plate's full range.

### Command line

The node runs these; they also work by hand:

```
"C:/Program Files/Nuke17.1v1/Nuke17.1.exe" --nc -t tools/DBS_export_shot.py shot.nk Read1 Camera1 work/shot ^
    --points=CameraTrackerPointCloud1 --mask=Roto1 --first=1001 --last=1100 --step=2 --sharpest
python tools/DBS_train_brush.py work/shot --steps 7000
python tools/DBS_train_postshot.py work/shot --steps 30000 --max-splats 300000
```

`--sharpest` is `skip blurry frames`. It runs `tools/DBS_frame_sharpness.py` in a second Nuke
terminal, which also works on its own (`<script> <plate> --first=F --last=L --out=sharpness.json`).

Set photos by hand, after an export (Nuke's own `python.exe` works):

```
python tools/DBS_add_photos.py work/shot photos_folder --colmap=bin/colmap-4.2.1/bin/colmap.exe
```

- Write options as `--step=2`: Nuke takes a loose number on its command line as a frame range.
- Non-square pixels (e.g. 1280x1080 at 1.5) are stretched to square (1920x1080).
- Do not leave a `.ply` inside the dataset folder: Brush uses it as the initial splat.

### Nuke Non-commercial

Python may touch only 10 nodes per session, so the buttons work from their own node and reach
the rest by name; the export runs in a separate Nuke terminal.

## Planned

Not in the node yet:

- **Even out the photos' exposure** with Brush too (with Postshot: `photo compensation`).

## Brush notes (v0.3.0)

- Formats: COLMAP (checked first) and nerfstudio transforms.json. The exporter writes COLMAP
  binary.
- Masks: `masks/<image name>.*` (black = ignored in the loss), or image alpha (then the splat is
  trained to match the transparency). v0.3.0 has no `--invert-masks`.
- Initial splats: COLMAP points3D, `ply_file_path` in transforms.json, or any `.ply` in the
  dataset; random otherwise.
- Brush keeps the dataset's world: no recentring or rescaling (`tests/synthetic_brush.py`).
- v0.3.0 bug: any image file under 16 KB fails the whole load with "early eof". Masks are
  written as PNG with under 1 % of noise to
  stay above it (v0.3.0 does not read TIFF).
- Training flag is `--total-steps` (later versions: `--total-train-iters`).

## Tests

`python tests/test_dataset.py` (plain Python), and `python tests/synthetic_brush.py work/synth`
(numpy, Pillow, Brush: trains a synthetic box and checks the splat lands on it, about 20 s).

`python tools/DBS_decimate_splat.py splat.ply --keep=100000` makes a proxy by hand.
`python tools/make_icon.py` and `python tools/make_banner.py` redraw the icon and the banner.

## Uses

- [Postshot](https://www.jawset.com/) by Jawset (commercial, Studio licence) trains the splats,
  when installed.
- [Spirula Studio](https://github.com/harry7557558/spirula-studio) by harry7557558 (GPL-3.0) trains
  the splats, free.
- [Brush](https://github.com/ArthurBrussee/brush) by Arthur Brussee (Apache 2.0) trains the splats,
  free.
- [COLMAP](https://colmap.github.io/) (BSD) places the set photos.

None is included: download them as the Install section says.

## How it was made

Designed and tested by David Borrull, a VFX compositor. The code was written with Claude
(Anthropic), directed and tested shot by shot in Nuke 17. Version history:
[CHANGELOG.md](CHANGELOG.md).

Thanks to [Jawset](https://www.jawset.com/) for a Postshot Studio licence to build and test the
Postshot trainer.

## Licence

MIT © 2026 David Borrull

# Changelog

## Unreleased
- HDR (EXR), Spirula only (in 'advanced'): the export writes the plate as linear EXR in
  scene_linear (`DBS_export_shot.py --hdr`, `dbs_colour.json` in the dataset), and Spirula trains
  with its 'hdr' preset in scene_linear's gamut (ACEScg or Rec.709), so the splat comes back with
  no colour conversion. It holds values above 1, but strong highlights come out lower than in the
  plate (a backlit test: sky median 4.2 in the plate, 1.1 in the splat; see the README). Named `splat_spirula_hdr_<steps>.ply`: the node
  and its 3D setups set their OCIOColorSpace from the name. Training checks that the export
  matches the HDR setting.
- Set photos: EXR photos too, and photos with HDR. COLMAP gets 8-bit sRGB previews of the EXRs
  (frames of an HDR dataset, EXR photos) made in a Nuke terminal (`tools/DBS_hdr_images.py`);
  in an HDR dataset every placed photo is then undistorted by Nuke in float (an STMap of COLMAP's
  SIMPLE_RADIAL -> PINHOLE, checked against COLMAP's own undistortion: 0.5 % mean difference, no
  shift) and written as linear EXR. Images are read with their colour space set (EXR:
  scene_linear, others: sRGB), not the Read's default (matte_paint in the ACES configs). The export
  records the script's OCIO settings in `dbs_colour.json`, so that Nuke terminal uses them.
- Spirula: images cached in RAM for EXR (its disk cache crashes on exit after an EXR training),
  and a splat Spirula marks completed in run.json is kept even if it crashes on exit.
- Postshot: anti-aliasing is now off by default. Nuke's SplatRender has no anti-aliasing filter
  (tested with tiny splats of known size and opacity: it widens each splat by about 0.3 px^2 but
  does not lower its opacity), so an anti-aliased splat renders in Nuke without its filter.
- 3D setup: its colour node is named after its GeoImport (`DBS_Splat3D_colour`), so changing the
  splat updates it.

## 0.4.0 (2026-12-08)
- DBS_SplatMatte, a new node (DBS > DBS_SplatMatte): a matte of what a FieldShape holds in the
  splat, rendered through the track camera. 'make matte' writes a copy of the splat with the
  splats inside the shape white and the rest opaque black (SH degree 0), so what stands in front
  cuts the matte and the edges stay soft. Up to three shapes (red, green, blue); red also in
  alpha. The shape is read by name (Tcl), its full transform from its 'matrix' value: no Node
  objects (Nuke Non-commercial). Checked against GeoDeletePoints for every shape (same pixels).
  Its own icon (`tools/make_icon.py`). `nuke/dbs_splattrain/splat_matte.py`, `matte_ui.py`,
  `tools/DBS_splat_matte.py`.
- README: without the node, a P-matte (a PMask gizmo, for example) on SplatRender's position
  and normal passes (`position_channels`, `normal_channels`) works too, enough for solid things;
  on soft, see-through things DBS_SplatMatte keeps the splat's own soft edges.
- Fix: the `points` input now takes the new 3D system's tracker points (GeoCameraTrackerPoints,
  read from the node's USD stage: every Points prim, in world space). Before, only the classic
  CameraTrackerPointCloud worked and the export failed with "gives no points". The points are
  checked before the plate renders, so a wrong input fails at once.
- Spirula trains with its calibration correction off (`--calib-correction off --use-calib-warp 0`).
  With it on (its default), it refines the cameras while training, so the splat fits those cameras
  instead of the track's and lands up to ~4 px off in the corners in Nuke. On 10 held-out park
  frames rendered through the track camera it was better with it off on every frame.
- Fix: 'make proxy' failed on Spirula splats (their header writes the splat count with leading
  zeros).

## 0.3.0 (2026-11-30)
- Spirula Studio as a third trainer (`trainer` menu: Brush / Postshot / Spirula; free, GPL-3.0,
  a separate program the node runs, `spirula` in Settings). Same dataset: images/, sparse/0 and
  masks/ as they are; `--scene-center none` keeps the track's world, `--disable-viewer 1` lets it
  end when training does. Progress in the panel from its log; the splat is moved out of its run
  folder as `splat_spirula_<steps>.ply` when done. `install.bat` offers it first; new nodes pick
  Postshot when found, else Spirula, else Brush.
  `nuke/dbs_splattrain/spirula.py`.
- Brush becomes the fallback: `install.bat` asks for it with the default answer no when Spirula
  is there (yes without Spirula; `--yes` no longer gets it next to Spirula). Old nodes that
  train with Brush keep working.
- Banner: Postshot, Spirula or Brush (`docs/images/banner_v3.jpg`).

## 0.2.0 (2026-11-29)
- The programs are checked before a step starts: Export + Train stops at once when the trainer
  (Brush or Postshot) or, with photos, COLMAP is missing, and says how to get it (install.bat, the
  Settings tab). A new node says so in its panel when it finds no trainer. A disabled node on an
  input stops the export at once too.
- Panel: what is used less in closed groups (`postshot options`, `advanced`: max resolution, SH
  degree, skip blurry; `add photos`, `proxy`), more space between sections, and a status easy to
  see: amber title and progress bar while a step runs, green when done, `stopped` in orange.
- `max splats` (300000 by default; 0 = the trainer's own limit) and `SH degree` (0-3) for both
  trainers, so a light splat comes straight from training (a proxy of Postshot's many small
  splats leaves holes).
- Postshot as the other trainer (`trainer` menu: Brush / Postshot; needs Postshot Studio, whose
  command line `postshot-cli.exe` the node runs, `postshot` in Settings; new nodes pick it when found, Brush otherwise). Same dataset: it reads
  images/, sparse/0 (track cameras, tracker points) and masks/ as they are (black = ignored, as in
  Brush), and `--no-recenter-points` keeps the track's world. Postshot-only group (`postshot options`): `profile` (Splat3 / MCMC / ADC),
  `anti-aliasing` (on by default) and `photo compensation`. Progress in the panel from its log. `tools/DBS_train_postshot.py`,
  `nuke/dbs_splattrain/postshot.py`.
- `install.bat` / `uninstall.bat` (`tools/DBS_install.py`, run with Nuke 17's own Python): add or
  remove the node's lines in `~/.nuke/menu.py` between marker comments (backup
  `menu.py.bak_DBS_SplatTrain`, never twice, lines added by hand left alone), and download
  Brush v0.3.0 and, if wanted, COLMAP 4.2.1 (CUDA or not, from `nvidia-smi`) into `bin/`.
- Panel: `work folder`, `brush` and `colmap` moved to a Settings tab; the main tab keeps what
  changes per shot.
- Set photos: an `add photos (optional)` section with a `photos folder` knob: extra photos of the
  set, trained together with the shot's frames. After the export, `tools/DBS_add_photos.py` has
  COLMAP place them in the track's world (track cameras and focal kept exactly), undistorts them
  and adds them, with COLMAP's points, to the dataset. The status says how many were placed.
  New `colmap` knob (COLMAP 4.2.1 in `bin/`).

## 0.1.0 (2026-11-19)
- `skip blurry frames` (on for new nodes; exporter `--sharpest`): in each group of N frames the
  export takes the sharpest one (mean squared Laplacian at half resolution, measured by
  `tools/DBS_frame_sharpness.py` in a second Nuke terminal). The status says how many were swapped.
- No load button: the node shows the `.ply` in `splat` as soon as it exists (after training, picked
  by hand, or a new proxy). `Export + Train` replaces `Export + Train + Load`.
- Proxy: `make proxy` (500k / 100k / custom) writes a decimated copy of the splat with the size as
  a suffix; `use proxy` swaps it in (node and its 3D setups, reloaded), the label says `proxy`.
  Splat count and file size under `splat` and `proxy`. `tools/DBS_decimate_splat.py`,
  `nuke/dbs_splattrain/splat_ply.py` (plain Python: Nuke ships no numpy).
- README banner (`tools/make_banner.py`) and screenshots; note on what masks can and cannot remove.
- Fix: `create 3D setup` put the nodes inside the DBS_SplatTrain group; now they go next to it.
- New nodes take `first` / `last` from the script's frame range (Project Settings) instead of 0.
- Training progress every 5 % (was 10 %), with the time since the start from the first poll;
  only the newest progress .ply is kept on disk.
- `create 3D setup` button: the loaded splat next to the node as GeoImport -> SplatRender ->
  OCIOColorSpace, for editing in 3D (Field nodes).
- Panel help text on two lines (it was cut off).
- Fix: Brush crashed on start when launched from the node: it writes a GPU cache to target/ in
  its working folder, and Nuke's (Program Files) is read-only. Both processes now run in the
  work folder.
- The DBS_SplatTrain node (DBS menu, own icon): plate / cam / points / mask inputs, frames,
  steps, work folder; Export + Train + Load and step-by-step buttons, stop, progress in the
  panel and the label. Export and training run as separate processes. The node renders the
  loaded splat through `cam` (SplatRender) and brings it back to scene_linear.
- Colour: plate written through the OCIO role `texture_paint` (sRGB), splat brought back from it.
- `tools/make_icon.py`: draws the node icon.

## 0.0.1
- `tools/DBS_export_shot.py`: Nuke terminal export of a tracked shot as a Brush dataset
  (images every N frames, optional inverted motion masks, COLMAP binary cameras with the tracker
  points as points3D, or transforms.json).
- `tools/DBS_train_brush.py`: headless Brush run with timing.
- `tests/synthetic_brush.py`: synthetic dataset check against Brush.
- Exporter: non-square pixel plates stretched to square pixels.

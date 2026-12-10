# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""The DBS_SplatTrain node as .nk text, pasted by DBS_SplatTrain.create_node().

Inside: the plate passes through until a splat is loaded; then the splat (GeoImport) is
rendered through the 'cam' input (SplatRender: scene on input 2, camera on input 1) and
brought from sRGB to scene_linear (the trainers learn from sRGB PNGs); an HDR splat (Spirula, linear
EXR) is already scene_linear, and DBS_FromSRGB is set to scene_linear -> scene_linear."""

from . import __version__

TILE = 0x3f7f9fff

TIPS = {
    "first": "First frame to train from. Set to the script's range when the node is created. "
             "0 = the plate's first frame.",
    "last": "Last frame to train from. Set to the script's range when the node is created. "
            "0 = the plate's last frame.",
    "step": "Use one frame every N. 3 works well: about 80 frames from 240.",
    "skip_blurry": "In each group of N frames, export the sharpest one instead of the first. Helps "
                   "with fast camera moves and motion blur (the export takes about 30 s more for "
                   "400 frames).",
    "photos_dir": "Optional: a folder of still photos of the set (.jpg .png .tif .exr, any names, same lens "
                  "for all of them; subfolders are left out). Pick the folder, or any photo in it. After "
                  "the export, COLMAP places them in the track's world, without moving the track "
                  "cameras, and the splat trains on the frames and the photos. Close-ups that show "
                  "little else may not be placed. Empty = frames only.",
    "colmap": "colmap.exe (COLMAP 4.2.1, in the repo's bin folder). Only needed for photos.",
    "trainer": "Program that trains the splat. Postshot needs a Postshot Studio licence (its command "
               "line does not run on the free one). Spirula and Brush are free. install.bat gets Spirula "
               "and Brush into the repo's bin folder. New nodes pick Postshot when postshot-cli.exe is "
               "installed, else Spirula, else Brush.",
    "steps": "Training steps. 30000 for quality, 7000 for a quick test. Training takes from a few minutes "
             "to half an hour, depending on the trainer, the GPU and the number of frames. Postshot counts "
             "in thousands (30000 -> 30k steps).",
    "ps_profile": "Postshot only: how it trains. Splat3: its default. Splat MCMC: spreads the splats in another "
                  "way: fewer streaks where the shot shows little (masked areas), but on the park shot "
                  "everything else came out softer, with doubled edges on buildings. "
                  "Splat ADC: the classic method, like Brush; it has no cap, so 'max splats' is ignored.",
    "anti_aliasing": "Postshot only: train with anti-aliasing. Sharper, cleaner fine detail (leaves, grass, "
                     "thin lines); on the park shot it was the best option, for about 10 s more.",
    "max_splats": "The most splats training may create (every trainer). 300000 is light in the viewer; "
                  "1000000+ for the finest detail. Postshot makes many small splats, so a proxy made "
                  "afterwards leaves holes: cap them here instead. 0 = the trainer's own limit.",
    "sh_degree": "How much a splat's colour changes with the viewing angle (shine, reflections). 3: full. "
                 "0: one colour per splat, about 4 times lighter and faster in the viewer; fine for "
                 "background splats.",
    "photo_comp": "Postshot only: photometric compensation, evens out exposure between frames and set "
                  "photos.",
    "hdr": "Spirula only: train from the plate in linear light (EXR, scene_linear) instead of 8-bit sRGB. "
           "The splat comes back in scene_linear with no colour conversion and can hold values "
           "above 1 (sky, lamps, reflections), though strong highlights come out lower than in the plate. Its file is named splat_spirula_hdr_<steps>.ply. "
           "Set the plate's Read to the right colour space first. Change it, then export again. "
           "Set photos work too (EXR photos are read as scene_linear).",
    "max_res": "Images bigger than this are scaled down for training.",
    "work_dir": "Folder for the dataset and the trained splats. Empty = next to the script, in "
                "DBS_SplatTrain/<node name>.",
    "brush": "brush_app.exe (Brush v0.3.0 is in the repo's bin folder).",
    "postshot": "postshot-cli.exe (Postshot Studio), usually in C:/Program Files/Jawset Postshot/bin.",
    "spirula": "spirula.exe (Spirula Studio). Empty = the one install.bat put in the repo's bin folder.",
    "splat_file": "The splat the node shows (.ply). Training fills it in; you can also pick any .ply.",
    "proxy_size": "How many splats the proxy keeps (the most visible ones). The full splat is never "
                  "overwritten: the proxy goes next to it as splat_<steps>_500k.ply.",
    "proxy_custom": "Number of splats for 'custom'.",
    "do_proxy": "Write a lighter copy of 'splat' for a faster viewer (takes a few seconds).",
    "proxy_file": "The light splat. 'make proxy' fills it in; you can also pick any .ply.",
    "use_proxy": "Use the proxy instead of the full splat, in this node and its 3D setups. Renders "
                 "use it too: turn it off for the final render (the node's label says 'proxy').",
    "show_splat": "Output the rendered splat. Off: the plate passes through.",
    "do_3d": "Put the splat next to this node as a 3D setup (GeoImport -> SplatRender through the "
             "camera -> back to scene_linear), to edit it: e.g. FieldShape into the mask of a "
             "GeoDeletePoints between GeoImport and SplatRender.",
}


def _tip(k):
    return ' t "%s"' % TIPS[k].replace('"', '\\"')


def _py(call):
    return '"import DBS_SplatTrain; DBS_SplatTrain.%s(nuke.thisNode())"' % call


def node_template(brush, srgb, first=0, last=0, colmap="", postshot="", status="", spirula="", trainer=""):
    t = {k + "_t": _tip(k) for k in TIPS}
    t.update(first=int(first), last=int(last), tile=TILE, version=__version__, brush=brush, srgb=srgb,
             colmap=colmap, postshot=postshot, status=status.replace('"', "'") or " ",
             spirula=spirula,
             trainer_value=(" trainer %s" % (trainer or ("Postshot" if postshot else "Brush"))) + chr(10),
             py_export=_py("export"), py_train=_py("train"),
             py_all=_py("run_all"), py_stop=_py("stop"), py_3d=_py("create_3d"),
             py_proxy=_py("make_proxy"),
             py_changed='"import DBS_SplatTrain; DBS_SplatTrain.knob_changed(nuke.thisNode(), nuke.thisKnob())"')
    return """set cut_paste_input [stack 0]
push $cut_paste_input
Group {
 name DBS_SplatTrain1
 tile_color %(tile)d
 label "\\[value dbs_state]\\n\\[value dbs_mode]"
 knobChanged %(py_changed)s
 addUserKnob {20 dbs l DBS_SplatTrain}
 addUserKnob {26 info l "" +STARTLINE T "<i>inputs: plate, cam (tracked camera), points (tracker point cloud),<br>mask (optional: roto of what moves)</i>"}
 addUserKnob {26 sp_frames l "" +STARTLINE T "<font size=1> </font>"}
 addUserKnob {26 div_frames l frames}
 addUserKnob {3 first l first%(first_t)s}
 first %(first)d
 addUserKnob {3 last l last -STARTLINE%(last_t)s}
 last %(last)d
 addUserKnob {3 step l "every N frames" -STARTLINE%(step_t)s}
 step 3
 addUserKnob {26 sp_train l "" +STARTLINE T "<font size=1> </font>"}
 addUserKnob {26 div_train l training}
 addUserKnob {4 trainer l trainer M {Brush Postshot Spirula}%(trainer_t)s}
%(trainer_value)s addUserKnob {3 steps l steps -STARTLINE%(steps_t)s}
 steps 30000
 addUserKnob {3 max_splats l "max splats" -STARTLINE%(max_splats_t)s}
 max_splats 300000
 addUserKnob {20 grp_postshot l "postshot options" +HIDDEN n 2}
 addUserKnob {4 ps_profile l profile +HIDDEN M {Splat3 "Splat MCMC" "Splat ADC"}%(ps_profile_t)s}
 addUserKnob {6 anti_aliasing l anti-aliasing +STARTLINE +HIDDEN%(anti_aliasing_t)s}
 anti_aliasing true
 addUserKnob {6 photo_comp l "photo compensation" -STARTLINE +HIDDEN%(photo_comp_t)s}
 addUserKnob {20 grp_postshot_end +HIDDEN n -1}
 addUserKnob {20 grp_advanced l advanced n 2}
 addUserKnob {3 max_res l "max resolution"%(max_res_t)s}
 max_res 1920
 addUserKnob {4 sh_degree l "SH degree" -STARTLINE M {0 1 2 3}%(sh_degree_t)s}
 sh_degree 3
 addUserKnob {6 skip_blurry l "skip blurry frames" +STARTLINE%(skip_blurry_t)s}
 skip_blurry true
 addUserKnob {6 hdr l "HDR (EXR)" -STARTLINE%(hdr_t)s}
 addUserKnob {20 grp_advanced_end n -1}
 addUserKnob {20 grp_photos l "add photos (optional)" n 2}
 addUserKnob {2 photos_dir l "photos folder"%(photos_dir_t)s}
 addUserKnob {26 photos_info l "" +STARTLINE T "<i>extra photos of the set, trained together with the shot's frames</i>"}
 addUserKnob {20 grp_photos_end n -1}
 addUserKnob {26 sp_run l "" +STARTLINE T "<font size=1> </font>"}
 addUserKnob {26 div_run l run}
 addUserKnob {22 run_all l "<b>  Export + Train  </b>" +STARTLINE T %(py_all)s}
 addUserKnob {22 stop l stop -STARTLINE T %(py_stop)s}
 addUserKnob {22 do_export l "1. export" +STARTLINE T %(py_export)s}
 addUserKnob {22 do_train l "2. train" -STARTLINE T %(py_train)s}
 addUserKnob {26 status l "" +STARTLINE T "%(status)s"}
 addUserKnob {26 sp_out l "" +STARTLINE T "<font size=1> </font>"}
 addUserKnob {26 div_out l output}
 addUserKnob {2 splat_file l splat%(splat_file_t)s}
 addUserKnob {26 splat_info l "" +STARTLINE T " "}
 addUserKnob {6 show_splat l "show splat" +STARTLINE%(show_splat_t)s}
 addUserKnob {22 do_3d l "create 3D setup" -STARTLINE T %(py_3d)s%(do_3d_t)s}
 show_splat true
 addUserKnob {20 grp_proxy l proxy n 2}
 addUserKnob {4 proxy_size l "proxy size" M {500k 100k custom}%(proxy_size_t)s}
 addUserKnob {3 proxy_custom l "" -STARTLINE +HIDDEN%(proxy_custom_t)s}
 proxy_custom 250000
 addUserKnob {22 do_proxy l "make proxy" -STARTLINE T %(py_proxy)s%(do_proxy_t)s}
 addUserKnob {2 proxy_file l proxy%(proxy_file_t)s}
 addUserKnob {26 proxy_info l "" +STARTLINE T " "}
 addUserKnob {6 use_proxy l "use proxy" +STARTLINE%(use_proxy_t)s}
 addUserKnob {20 grp_proxy_end n -1}
 addUserKnob {26 sp_ver l "" +STARTLINE T "<font size=1> </font>"}
 addUserKnob {26 ver l "" +STARTLINE T "<small>DBS_SplatTrain v%(version)s  -  by David Borrull</small>"}
 addUserKnob {20 dbs_settings l Settings}
 addUserKnob {26 settings_info l "" +STARTLINE T "<i>Where the files go and where the programs are.<br>Set once; the defaults usually work.</i>"}
 addUserKnob {26 div_folders l folders}
 addUserKnob {2 work_dir l "work folder"%(work_dir_t)s}
 addUserKnob {26 div_programs l programs}
 addUserKnob {2 brush l brush%(brush_t)s}
 brush "%(brush)s"
 addUserKnob {2 colmap l colmap%(colmap_t)s}
 colmap "%(colmap)s"
 addUserKnob {2 postshot l postshot%(postshot_t)s}
 postshot "%(postshot)s"
 addUserKnob {2 spirula l spirula%(spirula_t)s}
 spirula "%(spirula)s"
 addUserKnob {1 dbs_state +INVISIBLE}
 dbs_state "not trained"
 addUserKnob {6 dbs_loaded +INVISIBLE}
 addUserKnob {1 dbs_mode +INVISIBLE}
 addUserKnob {1 dbs_3d +INVISIBLE}
}
 Input {
  inputs 0
  name plate
  xpos 0
  ypos -300
 }
set N_plate [stack 0]
 Input {
  inputs 0
  name cam
  number 1
  xpos 300
  ypos -300
 }
set N_cam [stack 0]
 Input {
  inputs 0
  name points
  number 2
  xpos 450
  ypos -300
 }
 Input {
  inputs 0
  name mask
  number 3
  xpos 600
  ypos -300
 }
 GeoImport {
  inputs 0
  name DBS_Splat
  disable {{!parent.dbs_loaded}}
  xpos 150
  ypos -260
 }
set N_scene [stack 0]
push $N_scene
push $N_cam
push 0
 SplatRender {
  inputs 3
  name DBS_Render
  xpos 150
  ypos -180
 }
 OCIOColorSpace {
  in_colorspace "%(srgb)s"
  out_colorspace scene_linear
  name DBS_FromSRGB
  xpos 150
  ypos -140
 }
push $N_plate
 Switch {
  inputs 2
  which {{"parent.dbs_loaded && parent.show_splat"}}
  name DBS_Out
  xpos 0
  ypos -140
 }
 Output {
  name Output1
  xpos 0
  ypos -100
 }
end_group
""" % t


# ---- DBS_SplatMatte ------------------------------------------------------------------------

MATTE_TILE = 0x9f6f3fff

MATTE_TIPS = {
    "splat_file": "The splat to make the matte from (.ply): the same one the render uses (the "
                  "DBS_SplatTrain node's 'splat', or the 3D setup's GeoImport). Filled in when the "
                  "node is created with a DBS_SplatTrain node selected.",
    "do_matte": "Write the matte splat (about a second) and show it. Press it again after moving a "
                "shape, or on another frame if a shape is animated: the shapes are read at the "
                "current frame.",
    "matte_file": "The matte splat: the splat's own splats, white inside the shapes and black "
                  "elsewhere, written next to the splat. The node renders it through 'cam'.",
}


def _mtip(k):
    return ' t "%s"' % MATTE_TIPS[k].replace('"', '\\"')


def matte_template(splat=""):
    t = {k + "_t": _mtip(k) for k in MATTE_TIPS}
    t.update(tile=MATTE_TILE, version=__version__, splat=splat.replace('"', '\\"'),
             py_matte='"import DBS_SplatTrain; DBS_SplatTrain.make_matte(nuke.thisNode())"',
             py_changed='"import DBS_SplatTrain; DBS_SplatTrain.matte_knob_changed(nuke.thisNode(), nuke.thisKnob())"')
    return """set cut_paste_input [stack 0]
push $cut_paste_input
Group {
 name DBS_SplatMatte1
 tile_color %(tile)d
 label "\\[value dbs_state]"
 knobChanged %(py_changed)s
 addUserKnob {20 dbs l DBS_SplatMatte}
 addUserKnob {26 info l "" +STARTLINE T "<i>inputs: cam (tracked camera), red (a FieldShape);<br>green, blue: optional, more shapes. Output: the matte in rgb,<br>red in alpha.</i>"}
 addUserKnob {26 sp_splat l "" +STARTLINE T "<font size=1> </font>"}
 addUserKnob {26 div_splat l splat}
 addUserKnob {2 splat_file l splat%(splat_file_t)s}
 splat_file "%(splat)s"
 addUserKnob {26 splat_info l "" +STARTLINE T " "}
 addUserKnob {22 do_matte l "<b>  make matte  </b>" +STARTLINE T %(py_matte)s%(do_matte_t)s}
 addUserKnob {26 status l "" +STARTLINE T " "}
 addUserKnob {26 sp_out l "" +STARTLINE T "<font size=1> </font>"}
 addUserKnob {26 div_out l output}
 addUserKnob {2 matte_file l matte%(matte_file_t)s}
 addUserKnob {26 matte_info l "" +STARTLINE T " "}
 addUserKnob {26 note l "" +STARTLINE T "<i>Moved a shape? Press make matte again (shapes are read at the current frame).</i>"}
 addUserKnob {26 sp_ver l "" +STARTLINE T "<font size=1> </font>"}
 addUserKnob {26 ver l "" +STARTLINE T "<small>DBS_SplatMatte (DBS_SplatTrain v%(version)s)  -  by David Borrull</small>"}
 addUserKnob {1 dbs_state +INVISIBLE}
 dbs_state "no matte"
 addUserKnob {6 dbs_ready +INVISIBLE}
}
 Input {
  inputs 0
  name cam
  xpos 300
  ypos -300
 }
set N_cam [stack 0]
 Input {
  inputs 0
  name red
  number 1
  xpos 450
  ypos -300
 }
 Input {
  inputs 0
  name green
  number 2
  xpos 600
  ypos -300
 }
 Input {
  inputs 0
  name blue
  number 3
  xpos 750
  ypos -300
 }
 GeoImport {
  inputs 0
  name DBS_Matte
  disable {{!parent.dbs_ready}}
  xpos 150
  ypos -260
 }
set N_scene [stack 0]
push $N_scene
push $N_cam
push 0
 SplatRender {
  inputs 3
  name DBS_Render
  xpos 150
  ypos -180
 }
 Expression {
  expr3 r
  name DBS_RedToAlpha
  xpos 150
  ypos -140
 }
 Output {
  name Output1
  xpos 150
  ypos -100
 }
end_group
""" % t

# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""OCIO colour space names (no Nuke dependency).

Brush learns from sRGB-encoded PNGs, so its splat colours are sRGB too: the plate is written
through sRGB and the rendered splat comes back through it in reverse. Both use the OCIO role
`texture_paint`, which is sRGB in Nuke's default config ("sRGB") and in Nuke's ACES configs
("sRGB Encoded Rec.709 (sRGB)"). Python's PyOpenColorIO does not see Nuke's config, so a
Write's colorspace knob is the reliable list of names."""

SRGB_ROLE = "texture_paint"
SRGB_CANDIDATES = [SRGB_ROLE, "sRGB Encoded Rec.709 (sRGB)", "sRGB - Texture", "srgb_tx", "sRGB"]
SCENE_LINEAR = "scene_linear"          # an OCIO role: present in every config


def knob_names(values):
    """Entries of a colorspace knob's values() ('name<TAB>family<TAB><TAB>alias,alias') ->
    {lowercase name or alias: name}."""
    out = {}
    for v in values:
        parts = v.split("\t")
        name = parts[0].strip()
        if not name:
            continue
        out[name.lower()] = name
        if len(parts) > 3:
            for a in parts[3].split(","):
                if a.strip():
                    out.setdefault(a.strip().lower(), name)
    return out


def pick_srgb(values):
    """The sRGB colour space to write with, from a colorspace knob's values(), or None."""
    names = knob_names(values)
    for c in SRGB_CANDIDATES:
        if c.lower() in names:
            return names[c.lower()]
    return None


# ---- HDR (Spirula, EXR) -------------------------------------------------------------------
# The plate is written as linear EXR in scene_linear (a role in every config), and Spirula is
# told the gamut scene_linear stands for, so the splat's colours are scene_linear themselves:
# no conversion when it comes back. The gamut is read from the role's entry in a Write's
# colorspace knob: 'scene_linear\tscene_linear (ACEScg)' (Nuke's ACES configs) or
# 'scene_linear\tscene_linear (linear)' (nuke-default, linear Rec.709).

SPIRULA_GAMUTS = {"acescg": "ACEScg", "aces2065-1": "ACES2065-1", "linear": "Rec.709",
                  "linear rec.709 (srgb)": "Rec.709", "linear rec.2020": "Rec.2020",
                  "linear adobergb": "AdobeRGB"}
HDR_TAG = "_hdr"                       # in the splat's file name: its colours are scene_linear


def role_target(values, role=SCENE_LINEAR):
    """The colour space an OCIO role points to, from a colorspace knob's values(), or None."""
    for v in values:
        parts = v.split("\t")
        if parts[0].strip() == role and len(parts) > 1 and "(" in parts[1]:
            return parts[1][parts[1].index("(") + 1:parts[1].rindex(")")].strip()
    return None


def spirula_gamut(values):
    """Spirula's --image-color-gamut for scene_linear, or None if Spirula has no such gamut."""
    target = role_target(values)
    if target is None:
        return None
    names = knob_names(values)
    keys = [target.lower()] + [a for a, n in names.items() if n == names.get(target.lower())]
    for k in keys:
        if k in SPIRULA_GAMUTS:
            return SPIRULA_GAMUTS[k]
    return None


def splat_is_linear(path):
    """A splat trained in HDR: its colours are scene_linear, not sRGB (see HDR_TAG)."""
    import os
    return HDR_TAG in os.path.basename(path or "")


def splat_colorspace(path):
    """The colour space a rendered splat comes in, for the OCIOColorSpace that brings it to
    scene_linear (scene_linear -> scene_linear does nothing)."""
    return SCENE_LINEAR if splat_is_linear(path) else SRGB_ROLE


# The script's colour management, so a Nuke terminal that does not open the script (photo work,
# tools/DBS_hdr_images.py) uses the same OCIO config: its knobs on the root.
OCIO_KNOBS = ("colorManagement", "OCIO_config", "customOCIOConfigPath", "workingSpaceLUT")


def root_ocio(root):
    return {k: root[k].value() for k in OCIO_KNOBS if k in root.knobs()}


def set_root_ocio(root, values):
    for k in OCIO_KNOBS:                 # in this order: the config before the working space
        if k in values and k in root.knobs() and values[k] != "":
            root[k].setValue(values[k])

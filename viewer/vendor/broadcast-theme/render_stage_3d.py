#!/usr/bin/env python3
"""Render Phase 3 offline 3D dark-studio stage backdrops (1080x1440, 3:4)
using Blender 5.2.2 LTS Cycles from clarkerubber/Staunton-Pieces (MIT) STL meshes.

Outputs in viewer/vendor/broadcast-theme/:
  - stage-summary.webp            (default; active match summary studio backdrop: restrained dark stage + edge silhouettes)
  - stage-intro-blender-ref.webp  (optional reference Blender intro scene via --only intro|all; never overwrites production Gemini stage-intro.webp)

Usage:
  /opt/homebrew/bin/blender --background --python render_stage_3d.py -- \
    --stl-dir /path/to/Staunton-Pieces/Source/Staunton --samples 192
"""
import argparse
import math
import os
import pathlib
import sys
import tempfile

import bpy
import bmesh
from mathutils import Vector

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
DEFAULT_STL_DIR = pathlib.Path(
    os.environ.get("STAUNTON_STL_DIR", "Staunton-Pieces/Source/Staunton")
)

WIDTH = 1080
HEIGHT = 1440


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Render 3D dark-studio chess stage backdrops.")
    p.add_argument("--stl-dir", type=pathlib.Path, default=DEFAULT_STL_DIR)
    p.add_argument("--out-dir", type=pathlib.Path, default=SCRIPT_DIR)
    p.add_argument("--tmp-dir", type=pathlib.Path, default=None)
    p.add_argument("--samples", type=int, default=192)
    p.add_argument("--only", choices=("summary", "intro", "all"), default="summary")
    p.add_argument("--cpu", action="store_true", help="Force CPU rendering instead of Metal GPU")
    return p.parse_args(argv)


def configure_cycles(scene, samples: int, force_cpu: bool = False):
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.005
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 2
    scene.cycles.volume_bounces = 0
    scene.cycles.sample_clamp_direct = 10.0
    scene.cycles.sample_clamp_indirect = 4.0

    use_gpu = False
    if not force_cpu:
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "METAL"
            prefs.get_devices()
            metal_devs = [d for d in prefs.devices if d.type == "METAL"]
            if metal_devs:
                for d in prefs.devices:
                    d.use = d.type == "METAL"
                scene.cycles.device = "GPU"
                use_gpu = True
        except Exception:
            use_gpu = False
    if not use_gpu:
        scene.cycles.device = "CPU"

    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.dither_intensity = 1.5  # Smooth dark studio gradients without 8-bit banding
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "16"
    scene.render.image_settings.compression = 15

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Base Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    return "METAL_GPU" if use_gpu else "CPU"


def reset_scene(samples: int, force_cpu: bool = False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    backend = configure_cycles(scene, samples, force_cpu=force_cpu)
    return scene, backend


def set_world_studio(scene, base_rgb=(0.0044, 0.0056, 0.0086), refl_strength=0.75):
    """Dark studio environment: camera sees clean dark base, metallic pieces reflect soft studio gradient."""
    world = bpy.data.worlds.new("DarkStudioWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    lp = nt.nodes.new("ShaderNodeLightPath")

    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Color"].default_value = (*base_rgb, 1.0)
    bg_cam.inputs["Strength"].default_value = 1.0

    tex = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    map_z = nt.nodes.new("ShaderNodeMapRange")
    map_z.inputs["From Min"].default_value = -0.1
    map_z.inputs["From Max"].default_value = 0.85
    map_z.clamp = True

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.004, 0.005, 0.008, 1.0)
    e1 = ramp.color_ramp.elements.new(0.42)
    e1.color = (0.015, 0.020, 0.030, 1.0)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.042, 0.054, 0.076, 1.0)

    bg_refl = nt.nodes.new("ShaderNodeBackground")
    bg_refl.inputs["Strength"].default_value = refl_strength

    mix_sh = nt.nodes.new("ShaderNodeMixShader")

    nt.links.new(tex.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], map_z.inputs["Value"])
    nt.links.new(map_z.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg_refl.inputs["Color"])
    nt.links.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    nt.links.new(bg_refl.outputs["Background"], mix_sh.inputs[1])
    nt.links.new(bg_cam.outputs["Background"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])


def add_area_light(scene, name, loc, target, energy, color, size_x, size_y, spread_deg=65.0, cast_shadow=True, glossy=True, diffuse=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.color = color
    ld.shape = "RECTANGLE"
    ld.size = size_x
    ld.size_y = size_y
    ld.spread = math.radians(spread_deg)
    ld.use_shadow = cast_shadow
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    direction = Vector(target) - Vector(loc)
    lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    lo.visible_glossy = glossy
    lo.visible_diffuse = diffuse
    scene.collection.objects.link(lo)
    return lo


def load_stl_piece(stl_dir: pathlib.Path, piece_name: str, target_height: float, name: str):
    stl_path = stl_dir / piece_name / f"{piece_name}.STL"
    if not stl_path.exists():
        raise FileNotFoundError(f"Missing STL mesh: {stl_path}")
    bpy.ops.wm.stl_import(filepath=str(stl_path))
    obj = bpy.context.selected_objects[0]
    obj.name = name

    obj.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.01)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()

    verts = [v.co for v in obj.data.vertices]
    zmin = min(v.z for v in verts)
    zmax = max(v.z for v in verts)
    h0 = max(zmax - zmin, 1e-6)
    base_v = [v for v in verts if v.z <= zmin + h0 * 0.08]
    cx = (min(v.x for v in base_v) + max(v.x for v in base_v)) / 2.0
    cy = (min(v.y for v in base_v) + max(v.y for v in base_v)) / 2.0
    scale = target_height / h0

    for v in obj.data.vertices:
        v.co.x = (v.co.x - cx) * scale
        v.co.y = (v.co.y - cy) * scale
        v.co.z = (v.co.z - zmin) * scale
    obj.data.update()

    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(36.0)
    return obj


def make_silver_king_material(dim_factor: float = 1.0):
    """Cold brushed-satin polished silver / titanium metal material."""
    mat = bpy.data.materials.new("ColdSilverKing")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

    tex = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.5, 1.5, 30.0)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.5
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.55

    rough_map = nt.nodes.new("ShaderNodeMapRange")
    rough_map.inputs["From Min"].default_value = 0.25
    rough_map.inputs["From Max"].default_value = 0.75
    rough_map.inputs["To Min"].default_value = 0.19
    rough_map.inputs["To Max"].default_value = 0.30
    rough_map.clamp = True

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.020
    bump.inputs["Distance"].default_value = 0.05

    nt.links.new(tex.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], rough_map.inputs["Value"])
    nt.links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Base Color"].default_value = (
        0.52 * dim_factor,
        0.58 * dim_factor,
        0.67 * dim_factor,
        1.0,
    )
    bsdf.inputs["Metallic"].default_value = 0.90
    bsdf.inputs["Coat Weight"].default_value = 0.20
    bsdf.inputs["Coat Roughness"].default_value = 0.12

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_gunmetal_king_material(copper_tint: float = 1.0, dim_factor: float = 1.0):
    """Dark gunmetal forged steel with rich warm-copper grazing sheen."""
    mat = bpy.data.materials.new("GunmetalCopperKing")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

    tex = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.5, 1.5, 28.0)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.8
    noise.inputs["Detail"].default_value = 6.0

    rough_map = nt.nodes.new("ShaderNodeMapRange")
    rough_map.inputs["From Min"].default_value = 0.25
    rough_map.inputs["From Max"].default_value = 0.75
    rough_map.inputs["To Min"].default_value = 0.18
    rough_map.inputs["To Max"].default_value = 0.29
    rough_map.clamp = True

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.30
    fpow = nt.nodes.new("ShaderNodeMath")
    fpow.operation = "POWER"
    fpow.inputs[1].default_value = 2.3
    fmul = nt.nodes.new("ShaderNodeMath")
    fmul.operation = "MULTIPLY"
    fmul.inputs[1].default_value = 0.65 * copper_tint

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = (0.036 * dim_factor, 0.043 * dim_factor, 0.058 * dim_factor, 1.0)
    mix_col.inputs["B"].default_value = (0.54 * dim_factor, 0.21 * dim_factor, 0.08 * dim_factor, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.022
    bump.inputs["Distance"].default_value = 0.05

    nt.links.new(tex.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], rough_map.inputs["Value"])
    nt.links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(lw.outputs["Facing"], fpow.inputs[0])
    nt.links.new(fpow.outputs["Value"], fmul.inputs[0])
    nt.links.new(fmul.outputs["Value"], mix_col.inputs["Factor"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.92
    bsdf.inputs["Coat Weight"].default_value = 0.26
    bsdf.inputs["Coat Roughness"].default_value = 0.12

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_dark_slate_table_material(
    checker_strength: float = 0.42,
    roughness_base: float = 0.25,
    warm_wood: float = 0.28,
    spec_level: float = 0.36,
    coat_weight: float = 0.08,
):
    """Deep honed dark slate / smoked walnut chess stage surface with refined low-glare reflections."""
    mat = bpy.data.materials.new("DarkSlateBoard")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

    tex = nt.nodes.new("ShaderNodeTexCoord")

    # Chessboard squares scaled nicely for hero King pedestals
    chk_map = nt.nodes.new("ShaderNodeMapping")
    chk_map.inputs["Scale"].default_value = (0.030, 0.030, 0.030)
    checker = nt.nodes.new("ShaderNodeTexChecker")
    checker.inputs["Scale"].default_value = 1.0
    c1 = (0.015 + 0.012 * warm_wood, 0.014 + 0.006 * warm_wood, 0.017, 1.0)
    c2 = (0.006 + 0.003 * warm_wood, 0.007 + 0.001 * warm_wood, 0.010, 1.0)
    checker.inputs["Color1"].default_value = c1
    checker.inputs["Color2"].default_value = c2

    # Fine elongated smoked-walnut / honed-slate grain
    grain_map = nt.nodes.new("ShaderNodeMapping")
    grain_map.inputs["Scale"].default_value = (0.05, 0.30, 0.1)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.8
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.58

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["Factor"].default_value = checker_strength
    mix_col.inputs["A"].default_value = (0.008, 0.010, 0.014, 1.0)
    nt.links.new(tex.outputs["Object"], chk_map.inputs["Vector"])
    nt.links.new(chk_map.outputs["Vector"], checker.inputs["Vector"])
    nt.links.new(checker.outputs["Color"], mix_col.inputs["B"])

    rough_noise = nt.nodes.new("ShaderNodeMapRange")
    rough_noise.inputs["From Min"].default_value = 0.25
    rough_noise.inputs["From Max"].default_value = 0.75
    rough_noise.inputs["To Min"].default_value = max(0.14, roughness_base - 0.05)
    rough_noise.inputs["To Max"].default_value = roughness_base + 0.09
    rough_noise.clamp = True

    rough_chk = nt.nodes.new("ShaderNodeMath")
    rough_chk.operation = "MULTIPLY_ADD"
    rough_chk.inputs[1].default_value = 0.050 * checker_strength
    nt.links.new(checker.outputs["Fac"], rough_chk.inputs[0])
    nt.links.new(rough_noise.outputs["Result"], rough_chk.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.025
    bump.inputs["Distance"].default_value = 0.05

    nt.links.new(tex.outputs["Object"], grain_map.inputs["Vector"])
    nt.links.new(grain_map.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], rough_noise.inputs["Value"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])

    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(rough_chk.outputs["Value"], bsdf.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Specular IOR Level"].default_value = spec_level
    bsdf.inputs["Coat Weight"].default_value = coat_weight
    bsdf.inputs["Coat Roughness"].default_value = 0.18

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def add_studio_backdrop_panel(scene, mode: str):
    """Oversized seamless optical cyclorama spanning well beyond the entire 3:4 frustum
    so zero top/side edges ever appear, with calibrated #0E1117 / #0D1016 studio tone."""
    # Oversized 900x800 panel centered well above horizon -> covers 100% of frame top-to-horizon
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 215.0, 210.0))
    wall = bpy.context.active_object
    wall.name = "StudioCyclorama"
    wall.scale = (900.0, 720.0, 1.0)
    wall.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
    bpy.ops.object.transform_apply(scale=True)

    mat = bpy.data.materials.new(f"Cyclorama_{mode}")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    # Use Camera Window coordinates (0..1 across final 1080x1440 frame!) for exact,
    # predictable negative-space calibration regardless of focal length or pitch!
    tex = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tex.outputs["Window"], sep.inputs["Vector"])

    def gaussian_2d(cx, cy, sx, sy, rgb, strength, tilt=0.0):
        # Optional subtle diagonal beam tilt: u = (x - cx) + tilt * (y - cy)
        dx = nt.nodes.new("ShaderNodeMath")
        dx.operation = "SUBTRACT"
        dx.inputs[1].default_value = cx
        nt.links.new(sep.outputs["X"], dx.inputs[0])

        dy = nt.nodes.new("ShaderNodeMath")
        dy.operation = "SUBTRACT"
        dy.inputs[1].default_value = cy
        nt.links.new(sep.outputs["Y"], dy.inputs[0])

        if abs(tilt) > 1e-5:
            t_dy = nt.nodes.new("ShaderNodeMath")
            t_dy.operation = "MULTIPLY"
            t_dy.inputs[1].default_value = tilt
            nt.links.new(dy.outputs["Value"], t_dy.inputs[0])
            u_node = nt.nodes.new("ShaderNodeMath")
            u_node.operation = "ADD"
            nt.links.new(dx.outputs["Value"], u_node.inputs[0])
            nt.links.new(t_dy.outputs["Value"], u_node.inputs[1])
            u_out = u_node.outputs["Value"]
        else:
            u_out = dx.outputs["Value"]

        dx_s = nt.nodes.new("ShaderNodeMath")
        dx_s.operation = "DIVIDE"
        dx_s.inputs[1].default_value = sx
        nt.links.new(u_out, dx_s.inputs[0])

        dx2 = nt.nodes.new("ShaderNodeMath")
        dx2.operation = "MULTIPLY"
        nt.links.new(dx_s.outputs["Value"], dx2.inputs[0])
        nt.links.new(dx_s.outputs["Value"], dx2.inputs[1])

        dy_s = nt.nodes.new("ShaderNodeMath")
        dy_s.operation = "DIVIDE"
        dy_s.inputs[1].default_value = sy
        nt.links.new(dy.outputs["Value"], dy_s.inputs[0])

        dy2 = nt.nodes.new("ShaderNodeMath")
        dy2.operation = "MULTIPLY"
        nt.links.new(dy_s.outputs["Value"], dy2.inputs[0])
        nt.links.new(dy_s.outputs["Value"], dy2.inputs[1])

        r2 = nt.nodes.new("ShaderNodeMath")
        r2.operation = "ADD"
        nt.links.new(dx2.outputs["Value"], r2.inputs[0])
        nt.links.new(dy2.outputs["Value"], r2.inputs[1])

        neg = nt.nodes.new("ShaderNodeMath")
        neg.operation = "MULTIPLY"
        neg.inputs[1].default_value = -1.0
        nt.links.new(r2.outputs["Value"], neg.inputs[0])

        exp_n = nt.nodes.new("ShaderNodeMath")
        exp_n.operation = "EXPONENT"
        nt.links.new(neg.outputs["Value"], exp_n.inputs[0])

        mul_s = nt.nodes.new("ShaderNodeMath")
        mul_s.operation = "MULTIPLY"
        mul_s.inputs[1].default_value = strength
        nt.links.new(exp_n.outputs["Value"], mul_s.inputs[0])

        comb = nt.nodes.new("ShaderNodeCombineColor")
        for idx, ch in enumerate(("Red", "Green", "Blue")):
            cm = nt.nodes.new("ShaderNodeMath")
            cm.operation = "MULTIPLY"
            cm.inputs[1].default_value = rgb[idx]
            nt.links.new(mul_s.outputs["Value"], cm.inputs[0])
            nt.links.new(cm.outputs["Value"], comb.inputs[ch])
        return comb.outputs["Color"]

    def add_colors(c_a, c_b):
        m = nt.nodes.new("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = "ADD"
        m.inputs["Factor"].default_value = 1.0
        nt.links.new(c_a, m.inputs["A"])
        nt.links.new(c_b, m.inputs["B"])
        return m.outputs["Result"]

    base = nt.nodes.new("ShaderNodeRGB")
    if mode == "intro":
        # Window Y: 0=bottom, 1=top.
        # Deep #0E1117 cool-dark studio base (linear ~0.0044, 0.0056, 0.0086 -> sRGB ~#0E1117)
        base.outputs["Color"].default_value = (0.0042, 0.0053, 0.0082, 1.0)
        # 1. Restrained overhead center studio softbox halo (top 15%-20% gentle glow, never washes text!)
        g_top = gaussian_2d(0.50, 0.96, 0.42, 0.24, (0.44, 0.60, 0.92), 0.012)
        # 2. Delicate cool silver atmospheric mist behind White King (lower-left)
        g_left = gaussian_2d(0.28, 0.22, 0.24, 0.17, (0.44, 0.65, 1.0), 0.015)
        # 3. Delicate warm copper atmospheric mist behind Black King (lower-right)
        g_right = gaussian_2d(0.73, 0.22, 0.24, 0.17, (1.0, 0.40, 0.14), 0.016)
        col = add_colors(add_colors(base.outputs["Color"], g_top), add_colors(g_left, g_right))
    else:
        # Deep #0D1016 broadcast studio base (linear ~0.0036, 0.0046, 0.0072 -> sRGB ~#0D1016)
        base.outputs["Color"].default_value = (0.0036, 0.0046, 0.0072, 1.0)
        # 1. Left subtle architectural cool-silver beam descending smoothly from top-left
        g_beam_l = gaussian_2d(0.30, 0.88, 0.17, 0.42, (0.46, 0.66, 1.0), 0.015, tilt=0.22)
        # 2. Right subtle architectural warm-amber beam descending smoothly from top-right
        g_beam_r = gaussian_2d(0.70, 0.88, 0.17, 0.42, (1.0, 0.56, 0.22), 0.013, tilt=-0.22)
        # 3. Ultra-subtle dual-tone horizon aura behind the floor line
        g_hor_l = gaussian_2d(0.22, 0.14, 0.28, 0.11, (0.44, 0.64, 0.98), 0.011)
        g_hor_r = gaussian_2d(0.78, 0.14, 0.28, 0.11, (1.0, 0.48, 0.18), 0.011)
        col = add_colors(
            add_colors(base.outputs["Color"], add_colors(g_beam_l, g_beam_r)),
            add_colors(g_hor_l, g_hor_r),
        )

    # Pure calibrated studio backdrop (invisible to stray spotlights so zero muddy blotches)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(col, em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])

    wall.data.materials.append(mat)
    # Prevent wall from bouncing stray diffuse light back onto floor
    wall.visible_diffuse = False
    wall.visible_shadow = False
    return wall


def build_intro_scene(stl_dir: pathlib.Path, samples: int, force_cpu: bool):
    """Stage 1: Dramatic low-angle close-up of Cold-Silver White King vs Gunmetal+Copper Black King
    on a dark honed slate / smoked walnut board (lower half 57%-94%), leaving a spotless,
    deep #0E1117 cool-dark studio negative space across 12%-55%."""
    scene, backend = reset_scene(samples, force_cpu=force_cpu)
    set_world_studio(scene, base_rgb=(0.0042, 0.0053, 0.0082), refl_strength=0.72)

    # Dark honed slate / smoked walnut chess stage (refined low-glare reflection)
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 20.0, 0.0))
    table = bpy.context.active_object
    table.name = "StageTable"
    table.scale = (600.0, 420.0, 1.0)
    bpy.ops.object.transform_apply(scale=True)
    table.data.materials.append(
        make_dark_slate_table_material(
            checker_strength=0.45,
            roughness_base=0.23,
            warm_wood=0.30,
            spec_level=0.38,
            coat_weight=0.09,
        )
    )

    # Seamless optical studio cyclorama
    add_studio_backdrop_panel(scene, mode="intro")

    # Pure, iconic two-King face-off (hero scale, subtle staggered cinema depth)
    mat_silver = make_silver_king_material(dim_factor=0.96)
    mat_gunmetal = make_gunmetal_king_material(copper_tint=1.28, dim_factor=1.0)

    wk = load_stl_piece(stl_dir, "King", target_height=61.0, name="HeroWhiteKing")
    wk.data.materials.append(mat_silver)
    wk.location = (-27.5, -2.0, 0.0)
    wk.rotation_euler = (0.0, 0.0, math.radians(-35.0))

    bk = load_stl_piece(stl_dir, "King", target_height=61.0, name="HeroBlackKing")
    bk.data.materials.append(mat_gunmetal)
    bk.location = (27.5, -8.0, 0.0)
    bk.rotation_euler = (0.0, 0.0, math.radians(34.0))

    # Camera: 72mm cinema lens, low-angle slight upward tilt ->
    # Kings occupy y=57%..92%, reflection fills 92%..100%, upper 12%..55% is pure #0E1117 negative space!
    cam_d = bpy.data.cameras.new("StageCam")
    cam_d.sensor_fit = "HORIZONTAL"
    cam_d.sensor_width = 36.0
    cam_d.lens = 72.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_distance = 240.0
    cam_d.dof.aperture_fstop = 2.6
    cam = bpy.data.objects.new("StageCam", cam_d)
    cam.location = (0.0, -245.0, 19.0)
    look_at = Vector((0.0, 0.0, 73.0))
    cam.rotation_euler = (look_at - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam

    # === Sculpted Dual-Identity Studio Lighting ===
    # 1. Left Cool-Silver Strip Key (tighter spread aimed higher on crown/neck to prevent left floor hotspot)
    add_area_light(
        scene, "SilverKeyLeft",
        loc=(-118.0, -34.0, 86.0), target=(-26.0, -2.0, 39.0),
        energy=68000.0, color=(0.82, 0.90, 1.0),
        size_x=30.0, size_y=86.0, spread_deg=41.0, cast_shadow=True,
    )
    # 2. Left-Rear Cool Rim tracing White King's silhouette & crown bevel
    add_area_light(
        scene, "SilverRimBack",
        loc=(-68.0, 72.0, 74.0), target=(-27.5, -2.0, 38.0),
        energy=96000.0, color=(0.74, 0.87, 1.0),
        size_x=18.0, size_y=78.0, spread_deg=44.0, cast_shadow=False,
    )
    # 3. Soft Cool Cross-Fill on White King's inner right cheek (gentle depth gradient, not flat white)
    add_area_light(
        scene, "SilverSoftFill",
        loc=(-10.0, -135.0, 48.0), target=(-27.5, -2.0, 30.0),
        energy=14000.0, color=(0.74, 0.84, 0.98),
        size_x=36.0, size_y=52.0, spread_deg=54.0, cast_shadow=False,
    )
    # 4. Right Dramatic Warm-Copper Rim sculpting the Black King's crown, cross & turned base
    add_area_light(
        scene, "CopperRimRight",
        loc=(102.0, 42.0, 74.0), target=(27.5, -8.0, 34.0),
        energy=360000.0, color=(1.0, 0.34, 0.09),
        size_x=18.0, size_y=94.0, spread_deg=44.0, cast_shadow=True,
    )
    # 5. Right Lower Warm-Copper Accent Strip (illuminates Black King's lower stem & warm table reflection)
    add_area_light(
        scene, "CopperLowStrip",
        loc=(92.0, -22.0, 26.0), target=(27.5, -8.0, 16.0),
        energy=82000.0, color=(1.0, 0.38, 0.11),
        size_x=14.0, size_y=46.0, spread_deg=46.0, cast_shadow=False,
    )
    # 6. Restrained Cool Steel Key on Black King's left-front flank (keeps gunmetal dark & moody!)
    add_area_light(
        scene, "SteelFillRight",
        loc=(4.0, -124.0, 62.0), target=(27.5, -8.0, 32.0),
        energy=28000.0, color=(0.72, 0.83, 0.98),
        size_x=28.0, size_y=58.0, spread_deg=46.0, cast_shadow=False,
    )
    # 7. Subtle Board Grazing Key (diffuse-biased so subtle walnut/slate squares read without bright floor glare!)
    add_area_light(
        scene, "BoardDiffuseFill",
        loc=(0.0, -45.0, 88.0), target=(0.0, -18.0, 0.0),
        energy=16000.0, color=(0.82, 0.86, 0.94),
        size_x=115.0, size_y=55.0, spread_deg=70.0, cast_shadow=False, glossy=False, diffuse=True,
    )
    return scene, backend


def build_summary_scene(stl_dir: pathlib.Path, samples: int, force_cpu: bool):
    """Stage 2: Ultra-clean dark studio stage (#0D1016) with restrained dual-tone top
    beams (cool silver + warm amber), quiet reflective dark slate horizon, and low-contrast
    soft-focus King silhouettes tucked into the lower side edges so center 10%-86%
    stays spotless and legible for large score & game-list overlays."""
    scene, backend = reset_scene(samples, force_cpu=force_cpu)
    set_world_studio(scene, base_rgb=(0.0036, 0.0046, 0.0072), refl_strength=0.45)

    # Quiet dark honed slate floor (low glare, subtle horizon sheen)
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 40.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "SummaryFloor"
    floor.scale = (640.0, 460.0, 1.0)
    bpy.ops.object.transform_apply(scale=True)
    floor.data.materials.append(
        make_dark_slate_table_material(
            checker_strength=0.10,
            roughness_base=0.31,
            warm_wood=0.08,
            spec_level=0.30,
            coat_weight=0.05,
        )
    )

    # Seamless dual-beam dark studio cyclorama
    add_studio_backdrop_panel(scene, mode="summary")

    # Low-contrast, soft-focus 3D King silhouettes tucked unobtrusively at lower left & right edges
    mat_silver_dim = make_silver_king_material(dim_factor=0.28)
    mat_gun_dim = make_gunmetal_king_material(copper_tint=1.08, dim_factor=0.58)

    wk = load_stl_piece(stl_dir, "King", target_height=47.0, name="EdgeWhiteKing")
    wk.data.materials.append(mat_silver_dim)
    wk.location = (-74.0, 48.0, 0.0)
    wk.rotation_euler = (0.0, 0.0, math.radians(-32.0))

    bk = load_stl_piece(stl_dir, "King", target_height=47.0, name="EdgeBlackKing")
    bk.data.materials.append(mat_gun_dim)
    bk.location = (74.0, 48.0, 0.0)
    bk.rotation_euler = (0.0, 0.0, math.radians(32.0))

    # Camera: 62mm lens, dreamy cinema bokeh on edge Kings (f/0.55 focused well forward)
    # so edge silhouettes stay soft, understated, and never compete with central typography.
    cam_d = bpy.data.cameras.new("SummaryCam")
    cam_d.sensor_fit = "HORIZONTAL"
    cam_d.sensor_width = 36.0
    cam_d.lens = 62.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_distance = 105.0
    cam_d.dof.aperture_fstop = 0.55
    cam = bpy.data.objects.new("SummaryCam", cam_d)
    cam.location = (0.0, -255.0, 17.0)
    look_at = Vector((0.0, 0.0, 86.0))
    cam.rotation_euler = (look_at - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam

    # === Restrained Architectural Rim Rig (Zero Floor Hotspots!) ===
    # 1. Left Edge Soft Cool-Silver Rim tracing White King silhouette quietly
    add_area_light(
        scene, "EdgeSilverRim",
        loc=(-134.0, 76.0, 56.0), target=(-74.0, 48.0, 24.0),
        energy=48000.0, color=(0.66, 0.82, 1.0),
        size_x=18.0, size_y=64.0, spread_deg=42.0, cast_shadow=False,
    )
    # 2. Right Edge Soft Warm-Copper Rim tracing Black King silhouette quietly
    add_area_light(
        scene, "EdgeCopperRim",
        loc=(134.0, 76.0, 56.0), target=(74.0, 48.0, 24.0),
        energy=86000.0, color=(1.0, 0.42, 0.14),
        size_x=18.0, size_y=64.0, spread_deg=42.0, cast_shadow=False,
    )
    # 3. Very subtle diffuse-only horizon graze so dark slate floor has gentle depth without glare blocks
    add_area_light(
        scene, "HorizonCoolDiffuse",
        loc=(-60.0, 45.0, 62.0), target=(-48.0, -25.0, 0.0),
        energy=8500.0, color=(0.56, 0.74, 1.0),
        size_x=90.0, size_y=45.0, spread_deg=65.0, cast_shadow=False, glossy=False, diffuse=True,
    )
    add_area_light(
        scene, "HorizonWarmDiffuse",
        loc=(60.0, 45.0, 62.0), target=(48.0, -25.0, 0.0),
        energy=8000.0, color=(1.0, 0.54, 0.22),
        size_x=90.0, size_y=45.0, spread_deg=65.0, cast_shadow=False, glossy=False, diffuse=True,
    )
    return scene, backend


def png16_to_webp(png_path: pathlib.Path, webp_path: pathlib.Path, quality: int = 94):
    """Convert rendered 16-bit PNG to banding-free 8-bit WebP using deterministic TPDF dither."""
    import subprocess
    import numpy as np

    # Read full 16-bit AgX+sRGB values without double-linearizing!
    img = bpy.data.images.load(str(png_path), check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size[0], img.size[1]
    px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))[::-1, :, :3]
    bpy.data.images.remove(img)

    # Deterministic TPDF dither (±0.85 LSB in 8-bit space) eliminates dark-gradient concentric rings
    rng = np.random.default_rng(20261218)
    dither = (rng.uniform(-0.5, 0.5, size=px.shape) + rng.uniform(-0.5, 0.5, size=px.shape)) * 0.85
    rgb8 = np.clip(np.round(px * 255.0 + dither), 0, 255).astype(np.uint8)

    dithered_png = png_path.with_name(png_path.stem + "_dither8.png")
    try:
        from PIL import Image
        Image.fromarray(rgb8, mode="RGB").save(webp_path, format="WEBP", quality=quality, method=6)
        return
    except ImportError:
        raw_path = png_path.with_name(png_path.stem + "_rgb8.raw")
        raw_path.write_bytes(rgb8.tobytes())
        code = (
            "from PIL import Image; "
            f"data = open({str(raw_path)!r}, 'rb').read(); "
            f"im = Image.frombytes('RGB', ({w}, {h}), data); "
            f"im.save({str(webp_path)!r}, format='WEBP', quality={quality}, method=6)"
        )
        subprocess.run(["python3", "-c", code], check=True)
        raw_path.unlink(missing_ok=True)
        _ = dithered_png


def render_one(name: str, builder, args):
    scene, backend = builder(args.stl_dir, args.samples, args.cpu)
    tmp_dir = args.tmp_dir or (pathlib.Path(tempfile.gettempdir()) / "agi-chess-stage-render")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    png_path = tmp_dir / f"{name}.png"
    webp_path = args.out_dir / f"{name}.webp"

    scene.render.filepath = str(png_path)
    print(f"[{name}] Rendering {WIDTH}x{HEIGHT} @ {args.samples} samples ({backend}) -> {png_path}")
    bpy.ops.render.render(write_still=True)
    png16_to_webp(png_path, webp_path, quality=94)
    print(f"[{name}] Saved {webp_path} ({webp_path.stat().st_size} bytes)")


def main():
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.only in ("all", "intro"):
        render_one("stage-intro-blender-ref", build_intro_scene, args)
    if args.only in ("all", "summary"):
        render_one("stage-summary", build_summary_scene, args)


if __name__ == "__main__":
    main()

"""Stage local-only dependencies from the audited Nexus 0.1 Beta file list."""
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SUMS = "b45466a5d370ca8257b99eace795e48682dd4f96ee91769989c1476bd4f5c490"
HOTFIX_SUMS = "c238f0ad37555872598793b559f5713aba77c5fde91b5d68cfed2a950d814434"
COMPILED = {"Planeptune Studio.exe", "Planeptune Studio.exe.config", "svs-mod-manager.exe",
            "svs-lua.exe", "SceneGpu.dll"}
# New source modules are not listed in the signed-off 0.1 dependency inventory.
# List them explicitly so tests, local probes and game data stay out of packages.
IMPORT_MODULES = (
    "donor_legacy_motion", "donor_legacy_rig", "donor_pssg_channels",
    "donor_legacy_tables", "donor_sample_channels",
    "donor_auxiliary", "donor_auxiliary_project", "donor_auxiliary_sound", "donor_auxiliary_thumbs",
    "donor_data_vii", "donor_battle_parts", "donor_cl3", "donor_cl3_children", "donor_gbin", "donor_ps3_tables", "donor_stcm", "motion_channels", "donor_lip",
    "donor_structured", "donor_unity_data", "donor_cri_data", "donor_ue_data",
    "donor_legacy_data", "donor_legacy_media_data", "donor_motion_portrait", "donor_portrait_playback", "donor_loose_media", "donor_legacy_image", "donor_action_data",
    "donor_action_parameters", "donor_action_shader", "donor_action_ui", "donor_action_combat",
    "donor_bank_index", "donor_embedded_media", "donor_movie", "donor_switch_media", "donor_sound_names",
    "donor_noire_world", "donor_noire_layout", "donor_noire_extra", "donor_noire_exi",
    "donor_ninja_world", "donor_ninja_layout", "donor_pssg_world", "donor_inner_pssg", "donor_co3",
    "donor_ps3_assets", "donor_ps3_dae",
    "donor_cat_model", "donor_cat_effects", "donor_cat_world", "donor_cat_channels", "donor_legacy_world", "donor_ffu",
    "donor_legacy_model", "donor_legacy_pssg", "donor_legacy_tmd", "donor_legacy_noire", "donor_legacy_anm",
    "donor_switch_index", "donor_console_gear", "donor_costume_motion",
    "donor_collision", "gx_extra_data", "viir_samples", "gx_object_data", "gx_bsp", "gx_shader_data", "gx_effect_data", "donor_mpd",
    "gx_motion_channels", "gx_sequences", "gx_material_data", "gx_sskk", "gx_sskk_image", "donor_ue_motion", "donor_ue_timeline", "donor_ue_pose",
    "donor_unity_motion", "donor_unity_motion_storage", "donor_unity_motion_legacy",
    "donor_pose", "donor_unity_rig", "donor_unity_sample", "donor_unity_prefab", "donor_unity_prefab_catalog",
    "donor_unity_prefab_geometry", "donor_unity_prefab_material", "donor_unity_variant_sources",
    "unity_world_sources", "unity_world_geometry", "unity_world_layers", "unity_world_locator",
    "donor_unity_fields", "donor_unity_address", "donor_unity_metadata",
    "donor_unity_shader", "donor_unity_startup", "donor_unity_resources", "donor_unity_preview", "donor_unity_skin", "donor_unity_motion_names",
    "donor_ue_bake", "donor_ue_colour", "donor_ue_core", "donor_ue_material", "donor_ue_mesh", "donor_ue_model",
    "donor_ue_registry", "donor_ue_search", "donor_ue_resources", "donor_ue_shader",
    "donor_icu_names", "donor_icu_resources", "donor_icu_tables", "donor_icu_trie",
    "donor_ue_preview", "donor_ue_texture", "donor_ue_world", "donor_slate",
    "donor_ue_collision", "donor_ue_locations", "donor_ue_terrain", "donor_ue_terrain_paint",
    "donor_ninja_assets", "donor_ninja_binary", "donor_ninja_physics", "donor_ninja_motion_data", "donor_ninja_shader",
    "donor_ninja_data", "donor_ninja_fx", "donor_ninja_tables", "donor_ninja_ui", "donor_ninja_aux",
    "donor_noire_data", "donor_noire_db", "donor_noire_script",
    "console_tid", "donor_ism_diagnostics", "donor_ism_materials", "donor_ism_blend", "donor_cl3_image",
    "virtual_stars_index", "virtual_stars_material", "virtual_stars_gear", "virtual_stars_data",
    "virtual_stars_layout",
    "super_rpg", "super_rpg_atlas", "super_rpg_audio", "super_rpg_data", "super_rpg_json",
    "super_rpg_model", "super_rpg_playback", "super_rpg_pose", "super_rpg_render",
    "super_rpg_spine", "super_rpg_surface", "super_rpg_ui", "super_rpg_world", "donor_legacy_layout",
    "viir", "viir_data", "viir_face", "viir_image", "viir_material", "viir_media", "viir_mesh",
    "viir_motion", "viir_names", "viir_people", "viir_world", "viir_gear", "viir_layout",
)


def source_path(name):
    if name.startswith("Tools/ModManager/") and name.endswith((".py", ".cs", ".shader")):
        return ROOT / name.removeprefix("Tools/ModManager/")
    if name == "Editor/lua_package.py":
        return ROOT / "lua/lua_package.py"
    if name == "SDK/Runtime/cri_tables.py":
        return ROOT / "tools/cri_tables.py"
    if name.startswith("SDK/Extensions/") or name in {"Copy-Workspace.py", "Test-Station.ps1"}:
        return ROOT / name
    return None


def stage(base, dest):
    if dest != (ROOT / "build/Studio").resolve() or dest == base or base in dest.parents or dest in base.parents:
        raise ValueError("Use separate source, runtime and build directories.")
    sums = (base / "SHA256SUMS.txt").read_bytes()
    manifest = hashlib.sha256(sums).hexdigest()
    if manifest not in (SUMS, HOTFIX_SUMS):
        raise ValueError("Expected the version folder of Planeptune Studio 0.1 Beta or 0.1 Beta.1.")
    paths = []
    entries = sums.decode("utf8").splitlines()
    if manifest == SUMS:
        # This source module did not ship with the original runtime.
        entries.append("  Tools/ModManager/editor/steam_11797782.py")
    entries.extend(f"  Tools/ModManager/editor/{name}.py" for name in IMPORT_MODULES)
    for line in entries:
        digest, name = line.split("  ", 1)
        if name in COMPILED:
            continue
        target = dest / name
        if not target.resolve().is_relative_to(dest) or target.is_symlink():
            raise ValueError(f"Unsafe output path: {name}")
        src = source_path(name)
        data = (src or base / name).read_bytes()
        if src is None and hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected runtime file: {name}")
        paths.append((target, data))
    for target, data in paths:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.stat().st_nlink != 1:
            raise ValueError(f"Linked output file: {target.name}")
        target.write_bytes(data)
    print(f"Staged {len(paths)} files from source and verified local dependencies.")


if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]).resolve(strict=True))

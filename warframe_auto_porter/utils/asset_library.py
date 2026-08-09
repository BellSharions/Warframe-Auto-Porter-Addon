import re
from pathlib import Path

import bpy

from .. import constants
from ..constants import AL_exceptions


def get_al_path(lib_name=None):
    if lib_name is None:
        lib_name = constants.AL_LIBRARY_NAME
    filepaths = bpy.context.preferences.filepaths
    lib = filepaths.asset_libraries.get(lib_name)
    if not lib or not lib.path:
        return None
    return lib.path


def is_al_configured():
    lib_path = get_al_path()
    return bool(lib_path) and Path(lib_path).is_dir()


def scan_al_blend_files(lib_path):
    result = []
    for f in Path(lib_path).iterdir():
        if f.suffix != ".blend":
            continue
        if not f.name.startswith("Asset Lib"):
            continue
        bracket_match = re.search(r"\((\w+)\)", f.stem)
        if bracket_match:
            bracketed_name = bracket_match.group(1).lower()
            if bracketed_name in AL_exceptions:
                continue
        result.append(f)
    return sorted(result)


def link_asset_library_materials(objects):
    lib_path = get_al_path()
    if not lib_path:
        print(
            f"WARNING: Asset library '{constants.AL_LIBRARY_NAME}' not found in Blender preferences"
        )
        return

    blend_files = scan_al_blend_files(lib_path)
    if not blend_files:
        print(f"WARNING: No Asset Lib blend files found in '{lib_path}'")
        return

    local_names = set()
    for obj in objects:
        if obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            if not slot.material or slot.material.library is not None:
                continue
            if re.search(r"\.\d{3}$", slot.material.name):
                continue
            local_names.add(slot.material.name)

    if not local_names:
        return

    for blend_file in blend_files:
        try:
            with bpy.data.libraries.load(str(blend_file), assets_only=True, link=True) as (
                data_from,
                data_to,
            ):
                for mat_name in data_from.materials:
                    if mat_name in local_names:
                        data_to.materials.append(mat_name)
        except Exception as e:
            print(f"WARNING: Failed to load '{blend_file.name}': {e}")
            continue

    linked_map = {}
    for blend_file in blend_files:
        for mat_name in local_names:
            if mat_name in linked_map:
                continue
            target_name = f"{mat_name} [{blend_file.name}]"
            for mat in bpy.data.materials:
                if mat.library is not None and mat.name_full == target_name:
                    linked_map[mat_name] = mat
                    break

    for obj in objects:
        if obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            if not slot.material or slot.material.library is not None:
                continue
            if slot.material.name in linked_map:
                slot.material = linked_map[slot.material.name]

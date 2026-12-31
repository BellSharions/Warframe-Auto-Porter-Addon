import os
import re

import bpy

from ..utils.helpers import containstexture
from ..utils.socket_utils import set_modifier_input
from .matcher import find_shader_material
from .parser import parse_value
from .processor import (
    append_gn_node_groups,
    find_or_create_nodifier,
    load_texture_image,
    resolve_texture_locations,
    set_geometry_node_parameters,
)

GN_PREFIX = "Gn. "

_TEXT_NAME_CACHE = {}


def _blend_mtime(blend_path):
    try:
        return os.path.getmtime(bpy.path.abspath(blend_path))
    except OSError:
        return None


def _cached_text_names(blend_path):
    cached = _TEXT_NAME_CACHE.get(blend_path)
    if cached is None:
        return None
    mtime, names = cached
    if mtime != _blend_mtime(blend_path):
        return None
    return names


def get_geonode_text(material):
    if material.library is None:
        return None
    blend_path = material.library.filepath
    existing = bpy.data.texts.get(material.name)
    if existing and existing.library and existing.library.filepath == blend_path:
        return existing.as_string()

    names = _cached_text_names(blend_path)
    if names is None:
        with bpy.data.libraries.load(blend_path, link=True, assets_only=False) as (
            data_from,
            data_to,
        ):
            names = frozenset(data_from.texts)
            if material.name in names:
                data_to.texts = [material.name]
        _TEXT_NAME_CACHE[blend_path] = (_blend_mtime(blend_path), names)
    elif material.name in names:
        with bpy.data.libraries.load(blend_path, link=True, assets_only=False) as (
            _data_from,
            data_to,
        ):
            data_to.texts = [material.name]

    if material.name not in names:
        return None
    text = bpy.data.texts.get(material.name)
    return text.as_string() if text else None


def parse_geonode_text(text):
    group_name = None
    parameters = {}
    textures = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("Gn. "):
            group_name = line
        elif line.startswith("FX = ") or line.startswith("PIGMENT = "):
            value = line.split("=", 1)[1].strip()
            if value and value != "NONE":
                parameters[value.lower()] = True
        elif line.startswith("TX:"):
            key, value = line[3:].split("=", 1)
            textures[key.strip().lower()] = value.strip()
        elif line.startswith("VS:"):
            key, value = line[3:].split("=", 1)
            parameters[key.strip().lower()] = parse_value(value.strip())
    return group_name, parameters, textures


def setup_al_geonodes_for_objects(objects, props):
    processed = {}
    for obj in objects:
        if obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            material = slot.material
            if not material or material.library is None:
                continue
            if material not in processed:
                processed[material] = _resolve_material(material, props)
            node_group, parameters, textures = processed[material]
            if node_group is None:
                continue
            mod = find_or_create_nodifier(obj, node_group)
            set_geometry_node_parameters(mod, node_group, parameters)
            if textures:
                set_geometry_node_textures(mod, node_group, textures, props)


def _resolve_material(material, props):
    text = get_geonode_text(material)
    if not text:
        return None, None, {}
    group_name, parameters, textures = parse_geonode_text(text)
    if not parameters and not textures:
        return None, None, {}
    node_group = resolve_gn_group(material, group_name, parameters, props.shader_library_path)
    return node_group, parameters, textures


def set_geometry_node_textures(mod, ng, textures, props):
    texture_locations = resolve_texture_locations(textures, props)
    for item in ng.interface.items_tree:
        if item.item_type != "SOCKET" or item.in_out != "INPUT":
            continue
        if item.bl_socket_idname != "NodeSocketImage":
            continue
        for tex_name, filename in sorted(texture_locations.items()):
            if not containstexture(tex_name.split()[0], item.name):
                continue
            img = load_texture_image(filename, item.name)
            if img is None:
                continue
            set_modifier_input(mod, item.identifier, img)
            print(f"Setting geometry node texture: {item.name} = {filename}")
            break


def resolve_gn_group(material, group_name, parameters, shader_library_path):
    if group_name:
        node_group = _resolve_by_name(material, group_name, shader_library_path)
        if node_group is not None:
            return node_group
    return _resolve_by_sockets(material, parameters, shader_library_path)


def _resolve_by_name(material, group_name, shader_library_path):
    node_group = _match_by_name(_loaded_gn_groups(), group_name)
    if node_group is not None:
        return node_group
    append_gn_node_groups(material.library.filepath)
    node_group = _match_by_name(_loaded_gn_groups(), group_name)
    if node_group is not None:
        return node_group
    shader_blend = _find_shader_blend(material, group_name, shader_library_path)
    if shader_blend:
        append_gn_node_groups(shader_blend)
        node_group = _match_by_name(_loaded_gn_groups(), group_name)
        if node_group is not None:
            return node_group
    return None


def _resolve_by_sockets(material, parameters, shader_library_path):
    node_group = _match_by_sockets(_loaded_gn_groups(), parameters)
    if node_group is not None:
        return node_group
    append_gn_node_groups(material.library.filepath)
    node_group = _match_by_sockets(_loaded_gn_groups(), parameters)
    if node_group is not None:
        return node_group
    shader_blend = _find_shader_blend(material, None, shader_library_path)
    if shader_blend:
        append_gn_node_groups(shader_blend)
        node_group = _match_by_sockets(_loaded_gn_groups(), parameters)
        if node_group is not None:
            return node_group
    return None


def _loaded_gn_groups():
    return [
        ng for ng in bpy.data.node_groups if ng.type == "GEOMETRY" and ng.name.startswith("Gn. ")
    ]


def _match_by_name(candidates, group_name):
    for ng in candidates:
        if _matches_name(ng.name, group_name):
            return ng
    return None


def _matches_name(candidate, target):
    if candidate == target:
        return True
    return re.sub(r"\.\d+$", "", candidate) == target


def _match_by_sockets(candidates, parameters):
    needed = {name.split()[0] for name in parameters}
    if not needed:
        return None
    best_ng = None
    best_score = 0
    for ng in candidates:
        available = {
            item.name.lower().split()[0]
            for item in ng.interface.items_tree
            if item.item_type == "SOCKET" and item.in_out == "INPUT"
        }
        score = len(needed & available)
        if score > best_score:
            best_ng, best_score = ng, score
    return best_ng


def _find_shader_blend(material, group_name, shader_library_path):
    if not shader_library_path:
        return None
    shader_name = _shader_name_from_group(group_name)
    if not shader_name:
        shader_name = _shader_name_from_material(material)
    if not shader_name:
        return None
    blend_path, error = find_shader_material(shader_name, shader_library_path)
    if error:
        return None
    return blend_path


def _shader_name_from_group(group_name):
    if not group_name:
        return None
    rest = group_name[len(GN_PREFIX) :] if group_name.startswith(GN_PREFIX) else group_name
    return rest.split()[0] if rest else None


def _shader_name_from_material(material):
    if not material.node_tree:
        return None
    for node in material.node_tree.nodes:
        if node.type == "GROUP" and node.node_tree and node.node_tree.name.startswith("Sh. "):
            return node.node_tree.name[len("Sh. ") :].split()[0]
    return None

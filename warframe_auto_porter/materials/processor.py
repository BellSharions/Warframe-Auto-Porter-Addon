import os
import re
from pathlib import Path

import bpy

from ..constants import special_ignores, special_reset_rules, special_skips, special_skips_mat
from ..utils.extraction import extract_texture_with_cli
from ..utils.helpers import containstexture
from ..utils.path_utils import find_internal_texture_path
from ..utils.socket_utils import reset_default, set_default, set_modifier_input

VALID_SOCKET_TYPES = {"BOOLEAN", "INT", "COLOR", "VECTOR", "VALUE", "RGBA"}


def find_or_create_nodifier(obj, ng):
    for mod in obj.modifiers:
        if mod.type == "NODES" and mod.node_group == ng:
            return mod
    mod = obj.modifiers.new(name=ng.name, type="NODES")
    mod.node_group = ng
    return mod


def match_socket_value(socket_name, parameters, skip_names=None):
    socket_name_lower = socket_name.lower()
    if skip_names:
        for skip in skip_names:
            if skip in socket_name_lower:
                return None, False, True

    value = None
    found_match = False

    if "/" in socket_name:
        base_name, second_part = socket_name.split("/", 1)
        base_name_lower = base_name.lower()
        second_part_lower = second_part.lower()

        for part in [base_name_lower, second_part_lower]:
            if part in parameters:
                value = parameters[part]
                found_match = True
                break

    if not found_match and any(
        socket_name.endswith(x) for x in ("XYZ", "X", "Y", "Z", "W", "Alpha")
    ):
        base_name = socket_name.split(" ")[0].lower()
        if base_name in parameters:
            param_val = parameters[base_name]

            if socket_name.endswith("XYZ"):
                value = param_val
            elif socket_name.endswith("X"):
                value = param_val if isinstance(param_val, (int, float)) else param_val[0]
            elif socket_name.endswith("Y"):
                value = param_val if isinstance(param_val, (int, float)) else param_val[1]
            elif socket_name.endswith("Z"):
                value = param_val if isinstance(param_val, (int, float)) else param_val[2]
            elif socket_name.endswith(("W", "Alpha")):
                value = param_val if isinstance(param_val, (int, float)) else param_val[3]
            found_match = True

    if not found_match and socket_name_lower in parameters:
        value = parameters[socket_name_lower]
        found_match = True

    if not found_match and socket_name not in special_reset_rules:
        if socket_name_lower.endswith("= none") or "=" in socket_name_lower:
            lookup_name = socket_name_lower
        else:
            lookup_name = socket_name.split(" ")[0].lower()

        if lookup_name in parameters:
            value = parameters[lookup_name]
            found_match = True

    return value, found_match, False


def append_gn_node_groups(blend_path):
    try:
        with bpy.data.libraries.load(blend_path, link=False, assets_only=False) as (
            data_from,
            data_to,
        ):
            names = [
                n
                for n in data_from.node_groups
                if n and n.startswith("Gn. ") and n not in bpy.data.node_groups
            ]
            data_to.node_groups = names
    except Exception as e:
        print(f"Could not load gn groups from {blend_path}: {e!s}")


def set_geometry_node_parameters(mod, ng, parameters):
    should_reset = bpy.context.scene.warframe_tools_props.RESET_PARAMETERS
    for item in ng.interface.items_tree:
        if item.item_type != "SOCKET" or item.in_out != "INPUT":
            continue
        socket_name = item.name
        socket_type = item.bl_socket_idname

        try:
            value, found_match, skipped = match_socket_value(socket_name, parameters, special_skips)
            if skipped:
                continue

            if not found_match and should_reset and socket_name in special_reset_rules:
                value = special_reset_rules[socket_name]
                found_match = True

            if found_match:
                if socket_type == "NodeSocketBool":
                    value = bool(value)
                elif socket_type == "NodeSocketInt":
                    value = int(value) if isinstance(value, (int, float)) else value
                elif socket_type == "NodeSocketFloat":
                    value = float(value) if isinstance(value, (int, float)) else value
                elif socket_type == "NodeSocketVector":
                    if isinstance(value, (list, tuple)) and len(value) >= 3:
                        value = tuple(float(v) for v in value[:3])
                    else:
                        value = (float(value), float(value), float(value))
                elif socket_type == "NodeSocketColor":
                    if isinstance(value, (list, tuple)) and len(value) >= 4:
                        value = tuple(float(v) for v in value[:4])
                    elif isinstance(value, (int, float)):
                        value = (float(value), float(value), float(value), 1.0)
                    else:
                        value = (0.5, 0.5, 0.5, 1.0)
                if value is None:
                    continue
                set_modifier_input(mod, item.identifier, value)
            elif should_reset:
                if socket_type == "NodeSocketBool":
                    set_modifier_input(mod, item.identifier, False)
                elif socket_type == "NodeSocketInt":
                    set_modifier_input(mod, item.identifier, 0)
                elif socket_type == "NodeSocketFloat":
                    set_modifier_input(mod, item.identifier, 0.0)
                elif socket_type == "NodeSocketVector":
                    set_modifier_input(mod, item.identifier, (0.0, 0.0, 0.0))
                elif socket_type == "NodeSocketColor":
                    set_modifier_input(mod, item.identifier, (0.5, 0.5, 0.5, 1.0))

        except Exception as e:
            print(f"Exception processing geometry node {socket_name}: {e!s}")


def connect_geometry_node_parameters(obj, node_group_map, parameters, shader_data_filtered):
    for param_name, param_value in (parameters | shader_data_filtered).items():
        if param_value == 0:
            continue
        if param_name.lower() in node_group_map:
            ng = node_group_map[param_name.lower()]
            mod = find_or_create_nodifier(obj, ng)
            set_geometry_node_parameters(mod, ng, parameters)


def connect_textures_and_parameters(
    material,
    node_group,
    parameters,
    textures,
    path_to_textures,
    texture_locations,
    labeled_reroutes,
    shader_data,
    hierarchy_data,
):
    group_tree = node_group.node_tree
    group_name_lower = group_tree.name.lower()
    if "final tweaks" in group_name_lower:
        return

    if node_group.label.lower() in parameters:
        full_key = None
        for key in parameters:
            if f"{node_group.label.lower()} =" in key:
                full_key = key
                break

        if full_key:
            search_term = full_key.split("=")[1].strip().lower()
            for nodegroup_to_link in bpy.data.node_groups:
                if search_term in nodegroup_to_link.name.lower():
                    node_group.node_tree = nodegroup_to_link
                    break

    if "vertex shader" in group_name_lower:
        for input_socket in node_group.inputs:
            if input_socket.name.lower() in shader_data:
                set_default(input_socket, True)
            else:
                set_default(input_socket, False)

        return

    props = bpy.context.scene.warframe_tools_props
    empty_images_before_setup = props.EMPTY_IMAGES_BEFORE_SETUP
    replace_images = props.REPLACE_IMAGES
    should_reset = props.RESET_PARAMETERS

    link_by_socket = {}
    for link in material.node_tree.links:
        link_by_socket.setdefault(link.to_socket.as_pointer(), link)

    for input_socket in node_group.inputs:
        socket_name = input_socket.name
        if input_socket.is_linked:
            incoming = link_by_socket.get(input_socket.as_pointer())
            current = (
                incoming.from_node if incoming is not None else input_socket.links[0].from_node
            )
            while True:
                if current.name.startswith("Reroute") and (
                    hasattr(current, "inputs") or current.inputs[0] is None
                ):
                    current = current.inputs[0]
                if current.name.startswith("Input") and (
                    isinstance(current, bpy.types.NodeSocket) or current.links[0] is None
                ):
                    incoming = link_by_socket.get(current.as_pointer())
                    current = (
                        incoming.from_node if incoming is not None else current.links[0].from_node
                    )
                else:
                    break
            if hasattr(current, "image"):
                if empty_images_before_setup:
                    current.image = None
                selected_list = texture_locations
                for tex_name, filename in selected_list.items():
                    if isinstance(filename, int):
                        continue
                    if not containstexture(tex_name, socket_name):
                        continue
                    try:
                        img = load_texture_image(filename, socket_name)
                        if img is None:
                            continue
                        if (current.image is None) or (
                            replace_images and current.image.name not in img.name
                        ):
                            current.image = img
                            img.alpha_mode = "CHANNEL_PACKED"
                            print(
                                f"Connected texture: {img.filepath} to {socket_name} in {node_group.name}"
                            )
                        break
                    except Exception as e:
                        print(f"Texture error: {e!s}")

                continue
        input_name = socket_name
        input_type = input_socket.type
        if input_type not in VALID_SOCKET_TYPES:
            if should_reset:
                reset_default(input_socket)
            continue
        try:
            value, found_match, skipped = match_socket_value(
                input_name, parameters, special_skips_mat
            )
            if skipped:
                continue

            if found_match:
                set_default(input_socket, value)
            elif should_reset:
                reset_default(input_socket)

        except Exception as e:
            print(f"Exception processing {input_name}: {e!s}")
            if should_reset:
                reset_default(input_socket)


def load_texture_image(filename, socket_name=""):
    props = bpy.context.scene.warframe_tools_props
    internal_path = filename
    path = Path(filename)
    if path.suffix.lower() in {"", ".png", ".tga"}:
        filename = str(path.with_suffix(props.texture_extension.removeprefix("*")))
    if not os.path.exists(filename):
        if not props.USE_EXTRACTOR:
            print(f"Could not load texture: {filename}")
            return None
        texture_format = props.texture_extension.replace("*.", "").upper()
        success = extract_texture_with_cli(
            props.extractor_path,
            props.cache_path,
            texture_format,
            find_internal_texture_path(internal_path),
            props.root,
            expected_file=filename,
        )
        if not success:
            print(f"Could not extract texture: {filename}")
            return None
    try:
        img = bpy.data.images.load(filename, check_existing=True)
    except Exception as e:
        print(f"Could not load texture {filename}: {e!s}")
        return None
    if "(sRGB)" in socket_name:
        img.colorspace_settings.name = "sRGB"
    else:
        img.colorspace_settings.name = "Non-Color"
    return img


def resolve_texture_locations(textures, props):
    texture_locations = {}
    if props.USE_ROOT_LOCATION:
        root_loc = str(props.root)
        if not str(props.root).endswith("/"):
            root_loc += "/"
        for key, value in textures.items():
            if os.path.isdir(str(Path(root_loc + value))):
                if not value.endswith("/"):
                    value += "/"
                onlyfiles = [
                    f
                    for f in os.listdir(str(Path(root_loc + value)))
                    if os.path.isfile(os.path.join(str(Path(root_loc + value)), f))
                ]
                for file in onlyfiles:
                    stem = Path(file).stem
                    match = re.search(r"_(\d+)$", stem)
                    idx = int(match.group(1)) if match else 0
                    texture_locations[key + " " + str(idx)] = str(Path(root_loc + value + file))
                continue
            texture_locations[key] = str(Path(root_loc + value))
    else:
        for key, value in textures.items():
            name = value.replace("\\", "/").rsplit("/", 1)[-1]
            texture_locations[key] = str(Path(props.path_to_textures) / name)
    return texture_locations


def setup_geometry_nodes(objects, material_data, shader_data):
    parameters = {
        key.split(":", 1)[-1].lower(): value
        for key, value in material_data.items()
        if not key.startswith("TX:")
    }
    for trigger_value, key_to_remove in special_ignores.items():
        if trigger_value.lower() in parameters and key_to_remove.lower() in parameters:
            del parameters[key_to_remove.lower()]

    node_groups_for_gn = [
        ng for ng in bpy.data.node_groups if ng.type == "GEOMETRY" and ng.name.startswith("Gn. ")
    ]

    shader_data_filtered = {}
    for shader_path in shader_data:
        path_parts = shader_path.split("/")
        if len(path_parts) >= 2:
            main_shader_name = path_parts[-2]
            shader_data_filtered[main_shader_name] = shader_data[shader_path]
    shader_names = {name.lower() for name in shader_data_filtered}
    node_group_map = {}
    for ng in node_groups_for_gn:
        words = ng.name[4:].split()
        key = words[0].lower()
        if len(words) > 1 and key in shader_names and words[1] != "VS":
            key = re.sub(r"\.\d{3}$", "", words[1]).lower()
        node_group_map[key] = ng

    for target in objects:
        connect_geometry_node_parameters(target, node_group_map, parameters, shader_data_filtered)
    return parameters


def set_material_properties(
    obj,
    material,
    material_data,
    path_to_textures,
    model_path,
    texture_locations,
    shader_data,
    hierarchy_data,
    gn_objects=None,
):
    textures = {}
    labeled_reroutes = []
    texture_locations = texture_locations
    path = (
        model_path
        if bpy.context.scene.warframe_tools_props.USE_ROOT_LOCATION
        else str(path_to_textures)
    )
    if not path.endswith("/"):
        path += "/"
    for key, value in material_data.items():
        if key.startswith("TX:"):
            result = value
            setone = False
            if "/" not in result and bpy.context.scene.warframe_tools_props.USE_ROOT_LOCATION:
                result = path + result
                setone = True
            if (
                not result.startswith("/")
                and "/" in result
                and bpy.context.scene.warframe_tools_props.USE_ROOT_LOCATION
                and not setone
            ):
                result = path + result
            textures[key[3:]] = result
    texture_locations = resolve_texture_locations(textures, bpy.context.scene.warframe_tools_props)

    if material.node_tree is None:
        print(f"Warning: Material '{material.name}' has no node tree, skipping")
        return

    node_groups = []
    for node in material.node_tree.nodes:
        if node.type == "REROUTE" and node.label.strip():
            input_unlinked = not node.inputs[0].is_linked
            output_unlinked = not node.outputs[0].is_linked

            if input_unlinked or output_unlinked:
                labeled_reroutes.append(node.label)
        if node.type == "GROUP" and node.node_tree:
            node_groups.append(node)
    parameters = setup_geometry_nodes(gn_objects or [obj], material_data, shader_data)
    for node in node_groups:
        if node.type != "GEOMETRY":
            connect_textures_and_parameters(
                material,
                node,
                parameters,
                textures,
                path_to_textures,
                texture_locations,
                labeled_reroutes,
                shader_data,
                hierarchy_data,
            )

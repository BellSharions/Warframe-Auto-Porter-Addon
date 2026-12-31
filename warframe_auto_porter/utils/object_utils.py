import bmesh
import bpy
import numpy as np


def convert_point_colors_to_corner(mesh):
    loops = mesh.loops

    color_attr_names = []
    for att in mesh.color_attributes:
        if att.domain == "POINT":
            color_attr_names.append(att.name)

    if not color_attr_names:
        return

    loop_vert = np.empty(len(loops), dtype=np.int32)
    loops.foreach_get("vertex_index", loop_vert)
    vert_count = len(mesh.vertices)

    for attr_name in color_attr_names:
        if attr_name not in mesh.color_attributes:
            continue

        color_attr = mesh.color_attributes[attr_name]
        if color_attr.is_internal or color_attr.is_required:
            continue

        old_name = color_attr.name
        new_attr = mesh.color_attributes.new(
            name=old_name, type=color_attr.data_type, domain="CORNER"
        )
        src = np.empty(vert_count * 4, dtype=np.float32)
        color_attr.data.foreach_get("color", src)
        new_attr.data.foreach_set("color", src.reshape(-1, 4)[loop_vert].ravel())
        new_attr.data.update()
        mesh.color_attributes.remove(color_attr)
        new_attr.name = old_name


def process_object(obj):
    if obj.type != "MESH":
        return
    me = obj.data
    if me.color_attributes:
        convert_point_colors_to_corner(me)
    if not bpy.context.scene.warframe_tools_props.LEVEL_IMPORT:
        me.flip_normals()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0001)
        bm.normal_update()
        bm.to_mesh(me)
        bm.free()
    me.shade_smooth()

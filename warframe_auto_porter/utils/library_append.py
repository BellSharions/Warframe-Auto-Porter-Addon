import bpy

from .texture_cleanup import cleanup_textures


def load_material_templates(blend_path, material_names, report=None):
    templates = {}
    wanted = list(dict.fromkeys(material_names))
    if not wanted:
        return templates

    before_images = set(bpy.data.images.keys())
    requested = []
    try:
        with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
            available = set(data_from.materials)
            requested = [name for name in wanted if name in available]
            data_to.materials = list(requested)
            loaded = data_to
    except Exception as e:
        if report is not None:
            report({"WARNING"}, f"Could not load from {blend_path}: {e!s}")
        return templates

    for name, material in zip(requested, loaded.materials, strict=False):
        if material is not None:
            templates[name] = material

    if report is not None:
        for name in wanted:
            if name not in templates:
                report({"ERROR"}, f"Failed to append material {name} from {blend_path}")

    new_images = set(bpy.data.images.keys()) - before_images
    if new_images and templates:
        cleanup_textures(next(iter(templates.values())), new_images, report)
    return templates


def load_gn_groups(blend_path, report=None):
    try:
        with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
            existing_groups = set(bpy.data.node_groups.keys())
            data_to.node_groups = [
                name
                for name in data_from.node_groups
                if name.startswith("Gn") and name not in existing_groups
            ]
    except Exception as e:
        if report is not None:
            report({"WARNING"}, f"Could not read node groups from {blend_path}: {e!s}")


def instantiate_material(template, base_name, obj, protected=(), copy=True, skip_linked=False):
    material = template.copy() if copy else template
    if base_name:
        old_materials = [
            mat
            for mat in bpy.data.materials
            if (mat.name.startswith(base_name + ".") or mat.name == base_name)
            and (not skip_linked or mat.library is None)
            and mat is not material
            and mat not in protected
        ]
        for old_mat in old_materials:
            old_mat.user_remap(material)
        for old_mat in old_materials:
            if old_mat.users == 0:
                bpy.data.materials.remove(old_mat)
        material.name = base_name
    elif obj is not None and obj.data is not None:
        material.name = f"{obj.data.name}_Material"
        if not obj.data.materials:
            obj.data.materials.append(material)
        else:
            obj.data.materials[0] = material
    return material


def discard_templates(templates):
    for template in {id(t): t for t in templates}.values():
        if template.users == 0:
            bpy.data.materials.remove(template)

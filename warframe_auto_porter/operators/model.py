import os
import re
import time

import bpy

from ..materials.matcher import get_best_material_from_blend, resolve_shader_blend
from ..materials.parser import parse_material_file
from ..materials.processor import set_material_properties, setup_geometry_nodes
from ..utils.extraction import clear_extraction_failures, extract_material_with_cli
from ..utils.library_append import (
    discard_templates,
    load_gn_groups,
    load_material_templates,
)
from ..utils.object_utils import process_object
from ..utils.path_utils import find_internal_path


class ImportModelOperator(bpy.types.Operator):
    bl_idname = "wm.import_model"
    bl_label = "Import Model"
    bl_description = "Import and process Warframe model"

    def execute(self, context):
        props = context.scene.warframe_tools_props
        clear_extraction_failures()
        bpy.ops.import_scene.gltf(
            filepath=str(bpy.context.scene.warframe_tools_props.model_file_path),
            guess_original_bind_pose=False,
            bone_heuristic="TEMPERANCE",
        )
        collections_dict = {}
        for obj in bpy.context.selected_objects:
            if obj.type != "MESH":
                continue
            # Credit: KptWeedy
            if bpy.context.scene.warframe_tools_props.LEVEL_IMPORT:
                obj.data.validate(clean_customdata=True)
                if len(obj.material_slots) > 0 and obj.material_slots[
                    0
                ].material.name.lower().startswith("hidden"):
                    obj.hide_render = True
                    obj.hide_viewport = True
                    continue
                material_name = ""
                if len(obj.material_slots) > 0 and obj.material_slots[0].material:
                    material_name = obj.material_slots[0].material.name
                    bpy.data.materials[material_name].use_fake_user = True

                if material_name:
                    if material_name not in collections_dict:
                        new_collection = bpy.data.collections.new(material_name)
                        bpy.context.scene.collection.children.link(new_collection)
                        collections_dict[material_name] = new_collection
                    else:
                        new_collection = collections_dict[material_name]

                    for collection in obj.users_collection:
                        collection.objects.unlink(obj)
                    new_collection.objects.link(obj)
            process_object(obj)
        if props.LEVEL_IMPORT and props.USE_AL:
            from ..utils.asset_library import link_asset_library_materials

            link_asset_library_materials(context.selected_objects)
            from ..materials.geonodes import setup_al_geonodes_for_objects

            setup_al_geonodes_for_objects(context.selected_objects, props)
        collections_dict = {}

        self.report({"INFO"}, "Model imported successfully")
        return {"FINISHED"}


def reusable_materials():
    materials = {}
    for mat in bpy.data.materials:
        path = mat.get("FullPath")
        if (
            mat.library is None
            and isinstance(path, str)
            and path
            and mat.node_tree
            and len(mat.node_tree.nodes) > 2
        ):
            materials.setdefault(path, mat)
    return materials


def assign_imported_material(targets, material):
    originals = {obj.material_slots[index].material for obj, index in targets}
    for obj, index in targets:
        obj.material_slots[index].material = material
    for original in originals:
        if original == material:
            continue
        if original.use_fake_user:
            material.use_fake_user = True
            if original.users == 1:
                original.use_fake_user = False
        if original.users == 0:
            bpy.data.materials.remove(original)


class ExperimentalModeOperator(bpy.types.Operator):
    bl_idname = "wm.experimental_mode"
    bl_label = "Auto Setup Mode"
    bl_description = "Import model and auto-setup materials from MaterialPath"

    def resolve_materials(self, context, props, existing):
        plan = []
        needed = {}
        users = {}

        for obj in context.selected_objects:
            if obj.type != "MESH":
                continue
            for index, slot in enumerate(obj.material_slots):
                mat = slot.material
                if not mat or mat.library is not None:
                    continue
                path = mat.get("FullPath")
                if not isinstance(path, str) or not path:
                    self.report({"WARNING"}, f"Object {obj.name} has no FullPath custom property")
                    continue
                users.setdefault(path, []).append((obj, index))

        for material_path, targets in users.items():
            internal_path = find_internal_path(material_path)
            material_file_path = os.path.join(props.root, internal_path) + ".txt"
            if material_path in existing:
                assign_imported_material(targets, existing[material_path])
                if internal_path and os.path.isfile(material_file_path):
                    try:
                        data, shaders, _ = parse_material_file(material_file_path)
                        setup_geometry_nodes([obj for obj, _ in targets], data, shaders)
                    except (OSError, ValueError) as e:
                        self.report({"WARNING"}, f"Could not read geometry node parameters: {e}")
                continue
            if not internal_path:
                self.report({"WARNING"}, f"Material path has no Lotus segment: {material_path}")
                continue

            if not os.path.exists(material_file_path):
                if props.USE_EXTRACTOR:
                    success = extract_material_with_cli(
                        props.extractor_path,
                        props.cache_path,
                        internal_path,
                        props.root,
                        expected_file=material_file_path,
                    )
                    if not success:
                        self.report({"ERROR"}, f"Failed to extract material: {internal_path}")
                        continue
                else:
                    self.report({"WARNING"}, f"Material file not found: {material_file_path}")
                    continue

            try:
                material_data, shader_data, hierarchy_data = parse_material_file(material_file_path)
            except Exception as e:
                self.report({"ERROR"}, f"Failed to parse material file: {e!s}")
                continue

            shader_candidates = []
            for key in shader_data:
                if isinstance(key, str) and "_p.hlsl" in key:
                    candidate = key.split("_p.hlsl")[0].split("/")[-2]
                    if candidate and candidate not in shader_candidates:
                        shader_candidates.append(candidate)

            if not shader_candidates:
                self.report({"WARNING"}, f"No shader found in material file: {material_file_path}")
                continue

            shader_blend_path, shader_name, error = resolve_shader_blend(
                shader_candidates, props.shader_library_path
            )
            if error:
                self.report({"WARNING"}, error)
                continue
            print(f"Found shader name: {shader_name}")

            print(f"Found shader: {shader_blend_path}")
            material_name = get_best_material_from_blend(
                shader_blend_path, material_data, shader_name
            )
            if not material_name:
                self.report({"ERROR"}, f"No suitable material found in {shader_blend_path}")
                continue

            print(f"Chosen material: {material_name}")
            plan.append(
                (
                    targets,
                    material_path,
                    shader_blend_path,
                    material_name,
                    material_data,
                    shader_data,
                    hierarchy_data,
                    material_file_path,
                )
            )
            needed.setdefault(shader_blend_path, []).append(material_name)

        return plan, needed

    def load_templates(self, needed):
        templates = {}
        for blend_path, material_names in needed.items():
            loaded = load_material_templates(blend_path, material_names, self.report)
            for material_name, template in loaded.items():
                templates[(blend_path, material_name)] = template
        return templates

    def apply_materials(self, props, plan, templates):
        gn_loaded = set()
        for entry in plan:
            (
                targets,
                material_path,
                blend_path,
                material_name,
                material_data,
                shader_data,
                hierarchy_data,
                material_file_path,
            ) = entry

            template = templates.get((blend_path, material_name))
            if template is None:
                continue

            objects = [target for target, _ in targets]
            obj, index = targets[0]
            base_name = re.sub(r"\.\d{3,}$", "", obj.material_slots[index].material.name)
            new_material = template.copy()

            if blend_path not in gn_loaded:
                gn_loaded.add(blend_path)
                load_gn_groups(blend_path, self.report)

            model_path = find_internal_path(material_file_path)
            set_material_properties(
                obj,
                new_material,
                material_data,
                props.path_to_textures,
                model_path,
                {},
                shader_data,
                hierarchy_data,
                objects,
            )
            new_material["FullPath"] = material_path
            assign_imported_material(targets, new_material)
            new_material.name = base_name
            self.report({"INFO"}, f"Set up material for {obj.name}")

    def execute(self, context):
        start_time = time.time()
        props = context.scene.warframe_tools_props
        clear_extraction_failures()
        existing = reusable_materials()
        bpy.ops.wm.import_model("EXEC_DEFAULT")

        if props.USE_AL and not props.LEVEL_IMPORT:
            from ..utils.asset_library import link_asset_library_materials

            link_asset_library_materials(context.selected_objects)
            from ..materials.geonodes import setup_al_geonodes_for_objects

            setup_al_geonodes_for_objects(context.selected_objects, props)

        plan, needed = self.resolve_materials(context, props, existing)
        templates = self.load_templates(needed)
        self.apply_materials(props, plan, templates)
        discard_templates(templates.values())

        elapsed_time = time.time() - start_time
        minutes, seconds = divmod(elapsed_time, 60)
        self.report({"INFO"}, f"Setup completed in {int(minutes)}m {seconds:.2f}s")

        return {"FINISHED"}

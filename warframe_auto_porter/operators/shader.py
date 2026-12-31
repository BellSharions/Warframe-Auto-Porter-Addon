import bpy

from ..materials.matcher import get_shader_items
from ..materials.parser import parse_material_file
from ..materials.processor import set_material_properties
from ..utils.extraction import clear_extraction_failures
from ..utils.library_append import instantiate_material, load_gn_groups, load_material_templates
from ..utils.path_utils import find_internal_path


class AppendMaterialOperator(bpy.types.Operator):
    bl_idname = "shader.append_material"
    bl_label = "Append Shader"
    bl_description = "Append material from shader library"
    bl_property = "material_name"
    bl_options = {"REGISTER", "UNDO"}

    material_name: bpy.props.EnumProperty(
        name="Materials",
        description="Available materials",
        items=get_shader_items,
    )

    def execute(self, context):
        if not self.material_name:
            return {"CANCELLED"}

        blend_path = context.scene.warframe_tools_props.path_to_shader
        try:
            targets = []
            for obj in context.selected_objects:
                base_name = None
                if (
                    obj
                    and obj.data
                    and hasattr(obj.data, "materials")
                    and obj.data.materials
                    and obj.data.materials[0]
                ):
                    base_name = obj.data.materials[0].name.split(".")[0]
                targets.append((obj, base_name))

            if not targets:
                return {"CANCELLED"}

            for obj, base_name in targets:
                loaded = load_material_templates(blend_path, [self.material_name], self.report)
                material = loaded.get(self.material_name)
                if material is None:
                    return {"CANCELLED"}
                load_gn_groups(blend_path, self.report)
                instantiate_material(material, base_name, obj, copy=False)
                self.report({"INFO"}, f"Appended material: {self.material_name}")

        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}

        return {"FINISHED"}

    def draw(self, context):
        layout = self.layout
        layout.label(text="Select Material to Append")
        layout.prop(self, "material_name", text="")
        layout.separator()

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=300)


class SetupShaderOperator(bpy.types.Operator):
    bl_idname = "wm.setup_shader"
    bl_label = "Setup Shader"
    bl_description = "Configure material with textures and parameters"

    def execute(self, context):
        props = context.scene.warframe_tools_props
        mat = context.object.active_material
        if not mat:
            self.report({"ERROR"}, "No active material selected")
            return {"CANCELLED"}

        clear_extraction_failures()
        texture_locations = {}
        material_data, shader_data, hierarchy_data = parse_material_file(props.material_file_path)
        model_path = find_internal_path(props.material_file_path)

        set_material_properties(
            context.object,
            mat,
            material_data,
            props.path_to_textures,
            model_path,
            texture_locations,
            shader_data,
            hierarchy_data,
        )
        self.report({"INFO"}, "Shader setup completed")
        return {"FINISHED"}

import bpy
from bpy.props import EnumProperty, StringProperty

from ..constants import texture_extension_list_enum


def get_texture_extension_items(self, context):
    return texture_extension_list_enum


class WarframeAutoPorter(bpy.types.AddonPreferences):
    bl_idname = __package__.rpartition(".")[0]

    root_preference: StringProperty(
        name="Extracted Root Folder Path",
        description=r"Path to the folder where Lotus, EE, DOS, SF and other folders are located. DO NOT CHOOSE LOTUS FOLDER (example, D:\tmp\Assets)",
        subtype="DIR_PATH",
    )
    rig_preference: StringProperty(
        name="Rig Blend Path",
        description=r"Path to the rig blend file (example, D:\Downloads\WF_Rig.blend)",
        subtype="FILE_PATH",
    )
    texture_extension_preference: EnumProperty(
        name="Texture Extension",
        description="Default extracted texture extension",
        items=get_texture_extension_items,
        default=0,
    )
    extractor_path_preference: StringProperty(
        name="Extractor CLI Path",
        description=r"Path to the CLI Extractor to use for autoextraction of materials and textures.",
        subtype="FILE_PATH",
        default="",
    )
    cache_path_preference: StringProperty(
        name="Cache Folder Path",
        description=r"Path to the warframe cache folder (e.g., D:\Warframe\Cache.Windows)",
        subtype="DIR_PATH",
        default="",
    )
    shader_library_path_preference: StringProperty(
        name="Shader Library Path",
        description="Path to the folder containing .blend files with shaders",
        subtype="DIR_PATH",
        default="",
    )
    profile_file: StringProperty(name="Profile File", subtype="FILE_PATH")

    def draw(self, context):
        layout = self.layout
        layout.label(text="Warning! Changing these in the panel will change the preferences!")

        layout.prop(self, "root_preference")

        layout.prop(self, "rig_preference")

        layout.prop(self, "cache_path_preference")

        layout.prop(self, "shader_library_path_preference")

        layout.prop(self, "extractor_path_preference")

        layout.prop(self, "texture_extension_preference")

        row = layout.row()
        row.prop(self, "profile_file")
        row.operator("wm.reload_profile", text="", icon="FILE_REFRESH")

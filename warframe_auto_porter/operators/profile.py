import bpy

from ..profiles import load_profile


class ReloadProfileOperator(bpy.types.Operator):
    bl_idname = "wm.reload_profile"
    bl_label = "Reload profile"
    bl_description = "Reloads profile to apply the changes"

    def execute(self, context):
        prefs = context.preferences.addons[__package__.rpartition(".")[0]].preferences
        path = prefs.profile_file
        if not path:
            self.report({"INFO"}, "No profile file set")
            return {"FINISHED"}
        applied, warnings = load_profile(path)
        self.report({"INFO"}, f"{applied} constant(s) applied")
        for warning in warnings:
            self.report({"WARNING"}, warning)
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {"FINISHED"}

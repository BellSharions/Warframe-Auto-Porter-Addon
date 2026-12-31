import bpy


def cleanup_textures(material, new_image_names, report=None):
    if material.node_tree is None:
        return
    for image_name in new_image_names:
        image = bpy.data.images.get(image_name)
        if image is None:
            continue
        try:
            bpy.data.images.remove(image)
        except Exception as e:
            if report is not None:
                report({"WARNING"}, f"Could not remove image {image_name}: {e!s}")

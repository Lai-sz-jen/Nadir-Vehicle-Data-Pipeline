import bpy, addon_utils
print("Blender:", bpy.app.version_string)
print("check:", addon_utils.check("cycles"))
try:
    addon_utils.enable("cycles", default_set=True, persistent=True)
except TypeError:
    addon_utils.enable("cycles", default_set=True)
subs = [getattr(c, "bl_idname", c.__name__) for c in bpy.types.RenderEngine.__subclasses__()]
print("已註冊 RenderEngine:", subs)
print("可用引擎:", list(bpy.context.scene.render.bl_rna.properties['engine'].enum_items.keys()))
try:
    bpy.context.scene.render.engine = 'CYCLES'
    print("直接指定 CYCLES → 成功, 目前引擎:", bpy.context.scene.render.engine)
except Exception as e:
    print("直接指定 CYCLES → 失敗:", type(e).__name__, e)
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    print("cycles prefs OK, compute_device_type =", prefs.compute_device_type)
except Exception as e:
    print("prefs 失敗:", type(e).__name__, e)

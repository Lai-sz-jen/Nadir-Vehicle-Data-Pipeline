import bpy, addon_utils
print("Blender:", bpy.app.version_string)
mods = [m.__name__ for m in addon_utils.modules()]
print("外掛總數:", len(mods))
print("cycles 相關外掛:", [m for m in mods if "cycle" in m.lower()])
try:
    import _cycles
    print("_cycles 核心存在:", getattr(_cycles, "__file__", True))
except Exception as e:
    print("_cycles 核心不存在:", type(e).__name__, e)
try:
    ok = addon_utils.enable("cycles", default_set=True)
    print("addon_utils.enable('cycles') →", ok)
except Exception as e:
    print("enable 失敗:", type(e).__name__, e)
print("可用引擎:", list(bpy.context.scene.render.bl_rna.properties['engine'].enum_items.keys()))

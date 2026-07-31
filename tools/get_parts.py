import bpy
import sys
import os


def get_material_names(filepath):
    # 1. 確保在乾淨的場景中操作
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for b in list(block):
            block.remove(b)

    # 2. 判斷副檔名並匯入模型
    ext = filepath.lower().rsplit('.', 1)[-1]
    try:
        if ext == "obj":
            bpy.ops.wm.obj_import(filepath=filepath)
        elif ext in ("glb", "gltf"):
            bpy.ops.import_scene.gltf(filepath=filepath)
        elif ext == "fbx":
            import addon_utils
            addon_utils.enable("io_scene_fbx", default_set=False, persistent=True)
            bpy.ops.import_scene.fbx(filepath=filepath)
        elif ext == "stl":
            bpy.ops.wm.stl_import(filepath=filepath)
        else:
            print(f"\n[錯誤] 目前腳本未設定支援匯入 .{ext} 格式\n")
            return
    except Exception as e:
        print(f"\n[錯誤] 匯入失敗: {e}\n")
        return

    # 3. 走訪場景中所有網格物件，收集材質名稱
    material_names = set()
    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH':
            for mat_slot in obj.material_slots:
                if mat_slot.material:
                    material_names.add(mat_slot.material.name)

    # 4. 輸出結果
    print("\n" + "=" * 50)
    print(f"模型檔案: {os.path.basename(filepath)}")
    print(f"共找到 {len(material_names)} 個材質:")
    if not material_names:
        print("  (此模型無任何材質)")
    else:
        for name in sorted(material_names):
            print(f" - {name}")
    print("=" * 50 + "\n")


if __name__ == "__main__":
    # 擷取 '--' 之後的參數作為模型路徑
    get_material_names(r"C:\Users\laisz\Downloads\m1151_hmmwv_lras3.glb")
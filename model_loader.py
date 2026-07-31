import bpy, os

def _ensure_addon(name):
    try:
        import addon_utils
        addon_utils.enable(name, default_set=False, persistent=True)
    except ImportError:
        pass

def load_model(path):
    """匯入單一車模檔,把所有 mesh 合併為一個物件回傳;失敗回 None"""
    before = set(bpy.data.objects.keys())
    ext = path.lower().rsplit('.', 1)[-1]
    try:
        if ext == "obj":
            bpy.ops.wm.obj_import(filepath=path)          # Blender 4.0+ 新匯入器
        elif ext in ("glb", "gltf"):
            bpy.ops.import_scene.gltf(filepath=path)
        elif ext == "fbx":
            _ensure_addon("io_scene_fbx")
            bpy.ops.import_scene.fbx(filepath=path)
        elif ext == "stl":
            bpy.ops.wm.stl_import(filepath=path)          # Blender 4.0+ 新匯入器
        elif ext == "blend":
            with bpy.data.libraries.load(path, link=False) as (src, dst):
                dst.objects = list(src.objects)
            for o in dst.objects:
                if o is not None:
                    bpy.context.collection.objects.link(o)
        else:
            return None

    except Exception as e:
        print(f"    匯入錯誤 {os.path.basename(path)}: {e}")
        for n in [n for n in bpy.data.objects.keys() if n not in before]:
            if n in bpy.data.objects:
                bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
        return None

    # 全程用「名字」追蹤,避免 join() 後參照到已被釋放的物件 (StructRNA removed)
    new_names = [n for n in bpy.data.objects.keys() if n not in before]
    # 只處理有掛進 View Layer 的 mesh;未掛入的孤兒物件 (如 glb 中未被場景引用的節點) 交給最後的清理迴圈刪除
    linked = set(bpy.context.view_layer.objects.keys())
    mesh_names = [n for n in new_names if bpy.data.objects[n].type == 'MESH' and n in linked]
    if not mesh_names:
        for n in new_names:
            if n in bpy.data.objects:
                bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
        return None

    # 合併所有 mesh 為一台車
    bpy.ops.object.select_all(action='DESELECT')
    for n in mesh_names:
        bpy.data.objects[n].select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects[mesh_names[0]]
    if len(mesh_names) > 1:
        bpy.ops.object.join()   # 合併後 mesh_names[1:] 會消失,故後面只用名字查表
    obj_name = bpy.context.view_layer.objects.active.name

    # 清掉其餘還在的非 mesh 匯入物 (空物件根/骨架/相機/燈)
    for n in new_names:
        if n != obj_name and n in bpy.data.objects:   # 已被合併的名字不在表中 → 自動略過
            bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
    return bpy.data.objects[obj_name]
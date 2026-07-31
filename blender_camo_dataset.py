"""
Blender 合成「台灣田野迷彩車輛」資料集生成器 + 自動 YOLO 標註
================================================================
執行:  blender --background --python blender_camo_dataset.py

v3 更新:支援匯入真實 3D 車模
  - 把 .obj/.glb/.gltf/.fbx/.stl/.blend 車模匯入為「範本」(啟動時一次)
  - 自動正規化:統一尺寸(依類別實際車長)、置中、落地
  - 每台車由範本「複製」而來(快),可選擇是否套迷彩
  - 找不到車模時,自動退回程序化立方體 (仍可跑)
  - 標註流程完全不變 (投影法只依賴 bounding box)

車模放置方式 (依類別分資料夾,腳本自動掃描):
    <MODELS_DIR>/vehicle/*.obj        → class 0
    <MODELS_DIR>/large_vehicle/*.glb  → class 1
免費車模來源:Sketchfab、BlenderKit、Quaternius、Kenney。
"""
import bpy, random, math, os, shutil
from mathutils import Vector
import bpy_extras
from config import (SEED, RENDER_ENGINE, CYCLES_SAMPLES, RES, EXPOSURE, VEH_TREE_DIST, VEH_VEH_DIST, CLASSES, HDRI_PATH,
                    HDRI_STRENGTH, USE_NISHITA_SKY, WORLD_STRENGTH, OVERCAST_RATE, CLEAN_OUTPUT, OUT, N_IMAGES, VAL_RATIO)
from landscape import build_landscape
from vegetation import build_vegetation, TREE_XY
from vehicle import load_templates, instance_from_template, make_camo_material, palette_for_location
from camera import setup_camera, randomize_camera


random.seed(SEED)

# --------------------- 基礎工具 (地景) ---------------------
def clear_scene() -> None:
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.textures):
        for b in list(block):
            block.remove(b)


def setup_render() -> None:
    scene = bpy.context.scene
    # Blender 4.2+ 把 Cycles 改為外掛;背景模式可能未啟用 → 先嘗試啟用
    try:
        bpy.ops.preferences.addon_enable(module="cycles")
    except Exception as e:
        print(f"  (啟用 cycles 外掛失敗: {e})")
    # Blender 5.x 的引擎 enum 清單可能不列出 CYCLES,但直接指定仍有效 → 不做清單檢查
    engine_ok: bool = False
    if RENDER_ENGINE.upper() == "CYCLES":
        try:
            scene.render.engine = "CYCLES"
            engine_ok = True
        except Exception as e:
            print(f"  (切換 CYCLES 失敗,退回 EEVEE: {e})")
    if engine_ok:
        try:
            scene.cycles.samples = CYCLES_SAMPLES
            scene.cycles.use_denoising = True
        except Exception as e:
            print(f"  (Cycles 參數設定略過: {e})")
        # --- 速度最佳化 (不影響空拍畫質) ---
        try:
            # 跨平台 GPU:依序嘗試 OptiX/CUDA (NVIDIA)、HIP (AMD)、ONEAPI (Intel)、METAL (Apple)
            prefs = bpy.context.preferences.addons["cycles"].preferences
            chosen = None
            for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
                try:
                    prefs.compute_device_type = backend
                except (TypeError, AttributeError):
                    continue    # 此版本/平台不支援該後端
                for fn in ("refresh_devices", "get_devices"):   # 不同版本 API 名稱不同
                    try:
                        getattr(prefs, fn)(); break
                    except (AttributeError, TypeError):
                        continue
                devs = [d for d in getattr(prefs, "devices", [])
                        if getattr(d, "type", "") == backend]
                if devs:
                    for d in devs:
                        d.use = True
                    chosen = (backend, [getattr(d, "name", "?") for d in devs])
                    break
            if chosen:
                scene.cycles.device = 'GPU'
                print(f"  Cycles 裝置: GPU ({chosen[0]}) {chosen[1]}")
            else:
                print("  (未偵測到可用 GPU,使用 CPU 算圖)")
        except Exception as e:
            print(f"  (GPU 啟用失敗,改用 CPU: {type(e).__name__}: {e})")
        try:
            scene.cycles.max_bounces = 4            # 空拍場景不需要深反彈
            scene.cycles.diffuse_bounces = 2
            scene.cycles.glossy_bounces = 2
            scene.cycles.transmission_bounces = 2
            scene.cycles.transparent_max_bounces = 4  # 樹葉透明貼圖是最大成本來源
        except Exception as e:
            print(f"  (反彈設定略過: {e})")
        try:
            scene.cycles.texture_limit_render = '2048'
        except Exception:
            pass
        # 關鍵加速:保留 BVH/貼圖等場景資料,不必每張影像重新建構
        # (場景中只有車輛/相機/燈在變,樹木地形都不變 → 只有第一張慢)
        try:
            scene.render.use_persistent_data = True
            print("  Persistent Data: 開啟 (第一張較慢,之後大幅加速)")
        except Exception:
            pass
    else:
        available = scene.render.bl_rna.properties['engine'].enum_items.keys()
        for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
            if eng in available:
                scene.render.engine = eng; break
    print(f"  算圖引擎: {scene.render.engine}")
    scene.render.resolution_x = RES
    scene.render.resolution_y = RES
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    # AgX 色調映射:模擬相機動態範圍,顏色更像實拍 (5.x 預設);舊版退回 Filmic/Standard
    for vt in ('AgX', 'Filmic', 'Standard'):
        try:
            scene.view_settings.view_transform = vt; break
        except Exception:
            continue
    # AgX 預設偏灰白低對比 → 加 Punchy look 提升對比與飽和度
    for lk in ('AgX - Punchy', 'Punchy', 'Medium High Contrast'):
        try:
            scene.view_settings.look = lk; break
        except Exception:
            continue
    try:
        scene.view_settings.exposure = EXPOSURE
    except Exception:
        pass
    scene.view_layers[0].use_pass_object_index = True


def place_on_ground(veh, center, water_rects):
    vx, vy = center
    d2 = VEH_TREE_DIST * VEH_TREE_DIST
    v2 = VEH_VEH_DIST * VEH_VEH_DIST
    # 已放好的其他車 (本張影像),用來保持車距
    others = [(o.location.x, o.location.y) for o in bpy.data.objects
              if o.name.startswith("veh_") and o is not veh]
    for _ in range(80):
        vx = center[0] + random.uniform(-14, 14)
        vy = center[1] + random.uniform(-14, 14)
        in_water = any(rx0 <= vx <= rx1 and ry0 <= vy <= ry1 for (rx0,ry0,rx1,ry1) in water_rects)
        near_tree = any((vx-tx)**2 + (vy-ty)**2 < d2 for tx, ty in TREE_XY)
        near_veh  = any((vx-ox)**2 + (vy-oy)**2 < v2 for ox, oy in others)
        if not in_water and not near_tree and not near_veh:
            break
    veh.location.x = vx; veh.location.y = vy
    veh.rotation_euler.z = random.uniform(0, 2*math.pi)



def spawn_procedural(cls_name, idx, center, water_rects):
    """無車模時的退路:立方體示意車"""
    spec = CLASSES[cls_name]
    L = random.uniform(*spec["len"]); W = random.uniform(*spec["wid"]); H = random.uniform(*spec["hgt"])
    bpy.ops.mesh.primitive_cube_add(size=1)
    body = bpy.context.active_object
    body.scale = (L/2, W/2, H*0.35); body.location.z = H*0.35
    bpy.ops.mesh.primitive_cube_add(size=1)
    cab = bpy.context.active_object
    cab.scale = (L*0.30, W*0.42, H*0.30)
    cab.location = (random.uniform(-L*0.1, L*0.1), 0, H*0.7)
    body.select_set(True); cab.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    veh = body; veh.name = f"veh_{idx}"
    veh["yolo_class"] = spec["id"]; veh.pass_index = idx + 1
    place_on_ground(veh, center, water_rects)
    veh.data.materials.clear()
    veh.data.materials.append(
        make_camo_material(palette_for_location(veh.location.x, veh.location.y)))
    return veh

# --------------------- 相機 / 光源 ---------------------
def setup_world():
    """真實環境光:HDRI > Nishita 大氣天空 > 平面藍。斜視角會看到天空/地平線"""
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("World"); bpy.context.scene.world = world

    world.use_nodes = True
    nt = world.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg  = nt.nodes.new("ShaderNodeBackground"); bg.name = "EnvBackground"
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    if HDRI_PATH and os.path.isfile(HDRI_PATH):
        try:
            env = nt.nodes.new("ShaderNodeTexEnvironment")
            env.image = bpy.data.images.load(HDRI_PATH)
            # 旋轉節點 → 每張影像隨機轉動 HDRI (光的方位變化)
            tco = nt.nodes.new("ShaderNodeTexCoord")
            mp  = nt.nodes.new("ShaderNodeMapping"); mp.name = "EnvRotate"
            nt.links.new(tco.outputs["Generated"], mp.inputs["Vector"])
            nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
            nt.links.new(env.outputs["Color"], bg.inputs["Color"])
            bg.inputs["Strength"].default_value = HDRI_STRENGTH
            print(f"  環境光: HDRI ({os.path.basename(HDRI_PATH)}), 每張隨機旋轉+強度抖動")
            return
        except Exception as e:
            print(f"  (HDRI 載入失敗,改用天空: {e})")

    if USE_NISHITA_SKY:
        try:
            sky = nt.nodes.new("ShaderNodeTexSky"); sky.name = "EnvSky"
            try: sky.sky_type = 'NISHITA'
            except Exception: pass
            try:
                sky.sun_elevation = math.radians(random.uniform(25, 60))
                sky.sun_rotation  = random.uniform(0, 2*math.pi)
            except Exception: pass
            nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
            bg.inputs["Strength"].default_value = WORLD_STRENGTH
            print("  環境光: Nishita 大氣天空")
            return
        except Exception as e:
            print(f"  (Sky Texture 不可用,改用平面天空: {e})")

    bg.inputs["Color"].default_value = (0.52, 0.62, 0.78, 1.0)
    bg.inputs["Strength"].default_value = WORLD_STRENGTH
    print("  環境光: 平面藍天空")


def randomize_world():
    """每張影像隨機化環境光:HDRI 旋轉 + 強度抖動 (模擬不同時段/雲量);Nishita 則隨機太陽位置"""
    w = bpy.context.scene.world
    if not w or not w.node_tree:
        return
    nt = w.node_tree
    mp = nt.nodes.get("EnvRotate")
    if mp:
        mp.inputs["Rotation"].default_value = (0, 0, random.uniform(0, 2*math.pi))
    sky = nt.nodes.get("EnvSky")
    if sky:
        try:
            sky.sun_elevation = math.radians(random.uniform(25, 60))
            sky.sun_rotation  = random.uniform(0, 2*math.pi)
        except Exception:
            pass
    bg = nt.nodes.get("EnvBackground")
    if bg:
        base = HDRI_STRENGTH if mp else WORLD_STRENGTH
        bg.inputs["Strength"].default_value = base * random.uniform(0.75, 1.15)


def setup_light():
    """天候隨機:晴天(有陰影,但邊緣柔和) / 陰天(漫射光,陰影幾乎消失)"""
    bpy.ops.object.light_add(type='SUN')
    sun = bpy.context.active_object
    if random.random() < OVERCAST_RATE:      # 陰天
        sun.data.energy = random.uniform(0.3, 0.9)
        sun.data.angle = math.radians(random.uniform(20, 45))  # 極大光源角 → 陰影糊掉
        elev = random.uniform(55, 85)        # 接近頭頂,陰影短
    else:                                    # 晴天 (仍比原本柔和)
        sun.data.energy = random.uniform(1.5, 2.6)
        sun.data.angle = math.radians(random.uniform(4, 12))
        elev = random.uniform(35, 70)
    sun.rotation_euler = (math.radians(elev),
                          math.radians(random.uniform(-30, 30)),
                          math.radians(random.uniform(0, 360)))
    return sun

# =================================================================
#   3D 車輛 → YOLO 邊界框 (投影法,已驗證)
# =================================================================
def object_to_yolo_bbox(scene, cam, obj):
    render = scene.render; rx, ry = render.resolution_x, render.resolution_y
    corners_world = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs, ys, in_front = [], [], False
    for co in corners_world:
        ndc = bpy_extras.object_utils.world_to_camera_view(scene, cam, co)
        if ndc.z > 0: in_front = True
        xs.append(ndc.x * rx); ys.append((1.0 - ndc.y) * ry)
    if not in_front: return None
    x_min, x_max = min(xs), max(xs); y_min, y_max = min(ys), max(ys)
    x_min = max(0, min(rx, x_min)); x_max = max(0, min(rx, x_max))
    y_min = max(0, min(ry, y_min)); y_max = max(0, min(ry, y_max))
    bw, bh = x_max - x_min, y_max - y_min
    if bw < 8 or bh < 8: return None
    cx = (x_min + x_max)/2/rx; cy = (y_min + y_max)/2/ry
    return (obj["yolo_class"], cx, cy, bw/rx, bh/ry)

# --------------------- 主流程 ---------------------
def purge_orphans():
    for me in list(bpy.data.meshes):
        if me.users == 0: bpy.data.meshes.remove(me)
    for ma in list(bpy.data.materials):
        if ma.users == 0: bpy.data.materials.remove(ma)

def main():
    clear_scene()
    setup_render()
    setup_world()
    scene = bpy.context.scene
    water_rects = build_landscape()
    build_vegetation(water_rects)
    templates = load_templates()
    cam = setup_camera()

    id_to_name = {spec["id"]: name for name, spec in CLASSES.items()}
    if CLEAN_OUTPUT:
        for sub in ("images", "labels"):
            p = os.path.join(OUT, sub)
            if os.path.isdir(p):
                shutil.rmtree(p)
        print(f"  已清空舊資料集: {OUT}/images, {OUT}/labels")
    for split in ("train", "val"):
        os.makedirs(f"{OUT}/images/{split}", exist_ok=True)
        os.makedirs(f"{OUT}/labels/{split}", exist_ok=True)
    n_val = int(N_IMAGES * VAL_RATIO)

    for i in range(N_IMAGES):
        split = "val" if i < n_val else "train"
        for o in list(bpy.data.objects):
            if o.name.startswith("veh_") or o.type == 'LIGHT':
                bpy.data.objects.remove(o, do_unlink=True)
        purge_orphans()

        center = (random.uniform(-40, 40), random.uniform(-40, 40))
        randomize_world()
        setup_light()
        randomize_camera(cam, center)

        n_veh = random.randint(1, 6)
        vehicles = []
        for k in range(n_veh):
            cls_name = random.choices(list(CLASSES), weights=[0.7, 0.3])[0]
            cls_id = CLASSES[cls_name]["id"]
            if templates[cls_id]:
                tmpl = random.choice(templates[cls_id])
                veh = instance_from_template(tmpl, k, cls_id, center, water_rects)
                place_on_ground(veh, center, water_rects)
                vehicles.append(veh)
            else:
                vehicles.append(spawn_procedural(cls_name, k, center, water_rects))


        ## Camera
        bpy.context.view_layer.update()
        scene.render.filepath = f"{OUT}/images/{split}/img_{i:05d}.png"
        bpy.ops.render.render(write_still=True)


        ## Annotation File
        lines = []
        for v in vehicles:
            box = object_to_yolo_bbox(scene, cam, v)
            if box:
                lines.append("{} {:.6f} {:.6f} {:.6f} {:.6f}".format(*box))
        with open(f"{OUT}/labels/{split}/img_{i:05d}.txt", "w") as f:
            f.write("\n".join(lines))
        if (i + 1) % 20 == 0:
            print(f"  已生成 {i+1}/{N_IMAGES}")

    with open(f"{OUT}/dataset.yaml", "w") as f:
        f.write(f"path: {OUT}\ntrain: images/train\nval: images/val\n\nnames:\n")
        for name, spec in CLASSES.items():
            f.write(f"  {spec['id']}: {name}\n")
    print(f"完成! {N_IMAGES} 張影像 + 標註 → {OUT}")

if __name__ == "__main__":
    main()

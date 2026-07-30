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
from mathutils import Vector, Matrix, Quaternion
import bpy_extras

# ======================= 使用者設定 =======================
CUR_DIR    = os.getcwd()
OUT        = f"{CUR_DIR}/dataset/output"     # 原 ~/blender_camo_dataset;改到工作資料夾內方便 Cowork 驗證
CLEAN_OUTPUT = True    # True=每次執行前清空舊的 images/labels (避免殘檔污染);False=保留並同名覆蓋
MODELS_DIR = f"{CUR_DIR}/models"  # 車模根目錄
APPLY_CAMO = True      # True=用迷彩材質蓋過原貼圖;False=保留車模原本材質
AUTO_ORIENT = True     # 自動把車「躺平」(最短邊=車高→轉到垂直)。多數情況免手動猜角度
# 自動擺平後若車頂仍朝下 (上下顛倒),在此針對該檔名補一個 180° 翻正,例如 (180,0,0)。
# 檔名比對不分大小寫。車頭朝前或朝後不影響偵測,不必理會。
MODEL_FIX = {
    "humvee_transport.glb": (-90, 0, 0),  # 原 (90,0,0) 造成顛倒露車底,改 -90 翻正
}
DEFAULT_FIX = (0, 0, 0)
# 單一車模額外縮放係數。檔名比對不分大小寫。
# 數值可為: 單一數字=等比縮放;或 (長,寬,高) 三元組=各軸倍率 (擺平後 X=車長,Y=寬,Z=高)。
MODEL_SCALE = {
    # 調整為實車悍馬尺寸 長4.9 x 寬2.2 x 高1.8 m (模型原始 3:1 偏瘦長,故各軸分開補正)
    "humvee_transport.glb": (0.61, 0.61, 0.61), #(0.61, 0.86, 0.67)
}
N_IMAGES   = 20
VAL_RATIO  = 0.2
RES        = 640
SEED       = 42

# --------- 真實感 / 算圖設定 ---------
RENDER_ENGINE   = "CYCLES"   # "CYCLES"=路徑追蹤,最真實(較慢);"EEVEE"=快但較平
CYCLES_SAMPLES  = 48         # Cycles 取樣數,越高越乾淨越慢 (32~128 常見)
USE_NISHITA_SKY = True       # 真實大氣天空 (取代平面藍背景)
HDRI_PATH       = f"{CUR_DIR}/field.hdr"  # HDRI 環境光 (rural_asphalt_road);清空則退回 Nishita
WORLD_STRENGTH  = 0.25       # Nishita 天空強度 (無 HDRI 時用)。過曝調小、太暗調大
HDRI_STRENGTH   = 1.0        # HDRI 環境光強度 (HDRI 已含真實太陽亮度,通常 0.8~1.2)
EXPOSURE        = -0.3       # 相機曝光補償。整片白→往負調;太暗→往正調
GROUND_BUMP     = 0.25       # 地表凹凸強度 (0=平面, 0.2~0.4 有微起伏質感)
N_TREES         = 800        # 散佈的 3D 樹木數量 (有高度會投影 → 破除 2D 平面感)
N_BUSHES        = 15000      # 散佈的 3D 灌木/草叢團塊數量 (灌木太稀疏時調大)
# --------- 世界尺度 (需 ≥ 最遠可見距離 + 相機中心隨機範圍,否則會看到田區外的空白底面) ---------
WORLD_A     = 350.0          # 田區半徑 (m) → 700x700m 農地
BASE_EXTENT = 4000.0         # 底層地面半徑 (m),斜視角時接到地平線用
VEH_TREE_DIST   = 6.0        # 車輛與樹木最小距離 (m),避免車被樹冠完全遮住造成「框到樹」的標註
VEH_VEH_DIST    = 8.0        # 車輛彼此最小中心距 (m),避免車身重疊 (最長車 4.9m + 餘裕)

# --------- PBR 地表貼圖 / 真實植被 (Runbook 步驟 3b/3c) ---------
TEX_DIR     = f"{CUR_DIR}/textures"   # PBR 地表貼圖根目錄
VEG_DIR     = f"{CUR_DIR}/vegetation"  # 真實樹木/灌木模型根目錄
TILE_METERS = 2.5            # PBR 貼圖每幾公尺重複一次;調小 → 紋理更細密
# 作物種類 → 貼圖資料夾。水田(water_paddy)不在表中,維持程序化水面
CROP_TEX = {"rice_mature": "rice", "rice_young": "rice", "tilled": "soil",
            "harvested": "dry", "fallow": "grass"}
TREE_HEIGHT = (4.5, 9.0)     # 真實樹模的目標高度範圍 (m)
BUSH_HEIGHT = (0.35, 0.9)    # 真實灌木/草叢模的目標高度範圍 (m)
BUSH_TREE_MIX    = 0.5       # 灌木中有多少比例改用「縮小樹模」(空拍下有立體形狀)
BUSH_TREE_HEIGHT = (0.8, 1.5)  # 縮小樹模當灌木時的高度範圍 (m)
# 追求極致真實:到 polyhaven.com 下載 CC0 的 HDRI 與 PBR 地表貼圖、以及高細節車模/樹木

CLASSES = {
    "vehicle":       {"id": 0, "len": (3.8, 5.0), "wid": (1.7, 2.0), "hgt": (1.4, 1.8)},
    "large_vehicle": {"id": 1, "len": (6.5, 9.5), "wid": (2.3, 2.7), "hgt": (2.6, 3.4)},
}
GREEN_CAMO = [   # 深綠系 (稻田/休耕地)
    [(0.05,0.12,0.05),(0.09,0.18,0.08),(0.13,0.22,0.10),(0.03,0.08,0.04)],
    [(0.07,0.15,0.06),(0.11,0.20,0.09),(0.05,0.10,0.05),(0.15,0.24,0.12)],
    [(0.06,0.14,0.06),(0.10,0.19,0.08),(0.04,0.09,0.04),(0.13,0.21,0.11)],
]
SOIL_CAMO = [    # 深褐系 (翻耕土/水田)
    [(0.16,0.13,0.09),(0.22,0.18,0.12),(0.11,0.09,0.06),(0.27,0.22,0.15)],
    [(0.19,0.16,0.11),(0.13,0.11,0.07),(0.25,0.20,0.13),(0.09,0.08,0.05)],
]
DRY_CAMO = [     # 土黃/卡其系 (收割地/乾草)
    [(0.30,0.32,0.19),(0.20,0.24,0.13),(0.38,0.35,0.24),(0.16,0.17,0.12)],
    [(0.43,0.38,0.26),(0.31,0.26,0.17),(0.25,0.29,0.18),(0.19,0.16,0.12)],
    [(0.47,0.44,0.33),(0.36,0.33,0.23),(0.27,0.26,0.17),(0.55,0.50,0.38)],
]
CAMO_PALETTES = GREEN_CAMO + SOIL_CAMO + DRY_CAMO   # 找不到地面類型時的通用池
# 車輛所在田塊類型 → 對應色盤 (讓迷彩貼近地面色,降低輪廓對比)
CAMO_BY_GROUND = {
    "rice_mature": GREEN_CAMO, "rice_young": GREEN_CAMO, "fallow": GREEN_CAMO,
    "tilled": SOIL_CAMO, "water_paddy": SOIL_CAMO,
    "harvested": DRY_CAMO,
}
GROUND_MATCH_RATE = 0.8   # 多少比例的車採用「貼近地面」的色盤;其餘隨機 (保留多樣性)
CROP_TYPES = [
    (0.30, "rice_mature", (0.14,0.30,0.10), (0.20,0.38,0.14), 0.90, 0.0),
    (0.15, "rice_young",  (0.35,0.48,0.16), (0.45,0.55,0.22), 0.90, 0.0),
    (0.15, "tilled",      (0.26,0.19,0.12), (0.34,0.26,0.17), 1.00, 0.0),
    (0.12, "water_paddy", (0.08,0.11,0.14), (0.13,0.17,0.21), 0.08, 0.0),
    (0.13, "harvested",   (0.50,0.46,0.26), (0.58,0.52,0.32), 1.00, 0.0),
    (0.15, "fallow",      (0.24,0.30,0.14), (0.30,0.36,0.18), 0.95, 0.0),
]
SUPPORTED = {"obj", "glb", "gltf", "fbx", "stl", "blend"}

# 視角régime (權重, 名稱, 傾角範圍°, 高度範圍m)
#   nadir=近垂直俯視;oblique=斜視 (模擬無人機看向前方)
VIEWPOINTS = [   # 高度混合 80~200m;傾角上限經計算,確保視野不超出 WORLD_A 田區
    (0.45, "nadir",        (0, 12),  (120, 200)),
    (0.35, "low_oblique",  (15, 30), (80, 120)),
    (0.20, "high_oblique", (35, 42), (60, 80)),
]
CAM_ROLL_DEG   = 4.0        # 輕微側傾 (無人機晃動)
CAM_LENS_RANGE = (28, 60)   # 焦距範圍 (影響視野/透視強度)
# =========================================================

random.seed(SEED)

# --------------------- 基礎工具 (地景) ---------------------
def clean_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.textures):
        for b in list(block):
            block.remove(b)

def setup_render():
    scene = bpy.context.scene
    # Blender 4.2+ 把 Cycles 改為外掛;背景模式可能未啟用 → 先嘗試啟用
    try:
        bpy.ops.preferences.addon_enable(module="cycles")
    except Exception as e:
        print(f"  (啟用 cycles 外掛失敗: {e})")
    # Blender 5.x 的引擎 enum 清單可能不列出 CYCLES,但直接指定仍有效 → 不做清單檢查
    engine_ok = False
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

def add_plane(x0, y0, x1, y1, z=0.0):
    bpy.ops.mesh.primitive_plane_add(size=1)
    p = bpy.context.active_object
    p.scale = ((x1 - x0), (y1 - y0), 1)
    p.location = ((x0 + x1) / 2, (y0 + y1) / 2, z)
    return p

def mat_principled(name, colA, colB=None, roughness=1.0, metallic=0.0, noise_scale=12.0):
    mat = bpy.data.materials.new(name); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out  = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if colB is None:
        bsdf.inputs["Base Color"].default_value = (*colA, 1)
    else:
        texco   = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Location"].default_value = (random.uniform(0,50), random.uniform(0,50), 0)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = noise_scale
        ramp  = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*colA, 1)
        ramp.color_ramp.elements[1].color = (*colB, 1)
        nt.links.new(texco.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        # 表面凹凸:讓地表/作物不再是平面著色,能吃到光影細節
        if GROUND_BUMP > 0:
            fine = nt.nodes.new("ShaderNodeTexNoise")
            fine.inputs["Scale"].default_value = noise_scale * 6
            fine.inputs["Detail"].default_value = 4
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = GROUND_BUMP
            nt.links.new(mapping.outputs["Vector"], fine.inputs["Vector"])
            nt.links.new(fine.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

# --------------------- PBR 地表貼圖 ---------------------
_TEX_SETS = None   # {資料夾: [{"diff":..,"nor":..,"rough":..}, ...]}

def _scan_tex_sets():
    """掃描 TEX_DIR/<類別>/,依檔名辨識 diff/col、nor_gl、rough 貼圖組"""
    global _TEX_SETS
    if _TEX_SETS is not None:
        return _TEX_SETS
    _TEX_SETS = {}
    if os.path.isdir(TEX_DIR):
        for folder in sorted(os.listdir(TEX_DIR)):
            d = os.path.join(TEX_DIR, folder)
            if not os.path.isdir(d) or folder.startswith(("_", ".")):
                continue
            files = os.listdir(d)
            diffs = [f for f in files
                     if ("diff" in f.lower() or "col" in f.lower())
                     and f.lower().rsplit(".", 1)[-1] in ("jpg", "jpeg", "png")]
            sets = []
            for df in sorted(diffs):
                base = df.lower().split("diff")[0].split("col")[0]
                nor = rough = None
                for f in files:
                    fl = f.lower()
                    if fl.startswith(base) and "nor_gl" in fl: nor = f
                    if fl.startswith(base) and "rough" in fl: rough = f
                sets.append({"diff": os.path.join(d, df),
                             "nor":  os.path.join(d, nor) if nor else None,
                             "rough": os.path.join(d, rough) if rough else None})
            if sets:
                _TEX_SETS[folder] = sets
    return _TEX_SETS

def _load_img(path, non_color=False):
    img = bpy.data.images.load(path, check_existing=True)
    if non_color:
        img.colorspace_settings.name = 'Non-Color'
    return img

def make_pbr_ground_material(name, tex_set, roughness=1.0):
    """世界座標平鋪的 PBR 地面材質 (diff + 可選 nor_gl/rough)"""
    mat = bpy.data.materials.new(name); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out  = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    geo     = nt.nodes.new("ShaderNodeNewGeometry")      # Position = 世界座標 → 跨田塊尺度一致
    mapping = nt.nodes.new("ShaderNodeMapping")
    k = 1.0 / max(TILE_METERS, 0.01)
    mapping.inputs["Scale"].default_value = (k, k, k)
    mapping.inputs["Rotation"].default_value = (0, 0, random.uniform(0, 2*math.pi))
    mapping.inputs["Location"].default_value = (random.uniform(0, 10), random.uniform(0, 10), 0)
    nt.links.new(geo.outputs["Position"], mapping.inputs["Vector"])
    tdiff = nt.nodes.new("ShaderNodeTexImage"); tdiff.image = _load_img(tex_set["diff"])
    nt.links.new(mapping.outputs["Vector"], tdiff.inputs["Vector"])
    nt.links.new(tdiff.outputs["Color"], bsdf.inputs["Base Color"])
    if tex_set.get("rough"):
        tr = nt.nodes.new("ShaderNodeTexImage"); tr.image = _load_img(tex_set["rough"], True)
        nt.links.new(mapping.outputs["Vector"], tr.inputs["Vector"])
        nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = roughness
    if tex_set.get("nor"):
        tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = _load_img(tex_set["nor"], True)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(mapping.outputs["Vector"], tn.inputs["Vector"])
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

def road_material():
    if random.random() < 0.5:
        return mat_principled("road_concrete", (0.30,0.29,0.27), (0.38,0.37,0.34), 1.0, 0.0, 30)  # 調暗,HDRI 下不過曝
    return mat_principled("road_asphalt", (0.13,0.13,0.14), (0.19,0.19,0.20), 0.95, 0.0, 30)

def pick_crop():
    r = random.random(); acc = 0
    for w, kind, a, b, rough, metal in CROP_TYPES:
        acc += w
        if r <= acc:
            return kind, a, b, rough, metal
    c = CROP_TYPES[-1]; return c[1], c[2], c[3], c[4], c[5]

PLOT_RECTS = []   # [(x0,y0,x1,y1,作物種類), ...] 供迷彩配色查詢

def ground_kind_at(x, y):
    """查詢座標落在哪種田塊上;不在任何田塊 (田埂/道路) 回傳 None"""
    for x0, y0, x1, y1, kind in PLOT_RECTS:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return kind
    return None

def palette_for_location(x, y):
    """依所在地面挑迷彩色盤 → 車身與背景對比降低,輪廓不明顯"""
    if random.random() < GROUND_MATCH_RATE:
        pool = CAMO_BY_GROUND.get(ground_kind_at(x, y))
        if pool:
            return random.choice(pool)
    return random.choice(CAMO_PALETTES)

def build_landscape():
    A = WORLD_A
    PLOT_RECTS.clear()
    # 底層土放很大,斜視時遠方接地平線 (而非看到平面邊緣的懸空感)
    base = add_plane(-BASE_EXTENT, -BASE_EXTENT, BASE_EXTENT, BASE_EXTENT, z=0.0); base.name = "Base"
    ts = _scan_tex_sets()
    if ts:
        print("  地表貼圖: " + ", ".join(f"{k}×{len(v)}" for k, v in sorted(ts.items())))
    else:
        print("  地表貼圖: 無 (使用程序化色塊)")
    base_sets = ts.get("grass") or ts.get("dry")
    if base_sets:
        base.data.materials.append(make_pbr_ground_material("Embankment_pbr", random.choice(base_sets)))
    else:
        base.data.materials.append(mat_principled("Embankment", (0.30,0.27,0.18), (0.36,0.32,0.22), 1.0, 0.0, 25))
    def bounds():
        b = [-A]
        while b[-1] < A - 12:
            b.append(b[-1] + random.uniform(15, 45))   # 田塊邊長 15~45m,貼近台灣稻田坵塊
        b[-1] = A; return b
    xb, yb = bounds(), bounds()
    road_cols = set(random.sample(range(1, len(xb)-1), k=max(1, (len(xb)-2)//4)))
    road_rows = set(random.sample(range(1, len(yb)-1), k=max(1, (len(yb)-2)//5)))
    water_rects = []; inset = 0.5
    for ix in range(len(xb)-1):
        for iy in range(len(yb)-1):
            x0, x1 = xb[ix]+inset, xb[ix+1]-inset
            y0, y1 = yb[iy]+inset, yb[iy+1]-inset
            if x1 <= x0 or y1 <= y0: continue
            kind, colA, colB, rough, metal = pick_crop()
            PLOT_RECTS.append((x0, y0, x1, y1, kind))   # 供車輛挑選貼近地面的迷彩色
            ns = 40 if kind in ("rice_mature", "fallow") else 18
            plot = add_plane(x0, y0, x1, y1, z=0.012)
            plot.name = f"plot_{ix}_{iy}"
            tex_folder = CROP_TEX.get(kind)
            if tex_folder and ts.get(tex_folder):
                plot.data.materials.append(make_pbr_ground_material(
                    f"pbr_{kind}_{ix}_{iy}", random.choice(ts[tex_folder]), rough))
            else:
                plot.data.materials.append(mat_principled(f"crop_{kind}_{ix}_{iy}", colA, colB, rough, metal, ns))
            if kind == "water_paddy":
                water_rects.append((x0, y0, x1, y1))
    for ix in road_cols:
        roadw = random.uniform(1.5, 3.0)   # 半寬 → 全寬 3~6m (產業道路~鄉道)
        x = xb[ix]; r = add_plane(x-roadw, -A, x+roadw, A, z=0.03)
        r.name = f"road_c{ix}"; r.data.materials.append(road_material())
    for iy in road_rows:
        roadw = random.uniform(1.5, 3.0)
        y = yb[iy]; r = add_plane(-A, y-roadw, A, y+roadw, z=0.03)
        r.name = f"road_r{iy}"; r.data.materials.append(road_material())
    return water_rects

# --------------------- 3D 植被 (樹木/灌木叢) ---------------------
def _rand_land_xy(water_rects, rng=None):
    if rng is None:
        rng = WORLD_A * 0.98   # 植被散佈範圍隨田區大小自動縮放
    x = y = 0
    for _ in range(20):
        x = random.uniform(-rng, rng); y = random.uniform(-rng, rng)
        if not any(a <= x <= c and b <= y <= d for (a, b, c, d) in water_rects):
            return x, y
    return x, y

def _bake_base(obj):
    """把物件變換烘進 mesh、原點歸零、底部貼 z=0 (放置時 location.z=0 即坐地面)"""
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True); bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    me = obj.data
    zmin = min(v.co.z for v in me.vertices)
    me.transform(Matrix.Translation((0, 0, -zmin))); me.update()
    obj.location = (0, 0, 0)

def make_tree_template(name, canopy_col, canopy_r, trunk_h):
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=trunk_h*0.07, depth=trunk_h)
    trunk = bpy.context.active_object; trunk.location = (0, 0, trunk_h/2)
    trunk.data.materials.append(mat_principled("bark", (0.20, 0.13, 0.07), roughness=1.0))
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=canopy_r)
    can = bpy.context.active_object
    can.location = (0, 0, trunk_h + canopy_r*0.4)
    can.scale = (1, 1, random.uniform(0.8, 1.1))
    can.data.materials.append(mat_principled("leaf", canopy_col,
                              colB=tuple(c*0.65 for c in canopy_col), roughness=0.95, noise_scale=9))
    trunk.select_set(True); can.select_set(True)
    bpy.context.view_layer.objects.active = trunk
    bpy.ops.object.join()
    tree = trunk; tree.name = name
    _bake_base(tree)
    tree.hide_render = True; tree.location = (0, 0, -500)
    return tree

def make_bush_template(name, col, r):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r)
    bush = bpy.context.active_object; bush.name = name
    bush.scale = (1, 1, random.uniform(0.4, 0.6))   # 壓扁成低矮團塊
    bush.data.materials.append(mat_principled("bushleaf", col,
                               colB=tuple(c*0.7 for c in col), roughness=0.95, noise_scale=12))
    _bake_base(bush)
    bush.hide_render = True; bush.location = (0, 0, -500)
    return bush

TREE_XY = []   # 樹木座標,供車輛擺放時避開

def _measure_and_ground(obj):
    """量測高度並把底部貼 z=0、XY 置中 (直接動頂點)。回傳原生高度 (m)"""
    me = obj.data
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    cx = (max(xs)+min(xs))/2; cy = (max(ys)+min(ys))/2; zmin = min(zs)
    me.transform(Matrix.Translation((-cx, -cy, -zmin))); me.update()
    return max(zs) - zmin

def load_veg_templates(kind):
    """匯入 VEG_DIR/<kind>/ 底下所有模型為隱藏範本。回傳 [(obj, 原生高度), ...]"""
    out = []
    d = os.path.join(VEG_DIR, kind)
    if not os.path.isdir(d):
        return out
    paths = []
    for root, _, files in os.walk(d):
        for fn in files:
            if fn.lower().rsplit(".", 1)[-1] in ("glb", "gltf", "blend", "fbx", "obj"):
                paths.append(os.path.join(root, fn))
    for path in sorted(paths):
        obj = import_model(path)
        if obj is None:
            print(f"    (植被匯入失敗: {os.path.basename(path)})")
            continue
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True); bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        h = _measure_and_ground(obj)
        if h <= 0.01:
            bpy.data.objects.remove(obj, do_unlink=True)
            continue
        obj.name = f"veg_tmpl_{kind}_{len(out)}"
        obj.hide_render = True; obj.location = (0, 0, -500)
        out.append((obj, h))
        print(f"  載入植被模型: {kind}/{os.path.basename(path)} (原生高 {h:.1f}m)")
    return out

def build_vegetation(water_rects):
    """散佈有高度、會投影的 3D 樹木與灌木叢。優先用 VEG_DIR 真實模型,否則程序化。連結複製共用 mesh 省資源"""
    TREE_XY.clear()
    real_trees  = load_veg_templates("tree")
    real_bushes = load_veg_templates("bush")
    tree_tmpls = [] if real_trees else [
        make_tree_template("tree_A", (0.14, 0.26, 0.10), random.uniform(2.2, 3.2), random.uniform(3.5, 5.0)),
        make_tree_template("tree_B", (0.20, 0.30, 0.12), random.uniform(1.8, 2.6), random.uniform(2.5, 4.0)),
    ]
    bush_tmpls = [] if real_bushes else [
        make_bush_template("bush_A", (0.18, 0.28, 0.12), random.uniform(0.6, 1.1)),
        make_bush_template("bush_B", (0.26, 0.30, 0.15), random.uniform(0.5, 0.9)),
    ]
    for i in range(N_TREES):
        if real_trees:
            tmpl, h = random.choice(real_trees)
            t = tmpl.copy()   # 連結複製,共用 mesh
            sc = random.uniform(*TREE_HEIGHT) / h
        else:
            t = random.choice(tree_tmpls).copy()
            sc = random.uniform(0.8, 1.4)
        bpy.context.collection.objects.link(t)
        t.name = f"tree_{i}"; t.hide_render = False; t.hide_viewport = False
        x, y = _rand_land_xy(water_rects)
        t.location = (x, y, 0)
        TREE_XY.append((x, y))
        t.rotation_euler.z = random.uniform(0, 2*math.pi)
        t.scale = (sc, sc, sc)
    for i in range(N_BUSHES):
        as_tree = real_trees and (not real_bushes or random.random() < BUSH_TREE_MIX)
        if as_tree:   # 縮小樹模當灌木 → 空拍下有立體樹冠
            tmpl, h = random.choice(real_trees)
            b = tmpl.copy()
            sc = random.uniform(*BUSH_TREE_HEIGHT) / h
        elif real_bushes:
            tmpl, h = random.choice(real_bushes)
            b = tmpl.copy()
            sc = random.uniform(*BUSH_HEIGHT) / h
        else:
            b = random.choice(bush_tmpls).copy()
            sc = random.uniform(0.7, 1.5)
        bpy.context.collection.objects.link(b)
        b.name = f"bush_{i}"; b.hide_render = False; b.hide_viewport = False
        x, y = _rand_land_xy(water_rects)
        b.location = (x, y, 0)
        b.rotation_euler.z = random.uniform(0, 2*math.pi)
        b.scale = (sc, sc, sc)
    print(f"  植被: {N_TREES} 樹 ({'真實模型' if real_trees else '程序化'}) + "
          f"{N_BUSHES} 灌木 ({'真實模型' if real_bushes else '程序化'})")

# --------------------- 迷彩材質 ---------------------
def make_camo_material(palette):
    j = random.uniform(0.85, 1.15)   # 每台車整體明度抖動,同色盤也不完全相同
    palette = [tuple(min(1.0, c * j) for c in col) for col in palette]
    mat = bpy.data.materials.new("Camo"); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out  = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = random.uniform(3, 7)
    noise.inputs["Detail"].default_value = 2
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].color = (*palette[0], 1)
    ramp.color_ramp.elements[1].position = 0.4
    ramp.color_ramp.elements[1].color = (*palette[1], 1)
    for i, pos in enumerate([0.6, 0.8]):
        el = ramp.color_ramp.elements.new(pos)
        el.color = (*palette[2 + (i % (len(palette) - 2))], 1)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.85
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

# =================================================================
#   真實車模:匯入 → 正規化 → 範本
# =================================================================
def _ensure_addon(name):
    try:
        import addon_utils
        addon_utils.enable(name, default_set=False, persistent=True)
    except ImportError:
        pass

def import_model(path):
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

def normalize_model(obj, spec, rot_fix=(0, 0, 0), name="", scale_mul=1.0):
    """直接對 mesh 頂點做矩陣變換 (避開 obj.dimensions 快取問題):
       自動擺平 (最長邊→水平X=車長、最矮邊→垂直Z=車高) → 手動微調 → 依車長縮放 → 置中落地"""
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True); bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    me = obj.data

    def dims():
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        zs = [v.co.z for v in me.vertices]
        return (max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs))

    def rot(axis, deg):
        me.transform(Matrix.Rotation(math.radians(deg), 4, axis)); me.update()

    d0 = dims()

    if AUTO_ORIENT:
        d = dims()
        longest = max(range(3), key=lambda i: d[i])
        if longest == 1:      # 最長邊在 Y → 繞 Z 轉 90° 移到 X
            rot('Z', 90)
        elif longest == 2:    # 最長邊在 Z (直立) → 繞 Y 轉 90° 移到 X
            rot('Y', 90)
        d = dims()
        if d[2] > d[1]:       # 車高(Z)仍比車寬(Y)大 → 繞 X 轉 90° 交換,使最矮邊朝上
            rot('X', 90)

    rx, ry, rz = rot_fix       # 手動微調 (例如自動擺平後車頂朝下,補 (180,0,0))
    if rx: rot('X', rx)
    if ry: rot('Y', ry)
    if rz: rot('Z', rz)

    # 依「車長 = X 邊」縮放到目標車長;scale_mul 可為數字或 (長,寬,高) 三元組
    if isinstance(scale_mul, (int, float)):
        scale_mul = (scale_mul, scale_mul, scale_mul)
    d = dims()
    target = sum(spec["len"]) / 2.0 * scale_mul[0]
    s = target / max(d[0], 1e-6)
    me.transform(Matrix.Scale(s, 4)); me.update()
    # 寬(Y)/高(Z) 相對車長的額外倍率 (非等比補正)
    ky = scale_mul[1] / scale_mul[0]; kz = scale_mul[2] / scale_mul[0]
    if abs(ky - 1) > 1e-6 or abs(kz - 1) > 1e-6:
        m = Matrix.Identity(4); m[1][1] = ky; m[2][2] = kz
        me.transform(m); me.update()

    # 置中 (X,Y) 並落地 (底部貼 z=0)
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    cx = (max(xs)+min(xs))/2; cy = (max(ys)+min(ys))/2; zmin = min(zs)
    me.transform(Matrix.Translation((-cx, -cy, -zmin))); me.update()
    obj.location = (0, 0, 0)

    fd = dims()
    flat = "OK 已躺平" if fd[2] <= min(fd[0], fd[1]) + 0.3 else "!! 車高(Z)偏大,可能還立著"
    print(f"    [{name}] 原始 {d0[0]:.1f}x{d0[1]:.1f}x{d0[2]:.1f} → 最終 長{fd[0]:.1f} 寬{fd[1]:.1f} 高{fd[2]:.1f} m  [{flat}]")

def load_templates():
    """掃描 MODELS_DIR/<類別>/,把每個車模載入為隱藏範本。回傳 {cls_id: [obj,...]}"""
    templates = {spec["id"]: [] for spec in CLASSES.values()}
    if not os.path.isdir(MODELS_DIR):
        print(f"  (未找到車模資料夾 {MODELS_DIR},將全部使用程序化立方體)")
        return templates
    for cls_name, spec in CLASSES.items():
        d = os.path.join(MODELS_DIR, cls_name)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            ext = fn.lower().rsplit('.', 1)[-1]
            if ext not in SUPPORTED:
                continue
            obj = import_model(os.path.join(d, fn))
            if obj is None:
                print(f"  略過(匯入失敗): {cls_name}/{fn}")
                continue
            # 檔名比對不分大小寫,避免大小寫差異導致修正失效
            fix = DEFAULT_FIX
            for k, v in MODEL_FIX.items():
                if k.lower() == fn.lower():
                    fix = v; break
            smul = 1.0
            for k, v in MODEL_SCALE.items():
                if k.lower() == fn.lower():
                    smul = v; break
            normalize_model(obj, spec, fix, name=f"{cls_name}/{fn}", scale_mul=smul)
            obj.name = f"tmpl_{cls_name}_{len(templates[spec['id']])}"
            obj.hide_render = True
            obj.location = (0, 0, -500)   # 收到地底,不入鏡
            templates[spec["id"]].append(obj)
            print(f"  載入車模: {cls_name}/{fn}")
    n = sum(len(v) for v in templates.values())
    print(f"  共載入 {n} 個車模範本")
    return templates

# --------------------- 車輛實例 ---------------------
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

def instance_from_template(template, idx, cls_id, center, water_rects):
    veh = template.copy()
    veh.data = template.data.copy()   # 獨立 mesh → 可各自套材質
    bpy.context.collection.objects.link(veh)
    veh.name = f"veh_{idx}"
    veh["yolo_class"] = cls_id
    veh.pass_index = idx + 1
    veh.hide_render = False; veh.hide_viewport = False
    veh.location = (0, 0, 0)
    place_on_ground(veh, center, water_rects)   # 先擺位 → 才能依所在地面挑迷彩色

    def apply_camo() -> None:
        if APPLY_CAMO:
            # 1. 先生成適合該地形的迷彩材質
            camo_mat = make_camo_material(palette_for_location(veh.location.x, veh.location.y))

            # 2. 定義「不想被迷彩覆蓋」的材質名稱關鍵字 (全部小寫)
            # 這些字眼通常是 3D 創作者用來命名玻璃、輪胎、車燈、金屬底盤的慣用語
            protect_kws = [ "glass", "window", "wheel", "tire", "rubber", "rim", "light", "lamp", "black", "metal", "interior",
                            "vidrios", "llanta", "luz", "inter", "bajo", "cromo", "rin", "Glass"]

            # 3. 判斷並替換材質
            if len(veh.data.materials) == 0:
                # 防呆：如果載入的模型完全沒有材質，就直接加上迷彩
                veh.data.materials.append(camo_mat)
            else:
                # 走訪車模身上的每一個材質插槽
                for i, mat in enumerate(veh.data.materials):
                    if mat is None:
                        continue
                    mat_name = mat.name.lower()

                    # 如果材質名稱「不包含」任何保護關鍵字，就判定為車身烤漆，將其替換為迷彩
                    if not any(kw in mat_name for kw in protect_kws):
                        veh.data.materials[i] = camo_mat

    if APPLY_CAMO:
        apply_camo()
    return veh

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

def setup_camera():
    bpy.ops.object.camera_add()
    cam = bpy.context.active_object
    bpy.context.scene.camera = cam
    return cam

def pick_viewpoint():
    r = random.random(); acc = 0
    for w, name, tr, hr in VIEWPOINTS:
        acc += w
        if r <= acc:
            return name, tr, hr
    v = VIEWPOINTS[-1]; return v[1], v[2], v[3]

def randomize_camera(cam, center):
    """依視角régime隨機擺相機:傾角越大越斜、高度越低越像貼近地面的無人機視角"""
    name, tr, hr = pick_viewpoint()
    height = random.uniform(*hr)
    tilt   = math.radians(random.uniform(*tr))
    az     = random.uniform(0, 2*math.pi)
    horiz  = height * math.tan(tilt)   # 傾角換算成水平偏移
    cam.location = (center[0] + math.sin(az)*horiz,
                    center[1] - math.cos(az)*horiz,
                    height)
    look = Vector((center[0]+random.uniform(-4,4), center[1]+random.uniform(-4,4), 0))
    direction = look - Vector(cam.location)
    quat = direction.to_track_quat('-Z', 'Y')
    roll = math.radians(random.uniform(-CAM_ROLL_DEG, CAM_ROLL_DEG))
    quat = quat @ Quaternion((0, 0, 1), roll)   # 疊加輕微側傾
    cam.rotation_euler = quat.to_euler()
    cam.data.lens = random.uniform(*CAM_LENS_RANGE)
    return name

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

OVERCAST_RATE = 0.35   # 多少比例的影像做成陰天漫射光 (幾乎無陰影 → 車輛輪廓最不明顯)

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
    clean_scene()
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
                vehicles.append(instance_from_template(tmpl, k, cls_id, center, water_rects))
            else:
                vehicles.append(spawn_procedural(cls_name, k, center, water_rects))

        bpy.context.view_layer.update()
        scene.render.filepath = f"{OUT}/images/{split}/img_{i:05d}.png"
        bpy.ops.render.render(write_still=True)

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

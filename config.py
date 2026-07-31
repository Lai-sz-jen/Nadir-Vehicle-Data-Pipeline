"""
"""

__all__ = ["OUT",
           "CLEAN_OUTPUT",
           "MODELS_DIR",
           "APPLY_CAMO",
           "AUTO_ORIENT",
           "MODEL_FIX",
           "MODEL_SCALE",
           "N_IMAGES",
           "VAL_RATIO",
           "RES",
           "SEED",
           "RENDER_ENGINE",
           "CYCLES_SAMPLES",
           "USE_NISHITA_SKY",
           "HDRI_PATH",
           "WORLD_STRENGTH",
           "HDRI_STRENGTH",
           "EXPOSURE",
           "GROUND_BUMP",
           "N_TREES",
           "N_BUSHES",
           "WORLD_A",
           "BASE_EXTENT",
           "OVERCAST_RATE",
           "VEH_TREE_DIST",
           "VEH_VEH_DIST",
           "TEX_DIR",
           "VEG_DIR",
           "TILE_METERS",
           "CROP_TEX",
           "TREE_HEIGHT",
           "BUSH_HEIGHT",
           "BUSH_TREE_MIX",
           "BUSH_TREE_HEIGHT",
           "CLASSES",
           "GREEN_CAMO",
           "SOIL_CAMO",
           "DRY_CAMO",
           "CAMO_PALETTES",
           "CAMO_BY_GROUND",
           "GROUND_MATCH_RATE",
           "CROP_TYPES",
           "SUPPORTED",
           "VIEWPOINTS",
           "CAM_ROLL_DEG",
           "CAM_LENS_RANGE"
           ]

import os
from collections import defaultdict

_CUR_DIR    = os.getcwd()

# ======================= 使用者設定 =======================
OUT        = f"{_CUR_DIR}/dataset/output"     # 原 ~/blender_camo_dataset;改到工作資料夾內方便 Cowork 驗證
CLEAN_OUTPUT = True    # True=每次執行前清空舊的 images/labels (避免殘檔污染);False=保留並同名覆蓋
MODELS_DIR = f"{_CUR_DIR}/assets/vehicle"  # 車模根目錄
APPLY_CAMO = True      # True=用迷彩材質蓋過原貼圖;False=保留車模原本材質
AUTO_ORIENT = True     # 自動把車「躺平」(最短邊=車高→轉到垂直)。多數情況免手動猜角度
# 自動擺平後若車頂仍朝下 (上下顛倒),在此針對該檔名補一個 180° 翻正,例如 (180,0,0)。
# 檔名比對不分大小寫。車頭朝前或朝後不影響偵測,不必理會。
MODEL_FIX = defaultdict(lambda :(0, 0, 0))
MODEL_FIX["humvee_transport.glb"] = (-90, 0, 0)  # 原 (90,0,0) 造成顛倒露車底,改 -90 翻正

# 單一車模額外縮放係數。檔名比對不分大小寫。
# 數值可為: 單一數字=等比縮放;或 (長,寬,高) 三元組=各軸倍率 (擺平後 X=車長,Y=寬,Z=高)。
MODEL_SCALE = defaultdict(lambda :(1.0, 1.0, 1.0))
    # 調整為實車悍馬尺寸 長4.9 x 寬2.2 x 高1.8 m (模型原始 3:1 偏瘦長,故各軸分開補正)
MODEL_SCALE["humvee_transport.glb"] = (0.61, 0.61, 0.61)    #(0.61, 0.86, 0.67)

N_IMAGES   = 2
VAL_RATIO  = 0.2
RES        = 640
SEED       = 42

# --------- 真實感 / 算圖設定 ---------
RENDER_ENGINE   = "CYCLES"   # "CYCLES"=路徑追蹤,最真實(較慢);"EEVEE"=快但較平
CYCLES_SAMPLES  = 48         # Cycles 取樣數,越高越乾淨越慢 (32~128 常見)
USE_NISHITA_SKY = True       # 真實大氣天空 (取代平面藍背景)
HDRI_PATH       = f"{_CUR_DIR}/assets/field.hdr"  # HDRI 環境光 (rural_asphalt_road);清空則退回 Nishita
WORLD_STRENGTH  = 0.25       # Nishita 天空強度 (無 HDRI 時用)。過曝調小、太暗調大
HDRI_STRENGTH   = 1.0        # HDRI 環境光強度 (HDRI 已含真實太陽亮度,通常 0.8~1.2)
EXPOSURE        = -0.3       # 相機曝光補償。整片白→往負調;太暗→往正調
GROUND_BUMP     = 0.25       # 地表凹凸強度 (0=平面, 0.2~0.4 有微起伏質感)
N_TREES         = 800        # 散佈的 3D 樹木數量 (有高度會投影 → 破除 2D 平面感)
N_BUSHES        = 15000      # 散佈的 3D 灌木/草叢團塊數量 (灌木太稀疏時調大)
# --------- 世界尺度 (需 ≥ 最遠可見距離 + 相機中心隨機範圍,否則會看到田區外的空白底面) ---------
WORLD_A     = 350.0          # 田區半徑 (m) → 700x700m 農地
BASE_EXTENT = 4000.0         # 底層地面半徑 (m),斜視角時接到地平線用
OVERCAST_RATE = 0.35         # 多少比例的影像做成陰天漫射光 (幾乎無陰影 → 車輛輪廓最不明顯)
VEH_TREE_DIST   = 6.0        # 車輛與樹木最小距離 (m),避免車被樹冠完全遮住造成「框到樹」的標註
VEH_VEH_DIST    = 8.0        # 車輛彼此最小中心距 (m),避免車身重疊 (最長車 4.9m + 餘裕)

# --------- PBR 地表貼圖 / 真實植被 (Runbook 步驟 3b/3c) ---------
TEX_DIR     = f"{_CUR_DIR}/assets/textures"   # PBR 地表貼圖根目錄
VEG_DIR     = f"{_CUR_DIR}/assets/vegetation"  # 真實樹木/灌木模型根目錄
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
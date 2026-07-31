# 合成空拍迷彩車輛資料集生成器

用 Blender 生成擬真的「農田 + 迷彩車輛」**空拍影像**,並自動產生 **YOLO 格式標註**,可直接用於訓練物件偵測模型。

不需要任何 3D 建模經驗,照著本文件執行即可。

---

## 目錄

- [這是什麼](#這是什麼)
- [環境需求](#環境需求)
- [安裝步驟](#安裝步驟)
- [快速開始](#快速開始)
- [完整流程](#完整流程)
- [設定速查表](#設定速查表)
- [輸出格式](#輸出格式)
- [疑難排解](#疑難排解)

---

## 這是什麼

| 項目 | 說明 |
|---|---|
| **輸出** | 640×640 PNG 影像 + YOLO `.txt` 標註 + `dataset.yaml` |
| **類別** | `0 = vehicle`(吉普車等)、`1 = large_vehicle`(悍馬等) |
| **場景** | 700×700m 農地,含稻田/翻耕地/水田/收割地/休耕地、產業道路、樹木與灌木 |
| **視角** | 模擬無人機:垂直俯視 120~200m、低斜視 80~120m、高斜視 60~80m |
| **變化性** | 每張影像隨機:光線方位、天候(晴/陰)、迷彩配色、車輛位置與角度、鏡頭焦距 |
| **擬真手法** | Cycles 路徑追蹤算圖、HDRI 環境光、PBR 地表貼圖、真實樹木模型、後製噪點 |

**標註原理**:直接從 3D 場景投影計算邊界框,標註 100% 精確,不需人工標記。

### 專案結構與檔案說明

本專案已高度模組化，以下是根目錄下重要檔案與資料夾的詳細說明：

| 檔案 / 資料夾 | 用途說明                                                                                      |
|---|-------------------------------------------------------------------------------------------|
| **📁 資料夾** |                                                                                           |
| `assets/` | 存放專案所需的各種素材，包含 3D 車輛模型 (`vehicle/`)、材質貼圖 (`textures/`)、植被模型 (`vegetation/`) 與 HDRI 環境光檔案。 |
| `cycle_diag_tools/` | 診斷工具資料夾，包含如 `diag_cycles.py` 等腳本，用於檢查 Blender Cycles 算圖引擎的狀態與硬體支援情形。                      |
| `dataset/` | 預設的產出目錄，生成的訓練用空拍影像 (`images/`) 與 YOLO 格式標註框檔 (`labels/`) 會儲存於此，並自動產生 `dataset.yaml`。      |
| `tools/` | 輔助工具資料夾，包含 `download_assets.py` (用於自動從 Poly Haven 下載免版稅的 HDRI、貼圖與模型) 等腳本。                 |
| **📄 核心腳本與設定** |                                                                                           |
| `blender_camo_dataset.py` | **主程式**，在 Blender 背景模式中執行，負責整合相機、地表、材質、車輛等所有模組，驅動整個影像與標註生成流程。                             |
| `config.py` | **全域參數設定檔**，包含生成數量、輸出路徑、相機參數、渲染品質、場景大小等所有可自訂選項，使用者主要修改此檔。                                 |
| `blender_env.yml` | Conda 虛擬環境配置檔，用於快速建立執行輔助腳本所需的 Python 環境。                                                  |
| **🧩 功能模組 (供主程式呼叫)** |                                                                                           |
| `camera.py` | 相機模組，設定虛擬無人機的高度、視角（俯視、斜視）、焦距、隨機晃動，以及負責計算相機內外參將 3D 座標投影至 2D 以生成 YOLO 標註框。                  |
| `landscape.py` | 地表模組，利用噪聲 (Noise) 程序化生成高低起伏的農地、水田、道路等地貌網格。                                                |
| `material.py` | 材質模組，處理場景物件的著色器 (Shader) 與 PBR 貼圖設定，控制地表材質的隨機分佈與無接縫處理。                                    |
| `model_loader.py` | 模型載入模組，負責將 `assets` 內的 3D 車輛等模型讀入場景中，並自動處理「躺平」、置中與縮放。                                     |
| `vegetation.py` | 植被模組，負責在生成的農地與道路邊緣隨機撒佈 (Scatter) 樹木與灌木，並自動避開農田與水域。                                        |
| `vehicle.py` | 車輛模組，控制車輛在場景中的隨機擺放（位置、旋轉角）、防重疊邏輯，以及套用隨機生成的迷彩塗裝。                                           |
| **🛠️ 輔助與後製工具** |                                                                                           |
| `postprocess_noise.py` | 後製工具腳本，在 Blender 渲染後執行，為影像加入隨機感光噪點、模糊、與 JPEG 壓縮痕跡，大幅提升影像擬真度。                              |
| `verify_labels.py` | 標註驗證工具，可將生成的 `.txt` YOLO 標註框重新畫回 `.png` 影像上，供使用者肉眼預覽並確認邊界框是否正確貼合車輛。                       |

---

## 環境需求

| 需求 | 版本 | 備註 |
|---|---|---|
| **Blender** | 5.2 LTS(或 4.2+) | 必須,官方完整版 |
| **Python** | 3.8+ | 系統 Python,用於輔助腳本 |
| **Pillow** | 任意 | 驗證與後處理腳本需要 |
| **NumPy** | 選用 | 有裝的話後處理較快,沒有也能跑 |

**硬體建議**:有獨立顯卡會快非常多(程式會自動偵測並啟用 NVIDIA / AMD / Intel / Apple GPU)。純 CPU 也能跑,但每張影像可能需數十秒。

**磁碟空間**:素材約 400MB,2000 張資料集約 1.5GB。

---

## 安裝步驟

### 1. 安裝 Blender

從 <https://www.blender.org/download/> 下載並安裝**官方版本**。

> ⚠️ 請勿使用 Microsoft Store 或 Snap 版本,可能缺少 Cycles 算圖引擎。

安裝後確認執行檔位置:

| 系統 | 預設路徑 |
|---|---|
| **Windows** | `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` |
| **macOS** | `/Applications/Blender.app/Contents/MacOS/Blender` |
| **Linux** | `blender`(若已加入 PATH) |

### 2. 安裝 Python 虛擬環境 (Conda)

我們提供 `blender_env.yml` 來快速建立 conda 虛擬環境。請開啟 Anaconda Prompt 或終端機，執行以下指令：

```bash
# 建立 conda 環境
conda env create -f blender_env.yml

# 啟動環境
conda activate blender_env
```

### 3. 準備車輛模型

車輛模型**需自行準備**(未包含在專案中),依類別放入對應資料夾:

```
assets/
└── vehicle/
    ├── vehicle/          ← 一般車輛 (class 0),如吉普車、轎車
    │   └── jeep_wrangler.glb
    └── large_vehicle/    ← 大型車輛 (class 1),如悍馬、卡車
        └── humvee_transport.glb
```

支援格式:`.glb` `.gltf` `.obj` `.fbx` `.stl` `.blend`

**免費模型來源**:[Sketchfab](https://sketchfab.com)、[Poly Haven](https://polyhaven.com)、[Quaternius](https://quaternius.com)、[Kenney](https://kenney.nl)

> 程式會自動把模型「躺平」、置中、落地,並縮放到該類別的真實車長。若車身姿態不對,見[疑難排解 D](#d-車輛側躺或上下顛倒)。

### 5. 下載場景素材

執行素材下載器,會自動從 [Poly Haven](https://polyhaven.com)(CC0 授權,可商用)抓取 HDRI、地表貼圖與植被模型:

<details open>
<summary><b>Windows</b></summary>

```powershell
python tools\download_assets.py
```
</details>

<details>
<summary><b>macOS / Linux</b></summary>

```bash
python3 tools/download_assets.py
```
</details>

下載完成後,從 `assets/hdri_candidates/` 挑一張喜歡的 `.hdr`,**複製並改名為 `field.hdr`** 放在 `assets/` 目錄中:

```powershell
# Windows
copy assets\hdri_candidates\rural_asphalt_road_2k.hdr assets\field.hdr
```
```bash
# macOS / Linux
cp assets/hdri_candidates/rural_asphalt_road_2k.hdr assets/field.hdr
```

> 素材為選用。若沒有 `field.hdr`,程式會自動改用程序化大氣天空;若 `assets/textures/` 為空,會退回程序化色塊。都能正常執行,只是擬真度較低。

---

## 快速開始

先用 **10 張**測試整條管線是否正常。編輯 `config.py`,把 `N_IMAGES` 改為 `10`,然後執行:

<details open>
<summary><b>Windows</b></summary>

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --python blender_camo_dataset.py
```
</details>

<details>
<summary><b>macOS</b></summary>

```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --python blender_camo_dataset.py
```
</details>

<details>
<summary><b>Linux</b></summary>

```bash
blender --background --python blender_camo_dataset.py
```
</details>

### 確認終端機輸出

正常會看到:

```
  算圖引擎: CYCLES
  Cycles 裝置: GPU (OPTIX) ['NVIDIA GeForce RTX 4070']
  Persistent Data: 開啟 (第一張較慢,之後大幅加速)
  環境光: HDRI (field.hdr), 每張隨機旋轉+強度抖動
  地表貼圖: dry×2, grass×1, rice×1, soil×2
  載入植被模型: tree/tree_small_02_2k.gltf (原生高 4.6m)
  植被: 800 樹 (真實模型) + 15000 灌木 (真實模型)
    [vehicle/jeep_wrangler.glb] 原始 ... → 最終 長4.4 寬2.3 高1.9 m  [OK 已躺平]
  共載入 2 個車模範本
  完成! 10 張影像 + 標註
```

**重點檢查**:
- `算圖引擎: CYCLES` — 若顯示 `BLENDER_EEVEE`,見[疑難排解 A](#a-算圖引擎顯示-blender_eevee-而非-cycles)
- `Cycles 裝置: GPU (...)` — 若顯示「使用 CPU 算圖」,速度會慢很多但仍可執行

### 檢查標註是否正確

```powershell
# Windows
python verify_labels.py dataset\output
```
```bash
# macOS / Linux
python3 verify_labels.py dataset/output
```

打開產生的 `dataset/output/verify_preview.png`,確認:

- ✅ 每個框都貼合車輛(斜視角那幾張也要包含車身高度)
- ✅ 車輛輪子著地、車頂朝上(不是側躺或顛倒)
- ✅ 沒有過曝(整片白)或過暗
- ✅ 車輛沒有陷入地面或浮空

---

## 完整流程

確認 10 張測試無誤後,進行正式生成。

### 步驟 1:調整生成張數

編輯 `config.py`:

```python
N_IMAGES = 2000        # 建議 800~2000
```

### 步驟 2:執行生成

**注意**:2000 張可能需要數小時,建議放著過夜跑。

<details open>
<summary><b>Windows</b></summary>

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --python blender_camo_dataset.py
```

若要防止電腦睡眠,先到「設定 → 系統 → 電源與電池」把睡眠設為「永不」。
</details>

<details>
<summary><b>macOS</b></summary>

```bash
caffeinate -i /Applications/Blender.app/Contents/MacOS/Blender --background --python blender_camo_dataset.py
```

`caffeinate -i` 可防止執行期間睡眠。
</details>

終端機每 20 張會回報一次進度。

### 步驟 3:後製加噪點(建議)

合成影像太「乾淨」會導致模型在真實資料上表現變差。此步驟隨機加入感光噪點、輕微模糊與 JPEG 壓縮痕跡,**不影響標註**。

```powershell
# Windows
python postprocess_noise.py dataset\output
```
```bash
# macOS / Linux
python3 postprocess_noise.py dataset/output
```

先預覽效果(不覆寫檔案,產生 `dataset/output/noise_preview.png` 對照圖):

```bash
python3 postprocess_noise.py dataset/output --preview
```

強度可在 `postprocess_noise.py` 最上方調整:

```python
NOISE_SIGMA = (0.0, 6.0)    # 噪點強度
BLUR_RADIUS = (0.0, 0.7)    # 模糊半徑 (px)
JPEG_Q      = (70, 95)      # JPEG 品質,越低痕跡越重
P_SKIP      = 0.15          # 保持乾淨的比例
```

### 步驟 4:訓練 YOLO

```bash
pip install ultralytics
yolo train data=dataset/output/dataset.yaml model=yolo11n.pt epochs=100 imgsz=640
```

---

## 設定速查表

以下參數都在 `config.py` 中。

### 基本

| 參數 | 預設 | 說明 |
|---|---|---|
| `N_IMAGES` | 2000 | 生成張數。測試用 10,正式 800~2000 |
| `OUT` | `dataset/output` | 輸出資料夾 |
| `CLEAN_OUTPUT` | `True` | 每次執行先清空舊資料集,避免殘檔污染 |
| `RES` | 640 | 影像邊長(像素) |
| `VAL_RATIO` | 0.2 | 驗證集比例 |
| `SEED` | 42 | 亂數種子,固定可重現相同結果 |

### 算圖品質與速度

| 參數 | 預設 | 說明 |
|---|---|---|
| `RENDER_ENGINE` | `"CYCLES"` | `CYCLES` 最真實;改 `"EEVEE"` 可快速迭代但較平 |
| `CYCLES_SAMPLES` | 48 | 取樣數。越高越乾淨越慢(32~128) |
| `EXPOSURE` | -0.3 | 曝光補償。整片白往負調、太暗往正調 |
| `HDRI_STRENGTH` | 1.0 | HDRI 環境光強度(0.8~1.2) |
| `WORLD_STRENGTH` | 0.25 | 無 HDRI 時的天空強度 |

### 場景

| 參數 | 預設 | 說明 |
|---|---|---|
| `WORLD_A` | 350.0 | 田區半徑(m)。**若畫面看到田區外的空白底面就調大** |
| `BASE_EXTENT` | 4000.0 | 底層地面半徑(m),斜視角接地平線用 |
| `N_TREES` | 800 | 樹木數量 |
| `N_BUSHES` | 15000 | 灌木/草叢數量。太稀疏就調大(會變慢) |
| `TILE_METERS` | 2.5 | PBR 貼圖每幾公尺重複。調小 → 紋理更細密 |
| `GROUND_BUMP` | 0.25 | 地表凹凸強度(0~0.4) |

### 相機視角

| 參數 | 預設 | 說明 |
|---|---|---|
| `VIEWPOINTS` | 見下 | `(權重, 名稱, 傾角範圍°, 高度範圍m)` |
| `CAM_LENS_RANGE` | (28, 60) | 焦距範圍(mm) |
| `CAM_ROLL_DEG` | 4.0 | 無人機晃動造成的側傾角度 |

```python
VIEWPOINTS = [
    (0.45, "nadir",        (0, 12),  (120, 200)),   # 垂直俯視
    (0.35, "low_oblique",  (15, 30), (80, 120)),    # 低斜視
    (0.20, "high_oblique", (35, 42), (60, 80)),     # 高斜視
]
```

> ⚠️ **重要**:提高高度或傾角時,視野會變大,必須同步調大 `WORLD_A`,否則畫面會拍到田區邊界外的空白地面。
> 粗估公式:`WORLD_A ≥ 高度 × tan(傾角 + 33°) + 40`

### 車輛

| 參數 | 預設 | 說明 |
|---|---|---|
| `MODELS_DIR` | `assets/vehicle` | 車模根目錄 |
| `APPLY_CAMO` | `True` | 用迷彩蓋過模型原貼圖。已是軍用塗裝的模型可設 `False` |
| `AUTO_ORIENT` | `True` | 自動把車模躺平 |
| `MODEL_FIX` | 見程式 | 各車模的手動旋轉微調,格式 `{"檔名.glb": (X, Y, Z)}` |
| `MODEL_SCALE` | 見程式 | 各車模的縮放微調。可填單一數字或 `(長, 寬, 高)` 三元組 |
| `VEH_VEH_DIST` | 8.0 | 車輛彼此最小距離(m),避免重疊 |
| `VEH_TREE_DIST` | 6.0 | 車輛與樹木最小距離(m),避免被樹冠遮住 |

### 隱蔽性(讓車輛輪廓不明顯)

| 參數 | 預設 | 說明 |
|---|---|---|
| `OVERCAST_RATE` | 0.35 | 陰天漫射光的比例。越高 → 陰影越少 → 車輛越難辨識 |
| `GROUND_MATCH_RATE` | 0.8 | 迷彩配色貼近所在地面顏色的比例 |
| `CAMO_BY_GROUND` | 見程式 | 田塊類型 → 對應色盤(綠 / 褐 / 土黃) |

---

## 輸出格式

```
dataset/output/
├── images/
│   ├── train/          img_00400.png ...
│   └── val/            img_00000.png ...
├── labels/
│   ├── train/          img_00400.txt ...
│   └── val/            img_00000.txt ...
└── dataset.yaml
```

**標註格式**(YOLO 標準,每行一個物件,數值皆為 0~1 正規化):

```
<class> <中心x> <中心y> <寬> <高>
0 0.403651 0.532697 0.100634 0.077666
1 0.461959 0.587132 0.118425 0.137052
```

**dataset.yaml**:

```yaml
path: <你的專案絕對路徑>/dataset/output
train: images/train
val: images/val

names:
  0: vehicle
  1: large_vehicle
```

---

## 疑難排解

### A. 算圖引擎顯示 `BLENDER_EEVEE` 而非 `CYCLES`

Blender 4.2+ 把 Cycles 改為外掛,某些安裝版本未預設啟用。

程式已內建自動啟用,若仍失敗:開啟 Blender GUI → `Edit → Preferences → Add-ons` → 搜尋 `Cycles` → 勾選啟用 → 關閉 Blender 後重跑。

> 註:Blender 5.x 的引擎清單即使不列出 CYCLES,程式仍會直接指定,通常可正常運作。

### B. 顯示「使用 CPU 算圖」

程式會依序嘗試 OPTIX → CUDA → HIP → ONEAPI → METAL。若都沒偵測到:

1. 開啟 Blender GUI → `Edit → Preferences → System → Cycles Render Devices`
2. 選擇你的 GPU 後端並勾選裝置
3. 更新顯示卡驅動程式

純 CPU 仍可執行,只是較慢。可降低 `CYCLES_SAMPLES` 或改用 `RENDER_ENGINE = "EEVEE"` 加速。

### C. 「共載入 0 個車模範本」

車模沒放進 `assets/vehicle/vehicle/` 或 `assets/vehicle/large_vehicle/` 子資料夾(掃描器只看這兩個)。檢查路徑與副檔名。

### D. 車輛側躺或上下顛倒

在 `config.py` 內的 `MODEL_FIX` 針對該檔名調整(繞車長軸 X 旋轉):

```python
MODEL_FIX = {
    "humvee_transport.glb": (90, 0, 0),    # 側躺 → 立正
    # 若變成顛倒露車底,改為 (-90, 0, 0)
}
```

終端機的 `[OK 已躺平]` 只表示放平成功,**側躺或顛倒無法從數字判斷,一定要看 `verify_preview.png`**。

### E. 車輛比例被拉長或太大/太小

用 `MODEL_SCALE` 分軸校正:

```python
MODEL_SCALE = {
    "humvee_transport.glb": (0.61, 0.86, 0.67),   # (長, 寬, 高) 各軸倍率
    "some_car.glb": 0.8,                          # 單一數字 = 等比縮放
}
```

### F. `RuntimeError: Object '...' cannot be selected because it is not in View Layer`

模型檔中含有未被場景引用的孤兒節點。程式已自動略過這類物件;若仍出現,請回報完整訊息。

### G. 標註框比車輛大很多

模型內含看不見的多餘幾何(如巨大的地板圓盤、輔助平面),把包圍盒撐大了。用 Blender GUI 開啟該模型檢查並刪除多餘物件,或改用其他模型。

### H. 畫面看到田區外的空白地面

視野超出田區範圍。調大 `WORLD_A`,或降低 `VIEWPOINTS` 中的高度與傾角。

### I. 整片白(過曝)或太暗

先調 `EXPOSURE`(往負變暗:-0.6、-1.0),再調 `HDRI_STRENGTH`(1.0 → 0.7)。太暗則反向。

### J. 算圖太慢

依效果由大到小:

1. 確認有啟用 GPU(見疑難排解 B)
2. 降低 `N_BUSHES`(15000 → 5000)與 `N_TREES`
3. 降低 `CYCLES_SAMPLES`(48 → 32)
4. 改用 `RENDER_ENGINE = "EEVEE"` 快速迭代,確認畫面 OK 再切回 Cycles

### K. `ModuleNotFoundError: No module named 'numpy'` / `'PIL'`

請確認您已正確啟動 conda 環境，且環境中包含這些套件。

`postprocess_noise.py` 在沒有 NumPy 時會自動改用純 PIL 模式(較慢但可用);`verify_labels.py` 則必須要有 Pillow。

### L. 下載素材時出現 `HTTP Error 403`

Poly Haven 會擋預設的 Python User-Agent,程式已內建瀏覽器標頭。若仍失敗,可能是網路限制,請改用瀏覽器手動從 <https://polyhaven.com> 下載後放入對應資料夾。

---

## 進階建議

- **混入真實資料**:研究顯示「合成 + 少量真實資料」的混合訓練效果最佳。取得任何真實空拍照後,加進 `images/train` 與對應標註,準確度會明顯提升。
- **遮蔽感知標註**:目前被樹木遮擋的車輛仍會框出完整車身。若需要只框可見部分,可改用 Cycles 的 IndexOB 分割通道計算可見度(需另外開發)。
- **增加干擾物**:在田間加入房舍、電線桿、農機具等,可提升模型泛化能力、降低誤報。
- **注意小目標**:200m 高度下解析度約 40cm/px,車輛僅約 12 像素。若模型收斂困難,可降低飛行高度或提高 `RES`。

---

## 授權說明

- 本程式碼:自由使用
- Poly Haven 素材:CC0(公眾領域,可商用)
- **車輛模型**:請自行確認來源授權條款

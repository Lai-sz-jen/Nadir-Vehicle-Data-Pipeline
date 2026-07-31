import bpy, os, random
from math import pi
from config import TEX_DIR, TILE_METERS, CROP_TYPES, CROP_TEX, WORLD_A, BASE_EXTENT
from material import mat_principled

PLOT_RECTS = []     # [(x0,y0,x1,y1,作物種類), ...] 供迷彩配色查詢
_TEX_SETS = None   # {資料夾: [{"diff":..,"nor":..,"rough":..}, ...]}

def _load_img(path, non_color=False):
    img = bpy.data.images.load(path, check_existing=True)
    if non_color:
        img.colorspace_settings.name = 'Non-Color'
    return img


def add_plane(x0, y0, x1, y1, z=0.0):
    bpy.ops.mesh.primitive_plane_add(size=1)
    p = bpy.context.active_object
    p.scale = ((x1 - x0), (y1 - y0), 1)
    p.location = ((x0 + x1) / 2, (y0 + y1) / 2, z)
    return p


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
    mapping.inputs["Rotation"].default_value = (0, 0, random.uniform(0, 2*pi))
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

def pick_crop():
    r = random.random(); acc = 0
    for w, kind, a, b, rough, metal in CROP_TYPES:
        acc += w
        if r <= acc:
            return kind, a, b, rough, metal
    c = CROP_TYPES[-1]; return c[1], c[2], c[3], c[4], c[5]


def road_material():
    if random.random() < 0.5:
        return mat_principled("road_concrete", (0.30,0.29,0.27), (0.38,0.37,0.34), 1.0, 0.0, 30)  # 調暗,HDRI 下不過曝
    return mat_principled("road_asphalt", (0.13,0.13,0.14), (0.19,0.19,0.20), 0.95, 0.0, 30)

def build_landscape():
    A: float|int = WORLD_A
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


def ground_kind_at(x, y):
    """查詢座標落在哪種田塊上;不在任何田塊 (田埂/道路) 回傳 None"""
    for x0, y0, x1, y1, kind in PLOT_RECTS:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return kind
    return None
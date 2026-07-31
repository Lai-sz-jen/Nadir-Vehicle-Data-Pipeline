import os, bpy, math, random
from mathutils import Matrix
from config import (CLASSES, MODELS_DIR, SUPPORTED, MODEL_FIX, MODEL_SCALE, AUTO_ORIENT, APPLY_CAMO, CAMO_PALETTES,
                    CAMO_BY_GROUND, GROUND_MATCH_RATE)
from model_loader import load_model
from landscape import ground_kind_at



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
            obj = load_model(os.path.join(d, fn))
            if obj is None:
                print(f"  略過(匯入失敗): {cls_name}/{fn}")
                continue
            # 檔名比對不分大小寫,避免大小寫差異導致修正失效
            fix = MODEL_FIX[fn]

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


def palette_for_location(x, y):
    """依所在地面挑迷彩色盤 → 車身與背景對比降低,輪廓不明顯"""
    if random.random() < GROUND_MATCH_RATE:
        pool = CAMO_BY_GROUND.get(ground_kind_at(x, y))
        if pool:
            return random.choice(pool)
    return random.choice(CAMO_PALETTES)


def instance_from_template(template, idx, cls_id, center, water_rects):
    veh = template.copy()
    veh.data = template.data.copy()   # 獨立 mesh → 可各自套材質
    bpy.context.collection.objects.link(veh)
    veh.name = f"veh_{idx}"
    veh["yolo_class"] = cls_id
    veh.pass_index = idx + 1
    veh.hide_render = False; veh.hide_viewport = False
    veh.location = (0, 0, 0)
      # 先擺位 → 才能依所在地面挑迷彩色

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
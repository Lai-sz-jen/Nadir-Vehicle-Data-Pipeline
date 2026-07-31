import os, bpy, random
from math import pi
from config import VEG_DIR, N_TREES, N_BUSHES, TREE_HEIGHT, BUSH_HEIGHT, BUSH_TREE_HEIGHT, BUSH_TREE_MIX, WORLD_A
from model_loader import load_model
from mathutils import Matrix
from material import mat_principled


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
        obj = load_model(path)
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


def _rand_land_xy(water_rects, rng=None):
    if rng is None:
        rng = WORLD_A * 0.98   # 植被散佈範圍隨田區大小自動縮放
    x = y = 0
    for _ in range(20):
        x = random.uniform(-rng, rng); y = random.uniform(-rng, rng)
        if not any(a <= x <= c and b <= y <= d for (a, b, c, d) in water_rects):
            return x, y
    return x, y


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
        t.rotation_euler.z = random.uniform(0, 2*pi)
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
        b.rotation_euler.z = random.uniform(0, 2*pi)
        b.scale = (sc, sc, sc)
    print(f"  植被: {N_TREES} 樹 ({'真實模型' if real_trees else '程序化'}) + "
          f"{N_BUSHES} 灌木 ({'真實模型' if real_bushes else '程序化'})")
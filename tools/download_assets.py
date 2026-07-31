"""
Poly Haven 素材自動下載器(在 Mac 上用一般 python3 跑,無需額外套件)
    python3 download_assets.py            # 下載 HDRI 候選 + PBR 貼圖 + 樹木模型
    python3 download_assets.py hdri       # 只下載 HDRI 候選
下載內容:
  - hdri_candidates/  3 張田野 HDRI(2k)→ 挑一張存成 field.hdr
  - textures/{grass,rice,soil,dry}/  各 1-2 組 PBR 貼圖(diff/nor_gl/rough,2k jpg)
  - vegetation/tree/  樹木 glTF 模型
全部 CC0,來源 polyhaven.com
"""
import json, os, sys, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
API = "https://api.polyhaven.com"

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"}

def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())

def download(url, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print(f"    已存在,跳過: {os.path.relpath(dest, ROOT)}")
        return
    print(f"    下載: {os.path.relpath(dest, ROOT)}")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)

def match(asset, keywords):
    text = " ".join([asset.get("name", "")] + asset.get("tags", []) +
                    asset.get("categories", [])).lower()
    return any(k in text for k in keywords)

# ---------- HDRI ----------
def do_hdris():
    print("== HDRI 候選 ==")
    assets = get_json(f"{API}/assets?type=hdris")
    picks = [(s, a) for s, a in assets.items()
             if match(a, ["field", "meadow", "farm", "countryside"])
             and not match(a, ["night", "sunset", "sunrise", "moon"])]
    picks.sort(key=lambda x: -x[1].get("download_count", 0))
    for slug, a in picks[:3]:
        try:
            files = get_json(f"{API}/files/{slug}")
            url = files["hdri"]["2k"]["hdr"]["url"]
            download(url, os.path.join(ROOT, "../assets/hdri_candidates", f"{slug}_2k.hdr"))
        except Exception as e:
            print(f"    [略過 {slug}] {e}")

# ---------- PBR 貼圖 ----------
TEX_PLAN = {  # 資料夾: (要的關鍵字, 排除關鍵字, 取幾組)
    # 注意: soil 改由 do_soil() 用指定代號下載 (關鍵字比對會抓錯,如混凝土/木桌)
    "grass": (["grass", "meadow", "lawn"], ["dry", "dead", "rock", "snow", "mud", "leaves"], 2),
    "dry":   (["dry grass", "hay", "straw", "stubble", "dead grass"], ["snow"], 1),
}
MAPS = {"Diffuse": "diff", "nor_gl": "nor_gl", "Rough": "rough"}

def do_textures():
    print("== PBR 地表貼圖 ==")
    assets = get_json(f"{API}/assets?type=textures")
    used = set()
    for folder, (want, block, n) in TEX_PLAN.items():
        picks = [(s, a) for s, a in assets.items()
                 if s not in used and match(a, want) and not match(a, block)]
        picks.sort(key=lambda x: -x[1].get("download_count", 0))
        print(f"  [{folder}]")
        for slug, a in picks[:n]:
            used.add(slug)
            try:
                files = get_json(f"{API}/files/{slug}")
                for key, token in MAPS.items():
                    if key not in files:
                        continue
                    res = files[key].get("2k") or next(iter(files[key].values()))
                    ext = "jpg" if "jpg" in res else next(iter(res.keys()))
                    download(res[ext]["url"], os.path.join(
                        ROOT, "../assets/textures", folder, f"{slug}_{token}_2k.{ext}"))
            except Exception as e:
                print(f"    [略過 {slug}] {e}")

# ---------- 樹木/灌木模型 ----------
def _fetch_model(slug, folder):
    files = get_json(f"{API}/files/{slug}")
    node = files["gltf"]["2k"]["gltf"]
    base = os.path.join(ROOT, "../assets/vegetation", folder, slug)
    download(node["url"], os.path.join(base, os.path.basename(node["url"])))
    for rel, info in node.get("include", {}).items():
        download(info["url"], os.path.join(base, rel))

def do_models():
    assets = get_json(f"{API}/assets?type=models")
    for folder, want, block, n in [
        ("tree", ["tree"], ["stump", "dead", "log", "palm"], 2),
        ("bush", ["bush", "shrub", "fern", "grass clump"], ["tree", "dead"], 2),
    ]:
        print(f"== {folder} 模型 ==")
        picks = [(s, a) for s, a in assets.items() if match(a, want) and not match(a, block)]
        picks.sort(key=lambda x: -x[1].get("download_count", 0))
        for slug, a in picks[:n]:
            try:
                _fetch_model(slug, folder)
            except Exception as e:
                print(f"    [略過 {slug}] {e}")

# ---------- soil 專用:指定素材代號 (關鍵字比對容易抓錯) ----------
SOIL_SLUGS = ["brown_mud_dry", "brown_mud_02", "mud_cracked_dry_riverbed_002",
              "brown_mud_03", "dry_riverbed_rock_01"]

def do_soil():
    print("== soil 泥土貼圖 (指定代號) ==")
    got = 0
    for slug in SOIL_SLUGS:
        if got >= 2:
            break
        try:
            files = get_json(f"{API}/files/{slug}")
            for key, token in MAPS.items():
                if key not in files:
                    continue
                res = files[key].get("2k") or next(iter(files[key].values()))
                ext = "jpg" if "jpg" in res else next(iter(res.keys()))
                download(res[ext]["url"], os.path.join(
                    ROOT, "../assets/textures", "soil", f"{slug}_{token}_2k.{ext}"))
            got += 1
        except Exception as e:
            print(f"    [略過 {slug}] {e}")

if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 else "all"
    if only in ("all", "hdri"):
        do_hdris()
    if only == "all":
        do_textures()
        do_models()
    if only in ("all", "soil"):
        do_soil()
    print("完成。")

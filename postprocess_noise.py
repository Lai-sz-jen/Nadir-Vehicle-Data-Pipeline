"""
資料集後處理:模擬真實航拍相機的成像瑕疵 (縮小合成→真實差距)
每張影像「隨機強度」施加:
  1. 高斯感光噪點 (ISO grain)
  2. 輕微鏡頭模糊
  3. JPEG 壓縮痕跡 (記憶體內 encode/decode,輸出仍是 png)
標註不受影響。預設就地覆寫 images/ 下所有圖。

用法:
    python3 postprocess_noise.py <資料集根目錄>          # 就地處理
    python3 postprocess_noise.py <資料集根目錄> --preview # 只出前3張對照圖,不覆寫
"""
import glob, io, os, random, sys
from PIL import Image, ImageFilter
try:
    import numpy as np
except ImportError:
    np = None   # 無 numpy 時改用 PIL 疊加噪點圖層

SEED = 123
NOISE_SIGMA = (0.0, 6.0)    # 高斯噪點標準差 (0~255 尺度),每張隨機
BLUR_RADIUS = (0.0, 0.7)    # 模糊半徑 px,每張隨機
JPEG_Q      = (70, 95)      # JPEG 質量,每張隨機 (越低壓縮痕跡越重)
P_SKIP      = 0.15          # 少數影像保持乾淨,增加多樣性

def _add_noise_pil(img, sigma, rng):
    """無 numpy 時的高斯噪點:建一張以 128 為中點的噪點圖,用 ImageChops 做 add/subtract"""
    from PIL import ImageChops
    r2 = random.Random(rng.randrange(1 << 30))
    n = img.width * img.height * 3
    data = bytes(max(0, min(255, int(r2.gauss(128, sigma)))) for _ in range(n))
    noise = Image.frombytes("RGB", img.size, data)
    pos = ImageChops.subtract(noise, Image.new("RGB", img.size, (128, 128, 128)))
    neg = ImageChops.subtract(Image.new("RGB", img.size, (128, 128, 128)), noise)
    return ImageChops.subtract(ImageChops.add(img, pos), neg)

def degrade(img, rng):
    if rng.random() < P_SKIP:
        return img
    # 1. 鏡頭模糊
    r = rng.uniform(*BLUR_RADIUS)
    if r > 0.05:
        img = img.filter(ImageFilter.GaussianBlur(r))
    # 2. 感光噪點
    sigma = rng.uniform(*NOISE_SIGMA)
    if sigma > 0.2:
        if np is not None:
            a = np.asarray(img, np.float32)
            a = a + np.random.default_rng(rng.randrange(1 << 30)).normal(0, sigma, a.shape)
            img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        else:
            img = _add_noise_pil(img, sigma, rng)
    # 3. JPEG 壓縮痕跡
    q = rng.randint(*JPEG_Q)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=q)
    buf.seek(0)
    return Image.open(buf).convert("RGB")

def main():
    root = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/Desktop/dataset_gen/output")
    preview = "--preview" in sys.argv
    rng = random.Random(SEED)
    paths = sorted(glob.glob(f"{root}/images/*/*.png"))
    if not paths:
        print(f"找不到影像: {root}/images/"); return
    if preview:
        tiles = []
        for p in paths[:3]:
            im = Image.open(p).convert("RGB")
            deg = degrade(im, rng)
            pair = Image.new("RGB", (im.width*2+6, im.height), (0, 0, 0))
            pair.paste(im, (0, 0)); pair.paste(deg, (im.width+6, 0))
            tiles.append(pair)
        c = Image.new("RGB", (tiles[0].width, sum(t.height+6 for t in tiles)), (0, 0, 0))
        y = 0
        for t in tiles:
            c.paste(t, (0, y)); y += t.height + 6
        out = f"{root}/noise_preview.png"
        c.save(out)
        print(f"預覽 (左=原圖 右=加噪): {out}")
        return
    for i, p in enumerate(paths):
        img = Image.open(p).convert("RGB")
        degrade(img, rng).save(p)
        if (i+1) % 200 == 0:
            print(f"  {i+1}/{len(paths)}")
    print(f"完成,共處理 {len(paths)} 張 (就地覆寫)")

if __name__ == "__main__":
    main()

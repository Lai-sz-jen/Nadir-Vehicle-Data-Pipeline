"""
YOLO 標註驗證工具 (獨立於 Blender,用一般 Python 跑)
把 labels/ 裡的框畫回 images/ 上,拼成一張 preview,確認標註對準。

用法:
    pip install pillow
    python verify_labels.py ~/blender_camo_dataset
"""
import sys, os, glob
from PIL import Image, ImageDraw

def main():
    root = "./dataset/output"
    colors = {0: (0, 255, 255), 1: (255, 90, 0)}  # 每類一個顏色

    # 取 train 前 4 張來拼圖
    imgs = sorted(glob.glob(f"{root}/images/train/*.png"))[:4]
    if not imgs:
        imgs = sorted(glob.glob(f"{root}/images/*/*.png"))[:4]
    if not imgs:
        print(f"找不到影像,確認路徑: {root}/images/")
        return

    thumb = 512
    canvas = Image.new("RGB", (thumb*2 + 15, thumb*2 + 15), (30, 30, 30))
    total_boxes = 0
    for idx, ip in enumerate(imgs):
        img = Image.open(ip).convert("RGB").resize((thumb, thumb))
        d = ImageDraw.Draw(img)
        lp = ip.replace("/images/", "/labels/").rsplit(".", 1)[0] + ".txt"
        if os.path.exists(lp):
            for line in open(lp):
                line = line.strip()
                if not line:
                    continue
                c, cx, cy, w, h = line.split()
                c = int(c)
                cx, cy, w, h = float(cx)*thumb, float(cy)*thumb, float(w)*thumb, float(h)*thumb
                d.rectangle([cx-w/2, cy-h/2, cx+w/2, cy+h/2],
                            outline=colors.get(c, (255,255,255)), width=3)
                total_boxes += 1
        canvas.paste(img, ((idx % 2)*(thumb+5)+5, (idx // 2)*(thumb+5)+5))

    out = f"{root}/verify_preview.png"
    canvas.save(out)
    print(f"共畫了 {total_boxes} 個框,拼圖已存到: {out}")
    print("打開這張圖檢查:框有沒有貼合車輛?有沒有漏框或多框?")

if __name__ == "__main__":
    main()

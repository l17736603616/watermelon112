#!/usr/bin/env python3
"""
水印替换程序 v3.2
────────────────────────────────────────────────────────────────
逻辑：
  1. 检测半透明白色/蓝色卡片块，定位整个水印区域
  2. 在卡片内找顶部蓝色区（logo+标题）和底部蓝色区（维保单位）
  3. 将替换图片强制形变填入，完全匹配原水印宽高
  4. 输出到 output/ 文件夹（自动创建）

依赖：pip install Pillow numpy
用法：
  python watermark_replacer.py photo.jpg
  python watermark_replacer.py *.jpg
  python watermark_replacer.py *.jpg -o ./my_output
────────────────────────────────────────────────────────────────
"""

import sys, os, glob, argparse
import numpy as np
from PIL import Image

_DIR           = os.path.dirname(os.path.abspath(__file__))
DEFAULT_HEADER = os.path.join(_DIR, "header_tongfangtaider.jpg")
DEFAULT_BAR    = os.path.join(_DIR, "bar_tongfangtaider.jpg")
DEFAULT_OUT    = os.path.join(_DIR, "output")


# ════════════════════════════════════════════════════════════════
# 检测
# ════════════════════════════════════════════════════════════════

def find_card_and_regions(arr, w, h):
    """
    1. 检测半透明白色/蓝色卡片块（整个水印区域）
    2. 在卡片内找顶部蓝色区和底部蓝色区
    返回 (header_box, bar_box)，均为 (x1,y1,x2,y2)
    """
    search_x2 = int(w * 0.65)
    search_y1 = int(h * 0.50)

    # ── 每行判断是否属于水印卡片 ──────────────────────────────────
    card_rows = []
    for y in range(search_y1, h):
        row = arr[y, 5:search_x2].astype(float)
        r, g, b = row[:,0], row[:,1], row[:,2]
        mn = np.minimum(np.minimum(r,g),b)
        mx = np.maximum(np.maximum(r,g),b)
        # 浅色灰白 | 半透明蓝色 | 纯蓝色
        mask = ((mn > 130) & (mx-mn < 70)) | \
               ((b-r > 25) & (mn > 100))   | \
               ((b-r > 60) & (b > 150))
        if mask.mean() > 0.40:
            card_rows.append(y)

    if not card_rows:
        return None, None

    # ── 合并相邻段（间距<30px视为同一卡片）─────────────────────────
    runs, s = [], card_rows[0]
    for i in range(1, len(card_rows)):
        if card_rows[i] - card_rows[i-1] > 30:
            runs.append((s, card_rows[i-1]))
            s = card_rows[i]
    runs.append((s, card_rows[-1]))

    merged = [list(runs[0])]
    for r in runs[1:]:
        if r[0] - merged[-1][1] < 50:
            merged[-1][1] = r[1]
        else:
            merged.append(list(r))

    # 取最大段作为主卡片
    cy1, cy2 = max(merged, key=lambda r: r[1]-r[0])
    if cy2 - cy1 < h * 0.05:
        return None, None

    # ── 卡片左右边界 ────────────────────────────────────────────────
    col_scores = []
    for x in range(0, search_x2):
        col = arr[cy1:cy2, x].astype(float)
        r, g, b = col[:,0], col[:,1], col[:,2]
        mn = np.minimum(np.minimum(r,g),b)
        mx = np.maximum(np.maximum(r,g),b)
        mask = ((mn > 130) & (mx-mn < 70)) | \
               ((b-r > 25) & (mn > 100))   | \
               ((b-r > 60) & (b > 150))
        col_scores.append(mask.mean())
    col_scores = np.array(col_scores)
    light_cols = np.where(col_scores > 0.35)[0]
    if len(light_cols) == 0:
        return None, None
    cx1 = int(light_cols[0])
    cx2 = int(light_cols[-1]) + 1

    # ── 在卡片内找蓝色区段 ──────────────────────────────────────────
    blue_zones = []
    in_blue, zone_s = False, None
    for y in range(cy1, cy2):
        row = arr[y, cx1:cx2].astype(int)
        blue_r = np.mean(row[:,2] - row[:,0] > 40)
        is_blue = blue_r > 0.35
        if is_blue and not in_blue:
            zone_s = y
            in_blue = True
        elif not is_blue and in_blue:
            blue_zones.append((zone_s, y))
            in_blue = False
    if in_blue and zone_s:
        blue_zones.append((zone_s, cy2))

    if len(blue_zones) < 2:
        return None, None

    # 顶部：最靠上的蓝色段（向上延伸覆盖白色logo框）
    top_y1_raw, top_y2 = blue_zones[0]
    top_y1 = top_y1_raw
    # 向上找白色logo框
    for y in range(top_y1_raw - 1, cy1 - 1, -1):
        col = arr[y, cx1:cx1 + max(1, (cx2-cx1)//3)].astype(float)
        if (np.minimum(np.minimum(col[:,0],col[:,1]),col[:,2]) > 200).mean() > 0.5:
            top_y1 = y
        else:
            break

    header_box = (cx1, top_y1, cx2, top_y2)

    # 底部：最靠下的蓝色段
    bot_y1, bot_y2 = blue_zones[-1]
    bar_box = (cx1, bot_y1, cx2, bot_y2)

    return header_box, bar_box


# ════════════════════════════════════════════════════════════════
# 替换（强制形变）
# ════════════════════════════════════════════════════════════════

def replace_region(img, region, src_img):
    x1, y1, x2, y2 = region
    stretched = src_img.resize((x2-x1, y2-y1), Image.LANCZOS)
    out = img.copy()
    out.paste(stretched, (x1, y1))
    return out


# ════════════════════════════════════════════════════════════════
# 单图处理
# ════════════════════════════════════════════════════════════════

def process_image(input_path, output_path, header_img, bar_img):
    try:
        img = Image.open(input_path).convert("RGB")
        arr = np.array(img)
        w, h = img.size
        print(f"  尺寸: {w}×{h}")

        header_box, bar_box = find_card_and_regions(arr, w, h)

        if header_box is None:
            print("  ⚠ 未检测到顶部水印区域，跳过")
            return False
        if bar_box is None:
            print("  ⚠ 未检测到底部水印区域，跳过")
            return False

        hx1,hy1,hx2,hy2 = header_box
        bx1,by1,bx2,by2 = bar_box
        print(f"  顶部: ({hx1},{hy1})-({hx2},{hy2})  {hx2-hx1}×{hy2-hy1}px")
        print(f"  底部: ({bx1},{by1})-({bx2},{by2})  {bx2-bx1}×{by2-by1}px")

        img = replace_region(img, header_box, header_img)
        img = replace_region(img, bar_box,    bar_img)

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        img.save(output_path, quality=95)
        print(f"  ✓ {output_path}")
        return True

    except Exception as e:
        import traceback
        print(f"  ✗ 失败: {e}")
        traceback.print_exc()
        return False


# ════════════════════════════════════════════════════════════════
# 主程序
# ════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="同方泰德水印替换工具 v3.2",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python watermark_replacer.py photo.jpg
  python watermark_replacer.py *.jpg
  python watermark_replacer.py *.jpg -o ./my_output
        """)
    parser.add_argument("inputs",            nargs="+",              help="输入图片（支持 *.jpg 通配符）")
    parser.add_argument("-o","--output-dir", default=DEFAULT_OUT,    help="输出目录（默认: ./output）")
    parser.add_argument("--suffix",          default="",             help="文件名后缀")
    parser.add_argument("--header",          default=DEFAULT_HEADER, help="顶部替换图")
    parser.add_argument("--bar",             default=DEFAULT_BAR,    help="底部替换图")
    args = parser.parse_args()

    EXT = {".jpg",".jpeg",".png",".bmp",".webp"}
    files = []
    for p in args.inputs:
        matched = glob.glob(p)
        files.extend(matched if matched else ([p] if os.path.isfile(p) else []))
    files = [f for f in files if os.path.splitext(f)[1].lower() in EXT]

    if not files:
        print("错误：没有找到有效图片"); sys.exit(1)

    for label, path in [("顶部替换图", args.header), ("底部替换图", args.bar)]:
        if not os.path.exists(path):
            print(f"错误：{label} 不存在 → {path}"); sys.exit(1)

    header_img = Image.open(args.header).convert("RGB")
    bar_img    = Image.open(args.bar).convert("RGB")
    os.makedirs(args.output_dir, exist_ok=True)

    print(f"顶部替换图: {header_img.size[0]}×{header_img.size[1]}")
    print(f"底部替换图: {bar_img.size[0]}×{bar_img.size[1]}")
    print(f"输出目录:   {os.path.abspath(args.output_dir)}")
    print(f"共 {len(files)} 张\n{'─'*40}")

    ok = fail = 0
    for i, src in enumerate(files, 1):
        print(f"[{i}/{len(files)}] {os.path.basename(src)}")
        base, ext = os.path.splitext(os.path.basename(src))
        dst = os.path.join(args.output_dir, base + args.suffix + ext)
        if process_image(src, dst, header_img, bar_img):
            ok += 1
        else:
            fail += 1

    print(f"{'─'*40}\n完成：成功 {ok} 张，失败 {fail} 张")
    print(f"输出目录：{os.path.abspath(args.output_dir)}")

if __name__ == "__main__":
    main()

# 同方泰德水印替换工具 v3.2

自动将维保照片中的**清华同方**水印替换为**同方泰德**水印。

## 文件说明

```
watermark_replacer.py        # 主程序
header_tongfangtaider.jpg    # 顶部替换图（logo+蓝色标题区）
bar_tongfangtaider.jpg       # 底部替换图（维保单位栏）
```

## 安装依赖

```bash
pip install -r requirements.txt
```

## 使用方法

```bash
# 单张
python watermark_replacer.py photo.jpg

# 批量（自动输出到 output/ 文件夹）
python watermark_replacer.py *.jpg

# 指定输出目录
python watermark_replacer.py *.jpg -o ./my_output
```

## 检测原理

通过识别照片中的**半透明白色/蓝色水印卡片**精确定位水印区域，
再在卡片内部分别找顶部蓝色标题区和底部蓝色维保单位栏，
将替换图片强制形变填入，完全匹配原水印宽高。

## EXE 生成

上传所有文件后，点击仓库 **Actions** 标签，等待自动打包完成，
在 Artifacts 中下载 `watermark_replacer_exe.zip`。

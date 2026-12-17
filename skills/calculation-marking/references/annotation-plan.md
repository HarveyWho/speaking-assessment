# 红笔批注脚本

`annotate_pages.py` 将已核对的批注计划绘制到原图底图上，生成每张原图对应一页的 A4 PDF。适用于照片、PNG 截图及已渲染为图片的扫描 PDF。原文件保持可追溯，字体、坐标和批注由本次任务决定。

## 执行

使用当前环境已安装的 `reportlab` 和 `Pillow`。缺少依赖时，按该环境的包管理方式安装这两个包。

```bash
python3 scripts/annotate_pages.py 'Annotation Plan.json' 'Calculation Practice Marked.pdf'
pdftoppm -r 144 -jpeg -jpegopt quality=95 'Calculation Practice Marked.pdf' 'Calculation Practice Marked'
```

脚本路径相对技能根目录。实际调用时可使用脚本的绝对路径；输入、输出路径由当前任务传入。

中文批注优先使用宋体。脚本会查找 macOS 系统宋体。其他系统可用 `--font` 指定已安装且有中文字形的 TrueType 字体，并按需用 `--font-index` 指定 TTC 子字体索引。

```bash
python3 scripts/annotate_pages.py 'Annotation Plan.json' 'Calculation Practice Marked.pdf' --font '/path/to/Songti.ttc' --font-index 6
```

PDF 按原图比例居中放入 A4 页面。照片 EXIF 方向会先应用到显示方向，批注坐标与该方向对应。`pages` 数组顺序就是最终页序。

## 计划示例

坐标和显式字号均以显示方向的原图像素为单位，左上角为原点。`text` 的 `y` 是基线；`math` 的 `y` 近似为分数横线位置。省略 `font_size` 时，按成品 13 pt 绘制。

```json
{
  "title": "Calculation Practice Marked",
  "pages": [
    {
      "image": "Page 1.jpg",
      "marks": [
        {"type": "tick", "x": 810, "y": 350},
        {"type": "circle", "x": 235, "y": 435, "width": 60, "height": 65},
        {"type": "text", "x": 340, "y": 430, "text": "计算对，还要约分为", "font_size": 21},
        {"type": "math", "x": 650, "y": 430, "parts": [["frac", 3, 4]], "font_size": 21},
        {"type": "cross", "x": 810, "y": 525},
        {"type": "line", "x": 220, "y": 550, "x2": 270, "y2": 550},
        {"type": "math", "x": 500, "y": 525, "parts": [["frac", 8, 20], " + ", ["frac", 2, 20], " = ", ["frac", 1, 2]], "font_size": 21}
      ]
    }
  ]
}
```

`image` 支持绝对路径，或相对计划 JSON 所在目录的路径。PDF 输入先逐页渲染为图片，再填写对应路径和像素坐标。

## 批注项

- `tick`、`cross` 以 `x`、`y` 定位，`size` 控制笔画范围，默认 22 像素。
- `circle` 以 `x`、`y` 为中心，`width`、`height` 给出椭圆直径。
- `line` 从 `x`、`y` 到 `x2`、`y2`，可作下划线或引线。
- `text` 使用 `text` 字段和可选 `font_size`，写单行简短提示。
- `math` 的 `parts` 可包含普通数学字符串、`["frac", 分子, 分母]` 和 `["mixed", 整数部分, 分子, 分母]`。例如 `["mixed", 1, 5, 12]` 显示为上下排版的带分数。分子、分母和整数部分采用整数，分母为正整数。

坐标、圆圈大小与字号应逐页量取。图像尺寸变化后重新核对，成品空白位置与本次笔迹决定布局。长提示可拆成数个 `text` 项，或用更短的句子。

## 脚本校验与交付检查

脚本检查支持的标注类型、基础数值、分数输入和页面边界。生成中出现错误时，最终目标只在全部页面写入成功后才替换。

批注计划由模型阅读题目、核算和定位后填写。算式判定、每题覆盖、圈注是否包住正确位置，以及批注是否压到学生笔迹，都需按技能流程逐项检查。对一般分数，使用精确有理数校验数值；单独记录题目要求的最简形式或带分数形式。

交付前渲染最终 PDF，逐页查看。将导出的图片按实际页名或上传序号命名，并核对它们与合并 PDF 对应。

修改脚本后可运行 `python3 scripts/test_annotate_pages.py`，检查所有批注类型、输入校验和失败重试时对源图及既有成品的保护。

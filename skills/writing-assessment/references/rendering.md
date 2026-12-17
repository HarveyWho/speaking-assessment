# 渲染输入

这个脚本用于重新排版的逐句订正或单独评分表。原页批改用原图叠加、原 PDF 注记或 Word 原位编辑。

运行 `python scripts/render_feedback.py INPUT.json OUTPUT.pdf`。依赖 ReportLab。脚本会查找 macOS 系统宋体和 Arial，纯英文可使用 PDF 内置字体。在其他系统上制作中文批注时，通过顶层 `fonts.chinese` 指定有中文字形的已安装 TrueType 字体文件。可用 `fonts.english` 和 `fonts.english_bold` 指定英文 TrueType 字体。TTC 可用 `chinese_index` 和 `chinese_bold_index` 指定字形索引，通常从 0 开始。macOS 系统宋体的默认索引为常规 6、粗体 1。

顶层字段：title、pages。pages 为数组，每页有 title、blocks。页面不渲染页眉、页脚、页码或标题下的注释；不传入 subtitle、running_title 和 footer。每页必须显式安排，越界时脚本报错，不静默截断。

blocks 可用：
- `{"type":"heading","text":"Discussion 批改"}`
- `{"type":"text","text":"中文解释，可含 ReportLab Paragraph 标记","size":10.5,"after":9}`
- `{"type":"space","height":8}`
- `{"type":"correction","label":"1","lines":[["It ",{"text":"are","replacement":"is"}," useful."]],"note":"主谓一致。"}`
- `{"type":"scores","rows":[{"name":"任务完成","score":4,"weight":10,"evidence":"具体依据。"}]}`

correction.lines 每项是一行，各 run 为字符串或对象。对象 text 为黑字原文；replacement 为红色上方替换。replacement 空字符串表示只删除，text 空字符串表示插入。每个 run 占原文与替换宽度中的较大值，必须人工合理断行。font_size 和 replacement_size 可设在 correction 中。不要为了挤入一行而缩小到难读。

脚本同时生成 OUTPUT.pdf.layout.json，供检查边界；这不是视觉验收，也不用于用户交付。输出后重新提取文字，核对分数和订正内容，再渲染检查全部页面。

评分 rows 必须包含五项，每项 weight 为 10（字段沿用原名称，表示该项满分）。总分为五项 score 之和，另用 heading 显示“写作评分 X / 50”。每项 evidence 写自然的教师评语。

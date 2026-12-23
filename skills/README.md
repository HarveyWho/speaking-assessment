# 教学 Skills · Teaching Skills

给支持文件读取和脚本执行的 AI 助手使用。每个技能可单独安装，用于作业批改、口语反馈或英语听力制作。

| Skill | 适用任务 | 交付 |
| --- | --- | --- |
| [`calculation-marking`](calculation-marking/SKILL.md) | 计算题照片、截图或扫描件 | 原页上的红色勾叉、错因与订正，合并 PDF 和单页图片 |
| [`writing-assessment`](writing-assessment/SKILL.md) | 手写或打字的英语作文 | 原稿旁批、分项与总分，按任务选择评分量表 |
| [`speaking-assessment`](../SKILL.md) | 英语演讲、口头表达和固定文本朗读 | 转写、教学评分与练习，依录音证据完成反馈 |
| [`voicestudio`](voicestudio/README.md) | 英语听力配音、自然弱读与调整语速 | 多语速 MP3、同速前后对比和本地核对记录 |

口语评分技能位于仓库根目录。口语的安装步骤见 [仓库说明](../README.md)。

## 安装

制作听力可使用 [VoiceStudio 安装和试音说明](voicestudio/README.md)。批改计算题或作文时，可在 Codex 中发送以下指令。

> 请用 `$skill-installer` 从 `HarveyWho/speaking-assessment` 安装 `skills/calculation-marking` 和 `skills/writing-assessment`。先读 `skills/README.md`，再为需要执行的 PDF 脚本安装依赖。

也可手动把所需的整个技能目录复制到项目的 `.agents/skills/` 或用户的 `~/.agents/skills/`。重启 Codex 可刷新技能列表。其他支持 Agent Skills 的助手按各自的技能位置安装。也可让助手直接读取 `SKILL.md` 并按需使用其中链接的参考说明。参见 [Codex 技能文档](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)。

## 使用

- 调用 `$calculation-marking` 时附上作业原页、题目要求和可用的答案或批改样例。逐题核算，不能辨认的字迹标为“待确认”。
- 调用 `$writing-assessment` 时附上原稿、题目及适用量表。常规作业默认五项各 10 分。考试优先用经核对的任务专用量表。

两个 Python 脚本接收已核对的 JSON 数据并生成 PDF。适合由 AI 助手或教师先核题、评分及安排批注，再调用脚本导出。原页 PDF 尺寸有明确要求时，可用 PDF 注记工具直接叠加。计算题的图片叠加脚本按比例把底图置于 A4 页面。写作脚本适用于已打字、需要重新排版的逐句批改和评分表，手写原稿用原页批注工具处理。

## 运行批改示例

克隆仓库后进入 `skills/` 目录。使用 Python 3.10 或更新版本，安装 Pillow 和 ReportLab。下方是 macOS/Linux 命令，Windows PowerShell 可使用 `py -3 -m venv .venv`，并用 `.\.venv\Scripts\python.exe` 代替激活后的 `python`。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python calculation-marking/scripts/annotate_pages.py examples/calculation-plan.json "out/Calculation Marked.pdf"
python writing-assessment/scripts/render_feedback.py examples/writing-feedback.json "out/Writing Marked.pdf"
python calculation-marking/scripts/test_annotate_pages.py
```

如需把计算题的 PDF 转为单页 JPG，可以安装 Poppler 并运行 `pdftoppm -r 144 -jpeg "out/Calculation Marked.pdf" "out/Calculation Marked"`。也可使用已有的 PDF 渲染工具。

中文批注优先使用宋体。macOS 会查找系统宋体。其他系统的字体设置见 [计算题批注计划](calculation-marking/references/annotation-plan.md) 和 [写作渲染格式](writing-assessment/references/rendering.md)。字体由使用者自行安装，英文示例可用 PDF 内置字体运行。

## 数据与许可证

示例是原创虚构作答。两个 PDF 脚本在本机读写文件，不调用云端服务。使用 AI 平台处理真实作业时，按平台的数据设置和课堂授权处理。请把学生原稿、成绩、批改成品和凭据放在仓库外，提交或报告问题时使用虚构样例。

原创技能说明、脚本和示例采用 [MIT 许可证](../LICENSE)。依赖和字体适用各自的许可证。

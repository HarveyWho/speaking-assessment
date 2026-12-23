# Speaking Assessment · 口语评分

让支持本地文件与 Python 的 AI 助手，为英语演讲和固定文本朗读整理有证据的教学反馈。

本项目包含 Agent Skill、课堂评分量表、朗读反馈模板，以及 FFmpeg → faster-whisper → Azure Speech 的证据采集脚本。默认只做本地转写；云端评测需要使用者授权并显式加上 `--allow-cloud`。

## 可以做什么

- 演讲：按发音 25、语调韵律 20、流利度 15、逻辑连贯 15、内容 15、词汇语法 10 组织课堂教学评分。
- 原话批改在核对后的演讲文字稿中标出修改和练习建议，听不清的词句保留 `...?`。
- 朗读：保留原文，给出完整句子的重音、停顿和整句重读练习。
- 区分实际发言、参考稿、服务原始分数与教师教学判断，保留可核查证据。
- 仅有文字时评价文字；缺少声音证据的维度留空。

这是一套课堂反馈工作流，不是官方考试评分器。命令行脚本采集证据，AI/教师复核后再编写报告；脚本本身不会自动生成教学总分或 PDF。

需要制作英语听力时，可单独安装 [VoiceStudio](skills/voicestudio/README.md)，生成自然对话和多语速 MP3。计算题与英语作文批改见 [教学 Skills](skills/README.md)。

## 给朋友的 AI 的安装指令

把仓库链接和下面这段话一起交给朋友的 AI：

> 请安装 https://github.com/HarveyWho/speaking-assessment 的口语评分 skill。先阅读 README.md 和 SKILL.md，在独立 Python 环境中安装依赖并运行 doctor。根据你的平台设置技能目录；如果不支持自动发现 skill，请手动读取 SKILL.md。默认只做本地处理。调用 Azure 前说明会上传音频及参考文本，并取得我的授权；密钥由我在终端配置。不要把转写当成发音分析，也不要把服务原始分数直接当作教学成绩。

## 安装

推荐 Python 3.11。先安装 [Python](https://www.python.org/downloads/)、[Git](https://git-scm.com/downloads) 和 [FFmpeg](https://ffmpeg.org/download.html)，确保 `ffmpeg`、`ffprobe` 在 PATH 中。首次转写会下载 `small.en` 模型，需要联网；之后可使用缓存进行本地转写。Python 依赖也需要首次联网安装。

### macOS / Linux

```bash
git clone https://github.com/HarveyWho/speaking-assessment.git
cd speaking-assessment
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/assess.py doctor
```

macOS 已使用 Homebrew 时可以用 `brew install ffmpeg`；Ubuntu/Debian 可以用 `sudo apt-get install ffmpeg`。按自己系统的包管理方式安装即可。

### Windows PowerShell

```powershell
git clone https://github.com/HarveyWho/speaking-assessment.git
cd speaking-assessment
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/assess.py doctor
```

下文的 `python` 指这个虚拟环境的解释器；Windows 可直接替换为 `.\.venv\Scripts\python.exe`。Windows 的 Azure 凭据请使用环境变量，`configure` 的私有文件存储仅用于 macOS/Linux。首次发布在 macOS Apple Silicon 验证；其他系统仍需核对本机 Speech SDK 和 CTranslate2 的兼容性。

## 让 AI 发现这个 skill

Codex 可把仓库克隆到用户技能目录 `~/.agents/skills/speaking-assessment`，或项目的 `.agents/skills/speaking-assessment`，再按上面的步骤安装依赖。也可让 Codex 的 skill-installer 从本仓库安装。路径与发现方式以 [官方文档](https://learn.chatgpt.com/docs/build-skills) 为准。

其他 AI 助手使用各自支持的技能目录；没有技能发现功能时，让它读取本仓库的 `SKILL.md`、按需读取 `references/` 并调用脚本。完整流程要求助手具备文件读取、命令执行和获授权的网络访问能力。纯文字聊天仍可使用量表与反馈方法。

`agents/openai.yaml` 是可选的 OpenAI 界面元数据，不是运行脚本的必要条件。无需 OpenAI API Key；AI 助手本身的使用条件由相应平台决定。

## 使用

以下命令在仓库根目录、虚拟环境激活后运行。输出使用新的或空目录，避免覆盖已有记录。

### 1. 只做本地转写

```bash
python scripts/assess.py run "/path/to/Speech.mp4" --out "/path/to/Speech Review" --local-only
```

不传任何云选项时同样默认本地处理。它生成原始媒体清单、16 kHz 单声道 WAV 和带时间信息的转写。Whisper 转写不提供可靠的发音、重音或语调评分。

### 2. 配置自己的 Azure Speech

每位使用者自行创建 Speech 资源，核对地区、可用性和实际费用：[Azure 官方说明](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-pronunciation-assessment?pivots=programming-language-python)。本仓库的开源许可证不包含 Azure 服务或使用额度。

macOS/Linux 在自己的终端运行：

```bash
python scripts/assess.py configure
```

地区正常输入，密钥隐藏输入，配置保存在 `~/.config/speaking-assessment/azure.json`，文件权限为 600。也支持环境变量 `AZURE_SPEECH_KEY`、`AZURE_SPEECH_REGION`（兼容 `SPEECH_KEY`、`SPEECH_REGION`）。不要把密钥发给 AI 聊天、提交到 Git 或写进报告。

`doctor` 检查依赖和凭据是否存在，不发起评测，也不能证明云服务连通或额度可用。

### 3. 获得授权后做云端评测

`--allow-cloud` 表示允许将选定音频及参考文本发送到 Azure。AI 必须先获得本次用户授权，或核对适用于本次任务的既有授权。

```bash
python scripts/assess.py run "/path/to/Speech.mp4" --out "/path/to/Cloud Review" --allow-cloud --reference "/path/to/Script.txt"
```

无稿演讲可省略 `--reference`。固定文本朗读应使用核实过的原文。默认 Azure locale 是 `en-US`；`--locale` 只改变 Azure 设置，本地转写仍针对英语。韵律评测的语言支持以 Azure 文档为准，本实现仅在 `en-US` 请求 Prosody。

已有本地转写时可以单独续跑 Azure，无须重复转写：

```bash
python scripts/assess.py azure "/path/to/Speech Review/Speech Audio.wav" --out "/path/to/Speech Review/Azure Assessment.json" --reference "/path/to/Script.txt" --allow-cloud
```

逐句批改需要 Azure 原始识别文字时，先用 [无参考稿转录流程](references/runtime.md#无参考稿转录) 保存带时间的文字。需要对稿时另跑带参考稿的评测，使用另一个输出文件。

多音轨使用 `run --audio-stream 1` 等零起始音轨索引，并核实其中确实是学生声音。原视频应另行保留；提取不等于备份原文件。

### 4. 复核证据并写反馈

| 文件 | 用途 |
| --- | --- |
| `Media Manifest.json` | 来源路径、SHA-256、音轨、时长、提取方式 |
| `Speech Audio.wav` | 完整选定音轨的 PCM 音频 |
| `Transcript.json` / `Transcript.txt` | 本地转写与时间信息 |
| `Azure Assessment.json` | 实际调用后的原始服务结果和分段分数 |
| `Azure Transcript.txt` | 从无参考稿服务结果提取的带时间原始识别文字 |
| `Run Status.json` | 流程状态，含未接通或部分结果说明 |

检查识别片段是否覆盖学生发言、原稿是否对齐、关键错词是否可靠，再按 [量表](references/rubric.md) 和 [SKILL.md](SKILL.md) 组织教学反馈。`service_results_received` / `evidence_ready_for_review` 仅表示获得待复核证据，不代表全段已评或报告已完成。不要用分段分数的简单平均冒充官方整篇成绩。

本地转写成功退出 0，但状态仍是 `partial_evidence`；无声音、缺凭据、未授权云传输或评测不完整退出 2。无凭据时已有转写会保留。单独运行 `azure` 不会改写先前的 `Run Status.json`，以新增结果和实际覆盖核查记录为准。

PDF/DOCX 使用所在 AI 环境提供的文档工具生成，再提取文字并渲染检查；本项目未捆绑 PDF 渲染器。中文报告使用宋体；字体需由使用者合法安装。不要仅凭导出成功声称内容或版式已经验证。

## 示例与隐私

[原创练习短文](examples/Reading%20Passage.txt) 和 [虚构反馈示例](examples/Reading%20Feedback%20Example.md) 用于演示，不包含学生资料、真实录音、教材节选或真实评分。

真实媒体、转写和成绩请保存在仓库外。`.gitignore` 排除了常见媒体、证据输出、密钥配置和虚拟环境，但不能替代提交前检查。提交代码前运行 `git status`，只暂存预期文件。每位使用者自行取得录音处理和云端传输授权，原作者的授权不会随 skill 转移。更多说明见 [PRIVACY.md](PRIVACY.md)。

## 检查与贡献

只需标准库和已安装的 FFmpeg 即可执行离线测试，不需要 Azure 账号或模型下载：

```bash
python -m unittest discover -s tests -p 'test*.py' -v
```

测试覆盖云端授权、凭据缺失、无声音状态、分数有效性、原文件保护、音频提取及来源哈希；它们不是学生评分准确率验证。GitHub Actions 执行这些离线检查。真实云端服务仍由使用者在自己的账号中验证。

提交问题或改进前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。

## License / English

MIT © 2026 HarveyWho，见 [LICENSE](LICENSE)。本仓库自行编写的说明、脚本和原创示例适用该许可证；Python 依赖、模型及 Azure 服务遵守各自许可证或条款，未将其二进制文件或模型权重打包分发。

An evidence-based English speaking/reading assessment skill for AI agents. Read `SKILL.md`, install Python dependencies and FFmpeg, and run `python scripts/assess.py doctor`. Local transcription is the default. Azure uploads require user authorization plus `--allow-cloud`. The scripts collect evidence; an AI/teacher reviews it before producing feedback. No student data, cloud credentials, model weights, or automatic PDF generator are included.

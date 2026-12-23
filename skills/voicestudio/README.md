# VoiceStudio · 英语听力制作

把英文稿录成多人对话，或轻调已有录音的重音、停顿与语速。可导出 MP3、同速弱读对比和分段复听记录。

**试用示例**　[赶末班车](examples/train.json) 是一段原创的双人问答。主持人问乘客是不是跑着去赶末班车的。乘客说，到站时离发车只剩两分钟。示例配置保留 `two minutes` 的重音，生成 1.2 倍和 1.3 倍两份音频。

## 交给 Codex 安装

> 请用 `$skill-installer` 从 GitHub 仓库 `HarveyWho/speaking-assessment` 安装 `skills/voicestudio`。读取其中的 SKILL.md，先运行 doctor 核对本机依赖，再用 examples/train.json 生成一段双人英语听力。请把音频和工作文件存到仓库外。

也可以复制整个 `skills/voicestudio` 目录到本机的技能目录。安装后可在新对话里这样调用 `$voicestudio`。

> 用 $voicestudio 制作一段英音采访。主持人用 host，嘉宾用 casual。按原文自然弱读，保留数字、否定词和转折词，给我 1.2 倍和 1.3 倍两个版本。

## 在终端试音

以下命令从本仓库根目录运行。实测环境为 macOS Apple Silicon、VoiceStudio 0.5.7 的本地 Python 3.11 运行环境、FFmpeg 和 FFprobe。已有其他安装位置时，把 `VS` 改为技能目录的实际路径。

```sh
VS="$PWD/skills/voicestudio"
python3 "$VS/scripts/voicestudio.py" doctor
```

| 目标 | 所需环境 |
| --- | --- |
| 调整已有录音的速度 | Python、NumPy、SciPy、FFmpeg 和 FFprobe |
| 从文字合成新对话 | 另需已初始化的 VoiceStudio 本地环境和完整的 OmniVoice 模型，含音频分词器 |
| 自然弱读及语调微调 | 另需 PocketSphinx 和 Praat-Parselmouth |
| 逐段转写检查 | 可选 `--asr`，需 sherpa-onnx 和本地 Parakeet 模型 |

先在 VoiceStudio 中完成模型安装。检查 `doctor` 返回的 `commands`、`modules`、`OmniVoice` 和 `voices`。弱读扩展缺失时按[依赖与工作流说明](references/workflow.md#本机运行环境)补齐。仓库中不包含 VoiceStudio 应用、模型权重或 Python 运行环境。

```sh
JOB="$(mktemp -d)"
python3 "$VS/scripts/voicestudio.py" render "$VS/examples/train.json" \
  --work "$JOB/work" --out "$JOB/audio" --compare 1 --zip
```

`audio` 中有两档语速的 MP3、第一句的同速弱读对比和只含两份正式录音的 ZIP。`work` 中保留干声和 QA 记录。调整同一稿件时复用工作目录，换一个输出目录。只改某一段的 `seed` 可重录该段，其他已缓存片段可继续使用。

仅需变速时，把输入路径换成自己的原速音频。命令会在输入旁创建工作目录存放核对记录。

```sh
python3 "$VS/scripts/voicestudio.py" speed "$HOME/Music/Interview.wav" \
  --speeds 1.2 1.3 --out "$HOME/Music/Interview MP3" --zip
```

## 声音与隐私

- `host`、`casual`、`storyteller` 分别是英音男主持、轻快女声和沉稳女声。随附的三段参考音频由 VoiceStudio 合成，逐字稿与音频同名。[查看参考音频与逐字稿](assets/voices)。
- 处理已有整轨时，按 [source 示例](references/workflow.md#整轨保留与局部弱读)在静音处标出分界。脚本根据音素对齐调整局部节奏与辅音强弱。转写差异需复听，特别注意数字、否定和词尾。
- 脚本用本地模型。原稿、私人录音、路径、分段转写和 QA 报告请保留在自己的工作目录。分享前只选择适合公开的文件。
- 自编代码和说明采用仓库的 [MIT 许可证](../../LICENSE)。应用、模型和依赖遵循各自条款。使用合成音频前请核对对应模型和用途的要求。

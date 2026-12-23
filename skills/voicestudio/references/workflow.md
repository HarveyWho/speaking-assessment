# 操作说明

## 新稿与干声

按交付主题建一个 UTF-8 JSON 计划。文件路径可以是绝对路径或相对于计划文件的路径。以下是一份可直接跑的试音稿。先用一问一答核对角色声音、语速和语气，再扩展到整篇。

```json
{
  "title": "The Last Train",
  "speeds": [1.2, 1.3],
  "strength": 1.27,
  "turns": [
    {
      "voice": "host",
      "text": "Did you have to run to catch the last train?",
      "seconds": 4.95,
      "focus": ["run", "last", "train"],
      "gap": 0.36
    },
    {
      "voice": "casual",
      "text": "We did! We got to the station with just two minutes to spare.",
      "seconds": 6.4,
      "focus": ["two", "minutes"]
    }
  ]
}
```

- `text` 是核对用的逐字稿，`spoken` 仅允许更改标点与大小写。说话人标签、舞台提示、人工停顿标签留在稿外。多句长回答在意思完整处切成若干段，建议先试每段约 5 至 25 秒。可给相邻段相同的 `voice`。
- `host` 为 Storyteller 英音男声，`casual` 为较轻快的 Casual 英音女声，`storyteller` 为较沉稳的 Storyteller 英音女声。参考音频及其逐字稿位于 `assets/voices`。它们都是本机合成的样本。若要从当前应用的属性预设新建声音，先运行 `doctor`，使用 `preset:预设ID`。同一 ID 在相同工作目录下复用生成的参考音色。低音说话人可手动指定 `"low": true`，默认仅 `host` 为低音。
- 可以用 `"audio": "takes/line.wav"` 代替一段的配音生成。此时 `voice` 只帮助选择基频范围。逐段模式会修整录音边缘、平衡响度。要保留既有整轨的相对音量和停顿，用下面的 `source` 模式。
- `seconds` 是本段的合成时长提示，省略时由模型估计。`gap` 是该段后追加的静音秒数。建议从接话 0.25 至 0.45 秒、转换话题 0.45 至 0.65 秒试起，另保留两侧短呼吸。全局 `lead`、`tail` 控制开头与结尾留白。
- 如需匹配教材时长，在顶层设置 `target_seconds`。脚本统一微调整段时间基准，再从同一批干声直接制作各个速度。若 QA 的 `fit_ratio` 偏离 1 太多，优先调整分段合成时长，避免用长静音填时。请保留题目已经锁定的文本。
- 需要修停顿时查看 QA 中每段的 `raw_gaps`，各项记录该段原始 WAV 的停顿起点、长度。比如原始干声 1.86 到 2.38 秒有不自然的停顿，可在该段设 `"pauses": [[2.0, 0.14]]`，即把覆盖第 2 秒的停顿缩至 0.14 秒。只做有依据的缩短，保留两端的辅音。新合成段会收短超过 0.8 秒的内部空白，已提供的音轨默认保留。换录音后重新确认停顿位置。
- 缓存键包含音色、台词、时长、模型路径和种子。局部重录只修改该段的 `seed`，微调弱读、重音和停顿时复用原有 `--work`。长任务用进度日志确认每段完成，终止确实卡住的调用后复用已完成的 WAV。不要放任同一失败段无限重试。

## 整轨保留与局部弱读

```json
{
  "title": "Interview V3",
  "source": "Interview V2.wav",
  "speeds": [1.2, 1.3],
  "turns": [
    {"voice": "host", "end": 4.55, "text": "Did you have to run to catch the last train?", "strength": 1.14, "focus": ["run", "train"]},
    {"voice": "casual", "text": "We did! We got to the station with just two minutes to spare.", "focus": ["two", "minutes"]}
  ]
}
```

上例的 4.55 秒仅示范格式。根据实际波形与台词在换人或换意群的静音中点设置 `end`，时间从原音频开头累计。下一段接续上一段，末段省略 `end` 覆盖余下录音。整轨模式不重录、不删间隔，保留已有语调，所有时间码按所选倍率同比换算。不要叠加 `gap`、`pauses` 或 `target_seconds`。含大量音乐、重叠人声的素材宜先取得独立对白。

## 两种模式共用

| 字段 | 用途 |
|---|---|
| `speeds` | 倍率列表，未设置为 1 倍。命令行 `--speeds` 优先。适用于 0.5 至 2 倍的练习。 |
| `strength` | 全局或单段弱读量，0 关闭，默认 1.27，上限 1.5。过于模糊时先减弱该段，再核对对齐。 |
| `focus` | 需突出的英文单词列表。数词、否定和答案词尤其值得标出。避免把整句都加重。 |
| `align_text` | 仅用于音素对齐。数字、缩写或生词无法匹配时给等价的完整读法，例如把 12 写成 twelve。检查读音和单词顺序，保留原始 `text`。 |
| `rise_hz` | 可选的句尾目标基频。只在试听有依据时设置，英音男声追问可先试 150 至 160 Hz。默认沿用原有曲线。 |

只改速度直接执行 `speed`，无需对齐、生成模型或逐字稿。默认读取原声音频，输出语音用的 24 kHz 单声道 128 kbps MP3。速度不代表难度，给出实测总时长与平均词速并试听。

`--compare 2` 额外输出第二段首个倍率的同速前后对比。前半段关闭弱读处理，后半段开启，间隔 0.85 秒。可在 QA 的 `compare_after_seconds` 查看后半段起点。两段共用停顿与尾音设置。`--zip` 只打包正式 MP3，并逐文件校验内容。

## 本机运行环境

运行 `python3 "$VS" doctor` 后按实际结果判断。脚本默认使用 macOS 的 `~/Library/Application Support/VoiceStudio/runtime/project/.venv/bin/python`，也可用 `VOICESTUDIO_PROJECT` 指向其他已安装的 VoiceStudio 项目。模型在本地 Hugging Face 缓存，包含音频分词器的完整快照才能合成。可用 `VOICESTUDIO_MODEL` 指向完整本地目录。脚本直接运行本地引擎，无需等待应用的 HTTP 服务。不同模型或预设的许可可能不同，商业用途另核实。

所有路径需要 FFmpeg、FFprobe、NumPy 和 SciPy。新稿合成还需要 VoiceStudio 的 Torch、OmniVoice 及 SoundFile。弱读使用 PocketSphinx 英语音素对齐及 Praat 的基音同步时长调整。`--asr` 依赖本地 sherpa-onnx 与 Parakeet 模型。缺少转写能力时可去掉该选项并加强试听，说明未做自动转写。

先核对 `doctor` 的 `runtime` 与 `libraries`。若缺少音频扩展，用对应的 Python 将缺失的包装入独立目录。以下命令适用于已装好 VoiceStudio 运行环境的 macOS 电脑。

```sh
P="${VOICESTUDIO_PROJECT:-$HOME/Library/Application Support/VoiceStudio/runtime/project}/.venv/bin/python"
LIBS="$("$P" -c 'import sys, platform; print(sys.implementation.cache_tag+"-"+platform.machine())')"
"$P" -m pip install --only-binary=:all: --no-deps --target "${VOICESTUDIO_LIBS:-$HOME/.cache/voicestudio-skill/$LIBS}" praat-parselmouth==0.4.7 pocketsphinx==5.1.1
python3 "$VS" doctor
```

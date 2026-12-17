# 运行环境与故障处理

先按根目录 README 安装，所有命令从技能根目录运行。不要复制其他人的 `.venv`、凭据、模型缓存或评测输出。Python 依赖是直接依赖版本约束，不是跨平台完整锁文件；pip 会解析平台适用的间接依赖。

## 依赖与目录

- 推荐 Python 3.11，FFmpeg/ffprobe 在 PATH 中。
- `requirements.txt`：faster-whisper 负责英语 ASR；Azure Speech SDK 负责获授权的云端声音评测。
- 模型缓存：`~/.cache/speaking-assessment/models`；首次联网下载 small.en。
- macOS/Linux 私有配置：`~/.config/speaking-assessment/azure.json`，通过交互 configure 写入并设为 600。Windows 使用环境变量，不声称 chmod 等同 Windows 私有 ACL。
- 输出目录含原路径、声音、逐字稿和成绩，按私人资料保存，不提交 Git。

## 验证层级

`doctor` 仅报告版本、FFmpeg 是否在 PATH、缓存是否存在、凭据是否齐全；不会测试 SDK 原生库加载、下载模型或调用 Azure。依赖存在不代表能推理，凭据存在不代表网络、地区、额度或权限可用。

先用自己录制的非学生短样本做本地测试，再在明确授权下调用 Azure。只有实际返回分段结果和有效字段，才能报告服务已返回证据。en-US 检查 AccuracyScore、FluencyScore、ProsodyScore；其他 locale 不要求 Prosody。返回字段仍需结合覆盖和原文核查，不代表教学评分完成。

## 常见故障

| 情况 | 处理 |
| --- | --- |
| Missing ffmpeg / ffprobe | 安装 FFmpeg 并检查当前终端 PATH |
| ModuleNotFoundError / 原生库载入失败 | 确认当前解释器属于 .venv，检查 Python/系统架构与依赖兼容性 |
| 模型下载失败 | 检查首次下载所需网络；已有模型缓存可供后续本地转写 |
| Invalid local Azure configuration | 在自己的终端重新 configure，或设置完整环境变量；不要上传出错配置 |
| AZURE_CREDENTIALS_MISSING | 本地成果保留，创建自己的 Speech 资源后配置，再单独运行 azure |
| Cloud upload requires explicit authorization | 取得对应用户授权后明确传入 --allow-cloud |
| 缺少 Prosody / canceled / timeout | 保留部分结果，核对 locale、服务设置和官方可用性；不补造分数 |
| no_speech_recognized / 长时间缺口 | 回查原音、音轨、音量和说话人，核对完整范围；不要输出全段成绩 |
| 输出已存在 | 选择新路径或空目录，避免重做云请求及覆盖证据 |

连续识别保留每段原始 JSON 和时间偏移。不会简单均分成全篇成绩。Azure 单独续跑不更新原有 Run Status，使用者需核对新结果并另存教学证据记录。

## 无参考稿转录

有逐句批改需要且取得 Azure 上传授权时，先提取音轨，使用无参考稿模式保存识别结果。使用仓库外的新目录或空目录。已有对应 WAV 时可以直接从第二条命令开始。

```bash
python scripts/prepare-media.py "/path/to/Speech.mp4" --out "/path/to/Speech Review"
python scripts/assess.py azure "/path/to/Speech Review/Speech Audio.wav" --out "/path/to/Speech Review/Azure Assessment.json" --allow-cloud
```

已有结果 JSON 时，从 `records` 提取带时间的原始识别文字。以下示例使用 macOS/Linux shell。Windows 可将代码保存为临时 `.py` 文件，再用虚拟环境的 Python 运行并传入相同的输出目录。

```bash
python - "/path/to/Speech Review" <<'PYTHON'
import json
from pathlib import Path
import sys

folder = Path(sys.argv[1])
result = json.loads((folder / 'Azure Assessment.json').read_text(encoding='utf-8'))
if result['reference_source'] != 'unscripted':
    raise SystemExit('Use the Azure result collected without a reference script.')

lines = []
for record in result['records']:
    text = (record['text'] or '').strip()
    if text:
        start = record['offset_seconds']
        end = start + record['duration_seconds']
        lines.append(f'[{start:.2f} - {end:.2f}] {text}')

if not lines:
    raise SystemExit('No recognized text was returned.')
with (folder / 'Azure Transcript.txt').open('x', encoding='utf-8') as transcript:
    transcript.write('\n'.join(lines) + '\n')
PYTHON
```

复核结果状态、时间覆盖和关键用词。返回部分结果时，保存有内容的片段并记录缺口。核对稿另存，仍听不清的词句标为 `...?`。取得参考文本的云端传输授权后，可以用同一音轨另外做对稿评测，把输出写入 `Azure Reference Assessment.json`。

```bash
python scripts/assess.py azure "/path/to/Speech Review/Speech Audio.wav" --out "/path/to/Speech Review/Azure Reference Assessment.json" --reference "/path/to/Script.txt" --allow-cloud
```

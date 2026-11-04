# 音频能力与服务边界

技能说明不能增加 AI 的听音能力。每次在当前环境核实可用通道：

1. 原生音频输入工具：用实际文件检查支持范围和分析覆盖。音频播放/音频输出工具不等同输入理解。
2. Azure Speech Pronunciation Assessment：提供词、音素、流利度和韵律等机器证据。须使用自己的服务资源和密钥，获得录音及参考文本传输授权；计费与地区以当前官方页面为准。
3. 本地 faster-whisper：提供英语转写和时间信息，不能独立证明发音、重音、语调或背诵完整度。
4. 教师听评：可采用教师提供的具体观察，记录来源；仅有稿件时只评文本。

## 本项目的 Azure 实现

采用 continuous recognition 处理完整选定音轨；en-US 请求 Prosody，其他 locale 不假设支持。continuous 模式不使用 EnableMiscue，漏词/插词须与核实过的原稿另行对齐。服务成功结束不代表识别覆盖了全部学生发言。

原始 Accuracy、Fluency、Prosody 与课堂教学分数分开。Prosody 涵盖重音、语调、节奏与速度，并非单独 IntonationScore。词级 Monotone 等提示可能在同一语段重复，需去重并结合证据解读。接受正常口音差异，不直接把服务低分归咎于学生。

无参考稿时的 CompletenessScore 不能证明背诵完整度；ASR 转写也不等同原稿。保存模型/SDK版本、locale、时间偏移、原始 JSON 与覆盖核查记录。

## 官方参考

- [Azure 使用说明、连续模式、语言支持与费用入口](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-pronunciation-assessment?pivots=programming-language-python)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [Whisper](https://github.com/openai/whisper)

发布整理时核对日期：2026-11-04。未来部署须重新核对服务行为和依赖兼容性。

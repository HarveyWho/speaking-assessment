# Privacy and data handling

This repository distributes workflow instructions, source code, and fictional examples. It does not include student recordings, real assessment results, credentials, model weights, or the author's private reference PDF.

- `skills/voicestudio` includes three synthetic reference voices and their fictional lines. Its local working directory can contain dry takes, transcripts, source paths and QA reports. Keep personal work outside the checkout.
- `prepare-media.py` reads the selected source, runs local FFmpeg, and writes a WAV plus a manifest. The manifest contains source paths and metadata. Preserve the original separately.
- `assess.py run` transcribes locally by default. Installing packages and downloading a missing Whisper model require network access, but the transcription step does not send the recording to Azure.
- Azure is called only with `--allow-cloud`, after the user authorizes the corresponding assessment. It sends the selected extracted audio and any supplied reference text to Microsoft's service using the user's Speech resource. This flag is an explicit operator choice, not a replacement for permission from the recording's owner/guardian where needed.
- Standing authorization belongs to its user and task. It is not included with this skill and cannot be transferred to friends or unrelated recordings.
- Each user supplies and manages their own credentials. On macOS/Linux, `configure` stores a private local file with mode 600. On Windows use environment variables. Never paste keys into chats, public issues, transcripts, screenshots, or commits.
- Keep media, paths, transcripts, raw scores, feedback, and logs outside the public repository. The ignore rules reduce accidental commits but cannot detect every form of private information. Inspect every staged file before publishing.
- No analytics or telemetry is added by these scripts. Third-party packages, model hosting, the AI host, and Azure have their own terms and data practices; review those for your environment.

For a bug report, use a minimal synthetic recording or fictional text. Do not upload a child's recording or report to a public issue. If you accidentally publish a credential, revoke/rotate it with its provider before arranging cleanup; deleting the current file does not erase history or downloaded copies.

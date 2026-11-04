# Contributing

Small, focused improvements to portability, evidence handling, teaching feedback, and documentation are welcome. Explain the problem, resulting behavior, and how you checked it.

Run `python -m unittest discover -s tests -p 'test*.py' -v` with FFmpeg installed. Offline tests must not require Azure credentials, upload audio, or download model weights. Test changes to output protection, evidence status, and cloud authorization with observable behavior.

Use synthetic or explicitly fictional examples. Keep students, real reports, private filesystem paths, account configuration, credentials, `.venv`, and model caches out of commits and issues. Keep service raw scores separate from teaching grades; do not report successful transcript generation as verified pronunciation or complete assessment.

When changing the rubric, document its version and avoid silently altering comparisons. When changing Azure behavior, link the relevant official documentation and state whether you tested a real service call or only offline behavior. Cloud tests are opt-in and use the tester's own resource and authorization.

Contributions are provided under the repository's MIT license. Dependencies and cloud services keep their own terms.

"""Local VoiceStudio runtime, saved synthetic voices and reusable dry takes."""

from pathlib import Path
import hashlib
import json
import os
import platform
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
PROJECT = Path(
    os.getenv(
        "VOICESTUDIO_PROJECT", Path.home() / "Library/Application Support/VoiceStudio/runtime/project"
    )
).expanduser()
PYTHON = PROJECT / ".venv/bin/python"
ASSETS = ROOT / "assets/voices"
VOICES = {
    "host": "Storyteller · British male",
    "casual": "Casual · British female",
    "storyteller": "Storyteller · British female",
}
CACHE = Path(
    os.getenv(
        "VOICESTUDIO_LIBS",
        Path.home()
        / ".cache/voicestudio-skill"
        / (sys.implementation.cache_tag + "-" + platform.machine()),
    )
).expanduser()
HUB = Path(
    os.getenv("HF_HUB_CACHE", Path(os.getenv("HF_HOME", Path.home() / ".cache/huggingface")) / "hub")
).expanduser()


def configure():
    if PYTHON.is_file() and Path(sys.prefix).resolve() != (PROJECT / ".venv").resolve():
        os.execv(
            str(PYTHON),
            [str(PYTHON), "-B", str(Path(__file__).with_name("voicestudio.py")), *sys.argv[1:]],
        )
    os.environ.update(
        HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false", HF_HUB_DISABLE_PROGRESS_BARS="1"
    )
    sys.path[:0] = [str(CACHE), str(PROJECT), str(PROJECT / "backend")]


def snapshot(folder, names):
    root = HUB / ("models--" + folder) / "snapshots"
    return next(
        (
            p
            for p in sorted(root.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
            if all((p / n).is_file() for n in names)
        ),
        None,
    )


def omni_path():
    if os.getenv("VOICESTUDIO_MODEL"):
        return Path(os.environ["VOICESTUDIO_MODEL"]).expanduser()
    return snapshot(
        "k2-fsa--OmniVoice",
        [
            "model.safetensors",
            "config.json",
            "tokenizer.json",
            "audio_tokenizer/config.json",
            "audio_tokenizer/model.safetensors",
        ],
    )


def parakeet_path():
    return snapshot(
        "csukuangfj--sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8",
        ["tokens.txt", "encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx"],
    )


def presets():
    from core.personalities import get_personalities

    return {p["id"]: p["instruct"] for p in get_personalities()}


def doctor():
    import shutil
    import importlib.util

    info = {
        "runtime": str(sys.executable),
        "project": str(PROJECT),
        "libraries": str(CACHE),
        "commands": {p: shutil.which(p) for p in ["ffmpeg", "ffprobe"]},
        "modules": {
            p: bool(importlib.util.find_spec(p))
            for p in [
                "torch",
                "omnivoice",
                "soundfile",
                "scipy",
                "numpy",
                "pocketsphinx",
                "parselmouth",
                "sherpa_onnx",
            ]
        },
        "OmniVoice": str(omni_path() or ""),
        "Parakeet": str(parakeet_path() or ""),
        "voices": {
            v: s
            for v, s in VOICES.items()
            if all((ASSETS / (v + ext)).is_file() for ext in [".wav", ".txt"])
        },
    }
    try:
        info["installed_presets"] = presets()
    except ImportError as exc:
        info["presets_error"] = str(exc)
    if info["modules"]["torch"]:
        import torch

        info["device"] = device(torch)
    print(json.dumps(info, indent=2, ensure_ascii=False))


def device(torch):
    if torch.backends.mps.is_available():
        return "mps"
    return "cuda" if torch.cuda.is_available() else "cpu"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def spoken(row):
    raw = row["text"].strip()
    phrase = row.get("spoken", raw).strip()

    def pieces(t):
        return re.findall(r"[\w]+(?:'[\w]+)*", t.lower().replace("’", "'"))

    if not raw or pieces(raw) != pieces(phrase):
        raise ValueError("Keep every word of text in spoken. Only punctuation and case may differ.")
    return phrase


def record(rows, cache):
    """Synthesize individual turns with one loaded engine. Edit a seed to retake only that turn."""
    import numpy as np
    import soundfile as sf

    cache.mkdir(exist_ok=True, parents=True)
    snapshot_dir = omni_path()
    if not snapshot_dir or not (snapshot_dir / "audio_tokenizer/model.safetensors").is_file():
        raise FileNotFoundError(
            "No complete local OmniVoice snapshot. Verify the model in VoiceStudio or set VOICESTUDIO_MODEL."
        )
    model = None
    refs = {}

    def engine():
        nonlocal model
        if model is None:
            import torch
            from omnivoice import OmniVoice
            from omnivoice.utils.dtype import tts_dtype_name

            dev = device(torch)
            print(f"VoiceStudio OmniVoice / {dev} / {snapshot_dir.name}", flush=True)
            model = OmniVoice.from_pretrained(
                str(snapshot_dir),
                device_map=dev,
                dtype=getattr(torch, tts_dtype_name(dev)),
                local_files_only=True,
            )
            if model.sampling_rate != 24000:
                raise ValueError("Expected a 24 kHz OmniVoice runtime")
        return model

    def take(text, seed, seconds, ref=None, instruct=None):
        key = [
            str(snapshot_dir),
            text,
            seed,
            seconds,
            instruct,
            (digest(ref[0]), ref[1]) if ref else None,
            26,
        ]
        dest = cache / (
            hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:24] + ".wav"
        )
        if dest.is_file():
            wav, rate = sf.read(dest)
            if rate == 24000 and len(wav) > 2400 and np.isfinite(wav).all() and np.max(abs(wav)) > 0.01:
                return dest
        import torch

        m = engine()
        if ref:
            if ref not in refs:
                refs[ref] = m.create_voice_clone_prompt(str(ref[0]), ref[1], preprocess_prompt=False)
            opts = {"voice_clone_prompt": refs[ref]}
        else:
            opts = {"instruct": instruct}
        torch.manual_seed(seed)
        # One cancellable call per turn. Previously cached takes remain valid on timeout.
        import signal

        def expired(*_):
            raise TimeoutError(
                "VoiceStudio timed out on one take. Keep the cache and check the model or split this turn."
            )

        previous = signal.signal(signal.SIGALRM, expired)
        signal.alarm(int(os.environ.get("VOICESTUDIO_TIMEOUT", "360")))
        try:
            a = m.generate(
                text=text,
                language="en",
                duration=seconds,
                num_step=26,
                postprocess_output=False,
                guidance_scale=2.0,
                **opts,
            )[0]
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        if isinstance(a, torch.Tensor):
            a = a.detach().float().cpu().numpy()
        a = np.asarray(a).reshape(-1)
        if len(a) < 2400 or not np.isfinite(a).all() or np.max(abs(a)) < 0.01:
            raise RuntimeError("Invalid TTS result. Check this turn and use a new seed.")
        tmp = dest.with_suffix(f".{os.getpid()}.wav")
        sf.write(tmp, a, 24000, subtype="FLOAT")
        tmp.replace(dest)
        return dest

    outputs = {}
    for i, r in enumerate(rows):
        if "audio" in r:
            continue
        voice = r["voice"]
        if voice in VOICES:
            ref = (ASSETS / (voice + ".wav"), (ASSETS / (voice + ".txt")).read_text().strip())
        elif voice.startswith("preset:") and voice[7:] in presets():
            line = "I remember that afternoon very well. We were just getting ready to leave when we heard a knock at the door."
            ref = (take(line, 9145, 9.2, instruct=presets()[voice[7:]]), line)
        else:
            raise ValueError(f"Unknown voice {voice}. Check doctor for bundled voices and preset IDs.")
        print(f"Turn {i + 1}/{len(rows)} · {voice}", flush=True)
        wav = take(spoken(r), int(r.get("seed", 4103 + i)), r.get("seconds"), ref=ref)
        outputs[i] = wav
        print(f"{wav.name}  {sf.info(wav).duration:.2f}s", flush=True)
    return outputs

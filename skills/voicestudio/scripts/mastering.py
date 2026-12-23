"""MP3 writing, final-file checks and optional offline transcription."""

from pathlib import Path
import difflib
import json
import subprocess
import zipfile
import numpy as np
from scipy.signal import resample_poly

import studio
from speech import S, samples, words


def decode(path):
    if not Path(path).is_file():
        raise FileNotFoundError(path)
    stream = subprocess.check_output(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-xerror",
            "-nostdin",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-f",
            "f32le",
            "-ac",
            "1",
            "-ar",
            str(S),
            "-",
        ]
    )
    a = np.frombuffer(stream, dtype="<f4").astype(float)
    if not len(a) or not np.isfinite(a).all() or np.max(np.abs(a)) < 0.001:
        raise ValueError(f"No usable audio in {path}")
    return a


def tempo(a, speed):
    if speed == 1:
        return a
    target = round(len(a) / speed)
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "f32le",
            "-ar",
            str(S),
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-filter:a",
            f"atempo={speed},apad=whole_len={target},atrim=end_sample={target}",
            "-f",
            "f32le",
            "pipe:1",
        ],
        input=a.astype("<f4").tobytes(),
    )
    return np.frombuffer(raw, dtype="<f4").astype(float)


def write_mp3(path, a):
    if np.max(abs(a)) > 0.88:
        a = a * (0.88 / np.max(abs(a)))
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-n",
            "-nostdin",
            "-f",
            "f32le",
            "-ar",
            str(S),
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "128k",
            "-metadata",
            "title=" + path.stem,
            str(path),
        ],
        input=a.astype("<f4").tobytes(),
        check=True,
    )
    b = decode(path)
    tag = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_name,sample_rate,channels",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    # Some libmp3lame builds retain up to 47 trailing samples at a frame boundary.
    if (
        abs(len(b) - len(a)) > samples(0.004)
        or abs(float(tag["format"]["duration"]) - len(a) / S) > 0.004
        or tag["streams"][0]["codec_name"] != "mp3"
    ):
        raise RuntimeError(
            f"Duration or format mismatch in {path}, samples {len(a)} to {len(b)}, expected {len(a) / S}s, probed {tag}"
        )
    peak = float(max(abs(b)))
    if peak >= 0.998:
        raise RuntimeError(f"Decoded peak too high in {path}")
    return b, dict(
        file=path.name,
        seconds=round(len(b) / S, 6),
        peak_dbfs=round(float(20 * np.log10(peak)), 2),
        sha256=studio.digest(path),
    )


def recognizer():
    import sherpa_onnx

    model = studio.parakeet_path()
    if not model:
        raise FileNotFoundError(
            "No local Parakeet model. Run doctor or omit --asr and listen to the final files."
        )
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        **{k: str(model / (k + ".int8.onnx")) for k in ("encoder", "decoder", "joiner")},
        tokens=str(model / "tokens.txt"),
        num_threads=4,
        model_type="nemo_transducer",
    )


def check_text(asr, a, expected):
    stream = asr.create_stream()
    stream.accept_waveform(16000, np.r_[resample_poly(a, 2, 3), np.zeros(4800)].astype("float32"))
    asr.decode_stream(stream)
    heard = stream.result.text.strip()
    reference = words(expected)
    actual = words(heard)
    changes = [
        [" ".join(reference[i:j]), " ".join(actual[k:last])]
        for op, i, j, k, last in difflib.SequenceMatcher(
            a=reference, b=actual, autojunk=False
        ).get_opcodes()
        if op != "equal"
    ]
    return dict(heard=heard, review=changes)


def bundle(path, tracks):
    with zipfile.ZipFile(path, "x") as z:
        for f in tracks:
            z.write(f, arcname=f.name)
    with zipfile.ZipFile(path) as z:
        if (
            z.testzip() is not None
            or len(z.namelist()) != len(tracks)
            or any(z.read(f.name) != f.read_bytes() for f in tracks)
        ):
            raise RuntimeError("ZIP failed verification")

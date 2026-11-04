#!/usr/bin/env python3
"""Prepare complete local audio and provenance; does not transcribe or grade."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import wave


def run(args):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr[-4000:])
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--audio-stream", type=int, default=0,
                        help="Zero-based audio stream index, not container stream index")
    args = parser.parse_args()
    source = args.source.expanduser().resolve()
    out = args.out.expanduser().resolve()
    for name in ("ffmpeg", "ffprobe"):
        if not shutil.which(name):
            parser.error(f"Missing executable: {name}")
    if not source.is_file():
        parser.error(f"Source file not found: {source}")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        parser.error("Output must be a new or empty directory; existing files are preserved")
    probe = json.loads(run(["ffprobe", "-v", "error", "-show_streams",
                            "-show_format", "-of", "json", str(source)]))
    streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]
    if not 0 <= args.audio_stream < len(streams):
        parser.error(f"Requested audio stream unavailable; found {len(streams)} audio streams")
    selected = streams[args.audio_stream]
    out.mkdir(parents=True, exist_ok=True)
    audio = out / "Speech Audio.wav"
    run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-n",
         "-i", str(source), "-map", f"0:a:{args.audio_stream}", "-vn",
         "-c:a", "pcm_s16le", "-ar", "16000", "-ac", "1", str(audio)])
    with wave.open(str(audio), "rb") as wav:
        seconds = wav.getnframes() / wav.getframerate()
        if seconds <= 0:
            raise RuntimeError("Extracted audio is empty")
        audio_format = {"sample_rate": wav.getframerate(), "channels": wav.getnchannels(),
                        "sample_width_bytes": wav.getsampwidth(), "duration_seconds": seconds}
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    manifest = {
        "status": "media_prepared_only",
        "source": str(source), "source_sha256": digest.hexdigest(),
        "container_duration_seconds": probe.get("format", {}).get("duration"),
        "audio_stream_count": len(streams), "selected_audio_stream": args.audio_stream,
        "source_stream_metadata": selected,
        "audio": str(audio), "audio_format": audio_format,
        "audio_timeline_origin": "start of selected audio stream; verify original video offset before citing timestamps",
        "processing": "Full selected stream; mono 16 kHz PCM; no denoising, silence removal, or speed change",
        "warnings": ["Mono downmix may combine speakers or cancel opposite-phase channels; verify original if quality is poor"],
        "analysis_coverage": [], "transcription": None, "scores": None,
    }
    manifest_path = out / "Media Manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": manifest["status"], "manifest": str(manifest_path),
                      "audio_duration_seconds": seconds}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, wave.Error) as exc:
        print(f"Media preparation failed: {exc}", file=sys.stderr)
        sys.exit(1)

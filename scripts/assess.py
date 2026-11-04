#!/usr/bin/env python3
"""Local Whisper transcription and Azure pronunciation evidence pipeline."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import importlib.metadata
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import wave

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path.home() / '.cache/speaking-assessment/models'
CONFIG = Path.home() / '.config/speaking-assessment/azure.json'


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def credentials():
    key = os.getenv('AZURE_SPEECH_KEY') or os.getenv('SPEECH_KEY')
    region = os.getenv('AZURE_SPEECH_REGION') or os.getenv('SPEECH_REGION')
    if key and region:
        return key, region
    try:
        config = json.loads(CONFIG.read_text(encoding='utf-8')) if CONFIG.exists() else {}
        if not isinstance(config, dict):
            raise ValueError
    except (OSError, ValueError):
        raise RuntimeError('Invalid local Azure configuration; run configure again or use environment variables.') from None
    key = key or config.get('key')
    region = region or config.get('region')
    return key, region


def configure():
    import getpass
    if not sys.stdin.isatty():
        raise RuntimeError('Run configure interactively in your own terminal; do not paste secrets in chat.')
    region = input('Azure Speech resource region (for example eastasia): ').strip()
    if not re.fullmatch(r'[a-z0-9-]+', region):
        raise RuntimeError('Invalid region identifier')
    key = getpass.getpass('Azure Speech key (hidden): ').strip()
    if not key:
        raise RuntimeError('Empty key')
    CONFIG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == 'nt':
        raise RuntimeError('On Windows, set Azure credentials with environment variables; configure writes a POSIX-only private file.')
    fd = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump({'region': region, 'key': key}, stream)
    print('Credentials stored locally with owner-only permissions. Live service test still required.')


def doctor():
    result = {'python': sys.version.split()[0], 'checked_at': datetime.now(timezone.utc).isoformat()}
    for package in ['faster-whisper', 'azure-cognitiveservices-speech', 'ctranslate2']:
        try:
            result[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            result[package] = 'missing'
    import shutil
    result['ffmpeg'] = bool(shutil.which('ffmpeg'))
    result['ffprobe'] = bool(shutil.which('ffprobe'))
    key, region = credentials()
    result['azure_credentials_present'] = bool(key and region)
    result['azure_live_access'] = 'not tested by doctor'
    result['model_cache_present'] = CACHE.exists() and any(CACHE.rglob('model.bin'))
    print(json.dumps(result, indent=2))


def transcribe(audio, output, model='small.en'):
    from faster_whisper import WhisperModel
    engine = WhisperModel(model, device='cpu', compute_type='int8', download_root=str(CACHE),
                          cpu_threads=4)
    segments, info = engine.transcribe(str(audio), language='en', beam_size=5,
                                      word_timestamps=True, vad_filter=False,
                                      condition_on_previous_text=False)
    rows = [asdict(segment) for segment in segments]
    result = {'backend': 'faster-whisper', 'version': importlib.metadata.version('faster-whisper'),
              'model': model, 'device': 'cpu', 'compute_type': 'int8',
              'language': info.language, 'audio_duration_seconds': info.duration,
              'status': 'transcribed' if rows else 'no_speech_recognized',
              'scope': 'Full audio submitted; ASR timestamps and wording need verification',
              'segments': rows, 'pronunciation_scores': None}
    write_json(output, result)
    return result


def validate_scores(records, require_prosody=True):
    """Validate actual top hypotheses; never infer a missing score from another."""
    required = ['AccuracyScore', 'FluencyScore']
    if require_prosody:
        required.append('ProsodyScore')
    summaries, errors = [], []
    for index, record in enumerate(records):
        raw = record.get('raw') or {}
        best = raw.get('NBest') or []
        if not best:
            if record.get('text'):
                errors.append(f'Record {index}: text returned without assessment hypothesis')
            continue
        assessment = best[0].get('PronunciationAssessment') or {}
        missing = [field for field in required if not (
            isinstance(assessment.get(field), (int, float))
            and not isinstance(assessment.get(field), bool)
            and math.isfinite(assessment[field]) and 0 <= assessment[field] <= 100)]
        if missing:
            errors.append(f'Record {index}: missing or invalid ' + ', '.join(missing))
        summaries.append({'offset_seconds': record['offset_seconds'],
                          'duration_seconds': record['duration_seconds'],
                          'scores': assessment, 'word_count': len(best[0].get('Words', []))})
    if not summaries:
        errors.append('No pronunciation assessment result returned')
    return summaries, errors


def azure_assess(audio, output, reference=None, locale='en-US', allow_cloud=False):
    if not allow_cloud:
        raise RuntimeError('Cloud upload requires explicit authorization and --allow-cloud.')
    if Path(output).exists():
        raise RuntimeError('Azure output already exists; choose a new path before making a cloud request.')
    key, region = credentials()
    if not key or not region:
        raise RuntimeError('AZURE_CREDENTIALS_MISSING: create a Speech resource, then run configure locally.')
    import azure.cognitiveservices.speech as sdk
    with wave.open(str(audio), 'rb') as wav:
        duration = wav.getnframes() / wav.getframerate()
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
            raise RuntimeError('Expected mono 16 kHz 16-bit PCM WAV; run media preparation first.')
    config = sdk.SpeechConfig(subscription=key, region=region)
    config.speech_recognition_language = locale
    config.output_format = sdk.OutputFormat.Detailed
    config.request_word_level_timestamps()
    recognizer = sdk.SpeechRecognizer(speech_config=config, audio_config=sdk.audio.AudioConfig(filename=str(audio)))
    reference_text = Path(reference).expanduser().read_text(encoding='utf-8') if reference else ''
    pa = sdk.PronunciationAssessmentConfig(reference_text=reference_text,
         grading_system=sdk.PronunciationAssessmentGradingSystem.HundredMark,
         granularity=sdk.PronunciationAssessmentGranularity.Phoneme, enable_miscue=False)
    if locale == 'en-US':
        pa.enable_prosody_assessment()
    pa.apply_to(recognizer)
    records, errors = [], []
    done = threading.Event()
    session_finished = threading.Event()

    def recognized(evt):
        try:
            raw = evt.result.properties.get(sdk.PropertyId.SpeechServiceResponse_JsonResult)
            records.append({'reason': str(evt.result.reason), 'text': evt.result.text,
                            'offset_seconds': evt.result.offset / 10_000_000,
                            'duration_seconds': evt.result.duration / 10_000_000,
                            'raw': json.loads(raw) if raw else None})
        except Exception:
            errors.append('Result parsing failed')

    def canceled(evt):
        details = evt.result.cancellation_details
        if details.reason == sdk.CancellationReason.Error:
            # Do not log SDK error details, URLs or request configuration containing secrets.
            errors.append('Azure service canceled: ' + str(details.error_code))
        done.set()

    def stopped(evt):
        session_finished.set()
        done.set()

    recognizer.recognized.connect(recognized)
    recognizer.canceled.connect(canceled)
    recognizer.session_stopped.connect(stopped)
    try:
        recognizer.start_continuous_recognition_async().get()
        if not done.wait(timeout=max(120, duration * 3 + 60)):
            errors.append('Recognition timeout; coverage may be incomplete')
    finally:
        recognizer.stop_continuous_recognition_async().get()
    summaries, score_errors = validate_scores(records, require_prosody=locale == 'en-US')
    errors.extend(score_errors)
    if not session_finished.is_set():
        errors.append('Recognition session did not finish; coverage may be incomplete')
    result = {'backend': 'Azure Speech Pronunciation Assessment', 'sdk_version': sdk.__version__,
              'locale': locale, 'mode': 'continuous', 'audio_duration_seconds': duration,
              'reference_source': str(reference) if reference else 'unscripted',
              'prosody_requested': locale == 'en-US', 'session_finished': session_finished.is_set(),
              'status': 'failed_or_partial' if errors else 'service_results_received',
              'errors': errors, 'segment_scores': summaries, 'records': records,
              'coverage_note': 'Review recognized intervals against the full transcript; session end alone does not establish full speech coverage.',
              'teaching_scores': None}
    write_json(output, result)
    if errors:
        raise RuntimeError('; '.join(errors))
    return result


def pipeline(args):
    out = args.out.expanduser().resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise RuntimeError('Use a new or empty output directory')
    subprocess.run([sys.executable, str(ROOT / 'scripts/prepare-media.py'), str(args.source),
                    '--out', str(out), '--audio-stream', str(args.audio_stream)], check=True)
    audio = out / 'Speech Audio.wav'
    print('Running local Whisper...', flush=True)
    transcript = transcribe(audio, out / 'Transcript.json', args.model)
    (out / 'Transcript.txt').write_text('\n'.join(
        f"[{s['start']:.2f}–{s['end']:.2f}] {s['text'].strip()}" for s in transcript['segments']), encoding='utf-8')
    status = {'transcription': transcript['status'], 'azure': 'pending' if args.allow_cloud else 'not requested',
              'teaching_scores': 'Requires evidence review using the skill rubric'}
    if args.allow_cloud:
        print('Running Azure pronunciation assessment...', flush=True)
        try:
            azure_assess(audio, out / 'Azure Assessment.json', args.reference, args.locale, allow_cloud=True)
            status['azure'] = 'service_results_received'
        except RuntimeError as exc:
            status['azure'] = str(exc)
    status['status'] = ('evidence_ready_for_review' if status['azure'] == 'service_results_received'
                        and transcript['status'] == 'transcribed' else 'partial_evidence')
    write_json(out / 'Run Status.json', status)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0 if (not args.allow_cloud and transcript['status'] == 'transcribed') or status['status'] == 'evidence_ready_for_review' else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('doctor')
    sub.add_parser('configure')
    run = sub.add_parser('run')
    run.add_argument('source', type=Path)
    run.add_argument('--out', required=True, type=Path)
    run.add_argument('--model', default='small.en')
    run.add_argument('--audio-stream', type=int, default=0)
    run.add_argument('--reference', type=Path)
    run.add_argument('--locale', default='en-US', help='Azure locale; local ASR remains English')
    cloud = run.add_mutually_exclusive_group()
    cloud.add_argument('--local-only', action='store_true', help='Local transcription only (the default)')
    cloud.add_argument('--allow-cloud', action='store_true', help='Authorize sending extracted audio and reference text to Azure')
    az = sub.add_parser('azure')
    az.add_argument('audio', type=Path)
    az.add_argument('--out', required=True, type=Path)
    az.add_argument('--reference', type=Path)
    az.add_argument('--locale', default='en-US')
    az.add_argument('--allow-cloud', action='store_true', help='Authorize sending audio and reference text to Azure')
    args = parser.parse_args()
    if args.command == 'doctor':
        doctor()
    elif args.command == 'configure':
        configure()
    elif args.command == 'run':
        return pipeline(args)
    else:
        azure_assess(args.audio.expanduser(), args.out.expanduser(), args.reference, args.locale, args.allow_cloud)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (RuntimeError, OSError, ValueError, ImportError, wave.Error, subprocess.CalledProcessError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)

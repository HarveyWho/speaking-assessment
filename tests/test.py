"""Offline behavioral tests; all text/audio/scores are synthetic test fixtures."""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import wave

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('assessment', ROOT / 'scripts/assess.py')
assessment = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assessment)


def score_record(**scores):
    return {'offset_seconds': 0.0, 'duration_seconds': 1.0, 'text': 'Synthetic test.',
            'raw': {'NBest': [{'PronunciationAssessment': scores, 'Words': []}]}}


class EvidenceTests(unittest.TestCase):
    def test_cloud_requires_authorization_before_credentials_or_io(self):
        with mock.patch.object(assessment, 'credentials') as credentials:
            with self.assertRaisesRegex(RuntimeError, 'authorization'):
                assessment.azure_assess('unused.wav', 'unused.json')
            credentials.assert_not_called()

    def test_missing_credentials_fail_before_sdk_or_upload(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(assessment, 'credentials', return_value=(None, None)):
                with self.assertRaisesRegex(RuntimeError, 'AZURE_CREDENTIALS_MISSING'):
                    assessment.azure_assess('unused.wav', Path(directory) / 'new.json', allow_cloud=True)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_existing_cloud_output_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'existing.json'
            output.write_text('preserve this evidence', encoding='utf-8')
            with mock.patch.object(assessment, 'credentials') as credentials:
                with self.assertRaisesRegex(RuntimeError, 'already exists'):
                    assessment.azure_assess('unused.wav', output, allow_cloud=True)
                credentials.assert_not_called()
            self.assertEqual(output.read_text(), 'preserve this evidence')

    def test_json_evidence_never_overwrites_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'evidence.json'
            assessment.write_json(output, {'original': True})
            with self.assertRaises(FileExistsError):
                assessment.write_json(output, {'replacement': True})
            self.assertEqual(json.loads(output.read_text()), {'original': True})

    def test_valid_scores_are_preserved_without_teaching_grade(self):
        summary, errors = assessment.validate_scores([
            score_record(AccuracyScore=75, FluencyScore=80, ProsodyScore=70)])
        self.assertEqual(errors, [])
        self.assertEqual(summary[0]['scores']['AccuracyScore'], 75)
        self.assertNotIn('teaching_scores', summary[0])

    def test_missing_prosody_is_not_invented(self):
        record = score_record(AccuracyScore=75, FluencyScore=80)
        _, errors = assessment.validate_scores([record])
        self.assertTrue(any('ProsodyScore' in error for error in errors))
        _, optional_errors = assessment.validate_scores([record], require_prosody=False)
        self.assertEqual(optional_errors, [])

    def test_invalid_service_numbers_are_rejected(self):
        for invalid in (True, float('nan'), float('inf'), -1, 101, '80', None):
            with self.subTest(value=invalid):
                _, errors = assessment.validate_scores([
                    score_record(AccuracyScore=invalid, FluencyScore=80, ProsodyScore=70)])
                self.assertTrue(any('AccuracyScore' in error for error in errors))

    def test_no_service_results_cannot_be_success(self):
        _, errors = assessment.validate_scores([])
        self.assertTrue(errors)

    def test_malformed_config_gives_safe_error(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'azure.json'
            config.write_text('malformed synthetic configuration', encoding='utf-8')
            with mock.patch.object(assessment, 'CONFIG', config), mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaisesRegex(RuntimeError, 'Invalid local Azure configuration'):
                    assessment.credentials()

    def test_environment_credentials_can_override_malformed_file(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'azure.json'
            config.write_text('malformed synthetic configuration', encoding='utf-8')
            with mock.patch.object(assessment, 'CONFIG', config), mock.patch.dict(
                    os.environ, {'AZURE_SPEECH_KEY': 'synthetic-fixture', 'AZURE_SPEECH_REGION': 'eastasia'}, clear=True):
                self.assertEqual(assessment.credentials(), ('synthetic-fixture', 'eastasia'))

    def test_cli_refuses_unauthorized_cloud_request(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/assess.py'), 'azure',
                                 'unused.wav', '--out', 'unused.json'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('authorization', result.stderr)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg is required for media tests')
class MediaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.source = self.folder / 'Synthetic Source.wav'
        with wave.open(str(self.source), 'wb') as wav:
            wav.setnchannels(2)
            wav.setsampwidth(2)
            wav.setframerate(22050)
            wav.writeframes(b'\0' * 22050 * 4)
        self.digest = hashlib.sha256(self.source.read_bytes()).hexdigest()

    def prepare(self, output, *extra):
        return subprocess.run([sys.executable, str(ROOT / 'scripts/prepare-media.py'),
                               str(self.source), '--out', str(output), *extra], capture_output=True, text=True)

    def test_extracts_complete_pcm_and_preserves_source_hash(self):
        output = self.folder / 'Review'
        result = self.prepare(output)
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((output / 'Media Manifest.json').read_text())
        self.assertEqual(manifest['source_sha256'], self.digest)
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), self.digest)
        self.assertEqual(manifest['status'], 'media_prepared_only')
        with wave.open(str(output / 'Speech Audio.wav'), 'rb') as wav:
            self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, 16000))
            self.assertAlmostEqual(wav.getnframes() / wav.getframerate(), 1.0, places=2)

    def test_nonempty_output_directory_is_preserved(self):
        output = self.folder / 'Existing Review'
        output.mkdir()
        sentinel = output / 'Do not overwrite.txt'
        sentinel.write_text('original', encoding='utf-8')
        result = self.prepare(output)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(sentinel.read_text(), 'original')
        self.assertEqual(len(list(output.iterdir())), 1)

    def test_unavailable_audio_stream_fails_without_output(self):
        output = self.folder / 'Review'
        result = self.prepare(output, '--audio-stream', '99')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(output.exists())

    def run_local_pipeline(self, transcript):
        args = argparse.Namespace(source=self.source, out=self.folder / 'Local Review',
                                  audio_stream=0, model='small.en', local_only=True,
                                  allow_cloud=False, reference=None, locale='en-US')
        with mock.patch.object(assessment, 'transcribe', return_value=transcript), \
             mock.patch.object(assessment, 'azure_assess') as cloud, \
             contextlib.redirect_stdout(io.StringIO()):
            code = assessment.pipeline(args)
            cloud.assert_not_called()
        return code, json.loads((args.out / 'Run Status.json').read_text())

    def test_no_speech_is_partial_and_fails(self):
        code, status = self.run_local_pipeline({'status': 'no_speech_recognized', 'segments': []})
        self.assertEqual(code, 2)
        self.assertEqual(status['status'], 'partial_evidence')
        self.assertEqual(status['azure'], 'not requested')

    def test_local_transcription_is_not_a_complete_assessment(self):
        code, status = self.run_local_pipeline({'status': 'transcribed', 'segments': [
            {'start': 0.0, 'end': 1.0, 'text': 'Synthetic test.'}]})
        self.assertEqual(code, 0)
        self.assertEqual(status['status'], 'partial_evidence')
        self.assertEqual(status['azure'], 'not requested')
        self.assertIsInstance(status['teaching_scores'], str)


if __name__ == '__main__':
    unittest.main()

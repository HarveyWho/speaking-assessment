"""Offline package checks using only the three bundled synthetic references."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "voicestudio"
SCRIPTS = SKILL / "scripts"
SPEC = importlib.util.spec_from_file_location("local_voice_studio", SCRIPTS / "studio.py")
studio = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(studio)


class VoiceStudioTests(unittest.TestCase):
    def test_doctor_without_installed_model(self):
        with tempfile.TemporaryDirectory() as temp:
            env = dict(os.environ, VOICESTUDIO_PROJECT=temp, VOICESTUDIO_LIBS=temp, HF_HUB_CACHE=temp)
            env.pop("VOICESTUDIO_MODEL", None)
            output = subprocess.check_output(
                [sys.executable, "-B", str(SCRIPTS / "voicestudio.py"), "doctor"],
                cwd=temp, env=env, text=True, timeout=30,
            )
        status = json.loads(output)
        self.assertFalse(status["OmniVoice"])
        self.assertEqual(set(status["voices"]), {"host", "casual", "storyteller"})

    def test_reference_wavs_and_example(self):
        plan = json.loads((SKILL / "examples/train.json").read_text(encoding="utf-8"))
        for turn in plan["turns"]:
            self.assertIn(turn["voice"], studio.VOICES)
            self.assertEqual(studio.spoken(turn), turn["text"])
        for voice in studio.VOICES:
            audio = SKILL / "assets" / "voices" / (voice + ".wav")
            self.assertTrue(audio.with_suffix(".txt").read_text(encoding="utf-8").strip())
            meta = subprocess.check_output(
                ["ffprobe", "-v", "error", "-of", "json", "-show_entries",
                 "stream=sample_rate,channels:format=duration", str(audio)], text=True
            )
            data = json.loads(meta)
            self.assertEqual(data["streams"][0]["sample_rate"], "24000")
            self.assertEqual(data["streams"][0]["channels"], 1)
            self.assertGreater(float(data["format"]["duration"]), 1)

    def test_emphasis_must_keep_the_words(self):
        row = {"text": "Only two minutes?", "spoken": "Only TWO minutes!"}
        self.assertEqual(studio.spoken(row), row["spoken"])
        with self.assertRaises(ValueError):
            studio.spoken(dict(row, spoken="Only ten minutes?"))

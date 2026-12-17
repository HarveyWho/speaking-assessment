"""Check rendering, annotation validation, and source/output preservation."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from annotate_pages import render_plan


class AnnotationTests(unittest.TestCase):
    def test_exif_display_direction_defines_coordinates(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            image = Image.new('RGB', (400, 200), 'white')
            orientation = image.getexif()
            orientation[274] = 6
            source = root / 'Rotated Photo.jpg'
            image.save(source, exif=orientation)
            original = source.read_bytes()
            plan = {'pages': [{'image': source.name, 'marks': [
                {'type': 'tick', 'x': 100, 'y': 350},
            ]}]}
            plan_path = root / 'Annotation Plan.json'
            plan_path.write_text(json.dumps(plan))
            result = render_plan(plan_path, root / 'Marked.pdf')
            self.assertEqual(result['pages'], 1)
            self.assertEqual(source.read_bytes(), original)

    def test_render_and_failed_retry_preserve_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'Page 1.png'
            Image.new('RGB', (400, 600), 'white').save(source)
            original = source.read_bytes()
            plan_path = root / 'Annotation Plan.json'
            output = root / 'Marked.pdf'
            marks = [
                {'type': 'tick', 'x': 360, 'y': 120},
                {'type': 'cross', 'x': 360, 'y': 220},
                {'type': 'circle', 'x': 120, 'y': 220, 'width': 54, 'height': 58},
                {'type': 'line', 'x': 90, 'y': 260, 'x2': 150, 'y2': 260},
                {'type': 'text', 'x': 165, 'y': 219, 'text': 'Mixed number', 'font_size': 18},
                {'type': 'math', 'x': 180, 'y': 300, 'font_size': 18,
                 'parts': [['frac', 13, 12], ' = ', ['mixed', 1, 1, 12]]},
            ]
            page = {'image': source.name, 'marks': marks}
            plan_path.write_text(json.dumps({'pages': [page]}))
            result = render_plan(plan_path, output)
            self.assertEqual(result['pages'], 1)
            saved = output.read_bytes()
            self.assertTrue(saved.startswith(b'%PDF-'))
            self.assertEqual(source.read_bytes(), original)

            invalid_marks = [
                {'type': 'unknown', 'x': 100, 'y': 100},
                {'type': 'circle', 'x': -1, 'y': 100},
                {'type': 'math', 'x': 100, 'y': 100, 'parts': [['frac', 1, 0]]},
                {'type': 'text', 'x': 100, 'y': 100, 'text': 'Two\nlines'},
                {'type': 'line', 'x': 100, 'y': 100, 'x2': float('nan'), 'y2': 100},
            ]
            for mark in invalid_marks:
                with self.subTest(kind=mark['type']):
                    bad_page = {'image': source.name, 'marks': [mark]}
                    plan_path.write_text(json.dumps({'pages': [page, bad_page]}))
                    with self.assertRaises(ValueError):
                        render_plan(plan_path, output)
                    self.assertEqual(output.read_bytes(), saved)
                    self.assertEqual(source.read_bytes(), original)

            plan_path.write_text(json.dumps({'pages': [page]}))
            with self.assertRaises(ValueError):
                render_plan(plan_path, source)
            self.assertEqual(source.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()

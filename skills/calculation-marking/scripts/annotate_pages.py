#!/usr/bin/env python3
"""Overlay a reviewed red-pen annotation plan on worksheet images."""

import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


RED = HexColor('#E32636')
SYSTEM_SONGTI = Path('/System/Library/Fonts/Supplemental/Songti.ttc')


def check_box(box, width, height):
    left, top, right, bottom = box
    if not all(math.isfinite(value) for value in box):
        raise ValueError('Annotation coordinates must be finite numbers')
    if not (0 <= left <= right <= width and 0 <= top <= bottom <= height):
        raise ValueError(f'Annotation exceeds image bounds {width} x {height}: {box}')


def positive_number(value):
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise ValueError('Sizes must be finite positive numbers')
    return value


def math_text(text):
    return text.replace('\N{MINUS SIGN}', '-')


def fraction_width(numerator, denominator, size):
    return max(pdfmetrics.stringWidth(str(value), 'Helvetica', size)
               for value in (numerator, denominator)) + 8


def part_width(part, size):
    if isinstance(part, str):
        return pdfmetrics.stringWidth(math_text(part), 'Helvetica', size)
    if not isinstance(part, list) or not part:
        raise ValueError('Math parts must be strings, frac arrays, or mixed arrays')
    kind = part[0]
    if kind not in ('frac', 'mixed'):
        raise ValueError(f'Unknown math part: {kind}')
    required_length = 3 if kind == 'frac' else 4
    if len(part) != required_length or any(type(value) is not int for value in part[1:]):
        raise ValueError(f'Invalid integer components in math part: {part}')
    if part[-1] <= 0:
        raise ValueError('Fraction denominators must be positive integers')
    width = fraction_width(part[-2], part[-1], size)
    if kind == 'mixed':
        width += pdfmetrics.stringWidth(str(part[1]), 'Helvetica', size + 2) + 7
    return width


def draw_fraction(pdf, x, y, numerator, denominator, size, height):
    width = fraction_width(numerator, denominator, size)
    pdf.setFont('Helvetica', size)
    pdf.drawCentredString(x + width / 2, height - y + 6, str(numerator))
    pdf.drawCentredString(x + width / 2, height - y - size - 2, str(denominator))
    pdf.setLineWidth(1.7)
    pdf.line(x, height - y + 1, x + width, height - y + 1)


def draw_math(pdf, mark, width, height, default_size):
    x, y = float(mark['x']), float(mark['y'])
    size = positive_number(mark.get('font_size', default_size))
    parts = mark['parts']
    if not isinstance(parts, list) or not parts:
        raise ValueError('A math annotation needs a nonempty parts array')
    widths = [part_width(part, size) for part in parts]
    check_box((x, y - size - 6, x + sum(widths), y + size + 2), width, height)
    for part, advance in zip(parts, widths):
        if isinstance(part, str):
            pdf.setFont('Helvetica', size)
            pdf.drawString(x, height - y - size * 0.3, math_text(part))
        elif part[0] == 'frac':
            draw_fraction(pdf, x, y, part[1], part[2], size, height)
        else:
            pdf.setFont('Helvetica', size + 2)
            pdf.drawString(x, height - y - size * 0.3, str(part[1]))
            offset = pdfmetrics.stringWidth(str(part[1]), 'Helvetica', size + 2) + 7
            draw_fraction(pdf, x + offset, y, part[2], part[3], size, height)
        x += advance


def draw_mark(pdf, mark, width, height, default_size, note_font):
    kind = mark['type']
    x, y = float(mark['x']), float(mark['y'])
    pdf.setFillColor(RED)
    pdf.setStrokeColor(RED)
    pdf.setLineCap(1)
    pdf.setLineJoin(1)
    pdf.setLineWidth(3)

    if kind == 'text':
        text = mark['text']
        if not isinstance(text, str) or '\n' in text or '\r' in text:
            raise ValueError('Each text annotation must be a single line')
        size = positive_number(mark.get('font_size', default_size))
        text_width = pdfmetrics.stringWidth(text, note_font, size)
        check_box((x, y - size, x + text_width, y + size * 0.25), width, height)
        pdf.setFont(note_font, size)
        pdf.drawString(x, height - y, text)
    elif kind == 'math':
        draw_math(pdf, mark, width, height, default_size)
    elif kind == 'circle':
        circle_width = positive_number(mark.get('width', 60))
        circle_height = positive_number(mark.get('height', 60))
        left, right = x - circle_width / 2, x + circle_width / 2
        top, bottom = y - circle_height / 2, y + circle_height / 2
        check_box((left, top, right, bottom), width, height)
        pdf.ellipse(left, height - bottom, right, height - top, stroke=1, fill=0)
    elif kind == 'line':
        x2, y2 = float(mark['x2']), float(mark['y2'])
        if not all(math.isfinite(value) for value in (x, y, x2, y2)):
            raise ValueError('Line coordinates must be finite numbers')
        check_box((min(x, x2), min(y, y2), max(x, x2), max(y, y2)), width, height)
        pdf.line(x, height - y, x2, height - y2)
    elif kind == 'tick':
        size = positive_number(mark.get('size', 22))
        check_box((x - size * 0.8, y - size * 1.05,
                   x + size * 1.1, y + size * 0.6), width, height)
        pdf.setLineWidth(5)
        path = pdf.beginPath()
        path.moveTo(x - size * 0.8, height - y)
        path.lineTo(x - size * 0.2, height - y - size * 0.6)
        path.lineTo(x + size * 1.1, height - y + size * 1.05)
        pdf.drawPath(path)
    elif kind == 'cross':
        size = positive_number(mark.get('size', 22)) * 0.6
        check_box((x - size, y - size, x + size, y + size), width, height)
        pdf.setLineWidth(4.5)
        pdf.line(x - size, height - y + size, x + size, height - y - size)
        pdf.line(x - size, height - y - size, x + size, height - y + size)
    else:
        raise ValueError(f'Unknown annotation type: {kind}')


def register_note_font(pages, font_path, font_index):
    if font_path is None and SYSTEM_SONGTI.is_file():
        font_path, font_index = SYSTEM_SONGTI, 6
    if font_path is not None:
        pdfmetrics.registerFont(TTFont('AnnotationSongti', str(font_path),
                                       subfontIndex=font_index or 0))
        return 'AnnotationSongti'
    notes = [mark.get('text', '') for page in pages for mark in page.get('marks', [])]
    if any(ord(character) > 255 for note in notes for character in note):
        raise ValueError('These notes require a font with the necessary glyphs. Specify --font and, for TTC files, --font-index if needed.')
    return 'Helvetica'


def render_plan(plan_path, output_path, font_path=None, font_index=None):
    plan_path, output_path = Path(plan_path).resolve(), Path(output_path).resolve()
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    pages = plan['pages']
    if not isinstance(pages, list) or not pages:
        raise ValueError('The annotation plan must contain at least one page')
    sources = [(plan_path.parent / page['image']).resolve() for page in pages]
    if output_path in [plan_path, *sources]:
        raise ValueError('Choose an output path separate from the plan and source images')
    note_font = register_note_font(pages, font_path, font_index)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Replace the destination only after every page has rendered successfully.
    with TemporaryDirectory(prefix='.calculation-marking-', dir=output_path.parent) as folder:
        temporary_pdf = Path(folder) / 'marked.pdf'
        pdf = canvas.Canvas(str(temporary_pdf), pagesize=A4, pageCompression=1)
        pdf.setTitle(plan.get('title', 'Calculation Practice Marked'))
        pdf.setAuthor('')
        for page, source in zip(pages, sources):
            with Image.open(source) as original:
                image = ImageOps.exif_transpose(original)
                width, height = image.size
                scale = min(A4[0] / width, A4[1] / height)
                left = (A4[0] - width * scale) / 2
                bottom = (A4[1] - height * scale) / 2
                pdf.saveState()
                pdf.translate(left, bottom)
                pdf.scale(scale, scale)
                pdf.drawImage(ImageReader(image), 0, 0, width=width, height=height, mask='auto')
                for mark in page.get('marks', []):
                    draw_mark(pdf, mark, width, height, 13 / scale, note_font)
                pdf.restoreState()
                pdf.showPage()
        pdf.save()
        temporary_pdf.replace(output_path)
    return {'pdf': str(output_path), 'pages': len(pages)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--font', type=Path)
    parser.add_argument('--font-index', type=int)
    args = parser.parse_args()
    try:
        result = render_plan(args.plan, args.output, args.font, args.font_index)
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()

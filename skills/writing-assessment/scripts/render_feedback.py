#!/usr/bin/env python3
"""Render reviewed feedback data, keeping source text and corrections distinct."""
import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle

RED = HexColor('#CB2229')
BLACK = HexColor('#202020')
GRAY = HexColor('#555555')
W, H = 595.276, 841.89
LEFT, RIGHT, BOTTOM = 45, 550.276, 48
SYSTEM_FONTS = Path('/System/Library/Fonts/Supplemental')
SYSTEM_SONGTI = SYSTEM_FONTS / 'Songti.ttc'


def register_fonts(data):
    fonts = data.get('fonts', {})
    english_fonts = []
    for key, name, filename, fallback in (
        ('english', 'EN', 'Arial.ttf', 'Helvetica'),
        ('english_bold', 'ENB', 'Arial Bold.ttf', 'Helvetica-Bold'),
    ):
        system_font = SYSTEM_FONTS / filename
        font = fonts.get(key) or (system_font if system_font.is_file() else None)
        if font:
            pdfmetrics.registerFont(TTFont(name, str(Path(font).expanduser())))
        english_fonts.append(name if font else fallback)

    configured_font = fonts.get('chinese')
    chinese = Path(configured_font).expanduser() if configured_font else SYSTEM_SONGTI
    if not configured_font and not chinese.is_file():
        try:
            json.dumps(data['pages'], ensure_ascii=False).encode('cp1252')
        except UnicodeEncodeError as error:
            raise ValueError('This feedback needs a font with the required glyphs. Set fonts.chinese.') from error
        return (*english_fonts, *english_fonts)

    regular_index = 6 if chinese == SYSTEM_SONGTI else 0
    bold_index = 1 if chinese == SYSTEM_SONGTI else regular_index
    pdfmetrics.registerFont(TTFont('CN', str(chinese), subfontIndex=fonts.get('chinese_index', regular_index)))
    pdfmetrics.registerFont(TTFont('CNB', str(chinese), subfontIndex=fonts.get('chinese_bold_index', bold_index)))
    return (*english_fonts, 'CN', 'CNB')


def render(data, target):
    english, english_bold, body, body_bold = register_fonts(data)
    Path(target).parent.mkdir(parents=True,exist_ok=True)
    c=canvas.Canvas(str(target),pagesize=(W,H))
    c.setTitle(data['title']); c.setAuthor('Writing Assessment')
    layout=[]
    def para(text,x,y,width=RIGHT-LEFT,size=10.5,color=BLACK,leading=None):
        style=ParagraphStyle('body',fontName=body_bold if size>=11 else body,fontSize=size,leading=leading or size*1.5,textColor=color,wordWrap='CJK')
        p=Paragraph(text,style); pw,ph=p.wrap(width,H)
        if y-ph<BOTTOM: raise ValueError(f'Page overflow: {text[:60]} at {y-ph}')
        p.drawOn(c,x,y-ph)
        layout.append({'page':page_no,'type':'paragraph','x':x,'top':y,'bottom':y-ph,'right':x+pw})
        return y-ph
    for page_no,page in enumerate(data['pages'],1):
        y=H-60
        y=para(escape(page['title']),LEFT,y,size=18,leading=23)
        y-=18
        c.setStrokeColor(HexColor('#CCCCCC'));c.line(LEFT,y+6,RIGHT,y+6)
        for b in page['blocks']:
            kind=b['type']
            if kind=='heading':
                y=para(escape(b['text']),LEFT,y-5,size=12.5,leading=18)-10
            elif kind=='text':
                y=para(b['text'],LEFT,y,width=b.get('width',RIGHT-LEFT),size=b.get('size',10.5),color=RED if b.get('red') else BLACK)-b.get('after',9)
            elif kind=='space':y-=b.get('height',8)
            elif kind=='correction':
                if b.get('label'):y=para(escape(b['label']),LEFT,y,size=10,color=GRAY)-5
                for runs in b['lines']:
                    fs=b.get('font_size',12.5); rfs=b.get('replacement_size',11.5)
                    baseline=y-21
                    x=LEFT
                    for run in runs:
                        if isinstance(run,str):run={'text':run}
                        original=run['text']; rep=run.get('replacement')
                        ow=pdfmetrics.stringWidth(original,english,fs)
                        rw=pdfmetrics.stringWidth(rep or '',english,rfs)
                        width=max(ow,rw)
                        if x+width>RIGHT+.1:raise ValueError(f'Line too wide on page {page_no}: {original}')
                        c.setFont(english,fs);c.setFillColor(BLACK);c.drawString(x,baseline,original)
                        if rep is not None:
                            c.setStrokeColor(RED);c.setFillColor(RED);c.setLineWidth(.65)
                            if original:
                                c.line(x,baseline+fs*.32,x+ow,baseline+fs*.32)
                            else:
                                c.line(x,baseline-1,x+3,baseline+4);c.line(x+3,baseline+4,x+6,baseline-1)
                            c.setFont(english,rfs);c.drawString(x,baseline+16,rep)
                        x+=width+run.get('gap',3)
                    layout.append({'page':page_no,'type':'annotated line','top':y,'bottom':baseline-3,'right':x})
                    if baseline-3<BOTTOM:raise ValueError('Annotated line below margin')
                    y-=43
                if b.get('note'):y=para(b['note'],LEFT,y+2,size=9.8,color=GRAY,leading=14)-8
                else:y-=4
            elif kind=='scores':
                for row in b['rows']:
                    gap = '　' if body_bold == 'CNB' else '&nbsp;&nbsp;'
                    y=para(f"{escape(row['name'])}{gap}<font name='{english_bold}'>{row['score']} / {row['weight']}</font>",LEFT,y,size=11.2,leading=16)-3
                    y=para(row['evidence'],LEFT+10,y,width=RIGHT-LEFT-10,size=9.7,color=GRAY,leading=14)-9
            else:raise ValueError(f'Unknown block {kind}')
        if y<BOTTOM:raise ValueError(f'Bottom overflow page {page_no}')
        c.showPage()
    c.save()
    Path(str(target)+'.layout.json').write_text(json.dumps(layout,ensure_ascii=False,indent=2), encoding='utf-8')

if __name__=='__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: render_feedback.py INPUT.json OUTPUT.pdf')
    source = Path(sys.argv[1]).resolve()
    target = Path(sys.argv[2]).resolve()
    if source in (target, Path(f'{target}.layout.json').resolve()):
        raise SystemExit('Choose an output path separate from the input JSON.')
    render(json.loads(source.read_text(encoding='utf-8')), target)

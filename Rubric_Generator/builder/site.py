"""Render loaded rubric sheets for the website (Markdown) and for printing (HTML)."""
import html as _html
import re

from builder.model import LEVELS, ROWS
from builder.style import LEVEL_FILLS

ROW_TITLES = {'knowledge': 'Knowledge and understanding', 'application': 'Application'}


# A subscript is "_" right after a letter, then letters or digits (and the symbols ⊥ and ∥), for example F_x, f_s,max, v_AB.
# Write a space before anything that is not part of the subscript: "μ_s N", not "μ_sN".
SUBSCRIPT = re.compile(r'(?<=[^\W\d_])_([A-Za-z0-9⊥∥]+(?:,[A-Za-z0-9]+)*)')


def _convert(text, literal):
    parts, pos = [], 0
    for m in SUBSCRIPT.finditer(text):
        parts.append(literal(text[pos:m.start()]))
        parts.append(f'<sub>{m.group(1)}</sub>')
        pos = m.end()
    parts.append(literal(text[pos:]))
    return ''.join(parts)


def _markdown_literal(text):
    for ch in ('\\', '_', '*', '|'):
        text = text.replace(ch, '\\' + ch)
    return text


def escape(text):
    """Make a bullet safe in Markdown: subscripts become <sub>, and other symbols stay literal (never emphasis or a table break)."""
    return _convert(text, _markdown_literal)


def escape_html(text):
    return _convert(text, lambda t: _html.escape(t, quote=False))


def _levels(ladder):
    return {item['key']: item for item in ladder['levels']}


def render_sheets_markdown(sheets, ladder, pdf_href=None):
    """One expandable per sheet, with one tab per level and the two rows stacked inside each tab."""
    levels = _levels(ladder)
    out = []
    if pdf_href:
        out.append(f'[Download all these rubrics (PDF)]({pdf_href}){{ .md-button }}\n')
    for sheet in sheets:
        out.append(f'??? abstract "{sheet.title}"\n')
        for key in LEVELS:
            info = levels[key]
            tab = f'{info["name"]} · {info["caption"]}' if ladder.get('show_captions', True) else info['name']
            out.append(f'    === "{tab}"\n')
            for row in ROWS:
                out.append(f'        **{ROW_TITLES[row]}**\n')
                out.extend(f'        - {escape(b.text)}' for b in sheet.cells[(key, row)])
                out.append('')
        out.append('')
    return '\n'.join(out).rstrip() + '\n'


_CSS = """
@page { size: A4 landscape; margin: 10mm; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 9pt; color: #1f1f1f; margin: 0; }
section { page-break-after: always; }
section:last-child { page-break-after: auto; }
h1 { font-size: 15pt; margin: 0 0 2mm 0; }
p.intro { margin: 0 0 3mm 0; font-size: 9pt; }
table { border-collapse: collapse; width: 100%; table-layout: fixed; }
th, td { border: 0.5pt solid #a6a6a6; padding: 1.2mm; vertical-align: top; text-align: left; }
th.label, td.label { width: 17mm; font-weight: bold; background: #f2f2f2; }
th.level { font-size: 1.05em; }
td ul { margin: 0; padding-left: 4mm; }
td li { margin-bottom: 1mm; line-height: 1.22; }
"""


PAGE_HEIGHT_PT = 595 - 2 * 30        # A4 landscape less the page margins
FIXED_PT = 78                        # title, intro and the level header row
COLUMN_PT = (297 - 20 - 17) / 6 * 2.835 - 24    # level column width less padding and bullet indent
SIZES = [10, 9.5, 9, 8.5, 8, 7.5, 7, 6.5]


def font_size_for(sheet):
    """The largest print size at which the whole rubric (both rows) is expected to fit on one landscape page."""
    for size in SIZES:
        chars_per_line = COLUMN_PT / (size * 0.5)
        total = 0
        for row in ROWS:
            tallest = 0
            for key in LEVELS:
                lines = sum(-(-len(b.text) // int(chars_per_line)) for b in sheet.cells[(key, row)])
                tallest = max(tallest, lines * size * 1.22 + len(sheet.cells[(key, row)]) * 4 + 9)
            total += tallest
        if total + FIXED_PT <= PAGE_HEIGHT_PT:
            return size
    return SIZES[-1]


def _level_name(levels, key, ladder):
    """The level name, followed by its grade letter in brackets unless the course turns grades off."""
    name = escape_html(levels[key]['name'])
    if ladder.get('show_grades', True):
        name += f' ({escape_html(levels[key]["grade"])})'
    return name


def _front_page(title, front, levels, ladder):
    """A first page: the title, how to read the rubrics, and one row per level with its caption and description."""
    captions = ladder.get('show_captions', True)
    rows = ''.join(
        f'<tr><td class="level" style="background:#{LEVEL_FILLS[key]}"><b>{_level_name(levels, key, ladder)}</b></td>'
        + (f'<td>{escape_html(levels[key]["caption"])}</td>' if captions else '')
        + f'<td>{escape_html(front["levels"][key])}</td></tr>' for key in LEVELS)
    word = '<th>In a word</th>' if captions else ''
    level_th = '<th>Level</th>' if captions else '<th style="width:22%">Level</th>'
    return (f'<section><h1>{escape_html(title)}</h1><p class="intro">{escape_html(front["intro"])}</p>'
            f'<table style="font-size:10pt"><thead><tr>{level_th}{word}<th>What it looks like</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></section>')


def render_print_html(title, sheets, ladder, intro, front=None):
    levels = _levels(ladder)
    head = ''.join(
        f'<th class="level {key}" style="background:#{LEVEL_FILLS[key]}">{_level_name(levels, key, ladder)}'
        + (f'<br><small>{escape_html(levels[key]["caption"])}</small>' if ladder.get('show_captions', True) else '')
        + '</th>' for key in LEVELS)
    parts = [f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{escape_html(title)}</title><style>{_CSS}</style></head><body>']
    if front:
        parts.append(_front_page(title, front, levels, ladder))
    for sheet in sheets:
        code = (f'<span class="outcome" style="float:right;font-size:9pt;font-weight:normal;color:#555;padding-top:5pt">'
                f'{escape_html(sheet.outcome)}</span>') if ladder.get('show_outcomes') else ''
        parts.append(f'<section><h1>{escape_html(sheet.title)}{code}</h1><p class="intro">{escape_html(intro)}</p>')
        parts.append(f'<table style="font-size:{font_size_for(sheet)}pt"><thead><tr><th class="label"></th>{head}</tr></thead><tbody>')
        for row in ROWS:
            cells = ''.join(
                '<td><ul>' + ''.join(f'<li>{escape_html(b.text)}</li>' for b in sheet.cells[(key, row)]) + '</ul></td>' for key in LEVELS)
            parts.append(f'<tr><td class="label">{ROW_TITLES[row]}</td>{cells}</tr>')
        parts.append('</tbody></table></section>')
    parts.append('</body></html>')
    return ''.join(parts)

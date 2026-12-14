"""Publish a course's rubrics: website blocks (build_site) and print-ready PDFs."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml

from builder import checks, model, pages, site, workbook
from builder.model import RubricError
def _rel(target, start_dir):
    return os.path.relpath(target, start_dir).replace(os.sep, '/')


def _load_config(course):
    config = course.site
    if config is None:
        raise RubricError('course.yaml: has no site settings, so there is no website to publish to (use the pdf command)')
    if not isinstance(config, dict) or not isinstance(config.get('units'), list) or not isinstance(config.get('docs'), str):
        raise RubricError('course.yaml site: needs docs (a folder, relative to the course) and a list of units')
    if config.get('skills') is not None:
        if not isinstance(config['skills'], dict):
            raise RubricError('course.yaml site: skills must be a mapping')
        for key in ('title', 'source', 'syllabus', 'pages', 'pdf'):
            if key not in config['skills']:
                raise RubricError(f"course.yaml site: skills is missing '{key}'")
    for n, unit in enumerate(config['units'], 1):
        for key in ('name', 'subject', 'year', 'syllabus', 'page', 'topics', 'pdf'):
            if not isinstance(unit, dict) or key not in unit:
                raise RubricError(f"course.yaml site: unit {n} is missing '{key}'")
    problems = []
    for unit in config['units']:
        if unit['year'] not in (11, 12):
            problems.append(f"course.yaml site: unit '{unit['name']}' has year {unit['year']}; use 11 or 12")
    skills = config.get('skills') or {}
    pages_used = [e['page'] for e in skills.get('pages', [])] + [u['page'] for u in config['units']]
    for value in dict.fromkeys(pages_used):
        if pages_used.count(value) > 1:
            problems.append(f"course.yaml site: the page '{value}' is used by more than one unit or skills entry")
    pdfs_used = ([skills['pdf']] if skills else []) + [e['pdf'] for e in skills.get('pages', []) if 'pdf' in e] + [u['pdf'] for u in config['units']]
    for value in dict.fromkeys(pdfs_used):
        if pdfs_used.count(value) > 1:
            problems.append(f"course.yaml site: the pdf name '{value}' is used by more than one unit")
    if problems:
        raise RubricError('\n'.join(problems))
    config.setdefault('resources_page', 'resources/index.md')
    config.setdefault('pdf_dir', 'downloads/rubrics')
    config.setdefault('hashes', 'pdf-hashes.json')
    return config


def _syllabus(root, name):
    path = root / 'syllabus' / f'{name}.yaml'
    if not path.exists():
        raise RubricError(f"course.yaml: no syllabus file called '{name}' (looked for {path})")
    return yaml.safe_load(path.read_text(encoding='utf-8'))


def _read_page(docs, rel):
    path = docs / rel
    if not path.exists():
        raise RubricError(f'course.yaml site: the page {rel} does not exist under {docs}')
    return path, path.read_text(encoding='utf-8')


def _write(path, text, written):
    if not path.exists() or path.read_text(encoding='utf-8') != text:
        path.write_text(text, encoding='utf-8', newline='\n')
    written.append(path)


def find_browser():
    for p in (r'C:\Program Files\Google\Chrome\Application\chrome.exe',
              r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
              shutil.which('chrome') or '', shutil.which('msedge') or ''):
        if p and os.path.exists(p):
            return p
    raise RubricError('no Chrome or Edge found for printing the PDFs (use --no-pdf to skip them)')


def print_pdf(html, pdf_path):
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / 'rubrics.html'
        source.write_text(html, encoding='utf-8')
        subprocess.run([find_browser(), '--headless=new', '--disable-gpu', '--no-pdf-header-footer',
                        '--run-all-compositor-stages-before-draw', '--virtual-time-budget=20000',
                        f'--print-to-pdf={pdf_path}', source.as_uri()], check=True, capture_output=True, timeout=180)
    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        raise RubricError(f'the browser did not produce {pdf_path}')


def print_if_changed(html, pdf_path, hashes):
    """Chrome writes a fresh timestamp each time, so only print when the content changed (or the PDF is missing)."""
    digest = hashlib.sha256(html.encode('utf-8')).hexdigest()
    if not pdf_path.exists() or hashes.get(pdf_path.name) != digest:
        print_pdf(html, pdf_path)
    hashes[pdf_path.name] = digest


def _validate(skills, skills_syllabus, skills_source, units, ladder, log):
    """The same writing and coverage checks as the Excel build, so a bad bullet can never be published."""
    problems = workbook._skill_set_problems(skills, skills_syllabus, skills_source) if skills_syllabus else []
    problems += model.validate_syllabus(skills_syllabus) if skills_syllabus else []
    for _unit, syllabus, _sheets in units:
        problems += model.validate_syllabus(syllabus)
    for sheet in skills:
        report = checks.check_sheet(sheet, skills_syllabus, ladder)
        problems += report.errors
        for warning in report.warnings:
            log(f'warning: {warning}')
    for unit, syllabus, sheets in units:
        for sheet in sheets:
            report = checks.check_sheet(sheet, syllabus, ladder)
            problems += report.errors
            for warning in report.warnings:
                log(f'warning: {warning}')
    if problems:
        raise RubricError(f'{len(problems)} problem(s) found, nothing published:\n' + '\n'.join(problems))


def _publish_skills(skills_cfg, skills, ladder, docs, pdf_dir, pdf, hashes, written, groups, variants=None):
    """One skills rubric on several pages. A page entry with its own syllabus and pdf (for example another subject,
    whose skills have the same content points but its own outcome codes) gets its own PDF showing those codes."""
    variants = variants or {}
    printed = set()
    for entry in skills_cfg['pages']:
        sheets, name = variants.get(entry['page'], (skills, skills_cfg['pdf']))
        skills_pdf = pdf_dir / f"{name}.pdf"
        path, text = _read_page(docs, entry['page'])
        md = site.render_sheets_markdown(sheets, ladder, pdf_href=_rel(skills_pdf, path.parent))
        _write(path, pages.set_block(text, pages.unit_block(md)), written)
        groups['Skills'].append({'label': f"{entry['subject']}: {skills_cfg['title']}", 'page': path, 'pdf': skills_pdf})
        if pdf and name not in printed:
            printed.add(name)
            print_if_changed(site.render_print_html(skills_cfg['title'], sheets, ladder, pages.INTRO), skills_pdf, hashes)
            written.append(skills_pdf)


def build_site(course, pdf, log):
    root = course.dir
    config = _load_config(course)
    docs = (root / config['docs']).resolve()
    ladder = course.ladder
    written, groups = [], {'Skills': [], 'Year 11': [], 'Year 12': []}
    manifest = root / config['hashes']
    hashes = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    pdf_dir = docs / config['pdf_dir']

    skills_cfg = config.get('skills')
    skills_syllabus = _syllabus(root, skills_cfg['syllabus']) if skills_cfg else None
    skills = model.load_skills(root / skills_cfg['source'], skills_syllabus) if skills_cfg else []
    loaded = []
    for unit in config['units']:
        syllabus = _syllabus(root, unit['syllabus'])
        loaded.append((unit, syllabus, [model.load_sheet(root / topic, syllabus) for topic in unit['topics']]))
    _validate(skills, skills_syllabus, skills_cfg['source'] if skills_cfg else None, loaded, ladder, log)
    variants = {}
    for entry in (skills_cfg or {}).get('pages', []):
        if 'syllabus' in entry or 'pdf' in entry:
            if not ('syllabus' in entry and 'pdf' in entry):
                raise RubricError(f"course.yaml site: skills page '{entry['page']}' needs both syllabus and pdf, or neither")
            own = _syllabus(root, entry['syllabus'])
            variant = model.load_skills(root / skills_cfg['source'], own)
            _validate(variant, own, skills_cfg['source'], [], ladder, lambda _msg: None)
            variants[entry['page']] = (variant, entry['pdf'])

    if skills_cfg:
        _publish_skills(skills_cfg, skills, ladder, docs, pdf_dir, pdf, hashes, written, groups, variants)

    for unit, syllabus, sheets in loaded:
        unit_pdf = pdf_dir / f"{unit['pdf']}.pdf"
        path, text = _read_page(docs, unit['page'])
        md = site.render_sheets_markdown(sheets, ladder, pdf_href=_rel(unit_pdf, path.parent))
        _write(path, pages.set_block(text, pages.unit_block(md)), written)
        pages_by_section = {sec['id']: sec['page'] for sec in syllabus['sections']}
        for sheet in sheets:
            sub = docs / pages_by_section.get(sheet.id, f'{sheet.id}.md')
            if sub.exists():
                new = pages.mapping_line(sub.read_text(encoding='utf-8'), 'index.md#rubrics', _rel(unit_pdf, sub.parent), unit['name'])
                _write(sub, new, written)
        group = f"Year {unit['year']}"
        groups[group].append({'label': f"{unit['subject']}: {unit['name']}", 'page': path, 'pdf': unit_pdf})
        if pdf:
            print_if_changed(site.render_print_html(f"{unit['subject']} Year {unit['year']}: {unit['name']}", sheets, ladder, pages.INTRO), unit_pdf, hashes)
            written.append(unit_pdf)

    if pdf:
        manifest.write_text(json.dumps(hashes, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    res_path, res_text = _read_page(docs, config['resources_page'])
    link_groups = {name: [{'label': i['label'], 'href': _rel(i['page'], res_path.parent) + '#rubrics', 'pdf': _rel(i['pdf'], res_path.parent)}
                          for i in items] for name, items in groups.items()}
    _write(res_path, pages.set_block(res_text, pages.resources_block(link_groups), before=r'^## Syllabuses and exam resources'), written)
    for path in written:
        log(f'wrote {path}')
    return written



def _front(course):
    front = course.front_page
    if front is None:
        return None
    if not isinstance(front, dict) or not isinstance(front.get('intro'), str) or not isinstance(front.get('levels'), dict):
        raise RubricError('course.yaml front_page: needs intro (text) and levels (one line per level)')
    missing = [key for key in model.LEVELS if not isinstance(front['levels'].get(key), str)]
    if missing:
        raise RubricError(f"course.yaml front_page: levels is missing {', '.join(missing)}")
    return front


def build_pdfs(course, log, printer=print_if_changed):
    """Check every sheet named in course.yaml's pdfs list, then print one PDF per entry into <course>/out/."""
    entries = course.pdfs
    if not isinstance(entries, list) or not entries:
        raise RubricError('course.yaml: has no pdfs list, so there is nothing to print')
    for n, entry in enumerate(entries, 1):
        for key in ('name', 'title', 'syllabus', 'topics'):
            if not isinstance(entry, dict) or key not in entry:
                raise RubricError(f"course.yaml pdfs: entry {n} is missing '{key}'")
        if not isinstance(entry['topics'], list) or not all(isinstance(x, str) for x in entry['topics']):
            raise RubricError(f"course.yaml pdfs: entry {n} topics must be a list of sheet files (use [] when there are none yet)")
    front = _front(course)
    loaded = []
    for entry in entries:
        syllabus = _syllabus(course.dir, entry['syllabus'])
        loaded.append((entry, syllabus, [model.load_sheet(course.dir / topic, syllabus) for topic in entry['topics']]))
    _validate([], None, None, loaded, course.ladder, log)
    manifest = course.dir / 'pdf-hashes.json'
    hashes = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    written = []
    for entry, _syllabus_data, sheets in loaded:
        if not sheets:
            log(f"{entry['name']}: no sheets yet, skipped")
            continue
        path = course.dir / 'out' / f"{entry['name']}.pdf"
        printer(site.render_print_html(entry['title'], sheets, course.ladder, pages.INTRO, front=front), path, hashes)
        written.append(path)
        log(f'wrote {path}')
    if written:
        manifest.write_text(json.dumps(hashes, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    return written

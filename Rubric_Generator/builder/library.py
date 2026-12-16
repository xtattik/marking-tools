"""Write a course's rubrics as library files for the Rubric Tool Suite and UDL Marks DB.

One file per rubric set: a subject at one stage (Science Stage 4) or one Stage 6 year (Physics Year 11).
Shape: set -> outcomes -> topics (one rubric sheet each) -> knowledge / application -> six levels of "I can" bullets.

Topic keys are the sheet ids and must never be renamed once marks exist: stored marks point at outcome + topic.
"""
import hashlib
import json
import re
from datetime import date
from pathlib import Path

from builder import model, publish
from builder.model import LEVELS, ROWS, RubricError

FORMAT = 'rubric-library'
FORMAT_VERSION = 1

# The 16-point scale under the level names: the middle value is the level, -/+ is one point either side.
SCALE = {
    'emerging': [1, 2, 3], 'developing': [4, 5, 6], 'competent': [7, 8, 9],
    'proficient': [10, 11, 12], 'mastery': [13, 14, 15], 'extending': [16, 16, 16],
}


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', str(text).lower()).strip('-')


def _set_identity(syllabus):
    """(id, name, subject, stage, year) for the set a syllabus file belongs to."""
    subject = str(syllabus.get('course') or '').strip()
    if not subject:
        raise RubricError('library: a syllabus file has no course name')
    if syllabus.get('year') in (11, 12):
        year = syllabus['year']
        return f'{slug(subject)}-year-{year}', f'{subject} Year {year}', subject, 'Stage 6', year
    stage = syllabus.get('stage')
    if stage in (None, ''):
        raise RubricError(f'library: the {subject} syllabus file has neither a stage nor a year')
    return f'{slug(subject)}-stage-{stage}', f'{subject} Stage {stage}', subject, f'Stage {stage}', None


def _skill_code(sheet, year):
    """A Stage 6 skill sheet's outcome reads 'PY-11WS-01 / PY-12WS-01': keep the code for this year."""
    codes = [c.strip() for c in sheet.outcome.split('/')]
    if len(codes) == 2 and year in (11, 12):
        return codes[0] if year == 11 else codes[1]
    return codes[0]


def _kind(sheet, code):
    """Working scientifically and Working mathematically outcomes are skills, whether written as a skills file
    (Stage 6) or as topic sheets (codes like SC4-WS-01, MAO-WM-01)."""
    return 'skill' if sheet.kind == 'skill' or any(tag in code.upper() for tag in ('-WS', '-WM')) else 'content'


def _topic(sheet):
    return {
        'key': sheet.id,
        'title': sheet.title,
        'kind': _kind(sheet, sheet.outcome),
        'practicals': sheet.practicals,
        'components': {
            row: {level: [b.text for b in sheet.cells[(level, row)]] for level in LEVELS}
            for row in ROWS
        },
    }


class _Set:
    def __init__(self, syllabus):
        self.id, self.name, self.subject, self.stage, self.year = _set_identity(syllabus)
        self.outcomes = {}   # code -> {'code', 'statement', 'kind', 'topics': []}

    def add(self, sheet):
        code = _skill_code(sheet, self.year) if sheet.kind == 'skill' else sheet.outcome
        outcome = self.outcomes.setdefault(code, {
            'code': code, 'statement': sheet.statement, 'kind': _kind(sheet, code), 'topics': [],
        })
        if any(t['key'] == sheet.id for t in outcome['topics']):
            return
        outcome['topics'].append(_topic(sheet))


def _ladder(ladder):
    return [dict(level, scores=SCALE[level['key']]) for level in ladder['levels']]


def _document(rubric_set, course, generated):
    body = {
        'format': FORMAT,
        'format_version': FORMAT_VERSION,
        'id': rubric_set.id,
        'name': rubric_set.name,
        'subject': rubric_set.subject,
        'stage': rubric_set.stage,
        'year': rubric_set.year,
        'course': course.name,
        'levels': _ladder(course.ladder),
        'components': dict(course.ladder.get('rows') or {'knowledge': 'Knowledge', 'application': 'Application'}),
        'outcomes': list(rubric_set.outcomes.values()),
    }
    # The version changes only when the rubric content changes, so "Update rubrics" can tell new from same.
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()[:12]
    return dict(body, version=digest, generated=generated)


def collect_sets(course, log=print):
    """Load and check every sheet the course publishes, grouped into rubric sets. Nothing is written."""
    sets = {}

    def target(syllabus):
        key = _set_identity(syllabus)[0]
        if key not in sets:
            sets[key] = _Set(syllabus)
        return sets[key]

    loaded = []
    if course.site:
        config = publish._load_config(course)
        skills_cfg = config.get('skills')
        units = []
        for unit in config['units']:
            syllabus = publish._syllabus(course.dir, unit['syllabus'])
            units.append((unit, syllabus, [model.load_sheet(course.dir / t, syllabus) for t in unit['topics']]))
        publish._validate([], None, None, units, course.ladder, log)
        loaded += [(syllabus, sheets) for _unit, syllabus, sheets in units]
        if skills_cfg:
            # Each subject's skills carry that subject's codes: the base syllabus, plus any page with its own.
            names = [skills_cfg['syllabus']] + [p['syllabus'] for p in skills_cfg.get('pages', []) if 'syllabus' in p]
            for name in dict.fromkeys(names):
                syllabus = publish._syllabus(course.dir, name)
                skills = model.load_skills(course.dir / skills_cfg['source'], syllabus)
                publish._validate(skills, syllabus, skills_cfg['source'], [], course.ladder, log)
                # Skills apply to both years of that subject.
                for year in (11, 12):
                    loaded.append((dict(syllabus, year=year), skills))
    elif course.pdfs:
        for entry in course.pdfs:
            syllabus = publish._syllabus(course.dir, entry['syllabus'])
            sheets = [model.load_sheet(course.dir / t, syllabus) for t in entry['topics']]
            publish._validate([], None, None, [(entry, syllabus, sheets)], course.ladder, log)
            loaded.append((syllabus, sheets))
    else:
        raise RubricError('course.yaml: has neither site settings nor a pdfs list, so there are no rubrics to export')

    # Units first so each set lists content outcomes before skills, in course order.
    for syllabus, sheets in loaded:
        if not sheets:
            continue
        rubric_set = target(syllabus)
        for sheet in sheets:
            rubric_set.add(sheet)
    return [s for s in sets.values() if s.outcomes]


def build_library(course, out_dir=None, log=print, today=None):
    """Write <out>/<set id>.json for each rubric set. Returns the paths written."""
    out_dir = Path(out_dir) if out_dir else course.dir / 'out' / 'library'
    generated = (today or date.today()).isoformat()
    written = []
    for rubric_set in collect_sets(course, log):
        doc = _document(rubric_set, course, generated)
        path = out_dir / f'{rubric_set.id}.json'
        old = None
        if path.exists():
            try:
                old = json.loads(path.read_text(encoding='utf-8'))
            except ValueError:
                old = None
        if old and old.get('version') == doc['version']:
            log(f'unchanged {path}')
            written.append(path)
            continue
        out_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
        topics = sum(len(o['topics']) for o in doc['outcomes'])
        log(f"wrote {path} ({len(doc['outcomes'])} outcomes, {topics} topics, version {doc['version']})")
        written.append(path)
    return written

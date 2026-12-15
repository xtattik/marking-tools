"""Load a course folder's course.yaml: level labels, the course's verb ladder, and optional front page, site and PDF settings."""
from dataclasses import dataclass
from pathlib import Path

import yaml

from builder.model import LEVELS, RubricError

LEVEL_FIELDS = ('key', 'name', 'grade', 'caption')


@dataclass
class Course:
    dir: Path
    name: str
    ladder: dict             # {'levels': [{key, name, grade, caption}], 'verbs': {...}}
    front_page: dict | None
    site: dict | None
    pdfs: list | None


def _yaml(path, what):
    try:
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise RubricError(f'{what}: not found ({path})') from None
    except (OSError, yaml.YAMLError) as exc:
        raise RubricError(f'{what}: could not read it ({exc})') from None
    if not isinstance(data, dict):
        raise RubricError(f'{what}: must be a mapping')
    return data


def _levels(levels):
    if not isinstance(levels, list) or not all(isinstance(item, dict) for item in levels):
        raise RubricError('course.yaml: levels must be a list of six mappings with key, name, grade and caption')
    keys = [item.get('key') for item in levels]
    for key in keys:
        if key not in LEVELS:
            raise RubricError(f"course.yaml: unknown level '{key}' (expected {', '.join(LEVELS)})")
    for key in LEVELS:
        if key not in keys:
            raise RubricError(f"course.yaml: missing level '{key}'")
    if keys != LEVELS:
        raise RubricError(f"course.yaml: levels must be in the order {', '.join(LEVELS)}")
    for item in levels:
        for name in LEVEL_FIELDS:
            if not isinstance(item.get(name), str) or not item[name].strip():
                raise RubricError(f"course.yaml: level '{item['key']}' is missing '{name}'")
    return [{name: item[name] for name in LEVEL_FIELDS} for item in levels]


def load_course(course_dir):
    course_dir = Path(course_dir).resolve()
    data = _yaml(course_dir / 'course.yaml', 'course.yaml')
    for key in ('name', 'ladder', 'levels'):
        if key not in data:
            raise RubricError(f"course.yaml: missing '{key}'")
    ladder = _yaml(course_dir / data['ladder'], data['ladder'])
    if 'levels' in ladder:
        raise RubricError(f"{data['ladder']}: must not hold levels (they belong in course.yaml)")
    if not isinstance(ladder.get('verbs'), dict):
        raise RubricError(f"{data['ladder']}: needs a verbs mapping")
    terms = ladder.get('terms', [])
    if not isinstance(terms, list) or not all(isinstance(t, str) and t.strip() for t in terms):
        raise RubricError(f"{data['ladder']}: terms must be a list of phrases")
    ladder = {'levels': _levels(data['levels']), 'verbs': ladder['verbs']}
    if terms:
        ladder['terms'] = terms   # subject phrases the deficit-word check skips, such as "weak acid"
    # Optional print settings: hide the grade letter after each level name, hide the caption under it
    # (so students see only the level names), and show each sheet's outcome code beside its title (for teachers).
    for flag, default in (('show_grades', True), ('show_captions', True), ('show_outcomes', False)):
        value = data.get(flag, default)
        if not isinstance(value, bool):
            raise RubricError(f"course.yaml: '{flag}' must be true or false")
        if value != default:
            ladder[flag] = value
    # Optional names for the two rows, for subjects whose syllabus names them differently
    # (Mathematics: Understanding and fluency / Problem solving and reasoning). The keys stay knowledge/application.
    rows = data.get('rows')
    if rows is not None:
        if (not isinstance(rows, dict) or set(rows) != {'knowledge', 'application'}
                or not all(isinstance(v, str) and v.strip() for v in rows.values())):
            raise RubricError("course.yaml: rows must name both rows, e.g. {knowledge: Understanding and fluency, application: Problem solving and reasoning}")
        ladder['rows'] = {k: v.strip() for k, v in rows.items()}
    return Course(course_dir, str(data['name']), ladder, data.get('front_page'), data.get('site'), data.get('pdfs'))

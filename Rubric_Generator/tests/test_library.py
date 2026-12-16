import json
from datetime import date

import pytest
import yaml

import rubrics
from builder import course as course_mod, library
from builder.model import RubricError
from helpers import make_project, write_course, write_yaml

SITE = {
    'docs': '../docs',
    'skills': {'title': 'Working scientifically', 'source': 'content/ws.yaml', 'syllabus': 'fx', 'pdf': 'ws',
               'pages': [{'page': 'ws/index.md', 'subject': 'Physics'}]},
    'units': [{'name': 'The unit', 'subject': 'Physics', 'year': 11, 'syllabus': 'fx', 'page': 'unit/index.md',
               'topics': ['content/sec.yaml'], 'pdf': 'unit'}],
}
DAY = date(2026, 12, 15)


def _stage_course(root):
    make_project(root)
    syl = yaml.safe_load((root / 'syllabus' / 'fx.yaml').read_text(encoding='utf-8'))
    syl.pop('year')
    syl.update(course='Science', stage=4)
    write_yaml(root / 'syllabus' / 'fx.yaml', syl)
    write_course(root, pdfs=[{'name': 'all', 'title': 'All', 'syllabus': 'fx', 'topics': ['content/sec.yaml']}])
    return course_mod.load_course(root)


def _site_course(root):
    make_project(root)
    write_course(root, site=SITE)
    return course_mod.load_course(root)


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def test_stage_course_writes_one_set(tmp_path):
    course = _stage_course(tmp_path / 'c')
    [path] = library.build_library(course, log=lambda m: None, today=DAY)
    assert path == tmp_path / 'c' / 'out' / 'library' / 'science-stage-4.json'
    doc = _read(path)
    assert (doc['format'], doc['id'], doc['name'], doc['subject'], doc['stage'], doc['year']) == \
        ('rubric-library', 'science-stage-4', 'Science Stage 4', 'Science', 'Stage 4', None)
    [outcome] = doc['outcomes']
    assert outcome['code'] == 'PY-11-01' and outcome['statement'] == 'analyses motion'
    [topic] = outcome['topics']
    assert topic['key'] == 'sec' and topic['kind'] == 'content'
    assert set(topic['components']) == {'knowledge', 'application'}
    assert len(topic['components']['knowledge']['emerging']) == 3
    assert topic['components']['knowledge']['emerging'][0].startswith('I can name')


def test_levels_carry_names_grades_and_16_point_scores(tmp_path):
    doc = _read(library.build_library(_stage_course(tmp_path / 'c'), log=lambda m: None)[0])
    assert [lvl['key'] for lvl in doc['levels']] == library.model.LEVELS
    assert doc['levels'][0]['scores'] == [1, 2, 3] and doc['levels'][-1]['scores'] == [16, 16, 16]
    assert doc['levels'][2]['name'] == 'Competent' and doc['levels'][2]['grade'] == 'C'


def test_stage6_skills_take_the_code_for_each_year(tmp_path):
    course = _site_course(tmp_path / 'c')
    paths = library.build_library(course, tmp_path / 'lib', log=lambda m: None)
    assert sorted(p.name for p in paths) == ['physics-year-11.json', 'physics-year-12.json']
    y11, y12 = _read(tmp_path / 'lib' / 'physics-year-11.json'), _read(tmp_path / 'lib' / 'physics-year-12.json')
    assert [o['code'] for o in y11['outcomes']] == ['PY-11-01', 'PY-11WS-01', 'PY-11WS-02']
    assert [o['code'] for o in y12['outcomes']] == ['PY-12WS-01', 'PY-12WS-02']
    assert y11['outcomes'][1]['kind'] == 'skill' and y11['outcomes'][1]['topics'][0]['key'] == 'skill-a'
    assert y11['stage'] == 'Stage 6' and y11['year'] == 11


def test_version_follows_content_not_date(tmp_path):
    course = _stage_course(tmp_path / 'c')
    first = _read(library.build_library(course, log=lambda m: None, today=DAY)[0])
    logs = []
    second = _read(library.build_library(course, log=logs.append, today=date(2027, 1, 1))[0])
    assert first['version'] == second['version'] and second['generated'] == '2026-12-15'
    assert logs and logs[0].startswith('unchanged')
    sec = yaml.safe_load((tmp_path / 'c' / 'content' / 'sec.yaml').read_text(encoding='utf-8'))
    sec['levels']['emerging']['knowledge'][0]['text'] = 'I can name a new idea about knowledge number 0'
    write_yaml(tmp_path / 'c' / 'content' / 'sec.yaml', sec)
    third = _read(library.build_library(course, log=lambda m: None, today=DAY)[0])
    assert third['version'] != first['version']


def test_bad_sheet_stops_the_export(tmp_path):
    course = _stage_course(tmp_path / 'c')
    sec = yaml.safe_load((tmp_path / 'c' / 'content' / 'sec.yaml').read_text(encoding='utf-8'))
    sec['levels']['competent']['knowledge'][1]['text'] = 'I cannot name a force'
    write_yaml(tmp_path / 'c' / 'content' / 'sec.yaml', sec)
    with pytest.raises(RubricError):
        library.build_library(course, log=lambda m: None)
    assert not (tmp_path / 'c' / 'out' / 'library').exists()


def test_cli_library_command(tmp_path, capsys):
    _stage_course(tmp_path / 'c')
    assert rubrics.main(['library', str(tmp_path / 'c'), str(tmp_path / 'out')]) == 0
    assert (tmp_path / 'out' / 'science-stage-4.json').exists()
    assert 'science-stage-4.json' in capsys.readouterr().out


def test_working_scientifically_topic_sheets_are_skills(tmp_path):
    root = tmp_path / 'c'
    _stage_course(root)
    syl = yaml.safe_load((root / 'syllabus' / 'fx.yaml').read_text(encoding='utf-8'))
    syl['sections'][0]['outcome'] = 'SC4-WS-01'
    write_yaml(root / 'syllabus' / 'fx.yaml', syl)
    doc = _read(library.build_library(course_mod.load_course(root), log=lambda m: None)[0])
    assert doc['outcomes'][0]['kind'] == 'skill' and doc['outcomes'][0]['topics'][0]['kind'] == 'skill'
    syl['sections'][0]['outcome'] = 'MAO-WM-01'
    write_yaml(root / 'syllabus' / 'fx.yaml', syl)
    doc = _read(library.build_library(course_mod.load_course(root), log=lambda m: None)[0])
    assert doc['outcomes'][0]['kind'] == 'skill'


def test_course_can_name_the_two_rows(tmp_path):
    root = tmp_path / 'c'
    _stage_course(root)
    data = yaml.safe_load((root / 'course.yaml').read_text(encoding='utf-8'))
    data['rows'] = {'knowledge': 'Understanding and fluency', 'application': 'Problem solving and reasoning'}
    write_yaml(root / 'course.yaml', data)
    course = course_mod.load_course(root)
    doc = _read(library.build_library(course, log=lambda m: None)[0])
    assert doc['components'] == data['rows']
    from builder import model, site
    syllabus = yaml.safe_load((root / 'syllabus' / 'fx.yaml').read_text(encoding='utf-8'))
    sheet = model.load_sheet(root / 'content' / 'sec.yaml', syllabus)
    html = site.render_print_html('T', [sheet], course.ladder, 'intro')
    assert 'Problem solving and reasoning' in html and 'Knowledge and understanding' not in html
    assert '**Understanding and fluency**' in site.render_sheets_markdown([sheet], course.ladder)
    data['rows'] = {'knowledge': 'Only one'}
    write_yaml(root / 'course.yaml', data)
    with pytest.raises(RubricError):
        course_mod.load_course(root)

import shutil

import pytest
import yaml

import rubrics
from builder import publish
from builder import pages
from helpers import make_project, write_course

UNIT_PAGE = '# Unit\n\nIntro.\n\n## Sub-topics\n\n| Sub-topic | Status |\n|---|---|\n| [Sec](sec.md) | Draft |\n'
SUB_PAGE = '# Sec\n\n??? note "Syllabus mapping"\n    **PY-11-01 — x.**\n\n    - A point\n\n## Core\n\nText.\n'
RESOURCES = '# Resources\n\n## Study tools\n\n- a\n\n## Syllabuses and exam resources\n\n- b\n'

SITE = {
    'skills': {'title': 'Working scientifically', 'source': 'content/ws.yaml', 'syllabus': 'fx', 'pdf': 'ws',
               'pages': [{'page': 'ws/index.md', 'subject': 'Physics'}]},
    'units': [{'name': 'The unit', 'subject': 'Physics', 'year': 11, 'syllabus': 'fx', 'page': 'unit/index.md',
               'topics': ['content/sec.yaml'], 'pdf': 'unit'}],
}


@pytest.fixture
def project(tmp_path):
    root, docs = tmp_path / 'rubrics', tmp_path / 'docs'
    make_project(root)
    syl = yaml.safe_load((root / 'syllabus' / 'fx.yaml').read_text(encoding='utf-8'))
    syl['sections'][0]['page'] = 'unit/sec.md'
    (root / 'syllabus' / 'fx.yaml').write_text(yaml.safe_dump(syl, allow_unicode=True), encoding='utf-8')
    write_course(root, site=dict(SITE, docs='../docs'))
    for rel, text in (('unit/index.md', UNIT_PAGE), ('unit/sec.md', SUB_PAGE), ('ws/index.md', '# WS\n\nHello.\n'),
                      ('resources/index.md', RESOURCES)):
        (docs / rel).parent.mkdir(parents=True, exist_ok=True)
        (docs / rel).write_text(text, encoding='utf-8')
    return root, docs


def run(root, pdf=False):
    return rubrics.main(['site', str(root)] + ([] if pdf else ['--no-pdf']))


def _edit_config(root, mutate):
    course = yaml.safe_load((root / 'course.yaml').read_text(encoding='utf-8'))
    mutate(course['site'])
    (root / 'course.yaml').write_text(yaml.safe_dump(course, allow_unicode=True), encoding='utf-8')


def snapshot(docs):
    return {str(p.relative_to(docs)): p.read_bytes() for p in sorted(docs.rglob('*')) if p.is_file()}


def test_every_page_gets_its_block(project):
    root, docs = project
    assert run(root) == 0
    unit = (docs / 'unit' / 'index.md').read_text(encoding='utf-8')
    assert unit.startswith(UNIT_PAGE.rstrip('\n')) and '## Rubrics' in unit and '??? abstract "Sec"' in unit
    assert '[Download all these rubrics (PDF)](../downloads/rubrics/unit.pdf)' in unit
    ws = (docs / 'ws' / 'index.md').read_text(encoding='utf-8')
    assert ws.count('??? abstract') == 2 and '../downloads/rubrics/ws.pdf' in ws
    sub = (docs / 'unit' / 'sec.md').read_text(encoding='utf-8')
    assert 'Rubrics for this unit: [The unit](index.md#rubrics) · [PDF](../downloads/rubrics/unit.pdf)' in sub
    res = (docs / 'resources' / 'index.md').read_text(encoding='utf-8')
    assert res.index('## Outcome rubrics') < res.index('## Syllabuses and exam resources') and res.index('## Study tools') < res.index('## Outcome rubrics')
    assert '[Physics: The unit](../unit/index.md#rubrics) · [PDF](../downloads/rubrics/unit.pdf)' in res
    assert '[Physics: Working scientifically](../ws/index.md#rubrics) · [PDF](../downloads/rubrics/ws.pdf)' in res
    assert 'Coming as each unit is written.' in res


def test_a_second_run_changes_nothing(project):
    root, docs = project
    run(root)
    first = snapshot(docs)
    run(root)
    assert snapshot(docs) == first


@pytest.mark.parametrize('mutate, named', [
    (lambda c: c['units'][0].__setitem__('topics', ['content/nope.yaml']), 'nope.yaml'),
    (lambda c: c['units'][0].__setitem__('page', 'unit/missing.md'), 'missing.md'),
    (lambda c: c['units'][0].__setitem__('syllabus', 'absent'), 'absent'),
    (lambda c: c['units'][0].pop('pdf'), "missing 'pdf'"),
    (lambda c: c['units'][0].__setitem__('year', 13), 'year 13'),
    (lambda c: c['skills'].pop('source'), "missing 'source'"),
])
def test_bad_site_settings_are_named_errors_without_a_traceback(project, capsys, mutate, named):
    root, docs = project
    _edit_config(root, mutate)
    assert run(root) == 1
    err = capsys.readouterr().err
    assert named in err and 'Traceback' not in err


def test_a_bullet_that_breaks_the_writing_rules_stops_the_site_build_before_anything_is_written(project, capsys):
    root, docs = project
    sec = yaml.safe_load((root / 'content' / 'sec.yaml').read_text(encoding='utf-8'))
    sec['levels']['competent']['knowledge'][1]['text'] = 'I can sometimes name a force'
    (root / 'content' / 'sec.yaml').write_text(yaml.safe_dump(sec, allow_unicode=True), encoding='utf-8')
    before = snapshot(docs)
    assert run(root) == 1
    err = capsys.readouterr().err
    assert 'sheet sec / competent / knowledge / bullet 2' in err and 'Traceback' not in err
    assert snapshot(docs) == before


def test_a_missing_skill_stops_the_site_build(project, capsys):
    root, docs = project
    ws = yaml.safe_load((root / 'content' / 'ws.yaml').read_text(encoding='utf-8'))
    ws['skills'] = ws['skills'][:1]
    (root / 'content' / 'ws.yaml').write_text(yaml.safe_dump(ws, allow_unicode=True), encoding='utf-8')
    before = snapshot(docs)
    assert run(root) == 1
    assert 'skill-b' in capsys.readouterr().err and snapshot(docs) == before



def test_a_bad_year_writes_nothing(project, capsys):
    root, docs = project
    _edit_config(root, lambda c: c['units'][0].__setitem__('year', 13))
    before = snapshot(docs)
    assert run(root) == 1
    assert snapshot(docs) == before


@pytest.mark.parametrize('key', ['page', 'pdf'])
def test_two_units_sharing_a_page_or_a_pdf_are_a_named_error(project, capsys, key):
    root, docs = project
    _edit_config(root, lambda c: c['units'].append(dict(c['units'][0], name='Copy', **({'pdf': 'other'} if key == 'page' else {'page': 'ws/index.md'}))))
    before = snapshot(docs)
    assert run(root) == 1
    err = capsys.readouterr().err
    assert key in err and 'more than one' in err and snapshot(docs) == before


def test_topic_pages_come_from_the_syllabus_page_setting(project):
    root, docs = project
    syllabus = yaml.safe_load((root / 'syllabus' / 'fx.yaml').read_text(encoding='utf-8'))
    syllabus['sections'][0]['page'] = 'unit/renamed.md'
    (root / 'syllabus' / 'fx.yaml').write_text(yaml.safe_dump(syllabus, allow_unicode=True), encoding='utf-8')
    (docs / 'unit' / 'sec.md').rename(docs / 'unit' / 'renamed.md')
    assert run(root) == 0
    assert 'Rubrics for this unit' in (docs / 'unit' / 'renamed.md').read_text(encoding='utf-8')


def test_a_pdf_is_only_reprinted_when_its_content_changed(project, monkeypatch):
    root, docs = project
    printed = []

    def fake_print(html, path):
        printed.append(path.name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'%PDF fake ' + str(len(printed)).encode())

    monkeypatch.setattr(publish, 'print_pdf', fake_print)
    assert run(root, pdf=True) == 0
    assert sorted(printed) == ['unit.pdf', 'ws.pdf']
    first = snapshot(docs)
    assert run(root, pdf=True) == 0
    assert len(printed) == 2 and snapshot(docs) == first
    sec = yaml.safe_load((root / 'content' / 'sec.yaml').read_text(encoding='utf-8'))
    sec['levels']['emerging']['knowledge'][0]['text'] = 'I can name a different idea about knowledge number 0'
    (root / 'content' / 'sec.yaml').write_text(yaml.safe_dump(sec, allow_unicode=True), encoding='utf-8')
    assert run(root, pdf=True) == 0
    assert printed[2:] == ['unit.pdf']


def test_site_without_skills_section_builds(project):
    root, docs = project
    _edit_config(root, lambda c: c.pop('skills'))
    assert run(root) == 0
    assert '??? abstract "Sec"' in (docs / 'unit' / 'index.md').read_text(encoding='utf-8')
    assert (docs / 'ws' / 'index.md').read_text(encoding='utf-8') == '# WS\n\nHello.\n'


def test_a_skills_page_can_use_another_syllabus_and_its_own_pdf(project):
    """Chemistry shows the same skills rubric, but its PDF carries the CH codes, not the PY ones."""
    root, docs = project
    syl = yaml.safe_load((root / 'syllabus' / 'fx.yaml').read_text(encoding='utf-8'))
    for skill in syl['skills']:
        skill['code'], skill['code12'] = skill['code'].replace('PY', 'CH'), skill['code12'].replace('PY', 'CH')
    (root / 'syllabus' / 'ch.yaml').write_text(yaml.safe_dump(syl, allow_unicode=True), encoding='utf-8')
    (docs / 'chws').mkdir()
    (docs / 'chws' / 'index.md').write_text('# WS\n\nHello.\n', encoding='utf-8')
    _edit_config(root, lambda c: c['skills']['pages'].append({'page': 'chws/index.md', 'subject': 'Chemistry', 'syllabus': 'ch', 'pdf': 'ws-ch'}))
    course = yaml.safe_load((root / 'course.yaml').read_text(encoding='utf-8'))
    course['show_outcomes'] = True
    (root / 'course.yaml').write_text(yaml.safe_dump(course, allow_unicode=True), encoding='utf-8')
    printed = {}
    publish.print_if_changed, original = (lambda html, path, hashes: printed.__setitem__(path.name, html)), publish.print_if_changed
    try:
        assert rubrics.main(['site', str(root)]) == 0
    finally:
        publish.print_if_changed = original
    assert '../downloads/rubrics/ws-ch.pdf' in (docs / 'chws' / 'index.md').read_text(encoding='utf-8')
    assert 'CH-11WS-01' in printed['ws-ch.pdf'] and 'PY-11WS-01' not in printed['ws-ch.pdf']
    assert 'PY-11WS-01' in printed['ws.pdf']


def test_a_skills_page_needs_both_syllabus_and_pdf(project):
    root, _docs = project
    _edit_config(root, lambda c: c['skills']['pages'][0].__setitem__('pdf', 'only-pdf'))
    assert run(root) != 0

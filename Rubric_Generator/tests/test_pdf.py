import hashlib

import pytest
import yaml

from builder import course as course_mod, model, publish, site
from builder.model import RubricError
from helpers import make_project, write_course, write_yaml

FRONT = {'intro': 'Read across from left to right.',
         'levels': {'emerging': 'elementary words', 'developing': 'basic words', 'competent': 'sound words',
                    'proficient': 'thorough words', 'mastery': 'extensive words', 'extending': 'beyond words'}}


def _course(root, **extra):
    make_project(root)
    write_course(root, **extra)
    return course_mod.load_course(root)


def _sheet(root):
    syllabus = yaml.safe_load((root / 'syllabus' / 'fx.yaml').read_text(encoding='utf-8'))
    return model.load_sheet(root / 'content' / 'sec.yaml', syllabus)


def test_print_html_without_front_is_unchanged(tmp_path):
    course = _course(tmp_path / 'c')
    html = site.render_print_html('Title', [_sheet(tmp_path / 'c')], course.ladder, 'intro')
    assert hashlib.sha256(html.encode('utf-8')).hexdigest() == SNAPSHOT


def test_front_page_lists_six_levels_with_captions(tmp_path):
    course = _course(tmp_path / 'c')
    html = site.render_print_html('Title', [_sheet(tmp_path / 'c')], course.ladder, 'intro', front=FRONT)
    first = html.split('<section>')[1]
    assert 'Read across from left to right.' in first and first.count('<tr>') == 7
    for item in course.ladder['levels']:
        assert f"{item['name']} ({item['grade']})" in first and item['caption'] in first
    assert 'extensive words' in first


def _pdf_course(root, topics=('content/sec.yaml',), **extra):
    return _course(root, pdfs=[{'name': 'all', 'title': 'All the rubrics', 'syllabus': 'fx', 'topics': list(topics)}], **extra)


def test_build_pdfs_writes_one_pdf_per_entry(tmp_path):
    course = _pdf_course(tmp_path / 'c', front_page=FRONT)
    printed = []
    publish.build_pdfs(course, log=lambda m: None, printer=lambda html, path, hashes: printed.append((path, html)))
    assert [p for p, _ in printed] == [tmp_path / 'c' / 'out' / 'all.pdf']
    assert 'extensive words' in printed[0][1]


def test_build_pdfs_validates_before_printing(tmp_path):
    root = tmp_path / 'c'
    course = _pdf_course(root)
    sec = yaml.safe_load((root / 'content' / 'sec.yaml').read_text(encoding='utf-8'))
    sec['levels']['competent']['knowledge'][1]['text'] = 'I cannot name a force'
    write_yaml(root / 'content' / 'sec.yaml', sec)
    printed = []
    with pytest.raises(RubricError, match='sheet sec / competent / knowledge / bullet 2'):
        publish.build_pdfs(course, log=lambda m: None, printer=lambda *a: printed.append(a))
    assert printed == []


def test_build_pdfs_missing_topic_file_names_it(tmp_path):
    course = _pdf_course(tmp_path / 'c', topics=('content/sec.yaml', 'content/nope.yaml'))
    with pytest.raises(RubricError, match='nope'):
        publish.build_pdfs(course, log=lambda m: None, printer=lambda *a: None)


def test_an_entry_with_no_sheets_yet_is_skipped(tmp_path):
    course = _pdf_course(tmp_path / 'c', topics=())
    printed, logged = [], []
    publish.build_pdfs(course, log=logged.append, printer=lambda *a: printed.append(a))
    assert printed == [] and any('all' in m and 'no sheets' in m for m in logged)


def test_build_pdfs_on_a_course_without_pdfs_is_a_named_error(tmp_path):
    with pytest.raises(RubricError, match='pdfs'):
        publish.build_pdfs(_course(tmp_path / 'c'), log=lambda m: None, printer=lambda *a: None)


SNAPSHOT = 'b0fae23400f5a0b0ae51f3f6badb3a237e965786c763c8570559cdf11c9ea4b4'  # render_print_html output before the front page existed


@pytest.mark.parametrize('topics', [None, 'content/sec.yaml'])
def test_topics_that_are_not_a_list_are_a_named_error(tmp_path, topics):
    root = tmp_path / 'c'
    make_project(root)
    write_course(root, pdfs=[{'name': 'all', 'title': 'All', 'syllabus': 'fx', 'topics': topics}])
    with pytest.raises(RubricError, match="entry 1.*topics"):
        publish.build_pdfs(course_mod.load_course(root), log=lambda m: None, printer=lambda *a: None)


def test_course_settings_hide_grades_and_captions_and_show_outcome(tmp_path):
    course = _course(tmp_path / 'c', show_grades=False, show_captions=False, show_outcomes=True)
    sheet = _sheet(tmp_path / 'c')
    html = site.render_print_html('Title', [sheet], course.ladder, 'intro', front=FRONT)
    for item in course.ladder['levels']:
        assert f"({item['grade']})" not in html and f"<small>{item['caption']}</small>" not in html
    assert 'In a word' not in html and sheet.outcome in html


def test_course_settings_must_be_true_or_false(tmp_path):
    with pytest.raises(RubricError, match='show_grades'):
        _course(tmp_path / 'c', show_grades='no')

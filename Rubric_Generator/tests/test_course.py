import pytest
import yaml

from builder import course as course_mod, site
from builder.model import RubricError
from helpers import LEVELS, make_project, write_yaml

LEVEL_ROWS = [
    {'key': 'emerging', 'name': 'Emerging', 'grade': 'E', 'caption': 'Elementary'},
    {'key': 'developing', 'name': 'Developing', 'grade': 'D', 'caption': 'Basic'},
    {'key': 'competent', 'name': 'Competent', 'grade': 'C', 'caption': 'Sound'},
    {'key': 'proficient', 'name': 'Proficient', 'grade': 'B', 'caption': 'Thorough'},
    {'key': 'mastery', 'name': 'Mastery', 'grade': 'A', 'caption': 'Extensive'},
    {'key': 'extending', 'name': 'Extending', 'grade': 'A+', 'caption': 'Beyond Stage 5'},
]


def make_course(root, levels=None, ladder=None, **extra):
    root.mkdir(parents=True, exist_ok=True)
    write_yaml(root / 'ladder.yaml', ladder or {'verbs': {'knowledge': {k: ['name'] for k in LEVELS},
                                                         'application': {k: ['use'] for k in LEVELS}}})
    data = {'name': 'Fixture Course', 'ladder': 'ladder.yaml', 'levels': LEVEL_ROWS if levels is None else levels}
    data.update(extra)
    write_yaml(root / 'course.yaml', data)
    return root


def test_load_course_merges_levels_into_ladder(tmp_path):
    course = course_mod.load_course(make_course(tmp_path / 'c'))
    assert course.name == 'Fixture Course'
    assert course.ladder['levels'][5] == {'key': 'extending', 'name': 'Extending', 'grade': 'A+', 'caption': 'Beyond Stage 5'}
    assert course.ladder['verbs']['knowledge']['emerging'] == ['name']
    assert course.front_page is None and course.site is None and course.pdfs is None


def test_missing_level_is_an_error(tmp_path):
    root = make_course(tmp_path / 'c', levels=[r for r in LEVEL_ROWS if r['key'] != 'mastery'])
    with pytest.raises(RubricError, match='mastery'):
        course_mod.load_course(root)


def test_extra_level_is_an_error(tmp_path):
    root = make_course(tmp_path / 'c', levels=LEVEL_ROWS + [{'key': 'legend', 'name': 'Legend', 'grade': 'A++', 'caption': 'x'}])
    with pytest.raises(RubricError, match='legend'):
        course_mod.load_course(root)


def test_levels_out_of_order_is_an_error(tmp_path):
    root = make_course(tmp_path / 'c', levels=[LEVEL_ROWS[1], LEVEL_ROWS[0]] + LEVEL_ROWS[2:])
    with pytest.raises(RubricError, match='order'):
        course_mod.load_course(root)


def test_a_level_missing_its_caption_is_an_error(tmp_path):
    rows = [dict(r) for r in LEVEL_ROWS]
    del rows[2]['caption']
    with pytest.raises(RubricError, match='caption'):
        course_mod.load_course(make_course(tmp_path / 'c', levels=rows))


def test_ladder_file_with_levels_is_an_error(tmp_path):
    root = make_course(tmp_path / 'c', ladder={'levels': LEVEL_ROWS, 'verbs': {'knowledge': {}, 'application': {}}})
    with pytest.raises(RubricError, match='levels'):
        course_mod.load_course(root)


def test_a_folder_without_course_yaml_is_a_named_error(tmp_path):
    with pytest.raises(RubricError, match='course.yaml'):
        course_mod.load_course(tmp_path)


def test_print_header_uses_caption(tmp_path):
    from builder import model
    course = course_mod.load_course(make_course(tmp_path / 'c'))
    definition = make_project(tmp_path / 'p')
    syllabus = yaml.safe_load((tmp_path / 'p' / 'syllabus' / 'fx.yaml').read_text(encoding='utf-8'))
    sheet = model.load_sheet(tmp_path / 'p' / definition['topics'][0], syllabus)
    html = site.render_print_html('T', [sheet], course.ladder, 'intro')
    assert 'Beyond Stage 5' in html and 'Band' not in html


def test_a_relative_course_folder_is_made_absolute(tmp_path, monkeypatch):
    make_course(tmp_path / 'c')
    monkeypatch.chdir(tmp_path)
    course = course_mod.load_course('c')
    assert course.dir.is_absolute() and course.dir == (tmp_path / 'c').resolve()


def test_ladder_terms_are_passed_through(tmp_path):
    import yaml
    from helpers import write_course
    from builder.course import load_course
    root = write_course(tmp_path / 'c')
    ladder = yaml.safe_load((root / 'ladder.yaml').read_text(encoding='utf-8'))
    ladder['terms'] = ['weak acid', 'weak force']
    (root / 'ladder.yaml').write_text(yaml.safe_dump(ladder), encoding='utf-8')
    assert load_course(root).ladder['terms'] == ['weak acid', 'weak force']

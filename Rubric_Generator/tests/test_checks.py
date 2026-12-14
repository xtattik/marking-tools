import pytest

from builder import checks, model
from helpers import SYLLABUS, deep, skill_sheet, topic_sheet, write_yaml

LADDER = model.load_ladder(model.LADDER_PATH)


def run(tmp_path, data):
    sheet = model.load_sheet(write_yaml(tmp_path / 'sheet.yaml', data), SYLLABUS)
    return checks.check_sheet(sheet, SYLLABUS, LADDER)


def with_text(data, level, row, n, text):
    data = deep(data)
    data['levels'][level][row][n]['text'] = text
    return data


def test_a_good_topic_sheet_has_no_errors_and_no_warnings(tmp_path):
    report = run(tmp_path, topic_sheet())
    assert report.errors == [] and report.warnings == []


def test_a_good_skill_sheet_has_no_errors_and_no_warnings(tmp_path):
    report = run(tmp_path, skill_sheet())
    assert report.errors == [] and report.warnings == []


@pytest.mark.parametrize('bullets', [2, 5, 0])
def test_a_cell_needs_three_or_four_bullets(tmp_path, bullets):
    data = deep(topic_sheet())
    cell = data['levels']['proficient']['application']
    data['levels']['proficient']['application'] = [dict(cell[0], text=f'I can resolve a vector {i}') for i in range(bullets)]
    report = run(tmp_path, data)
    assert report.errors == ['sheet sec / proficient / application: has %d bullets, needs 3 or 4' % bullets]


def test_four_bullets_are_fine(tmp_path):
    data = deep(topic_sheet())
    data['levels']['mastery']['knowledge'].append({'text': 'I can evaluate a fourth idea', 'covers': []})
    assert run(tmp_path, data).errors == []


def test_a_bullet_must_start_with_i_can(tmp_path):
    report = run(tmp_path, with_text(topic_sheet(), 'developing', 'knowledge', 1, 'Describe the motion'))
    assert report.errors == ['sheet sec / developing / knowledge / bullet 2: must start "I can"']


@pytest.mark.parametrize('text, word', [
    ("I can't name a force", "can't"), ('I cannot name a force', 'cannot'),
    ('I can name forces but I struggle with signs', 'struggle'),
    ('I can name a limited range of forces', 'limited'), ('I can name a Weak force', 'Weak'),
    ('I can spot an incorrect answer', 'incorrect'), ('I can fix a misconception about force', 'misconception'),
])
def test_deficit_words_are_errors(tmp_path, text, word):
    report = run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, text))
    assert any(f'deficit word "{word}"' in e and e.startswith('sheet sec / competent / knowledge / bullet 1:') for e in report.errors)


def test_a_deficit_word_inside_quotation_marks_is_allowed(tmp_path):
    text = 'I can explain what NESA means by a "limited" description of a force'
    assert not any('deficit' in e for e in run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, text)).errors)
    text = 'I can explain what NESA means by a “limited” description of a force'
    assert not any('deficit' in e for e in run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, text)).errors)


def test_a_substring_of_a_deficit_word_is_not_flagged(tmp_path):
    text = 'I can explain why the failsafe on a crane is weakly related to the unlimited supply of failures'
    assert not any('deficit' in e for e in run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, text)).errors)


def test_long_bullets_warn_at_41_words_and_fail_at_61(tmp_path):
    def sentence(words):
        return 'I can explain ' + ' '.join(['idea'] * (words - 3))

    warned = run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, sentence(41)))
    assert warned.errors == [] and warned.warnings == ['sheet sec / competent / knowledge / bullet 1: 41 words (aim for 40 or fewer)']
    ok = run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, sentence(40)))
    assert ok.warnings == []
    still_ok = run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, sentence(60)))
    assert still_ok.errors == []
    failed = run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, sentence(61)))
    assert failed.errors == ['sheet sec / competent / knowledge / bullet 1: 61 words (over 60 is a paragraph, not a bullet)']
    assert not any('41' in w or '61' in w for w in failed.warnings)


def test_identical_bullets_in_a_row_are_an_error(tmp_path):
    data = deep(topic_sheet())
    data['levels']['mastery']['application'][2]['text'] = data['levels']['competent']['application'][0]['text'].replace('idea', 'IDEA')
    report = run(tmp_path, data)
    assert report.errors == ['sheet sec / mastery / application / bullet 3: repeats the bullet at competent / application / bullet 1']


def test_a_content_point_covered_by_no_bullet_is_an_error(tmp_path):
    data = deep(topic_sheet())
    data['levels']['emerging']['knowledge'][0]['covers'] = ['sc-01']
    report = run(tmp_path, data)
    assert report.errors == ['sheet sec: content point sc-02 is not covered by any bullet ("Second point")']


def test_a_covers_tag_naming_no_content_point_is_an_error(tmp_path):
    data = deep(topic_sheet())
    data['levels']['emerging']['knowledge'][1]['covers'] = ['sc-99', 'ws1-01']
    report = run(tmp_path, data)
    assert report.errors == [
        'sheet sec / emerging / knowledge / bullet 2: covers sc-99, which is not a content point of Sec',
        'sheet sec / emerging / knowledge / bullet 2: covers ws1-01, which is not a content point of Sec']


def test_a_skill_sheet_is_checked_against_the_skills_points(tmp_path):
    data = deep(skill_sheet())
    data['levels']['emerging']['knowledge'][0]['covers'] = ['ws1-01']
    assert run(tmp_path, data).errors == ['sheet skill-a: content point ws1-02 is not covered by any bullet ("Do a again")']


def test_a_verb_listed_for_this_level_is_fine_but_one_listed_only_for_the_next_level_warns(tmp_path):
    data = with_text(topic_sheet(), 'competent', 'knowledge', 0, 'I can describe an idea about knowledge')
    assert run(tmp_path, data).warnings == []
    data = with_text(topic_sheet(), 'competent', 'knowledge', 0, 'I can justify an idea about knowledge')
    assert len(run(tmp_path, data).warnings) == 1


def test_a_verb_from_two_levels_away_warns(tmp_path):
    report = run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, 'I can derive an idea about knowledge'))
    assert report.errors == []
    assert len(report.warnings) == 1
    assert report.warnings[0].startswith('sheet sec / competent / knowledge / bullet 1: "derive" usually belongs at extending')


def test_a_verb_not_on_the_ladder_at_all_warns_to_add_it(tmp_path):
    report = run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, 'I can zorble an idea about knowledge'))
    assert report.warnings == ['sheet sec / competent / knowledge / bullet 1: new verb "zorble": add it to ladder.yaml or reword']


def test_the_ladder_is_per_row(tmp_path):
    # "calculate" is an application verb at developing; as a competent knowledge opener it is off the knowledge ladder
    report = run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, 'I can calculate an idea about knowledge'))
    assert len(report.warnings) == 1 and 'calculate' in report.warnings[0]


def test_every_message_names_the_sheet(tmp_path):
    data = deep(topic_sheet())
    data['levels']['emerging']['knowledge'][0]['text'] = 'no good'
    data['levels']['emerging']['knowledge'][1]['covers'] = ['bad']
    for message in run(tmp_path, data).errors:
        assert message.startswith('sheet sec')


@pytest.mark.parametrize('text', [
    'I can not yet explain friction.', 'I can never remember the units of force.',
    'I can only draw a diagram if someone shows me how.', 'I can rarely solve problems.',
    'I can sometimes get the right answer with lots of help.', 'I can explain nothing about friction yet.',
    'I can name the forces most of the time.', 'I can hardly ever name a force.', 'I can partly explain friction.',
])
def test_hedged_and_negative_bullets_are_errors(tmp_path, text):
    report = run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, text))
    assert any(e.startswith('sheet sec / competent / knowledge / bullet 1:') and ('hedg' in e or 'deficit' in e) for e in report.errors), report.errors


def test_only_and_not_are_fine_when_they_are_not_the_word_after_i_can(tmp_path):
    text = 'I can explain why only conservative forces do work, and why this is not true of friction'
    assert run(tmp_path, with_text(topic_sheet(), 'competent', 'knowledge', 0, text)).errors == []


@pytest.mark.parametrize('verb', ['evaluate', 'propose', 'critique'])
@pytest.mark.parametrize('level, row', [('developing', 'knowledge'), ('competent', 'knowledge'), ('developing', 'application')])
def test_top_level_verbs_warn_below_their_level(tmp_path, verb, level, row):
    report = run(tmp_path, with_text(topic_sheet(), level, row, 0, f'I can {verb} an idea about {row}'))
    assert len(report.warnings) == 1 and f'"{verb}" usually belongs at' in report.warnings[0]


@pytest.mark.parametrize('verb', ['propose', 'critique'])
def test_propose_and_critique_warn_at_competent_application_too(tmp_path, verb):
    report = run(tmp_path, with_text(topic_sheet(), 'competent', 'application', 0, f'I can {verb} an idea about application'))
    assert len(report.warnings) == 1 and verb in report.warnings[0]


def _also_syllabus():
    syl = deep(SYLLABUS)
    syl['sections'].append({'id': 'other', 'title': 'Other', 'outcome': 'PY-11-02', 'outcome_text': 'x', 'page': 'o.md',
                            'points': [{'id': 'ot-01', 'text': 'Other point'}]})
    syl['sections'][0]['also'] = ['ot-01']
    return syl


def _sheet_with(covers_first, syllabus, tmp_path):
    data = topic_sheet()
    data['levels']['emerging']['knowledge'][0]['covers'] = list(covers_first)
    return model.load_sheet(write_yaml(tmp_path / 'sec.yaml', data), syllabus)


def test_also_point_may_be_cited_without_error(tmp_path):
    syl = _also_syllabus()
    report = checks.check_sheet(_sheet_with(['sc-01', 'sc-02', 'ot-01'], syl, tmp_path), syl, LADDER)
    assert report.errors == []


def test_also_point_need_not_be_covered(tmp_path):
    syl = _also_syllabus()
    report = checks.check_sheet(_sheet_with(['sc-01', 'sc-02'], syl, tmp_path), syl, LADDER)
    assert report.errors == []


def test_home_point_still_must_be_covered(tmp_path):
    syl = _also_syllabus()
    report = checks.check_sheet(_sheet_with(['sc-01', 'ot-01'], syl, tmp_path), syl, LADDER)
    assert any('sc-02' in e for e in report.errors)


def test_unknown_also_id_in_syllabus_is_an_error():
    syl = _also_syllabus()
    syl['sections'][0]['also'] = ['zz-99']
    problems = model.validate_syllabus(syl)
    assert any('zz-99' in p and 'sec' in p for p in problems)


def test_also_pointing_at_own_section_is_an_error():
    syl = _also_syllabus()
    syl['sections'][0]['also'] = ['sc-01']
    assert any('sc-01' in p for p in model.validate_syllabus(syl))


def test_a_valid_syllabus_has_no_problems():
    assert model.validate_syllabus(_also_syllabus()) == []


def test_covers_unknown_id_names_sheet_and_bullet(tmp_path):
    syl = _also_syllabus()
    report = checks.check_sheet(_sheet_with(['sc-01', 'sc-02', 'qq-07'], syl, tmp_path), syl, LADDER)
    assert any('sheet sec / emerging / knowledge / bullet 1' in e and 'qq-07' in e for e in report.errors)


def test_syllabus_without_skills_loads_topic_sheets(tmp_path):
    syl = deep(SYLLABUS)
    del syl['skills']
    data = topic_sheet()
    del data['skills'], data['practicals']
    sheet = model.load_sheet(write_yaml(tmp_path / 'sec.yaml', data), syl)
    assert sheet.skills == [] and sheet.practicals is None
    assert checks.check_sheet(sheet, syl, LADDER).errors == []


def test_a_course_term_containing_a_deficit_word_is_allowed(tmp_path):
    """A ladder's terms (such as "weak acid") are subject vocabulary, not deficit language; the word alone still fails."""
    sheet = model.load_sheet(write_yaml(tmp_path / 'sheet.yaml', with_text(
        topic_sheet(), 'competent', 'knowledge', 0, 'I can explain why a weak acid has a higher pH than a strong acid')), SYLLABUS)
    ladder = dict(LADDER, terms=['weak acid'])
    assert not any('deficit' in e for e in checks.check_sheet(sheet, SYLLABUS, ladder).errors)
    sheet = model.load_sheet(write_yaml(tmp_path / 'sheet.yaml', with_text(
        topic_sheet(), 'competent', 'knowledge', 0, 'I can explain my weak answer')), SYLLABUS)
    assert any('deficit word "weak"' in e for e in checks.check_sheet(sheet, SYLLABUS, ladder).errors)

import rubrics
from helpers import write_course


def test_unknown_subcommand_prints_usage_and_returns_1(tmp_path, capsys):
    assert rubrics.main(['bake', str(tmp_path)]) == 1
    assert 'usage' in capsys.readouterr().err


def test_no_arguments_prints_usage_and_returns_1(capsys):
    assert rubrics.main([]) == 1
    assert 'usage' in capsys.readouterr().err


def test_course_dir_without_course_yaml_returns_1_with_message(tmp_path, capsys):
    assert rubrics.main(['site', str(tmp_path), '--no-pdf']) == 1
    err = capsys.readouterr().err
    assert 'course.yaml' in err and 'Traceback' not in err


def test_site_on_a_course_without_site_settings_is_a_named_error(tmp_path, capsys):
    write_course(tmp_path)
    assert rubrics.main(['site', str(tmp_path), '--no-pdf']) == 1
    assert 'site' in capsys.readouterr().err


def test_pdf_on_a_course_without_pdfs_returns_1_with_message(tmp_path, capsys):
    write_course(tmp_path)
    assert rubrics.main(['pdf', str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert 'pdfs' in err and 'Traceback' not in err

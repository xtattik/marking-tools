"""Check and publish a course's outcome rubrics.

    python rubrics.py site <course folder> [--no-pdf]     website blocks (and PDFs) from course.yaml's site settings
    python rubrics.py pdf <course folder>                 PDFs only, from course.yaml's pdfs list
    python rubrics.py workbook <course folder> <name>     the Excel workbook defined in <course folder>/workbooks/<name>.yaml
    python rubrics.py library <course folder> [out folder] rubric library files for the Rubric Tool Suite and marks database
                                                          (default out folder: <course folder>/out/library)
"""
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from builder import course as course_mod, library, publish, workbook  # noqa: E402
from builder.model import RubricError  # noqa: E402

USAGE = ('usage: rubrics.py site <course folder> [--no-pdf] | pdf <course folder> | workbook <course folder> <name>'
         ' | library <course folder> [out folder]')


def _workbook(course, name):
    definition_path = course.dir / 'workbooks' / f'{name}.yaml'
    if not definition_path.exists():
        print(f"no workbook definition called '{name}' (looked for {definition_path})", file=sys.stderr)
        return 1
    definition = yaml.safe_load(definition_path.read_text(encoding='utf-8'))
    if not isinstance(definition, dict):
        print(f'could not build {name}: {definition_path.name} must be a mapping with title, syllabus, skills and topics', file=sys.stderr)
        return 1
    try:
        path = workbook.build_workbook(definition, course.dir, course.dir / 'out', log=lambda m: print('warning:', m), ladder=course.ladder)
    except PermissionError as error:
        print(f'could not write the workbook for {name}: {error} (is it open in Excel? close it and try again)', file=sys.stderr)
        return 1
    print(path)
    return 0


def main(argv):
    argv = list(argv)
    command = argv[0] if argv else None
    if (command not in ('site', 'pdf', 'workbook', 'library') or len(argv) < 2 or (command == 'workbook' and len(argv) != 3)
            or (command == 'library' and len(argv) > 3)):
        print(USAGE, file=sys.stderr)
        return 1
    try:
        course = course_mod.load_course(Path(argv[1]))
        if command == 'workbook':
            return _workbook(course, argv[2])
        if command == 'library':
            library.build_library(course, argv[2] if len(argv) == 3 else None, log=print)
            return 0
        if command == 'site':
            publish.build_site(course, pdf='--no-pdf' not in argv[2:], log=print)
        else:
            publish.build_pdfs(course, log=print)
    except RubricError as error:
        print(error, file=sys.stderr)
        return 1
    except PermissionError as error:
        print(f'could not write a file: {error} (is a PDF open in a viewer? close it and try again)', file=sys.stderr)
        return 1
    except (OSError, KeyError, yaml.YAMLError, subprocess.SubprocessError) as error:
        print(f'could not publish the rubrics: {error!r}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))

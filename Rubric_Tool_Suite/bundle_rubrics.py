"""Ship rubric sets inside the Rubric Tool Suite, so it works on first open with no Update rubrics step.

    python bundle_rubrics.py <folder of rubric library .json files>

Writes program/rubrics/library.js. The Suite installs any bundled set that a browser does not have yet;
teachers still get newer versions through Update rubrics.
"""
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent / 'program' / 'rubrics' / 'library.js'


def main(argv):
    if len(argv) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 1
    sets = []
    for path in sorted(Path(argv[0]).glob('*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        if data.get('format') == 'rubric-library':
            sets.append(data)
            print(f"bundled {data['name']} (version {data['version']})")
    if not sets:
        print(f'no rubric library files in {argv[0]}', file=sys.stderr)
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text('window.RUBRIC_LIBRARY_BUNDLE = ' + json.dumps(sets, ensure_ascii=False) + ';\n', encoding='utf-8', newline='\n')
    print(f'wrote {OUT}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

# Rubric Generator

Checks and publishes outcome rubrics for any course. Each course folder (for example `Senior_Science_Site/rubrics`, `DIT_Rubrics`) holds a `course.yaml`, its own `ladder.yaml`, `syllabus/` and `content/`; this folder holds only the code.

Set up once: `python -m venv venv` then `venv/Scripts/python.exe -m pip install -r requirements.txt`. Run the tests with `venv/Scripts/python.exe -m pytest -q`.

## Rubric library (for the Rubric Tool Suite and UDL Marks DB)

`python rubrics.py library <course folder> [out folder]` checks every sheet the course publishes, then writes one JSON file per rubric set into `<course folder>/out/library` (or the folder you name):

- a subject at one stage, for example `science-stage-4.json`, or one Stage 6 year, for example `physics-year-11.json` (Stage 6 skills are included in each year with that year's codes);
- each file holds outcomes → topics (one per rubric sheet) → Knowledge / Application → six levels of "I can" bullets, plus the level names, grades and 16-point scores;
- `version` changes only when the rubric text changes, so the tools can tell a new version from the same one.

Copy the files into the shared rubrics folder; teachers then press **Update rubrics**. Topic keys are the sheet ids: once marks exist, never rename a sheet file's `sheet:` id.

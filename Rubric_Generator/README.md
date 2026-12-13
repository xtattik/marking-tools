# Rubric Generator

Checks and publishes outcome rubrics for any course. Each course folder (for example `Senior_Science_Site/rubrics`, `DIT_Rubrics`) holds a `course.yaml`, its own `ladder.yaml`, `syllabus/` and `content/`; this folder holds only the code.

Set up once: `python -m venv venv` then `venv/Scripts/python.exe -m pip install -r requirements.txt`. Run the tests with `venv/Scripts/python.exe -m pytest -q`.

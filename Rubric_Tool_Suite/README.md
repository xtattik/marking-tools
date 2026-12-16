# Rubric Tool Suite

One tool to make assessment rubrics, mark students and export the results. It replaces the Rubric Builder, the Rubric Marking Tool and the Advanced tool's custom AI server option.

Double-click `Open Rubric Tool Suite.bat` (or open `program/index.html` in Edge or Chrome). Nothing is installed and no internet is needed. Everything is saved in this browser on this computer as you work; use **Settings > Download backup** to move it.

## The pages

| Page | What it does |
| --- | --- |
| **Rubrics** | **Update rubrics**: choose the shared rubrics folder (or the zip SharePoint downloads). New and changed rubric sets install; unchanged ones are left alone. |
| **Classes** | Import the class list CSV exported from the marks database, so names and student numbers always match. Columns: `student_id, first_name, last_name, year_group, subject, class_code`. |
| **Assessments** | Make an assessment: title and date, then tick Knowledge and/or Application for any topics, from one rubric set or several. Optionally rename a criterion for Canvas. Print the rubric, export it to Canvas (simple or ranged), or export the marks for the database. |
| **Mark** | Choose the assessment, then the class (any class, switch at any time), then a student from the list. Click a level (Emerging to Extending) and −/=/+ for each criterion. A feedback comment is written from the marks; edit it, copy it, or copy an AI prompt. **Save result** adds the student to *Ready to export*; editing a saved result means saving it again. |
| **Settings** | Backup and restore. **Advanced**: an AI server address (OpenAI chat format, default `http://127.0.0.1:8080/v1/chat/completions`, as llama.cpp's llama-server uses) to show a **Write with AI** button when marking. |

## How marks are kept

Every mark is stored against the rubric set, outcome code, topic key and Knowledge/Application, on the 16-point scale (Emerging 1–3 … Mastery 13–15, Extending 16; −/=/+ pick the low, middle or high score). However an assessment's rubric was put together, results group back under outcome → topic → Knowledge/Application in the marks database.

**Export marks for the database** writes one CSV row per student per criterion (with the evidence note and the comment). Put it in the marks inbox folder; the database imports it and skips anything it already has.

## Shipping rubrics with the tool

`python bundle_rubrics.py <folder of rubric .json files>` writes `program/rubrics/library.js`, so a copy given to someone works on first open. The rubric files come from `Rubric_Generator` (`rubrics.py library <course folder>`).

## AI servers

The browser talks to the AI server directly, so the server must allow browser requests (CORS). llama.cpp's `llama-server` and LM Studio do by default; Ollama needs `OLLAMA_ORIGINS=*`. Student first names are sent to that server, so use one on your own computer or network.

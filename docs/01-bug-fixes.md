# Phase 1: Bug fixes

The class demo was tested with each supported file type. These problems were found and fixed.

| # | Problem | Cause | Fix | File |
|---|---|---|---|---|
| 1 | PDF upload crashed | `PyPDFLoader` was used but not imported | Added the import | `app.py` |
| 2 | Error messages crashed the page | `page({"error": ...})` passed a dictionary to a function that takes named values | Changed to `page(error=...)` in three places | `app.py` |
| 3 | DOCX upload crashed | DOCX was read as plain text | Added `Docx2txtLoader` | `app.py`, `requirements.txt` |
| 4 | DOC was offered but rejected | The page and the code had different lists | Removed DOC and added MD to the page | `index.html` |
| 5 | The Gemini model may not work with new keys | Google limits the 2.5 models to earlier users | Model name is now a setting, `GEMINI_MODEL` | `app.py`, `.env.example` |
| 6 | The API key could leak | `.env` was copied into the Docker image, and there was no `.gitignore` | Added `.gitignore` and `.dockerignore`; Docker copies only the app files | `Dockerfile` |
| 7 | Debug mode was always on | `debug=True` in the code | Removed | `app.py` |
| 8 | A `</div>` tag was missing | HTML mistake | Added the tag | `index.html` |

## How to run (Windows)

```bat
cd app
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python app.py
```

Add the Gemini key to `.env` before the last command, then open http://localhost:5000.

## Known limits, planned for the enhancement phase

- Documents are kept in memory and are lost when the app restarts.
- Excel files are not supported.
- Answers do not show their sources.

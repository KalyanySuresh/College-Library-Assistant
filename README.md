# ASIET Library Assistant

A dark-themed Flask app for searching the 12 supplied ASIET department book lists. Search and chat responses use only records in `ASIET_Recommended_Books/`; the app does not provide stock, location, or borrowing information.

## Run locally

```bash
python3 -m pip install -r requirements.txt
python3 library.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The server reads the `Recommended Books` sheet from each expected workbook at startup and reports an error if a file or required column is missing.

## Search API

- `GET /api/search?q=python&department=CSE` searches titles, authors, subjects, publishers, editions, ISBNs, book types, book numbers, and departments.
- `POST /api/chat` accepts JSON such as `{"message":"Find books by Herbert Schildt"}`.
- `GET /api/departments` returns the department names in the knowledge base.

The records are recommendations only. A value of `Not verified` is shown as-is and is never inferred.

## Tests

```bash
python3 -m unittest discover -s tests
```

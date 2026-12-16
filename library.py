import logging
import re
from pathlib import Path

import pandas as pd
from flask import Flask, jsonify, render_template, request
from rapidfuzz import fuzz


DATA_FOLDER = Path(__file__).parent / "ASIET_Recommended_Books"
REQUIRED_COLUMNS = (
    "Book Number",
    "Book Title",
    "Author Name",
    "Subject / Specialization",
    "Publisher",
    "Edition",
    "ISBN",
    "Book Type",
)

DEPARTMENTS = {
    "ASIET_CSE_Books.xlsx": "CSE",
    "ASIET_AI_Data_Science_Books.xlsx": "AI & Data Science",
    "ASIET_CSE_Data_Science_Books.xlsx": "CSE (Data Science)",
    "ASIET_ECE_Books.xlsx": "ECE",
    "ASIET_Electronics_Biomedical_Books.xlsx": "Electronics & Biomedical",
    "ASIET_EEE_Books.xlsx": "EEE",
    "ASIET_Mechanical_Books.xlsx": "Mechanical",
    "ASIET_Civil_Books.xlsx": "Civil",
    "ASIET_Robotics_Automation_Books.xlsx": "Robotics & Automation",
    "ASIET_MBA_Books.xlsx": "MBA",
    "ASIET_MCA_Books.xlsx": "MCA",
    "ASIET_Basic_Science_Humanities_Books.xlsx": "Basic Science & Humanities",
}

DEPARTMENT_ALIASES = {
    "CSE (Data Science)": (
        "cse (data science)",
        "cse data science",
        "computer science and engineering (data science)",
    ),
    "AI & Data Science": (
        "ai",
        "ai & data science",
        "ai and data science",
        "artificial intelligence and data science",
    ),
    "Electronics & Biomedical": (
        "electronics & biomedical",
        "electronics and biomedical",
    ),
    "Robotics & Automation": ("robotics & automation", "robotics and automation"),
    "Basic Science & Humanities": (
        "basic science & humanities",
        "basic science and humanities",
    ),
    "CSE": ("cse", "computer science and engineering"),
    "ECE": ("ece", "electronics and communication engineering"),
    "EEE": ("eee", "electrical and electronics engineering"),
    "Mechanical": ("mechanical engineering",),
    "Civil": ("civil engineering",),
    "MBA": ("mba",),
    "MCA": ("mca",),
}

STOP_WORDS = {
    "a", "all", "an", "and", "are", "about", "available", "by", "can", "department",
    "departments", "dept", "do", "explore", "for", "from", "give", "help", "in", "is", "list", "me", "on", "to",
    "of", "please", "related", "show", "the", "what", "which", "who", "with", "written",
    "book", "books", "find", "search", "published", "author", "publisher", "have", "has",
    "learning", "suggest",
}

SEARCH_FIELDS = (
    "Book Number",
    "Book Title",
    "Author Name",
    "Subject / Specialization",
    "Publisher",
    "Edition",
    "ISBN",
    "Book Type",
)
RELATED_TERMS = {
    "coding": ("programming",),
    "ml": ("machine learning",),
}

SUGGESTED_QUESTIONS = (
    "Show me Python books",
    "Find books by Herbert Schildt",
    "Search Data Structures",
    "Find books published by Pearson",
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _clean_value(value):
    if pd.isna(value):
        return "Not verified"
    value = str(value).strip()
    return value if value and value.lower() != "nan" else "Not verified"


def load_books():
    """Load and validate every department workbook as the sole book source."""
    all_books = []
    for filename, department in DEPARTMENTS.items():
        file_path = DATA_FOLDER / filename
        if not file_path.is_file():
            raise FileNotFoundError(f"Required library workbook is missing: {file_path}")

        frame = pd.read_excel(file_path, sheet_name="Recommended Books")
        missing_columns = set(REQUIRED_COLUMNS) - set(frame.columns)
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"{filename} is missing required columns: {missing}")

        frame = frame.loc[:, REQUIRED_COLUMNS].copy()
        for column in REQUIRED_COLUMNS:
            frame[column] = frame[column].map(_clean_value)
        frame["Department"] = department
        all_books.extend(frame.to_dict(orient="records"))

    if not all_books:
        raise RuntimeError("The library workbooks contain no book records.")
    return all_books


def _normalize(value):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(value).lower())).strip()


def detect_department(query):
    normalized_query = _normalize(query)
    aliases = sorted(
        (
            (_normalize(alias), department)
            for department, names in DEPARTMENT_ALIASES.items()
            for alias in names
        ),
        key=lambda item: len(item[0]),
        reverse=True,
    )
    for normalized_alias, department in aliases:
        if re.search(rf"(?:^| ){re.escape(normalized_alias)}(?:$| )", normalized_query):
            return department
    return None


def _query_terms(query, department):
    remaining = _normalize(query)
    if department:
        aliases = sorted(
            (_normalize(alias) for alias in DEPARTMENT_ALIASES[department]),
            key=len,
            reverse=True,
        )
        for alias in aliases:
            remaining = re.sub(rf"(?:^| ){re.escape(alias)}(?:$| )", " ", remaining)
    return [
        term
        for term in remaining.split()
        if term not in STOP_WORDS and len(term) > 1
    ]


def _explicit_field_query(query):
    publisher_match = re.search(r"\b(?:published\s+by|publisher)\s+(.+)$", query, re.IGNORECASE)
    if publisher_match:
        return "Publisher", publisher_match.group(1).strip()

    author_match = re.search(r"\b(?:written|authored)\s+by\s+(.+)$|\bby\s+(.+)$", query, re.IGNORECASE)
    if author_match:
        phrase = (author_match.group(1) or author_match.group(2)).strip()
        phrase = re.sub(r"^author\s+", "", phrase, flags=re.IGNORECASE)
        if phrase and phrase.lower() not in {"author", "department"}:
            return "Author Name", phrase
    return None, None


def _field_contains_terms(value, query):
    available_words = _normalize(value).split()
    query_words = _normalize(query).split()
    return bool(query_words) and all(
        word in available_words
        or (
            len(word) >= 4
            and max((fuzz.ratio(word, candidate) for candidate in available_words), default=0) >= 84
        )
        for word in query_words
    )


def _score_book(book, terms, query):
    fields = {
        key: _normalize(book.get(key, ""))
        for key in SEARCH_FIELDS
        if book.get(key) != "Not verified"
    }
    all_text = " ".join(fields.values())
    score = 0

    normalized_query = _normalize(query)
    if len(normalized_query) > 2 and any(
        normalized_query in text for text in fields.values()
    ):
        score += 80

    matched_terms = 0
    for term in terms:
        best = 0
        related_terms = (term, *RELATED_TERMS.get(term, ()))
        for field, text in fields.items():
            field_weight = 3 if field in {"Book Title", "Author Name"} else 2
            for candidate in related_terms:
                normalized_candidate = _normalize(candidate)
                if f" {normalized_candidate} " in f" {text} ":
                    best = max(best, 100 + field_weight)
                elif len(candidate) >= 4:
                    similarity = max(
                        (
                            fuzz.ratio(candidate, word)
                            for word in text.split()
                        ),
                        default=0,
                    )
                    if similarity >= 84:
                        best = max(best, similarity)
        if best:
            matched_terms += 1
            score += best

    if terms and matched_terms < len(terms):
        return 0
    return score if score else (1 if not terms else 0)


def search_books(query, books, department=None, limit=None):
    query = query.strip()
    detected_department = detect_department(query)
    department = department or detected_department
    field_name, field_query = _explicit_field_query(query)
    terms = _query_terms(query, detected_department)

    if not terms and not department and not field_query:
        return []

    scored = []
    for index, book in enumerate(books):
        if department and book["Department"] != department:
            continue
        if field_query and not _field_contains_terms(book.get(field_name, ""), field_query):
            continue
        score = _score_book(book, terms, query)
        if score:
            scored.append((score, index, book))

    scored.sort(key=lambda result: (-result[0], result[1]))
    matches = [book for _, _, book in scored]
    return matches[:limit] if limit is not None else matches


def _department_query(query):
    normalized = _normalize(query)
    return normalized in {
        "department",
        "departments",
        "all departments",
        "show departments",
        "show all departments",
        "list departments",
        "explore departments",
        "find books by department",
        "show books by department",
        "books by department",
    }


def create_app():
    app = Flask(__name__)
    app.config["JSON_AS_ASCII"] = False
    try:
        books = load_books()
        database_error = None
        logger.info("Loaded %s recommended book records across %s departments.", len(books), len(DEPARTMENTS))
    except Exception as error:
        books = []
        database_error = str(error)
        logger.exception("Could not load the ASIET library database.")

    app.extensions["library_books"] = books
    app.extensions["library_database_error"] = database_error

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            departments=list(DEPARTMENTS.values()),
            book_count=len(books),
            database_error=database_error,
        )

    @app.get("/api/departments")
    def departments():
        return jsonify({"departments": list(DEPARTMENTS.values())})

    @app.get("/api/search")
    def search():
        if database_error:
            return jsonify({"error": f"Library database could not be loaded: {database_error}"}), 503
        query = request.args.get("q", "").strip()
        department = request.args.get("department", "").strip() or None
        if department and department not in DEPARTMENTS.values():
            return jsonify({"error": "Select a department from the available list."}), 400
        results = search_books(query, books, department=department)
        return jsonify({"count": len(results), "books": results[:100]})

    @app.post("/api/chat")
    def chat():
        if database_error:
            return jsonify({"error": f"Library database could not be loaded: {database_error}"}), 503
        payload = request.get_json(silent=True) or {}
        query = str(payload.get("message", "")).strip()
        department = str(payload.get("department", "")).strip() or None
        if not query and not department:
            return jsonify({"error": "Enter a book title, author, subject, publisher, or department."}), 400
        if department and department not in DEPARTMENTS.values():
            return jsonify({"error": "Select a department from the available list."}), 400

        if _department_query(query):
            return jsonify({
                "message": "Here are the departments covered by the recommended book database.",
                "departments": list(DEPARTMENTS.values()),
                "count": 0,
                "books": [],
                "suggestions": SUGGESTED_QUESTIONS,
            })

        detected_department = detect_department(query)
        terms = _query_terms(query, detected_department)
        if not terms and not department and not detected_department:
            return jsonify({
                "message": "What would you like to discover? Try a book title, author, subject, publisher, or department.",
                "clarification": True,
                "count": 0,
                "books": [],
                "suggestions": SUGGESTED_QUESTIONS,
            })

        results = search_books(query, books, department=department)
        if not results:
            message = (
                "I couldn't find a matching recommendation in the supplied database. "
                "Try another title, author, subject, publisher, or department."
            )
        else:
            departments_found = list(dict.fromkeys(book["Department"] for book in results))
            if len(departments_found) == 1:
                message = f"I found {len(results)} matching recommendation(s) in {departments_found[0]}."
            else:
                message = f"I found {len(results)} matching recommendation(s) across {len(departments_found)} departments."

        return jsonify({
            "message": message,
            "count": len(results),
            "books": results[:100],
            "suggestions": SUGGESTED_QUESTIONS,
        })

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)

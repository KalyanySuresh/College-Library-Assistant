import unittest
from pathlib import Path
from unittest.mock import patch

import library


class LibrarySearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.books = library.load_books()

    def test_loads_all_uploaded_department_records(self):
        self.assertEqual(len(self.books), 360)
        self.assertEqual(
            {book["Department"] for book in self.books},
            set(library.DEPARTMENTS.values()),
        )
        self.assertTrue(all(set(library.REQUIRED_COLUMNS).issubset(book) for book in self.books))

    def test_searches_titles_and_fuzzy_spelling(self):
        results = library.search_books("Python", self.books)
        self.assertTrue(results)
        self.assertTrue(
            all(
                "python" in f'{book["Book Title"]} {book["Subject / Specialization"]}'.lower()
                for book in results
            )
        )
        self.assertTrue(library.search_books("Pythn", self.books))

    def test_related_terms_expand_only_to_present_book_fields(self):
        coding_results = library.search_books("coding books", self.books)
        self.assertTrue(coding_results)
        self.assertTrue(
            all(
                "programming" in f'{book["Book Title"]} {book["Subject / Specialization"]}'.lower()
                for book in coding_results
            )
        )
        self.assertTrue(library.search_books("Explore programming books", self.books))

    def test_filters_by_author_and_department(self):
        author_results = library.search_books("Find books written by Herbert Schildt", self.books)
        self.assertTrue(author_results)
        self.assertTrue(all("Herbert Schildt" in book["Author Name"] for book in author_results))

        department_results = library.search_books("Which books are in CSE?", self.books)
        self.assertEqual(len(department_results), 30)
        self.assertTrue(all(book["Department"] == "CSE" for book in department_results))

    def test_department_question_returns_robotics_records(self):
        results = library.search_books(
            "Which department has books about robotics?", self.books
        )
        self.assertTrue(results)
        self.assertEqual(
            {book["Department"] for book in results},
            {"Robotics & Automation"},
        )
        self.assertTrue(all(
            "robot" in f'{book["Book Title"]} {book["Subject / Specialization"]}'.lower()
            for book in results
        ))

    def test_subject_and_publisher_queries_match_their_fields(self):
        data_structure_results = library.search_books("Show books related to Data Structures", self.books)
        self.assertTrue(data_structure_results)
        self.assertTrue(all(
            "data structure" in f'{book["Book Title"]} {book["Subject / Specialization"]}'.lower()
            for book in data_structure_results
        ))

        publisher_results = library.search_books("Find books published by Pearson", self.books)
        self.assertTrue(publisher_results)
        self.assertTrue(all(book["Publisher"] == "Pearson" for book in publisher_results))

    def test_not_verified_values_are_preserved(self):
        self.assertTrue(
            any(book["Edition"] == "Not verified" for book in self.books)
        )


class LibraryApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = library.app.test_client()

    def test_homepage_and_department_list(self):
        homepage = self.client.get("/")
        self.assertEqual(homepage.status_code, 200)
        self.assertIn(b"ASIET Library Assistant", homepage.data)
        self.assertIn(b"Hello! How can I help you explore the library today?", homepage.data)

        departments = self.client.get("/api/departments")
        self.assertEqual(departments.status_code, 200)
        self.assertEqual(len(departments.json["departments"]), 12)

    def test_search_and_chat_return_database_records(self):
        search = self.client.get("/api/search?q=Python")
        self.assertEqual(search.status_code, 200)
        self.assertGreater(search.json["count"], 0)
        self.assertEqual(search.json["count"], len(search.json["books"]))

        chat = self.client.post("/api/chat", json={"message": "Find books by Herbert Schildt"})
        self.assertEqual(chat.status_code, 200)
        self.assertTrue(all("Herbert Schildt" in book["Author Name"] for book in chat.json["books"]))

    def test_rejects_invalid_department_and_empty_chat(self):
        invalid_department = self.client.get("/api/search?department=Unknown")
        self.assertEqual(invalid_department.status_code, 400)
        empty_chat = self.client.post("/api/chat", json={"message": ""})
        self.assertEqual(empty_chat.status_code, 400)

    def test_ambiguous_request_asks_for_clarification(self):
        response = self.client.post("/api/chat", json={"message": "Search by author"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["clarification"])
        self.assertFalse(response.json["books"])

    def test_database_load_failure_is_reported_by_the_api(self):
        with patch.object(library, "DATA_FOLDER", Path("/missing-library-data")):
            client = library.create_app().test_client()
        response = client.get("/api/search?q=Python")
        self.assertEqual(response.status_code, 503)
        self.assertIn("database could not be loaded", response.json["error"])


if __name__ == "__main__":
    unittest.main()

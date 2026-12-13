from django.urls import reverse
from rest_framework import status

from library.models import Book, Copy
from library.tests.helpers import LibraryTestCase, create_copy

VALID_ISBN = "9780306406157"


class CatalogAccessTests(LibraryTestCase):
    def book_data(self, **overrides) -> dict:
        return {
            "title": "The Cyberiad",
            "isbn": VALID_ISBN,
            "published_year": 1965,
            "author": self.author.pk,
            "genres": [self.genre.pk],
        } | overrides

    def test_unauthenticated_list_returns_401(self):
        response = self.client.get(reverse("book-list"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_member_lists_books_with_pagination(self):
        self.login(self.member)

        response = self.client.get(reverse("book-list"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["available_copies"], 1)

    def test_member_cannot_create_book(self):
        self.login(self.member)

        response = self.client.post(
            reverse("book-list"), self.book_data(), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_librarian_creates_book(self):
        self.login(self.librarian)

        response = self.client.post(
            reverse("book-list"), self.book_data(), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["available_copies"], 0)

    def test_invalid_book_returns_400(self):
        self.login(self.librarian)

        response = self.client.post(
            reverse("book-list"),
            self.book_data(isbn="9780306406158"),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("isbn", response.data)

    def test_missing_book_returns_404(self):
        self.login(self.member)

        response = self.client.get(reverse("book-detail", args=[999]))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_member_cannot_update_genre(self):
        self.login(self.member)

        response = self.client.patch(
            reverse("genre-detail", args=[self.genre.pk]), {"name": "SF"}
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_librarian_deletes_genre(self):
        self.login(self.librarian)

        response = self.client.delete(
            reverse("genre-detail", args=[self.genre.pk])
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_deleting_author_with_books_returns_409(self):
        self.login(self.librarian)

        response = self.client.delete(
            reverse("author-detail", args=[self.author.pk])
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_member_cannot_add_copy(self):
        self.login(self.member)

        response = self.client.post(
            reverse("copy-list"),
            {"book": self.book.pk, "inventory_code": "SOL-2"},
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_librarian_adds_copy(self):
        self.login(self.librarian)

        response = self.client.post(
            reverse("copy-list"),
            {"book": self.book.pk, "inventory_code": "sol-2"},
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["inventory_code"], "SOL-2")


class BookFilteringTests(LibraryTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.other_book = Book.objects.create(
            title="The Cyberiad",
            isbn=VALID_ISBN,
            published_year=1965,
            author=cls.author,
        )
        create_copy(cls.other_book, "CYB-1", status=Copy.Status.WITHDRAWN)

    def setUp(self):
        self.login(self.member)

    def titles(self, **params) -> list[str]:
        response = self.client.get(reverse("book-list"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [book["title"] for book in response.data["results"]]

    def test_filter_by_genre(self):
        self.assertEqual(self.titles(genres=self.genre.pk), ["Solaris"])

    def test_filter_by_published_year_range(self):
        self.assertEqual(self.titles(published_after=1962), ["The Cyberiad"])

    def test_filter_by_availability(self):
        self.assertEqual(self.titles(available="true"), ["Solaris"])
        self.assertEqual(self.titles(available="false"), ["The Cyberiad"])

    def test_search_by_title(self):
        self.assertEqual(self.titles(search="cyber"), ["The Cyberiad"])

    def test_ordering(self):
        self.assertEqual(
            self.titles(ordering="-published_year"),
            ["The Cyberiad", "Solaris"],
        )

    def test_page_size_parameter(self):
        response = self.client.get(reverse("book-list"), {"page_size": 1})

        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertIsNotNone(response.data["next"])

    def test_filter_copies_by_status(self):
        self.login(self.librarian)

        response = self.client.get(
            reverse("copy-list"), {"status": Copy.Status.WITHDRAWN}
        )

        codes = [copy["inventory_code"] for copy in response.data["results"]]
        self.assertEqual(codes, ["CYB-1"])


class CopyVisibilityTests(LibraryTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.withdrawn = create_copy(
            cls.book, "SOL-9", status=Copy.Status.WITHDRAWN
        )

    def copy_codes(self) -> list[str]:
        response = self.client.get(reverse("copy-list"))
        return [copy["inventory_code"] for copy in response.data["results"]]

    def test_member_does_not_see_withdrawn_copies(self):
        self.login(self.member)

        self.assertEqual(self.copy_codes(), ["SOL-1"])

    def test_member_gets_404_for_withdrawn_copy(self):
        self.login(self.member)

        response = self.client.get(
            reverse("copy-detail", args=[self.withdrawn.pk])
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_librarian_sees_withdrawn_copies(self):
        self.login(self.librarian)

        self.assertEqual(self.copy_codes(), ["SOL-1", "SOL-9"])


class BookRepresentationTests(LibraryTestCase):
    def setUp(self):
        self.login(self.member)

    def test_list_uses_light_serializer(self):
        response = self.client.get(reverse("book-list"))

        book = response.data["results"][0]
        self.assertEqual(
            set(book),
            {
                "id",
                "title",
                "author_name",
                "published_year",
                "available_copies",
            },
        )

    def test_detail_nests_author_and_genres(self):
        response = self.client.get(reverse("book-detail", args=[self.book.pk]))

        self.assertEqual(response.data["author"], self.author.pk)
        self.assertEqual(response.data["author_detail"]["last_name"], "Lem")
        self.assertEqual(
            response.data["genre_details"],
            [{"id": self.genre.pk, "name": "Science fiction"}],
        )

    def test_copy_shows_book_title(self):
        response = self.client.get(reverse("copy-detail", args=[self.copy.pk]))

        self.assertEqual(response.data["book_title"], "Solaris")


class BookListPageTests(LibraryTestCase):
    def test_public_html_catalog(self):
        response = self.client.get(reverse("book-list-page"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTemplateUsed(response, "library/base.html")
        self.assertContains(response, "Solaris")
        self.assertContains(response, "1 available copy")

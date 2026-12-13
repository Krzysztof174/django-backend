from datetime import timedelta

from django.utils import timezone

from library.models import LOAN_PERIOD_DAYS, MAX_LOAN_DAYS, Copy
from library.serializers import (
    AuthorSerializer,
    BookSerializer,
    CopySerializer,
    GenreSerializer,
    LoanSerializer,
)
from library.tests.helpers import (
    LibraryTestCase,
    create_copy,
    create_loan,
    create_member,
    create_overdue_loan,
    mark_returned,
    request_context,
)

VALID_ISBN = "9780306406157"
INVALID_CHECK_DIGIT_ISBN = "9780306406158"


class AuthorSerializerTests(LibraryTestCase):
    def test_birth_year_cannot_be_after_earliest_book(self):
        serializer = AuthorSerializer(
            self.author, data={"birth_year": 1970}, partial=True
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("birth_year", serializer.errors)

    def test_birth_year_before_earliest_book_is_accepted(self):
        serializer = AuthorSerializer(
            self.author, data={"birth_year": 1920}, partial=True
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)


class GenreSerializerTests(LibraryTestCase):
    def test_name_is_unique_ignoring_case(self):
        serializer = GenreSerializer(data={"name": "science FICTION"})

        self.assertFalse(serializer.is_valid())
        self.assertIn("name", serializer.errors)

    def test_name_is_trimmed(self):
        serializer = GenreSerializer(data={"name": "  Horror  "})

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.save().name, "Horror")


class BookSerializerTests(LibraryTestCase):
    def book_data(self, **overrides) -> dict:
        return {
            "title": "The Cyberiad",
            "isbn": VALID_ISBN,
            "published_year": 1965,
            "author": self.author.pk,
            "genres": [self.genre.pk],
        } | overrides

    def test_valid_book_is_created(self):
        serializer = BookSerializer(data=self.book_data())

        self.assertTrue(serializer.is_valid(), serializer.errors)
        book = serializer.save()
        self.assertEqual(list(book.genres.all()), [self.genre])

    def test_representation_includes_author_name_and_copies(self):
        data = BookSerializer(self.book).data

        self.assertEqual(data["author_name"], "Stanislaw Lem")
        self.assertEqual(data["available_copies"], 1)

    def test_isbn_check_digit_is_validated(self):
        serializer = BookSerializer(
            data=self.book_data(isbn=INVALID_CHECK_DIGIT_ISBN)
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("isbn", serializer.errors)

    def test_isbn_format_is_validated(self):
        serializer = BookSerializer(data=self.book_data(isbn="12345"))

        self.assertFalse(serializer.is_valid())
        self.assertIn("isbn", serializer.errors)

    def test_book_cannot_be_published_before_author_birth(self):
        serializer = BookSerializer(data=self.book_data(published_year=1900))

        self.assertFalse(serializer.is_valid())
        self.assertIn("published_year", serializer.errors)

    def test_partial_update_checks_existing_author(self):
        serializer = BookSerializer(
            self.book, data={"published_year": 1910}, partial=True
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("published_year", serializer.errors)


class CopySerializerTests(LibraryTestCase):
    def test_inventory_code_is_uppercased(self):
        serializer = CopySerializer(
            data={"book": self.book.pk, "inventory_code": " sol-2 "}
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.save().inventory_code, "SOL-2")

    def test_inventory_code_is_unique_ignoring_case(self):
        serializer = CopySerializer(
            data={"book": self.book.pk, "inventory_code": "sol-1"}
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("inventory_code", serializer.errors)

    def test_status_cannot_be_set_to_borrowed_manually(self):
        serializer = CopySerializer(
            self.copy, data={"status": Copy.Status.BORROWED}, partial=True
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors)

    def test_copy_on_loan_cannot_change_status(self):
        create_loan(self.copy, self.member)
        serializer = CopySerializer(
            self.copy, data={"status": Copy.Status.WITHDRAWN}, partial=True
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors)

    def test_available_copy_can_be_withdrawn(self):
        serializer = CopySerializer(
            self.copy, data={"status": Copy.Status.WITHDRAWN}, partial=True
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)


class LoanSerializerCreateTests(LibraryTestCase):
    def borrow(self, **data) -> LoanSerializer:
        return LoanSerializer(
            data={"copy": self.copy.pk} | data,
            context=request_context(self.member),
        )

    def test_borrowing_creates_loan_and_marks_copy(self):
        serializer = self.borrow()

        self.assertTrue(serializer.is_valid(), serializer.errors)
        loan = serializer.save(borrower=self.member)
        self.copy.refresh_from_db()
        self.assertEqual(loan.borrower, self.member)
        self.assertEqual(self.copy.status, Copy.Status.BORROWED)
        self.assertEqual(
            loan.due_date,
            timezone.localdate() + timedelta(days=LOAN_PERIOD_DAYS),
        )

    def test_representation_shows_borrower_username(self):
        serializer = self.borrow()
        serializer.is_valid(raise_exception=True)
        serializer.save(borrower=self.member)

        self.assertEqual(serializer.data["borrower"], "anna")
        self.assertFalse(serializer.data["is_overdue"])

    def test_unavailable_copy_cannot_be_borrowed(self):
        self.copy.status = Copy.Status.WITHDRAWN
        self.copy.save()

        serializer = self.borrow()

        self.assertFalse(serializer.is_valid())
        self.assertIn("copy", serializer.errors)

    def test_copy_on_loan_cannot_be_borrowed_again(self):
        create_loan(self.copy, create_member("bob"))

        serializer = self.borrow()

        self.assertFalse(serializer.is_valid())
        self.assertEqual(
            serializer.errors["copy"],
            ["This copy is not available for borrowing."],
        )

    def test_loan_limit_is_enforced(self):
        self.member.profile.max_loans = 1
        self.member.profile.save()
        create_loan(create_copy(self.book, "SOL-2"), self.member)

        serializer = self.borrow()

        self.assertFalse(serializer.is_valid())
        self.assertIn("non_field_errors", serializer.errors)

    def test_overdue_loan_blocks_borrowing(self):
        create_overdue_loan(create_copy(self.book, "SOL-2"), self.member)

        serializer = self.borrow()

        self.assertFalse(serializer.is_valid())
        self.assertIn("non_field_errors", serializer.errors)

    def test_due_date_cannot_be_in_past(self):
        yesterday = timezone.localdate() - timedelta(days=1)

        serializer = self.borrow(due_date=yesterday)

        self.assertFalse(serializer.is_valid())
        self.assertIn("due_date", serializer.errors)

    def test_due_date_cannot_exceed_max_loan_period(self):
        too_late = timezone.localdate() + timedelta(days=MAX_LOAN_DAYS + 1)

        serializer = self.borrow(due_date=too_late)

        self.assertFalse(serializer.is_valid())
        self.assertIn("due_date", serializer.errors)


class LoanSerializerUpdateTests(LibraryTestCase):
    def setUp(self):
        self.loan = create_loan(self.copy, self.member)

    def update(self, **data) -> LoanSerializer:
        return LoanSerializer(
            self.loan,
            data=data,
            partial=True,
            context=request_context(self.member),
        )

    def test_due_date_can_be_extended(self):
        new_due_date = timezone.localdate() + timedelta(days=MAX_LOAN_DAYS)

        serializer = self.update(due_date=new_due_date)

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_copy_cannot_be_changed(self):
        other_copy = create_copy(self.book, "SOL-2")

        serializer = self.update(copy=other_copy.pk)

        self.assertFalse(serializer.is_valid())
        self.assertIn("copy", serializer.errors)

    def test_returned_loan_cannot_be_modified(self):
        mark_returned(self.loan)

        serializer = self.update(due_date=timezone.localdate())

        self.assertFalse(serializer.is_valid())
        self.assertIn("non_field_errors", serializer.errors)

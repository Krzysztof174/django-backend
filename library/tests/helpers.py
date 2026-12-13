from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory, APITestCase

from accounts.roles import LIBRARIANS
from library.models import Author, Book, Copy, Genre, Loan

User = get_user_model()


def create_member(username: str = "anna") -> User:
    return User.objects.create_user(username=username, password="pw")


def create_librarian(username: str = "librarian") -> User:
    librarian = create_member(username)
    librarian.groups.add(Group.objects.get(name=LIBRARIANS))
    return librarian


def create_copy(book: Book, inventory_code: str, **fields) -> Copy:
    return Copy.objects.create(
        book=book, inventory_code=inventory_code, **fields
    )


def create_loan(copy: Copy, borrower: User, **fields) -> Loan:
    copy.status = Copy.Status.BORROWED
    copy.save(update_fields=["status"])
    return Loan.objects.create(copy=copy, borrower=borrower, **fields)


def create_overdue_loan(copy: Copy, borrower: User) -> Loan:
    yesterday = timezone.localdate() - timedelta(days=1)
    return create_loan(copy, borrower, due_date=yesterday)


def mark_returned(loan: Loan) -> Loan:
    loan.returned_at = timezone.now()
    loan.save(update_fields=["returned_at"])
    Copy.objects.filter(pk=loan.copy_id).update(status=Copy.Status.AVAILABLE)
    return loan


def request_context(user: User) -> dict[str, Request]:
    request = APIRequestFactory().post("/")
    request.user = user
    return {"request": request}


class LibraryTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = Author.objects.create(
            first_name="Stanislaw", last_name="Lem", birth_year=1921
        )
        cls.genre = Genre.objects.create(name="Science fiction")
        cls.book = Book.objects.create(
            title="Solaris",
            isbn="9780156027601",
            published_year=1961,
            author=cls.author,
        )
        cls.book.genres.add(cls.genre)
        cls.copy = create_copy(cls.book, "SOL-1")
        cls.member = create_member()
        cls.other_member = create_member("carol")
        cls.librarian = create_librarian()

    def login(self, user: User) -> None:
        self.client.force_authenticate(user)

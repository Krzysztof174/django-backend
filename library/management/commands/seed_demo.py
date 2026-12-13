from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser, Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.roles import LIBRARIANS, MEMBERS
from library.models import Author, Book, Copy, Genre, Loan
from library.serializers import isbn13_check_digit
from library.services import borrow_copy

User = get_user_model()

DEMO_USERS = (
    ("librarian", LIBRARIANS),
    ("member", MEMBERS),
    ("late_member", MEMBERS),
)
GENRES = ("Science fiction", "Fantasy", "Literary fiction", "Humor")
AUTHORS = (
    ("Stanislaw", "Lem", 1921),
    ("Ursula", "Le Guin", 1929),
    ("Terry", "Pratchett", 1948),
    ("Olga", "Tokarczuk", 1962),
)
BOOKS = (
    ("Solaris", "Lem", 1961, ("Science fiction",), 2),
    ("The Cyberiad", "Lem", 1965, ("Science fiction", "Humor"), 1),
    ("A Wizard of Earthsea", "Le Guin", 1968, ("Fantasy",), 2),
    ("The Left Hand of Darkness", "Le Guin", 1969, ("Science fiction",), 1),
    ("Guards! Guards!", "Pratchett", 1989, ("Fantasy", "Humor"), 2),
    ("Flights", "Tokarczuk", 2007, ("Literary fiction",), 1),
)


def build_isbn(index: int) -> str:
    first_twelve_digits = f"978000000{index:03d}"
    return f"{first_twelve_digits}{isbn13_check_digit(first_twelve_digits)}"


class Command(BaseCommand):
    help = "Create demo users, catalog entries and loans (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            required=True,
            help="Password assigned to every demo user.",
        )

    @transaction.atomic
    def handle(self, *args, password: str, **options):
        users = {
            username: self.create_user(username, role, password)
            for username, role in DEMO_USERS
        }
        copies = self.create_catalog()
        self.create_loans(users, copies)
        self.stdout.write(
            self.style.SUCCESS(f"Demo users ready: {', '.join(users)}")
        )

    def create_user(
        self, username: str, role: str, password: str
    ) -> AbstractBaseUser:
        user, _ = User.objects.get_or_create(
            username=username,
            defaults={"email": f"{username}@bookabook.test"},
        )
        user.set_password(password)
        user.save(update_fields=["password"])
        user.groups.add(Group.objects.get(name=role))
        return user

    def create_catalog(self) -> list[Copy]:
        genres = {
            name: Genre.objects.get_or_create(name=name)[0] for name in GENRES
        }
        authors = {
            last_name: Author.objects.get_or_create(
                first_name=first_name,
                last_name=last_name,
                defaults={"birth_year": birth_year},
            )[0]
            for first_name, last_name, birth_year in AUTHORS
        }
        copies = []
        for index, book_data in enumerate(BOOKS, start=1):
            title, author_name, year, genre_names, copy_count = book_data
            book, _ = Book.objects.get_or_create(
                isbn=build_isbn(index),
                defaults={
                    "title": title,
                    "published_year": year,
                    "author": authors[author_name],
                },
            )
            book.genres.set(genres[name] for name in genre_names)
            copies.extend(
                Copy.objects.get_or_create(
                    book=book, inventory_code=f"BK{index:02d}-{number}"
                )[0]
                for number in range(1, copy_count + 1)
            )
        return copies

    def create_loans(
        self, users: dict[str, AbstractBaseUser], copies: list[Copy]
    ) -> None:
        if Loan.objects.filter(borrower__in=users.values()).exists():
            return
        today = timezone.localdate()
        borrow_copy(
            copy=copies[0],
            borrower=users["member"],
            due_date=today + timedelta(days=14),
        )
        borrow_copy(
            copy=copies[3],
            borrower=users["late_member"],
            due_date=today - timedelta(days=3),
        )

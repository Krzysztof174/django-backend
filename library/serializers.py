from datetime import date, timedelta

from django.contrib.auth.models import AbstractBaseUser
from django.db.models import Min
from django.utils import timezone
from rest_framework import serializers

from common.serializers import (
    InstanceFallbackMixin,
    ensure_unique_ignoring_case,
)
from library.models import (
    MAX_LOAN_DAYS,
    Author,
    Book,
    Copy,
    Genre,
    Loan,
    default_due_date,
)
from library.services import (
    borrow_copy,
    ensure_can_borrow,
    ensure_copy_available,
)


def isbn13_check_digit(first_twelve_digits: str) -> int:
    weighted_sum = sum(
        int(digit) * (3 if position % 2 else 1)
        for position, digit in enumerate(first_twelve_digits)
    )
    return (10 - weighted_sum % 10) % 10


class AuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = ["id", "first_name", "last_name", "birth_year"]

    def validate_birth_year(self, birth_year: int | None) -> int | None:
        if self.instance is None or birth_year is None:
            return birth_year
        earliest_book_year = self.instance.books.aggregate(
            earliest=Min("published_year")
        )["earliest"]
        if earliest_book_year is not None and birth_year > earliest_book_year:
            raise serializers.ValidationError(
                "Birth year cannot be later than the author's earliest "
                f"book ({earliest_book_year})."
            )
        return birth_year


class GenreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Genre
        fields = ["id", "name"]

    def validate_name(self, name: str) -> str:
        return ensure_unique_ignoring_case(
            Genre.objects.all(),
            "name",
            name.strip(),
            self.instance,
            "A genre with this name already exists.",
        )


class BookListSerializer(serializers.ModelSerializer):
    author_name = serializers.StringRelatedField(
        source="author", read_only=True
    )
    available_copies = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = [
            "id",
            "title",
            "author_name",
            "published_year",
            "available_copies",
        ]

    def get_available_copies(self, book: Book) -> int:
        annotated_count = getattr(book, "available_copies_count", None)
        if annotated_count is not None:
            return annotated_count
        return book.copies.filter(status=Copy.Status.AVAILABLE).count()


class BookSerializer(InstanceFallbackMixin, BookListSerializer):
    author_detail = AuthorSerializer(source="author", read_only=True)
    genre_details = GenreSerializer(source="genres", many=True, read_only=True)

    class Meta(BookListSerializer.Meta):
        fields = [
            "id",
            "title",
            "isbn",
            "published_year",
            "author",
            "author_name",
            "author_detail",
            "genres",
            "genre_details",
            "available_copies",
        ]

    def validate_isbn(self, isbn: str) -> str:
        if isbn13_check_digit(isbn[:12]) != int(isbn[12]):
            raise serializers.ValidationError("ISBN check digit is invalid.")
        return isbn

    def validate(self, attrs: dict) -> dict:
        author = self.resolve(attrs, "author")
        published_year = self.resolve(attrs, "published_year")
        if (
            author.birth_year is not None
            and published_year < author.birth_year
        ):
            raise serializers.ValidationError(
                {
                    "published_year": "A book cannot be published before "
                    "its author was born."
                }
            )
        return attrs


class CopySerializer(serializers.ModelSerializer):
    book_title = serializers.ReadOnlyField(source="book.title")

    class Meta:
        model = Copy
        fields = [
            "id",
            "book",
            "book_title",
            "inventory_code",
            "condition",
            "status",
        ]

    def validate_inventory_code(self, inventory_code: str) -> str:
        return ensure_unique_ignoring_case(
            Copy.objects.all(),
            "inventory_code",
            inventory_code.strip().upper(),
            self.instance,
            "A copy with this inventory code already exists.",
        )

    def validate(self, attrs: dict) -> dict:
        new_status = attrs.get("status")
        current_status = getattr(self.instance, "status", None)
        if new_status is None or new_status == current_status:
            return attrs
        if current_status == Copy.Status.BORROWED:
            raise serializers.ValidationError(
                {"status": "A copy on loan must be returned first."}
            )
        if new_status == Copy.Status.BORROWED:
            raise serializers.ValidationError(
                {"status": "Only borrowing a copy can mark it as borrowed."}
            )
        return attrs


class LoanSerializer(serializers.ModelSerializer):
    borrower = serializers.SlugRelatedField(
        slug_field="username", read_only=True
    )
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Loan
        fields = [
            "id",
            "copy",
            "borrower",
            "borrowed_at",
            "due_date",
            "returned_at",
            "is_overdue",
        ]
        read_only_fields = ["borrowed_at", "returned_at"]

    @property
    def borrower_user(self) -> AbstractBaseUser:
        return self.context["request"].user

    def validate_copy(self, copy: Copy) -> Copy:
        if self.instance is not None and copy != self.instance.copy:
            raise serializers.ValidationError(
                "The copy of an existing loan cannot be changed."
            )
        return copy

    def validate_due_date(self, due_date: date) -> date:
        today = timezone.localdate()
        loan_start = (
            timezone.localdate(self.instance.borrowed_at)
            if self.instance is not None
            else today
        )
        if due_date < today:
            raise serializers.ValidationError(
                "Due date cannot be in the past."
            )
        if due_date > loan_start + timedelta(days=MAX_LOAN_DAYS):
            raise serializers.ValidationError(
                f"A loan cannot last longer than {MAX_LOAN_DAYS} days."
            )
        return due_date

    def validate(self, attrs: dict) -> dict:
        if self.instance is None:
            ensure_copy_available(attrs["copy"])
            ensure_can_borrow(self.borrower_user)
        elif not self.instance.is_active:
            raise serializers.ValidationError(
                "Returned loans cannot be modified."
            )
        return attrs

    def create(self, validated_data: dict) -> Loan:
        return borrow_copy(
            copy=validated_data["copy"],
            borrower=validated_data["borrower"],
            due_date=validated_data.get("due_date", default_due_date()),
        )


class BorrowSerializer(serializers.Serializer):
    due_date = serializers.DateField(required=False)


class LoanSummarySerializer(serializers.Serializer):
    max_loans = serializers.IntegerField()
    active_count = serializers.IntegerField()
    overdue_count = serializers.IntegerField()
    returned_count = serializers.IntegerField()
    remaining = serializers.IntegerField()
    can_borrow = serializers.BooleanField()
    active_loans = LoanSerializer(many=True)


class TopBorrowedBookSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    loan_count = serializers.IntegerField()


class LibraryStatsSerializer(serializers.Serializer):
    authors = serializers.IntegerField()
    books = serializers.IntegerField()
    copies_by_status = serializers.DictField(child=serializers.IntegerField())
    active_loans = serializers.IntegerField()
    overdue_loans = serializers.IntegerField()
    average_loan_days = serializers.FloatField(allow_null=True)
    total_loan_capacity = serializers.IntegerField()
    top_borrowed = TopBorrowedBookSerializer(many=True)

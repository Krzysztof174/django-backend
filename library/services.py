from datetime import date, timedelta

from django.contrib.auth.models import AbstractBaseUser
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import (
    Avg,
    Count,
    DurationField,
    ExpressionWrapper,
    F,
    Q,
    Sum,
)
from django.utils import timezone

from accounts.models import Profile
from library.models import Author, Book, Copy, Loan

TOP_BORROWED_LIMIT = 5
SECONDS_PER_DAY = timedelta(days=1).total_seconds()


def ensure_copy_available(copy: Copy) -> None:
    if copy.status != Copy.Status.AVAILABLE:
        raise ValidationError(
            {"copy": "This copy is not available for borrowing."}
        )


def count_borrower_loans(borrower: AbstractBaseUser) -> dict[str, int]:
    active = Q(returned_at__isnull=True)
    return borrower.loans.aggregate(
        active=Count("pk", filter=active),
        overdue=Count(
            "pk", filter=active & Q(due_date__lt=timezone.localdate())
        ),
    )


def ensure_can_borrow(borrower: AbstractBaseUser) -> None:
    loan_counts = count_borrower_loans(borrower)
    if loan_counts["overdue"]:
        raise ValidationError(
            "Return overdue books before borrowing new ones."
        )
    max_loans = borrower.profile.max_loans
    if loan_counts["active"] >= max_loans:
        raise ValidationError(
            f"Loan limit reached: at most {max_loans} active loans."
        )


def ensure_loan_deletable(loan: Loan) -> None:
    if loan.is_active:
        raise ValidationError(
            "Active loans cannot be deleted; return the copy first."
        )


@transaction.atomic
def borrow_copy(
    *, copy: Copy, borrower: AbstractBaseUser, due_date: date
) -> Loan:
    locked_copy = Copy.objects.select_for_update().get(pk=copy.pk)
    ensure_copy_available(locked_copy)
    ensure_can_borrow(borrower)
    loan = Loan.objects.create(
        copy=locked_copy, borrower=borrower, due_date=due_date
    )
    locked_copy.status = Copy.Status.BORROWED
    locked_copy.save(update_fields=["status"])
    return loan


@transaction.atomic
def return_loan(loan: Loan) -> Loan:
    locked_loan = Loan.objects.select_for_update().get(pk=loan.pk)
    if not locked_loan.is_active:
        raise ValidationError("This loan has already been returned.")
    locked_loan.returned_at = timezone.now()
    locked_loan.save(update_fields=["returned_at"])
    Copy.objects.filter(pk=locked_loan.copy_id).update(
        status=Copy.Status.AVAILABLE
    )
    return locked_loan


def loan_summary(user: AbstractBaseUser) -> dict:
    loans = user.loans.select_related("copy__book", "borrower")
    active_count = loans.active().count()
    overdue_count = loans.overdue().count()
    max_loans = user.profile.max_loans
    remaining = max(max_loans - active_count, 0)
    return {
        "max_loans": max_loans,
        "active_count": active_count,
        "overdue_count": overdue_count,
        "returned_count": loans.returned().count(),
        "remaining": remaining,
        "can_borrow": remaining > 0 and overdue_count == 0,
        "active_loans": loans.active(),
    }


def average_loan_days() -> float | None:
    average_duration = Loan.objects.returned().aggregate(
        average=Avg(
            ExpressionWrapper(
                F("returned_at") - F("borrowed_at"),
                output_field=DurationField(),
            )
        )
    )["average"]
    if average_duration is None:
        return None
    return round(average_duration.total_seconds() / SECONDS_PER_DAY, 1)


@transaction.atomic
def library_stats() -> dict:
    copy_counts = (
        Copy.objects.order_by()
        .values_list("status")
        .annotate(total=Count("id"))
    )
    top_borrowed = (
        Book.objects.annotate(loan_count=Count("copies__loans"))
        .filter(loan_count__gt=0)
        .order_by("-loan_count", "title")[:TOP_BORROWED_LIMIT]
    )
    return {
        "authors": Author.objects.count(),
        "books": Book.objects.count(),
        "copies_by_status": dict.fromkeys(Copy.Status.values, 0)
        | dict(copy_counts),
        "active_loans": Loan.objects.active().count(),
        "overdue_loans": Loan.objects.overdue().count(),
        "average_loan_days": average_loan_days(),
        "total_loan_capacity": Profile.objects.aggregate(
            total=Sum("max_loans", default=0)
        )["total"],
        "top_borrowed": top_borrowed,
    }

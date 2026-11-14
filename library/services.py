from datetime import date

from django.contrib.auth.models import AbstractBaseUser
from django.core.exceptions import ValidationError
from django.db import transaction

from library.models import Copy, Loan


def ensure_copy_available(copy: Copy) -> None:
    if copy.status != Copy.Status.AVAILABLE:
        raise ValidationError(
            {"copy": "This copy is not available for borrowing."}
        )


def ensure_can_borrow(borrower: AbstractBaseUser) -> None:
    if borrower.loans.overdue().exists():
        raise ValidationError(
            "Return overdue books before borrowing new ones."
        )
    max_loans = borrower.profile.max_loans
    if borrower.loans.active().count() >= max_loans:
        raise ValidationError(
            f"Loan limit reached: at most {max_loans} active loans."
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

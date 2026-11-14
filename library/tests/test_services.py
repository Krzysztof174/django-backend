from django.core.exceptions import ValidationError
from django.utils import timezone

from library.models import Copy, Loan
from library.services import borrow_copy
from library.tests.helpers import (
    LibraryTestCase,
    create_copy,
    create_loan,
    create_overdue_loan,
)


class LoanQuerySetTests(LibraryTestCase):
    def test_active_and_overdue_filters(self):
        active = create_loan(self.copy, self.member)
        overdue = create_overdue_loan(
            create_copy(self.book, "SOL-2"), self.member
        )
        returned = create_loan(create_copy(self.book, "SOL-3"), self.member)
        returned.returned_at = timezone.now()
        returned.save()

        self.assertCountEqual(Loan.objects.active(), [active, overdue])
        self.assertCountEqual(Loan.objects.overdue(), [overdue])


class BorrowCopyTests(LibraryTestCase):
    def test_borrow_copy_marks_copy_as_borrowed(self):
        loan = borrow_copy(
            copy=self.copy,
            borrower=self.member,
            due_date=timezone.localdate(),
        )

        self.copy.refresh_from_db()
        self.assertEqual(loan.copy, self.copy)
        self.assertEqual(self.copy.status, Copy.Status.BORROWED)

    def test_borrow_copy_rechecks_availability_in_database(self):
        stale_copy = Copy.objects.get(pk=self.copy.pk)
        Copy.objects.filter(pk=self.copy.pk).update(
            status=Copy.Status.WITHDRAWN
        )

        with self.assertRaises(ValidationError):
            borrow_copy(
                copy=stale_copy,
                borrower=self.member,
                due_date=timezone.localdate(),
            )
        self.assertFalse(Loan.objects.exists())

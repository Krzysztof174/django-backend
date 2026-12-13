import django_filters
from django.db.models import Exists, OuterRef

from library.models import Book, Copy, Loan, LoanQuerySet

LOAN_STATUS_FILTERS = {
    "active": LoanQuerySet.active,
    "returned": LoanQuerySet.returned,
    "overdue": LoanQuerySet.overdue,
}


class BookFilter(django_filters.FilterSet):
    published_after = django_filters.NumberFilter(
        field_name="published_year", lookup_expr="gte"
    )
    published_before = django_filters.NumberFilter(
        field_name="published_year", lookup_expr="lte"
    )
    available = django_filters.BooleanFilter(
        method="filter_available", label="Has an available copy"
    )

    class Meta:
        model = Book
        fields = ["author", "genres"]

    def filter_available(self, queryset, name, value):
        has_available_copy = Exists(
            Copy.objects.filter(
                book=OuterRef("pk"), status=Copy.Status.AVAILABLE
            )
        )
        if value:
            return queryset.filter(has_available_copy)
        return queryset.exclude(has_available_copy)


class LoanFilter(django_filters.FilterSet):
    status = django_filters.ChoiceFilter(
        choices=[(name, name.title()) for name in LOAN_STATUS_FILTERS],
        method="filter_status",
    )
    due_after = django_filters.DateFilter(
        field_name="due_date", lookup_expr="gte"
    )
    due_before = django_filters.DateFilter(
        field_name="due_date", lookup_expr="lte"
    )

    class Meta:
        model = Loan
        fields = ["copy", "borrower"]

    def filter_status(self, queryset, name, value):
        return LOAN_STATUS_FILTERS[value](queryset)

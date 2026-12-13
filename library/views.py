from django.db.models import Q
from django.views.generic import ListView
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.views import APIView

from accounts.permissions import (
    IsLibrarian,
    IsLibrarianOrReadOnly,
    IsOwnerOrLibrarian,
    is_librarian,
)
from library.filters import BookFilter, LoanFilter
from library.models import Author, Book, Copy, Genre, Loan
from library.serializers import (
    AuthorSerializer,
    BookListSerializer,
    BookSerializer,
    BorrowSerializer,
    CopySerializer,
    GenreSerializer,
    LibraryStatsSerializer,
    LoanSerializer,
    LoanSummarySerializer,
)
from library.services import (
    ensure_loan_deletable,
    library_stats,
    loan_summary,
    return_loan,
)

BOOKS_WITH_DETAILS = (
    Book.objects.with_available_copies()
    .select_related("author")
    .prefetch_related("genres")
    .order_by("title")
)


class BookListPage(ListView):
    queryset = BOOKS_WITH_DETAILS
    template_name = "library/book_list.html"
    context_object_name = "books"
    paginate_by = 20


class CatalogViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsLibrarianOrReadOnly]


class AuthorViewSet(CatalogViewSet):
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer
    filterset_fields = ["birth_year"]
    search_fields = ["first_name", "last_name"]
    ordering_fields = ["last_name", "first_name", "birth_year"]


class GenreViewSet(CatalogViewSet):
    queryset = Genre.objects.all()
    serializer_class = GenreSerializer
    search_fields = ["name"]
    ordering_fields = ["name"]


class BookViewSet(CatalogViewSet):
    queryset = BOOKS_WITH_DETAILS
    serializer_class = BookSerializer
    filterset_class = BookFilter
    search_fields = [
        "title",
        "isbn",
        "author__first_name",
        "author__last_name",
    ]
    ordering_fields = ["title", "published_year", "available_copies_count"]

    def get_serializer_class(self) -> type[BaseSerializer]:
        if self.action == "list":
            return BookListSerializer
        return BookSerializer


class CopyViewSet(CatalogViewSet):
    queryset = Copy.objects.select_related("book")
    serializer_class = CopySerializer
    filterset_fields = ["book", "status", "condition"]
    search_fields = ["inventory_code", "book__title", "book__isbn"]
    ordering_fields = ["inventory_code", "status", "condition"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if is_librarian(self.request.user):
            return queryset
        return queryset.filter(~Q(status=Copy.Status.WITHDRAWN))

    @extend_schema(
        summary="Borrow this copy as the current user",
        request=BorrowSerializer,
        responses={status.HTTP_201_CREATED: LoanSerializer},
    )
    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated],
    )
    def borrow(self, request, pk=None):
        copy = self.get_object()
        borrow_request = BorrowSerializer(data=request.data)
        borrow_request.is_valid(raise_exception=True)
        loan_serializer = LoanSerializer(
            data={**borrow_request.validated_data, "copy": copy.pk},
            context=self.get_serializer_context(),
        )
        loan_serializer.is_valid(raise_exception=True)
        loan_serializer.save(borrower=request.user)
        return Response(loan_serializer.data, status=status.HTTP_201_CREATED)


class LoanViewSet(viewsets.ModelViewSet):
    serializer_class = LoanSerializer
    permission_classes = [IsAuthenticated, IsOwnerOrLibrarian]
    owner_field = "borrower"
    filterset_class = LoanFilter
    search_fields = [
        "copy__inventory_code",
        "copy__book__title",
        "borrower__username",
    ]
    ordering_fields = ["borrowed_at", "due_date", "returned_at"]

    def get_queryset(self):
        queryset = Loan.objects.select_related("copy__book", "borrower")
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        if self.action == "list" and not is_librarian(self.request.user):
            return queryset.filter(Q(borrower=self.request.user))
        return queryset

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAuthenticated(), IsLibrarian()]
        return super().get_permissions()

    def perform_create(self, serializer):
        serializer.save(borrower=self.request.user)

    def perform_destroy(self, instance):
        ensure_loan_deletable(instance)
        instance.delete()

    @extend_schema(
        summary="Return the borrowed copy",
        request=None,
        responses=LoanSerializer,
    )
    @action(
        detail=True, methods=["post"], url_path="return", url_name="return"
    )
    def return_copy(self, request, pk=None):
        loan = return_loan(self.get_object())
        return Response(self.get_serializer(loan).data)

    @extend_schema(
        summary="Loan summary of the current user",
        responses=LoanSummarySerializer,
    )
    @action(detail=False, pagination_class=None, filter_backends=[])
    def mine(self, request):
        summary = loan_summary(request.user)
        return Response(
            LoanSummarySerializer(
                summary, context=self.get_serializer_context()
            ).data
        )


class LibraryStatsView(APIView):
    permission_classes = [IsAuthenticated, IsLibrarian]

    @extend_schema(
        summary="Library statistics (librarians only)",
        responses=LibraryStatsSerializer,
    )
    def get(self, request):
        return Response(LibraryStatsSerializer(library_stats()).data)

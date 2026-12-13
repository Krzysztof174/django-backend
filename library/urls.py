from django.urls import path
from rest_framework.routers import DefaultRouter

from library.views import (
    AuthorViewSet,
    BookViewSet,
    CopyViewSet,
    GenreViewSet,
    LibraryStatsView,
    LoanViewSet,
)

router = DefaultRouter()
router.register("authors", AuthorViewSet)
router.register("genres", GenreViewSet)
router.register("books", BookViewSet)
router.register("copies", CopyViewSet)
router.register("loans", LoanViewSet, basename="loan")

urlpatterns = [
    path("stats/", LibraryStatsView.as_view(), name="library-stats"),
    *router.urls,
]

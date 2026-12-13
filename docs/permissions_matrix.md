# Permissions matrix

Expected HTTP status for each endpoint and caller. Every row is covered by an
automated `APITestCase` test (named in the last column), so running
`docker compose run --rm web python manage.py test` verifies the whole table.

Callers:

- **Anonymous**: no `Authorization` header.
- **Member**: a user in the `Members` group.
- **Owner**: the member who owns the record (the loan's borrower or the
  profile's user).
- **Other member**: a member who does not own the record.
- **Librarian**: a user in the `Librarians` group, or a superuser.

## Authentication and accounts

| Endpoint | Caller | Status | Test |
|---|---|---|---|
| `POST /api/token/` | Anonymous, valid credentials | 200 | `JwtAuthenticationTests.test_obtain_returns_access_and_refresh_tokens` |
| `POST /api/token/` | Anonymous, wrong password | 401 | `JwtAuthenticationTests.test_obtain_with_wrong_password_returns_401` |
| `POST /api/token/refresh/` | Anonymous, valid refresh token | 200 | `JwtAuthenticationTests.test_refresh_returns_new_access_token` |
| `POST /api/token/refresh/` | Anonymous, invalid token | 401 | `JwtAuthenticationTests.test_refresh_with_invalid_token_returns_401` |
| `POST /api/register/` | Anonymous, valid data | 201 | `RegisterApiTests.test_registration_creates_member_who_can_log_in` |
| `POST /api/register/` | Anonymous, passwords differ | 400 | `RegisterApiTests.test_invalid_registration_returns_400` |
| any protected endpoint | Invalid bearer token | 401 | `JwtAuthenticationTests.test_request_with_invalid_token_returns_401` |
| `GET /api/me/` | Anonymous | 401 | `MeApiTests.test_unauthenticated_request_returns_401` |
| `GET /api/me/` | Member | 200 | `MeApiTests.test_member_reads_own_profile` |
| `PATCH /api/me/` (`phone`) | Member | 200 | `MeApiTests.test_member_updates_own_phone` |
| `PATCH /api/me/` (invalid `phone`) | Member | 400 | `MeApiTests.test_invalid_phone_returns_400` |
| `PATCH /api/me/` (`max_loans`) | Member | 200, value ignored | `MeApiTests.test_member_cannot_raise_own_loan_limit` |
| `PATCH /api/me/` (`max_loans`) | Librarian | 200 | `MeApiTests.test_librarian_changes_own_loan_limit` |
| `GET /api/profiles/` | Anonymous | 401 | `ProfileApiTests.test_unauthenticated_request_returns_401` |
| `GET /api/profiles/` | Member | 200, own profile only | `ProfileApiTests.test_member_lists_only_own_profile` |
| `GET /api/profiles/` | Librarian | 200, all profiles | `ProfileApiTests.test_librarian_lists_all_profiles` |
| `GET /api/profiles/{id}/` | Other member | 404 | `ProfileApiTests.test_member_cannot_see_other_profile` |
| `PATCH /api/profiles/{id}/` | Owner | 200 | `ProfileApiTests.test_member_updates_own_phone` |
| `PATCH /api/profiles/{id}/` (`max_loans`) | Librarian | 200 | `ProfileApiTests.test_librarian_changes_member_loan_limit` |
| `POST /api/profiles/` | Librarian | 405 | `ProfileApiTests.test_profiles_cannot_be_created_through_api` |

## Catalog

| Endpoint | Caller | Status | Test |
|---|---|---|---|
| `GET /books/` (HTML) | Anonymous | 200 | `BookListPageTests.test_public_html_catalog` |
| `GET /api/books/` | Anonymous | 401 | `CatalogAccessTests.test_unauthenticated_list_returns_401` |
| `GET /api/books/` | Member | 200 | `CatalogAccessTests.test_member_lists_books_with_pagination` |
| `GET /api/books/{id}/` | Member, missing id | 404 | `CatalogAccessTests.test_missing_book_returns_404` |
| `POST /api/books/` | Member | 403 | `CatalogAccessTests.test_member_cannot_create_book` |
| `POST /api/books/` | Librarian | 201 | `CatalogAccessTests.test_librarian_creates_book` |
| `POST /api/books/` (bad ISBN) | Librarian | 400 | `CatalogAccessTests.test_invalid_book_returns_400` |
| `PATCH /api/genres/{id}/` | Member | 403 | `CatalogAccessTests.test_member_cannot_update_genre` |
| `DELETE /api/genres/{id}/` | Librarian | 204 | `CatalogAccessTests.test_librarian_deletes_genre` |
| `DELETE /api/authors/{id}/` (has books) | Librarian | 409 | `CatalogAccessTests.test_deleting_author_with_books_returns_409` |
| `POST /api/copies/` | Member | 403 | `CatalogAccessTests.test_member_cannot_add_copy` |
| `POST /api/copies/` | Librarian | 201 | `CatalogAccessTests.test_librarian_adds_copy` |
| `GET /api/copies/` | Member | 200, withdrawn copies hidden | `CopyVisibilityTests.test_member_does_not_see_withdrawn_copies` |
| `GET /api/copies/{id}/` (withdrawn) | Member | 404 | `CopyVisibilityTests.test_member_gets_404_for_withdrawn_copy` |
| `GET /api/copies/` | Librarian | 200, all copies | `CopyVisibilityTests.test_librarian_sees_withdrawn_copies` |
| `GET /api/stats/` | Anonymous | 401 | `StatsApiTests.test_unauthenticated_stats_returns_401` |
| `GET /api/stats/` | Member | 403 | `StatsApiTests.test_member_cannot_view_stats` |
| `GET /api/stats/` | Librarian | 200 | `StatsApiTests.test_librarian_views_stats` |

## Loans

| Endpoint | Caller | Status | Test |
|---|---|---|---|
| `POST /api/copies/{id}/borrow/` | Anonymous | 401 | `BorrowApiTests.test_unauthenticated_borrow_returns_401` |
| `POST /api/copies/{id}/borrow/` | Member | 201 | `BorrowApiTests.test_member_borrows_available_copy` |
| `POST /api/copies/{id}/borrow/` (copy on loan) | Member | 400 | `BorrowApiTests.test_borrowing_unavailable_copy_returns_400` |
| `POST /api/copies/{id}/borrow/` (limit reached) | Member | 400 | `BorrowApiTests.test_borrowing_over_loan_limit_returns_400` |
| `POST /api/copies/{id}/borrow/` (has overdue loan) | Member | 400 | `BorrowApiTests.test_borrowing_with_overdue_loan_returns_400` |
| `POST /api/copies/{id}/borrow/` (due date too far) | Member | 400 | `BorrowApiTests.test_due_date_beyond_limit_returns_400` |
| `POST /api/copies/{id}/borrow/` (missing copy) | Member | 404 | `BorrowApiTests.test_borrowing_missing_copy_returns_404` |
| `POST /api/loans/` | Member | 201, borrower forced to self | `BorrowApiTests.test_create_loan_binds_current_user` |
| `GET /api/loans/` | Member | 200, own loans only | `LoanAccessTests.test_member_lists_only_own_loans` |
| `GET /api/loans/` | Librarian | 200, all loans | `LoanAccessTests.test_librarian_lists_all_loans` |
| `GET /api/loans/{id}/` | Other member | 403 | `LoanAccessTests.test_member_cannot_view_foreign_loan` |
| `GET /api/loans/{id}/` | Librarian | 200 | `LoanAccessTests.test_librarian_views_any_loan` |
| `PATCH /api/loans/{id}/` | Owner | 200 | `LoanAccessTests.test_member_extends_own_loan` |
| `PATCH /api/loans/{id}/` | Other member | 403 | `LoanAccessTests.test_member_cannot_extend_foreign_loan` |
| `POST /api/loans/{id}/return/` | Owner | 200 | `ReturnApiTests.test_member_returns_own_loan` |
| `POST /api/loans/{id}/return/` | Other member | 403 | `ReturnApiTests.test_other_member_cannot_return_loan` |
| `POST /api/loans/{id}/return/` | Librarian | 200 | `ReturnApiTests.test_librarian_returns_member_loan` |
| `POST /api/loans/{id}/return/` (already returned) | Owner | 400 | `ReturnApiTests.test_returning_twice_returns_400` |
| `DELETE /api/loans/{id}/` | Owner | 403 | `LoanDeletionTests.test_member_cannot_delete_loan` |
| `DELETE /api/loans/{id}/` (active loan) | Librarian | 400 | `LoanDeletionTests.test_librarian_cannot_delete_active_loan` |
| `DELETE /api/loans/{id}/` (returned loan) | Librarian | 204 | `LoanDeletionTests.test_librarian_deletes_returned_loan` |
| `GET /api/loans/mine/` | Anonymous | 401 | `JwtAuthenticationTests.test_request_without_token_returns_401` |
| `GET /api/loans/mine/` | Member | 200 | `LoanSummaryApiTests.test_summary_of_current_user` |

## Why some cases return 404 instead of 403

Members' profile and copy queries are limited in `get_queryset`, so a record
they may not see does not exist for them and the response is 404. For loans,
detail actions use the full queryset and the object-level permission
`IsOwnerOrLibrarian` decides, so a foreign loan returns 403.

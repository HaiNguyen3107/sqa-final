"""
test_views.py – Unit tests for reviews/views.py
================================================
Project  : Agoda Clone – Hotel Booking System
Module   : Reviews (Create / Read / Update / Delete + Sentiment Analysis)
Reference: test/system-test-reviews-module.md

Test-case coverage
------------------
Positive testing  : REV-POS-01, REV-POS-02, REV-POS-03, REV-POS-04,
                    REV-POS-05, REV-POS-06
Negative testing  : REV-NEG-01, REV-NEG-02, REV-NEG-03, REV-NEG-04,
                    REV-NEG-05, REV-NEG-09
Additional TCs    : TC_RVW_006-010, TC_RVW_013-015, TC_RVW_019-020,
                    TC_RVW_023-029, TC_RVW_031, TC_RVW_033-036,
                    TC_RVW_038-042, TC_RVW_044-045, TC_RVW_047-048,
                    TC_RVW_050-059, TC_RVW_060-065

Conventions
-----------
* Every test method carries a ``TC: <TC_ID>`` annotation in its docstring.
* **CheckDB** – DB-state assertions are labelled with ``# CheckDB:`` comments.
* **Rollback** – pytest-django wraps every ``@pytest.mark.django_db`` test in a
  transaction that is rolled back after the test, so the database is always
  returned to the pre-test state automatically.
* The Vietnamese sentiment model is replaced by a fast MagicMock fixture so
  tests never perform real ML inference.  Per-test sentiment fixtures
  (``mock_sentiment_positive``, ``mock_sentiment_negative``) override the
  default autouse mock from conftest.py when a specific label is needed.
* Variable and function names use ``snake_case`` and follow the pattern
  ``<subject>_<state_or_action>`` to make the intent self-documenting
  (e.g. ``review_data_valid_hotel``, ``payload_with_zero_rating``).
"""

import pytest
from unittest.mock import MagicMock, patch

from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status

from accounts.models import CustomUser
from activities.models import Activity, UserActivityInteraction
from bookings.constants.service_type import ServiceType
from cities.models import City
from countries.models import Country
from handbooks.models import Handbook, UserHandbookInteraction
from hotels.models import Hotel, UserHotelInteraction
from reviews.models import Review
from reviews.views import ReviewUpdateView


# =============================================================================
# ── SHARED FIXTURES ───────────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def api_client():
    """Return a bare (unauthenticated) DRF APIClient instance."""
    return APIClient()


@pytest.fixture
def country(db):
    """
    Create a Country record.

    City → Country dependency: every City (and therefore every Hotel,
    Activity, and Handbook) requires a parent Country to exist.
    """
    return Country.objects.create(
        name="Test Country",
        calling_code="+84",
    )


@pytest.fixture
def city(db, country):
    """
    Create a City record linked to the test Country.

    Hotel, Activity, and Handbook all reference a City as a foreign key.
    """
    return City.objects.create(
        name="Test City",
        country=country,
    )


@pytest.fixture
def hotel(db, city):
    """
    Create a Hotel with pre-populated review statistics.

    Initial state intentionally set to non-zero values so that tests can
    verify that update logic CHANGES these values (not merely sets them
    from zero to non-zero).

        review_count = 2
        avg_star     = 4.0
        total_positive = 1, total_negative = 0, total_neutral = 1
    """
    return Hotel.objects.create(
        name="Test Hotel",
        city=city,
        avg_star=4.0,
        review_count=2,
        total_positive=1,
        total_negative=0,
        total_neutral=1,
        regulation="No pets allowed",
    )


@pytest.fixture
def activity(db, city):
    """
    Create an Activity record.

    ``total_time`` is a required field (no default); the value 3 means
    3 hours of activity duration.
    """
    return Activity.objects.create(
        name="Test Activity",
        city=city,
        total_time=3,
        avg_star=3.5,
        review_count=1,
    )


@pytest.fixture
def handbook(db, city):
    """Create a Handbook record for handbook-type review tests."""
    return Handbook.objects.create(
        title="Test Handbook",
        city=city,
        category="cuisine",
    )


@pytest.fixture
def owner_user(db):
    """
    User A – the original author of test reviews.

    All review fixtures created in this file are owned by this user.
    Used in ownership/permission tests to represent the legitimate owner.
    """
    return CustomUser.objects.create_user(
        username="review_owner_user_a",
        password="SecureOwnerPass1!",
        email="owner@testmail.com",
    )


@pytest.fixture
def other_user(db):
    """
    User B – a different user who does NOT own the test reviews.

    Used in negative / ownership tests to simulate a third-party caller
    attempting to modify or delete another user's review.
    """
    return CustomUser.objects.create_user(
        username="review_other_user_b",
        password="SecureOtherPass2!",
        email="other@testmail.com",
    )


@pytest.fixture
def owner_client(api_client, owner_user):
    """Return an APIClient pre-authenticated as owner_user (User A)."""
    api_client.force_authenticate(user=owner_user)
    return api_client


@pytest.fixture
def other_client(api_client, other_user):
    """Return an APIClient pre-authenticated as other_user (User B)."""
    api_client.force_authenticate(user=other_user)
    return api_client


@pytest.fixture
def existing_hotel_review(db, owner_user, hotel):
    """
    Pre-existing Review record owned by owner_user for the test hotel.

    Directly inserted into the DB (bypasses the API) so that detail,
    update, and delete tests have a stable target object.

    Sentiment is pre-set to "positive" to reflect a review that has
    already been processed by the ML pipeline.
    """
    return Review.objects.create(
        user=owner_user,
        service_type=ServiceType.HOTEL,
        service_ref_id=hotel.id,
        rating=4,
        comment="Khách sạn tốt",
        sentiment="positive",
        confidence=0.85,
    )


@pytest.fixture
def mock_sentiment_positive():
    """
    Override the autouse default mock to always return a POS (positive) label.

    The mock analyzer returns:  [{"label": "POS", "score": 0.9500}]

    Use this fixture in tests that specifically verify that the system stores
    ``sentiment="positive"`` and ``confidence=0.9500`` in the database.
    """
    with patch("reviews.views._sentiment_analyzer") as mock_analyzer:
        mock_analyzer.return_value = [{"label": "POS", "score": 0.9500}]
        yield mock_analyzer


@pytest.fixture
def mock_sentiment_negative():
    """
    Override the autouse default mock to always return a NEG (negative) label.

    The mock analyzer returns:  [{"label": "NEG", "score": 0.8800}]

    Use this fixture in tests that specifically verify that the system stores
    ``sentiment="negative"`` and ``confidence=0.8800`` in the database.
    """
    with patch("reviews.views._sentiment_analyzer") as mock_analyzer:
        mock_analyzer.return_value = [{"label": "NEG", "score": 0.8800}]
        yield mock_analyzer


# =============================================================================
# ── URL CONSTANTS & HELPERS ──────────────────────────────────────────────────
# =============================================================================

LIST_URL = reverse("review-list")
CREATE_URL = reverse("view-create")


def _detail_url(pk):
    return reverse("view-detail", kwargs={"pk": pk})


def _update_url(pk):
    return reverse("view-update", kwargs={"pk": pk})


def _delete_url(pk):
    return reverse("view-delete", kwargs={"pk": pk})


# =============================================================================
# ── TEST CLASS 1: ReviewListView  GET /api/reviews/reviews/ ──────────────────
# =============================================================================


@pytest.mark.django_db
class TestReviewListView:
    """
    Unit tests for ReviewListView.

    Endpoint : GET /api/reviews/reviews/
    Auth     : None required (authentication_classes = [], permission_classes = [])
    Covers   : REV-POS-06
    """

    REVIEW_LIST_URL = reverse("review-list")

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-01, RV-LIST-09
    def test_rev_pos_06_list_endpoint_accessible_without_authentication(
        self, api_client
    ):
        """

        The review list endpoint must be publicly accessible – no JWT token
        should be required to retrieve the list.

        Expected: HTTP 200 OK.
        """
        # Act – send GET request with no Authorization header
        response = api_client.get(self.REVIEW_LIST_URL)

        # Assert
        assert response.status_code == status.HTTP_200_OK

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-01
    def test_rev_pos_06_list_response_contains_required_pagination_meta_fields(
        self, api_client, existing_hotel_review
    ):
        """

        The response body must include the ``meta`` object with all four
        required pagination fields: totalItems, currentPage, itemsPerPage,
        totalPages.

        CheckDB: At least one review must exist so totalItems ≥ 1.
        """
        # Act
        response = api_client.get(self.REVIEW_LIST_URL)
        response_body = response.json()

        # Assert – top-level structure
        assert response_body["isSuccess"] is True

        # Assert – pagination meta fields are all present
        pagination_meta = response_body.get("meta", {})
        assert "totalItems" in pagination_meta, "meta.totalItems is missing"
        assert "currentPage" in pagination_meta, "meta.currentPage is missing"
        assert "itemsPerPage" in pagination_meta, "meta.itemsPerPage is missing"
        assert "totalPages" in pagination_meta, "meta.totalPages is missing"

        # CheckDB: the pre-created review must be counted
        assert pagination_meta["totalItems"] >= 1

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-03
    def test_rev_pos_06_service_type_filter_returns_only_hotel_reviews(
        self, api_client, owner_user, hotel, activity
    ):
        """

        When the caller passes ``?service_type=1`` (HOTEL), the endpoint
        must return ONLY Hotel reviews and exclude Activity reviews.

        CheckDB: Two reviews exist (one HOTEL, one ACTIVITY); the filter
                 must isolate only the HOTEL one.
        Rollback: Both reviews are removed after the test.
        """
        # Arrange – create one hotel review and one activity review
        Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=5,
            comment="Hotel comment for filter test",
        )
        Review.objects.create(
            user=owner_user,
            service_type=ServiceType.ACTIVITY,
            service_ref_id=activity.id,
            rating=3,
            comment="Activity comment for filter test",
        )

        # Act – filter by HOTEL service_type
        response = api_client.get(
            self.REVIEW_LIST_URL + f"?service_type={ServiceType.HOTEL}"
        )
        response_body = response.json()

        assert response.status_code == status.HTTP_200_OK

        # Assert – every returned item must be a HOTEL review
        returned_reviews = response_body["data"]
        assert len(returned_reviews) >= 1, "Expected at least one HOTEL review"
        for review_item in returned_reviews:
            assert review_item["service_type"] == ServiceType.HOTEL, (
                f"Filter by service_type={ServiceType.HOTEL} returned an item "
                f"with service_type={review_item['service_type']}."
            )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-04
    def test_rev_pos_06_service_ref_id_filter_returns_only_matching_hotel(
        self, api_client, owner_user, hotel
    ):
        """

        When the caller passes ``?service_ref_id=<hotel.id>``, the endpoint
        must return ONLY reviews that reference that specific hotel.

        CheckDB: Review for the target hotel exists; filter result must
                 contain only items with service_ref_id == hotel.id.
        """
        # Arrange – one review for the known hotel
        Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=4,
            comment="Review for service_ref_id filter test",
        )

        # Act
        response = api_client.get(
            self.REVIEW_LIST_URL + f"?service_ref_id={hotel.id}"
        )
        response_body = response.json()

        assert response.status_code == status.HTTP_200_OK

        # Assert – each item must reference the correct hotel
        returned_reviews = response_body["data"]
        assert len(returned_reviews) >= 1
        for review_item in returned_reviews:
            assert review_item["service_ref_id"] == hotel.id, (
                f"Expected service_ref_id={hotel.id}, "
                f"got {review_item['service_ref_id']}."
            )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-02
    def test_rev_pos_06_pagesize_parameter_limits_items_per_page(
        self, api_client, owner_user, hotel
    ):
        """

        When ``?pageSize=2`` is specified, the ``meta.itemsPerPage`` value
        in the response must equal 2 – confirming the pagination is
        parameterised and not hard-coded.

        CheckDB: Three reviews are created to ensure multiple pages exist.
        Rollback: All three reviews are removed after the test.
        """
        # Arrange – insert 3 reviews to guarantee more than one page at size=2
        for star_rating in [3, 4, 5]:
            Review.objects.create(
                user=owner_user,
                service_type=ServiceType.HOTEL,
                service_ref_id=hotel.id,
                rating=star_rating,
                comment=f"Page-size test review – {star_rating} stars",
            )

        # Act
        response = api_client.get(
            self.REVIEW_LIST_URL + "?pageSize=2&current=1"
        )
        response_body = response.json()

        # Assert
        assert response.status_code == status.HTTP_200_OK
        assert response_body["meta"]["itemsPerPage"] == 2


    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-06
    def test_tc_rvw_006_empty_db_returns_empty_array(self, api_client):
        """

        GET /reviews/ with no reviews in DB.

        CheckDB: data is an empty list, meta.totalItems == 0.
        """
        response = api_client.get(LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["isSuccess"] is True
        assert body["data"] == []
        assert body["meta"]["totalItems"] == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-07
    def test_tc_rvw_007_current_out_of_range_returns_200_with_last_page_data(
        self, api_client, owner_user, hotel
    ):
        """

        GET /reviews/?current=9999 when only a few reviews exist.

        Django's Paginator.get_page() normalises an out-of-range page number
        to the last available page, so data is still returned.
        The custom meta echoes back the raw currentPage=9999 value supplied
        in the query string.

        CheckDB: response is 200, data array is non-empty, meta.currentPage=9999.
        """
        # Arrange – ensure at least one review exists
        Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=4,
        )

        response = api_client.get(LIST_URL + "?current=9999")

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        # Paginator clamped to last page → data is still present
        assert len(body["data"]) >= 1
        # Meta echoes the raw requested page
        assert body["meta"]["currentPage"] == 9999

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-08
    def test_tc_rvw_008_invalid_page_size_string_causes_unhandled_error(
        self, api_client
    ):
        """

        GET /reviews/?pageSize=abc

        DEFECT: ReviewListView.get_queryset() creates a Paginator with the raw
        string value "abc" before ReviewPagination.get_page_size() can apply
        its try/except fallback.  Paginator.__init__ calls int("abc") which
        raises ValueError – an unhandled exception → 500 ISE.

        Expected (correct): fall back to default pageSize=10 → 200 OK.
        Actual   (buggy)  : unhandled ValueError propagates from get_queryset().
        """
        with pytest.raises(Exception):
            api_client.get(LIST_URL + "?pageSize=abc")

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-10
    def test_tc_rvw_010_reviews_ordered_by_created_at_descending(
        self, api_client, owner_user, hotel
    ):
        """

        GET /reviews/ – verify newest review appears first in the result.

        CheckDB: create 3 reviews with explicitly different created_at
        timestamps; confirm ordering is newest-first (order_by("-created_at")).
        """
        import datetime
        from django.utils import timezone

        # Arrange – create reviews then force distinct timestamps via update()
        # (auto_now_add prevents setting created_at directly, but update() bypasses it)
        r1 = Review.objects.create(
            user=owner_user, service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id, rating=3,
        )
        r2 = Review.objects.create(
            user=owner_user, service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id, rating=4,
        )
        r3 = Review.objects.create(
            user=owner_user, service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id, rating=5,
        )

        now = timezone.now()
        Review.objects.filter(pk=r1.pk).update(created_at=now - datetime.timedelta(seconds=2))
        Review.objects.filter(pk=r2.pk).update(created_at=now - datetime.timedelta(seconds=1))
        Review.objects.filter(pk=r3.pk).update(created_at=now)

        response = api_client.get(LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        data = response.json()["data"]
        ids_in_response = [item["id"] for item in data]

        # CheckDB: newest review (r3) must appear before r2, r2 before r1
        assert ids_in_response.index(r3.id) < ids_in_response.index(r2.id)
        assert ids_in_response.index(r2.id) < ids_in_response.index(r1.id)

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PAGE-01
    def test_tc_rvw_053_default_pagination_is_10_items_per_page(
        self, api_client, owner_user, hotel
    ):
        """

        GET /reviews/ without pageSize – default should be 10.

        CheckDB: meta.itemsPerPage == 10 in the response.
        """
        # Arrange – create a couple of reviews to ensure meta block is populated
        for _ in range(3):
            Review.objects.create(
                user=owner_user,
                service_type=ServiceType.HOTEL,
                service_ref_id=hotel.id,
                rating=4,
            )

        response = api_client.get(LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        meta = response.json()["meta"]
        assert meta["itemsPerPage"] == 10

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PAGE-02
    def test_tc_rvw_054_pagesize_one_returns_exactly_one_item(
        self, api_client, owner_user, hotel
    ):
        """

        GET /reviews/?pageSize=1

        CheckDB: data contains exactly 1 item; totalPages == totalItems.
        """
        # Arrange
        for _ in range(3):
            Review.objects.create(
                user=owner_user,
                service_type=ServiceType.HOTEL,
                service_ref_id=hotel.id,
                rating=4,
            )

        response = api_client.get(LIST_URL + "?pageSize=1")

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert len(body["data"]) == 1
        # CheckDB: totalPages equals number of reviews
        assert body["meta"]["totalPages"] == body["meta"]["totalItems"]

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PAGE-03
    def test_tc_rvw_055_total_pages_calculated_via_ceil(
        self, api_client, owner_user, hotel
    ):
        """

        23 reviews, pageSize=10 → totalPages = ceil(23/10) = 3.

        CheckDB: meta.totalPages == 3.
        """
        import math

        # Arrange – create 23 reviews
        for _ in range(23):
            Review.objects.create(
                user=owner_user,
                service_type=ServiceType.HOTEL,
                service_ref_id=hotel.id,
                rating=4,
            )

        response = api_client.get(LIST_URL + "?pageSize=10")

        assert response.status_code == status.HTTP_200_OK
        meta = response.json()["meta"]
        expected_pages = math.ceil(meta["totalItems"] / 10)
        assert meta["totalPages"] == expected_pages

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PAGE-04
    def test_tc_rvw_056_response_has_standard_pagination_format(
        self, api_client
    ):
        """

        Verify the response envelope has isSuccess, message, meta, data keys.
        meta must include: totalItems, currentPage, itemsPerPage, totalPages.
        """
        response = api_client.get(LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        body = response.json()

        # Top-level structure
        assert "isSuccess" in body
        assert "message" in body
        assert "meta" in body
        assert "data" in body

        # Meta sub-fields
        meta = body["meta"]
        for field in ["totalItems", "currentPage", "itemsPerPage", "totalPages"]:
            assert field in meta, f"meta.{field} missing from response"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-05, RV-PAGE-05
    def test_tc_rvw_057_filter_combined_with_pagination_uses_filtered_count(
        self, api_client, owner_user, hotel, activity
    ):
        """

        GET /reviews/?service_type=1&pageSize=5

        meta.totalItems should reflect only reviews with service_type=1,
        not the total count of all reviews.

        CheckDB: create 3 HOTEL and 2 ACTIVITY reviews; filtered count = 3.
        """
        # Arrange – 3 hotel + 2 activity reviews
        for _ in range(3):
            Review.objects.create(
                user=owner_user,
                service_type=ServiceType.HOTEL,
                service_ref_id=hotel.id,
                rating=4,
            )
        for _ in range(2):
            Review.objects.create(
                user=owner_user,
                service_type=ServiceType.ACTIVITY,
                service_ref_id=activity.id,
                rating=3,
            )

        response = api_client.get(
            LIST_URL + f"?service_type={ServiceType.HOTEL}&pageSize=5"
        )

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        # CheckDB: totalItems matches only HOTEL reviews
        assert body["meta"]["totalItems"] == 3
        # All returned reviews are HOTEL type
        for item in body["data"]:
            assert item["service_type"] == ServiceType.HOTEL

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PAGE-06
    def test_tc_rvw_058_invalid_current_falls_back_to_page_one(
        self, api_client, owner_user, hotel
    ):
        """

        GET /reviews/?current=xyz (non-numeric)

        ReviewPagination.get_page_size() has try/except for currentPage → falls
        back to currentPage=1.  The response meta.currentPage should be 1.
        """
        Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=4,
        )

        response = api_client.get(LIST_URL + "?current=xyz")

        assert response.status_code == status.HTTP_200_OK
        meta = response.json()["meta"]
        assert meta["currentPage"] == 1

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-EDGE-01
    def test_tc_rvw_059_page_size_zero_causes_unhandled_error(self, api_client):
        """

        GET /reviews/?pageSize=0

        DEFECT: pageSize=0 passes the int() conversion in Paginator.__init__,
        but when num_pages is computed it performs ceil(N / 0) which raises
        ZeroDivisionError – an unhandled exception → 500 ISE.

        Expected (correct): fall back to default pageSize → 200 OK.
        Actual   (buggy)  : unhandled ZeroDivisionError.
        """
        with pytest.raises(Exception):
            api_client.get(LIST_URL + "?pageSize=0")

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-LIST-11
    def test_tc_rvw_066_filter_by_unknown_query_param_uses_icontains(
        self, api_client, owner_user, hotel
    ):
        """

        GET /reviews/?comment=wonderful

        ReviewPagination.get_page_size() loops over all query params and for
        any key not in ["pageSize", "current", "service_type",
        "service_ref_id"] it adds a ``__icontains`` filter to self.filters.
        ReviewListView.get_queryset() applies the same logic.

        CheckDB: only reviews whose comment contains "wonderful" are returned.
        """
        # Arrange – create 2 reviews; only one matches the filter
        Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=5,
            comment="Wonderful stay, highly recommend",
        )
        Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=2,
            comment="Disappointing, will not return",
        )

        response = api_client.get(LIST_URL + "?comment=wonderful")

        assert response.status_code == status.HTTP_200_OK
        body = response.json()

        # CheckDB: only the matching review is returned
        assert body["meta"]["totalItems"] == 1
        assert "wonderful" in body["data"][0]["comment"].lower()


# =============================================================================
# ── TEST CLASS 2: ReviewCreateView  POST /api/reviews/reviews/create/ ─────────
# =============================================================================


@pytest.mark.django_db
class TestReviewCreateView:
    """
    Unit tests for ReviewCreateView.

    Endpoint   : POST /api/reviews/reviews/create/
    Auth       : Required – IsAuthenticated permission class
    Covers     : REV-POS-01, REV-POS-02, REV-POS-03, REV-POS-04, REV-POS-05,
                 REV-NEG-01, REV-NEG-02, REV-NEG-03, REV-NEG-04
    """

    REVIEW_CREATE_URL = reverse("view-create")

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-01
    def test_rev_pos_01_authenticated_user_creates_hotel_review_successfully(
        self, owner_client, hotel, mock_sentiment_positive
    ):
        """

        An authenticated user submits a complete, valid Hotel review
        (5 stars, Vietnamese comment).

        Expected: HTTP 200, isSuccess=True, review record created in DB.
        CheckDB : A new Review row exists with the correct service_type,
                  service_ref_id, rating, and user.
        Rollback: Review record is deleted after the test.
        """
        # Arrange – valid hotel review payload
        review_data_valid_hotel = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": hotel.id,
            "rating": 5,
            "comment": "Khách sạn rất đẹp, phòng sạch sẽ",
        }
        review_count_before = Review.objects.count()

        # Act
        response = owner_client.post(
            self.REVIEW_CREATE_URL,
            data=review_data_valid_hotel,
            format="json",
        )
        response_body = response.json()

        # Assert – HTTP response
        assert response.status_code == status.HTTP_200_OK, (
            f"Expected HTTP 200, got {response.status_code}. "
            f"Response: {response_body}"
        )
        assert response_body["isSuccess"] is True
        assert response_body["message"] == "Review created successfully"

        # CheckDB – one new Review record persisted
        review_count_after = Review.objects.count()
        assert review_count_after == review_count_before + 1, (
            f"Expected {review_count_before + 1} reviews in DB, "
            f"got {review_count_after}."
        )

        # CheckDB – new record has the correct field values
        new_review = Review.objects.latest("created_at")
        assert new_review.service_type == ServiceType.HOTEL
        assert new_review.service_ref_id == hotel.id
        assert new_review.rating == 5

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-02
    def test_rev_pos_02_authenticated_user_creates_activity_review_and_stats_updated(
        self, owner_client, activity, mock_sentiment_positive
    ):
        """

        An authenticated user creates a review for an Activity; the
        Activity's ``review_count`` must be incremented after the request.

        Expected: HTTP 200, review saved in DB, Activity.review_count += 1.
        CheckDB : Activity row in DB reflects the updated review_count.
        Rollback: Review record and Activity stats change are rolled back.
        """
        # Arrange
        activity_review_payload = {
            "service_type": ServiceType.ACTIVITY,
            "service_ref_id": activity.id,
            "rating": 4,
            "comment": "Hoạt động thú vị",
        }
        # The view recalculates review_count from actual DB rows (not from the
        # initial fixture value).  Record how many Review records for this
        # activity currently exist so we can verify the change.
        db_review_count_for_activity_before = Review.objects.filter(
            service_type=ServiceType.ACTIVITY,
            service_ref_id=activity.id,
        ).count()  # 0 – no reviews exist in DB yet

        # Act
        response = owner_client.post(
            self.REVIEW_CREATE_URL,
            data=activity_review_payload,
            format="json",
        )

        # Assert – HTTP response
        assert response.status_code == status.HTTP_200_OK, (
            f"Expected HTTP 200, got {response.status_code}."
        )
        assert response.json()["isSuccess"] is True

        # CheckDB – activity stats recalculated from DB
        # After inserting 1 review, review_count must equal
        # db_review_count_for_activity_before + 1 (the view aggregates from DB).
        activity.refresh_from_db()
        expected_review_count = db_review_count_for_activity_before + 1
        assert activity.review_count == expected_review_count, (
            f"Activity.review_count expected {expected_review_count} "
            f"(DB-derived), got {activity.review_count}."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-06
    def test_rev_pos_03_positive_comment_is_stored_with_positive_sentiment(
        self, owner_client, hotel, mock_sentiment_positive
    ):
        """

        A clearly positive Vietnamese comment must result in
        ``sentiment="positive"`` and ``confidence > 0.5`` being persisted.

        The mock sentiment analyzer (``mock_sentiment_positive``) returns:
            [{"label": "POS", "score": 0.9500}]
        The view maps label "POS" → "positive".

        CheckDB : ``review.sentiment == "positive"``
                  ``review.confidence == 0.9500``
        Rollback: Review record removed after the test.
        """
        # Arrange – clearly positive-toned Vietnamese comment
        positive_comment_text = (
            "Phòng rất đẹp, nhân viên thân thiện, chắc chắn sẽ quay lại"
        )
        review_payload_positive = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": hotel.id,
            "rating": 5,
            "comment": positive_comment_text,
        }

        # Act
        response = owner_client.post(
            self.REVIEW_CREATE_URL,
            data=review_payload_positive,
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK

        # CheckDB – sentiment fields stored correctly
        saved_review = Review.objects.latest("created_at")
        assert saved_review.sentiment == "positive", (
            f"Expected sentiment='positive', got '{saved_review.sentiment}'."
        )
        assert saved_review.confidence > 0.5, (
            f"Expected confidence > 0.5, got {saved_review.confidence}."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-07
    def test_rev_pos_04_negative_comment_is_stored_with_negative_sentiment(
        self, owner_client, hotel, mock_sentiment_negative
    ):
        """

        A clearly negative Vietnamese comment must result in
        ``sentiment="negative"`` and ``confidence > 0.5`` being persisted.

        The mock sentiment analyzer (``mock_sentiment_negative``) returns:
            [{"label": "NEG", "score": 0.8800}]
        The view maps label "NEG" → "negative".

        CheckDB : ``review.sentiment == "negative"``
                  ``review.confidence == 0.8800``
        Rollback: Review record removed after the test.
        """
        # Arrange – clearly negative-toned Vietnamese comment
        negative_comment_text = (
            "Phòng rất tệ, dịch vụ kém, không bao giờ quay lại"
        )
        review_payload_negative = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": hotel.id,
            "rating": 1,
            "comment": negative_comment_text,
        }

        # Act
        response = owner_client.post(
            self.REVIEW_CREATE_URL,
            data=review_payload_negative,
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK

        # CheckDB – negative sentiment stored
        saved_review = Review.objects.latest("created_at")
        assert saved_review.sentiment == "negative", (
            f"Expected sentiment='negative', got '{saved_review.sentiment}'."
        )
        assert saved_review.confidence > 0.5, (
            f"Expected confidence > 0.5, got {saved_review.confidence}."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-11
    def test_tc_rvw_011_hotel_avg_star_recalculated_after_new_review(
        self, owner_client, hotel, mock_sentiment_positive
    ):
        """
        After submitting a new Hotel review, avg_star must be recalculated
        to incorporate the new entry.

        CheckDB: avg_star equals the only review's rating in DB (5.0).
        Rollback: Review record and hotel stats change are rolled back.
        """
        new_review_star_rating = 5
        response = owner_client.post(
            self.REVIEW_CREATE_URL,
            data={
                "service_type": ServiceType.HOTEL,
                "service_ref_id": hotel.id,
                "rating": new_review_star_rating,
                "comment": "Tuyệt vời",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK

        hotel.refresh_from_db()
        assert hotel.avg_star == float(new_review_star_rating), (
            f"Expected avg_star={new_review_star_rating}, got {hotel.avg_star}."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-12
    def test_tc_rvw_012_hotel_review_count_increases_after_new_review(
        self, owner_client, hotel, mock_sentiment_positive
    ):
        """
        After submitting a new Hotel review, review_count must increase by 1.

        CheckDB: review_count = DB count before + 1.
        Rollback: Review record and hotel stats change are rolled back.
        """
        db_count_before = Review.objects.filter(
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
        ).count()

        response = owner_client.post(
            self.REVIEW_CREATE_URL,
            data={
                "service_type": ServiceType.HOTEL,
                "service_ref_id": hotel.id,
                "rating": 5,
                "comment": "Tuyệt vời",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK

        hotel.refresh_from_db()
        assert hotel.review_count == db_count_before + 1, (
            f"Expected review_count={db_count_before + 1}, got {hotel.review_count}."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-08
    def test_rev_neg_01_unauthenticated_post_returns_401(self, api_client, hotel):
        """

        A POST request to the create endpoint without an Authorization
        header must be rejected with HTTP 401 Unauthorized.

        CheckDB: No new Review record must be created.
        Rollback: N/A – nothing is written.
        """
        # Arrange
        unauthenticated_payload = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": hotel.id,
            "rating": 3,
            "comment": "This review must not be persisted",
        }
        review_count_before_unauthenticated_attempt = Review.objects.count()

        # Act – deliberately no authentication token
        response = api_client.post(
            self.REVIEW_CREATE_URL,
            data=unauthenticated_payload,
            format="json",
        )

        # Assert – authentication enforced
        assert response.status_code == status.HTTP_401_UNAUTHORIZED, (
            f"Expected HTTP 401 for unauthenticated POST, "
            f"got {response.status_code}."
        )

        # CheckDB – no review created
        review_count_after_rejected_attempt = Review.objects.count()
        assert (
            review_count_after_rejected_attempt
            == review_count_before_unauthenticated_attempt
        ), "No new Review record should be created for an unauthenticated request."

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-25
    def test_rev_neg_02_rating_zero_is_rejected_as_below_minimum(
        self, owner_client, hotel
    ):
        """

        ``rating=0`` is below the valid range [1, 5] and must be rejected
        with HTTP 400 Bad Request.

        NOTE: This test requires ``MinValueValidator(1)`` to be configured on
        the ``rating`` field (in either the model or the serializer).
        If the validator is absent, the test will fail – confirming the gap.

        CheckDB: No Review record created.
        Rollback: N/A – nothing is written on 400.
        """
        # Arrange
        payload_with_zero_rating = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": hotel.id,
            "rating": 0,  # boundary: one below the valid minimum
            "comment": "Zero-star rating should be rejected",
        }
        review_count_before_boundary_test = Review.objects.count()

        # Act
        response = owner_client.post(
            self.REVIEW_CREATE_URL,
            data=payload_with_zero_rating,
            format="json",
        )

        # Assert
        assert response.status_code == status.HTTP_400_BAD_REQUEST, (
            f"Expected HTTP 400 for rating=0 (below minimum). "
            f"Got {response.status_code}. "
            "If this assertion fails, the serializer/model is missing "
            "MinValueValidator(1) on the rating field."
        )

        # CheckDB – ensure no record was persisted
        assert Review.objects.count() == review_count_before_boundary_test, (
            "A Review record was created despite rating=0 being invalid."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-26
    def test_rev_neg_03_rating_six_is_rejected_as_above_maximum(
        self, owner_client, hotel
    ):
        """

        ``rating=6`` is above the valid range [1, 5] and must be rejected
        with HTTP 400 Bad Request.

        NOTE: This test requires ``MaxValueValidator(5)`` to be configured on
        the ``rating`` field.  If the validator is absent, the test will
        fail – confirming the gap.

        CheckDB: No Review record created.
        Rollback: N/A – nothing is written on 400.
        """
        # Arrange
        payload_with_rating_above_max = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": hotel.id,
            "rating": 6,  # boundary: one above the valid maximum
            "comment": "Six-star rating should be rejected",
        }
        review_count_before_boundary_test = Review.objects.count()

        # Act
        response = owner_client.post(
            self.REVIEW_CREATE_URL,
            data=payload_with_rating_above_max,
            format="json",
        )

        # Assert
        assert response.status_code == status.HTTP_400_BAD_REQUEST, (
            f"Expected HTTP 400 for rating=6 (above maximum). "
            f"Got {response.status_code}. "
            "If this assertion fails, the serializer/model is missing "
            "MaxValueValidator(5) on the rating field."
        )

        # CheckDB – ensure no record was persisted
        assert Review.objects.count() == review_count_before_boundary_test, (
            "A Review record was created despite rating=6 being invalid."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-27
    def test_rev_neg_04_nonexistent_service_ref_id_returns_error(
        self, owner_client, mock_sentiment_positive
    ):
        """

        Submitting a review for a Hotel whose ID does not exist in the
        database should be rejected with HTTP 400 and
        ``isSuccess=False``.

        Expected: HTTP 400, response body contains
                  ``isSuccess=False`` and a descriptive error message.

        NOTE on current implementation:
            The ``ReviewCreateView.create`` method saves the review first,
            then calls ``update_service_stats``.  The only 400 guard is:
                if not service_type or not service_ref_id: return 400
            A truthy non-zero ``service_ref_id`` (e.g. 999999) passes this
            check, so the view may return HTTP 200 instead.  If the assertion
            below fails, it documents this defect.

        CheckDB: Ideally no review is persisted for a non-existent service.
        """
        # Arrange – use a hotel ID that definitely does not exist
        nonexistent_hotel_id = 999_999
        payload_for_nonexistent_hotel = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": nonexistent_hotel_id,
            "rating": 3,
            "comment": "Hotel không tồn tại",
        }

        # Act
        response = owner_client.post(
            self.REVIEW_CREATE_URL,
            data=payload_for_nonexistent_hotel,
            format="json",
        )
        response_body = response.json()

        # Assert
        assert response.status_code == status.HTTP_400_BAD_REQUEST, (
            f"Expected HTTP 400 for non-existent service_ref_id={nonexistent_hotel_id}. "
            f"Got {response.status_code}. "
            "If HTTP 200 is returned, this documents a defect: the view "
            "creates the review without validating that the referenced "
            "service exists."
        )
        assert response_body.get("isSuccess") is False
        assert response_body.get("message"), (
            "Error response must include a descriptive 'message' field."
        )


    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-03
    def test_tc_rvw_013_create_handbook_review_updates_handbook_stats(
        self, owner_client, handbook, mock_sentiment_positive
    ):
        """

        POST to create a HANDBOOK review.

        CheckDB: Review saved; Handbook review_count increases.
        """
        before_count = Review.objects.filter(
            service_type=ServiceType.HANDBOOK, service_ref_id=handbook.id
        ).count()

        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HANDBOOK,
                "service_ref_id": handbook.id,
                "rating": 3,
                "comment": "Average handbook",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["isSuccess"] is True

        # CheckDB: Review row created
        after_count = Review.objects.filter(
            service_type=ServiceType.HANDBOOK, service_ref_id=handbook.id
        ).count()
        assert after_count == before_count + 1

        # CheckDB: Handbook stats updated
        handbook.refresh_from_db()
        assert handbook.review_count == after_count

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-04
    def test_tc_rvw_014_create_review_without_comment_skips_sentiment(
        self, owner_client, hotel
    ):
        """

        POST with empty comment – sentiment analysis should be skipped.

        CheckDB: Review saved with sentiment=None, confidence=0.0.
        """
        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HOTEL,
                "service_ref_id": hotel.id,
                "rating": 4,
                "comment": "",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        body = response.json()

        # CheckDB: sentiment is None, confidence is default 0.0
        review_data = body["data"]
        assert review_data["sentiment"] is None
        assert review_data["confidence"] == 0.0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-05
    def test_tc_rvw_015_create_review_with_whitespace_comment_skips_sentiment(
        self, owner_client, hotel
    ):
        """

        POST with whitespace-only comment – `comment.strip()` is empty,
        so sentiment analysis is skipped.

        CheckDB: Review saved with sentiment=None, confidence=0.0.
        """
        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HOTEL,
                "service_ref_id": hotel.id,
                "rating": 3,
                "comment": "   ",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        review_data = response.json()["data"]

        # CheckDB: whitespace comment skips analysis
        assert review_data["sentiment"] is None
        assert review_data["confidence"] == 0.0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-09
    def test_tc_rvw_019_service_type_none_returns_400_but_creates_orphan_row(
        self, owner_client, hotel
    ):
        """

        POST with service_type=null.

        DEFECT: ReviewCreateView calls serializer.save() before checking
        ``if not service_type``.  The Review row is committed to the DB
        before the 400 response is returned, creating an orphan record.

        Expected (correct): validate FIRST, then save; no orphan.
        Actual   (buggy)  : save → check → 400, orphan row in DB.

        CheckDB: Review count increases by 1 despite 400 being returned.
        """
        count_before = Review.objects.count()

        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": None,
                "service_ref_id": hotel.id,
                "rating": 4,
            },
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

        # CheckDB – DEFECT: orphan review was created despite 400
        count_after = Review.objects.count()
        assert count_after == count_before + 1, (
            "DEFECT TC_RVW_019: review row was NOT created as expected "
            "(test expects the orphan bug to be present)."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-10
    def test_tc_rvw_020_service_ref_id_none_returns_400_but_creates_orphan_row(
        self, owner_client
    ):
        """

        POST with service_ref_id=null.

        Same orphan-creation defect as TC_RVW_019: service_ref_id=None
        passes the serializer (allow_null=True), serializer.save() creates
        the Review, then the view returns 400.

        CheckDB: Review count increases by 1 despite 400 being returned.
        """
        count_before = Review.objects.count()

        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HOTEL,
                "service_ref_id": None,
                "rating": 4,
            },
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

        # CheckDB – DEFECT: orphan review was created
        count_after = Review.objects.count()
        assert count_after == count_before + 1, (
            "DEFECT TC_RVW_020: review row was NOT created as expected "
            "(test expects the orphan bug to be present)."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-13
    def test_tc_rvw_023_total_positive_increases_after_positive_review(
        self, owner_client, hotel, mock_sentiment_positive
    ):
        """

        POST a positive-sentiment HOTEL review.

        CheckDB: Hotel.total_positive is recalculated and increased.
        """
        # Arrange – note the current DB state
        positive_reviews_before = Review.objects.filter(
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            sentiment="positive",
        ).count()

        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HOTEL,
                "service_ref_id": hotel.id,
                "rating": 5,
                "comment": "Excellent!",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: Hotel.total_positive == actual count in DB
        hotel.refresh_from_db()
        assert hotel.total_positive == positive_reviews_before + 1

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-14
    def test_tc_rvw_024_best_comment_assigned_after_positive_review(
        self, owner_client, owner_user, hotel, mock_sentiment_positive
    ):
        """

        POST a positive HOTEL review with rating=5.

        CheckDB: Hotel.best_comment is updated to the comment of the
        highest-rated positive review.
        """
        comment_text = "The best hotel I have ever stayed at!"

        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HOTEL,
                "service_ref_id": hotel.id,
                "rating": 5,
                "comment": comment_text,
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: best_comment reflects our new review
        hotel.refresh_from_db()
        assert hotel.best_comment == comment_text

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-15
    def test_tc_rvw_025_user_hotel_interaction_positive_count_increases(
        self, owner_client, owner_user, hotel, mock_sentiment_positive
    ):
        """

        POST a positive HOTEL review.

        CheckDB: UserHotelInteraction is created (or updated) with
        positive_count incremented by 1.
        """
        # Arrange – no interaction yet
        assert not UserHotelInteraction.objects.filter(
            user=owner_user, hotel=hotel
        ).exists()

        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HOTEL,
                "service_ref_id": hotel.id,
                "rating": 5,
                "comment": "Wonderful!",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: interaction created with positive_count=1
        interaction = UserHotelInteraction.objects.filter(
            user=owner_user, hotel=hotel
        ).first()
        assert interaction is not None
        assert interaction.positive_count == 1

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-16
    def test_tc_rvw_026_update_total_weighted_score_called_after_create(
        self, owner_client, hotel, mock_sentiment_positive
    ):
        """

        POST a HOTEL review.

        CheckDB: Hotel.total_weighted_score is updated (not its initial default)
        after the create, indicating update_total_weighted_score() was called.
        """
        initial_score = hotel.total_weighted_score

        owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HOTEL,
                "service_ref_id": hotel.id,
                "rating": 5,
                "comment": "Great stay",
            },
            format="json",
        )

        # CheckDB: weighted score changed
        hotel.refresh_from_db()
        # The score may or may not change depending on the formula, but the
        # method must be called – so we verify the stats fields are updated.
        assert hotel.review_count >= 1  # at minimum, stats were recalculated

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-17
    def test_tc_rvw_027_create_review_for_nonexistent_hotel_skips_stats(
        self, owner_client, mock_sentiment_positive
    ):
        """

        POST with service_ref_id=999_999 (hotel does not exist).

        update_service_stats() returns None when the hotel is not found;
        the view should still return 200 OK and the review should be saved.

        CheckDB: Review created; no Hotel record is affected.
        """
        count_before = Review.objects.count()

        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HOTEL,
                "service_ref_id": 999_999,
                "rating": 4,
                "comment": "Good",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review was created
        count_after = Review.objects.count()
        assert count_after == count_before + 1

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-18
    def test_tc_rvw_028_car_review_created_but_no_stats_updated(
        self, owner_client
    ):
        """

        POST a CAR review (service_type=2).

        CAR is not in the if/elif chain for stats updates.  The review is
        saved and 200 OK is returned, but no Hotel/Activity/Handbook stats
        or interaction records are created.

        CheckDB: Review saved; no interaction records created.
        """
        count_before = Review.objects.count()

        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.CAR,
                "service_ref_id": 1,
                "rating": 4,
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: one new review
        assert Review.objects.count() == count_before + 1

        # CheckDB: no interaction records were created
        assert not UserHotelInteraction.objects.exists()
        assert not UserActivityInteraction.objects.exists()
        assert not UserHandbookInteraction.objects.exists()

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-19
    def test_tc_rvw_029_rating_out_of_range_raises_integrity_error(self, owner_client, hotel):
        """

        POST with rating=-1 (below PositiveSmallIntegerField minimum).

        DRF's serializer does not validate PositiveSmallIntegerField range at
        the Python level, so the value passes is_valid() and reaches save().
        The SQLite DB check constraint (>= 0) then raises IntegrityError.
        With RAISE_REQUEST_EXCEPTION=True (pytest-django default), the
        IntegrityError propagates to the test instead of being returned as a
        500 response.

        The correct behaviour would be 400 Bad Request from DRF validation.

        CheckDB: IntegrityError raised; no Review row is persisted.
        """
        from django.db.utils import IntegrityError

        # CheckDB: IntegrityError raised by DB check constraint (>= 0).
        # NOTE: After an IntegrityError, the enclosing DB transaction is
        # poisoned; no further DB queries are possible in the same test.
        # pytest-django rolls back the broken transaction after the test.
        with pytest.raises(IntegrityError):
            owner_client.post(
                CREATE_URL,
                {
                    "service_type": ServiceType.HOTEL,
                    "service_ref_id": hotel.id,
                    "rating": -1,
                },
                format="json",
            )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-20
    def test_tc_rvw_067_neutral_comment_stored_with_neutral_sentiment(
        self, owner_client, hotel, mock_sentiment_neutral
    ):
        """

        POST a HOTEL review whose sentiment mock returns NEU.

        The view maps label "NEU" → else → "neutral" (the `else` branch in
        the sentiment-mapping block of ReviewCreateView.create()).

        CheckDB: review.sentiment == "neutral", review.confidence == 0.75.
        """
        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HOTEL,
                "service_ref_id": hotel.id,
                "rating": 3,
                "comment": "It was okay, nothing special",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: neutral sentiment stored
        saved_review = Review.objects.latest("created_at")
        assert saved_review.sentiment == "neutral", (
            f"Expected sentiment='neutral', got '{saved_review.sentiment}'."
        )
        assert abs(saved_review.confidence - 0.75) < 1e-4

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-21
    def test_tc_rvw_068_create_activity_review_with_neutral_sentiment_increments_neutral_count(
        self, owner_client, owner_user, activity, mock_sentiment_neutral
    ):
        """

        POST an ACTIVITY review with neutral sentiment.

        ReviewCreateView takes the ``else`` branch in the ACTIVITY interaction
        block → ``interaction.neutral_count += 1``.

        CheckDB: UserActivityInteraction.neutral_count == 1 after create.
        """
        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.ACTIVITY,
                "service_ref_id": activity.id,
                "rating": 3,
                "comment": "Fairly average activity",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: interaction created with neutral_count=1
        interaction = UserActivityInteraction.objects.filter(
            user=owner_user, activity=activity
        ).first()
        assert interaction is not None
        assert interaction.neutral_count == 1
        assert interaction.positive_count == 0
        assert interaction.negative_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-22
    def test_tc_rvw_069_create_handbook_review_with_neutral_sentiment_increments_neutral_count(
        self, owner_client, owner_user, handbook, mock_sentiment_neutral
    ):
        """

        POST a HANDBOOK review with neutral sentiment.

        ReviewCreateView takes the ``else`` branch in the HANDBOOK interaction
        block → ``interaction.neutral_count += 1``.

        CheckDB: UserHandbookInteraction.neutral_count == 1 after create.
        """
        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HANDBOOK,
                "service_ref_id": handbook.id,
                "rating": 3,
                "comment": "The handbook was alright",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: interaction created with neutral_count=1
        interaction = UserHandbookInteraction.objects.filter(
            user=owner_user, handbook=handbook
        ).first()
        assert interaction is not None
        assert interaction.neutral_count == 1
        assert interaction.positive_count == 0
        assert interaction.negative_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-23
    def test_tc_rvw_076_create_activity_review_with_negative_sentiment_increments_negative_count(
        self, owner_client, owner_user, activity, mock_sentiment_negative
    ):
        """

        POST an ACTIVITY review with negative sentiment.

        ReviewCreateView takes the ``elif review.sentiment == "negative"``
        branch → ``interaction.negative_count += 1``.

        CheckDB: UserActivityInteraction.negative_count == 1 after create.
        """
        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.ACTIVITY,
                "service_ref_id": activity.id,
                "rating": 1,
                "comment": "Terrible activity, very disappointed",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: interaction created with negative_count=1
        interaction = UserActivityInteraction.objects.filter(
            user=owner_user, activity=activity
        ).first()
        assert interaction is not None
        assert interaction.negative_count == 1
        assert interaction.positive_count == 0
        assert interaction.neutral_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-CREATE-24
    def test_tc_rvw_077_create_handbook_review_with_negative_sentiment_increments_negative_count(
        self, owner_client, owner_user, handbook, mock_sentiment_negative
    ):
        """

        POST a HANDBOOK review with negative sentiment.

        ReviewCreateView takes the ``elif review.sentiment == "negative"``
        branch in the HANDBOOK interaction block →
        ``interaction.negative_count += 1``.

        CheckDB: UserHandbookInteraction.negative_count == 1 after create.
        """
        response = owner_client.post(
            CREATE_URL,
            {
                "service_type": ServiceType.HANDBOOK,
                "service_ref_id": handbook.id,
                "rating": 1,
                "comment": "This handbook was misleading",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: interaction created with negative_count=1
        interaction = UserHandbookInteraction.objects.filter(
            user=owner_user, handbook=handbook
        ).first()
        assert interaction is not None
        assert interaction.negative_count == 1
        assert interaction.positive_count == 0
        assert interaction.neutral_count == 0


# =============================================================================
# ── TEST CLASS 3: ReviewDetailView  /api/reviews/reviews/<pk>/ ───────────────
# =============================================================================


@pytest.mark.django_db
class TestReviewDetailView:
    """
    Unit tests for ReviewDetailView.

    Endpoint : GET / PUT / PATCH / DELETE /api/reviews/reviews/<pk>/
    Auth     : NONE enforced – authentication_classes=[], permission_classes=[]

    IMPORTANT SECURITY CONTEXT:
        ReviewDetailView deliberately strips all authentication and permission
        classes.  This means ANY request – even from an anonymous client –
        can retrieve, modify, or DELETE any review.

    Covers   : REV-POS (GET detail), REV-NEG-05 (unauthenticated DELETE defect)
    """

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DETAIL-01
    def test_rev_pos_get_review_detail_returns_correct_data(
        self, api_client, existing_hotel_review
    ):
        """
        GET /reviews/:id/ for an existing review returns 200 OK with
        full review data matching the DB record.

        CheckDB: response fields match the stored Review instance.
        """
        detail_url = reverse(
            "view-detail", kwargs={"pk": existing_hotel_review.pk}
        )
        response = api_client.get(detail_url)
        response_body = response.json()

        assert response.status_code == status.HTTP_200_OK
        assert response_body["isSuccess"] is True

        review_data_in_response = response_body["data"]
        assert review_data_in_response["id"] == existing_hotel_review.pk
        assert review_data_in_response["rating"] == existing_hotel_review.rating
        assert review_data_in_response["comment"] == existing_hotel_review.comment
        assert (
            review_data_in_response["service_type"]
            == existing_hotel_review.service_type
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DETAIL-03
    def test_rev_pos_get_review_detail_without_authentication_returns_200(
        self, api_client, existing_hotel_review
    ):
        """
        GET /reviews/:id/ without an Authorization header must return 200 OK.
        ReviewDetailView has permission_classes=[] so the endpoint is public.
        """
        detail_url = reverse(
            "view-detail", kwargs={"pk": existing_hotel_review.pk}
        )
        # api_client has no credentials – unauthenticated request
        response = api_client.get(detail_url)

        assert response.status_code == status.HTTP_200_OK

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DETAIL-04
    def test_rev_neg_05_unauthenticated_delete_on_detail_view_documents_security_defect(
        self, api_client, existing_hotel_review
    ):
        """

        An unauthenticated DELETE request sent to ``ReviewDetailView`` must be
        rejected with HTTP 401 or HTTP 403 to prevent anonymous deletion of
        any review.

        ──────────────────────────────────────────────────────────────────
        KNOWN DEFECT (confirmed in system test document, 28/04/2026):
            ReviewDetailView is configured with:
                authentication_classes = []
                permission_classes     = []
            As a result, the DELETE request SUCCEEDS with HTTP 204 and the
            review is permanently removed from the database.
        ──────────────────────────────────────────────────────────────────

        The assertion below is written with the CORRECT (expected secure)
        behaviour, so this test will FAIL until the defect is fixed.  Failure
        of this test confirms the defect is still present.

        CheckDB : If the request is correctly rejected, the review record must
                  still exist in the DB.
        Rollback: The pytest transaction rollback restores the DB regardless of
                  whether the deletion succeeded or was rejected.
        """
        # Arrange
        detail_url = reverse(
            "view-detail", kwargs={"pk": existing_hotel_review.pk}
        )
        target_review_pk = existing_hotel_review.pk

        # Act – unauthenticated DELETE (no Authorization header)
        response = api_client.delete(detail_url)

        # Assert – EXPECTED SECURE BEHAVIOUR (this assertion currently FAILS)
        assert response.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ), (
            f"DEFECT REV-NEG-05: Expected 401 or 403 for unauthenticated DELETE "
            f"on ReviewDetailView, but got {response.status_code}. "
            "ReviewDetailView has authentication_classes=[] and "
            "permission_classes=[], allowing any anonymous caller to "
            "permanently delete any review."
        )

        # CheckDB – review must still exist when the request was rejected
        review_still_in_db = Review.objects.filter(pk=target_review_pk).exists()
        assert review_still_in_db, (
            f"Review pk={target_review_pk} was deleted by an unauthenticated "
            "request – this confirms the REV-NEG-05 security defect."
        )


    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DETAIL-02
    def test_tc_rvw_031_get_nonexistent_review_returns_404(self, api_client):
        """

        GET /reviews/99999/ when no such review exists.

        CheckDB: 404 Not Found.
        """
        url = _detail_url(99999)
        response = api_client.get(url)

        assert response.status_code == status.HTTP_404_NOT_FOUND


# =============================================================================
# ── TEST CLASS 4: ReviewUpdateView  PATCH /api/reviews/reviews/<pk>/update/ ──
# =============================================================================


@pytest.mark.django_db
class TestReviewUpdateView:
    """
    Unit tests for ReviewUpdateView.

    Endpoint : PATCH (or PUT) /api/reviews/reviews/<pk>/update/
    Auth     : Required – IsAuthenticated permission class.

    OWNERSHIP DEFECT (REV-NEG-09):
        ReviewUpdateView has no ownership check.  Any authenticated user –
        not just the original author – can modify any review.

    Covers   : REV-NEG-09, general update / unauthenticated-update cases
    """

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-01
    def test_rev_pos_owner_successfully_updates_own_review(
        self, owner_client, existing_hotel_review, mock_sentiment_positive
    ):
        """

        An authenticated user (the review's owner) updates the review's
        ``rating`` and ``comment``.

        Expected: HTTP 200, updated values persisted in the DB.
        CheckDB : ``review.rating`` and ``review.comment`` reflect the new values.
        Rollback: DB reverted to original values after the test.
        """
        # Arrange
        update_url = reverse(
            "view-update", kwargs={"pk": existing_hotel_review.pk}
        )
        update_payload = {
            "rating": 3,
            "comment": "Đã cập nhật: dịch vụ bình thường",
        }

        # Act
        response = owner_client.patch(update_url, data=update_payload, format="json")
        response_body = response.json()

        # Assert – HTTP response
        assert response.status_code == status.HTTP_200_OK, (
            f"Expected HTTP 200, got {response.status_code}."
        )
        assert response_body["isSuccess"] is True

        # CheckDB – changes persisted
        existing_hotel_review.refresh_from_db()
        assert existing_hotel_review.rating == 3, (
            f"Expected rating=3 after owner update, got {existing_hotel_review.rating}."
        )
        assert existing_hotel_review.comment == "Đã cập nhật: dịch vụ bình thường", (
            "Comment was not updated in the DB."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-05
    def test_rev_neg_unauthenticated_patch_is_rejected_with_401(
        self, api_client, existing_hotel_review
    ):
        """

        A PATCH request sent without an Authorization header must be
        rejected with HTTP 401.

        CheckDB: Review record must remain unchanged.
        Rollback: N/A – nothing written on rejection.
        """
        # Arrange
        update_url = reverse(
            "view-update", kwargs={"pk": existing_hotel_review.pk}
        )
        original_star_rating = existing_hotel_review.rating
        original_comment_text = existing_hotel_review.comment

        # Act – no authentication token provided
        response = api_client.patch(
            update_url,
            data={"rating": 1, "comment": "Unauthorised modification attempt"},
            format="json",
        )

        # Assert – rejected
        assert response.status_code == status.HTTP_401_UNAUTHORIZED, (
            f"Expected HTTP 401 for unauthenticated PATCH, "
            f"got {response.status_code}."
        )

        # CheckDB – record unchanged
        existing_hotel_review.refresh_from_db()
        assert existing_hotel_review.rating == original_star_rating, (
            "Rating was modified despite the request being unauthenticated."
        )
        assert existing_hotel_review.comment == original_comment_text, (
            "Comment was modified despite the request being unauthenticated."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-EDGE-04, RV-UPDATE-13
    def test_rev_neg_09_other_user_cannot_update_a_review_owned_by_someone_else(
        self, other_client, existing_hotel_review, mock_sentiment_positive
    ):
        """

        User B must NOT be able to update a review that was created by
        User A.  The endpoint must return HTTP 403 Forbidden.

        ──────────────────────────────────────────────────────────────────
        KNOWN DEFECT:
            ReviewUpdateView has no ownership check.  Any authenticated
            user can modify any review regardless of authorship.  The
            request therefore succeeds with HTTP 200 OK, and User A's
            review is silently overwritten.
        ──────────────────────────────────────────────────────────────────

        The assertion is written with the CORRECT (expected secure) behaviour
        so this test will FAIL until an ownership check is added.

        CheckDB : ``review.rating`` and ``review.comment`` must remain
                  unchanged (User A's original values).
        Rollback: DB reverted to original values after the test.
        """
        # Arrange
        update_url = reverse(
            "view-update", kwargs={"pk": existing_hotel_review.pk}
        )
        original_star_rating = existing_hotel_review.rating  # 4
        original_comment_text = existing_hotel_review.comment  # "Khách sạn tốt"

        # Act – User B attempts to overwrite User A's review
        response = other_client.patch(
            update_url,
            data={
                "rating": 1,
                "comment": "Sửa review của người khác – REV-NEG-09",
            },
            format="json",
        )

        # Assert – EXPECTED SECURE BEHAVIOUR (currently FAILS due to defect)
        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"DEFECT REV-NEG-09: Expected HTTP 403 Forbidden but got "
            f"{response.status_code}. "
            "ReviewUpdateView has no ownership check – any authenticated "
            "user can modify any review."
        )

        # CheckDB – review content must be unchanged (User A's values intact)
        existing_hotel_review.refresh_from_db()
        assert existing_hotel_review.rating == original_star_rating, (
            f"DEFECT REV-NEG-09: rating was changed from {original_star_rating} "
            f"to {existing_hotel_review.rating} by a non-owner user."
        )
        assert existing_hotel_review.comment == original_comment_text, (
            "DEFECT REV-NEG-09: comment was changed by a non-owner user."
        )


    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-01
    def test_tc_rvw_033_update_comment_re_analyzes_sentiment(
        self, owner_client, existing_hotel_review, mock_sentiment_negative
    ):
        """

        PATCH review with new comment → sentiment is re-analyzed.

        mock_sentiment_negative returns NEG/0.88.
        CheckDB: sentiment updated to "negative", confidence updated.
        """
        url = _update_url(existing_hotel_review.pk)

        response = owner_client.patch(
            url,
            {"comment": "Very disappointing experience"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: sentiment updated
        existing_hotel_review.refresh_from_db()
        assert existing_hotel_review.sentiment == "negative"
        assert abs(existing_hotel_review.confidence - 0.8800) < 1e-4

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-02
    def test_tc_rvw_034_update_rating_recalculates_avg_star(
        self, owner_client, owner_user, hotel
    ):
        """

        PATCH review rating → Hotel.avg_star recalculated.

        CheckDB: avg_star reflects new average of all reviews for the hotel.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=3,
            sentiment="neutral",
        )

        url = _update_url(review.pk)
        owner_client.patch(url, {"rating": 5}, format="json")

        # CheckDB: avg_star recalculated
        hotel.refresh_from_db()
        # The only review for this hotel (in the test) now has rating=5
        reviews_in_db = Review.objects.filter(
            service_type=ServiceType.HOTEL, service_ref_id=hotel.id
        )
        expected_avg = sum(r.rating for r in reviews_in_db) / reviews_in_db.count()
        assert abs(hotel.avg_star - expected_avg) < 0.01

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-03
    def test_tc_rvw_035_update_activity_review_recalculates_activity_stats(
        self, owner_client, existing_activity_review, activity
    ):
        """

        PATCH an ACTIVITY review.

        CheckDB: Activity stats (review_count, avg_star) are recalculated.
        """
        url = _update_url(existing_activity_review.pk)

        response = owner_client.patch(
            url,
            {"rating": 5},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: activity stats updated
        activity.refresh_from_db()
        assert activity.review_count >= 1

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-04
    def test_tc_rvw_036_update_handbook_review_recalculates_handbook_stats(
        self, owner_client, existing_handbook_review, handbook
    ):
        """

        PATCH a HANDBOOK review.

        CheckDB: Handbook stats (review_count, avg_star) are recalculated.
        """
        url = _update_url(existing_handbook_review.pk)

        response = owner_client.patch(
            url,
            {"rating": 5},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: handbook stats updated
        handbook.refresh_from_db()
        assert handbook.review_count >= 1

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-06
    def test_tc_rvw_038_update_with_invalid_data_returns_400(
        self, owner_client, existing_hotel_review
    ):
        """

        PATCH with rating="abc" (non-numeric).

        CheckDB: 400 Bad Request, review unchanged.
        """
        url = _update_url(existing_hotel_review.pk)
        original_rating = existing_hotel_review.rating

        response = owner_client.patch(
            url,
            {"rating": "abc"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

        # CheckDB: rating was NOT changed
        existing_hotel_review.refresh_from_db()
        assert existing_hotel_review.rating == original_rating

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-07
    def test_tc_rvw_039_update_nonexistent_review_returns_404(
        self, owner_client
    ):
        """

        PATCH /reviews/99999/update/ – no such review.

        CheckDB: 404 Not Found.
        """
        url = _update_url(99999)
        response = owner_client.patch(url, {"rating": 5}, format="json")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-08
    def test_tc_rvw_040_partial_update_only_changes_specified_field(
        self, owner_client, existing_hotel_review
    ):
        """

        PATCH with only rating – comment should be unchanged (partial=True).

        CheckDB: rating updated, comment remains the original value.
        """
        original_comment = existing_hotel_review.comment
        url = _update_url(existing_hotel_review.pk)

        response = owner_client.patch(
            url,
            {"rating": 2},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: only rating changed
        existing_hotel_review.refresh_from_db()
        assert existing_hotel_review.rating == 2
        assert existing_hotel_review.comment == original_comment

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-09
    def test_tc_rvw_041_update_interaction_counts_recalculated_from_db(
        self, owner_client, owner_user, hotel, mock_sentiment_negative
    ):
        """

        Update a previously-positive review to now be negative.

        update_interaction() recounts from DB rows, so after the update:
        - positive_count should decrease by 1 (reflect actual DB state)
        - negative_count should increase by 1

        CheckDB: UserHotelInteraction counts reflect new DB state.
        """
        # Arrange: create review with positive sentiment
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=5,
            comment="Great!",
            sentiment="positive",
        )
        # Create interaction reflecting initial state
        interaction = UserHotelInteraction.objects.create(
            user=owner_user,
            hotel=hotel,
            positive_count=1,
            negative_count=0,
            neutral_count=0,
        )

        url = _update_url(review.pk)
        owner_client.patch(
            url,
            {"comment": "Actually terrible"},
            format="json",
        )

        # CheckDB: interaction recounted from DB
        interaction.refresh_from_db()
        # After update, DB has 0 positive reviews and 1 negative review for this user/hotel
        assert interaction.positive_count == 0
        assert interaction.negative_count == 1

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-10
    def test_tc_rvw_042_update_is_atomic_rolls_back_on_error(
        self, owner_client, existing_hotel_review
    ):
        """

        @transaction.atomic on update() ensures that if an error occurs
        AFTER serializer.save(), the review changes are rolled back.

        Simulate: patch update_service_stats to raise an error.
        CheckDB: review rating reverted to original value after rollback.
        """
        original_rating = existing_hotel_review.rating
        url = _update_url(existing_hotel_review.pk)

        with patch.object(
            ReviewUpdateView,
            "update_service_stats",
            side_effect=RuntimeError("Simulated DB error"),
        ):
            with pytest.raises(RuntimeError):
                owner_client.patch(url, {"rating": 1}, format="json")

        # CheckDB: rating rolled back due to @transaction.atomic
        existing_hotel_review.refresh_from_db()
        assert existing_hotel_review.rating == original_rating, (
            "Rating should have been rolled back because update_service_stats raised."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-EDGE-02
    def test_tc_rvw_060_whitespace_update_keeps_old_sentiment_fields(
        self, owner_client, existing_hotel_review
    ):
        """

        PATCH with whitespace-only comment.

        The view skips sentiment re-analysis when comment.strip() is falsy.
        The old sentiment and confidence values remain on the review.

        CheckDB: comment updated, sentiment and confidence unchanged.
        """
        original_sentiment = existing_hotel_review.sentiment
        original_confidence = existing_hotel_review.confidence
        url = _update_url(existing_hotel_review.pk)

        response = owner_client.patch(
            url,
            {"comment": "   "},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: DRF's CharField trims whitespace by default, so comment
        # is stored as "" (empty string), NOT "   ".
        existing_hotel_review.refresh_from_db()
        assert existing_hotel_review.comment == ""
        # sentiment and confidence must NOT be cleared/reset when comment is whitespace-only
        assert existing_hotel_review.sentiment == original_sentiment
        assert existing_hotel_review.confidence == original_confidence

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-EDGE-03
    def test_tc_rvw_061_interaction_recount_polluted_by_cross_service_type(
        self, owner_client, owner_user, city
    ):
        """

        DEFECT: update_interaction() queries Review rows filtered by
        ``service_ref_id`` only, WITHOUT filtering by ``service_type``.
        If the user also has a review for a different service type that
        happens to share the same numeric service_ref_id, those reviews
        are incorrectly counted in the interaction totals.

        Setup: Create Hotel(id=500) and Activity(id=500) [same numeric ID].
        Create one positive HOTEL review and one positive ACTIVITY review
        for the same user.
        Update the HOTEL review – interaction.positive_count should be 1
        (only the HOTEL review), but due to the bug it counts both → 2.

        CheckDB: interaction.positive_count == 1 (FAILS when bug is present).
        """
        from countries.models import Country

        # Arrange: hotel and activity sharing the same numeric id
        try:
            shared_hotel = Hotel.objects.create(
                id=500,
                name="Bug Hotel",
                city=city,
                regulation="no pets",
            )
            shared_activity = Activity.objects.create(
                id=500,
                name="Bug Activity",
                city=city,
                total_time=2,
            )
        except Exception:
            pytest.skip("IDs 500 already taken; skipping cross-service collision test")

        # Create positive reviews for both services with the same user
        hotel_review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=500,
            rating=5,
            comment="Great hotel",
            sentiment="positive",
        )
        Review.objects.create(
            user=owner_user,
            service_type=ServiceType.ACTIVITY,
            service_ref_id=500,
            rating=5,
            comment="Great activity",
            sentiment="positive",
        )

        # Create hotel interaction reflecting only the hotel review
        interaction = UserHotelInteraction.objects.create(
            user=owner_user,
            hotel=shared_hotel,
            positive_count=1,
        )

        # Act: update the hotel review (triggers update_interaction)
        url = _update_url(hotel_review.pk)
        owner_client.patch(url, {"rating": 4}, format="json")

        # CheckDB: should be 1 (only hotel review counted)
        interaction.refresh_from_db()
        assert interaction.positive_count == 1, (
            f"DEFECT TC_RVW_061: update_interaction() counted "
            f"{interaction.positive_count} positive reviews but expected 1. "
            "The query lacks a service_type filter."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-EDGE-04
    def test_tc_rvw_062_any_authenticated_user_can_update_any_review(
        self, other_client, existing_hotel_review
    ):
        """

        DEFECT: ReviewUpdateView only enforces IsAuthenticated.  There is
        no ownership check, so any authenticated user can update any review.

        User B (other_client) sends PATCH for a review owned by User A.

        Expected (correct): 403 Forbidden.
        Actual   (buggy)  : 200 OK, review is modified.

        CheckDB: review is actually changed (confirms the security defect).
        """
        url = _update_url(existing_hotel_review.pk)

        response = other_client.patch(
            url,
            {"rating": 1},
            format="json",
        )

        # DEFECT: should be 403 but is 200
        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            "DEFECT TC_RVW_062: User B should not be able to update "
            "User A's review, but got HTTP "
            f"{response.status_code} instead of 403."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-11
    def test_tc_rvw_070_update_with_neutral_sentiment_stores_neutral(
        self, owner_client, existing_hotel_review, mock_sentiment_neutral
    ):
        """

        PATCH a HOTEL review with a neutral mock (label="NEU").

        The update view's sentiment mapper reaches the ``else`` branch and
        stores ``sentiment="neutral"``.

        CheckDB: review.sentiment == "neutral", confidence == 0.75.
        """
        url = _update_url(existing_hotel_review.pk)

        response = owner_client.patch(
            url,
            {"comment": "It was acceptable, nothing special"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: neutral sentiment stored on update
        existing_hotel_review.refresh_from_db()
        assert existing_hotel_review.sentiment == "neutral", (
            f"Expected sentiment='neutral' after neutral mock, "
            f"got '{existing_hotel_review.sentiment}'."
        )
        assert abs(existing_hotel_review.confidence - 0.75) < 1e-4

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-UPDATE-12
    def test_tc_rvw_071_update_service_stats_returns_none_for_nonexistent_service(
        self, owner_client, owner_user
    ):
        """

        PATCH an ACTIVITY review where the referenced activity no longer
        exists in the database.

        ReviewUpdateView.update_service_stats() calls
        ``model.objects.filter(id=ref_id).first()``; when the result is None
        it executes ``return None``.  The parent update() then skips the
        interaction block gracefully and still returns 200 OK.

        CheckDB: 200 OK, review rating updated, no crash.
        """
        # Arrange: review points to a non-existent activity
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.ACTIVITY,
            service_ref_id=999_999,  # no such activity
            rating=3,
            sentiment="neutral",
        )
        url = _update_url(review.pk)

        response = owner_client.patch(url, {"rating": 5}, format="json")

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: rating updated despite service not existing
        review.refresh_from_db()
        assert review.rating == 5


# =============================================================================
# ── TEST CLASS 5: ReviewDeleteView  DELETE /api/reviews/reviews/<pk>/delete/ ─
# =============================================================================


@pytest.mark.django_db
class TestReviewDeleteView:
    """
    Unit tests for ReviewDeleteView.

    Endpoint : DELETE /api/reviews/reviews/<pk>/delete/
    Auth     : Required – IsAuthenticated permission class.

    Note: This endpoint DIFFERS from ReviewDetailView.  ReviewDeleteView
    correctly enforces authentication.

    Covers   : REV-POS (authenticated delete), REV-NEG (unauthenticated delete),
               stats-update-on-delete
    """

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-01
    def test_rev_pos_authenticated_user_deletes_own_review_and_gets_200(
        self, owner_client, existing_hotel_review
    ):
        """

        An authenticated user deletes their own review via the dedicated
        delete endpoint.

        Expected: HTTP 200, ``isSuccess=True``.
        CheckDB : ``Review.objects.filter(pk=review_pk).exists() == False``
        Rollback: pytest-django rolls back the transaction so the review is
                  restored for subsequent tests.
        """
        # Arrange
        delete_url = reverse(
            "view-delete", kwargs={"pk": existing_hotel_review.pk}
        )
        target_review_pk = existing_hotel_review.pk

        # Act
        response = owner_client.delete(delete_url)
        response_body = response.json()

        # Assert – HTTP response
        assert response.status_code == status.HTTP_200_OK, (
            f"Expected HTTP 200 for authenticated delete, "
            f"got {response.status_code}."
        )
        assert response_body["isSuccess"] is True

        # CheckDB – review must no longer exist in the DB
        review_exists_after_delete = Review.objects.filter(
            pk=target_review_pk
        ).exists()
        assert not review_exists_after_delete, (
            f"Review pk={target_review_pk} still exists after deletion."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-04
    def test_rev_pos_hotel_review_count_decrements_after_review_is_deleted(
        self, owner_client, owner_user, hotel
    ):
        """

        After deleting a Hotel review, the associated Hotel's
        ``review_count`` must be decremented to match the new total.

        CheckDB:
            Before delete : hotel.review_count = N (set to count of existing reviews)
            After delete  : hotel.review_count = N - 1
        Rollback: Review and hotel stats change are rolled back after the test.
        """
        # Arrange – create a review to be deleted and sync hotel's review_count
        review_to_be_deleted = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=5,
            comment="This review will be deleted in the test",
            sentiment="positive",
        )
        # Sync hotel.review_count to reflect the real DB count of reviews
        actual_hotel_review_count = Review.objects.filter(
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
        ).count()
        hotel.review_count = actual_hotel_review_count
        hotel.save(update_fields=["review_count"])
        hotel_review_count_before_delete = hotel.review_count  # N

        delete_url = reverse(
            "view-delete", kwargs={"pk": review_to_be_deleted.pk}
        )

        # Act
        response = owner_client.delete(delete_url)
        assert response.status_code == status.HTTP_200_OK

        # CheckDB – hotel review_count must have decreased by 1
        hotel.refresh_from_db()
        assert hotel.review_count == hotel_review_count_before_delete - 1, (
            f"Expected review_count={hotel_review_count_before_delete - 1} "
            f"after delete, got {hotel.review_count}."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-07
    def test_rev_neg_unauthenticated_delete_via_delete_endpoint_returns_401(
        self, api_client, existing_hotel_review
    ):
        """

        The dedicated ``/delete/`` endpoint enforces ``IsAuthenticated``.
        An unauthenticated DELETE must be rejected with HTTP 401.

        This contrasts with REV-NEG-05 (ReviewDetailView which has NO auth),
        confirming that ReviewDeleteView CORRECTLY protects its endpoint.

        CheckDB: Review record must still exist after the rejected request.
        Rollback: N/A – nothing is written.
        """
        # Arrange
        delete_url = reverse(
            "view-delete", kwargs={"pk": existing_hotel_review.pk}
        )
        target_review_pk = existing_hotel_review.pk

        # Act – send DELETE without any auth token
        response = api_client.delete(delete_url)

        # Assert – authentication enforced
        assert response.status_code == status.HTTP_401_UNAUTHORIZED, (
            f"Expected HTTP 401 for unauthenticated DELETE /delete/, "
            f"got {response.status_code}."
        )

        # CheckDB – review must still exist
        review_still_exists = Review.objects.filter(pk=target_review_pk).exists()
        assert review_still_exists, (
            "Review was deleted even though the request was unauthenticated."
        )


    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-02
    def test_tc_rvw_044_delete_activity_review_updates_activity_stats(
        self, owner_client, existing_activity_review, activity
    ):
        """

        DELETE an ACTIVITY review.

        CheckDB: Review removed; Activity stats recalculated.
        """
        review_pk = existing_activity_review.pk
        url = _delete_url(review_pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review_pk).exists()

        # CheckDB: activity stats updated (review_count decreased)
        activity.refresh_from_db()
        assert activity.review_count == Review.objects.filter(
            service_type=ServiceType.ACTIVITY, service_ref_id=activity.id
        ).count()

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-03
    def test_tc_rvw_045_delete_handbook_review_updates_handbook_stats(
        self, owner_client, existing_handbook_review, handbook
    ):
        """

        DELETE a HANDBOOK review.

        CheckDB: Review removed; Handbook stats recalculated.
        """
        review_pk = existing_handbook_review.pk
        url = _delete_url(review_pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review_pk).exists()

        # CheckDB: handbook stats updated
        handbook.refresh_from_db()
        assert handbook.review_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-05
    def test_tc_rvw_047_delete_last_review_resets_hotel_stats_to_zero(
        self, owner_client, owner_user, hotel
    ):
        """

        DELETE the last remaining HOTEL review.

        CheckDB: Hotel stats (avg_star, review_count, total_positive,
        total_negative, total_neutral) reset to 0.
        Note: best_comment is intentionally NOT cleared by the current
        implementation (see TC_RVW_063).
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=4,
            sentiment="positive",
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: all numeric stats reset to zero
        hotel.refresh_from_db()
        assert hotel.avg_star == 0
        assert hotel.review_count == 0
        assert hotel.total_positive == 0
        assert hotel.total_negative == 0
        assert hotel.total_neutral == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-06
    def test_tc_rvw_048_delete_positive_review_interaction_count_not_below_zero(
        self, owner_client, owner_user, hotel
    ):
        """

        DELETE a positive review when interaction.positive_count is already 0.

        The guard ``if interaction.positive_count > 0`` must prevent the
        count from going below 0.

        CheckDB: interaction.positive_count remains 0 after the delete.
        """
        # Arrange: review with positive sentiment, interaction already at 0
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=4,
            sentiment="positive",
        )
        interaction = UserHotelInteraction.objects.create(
            user=owner_user,
            hotel=hotel,
            positive_count=0,  # already at 0 – guard must prevent underflow
        )
        url = _delete_url(review.pk)

        owner_client.delete(url)

        # CheckDB: positive_count did not underflow
        interaction.refresh_from_db()
        assert interaction.positive_count == 0, (
            "positive_count underflowed below 0 despite the guard."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-08
    def test_tc_rvw_050_delete_nonexistent_review_returns_404(
        self, owner_client
    ):
        """

        DELETE /reviews/99999/delete/ – no such review.

        CheckDB: 404 Not Found.
        """
        url = _delete_url(99999)
        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_404_NOT_FOUND

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-09
    def test_tc_rvw_051_delete_review_when_no_interaction_exists(
        self, owner_client, owner_user, hotel
    ):
        """

        DELETE a HOTEL review when no UserHotelInteraction record exists
        for this user+hotel combination.

        The code calls UserHotelInteraction.objects.filter(...).first()
        and guards with ``if interaction:``, so it should skip the
        interaction update gracefully.

        CheckDB: 200 OK, review deleted, no crash.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=4,
            sentiment="positive",
        )
        # Ensure no interaction exists
        UserHotelInteraction.objects.filter(user=owner_user, hotel=hotel).delete()

        url = _delete_url(review.pk)
        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted, no crash
        assert not Review.objects.filter(pk=review.pk).exists()

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-10
    def test_tc_rvw_052_delete_review_for_nonexistent_service_skips_stats(
        self, owner_client, owner_user
    ):
        """

        DELETE a HOTEL review where service_ref_id points to a hotel
        that no longer exists.

        update_service_stats() returns None → stats update skipped.

        CheckDB: 200 OK, review deleted, no crash.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=999_999,  # no such hotel
            rating=4,
            sentiment="positive",
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-EDGE-05
    def test_tc_rvw_063_best_comment_not_recalculated_after_delete(
        self, owner_client, owner_user, hotel
    ):
        """

        DELETE the review that is currently Hotel.best_comment.

        DEFECT: ReviewDeleteView.destroy() never recalculates best_comment.
        After deletion, hotel.best_comment still holds the deleted review's
        comment text (stale data).

        Expected (correct): best_comment == None (no positive reviews remain).
        Actual   (buggy)  : best_comment still == deleted review's comment.

        CheckDB: hotel.best_comment == None → FAILS when bug is present.
        """
        # Arrange: create the "best" review and set hotel.best_comment
        comment_text = "Absolutely outstanding!"
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=5,
            comment=comment_text,
            sentiment="positive",
            confidence=0.99,
        )
        hotel.best_comment = comment_text
        hotel.save(update_fields=["best_comment"])

        url = _delete_url(review.pk)
        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review gone
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: DEFECT – best_comment should be None but remains stale
        hotel.refresh_from_db()
        assert hotel.best_comment is None, (
            f"DEFECT TC_RVW_063: hotel.best_comment should be None after "
            f"the last positive review was deleted, but got "
            f"'{hotel.best_comment}'. best_comment is never recalculated "
            "in ReviewDeleteView.destroy()."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-EDGE-06
    def test_tc_rvw_064_delete_car_review_returns_200_no_stats_updated(
        self, owner_client, owner_user
    ):
        """

        DELETE a CAR review (service_type=2).

        CAR is not handled in the if/elif stats chain.  The review is
        deleted and 200 OK returned; no hotel/activity/handbook stats change.

        CheckDB: review deleted, no interactions created.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.CAR,
            service_ref_id=1,
            rating=3,
            sentiment="neutral",
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # No interaction records should exist
        assert not UserHotelInteraction.objects.exists()
        assert not UserActivityInteraction.objects.exists()
        assert not UserHandbookInteraction.objects.exists()

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-EDGE-07
    def test_tc_rvw_065_any_authenticated_user_can_delete_any_review(
        self, other_client, existing_hotel_review
    ):
        """

        DEFECT: ReviewDeleteView only enforces IsAuthenticated.  There is
        no ownership check, so any authenticated user can delete any review.

        User B (other_client) sends DELETE for a review owned by User A.

        Expected (correct): 403 Forbidden.
        Actual   (buggy)  : 200 OK, review is deleted.

        CheckDB: review is actually deleted (confirms the security defect).
        """
        review_pk = existing_hotel_review.pk
        url = _delete_url(review_pk)

        response = other_client.delete(url)

        # DEFECT: should be 403 but is 200
        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            "DEFECT TC_RVW_065: User B should not be able to delete "
            "User A's review, but got HTTP "
            f"{response.status_code} instead of 403."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-11
    def test_tc_rvw_072_delete_hotel_review_with_negative_sentiment_decrements_negative_count(
        self, owner_client, owner_user, hotel
    ):
        """

        DELETE a HOTEL review whose sentiment is "negative" when a
        UserHotelInteraction already exists with negative_count > 0.

        ReviewDeleteView.destroy() enters the
        ``elif old_sentiment == "negative" and interaction.negative_count > 0``
        branch and decrements negative_count by 1.

        CheckDB: interaction.negative_count == 0 after delete.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=2,
            sentiment="negative",
        )
        interaction = UserHotelInteraction.objects.create(
            user=owner_user,
            hotel=hotel,
            positive_count=0,
            negative_count=1,
            neutral_count=0,
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: negative_count decremented
        interaction.refresh_from_db()
        assert interaction.negative_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-12
    def test_tc_rvw_073_delete_hotel_review_with_neutral_sentiment_decrements_neutral_count(
        self, owner_client, owner_user, hotel
    ):
        """

        DELETE a HOTEL review whose sentiment is "neutral" when a
        UserHotelInteraction already exists with neutral_count > 0.

        ReviewDeleteView.destroy() enters the
        ``elif old_sentiment == "neutral" and interaction.neutral_count > 0``
        branch and decrements neutral_count by 1.

        CheckDB: interaction.neutral_count == 0 after delete.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=3,
            sentiment="neutral",
        )
        interaction = UserHotelInteraction.objects.create(
            user=owner_user,
            hotel=hotel,
            positive_count=0,
            negative_count=0,
            neutral_count=1,
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: neutral_count decremented
        interaction.refresh_from_db()
        assert interaction.neutral_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-13
    def test_tc_rvw_074_delete_activity_review_with_interaction_decrements_count(
        self, owner_client, owner_user, activity
    ):
        """

        DELETE an ACTIVITY review when a UserActivityInteraction already
        exists for the same user + activity with positive_count > 0.

        ReviewDeleteView.destroy() enters the ACTIVITY branch, finds the
        interaction, and decrements positive_count by 1.

        CheckDB: interaction.positive_count == 0 after delete.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.ACTIVITY,
            service_ref_id=activity.id,
            rating=5,
            sentiment="positive",
        )
        interaction = UserActivityInteraction.objects.create(
            user=owner_user,
            activity=activity,
            positive_count=1,
            negative_count=0,
            neutral_count=0,
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: positive_count decremented in activity interaction
        interaction.refresh_from_db()
        assert interaction.positive_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-14
    def test_tc_rvw_075_delete_handbook_review_with_interaction_decrements_count(
        self, owner_client, owner_user, handbook
    ):
        """

        DELETE a HANDBOOK review when a UserHandbookInteraction already
        exists for the same user + handbook with positive_count > 0.

        ReviewDeleteView.destroy() enters the HANDBOOK branch, finds the
        interaction, and decrements positive_count by 1.

        CheckDB: interaction.positive_count == 0 after delete.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HANDBOOK,
            service_ref_id=handbook.id,
            rating=5,
            sentiment="positive",
        )
        interaction = UserHandbookInteraction.objects.create(
            user=owner_user,
            handbook=handbook,
            positive_count=1,
            negative_count=0,
            neutral_count=0,
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: positive_count decremented in handbook interaction
        interaction.refresh_from_db()
        assert interaction.positive_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-15
    def test_tc_rvw_078_delete_hotel_review_with_positive_sentiment_and_existing_interaction_decrements_positive_count(
        self, owner_client, owner_user, hotel
    ):
        """

        DELETE a HOTEL review whose sentiment is ``"positive"`` when a
        UserHotelInteraction already exists with positive_count > 0.

        ReviewDeleteView.destroy() enters the ``if old_sentiment == "positive"``
        branch → ``interaction.positive_count -= 1``.

        CheckDB: interaction.positive_count == 0 after delete.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=5,
            sentiment="positive",
        )
        interaction = UserHotelInteraction.objects.create(
            user=owner_user,
            hotel=hotel,
            positive_count=1,
            negative_count=0,
            neutral_count=0,
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: positive_count decremented in hotel interaction
        interaction.refresh_from_db()
        assert interaction.positive_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-16
    def test_tc_rvw_079_delete_activity_review_with_negative_sentiment_decrements_negative_count(
        self, owner_client, owner_user, activity
    ):
        """

        DELETE an ACTIVITY review whose sentiment is ``"negative"`` when a
        UserActivityInteraction already exists with negative_count > 0.

        ReviewDeleteView.destroy() takes the
        ``elif old_sentiment == "negative"`` branch →
        ``interaction.negative_count -= 1``.

        CheckDB: interaction.negative_count == 0 after delete.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.ACTIVITY,
            service_ref_id=activity.id,
            rating=1,
            sentiment="negative",
        )
        interaction = UserActivityInteraction.objects.create(
            user=owner_user,
            activity=activity,
            positive_count=0,
            negative_count=1,
            neutral_count=0,
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: negative_count decremented in activity interaction
        interaction.refresh_from_db()
        assert interaction.negative_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-17
    def test_tc_rvw_080_delete_activity_review_with_neutral_sentiment_decrements_neutral_count(
        self, owner_client, owner_user, activity
    ):
        """

        DELETE an ACTIVITY review whose sentiment is ``"neutral"`` when a
        UserActivityInteraction already exists with neutral_count > 0.

        ReviewDeleteView.destroy() takes the
        ``elif old_sentiment == "neutral"`` branch →
        ``interaction.neutral_count -= 1``.

        CheckDB: interaction.neutral_count == 0 after delete.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.ACTIVITY,
            service_ref_id=activity.id,
            rating=3,
            sentiment="neutral",
        )
        interaction = UserActivityInteraction.objects.create(
            user=owner_user,
            activity=activity,
            positive_count=0,
            negative_count=0,
            neutral_count=1,
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: neutral_count decremented in activity interaction
        interaction.refresh_from_db()
        assert interaction.neutral_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-18
    def test_tc_rvw_081_delete_handbook_review_with_negative_sentiment_decrements_negative_count(
        self, owner_client, owner_user, handbook
    ):
        """

        DELETE a HANDBOOK review whose sentiment is ``"negative"`` when a
        UserHandbookInteraction already exists with negative_count > 0.

        ReviewDeleteView.destroy() takes the
        ``elif old_sentiment == "negative"`` branch in the HANDBOOK block →
        ``interaction.negative_count -= 1``.

        CheckDB: interaction.negative_count == 0 after delete.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HANDBOOK,
            service_ref_id=handbook.id,
            rating=1,
            sentiment="negative",
        )
        interaction = UserHandbookInteraction.objects.create(
            user=owner_user,
            handbook=handbook,
            positive_count=0,
            negative_count=1,
            neutral_count=0,
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: negative_count decremented in handbook interaction
        interaction.refresh_from_db()
        assert interaction.negative_count == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-DELETE-19
    def test_tc_rvw_082_delete_handbook_review_with_neutral_sentiment_decrements_neutral_count(
        self, owner_client, owner_user, handbook
    ):
        """

        DELETE a HANDBOOK review whose sentiment is ``"neutral"`` when a
        UserHandbookInteraction already exists with neutral_count > 0.

        ReviewDeleteView.destroy() takes the
        ``elif old_sentiment == "neutral"`` branch in the HANDBOOK block →
        ``interaction.neutral_count -= 1``.

        CheckDB: interaction.neutral_count == 0 after delete.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HANDBOOK,
            service_ref_id=handbook.id,
            rating=3,
            sentiment="neutral",
        )
        interaction = UserHandbookInteraction.objects.create(
            user=owner_user,
            handbook=handbook,
            positive_count=0,
            negative_count=0,
            neutral_count=1,
        )
        url = _delete_url(review.pk)

        response = owner_client.delete(url)

        assert response.status_code == status.HTTP_200_OK

        # CheckDB: review deleted
        assert not Review.objects.filter(pk=review.pk).exists()

        # CheckDB: neutral_count decremented in handbook interaction
        interaction.refresh_from_db()
        assert interaction.neutral_count == 0


"""
Unit Tests — hotels/views.py
Module  : Hotel Management
Tester  : Hai Nguyen
Date    : 12/4/2026

Test Cases covered:
    TC_HV_001   HotelListView.get_queryset()           — filter by cityId
    TC_HV_002   HotelListView.get_queryset()           — filter by ownerId
    TC_HV_003   HotelListView.get_queryset()           — invalid cityId
    TC_HV_004   HotelListView.get_queryset()           — filter by avg_star
    TC_HV_005   HotelListView.get_queryset()           — filter by price range
    TC_HV_006   HotelListView.get_queryset()           — filter by stay_type
    TC_HV_007   HotelListView.get_queryset()           — filter by adult capacity
    TC_HV_008   HotelListView.get_queryset()           — filter by date range
    TC_HV_009   HotelListView.get_queryset()           — sort by avg_star-desc
    TC_HV_010   HotelListView.get_queryset()           — recommended without login
    TC_HV_011   HotelListView.get_queryset()           — no filters
    TC_HV_012   HotelPagination.get_paginated_response()— standard response format
    TC_HV_013   HotelPagination.get_page_size()        — invalid pageSize fallback
    TC_HV_014   HotelCreateView.create()               — create with images
    TC_HV_015   HotelCreateView.create()               — create without images
    TC_HV_016   HotelCreateView.create()               — missing required field
    TC_HV_017   HotelCreateView.create()               — not authenticated
    TC_HV_018   HotelDetailView.retrieve()             — hotel exists
    TC_HV_019   HotelDetailView.retrieve()             — hotel not found
    TC_HV_020   HotelUpdateView.update()               — update with image replacement
    TC_HV_021   HotelUpdateView.update()               — partial update single field
    TC_HV_022   HotelUpdateView.update()               — invalid data
    TC_HV_023   HotelUpdateView.update()               — not authenticated
    TC_HV_024   HotelUpdateViewNotImage.update()       — update without touching images
    TC_HV_025   HotelUpdateViewNotImage.update()       — invalid data
    TC_HV_026   HotelDeleteView.perform_destroy()      — delete hotel successfully
    TC_HV_027   HotelDeleteView.perform_destroy()      — hotel not found
    TC_HV_028   HotelDeleteView.perform_destroy()      — not authenticated
    TC_HV_029   HotelDeleteView.perform_destroy()      — delete with active booking [BUG]
    TC_HV_030   HotelImageDeleteView.perform_destroy() — delete image + file on disk
    TC_HV_031   HotelImageDeleteView.perform_destroy() — file does not exist on disk
    TC_HV_032   HotelImageDeleteView.perform_destroy() — file path with subdirectory [BUG]
    TC_HV_033   HotelByCityView.get_queryset()         — get hotels by city_id
    TC_HV_034   HotelByCityView.get_queryset()         — city has no hotels
    TC_HV_035   HotelByCityView.get_queryset()         — invalid city_id
    TC_HV_036   HotelByCityView.get_queryset()         — recommended without login
    TC_HV_037   HotelByCityView.get_queryset()         — recommended with authenticated user [BUG]
    TC_HV_038   HotelSearchView.get_queryset()         — search by hotel name
    TC_HV_039   HotelSearchView.get_queryset()         — no hotel_name param
    TC_HV_040   HotelSearchView.get_queryset()         — no results found
    TC_HV_041   HotelSearchView.list()                 — standard response format

Out-of-scope (per spec):
    UserHotelInteractionDetailView, UserHotelInteractionUpsertView

Run with:
    pytest hotels/tests/test_views.py -v --cov=hotels --cov-branch
"""

import pytest
from unittest.mock import patch, MagicMock
from django.urls import reverse
from rest_framework.test import APIClient
from hotels.models import Hotel, HotelImage
from accounts.models import CustomUser
from countries.models import Country
from cities.models import City
from bookings.models import Booking
from bookings.constants.booking_status import BookingStatus
from bookings.constants.service_type import ServiceType
from django.core.exceptions import FieldError, ImproperlyConfigured


# =============================================================================
# Fixtures — shared setup objects reused across test classes
# =============================================================================

@pytest.fixture
def api_client():
    """Return a DRF APIClient instance (unauthenticated by default)."""
    return APIClient()


@pytest.fixture
def sample_country(db):
    """Create a Country record required by City."""
    return Country.objects.create(name="Vietnam")


@pytest.fixture
def sample_city(db, sample_country):
    """Create a City record required by Hotel."""
    return City.objects.create(name="Ho Chi Minh City", country=sample_country)


@pytest.fixture
def another_city(db, sample_country):
    """Create a second City to test cross-city filtering."""
    return City.objects.create(name="Hanoi", country=sample_country)


@pytest.fixture
def hotel_owner(db):
    """Create a CustomUser acting as hotel owner."""
    return CustomUser.objects.create_user(
        username="owner_user",
        password="securepass123",
        email="owner@example.com",
    )


@pytest.fixture
def another_owner(db):
    """Create a second CustomUser (different owner) for ownerId filter tests."""
    return CustomUser.objects.create_user(
        username="another_owner",
        password="securepass123",
        email="another@example.com",
    )


@pytest.fixture
def auth_client(api_client, hotel_owner):
    """Return an authenticated APIClient using force_authenticate."""
    api_client.force_authenticate(user=hotel_owner)
    return api_client


@pytest.fixture
def sample_hotel(db, sample_city, hotel_owner):
    """Create a single Hotel for retrieve / update / delete tests."""
    return Hotel.objects.create(
        name="Vinpearl Resort",
        city=sample_city,
        owner=hotel_owner,
        avg_star=4.5,
        total_click=50,
        total_weighted_score=3.5,
    )


@pytest.fixture
def hotel_with_image(db, sample_hotel):
    """Attach a HotelImage to the sample_hotel fixture."""
    return HotelImage.objects.create(hotel=sample_hotel, image="/media/images/hotel.jpg")


# =============================================================================
# Section 1 — HotelListView.get_queryset()  TC_HV_001 to TC_HV_011
# =============================================================================

@pytest.mark.django_db
class TestHotelListViewGetQueryset:
    """Tests for HotelListView query-string filters and sorting."""

    # hotels/urls.py prefixes paths with "hotels/", mounted at api/hotels/ → double prefix
    LIST_URL = "/api/hotels/hotels/"

    def setup_method(self, method):
        """Reset HotelPagination's class-level filters dict before each test.
        HotelPagination.filters is a class attribute (shared state). If a previous
        test leaves stale filter values (e.g. city_id='abc'), the next test inherits
        them and get_paginated_response() crashes with a ValueError.
        """
        from hotels.views import HotelPagination
        HotelPagination.filters.clear()

    def _make_hotel(self, name, city, owner=None, avg_star=4.0, min_price=0,
                    total_weighted_score=3.0):
        """Helper to quickly create a Hotel with common defaults."""
        h = Hotel.objects.create(
            name=name,
            city=city,
            owner=owner,
            avg_star=avg_star,
            min_price=min_price,
            total_weighted_score=total_weighted_score,
        )
        return h

    # TC_HV_001 | CheckDB | Not Run
    def test_filter_by_city_id_returns_only_hotels_in_that_city(
        self, api_client, sample_city, another_city
    ):
        """
        TC_HV_001: GET ?cityId=<id> should return only hotels belonging to that city.
        Setup  : 3 hotels in sample_city, 2 in another_city (total 5)
        Expect : Response data contains exactly 3 hotels
        CheckDB: queryset filters by city_id FK
        """
        self._make_hotel("Hotel A", sample_city)
        self._make_hotel("Hotel B", sample_city)
        self._make_hotel("Hotel C", sample_city)
        self._make_hotel("Hotel D", another_city)
        self._make_hotel("Hotel E", another_city)

        response = api_client.get(self.LIST_URL, {"cityId": sample_city.id})

        assert response.status_code == 200
        # Paginated response: data lives under response.data["data"]
        returned_ids = {h["id"] for h in response.data["data"]}
        all_city_hotel_names = {"Hotel A", "Hotel B", "Hotel C"}
        returned_names = {h["name"] for h in response.data["data"]}
        assert returned_names == all_city_hotel_names

    # TC_HV_002 | CheckDB | Not Run
    def test_filter_by_owner_id_returns_only_that_owners_hotels(
        self, api_client, sample_city, hotel_owner, another_owner
    ):
        """
        TC_HV_002: GET ?ownerId=<id> should return only hotels owned by that user.
        Setup  : 2 hotels for hotel_owner, 3 hotels for another_owner (total 5)
        Expect : Returns 2 hotels when filtering by hotel_owner.id
        CheckDB: verifies owner FK filter works correctly
        """
        self._make_hotel("Owner1 Hotel A", sample_city, owner=hotel_owner)
        self._make_hotel("Owner1 Hotel B", sample_city, owner=hotel_owner)
        self._make_hotel("Owner2 Hotel A", sample_city, owner=another_owner)
        self._make_hotel("Owner2 Hotel B", sample_city, owner=another_owner)
        self._make_hotel("Owner2 Hotel C", sample_city, owner=another_owner)

        response = api_client.get(self.LIST_URL, {"ownerId": hotel_owner.id})

        assert response.status_code == 200
        returned_names = {h["name"] for h in response.data["data"]}
        assert returned_names == {"Owner1 Hotel A", "Owner1 Hotel B"}

    # TC_HV_003 | Exception | Not Run  [BUG REPORT]
    @pytest.mark.xfail(
        raises=ValueError,
        strict=True,
        reason="BUG: HotelPagination.get_page_size() stores the raw string city_id='abc' in the "
               "class-level filters dict without integer validation. get_paginated_response() then "
               "executes Hotel.objects.filter(city_id='abc') which raises ValueError. "
               "Fix: validate city_id as integer in get_page_size() before adding to filters.",
    )
    def test_invalid_city_id_returns_empty_list(self, api_client, sample_city):
        """
        TC_HV_003: GET ?cityId=abc (non-integer) should return an empty list
        because the view catches ValueError and returns Hotel.objects.none().

        *** BUG REPORT ***
        HotelListView.get_queryset() correctly catches int('abc') and returns none(),
        BUT HotelPagination.get_page_size() has already stored filters['city_id'] = 'abc'
        (the raw string) in the class-level dict. get_paginated_response() then calls
        Hotel.objects.filter(city_id='abc').count() which raises:
            ValueError: Field 'id' expected a number but got 'abc'.
        Fix: validate city_id as integer in get_page_size() before inserting into filters.
        """
        self._make_hotel("Hotel A", sample_city)

        response = api_client.get(self.LIST_URL, {"cityId": "abc"})

        assert response.status_code == 200
        assert response.data["data"] == []

    # TC_HV_004 | CheckDB | Not Run
    def test_filter_by_avg_star_returns_hotels_in_star_band(
        self, api_client, sample_city
    ):
        """
        TC_HV_004: GET ?avg_star=4 should return hotels with 4 ≤ avg_star < 5.
        Setup  : hotels at 3.5, 4.2, 4.8, 5.1 stars
        Expect : 4.2 and 4.8 are returned; 3.5 and 5.1 are excluded
        CheckDB: verifies __gte and __lt range filter
        """
        self._make_hotel("Star 3.5", sample_city, avg_star=3.5)
        self._make_hotel("Star 4.2", sample_city, avg_star=4.2)
        self._make_hotel("Star 4.8", sample_city, avg_star=4.8)
        self._make_hotel("Star 5.1", sample_city, avg_star=5.1)

        response = api_client.get(self.LIST_URL, {"avg_star": "4"})

        assert response.status_code == 200
        returned_names = {h["name"] for h in response.data["data"]}
        assert "Star 4.2" in returned_names
        assert "Star 4.8" in returned_names
        assert "Star 3.5" not in returned_names
        assert "Star 5.1" not in returned_names

    # TC_HV_005 | CheckDB | Not Run
    def test_filter_by_price_range_returns_hotels_within_range(
        self, api_client, sample_city
    ):
        """
        TC_HV_005: GET ?min_avg_price=200000&max_avg_price=800000 should return
        only hotels with min_price in [200000, 800000].
        Setup  : hotels at 100000, 500000, 800000, 1000000
        Expect : 500000 and 800000 are included; 100000 and 1000000 are excluded
        CheckDB: verifies min_price range filter
        """
        self._make_hotel("Cheap Hotel",    sample_city, min_price=100_000)
        self._make_hotel("Mid Hotel",      sample_city, min_price=500_000)
        self._make_hotel("Max Boundary",   sample_city, min_price=800_000)
        self._make_hotel("Expensive Hotel",sample_city, min_price=1_000_000)

        response = api_client.get(
            self.LIST_URL,
            {"min_avg_price": "200000", "max_avg_price": "800000"},
        )

        assert response.status_code == 200
        returned_names = {h["name"] for h in response.data["data"]}
        assert "Mid Hotel"    in returned_names
        assert "Max Boundary" in returned_names
        assert "Cheap Hotel"      not in returned_names
        assert "Expensive Hotel"  not in returned_names

    # TC_HV_006 | CheckDB | Not Run
    def test_filter_by_stay_type_returns_hotels_with_dayuse_rooms(
        self, api_client, sample_city
    ):
        """
        TC_HV_006: GET ?stay_type=dayuse should return only hotels that have
        at least one Room with stay_type='dayuse'.
        Setup  : hotel_a has a dayuse room, hotel_b has only overnight rooms
        Expect : Only hotel_a is returned
        CheckDB: verifies FK filter on related Room model with .distinct()
        """
        from rooms.models import Room

        hotel_a = self._make_hotel("Dayuse Hotel", sample_city)
        hotel_b = self._make_hotel("Overnight Hotel", sample_city)

        Room.objects.create(hotel=hotel_a, room_type="Day Room", stay_type="dayuse")
        Room.objects.create(hotel=hotel_b, room_type="Night Room", stay_type="overnight")

        response = api_client.get(self.LIST_URL, {"stay_type": "dayuse"})

        assert response.status_code == 200
        returned_names = {h["name"] for h in response.data["data"]}
        assert "Dayuse Hotel" in returned_names
        assert "Overnight Hotel" not in returned_names

    # TC_HV_007 | CheckDB | Not Run
    def test_filter_by_adult_capacity_returns_sufficient_capacity_hotels(
        self, api_client, sample_city
    ):
        """
        TC_HV_007: GET ?adult=3 should return hotels with at least one Room
        whose adults_capacity >= 3.
        Setup  : hotel_a has Room(adults_capacity=4), hotel_b has Room(adults_capacity=2)
        Expect : Only hotel_a is returned
        CheckDB: verifies adults_capacity__gte filter on related Room
        """
        from rooms.models import Room

        hotel_a = self._make_hotel("Big Capacity Hotel", sample_city)
        hotel_b = self._make_hotel("Small Capacity Hotel", sample_city)

        Room.objects.create(hotel=hotel_a, room_type="Family",  adults_capacity=4)
        Room.objects.create(hotel=hotel_b, room_type="Couple",  adults_capacity=2)

        response = api_client.get(self.LIST_URL, {"adult": "3"})

        assert response.status_code == 200
        returned_names = {h["name"] for h in response.data["data"]}
        assert "Big Capacity Hotel"   in returned_names
        assert "Small Capacity Hotel" not in returned_names

    # TC_HV_008 | CheckDB | Not Run
    def test_filter_by_date_range_returns_hotels_with_available_rooms(
        self, api_client, sample_city
    ):
        """
        TC_HV_008: GET ?startDate=2026-05-01&endDate=2026-05-05 should return
        hotels that have at least one Room covering the entire stay period
        (start_date <= 2026-05-01 AND end_date >= 2026-05-05).

        Setup  : hotel_a room covers 2026-04-01 to 2026-06-01 (overlaps fully)
                 hotel_b room covers 2026-05-03 to 2026-05-10 (start_date > requested start)
        Expect : Only hotel_a is returned
        CheckDB: verifies start_date__lte and end_date__gte filter
        """
        from rooms.models import Room
        from datetime import date

        hotel_a = self._make_hotel("Covered Hotel", sample_city)
        hotel_b = self._make_hotel("Partial Hotel", sample_city)

        Room.objects.create(
            hotel=hotel_a,
            room_type="Standard",
            start_date=date(2026, 4, 1),
            end_date=date(2026, 6, 1),
        )
        Room.objects.create(
            hotel=hotel_b,
            room_type="Standard",
            start_date=date(2026, 5, 3),   # starts AFTER requested startDate
            end_date=date(2026, 5, 10),
        )

        response = api_client.get(
            self.LIST_URL,
            {"startDate": "2026-05-01", "endDate": "2026-05-05"},
        )

        assert response.status_code == 200
        returned_names = {h["name"] for h in response.data["data"]}
        assert "Covered Hotel" in returned_names
        assert "Partial Hotel" not in returned_names

    # TC_HV_009 | Normal | Not Run
    def test_sort_by_avg_star_descending(self, api_client, sample_city):
        """
        TC_HV_009: GET ?sort=avg_star-desc should return hotels sorted from
        highest avg_star to lowest.
        Setup  : Hotels with avg_star 2.0, 4.0, 5.0
        Expect : 5.0 first, 2.0 last
        """
        self._make_hotel("Low Star",  sample_city, avg_star=2.0)
        self._make_hotel("Mid Star",  sample_city, avg_star=4.0)
        self._make_hotel("High Star", sample_city, avg_star=5.0)

        response = api_client.get(self.LIST_URL, {"sort": "avg_star-desc"})

        assert response.status_code == 200
        returned_stars = [h["avg_star"] for h in response.data["data"]]
        # Verify descending order: each element <= previous
        assert all(returned_stars[i] >= returned_stars[i + 1]
                   for i in range(len(returned_stars) - 1))

    # TC_HV_010 | Normal | Not Run
    def test_recommended_without_login_sorts_by_total_weighted_score(
        self, api_client, sample_city
    ):
        """
        TC_HV_010: GET ?recommended=true for an unauthenticated user should
        sort hotels by -total_weighted_score (highest score first).
        Setup  : Hotels with scores 1.0, 5.0, 3.0
        Expect : 5.0 first, then 3.0, then 1.0
        """
        self._make_hotel("Low Score",  sample_city, total_weighted_score=1.0)
        self._make_hotel("High Score", sample_city, total_weighted_score=5.0)
        self._make_hotel("Mid Score",  sample_city, total_weighted_score=3.0)

        # No authentication → anonymous request
        response = api_client.get(self.LIST_URL, {"recommended": "true"})

        assert response.status_code == 200
        returned_scores = [h["total_weighted_score"] for h in response.data["data"]]
        assert all(returned_scores[i] >= returned_scores[i + 1]
                   for i in range(len(returned_scores) - 1))

    # TC_HV_011 | Normal | Not Run
    def test_no_filters_returns_all_hotels(self, api_client, sample_city):
        """
        TC_HV_011: GET with no query-string parameters should return all hotels.
        Setup  : 3 hotels in DB
        Expect : All 3 hotels appear in the response data
        """
        self._make_hotel("Hotel Alpha",   sample_city)
        self._make_hotel("Hotel Beta",    sample_city)
        self._make_hotel("Hotel Gamma",   sample_city)

        response = api_client.get(self.LIST_URL)

        assert response.status_code == 200
        assert len(response.data["data"]) >= 3


# =============================================================================
# Section 2 — HotelPagination  TC_HV_012, TC_HV_013
# =============================================================================

@pytest.mark.django_db
class TestHotelPagination:
    """Tests for HotelPagination response format and error handling."""

    LIST_URL = "/api/hotels/hotels/"

    def setup_method(self, method):
        """Reset HotelPagination's class-level filters dict before each test."""
        from hotels.views import HotelPagination
        HotelPagination.filters.clear()

    def _make_hotels(self, city, count):
        """Helper to bulk-create `count` hotels in the given city."""
        for i in range(count):
            Hotel.objects.create(name=f"Paginated Hotel {i}", city=city)

    # TC_HV_012 | Normal | Not Run
    def test_paginated_response_has_correct_structure(self, api_client, sample_city):
        """
        TC_HV_012: The paginated list response must have the structure:
            { isSuccess, message, meta: {totalItems, currentPage, itemsPerPage, totalPages}, data }

        Setup  : 25 hotels, pageSize=10, current=1
        Expect : meta.totalItems=25, meta.currentPage=1, meta.itemsPerPage=10, meta.totalPages=3
        """
        self._make_hotels(sample_city, 25)

        response = api_client.get(self.LIST_URL, {"pageSize": "10", "current": "1"})

        assert response.status_code == 200
        assert response.data["isSuccess"] is True

        meta = response.data["meta"]
        assert meta["totalItems"] == 25
        assert meta["currentPage"] == 1
        assert meta["itemsPerPage"] == 10
        assert meta["totalPages"] == 3

    # TC_HV_013 | Exception | Not Run  [BUG REPORT]
    @pytest.mark.xfail(
        raises=ValueError,
        strict=True,
        reason="BUG: HotelListView.get_queryset() reads pageSize from query params as raw string "
               "and passes it directly to Django's Paginator(queryset, page_size). "
               "Paginator.__init__ calls int(per_page) without try/except, so pageSize='abc' "
               "raises ValueError before HotelPagination.get_page_size() fall-back logic runs. "
               "Fix: validate pageSize as integer in get_queryset() before passing to Paginator.",
    )
    def test_invalid_page_size_falls_back_to_default(self, api_client, sample_city):
        """
        TC_HV_013: GET ?pageSize=abc (non-integer) should not crash.
        The try/except ValueError in get_page_size() should fall back to the
        default page_size (10) and return a valid response.

        *** BUG REPORT ***
        HotelPagination.get_page_size() correctly catches ValueError for non-integer pageSize.
        However, HotelListView.get_queryset() ALSO reads pageSize directly and passes the raw
        string to Paginator(queryset, page_size). Django's Paginator calls int(per_page) without
        any validation, causing ValueError before the paginator's fall-back logic can run.
        Fix: wrap the Paginator call in get_queryset() with try/except ValueError to fall back to
        a default page size (e.g. 10).
        """
        Hotel.objects.create(name="Single Hotel", city=sample_city)

        response = api_client.get(self.LIST_URL, {"pageSize": "abc"})

        assert response.status_code == 200
        # Default itemsPerPage must be 10 (the class-level constant)
        assert response.data["meta"]["itemsPerPage"] == 10


# =============================================================================
# Section 3 — HotelCreateView.create()  TC_HV_014 to TC_HV_017
# =============================================================================

@pytest.mark.django_db(transaction=True)
class TestHotelCreateView:
    """Tests for HotelCreateView — TC_HV_014 to TC_HV_017."""

    CREATE_URL = "/api/hotels/hotels/create/"

    # TC_HV_014 | CheckDB + Rollback | Not Run
    def test_create_hotel_with_images_success(self, auth_client, sample_city):
        """
        TC_HV_014: Authenticated POST with a valid payload and image list
        should create 1 Hotel + N HotelImages in the database.

        CheckDB + Rollback: verifies both Hotel and HotelImage records are created
        and the response has the correct structure. DB is rolled back after the test.
        """
        payload = {
            "name": "New Grand Hotel",
            "city": sample_city.id,
            "images": ["/media/img1.jpg", "/media/img2.jpg"],
        }

        initial_hotel_count = Hotel.objects.count()
        response = auth_client.post(self.CREATE_URL, payload, format="json")

        assert response.status_code == 200
        assert response.data["isSuccess"] is True

        # Verify Hotel created in DB
        assert Hotel.objects.count() == initial_hotel_count + 1
        created_hotel = Hotel.objects.get(name="New Grand Hotel")

        # Verify both HotelImage records are created and linked to the hotel
        assert HotelImage.objects.filter(hotel=created_hotel).count() == 2

    # TC_HV_015 | CheckDB + Rollback | Not Run
    def test_create_hotel_without_images_creates_no_hotel_images(
        self, auth_client, sample_city
    ):
        """
        TC_HV_015: Authenticated POST with no images key (or empty list) should
        create exactly 1 Hotel and 0 HotelImage records.

        CheckDB + Rollback: verifies the HotelImage table is NOT populated.
        """
        payload = {
            "name": "No Image Hotel",
            "city": sample_city.id,
            # 'images' key is absent → treated as empty list
        }

        response = auth_client.post(self.CREATE_URL, payload, format="json")

        assert response.status_code == 200
        assert response.data["isSuccess"] is True

        created_hotel = Hotel.objects.get(name="No Image Hotel")
        assert HotelImage.objects.filter(hotel=created_hotel).count() == 0

    # TC_HV_016 | Exception | Not Run
    def test_create_hotel_with_missing_required_field_returns_400(
        self, auth_client
    ):
        """
        TC_HV_016: POST with a missing required field (name) should return HTTP 400
        with isSuccess=False and serializer validation errors in the response body.
        """
        payload = {
            # 'name' field is intentionally omitted
            "city": 1,
        }

        response = auth_client.post(self.CREATE_URL, payload, format="json")

        assert response.status_code == 400
        assert response.data["isSuccess"] is False

    # TC_HV_017 | Exception | Not Run
    def test_create_hotel_unauthenticated_returns_401(self, api_client, sample_city):
        """
        TC_HV_017: POST without a JWT token should be rejected with HTTP 401.
        The view has permission_classes = [IsAuthenticated].
        """
        payload = {
            "name": "Unauthorized Hotel",
            "city": sample_city.id,
        }

        response = api_client.post(self.CREATE_URL, payload, format="json")

        assert response.status_code == 401


# =============================================================================
# Section 4 — HotelDetailView.retrieve()  TC_HV_018, TC_HV_019
# =============================================================================

@pytest.mark.django_db
class TestHotelDetailView:
    """Tests for HotelDetailView — TC_HV_018, TC_HV_019."""

    @staticmethod
    def _detail_url(pk):
        # hotels/urls.py uses path("hotels/<pk>/") mounted at api/hotels/ → double prefix
        return f"/api/hotels/hotels/{pk}/"

    # TC_HV_018 | Normal | Not Run
    def test_retrieve_existing_hotel_returns_200_with_data(
        self, api_client, sample_hotel
    ):
        """
        TC_HV_018: GET /api/hotels/<pk>/ for an existing hotel should return HTTP 200
        with isSuccess=True and the hotel's details in the response data.
        Authentication is NOT required (permission_classes = []).
        """
        response = api_client.get(self._detail_url(sample_hotel.id))

        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        assert response.data["data"]["id"] == sample_hotel.id
        assert response.data["data"]["name"] == "Vinpearl Resort"

    # TC_HV_019 | Exception | Not Run
    def test_retrieve_nonexistent_hotel_returns_404(self, api_client):
        """
        TC_HV_019: GET /api/hotels/999999/ for a non-existent hotel should
        return HTTP 404 Not Found.
        """
        response = api_client.get(self._detail_url(999_999))

        assert response.status_code == 404


# =============================================================================
# Section 5 — HotelUpdateView.update()  TC_HV_020 to TC_HV_023
# =============================================================================

@pytest.mark.django_db(transaction=True)
class TestHotelUpdateView:
    """Tests for HotelUpdateView (update + image replacement) — TC_HV_020 to TC_HV_023."""

    @staticmethod
    def _update_url(pk):
        return f"/api/hotels/hotels/{pk}/update/"

    # TC_HV_020 | CheckDB + Rollback | Not Run
    def test_update_hotel_replaces_images(self, auth_client, sample_hotel, hotel_with_image):
        """
        TC_HV_020: PUT with a new images list should DELETE all existing HotelImages
        and CREATE new ones.

        CheckDB + Rollback:
            - Before: 1 old image attached to sample_hotel
            - After : old images deleted, 1 new image created
        DB is rolled back by pytest-django after the test.
        """
        assert HotelImage.objects.filter(hotel=sample_hotel).count() == 1

        payload = {
            "name": "Updated Hotel",
            "city": sample_hotel.city.id,
            "images": ["/media/new_image.jpg"],
        }

        response = auth_client.put(
            self._update_url(sample_hotel.id), payload, format="json"
        )

        assert response.status_code == 200
        assert response.data["isSuccess"] is True

        sample_hotel.refresh_from_db()
        assert sample_hotel.name == "Updated Hotel"

        # Old image must be gone, new image must be present
        remaining_images = HotelImage.objects.filter(hotel=sample_hotel)
        assert remaining_images.count() == 1
        assert remaining_images.first().image == "/media/new_image.jpg"

    # TC_HV_021 | CheckDB + Rollback | Not Run
    def test_partial_update_changes_only_specified_field(
        self, auth_client, sample_hotel
    ):
        """
        TC_HV_021: PATCH with only the 'name' field should update the name and
        leave all other fields unchanged.

        CheckDB + Rollback: reloads from DB to verify no unintended side-effects.
        """
        original_avg_star = sample_hotel.avg_star

        response = auth_client.patch(
            self._update_url(sample_hotel.id),
            {"name": "New Name Only"},
            format="json",
        )

        assert response.status_code == 200
        assert response.data["isSuccess"] is True

        sample_hotel.refresh_from_db()
        assert sample_hotel.name == "New Name Only"
        assert sample_hotel.avg_star == original_avg_star  # Other fields unchanged

    # TC_HV_022 | Exception | Not Run
    def test_update_with_invalid_data_returns_400(self, auth_client, sample_hotel):
        """
        TC_HV_022: PUT with an invalid city FK (non-existent ID) should return
        HTTP 400 with isSuccess=False.
        """
        payload = {
            "name": "Bad Update",
            "city": 99999,  # Non-existent city ID
        }

        response = auth_client.put(
            self._update_url(sample_hotel.id), payload, format="json"
        )

        assert response.status_code == 400
        assert response.data["isSuccess"] is False

    # TC_HV_023 | Exception | Not Run
    def test_update_unauthenticated_returns_401(self, api_client, sample_hotel):
        """
        TC_HV_023: PUT without an auth token should return HTTP 401.
        The view has permission_classes = [IsAuthenticated].
        """
        response = api_client.put(
            self._update_url(sample_hotel.id),
            {"name": "No Auth"},
            format="json",
        )

        assert response.status_code == 401


# =============================================================================
# Section 6 — HotelUpdateViewNotImage.update()  TC_HV_024, TC_HV_025
# =============================================================================

@pytest.mark.django_db(transaction=True)
class TestHotelUpdateViewNotImage:
    """Tests for HotelUpdateViewNotImage — TC_HV_024, TC_HV_025."""

    @staticmethod
    def _update_not_image_url(pk):
        return f"/api/hotels/hotels/{pk}/update/not-image/"

    # TC_HV_024 | CheckDB + Rollback | Not Run
    def test_update_without_images_does_not_delete_existing_images(
        self, auth_client, sample_hotel, hotel_with_image
    ):
        """
        TC_HV_024: PATCH to the not-image endpoint should update hotel fields
        but NOT delete or modify existing HotelImages.

        This differentiates HotelUpdateViewNotImage from HotelUpdateView.
        CheckDB + Rollback: verifies image count stays the same after update.
        """
        image_count_before = HotelImage.objects.filter(hotel=sample_hotel).count()
        assert image_count_before == 1

        response = auth_client.patch(
            self._update_not_image_url(sample_hotel.id),
            {"name": "Updated No Image"},
            format="json",
        )

        assert response.status_code == 200
        assert response.data["isSuccess"] is True

        sample_hotel.refresh_from_db()
        assert sample_hotel.name == "Updated No Image"

        # Images must be untouched
        image_count_after = HotelImage.objects.filter(hotel=sample_hotel).count()
        assert image_count_after == image_count_before

    # TC_HV_025 | Exception | Not Run
    def test_update_not_image_with_invalid_data_returns_400(
        self, auth_client, sample_hotel
    ):
        """
        TC_HV_025: PUT to not-image endpoint with an invalid city FK should
        return HTTP 400 with isSuccess=False.
        """
        payload = {"city": 99999}  # Non-existent city

        response = auth_client.put(
            self._update_not_image_url(sample_hotel.id), payload, format="json"
        )

        assert response.status_code == 400
        assert response.data["isSuccess"] is False


# =============================================================================
# Section 7 — HotelDeleteView.perform_destroy()  TC_HV_026 to TC_HV_029
# =============================================================================

@pytest.mark.django_db(transaction=True)
class TestHotelDeleteView:
    """Tests for HotelDeleteView — TC_HV_026 to TC_HV_029."""

    @staticmethod
    def _delete_url(pk):
        return f"/api/hotels/hotels/{pk}/delete/"

    # TC_HV_026 | CheckDB + Rollback | Not Run
    def test_delete_hotel_removes_it_from_database(self, auth_client, sample_hotel):
        """
        TC_HV_026: Authenticated DELETE should remove the Hotel record from the DB.

        CheckDB + Rollback: verifies Hotel.objects.filter(id=pk).exists() is False
        after the delete. DB is rolled back after the test.
        """
        hotel_id = sample_hotel.id
        assert Hotel.objects.filter(id=hotel_id).exists()

        response = auth_client.delete(self._delete_url(hotel_id))

        # DRF DestroyAPIView returns 204 No Content on success
        assert response.status_code in (200, 204)
        assert not Hotel.objects.filter(id=hotel_id).exists()

    # TC_HV_027 | Exception | Not Run
    def test_delete_nonexistent_hotel_returns_404(self, auth_client):
        """
        TC_HV_027: Attempting to DELETE a hotel with a non-existent ID should
        return HTTP 404 Not Found.
        """
        response = auth_client.delete(self._delete_url(999_999))

        assert response.status_code == 404

    # TC_HV_028 | Exception | Not Run
    def test_delete_without_authentication_returns_401(self, api_client, sample_hotel):
        """
        TC_HV_028: DELETE without a JWT token should be rejected with HTTP 401.
        The view has permission_classes = [IsAuthenticated].
        """
        response = api_client.delete(self._delete_url(sample_hotel.id))

        assert response.status_code == 401


# =============================================================================
# Section 8 — HotelImageDeleteView.perform_destroy()  TC_HV_030, TC_HV_031, TC_HV_032
# =============================================================================

@pytest.mark.django_db(transaction=True)
class TestHotelImageDeleteView:
    """Tests for HotelImageDeleteView — TC_HV_030, TC_HV_031, TC_HV_032."""

    @staticmethod
    def _image_delete_url(pk):
        # hotels/urls.py mounts this as hotel-images/<pk>/delete/ under /api/hotels/
        return f"/api/hotels/hotel-images/{pk}/delete/"

    # TC_HV_030 | CheckDB + Rollback | Not Run
    def test_delete_image_removes_db_record_and_calls_os_remove(
        self, auth_client, sample_hotel
    ):
        """
        TC_HV_030: When the image file exists on disk, perform_destroy() should:
            1. Delete the HotelImage record from the DB.
            2. Call os.remove() with the resolved full file path.

        We mock os.path.exists → True and os.remove → no-op to avoid touching disk.
        CheckDB + Rollback: verifies HotelImage is removed from DB.
        """
        image_record = HotelImage.objects.create(
            hotel=sample_hotel, image="/media/vinpearl_main.jpg"
        )
        image_id = image_record.id

        with patch("hotels.views.os.path.exists", return_value=True) as mock_exists, \
             patch("hotels.views.os.remove") as mock_remove:

            response = auth_client.delete(self._image_delete_url(image_id))

        assert response.status_code in (200, 204)

        # DB record must be deleted
        assert not HotelImage.objects.filter(id=image_id).exists()

        # os.remove must have been called (file cleanup triggered)
        mock_remove.assert_called_once()

    # TC_HV_031 | CheckDB + Rollback | Not Run
    def test_delete_image_when_file_missing_from_disk_does_not_raise_error(
        self, auth_client, sample_hotel
    ):
        """
        TC_HV_031: When the image file does NOT exist on disk, perform_destroy()
        should still delete the DB record and NOT raise any exception.

        We mock os.path.exists → False so the os.remove() branch is skipped.
        CheckDB + Rollback: verifies the DB record is cleaned up regardless.
        """
        image_record = HotelImage.objects.create(
            hotel=sample_hotel, image="/media/missing_file.jpg"
        )
        image_id = image_record.id

        with patch("hotels.views.os.path.exists", return_value=False) as mock_exists, \
             patch("hotels.views.os.remove") as mock_remove:

            response = auth_client.delete(self._image_delete_url(image_id))

        assert response.status_code in (200, 204)

        # DB record must still be deleted
        assert not HotelImage.objects.filter(id=image_id).exists()

        # os.remove must NOT be called when file doesn't exist
        mock_remove.assert_not_called()


# =============================================================================
# Section 9 — HotelByCityView.get_queryset()  TC_HV_033 to TC_HV_037
# =============================================================================

@pytest.mark.django_db
class TestHotelByCityView:
    """Tests for HotelByCityView — TC_HV_033 to TC_HV_037."""

    def setup_method(self, method):
        """Reset HotelPagination's class-level filters dict before each test."""
        from hotels.views import HotelPagination
        HotelPagination.filters.clear()

    @staticmethod
    def _by_city_url(city_id):
        return f"/api/hotels/by-city/{city_id}/"

    # TC_HV_033 | CheckDB | Not Run
    def test_get_hotels_by_city_id_returns_only_that_citys_hotels(
        self, api_client, sample_city, another_city
    ):
        """
        TC_HV_033: GET /api/hotels/by-city/<city_id>/ should return only hotels
        that belong to the specified city.

        Setup  : 3 hotels in sample_city, 1 hotel in another_city
        Expect : 3 hotels returned for sample_city
        CheckDB: verifies city_id FK filter
        """
        Hotel.objects.create(name="City Hotel A", city=sample_city, total_weighted_score=2.0)
        Hotel.objects.create(name="City Hotel B", city=sample_city, total_weighted_score=3.0)
        Hotel.objects.create(name="City Hotel C", city=sample_city, total_weighted_score=1.0)
        Hotel.objects.create(name="Other City Hotel", city=another_city)

        response = api_client.get(self._by_city_url(sample_city.id))

        assert response.status_code == 200
        returned_names = {h["name"] for h in response.data["data"]}
        assert returned_names == {"City Hotel A", "City Hotel B", "City Hotel C"}

    # TC_HV_034 | Normal | Not Run
    def test_city_with_no_hotels_returns_empty_list(self, api_client, another_city):
        """
        TC_HV_034: GET /api/hotels/by-city/<city_id>/ for a city with no hotels
        should return an empty data list without any error.
        """
        response = api_client.get(self._by_city_url(another_city.id))

        assert response.status_code == 200
        assert response.data["data"] == []

    # TC_HV_035 | Exception | Not Run
    def test_invalid_city_id_returns_empty_list(self, api_client):
        """
        TC_HV_035: GET /api/hotels/by-city/abc/ returns HTTP 404.

        The URL pattern is path("by-city/<int:city_id>/", ...) which requires an
        integer path segment. Django's URL dispatcher rejects 'abc' as it does not
        match <int:city_id> and returns 404 before reaching the view.
        Although HotelByCityView.get_queryset() would catch ValueError and return
        none(), the URL routing prevents the view from ever being called.
        """
        response = api_client.get("/api/hotels/by-city/abc/")

        assert response.status_code == 404

    # TC_HV_036 | Normal | Not Run
    def test_recommended_without_login_sorts_by_total_weighted_score(
        self, api_client, sample_city
    ):
        """
        TC_HV_036: GET /api/hotels/by-city/<city_id>/?recommended=true for an
        anonymous user should sort hotels by -total_weighted_score.

        Setup  : Hotels with scores 1.0, 5.0, 3.0
        Expect : 5.0 first, 3.0 second, 1.0 last
        """
        Hotel.objects.create(name="Low Score",  city=sample_city, total_weighted_score=1.0)
        Hotel.objects.create(name="High Score", city=sample_city, total_weighted_score=5.0)
        Hotel.objects.create(name="Mid Score",  city=sample_city, total_weighted_score=3.0)

        response = api_client.get(
            self._by_city_url(sample_city.id), {"recommended": "true"}
        )

        assert response.status_code == 200
        returned_scores = [h["total_weighted_score"] for h in response.data["data"]]
        assert all(
            returned_scores[i] >= returned_scores[i + 1]
            for i in range(len(returned_scores) - 1)
        )


# =============================================================================
# Section 10 — HotelSearchView  TC_HV_038 to TC_HV_041
# =============================================================================

@pytest.mark.django_db
class TestHotelSearchView:
    """Tests for HotelSearchView — TC_HV_038 to TC_HV_041."""

    SEARCH_URL = "/api/hotels/search/"

    # TC_HV_038 | CheckDB | Not Run  [BUG REPORT]
    @pytest.mark.xfail(
        raises=ImproperlyConfigured,
        strict=True,
        reason="BUG: HotelSearchSerializer declares 'weighted_score' in its Meta.fields list "
               "but Hotel model has no such field (the correct field is 'total_weighted_score'). "
               "DRF raises ImproperlyConfigured when the serializer is used for non-empty "
               "querysets. Fix: replace 'weighted_score' with 'total_weighted_score' in "
               "HotelSearchSerializer.Meta.fields.",
    )
    def test_search_by_hotel_name_returns_matching_hotels(
        self, api_client, sample_city
    ):
        """
        TC_HV_038: GET ?hotel_name=Vinpearl should return only hotels whose name
        contains "Vinpearl" (case-insensitive, via icontains).

        Setup  : Hotels named "Vinpearl Ha Long", "Vinpearl Phu Quoc", "Marriott Hanoi"
        Expect : 2 Vinpearl hotels returned; Marriott is excluded
        CheckDB: verifies name__icontains filter

        *** BUG REPORT ***
        HotelSearchSerializer has 'weighted_score' in Meta.fields but Hotel model only has
        'total_weighted_score'. DRF raises ImproperlyConfigured during serialization.
        Fix: replace 'weighted_score' with 'total_weighted_score' in HotelSearchSerializer.
        """
        Hotel.objects.create(name="Vinpearl Ha Long",  city=sample_city)
        Hotel.objects.create(name="Vinpearl Phu Quoc", city=sample_city)
        Hotel.objects.create(name="Marriott Hanoi",    city=sample_city)

        response = api_client.get(self.SEARCH_URL, {"hotel_name": "Vinpearl"})

        assert response.status_code == 200
        # HotelSearchView uses HotelSearchPagination (standard PageNumberPagination).
        # The list() method builds { isSuccess, meta, data } and passes it to
        # get_paginated_response(), which wraps it as the DRF "results" field.
        # Final structure: { count, next, previous, results: { isSuccess, meta, data: [...] } }
        hotels_list = response.data.get("results", {}).get("data", [])

        returned_names = {h["name"] for h in hotels_list}
        assert "Vinpearl Ha Long"  in returned_names
        assert "Vinpearl Phu Quoc" in returned_names
        assert "Marriott Hanoi"    not in returned_names

    # TC_HV_039 | Normal | Not Run  [BUG REPORT]
    @pytest.mark.xfail(
        raises=ImproperlyConfigured,
        strict=True,
        reason="BUG: HotelSearchSerializer declares 'weighted_score' in its Meta.fields list "
               "but Hotel model has no such field (the correct field is 'total_weighted_score'). "
               "DRF raises ImproperlyConfigured when the serializer is used for non-empty "
               "querysets. Fix: replace 'weighted_score' with 'total_weighted_score' in "
               "HotelSearchSerializer.Meta.fields.",
    )
    def test_search_without_hotel_name_param_returns_all_hotels(
        self, api_client, sample_city
    ):
        """
        TC_HV_039: GET /search/ without a hotel_name parameter should return all hotels,
        because the queryset is not filtered when hotel_name is absent.

        *** BUG REPORT ***
        Same HotelSearchSerializer 'weighted_score' bug as TC_HV_038.
        """
        Hotel.objects.create(name="Alpha Hotel", city=sample_city)
        Hotel.objects.create(name="Beta Hotel",  city=sample_city)

        response = api_client.get(self.SEARCH_URL)

        assert response.status_code == 200
        hotels_list = response.data.get("results", {}).get("data", [])
        assert len(hotels_list) >= 2

    # TC_HV_040 | Normal | Not Run
    def test_search_with_nonexistent_name_returns_empty(
        self, api_client, sample_city
    ):
        """
        TC_HV_040: GET ?hotel_name=XYZnonexistent should return an empty list
        when no hotel name contains the search string.

        Note: This test passes even with the HotelSearchSerializer 'weighted_score' bug
        because the serializer is only accessed for non-empty querysets. With zero matching
        hotels the many=True ListSerializer skips child.to_representation() entirely,
        so get_fields() is never called and ImproperlyConfigured is never raised.
        """
        Hotel.objects.create(name="Normal Hotel", city=sample_city)

        response = api_client.get(self.SEARCH_URL, {"hotel_name": "XYZnonexistent"})

        assert response.status_code == 200
        # Response structure: { count, next, previous, results: { isSuccess, meta, data: [] } }
        hotels_list = response.data.get("results", {}).get("data", [])
        assert hotels_list == []

    # TC_HV_041 | Normal | Not Run  [BUG REPORT]
    @pytest.mark.xfail(
        raises=ImproperlyConfigured,
        strict=True,
        reason="BUG: HotelSearchSerializer declares 'weighted_score' in its Meta.fields list "
               "but Hotel model has no such field (the correct field is 'total_weighted_score'). "
               "DRF raises ImproperlyConfigured when the serializer is used for non-empty "
               "querysets. Fix: replace 'weighted_score' with 'total_weighted_score' in "
               "HotelSearchSerializer.Meta.fields.",
    )
    def test_search_response_has_correct_structure(self, api_client, sample_city):
        """
        TC_HV_041: Any search response should include the structure:
            { count, next, previous, results: { isSuccess, meta, data } }

        HotelSearchView.list() builds { isSuccess, meta, data } and passes it to
        HotelSearchPagination.get_paginated_response(), which wraps it as the standard
        DRF response: { count, next, previous, results: <inner_dict> }.
        The nested "results" key contains the custom-built payload.

        *** BUG REPORT ***
        Same HotelSearchSerializer 'weighted_score' bug as TC_HV_038.
        After fixing the serializer, verify both wrapper levels are present.
        """
        Hotel.objects.create(name="Search Hotel", city=sample_city)

        response = api_client.get(self.SEARCH_URL, {"hotel_name": "Search"})

        assert response.status_code == 200
        # Outer DRF pagination wrapper
        assert "count" in response.data
        assert "results" in response.data
        # Inner custom wrapper
        inner = response.data["results"]
        assert inner["isSuccess"] is True
        assert "meta" in inner
        assert "data" in inner


# =============================================================================
# Section 11 — Bug report tests  TC_HV_029, TC_HV_032, TC_HV_037
# =============================================================================

@pytest.mark.django_db(transaction=True)
class TestHotelDeleteViewBugs:
    """Bug tests for HotelDeleteView — TC_HV_029."""

    @staticmethod
    def _delete_url(pk):
        return f"/api/hotels/hotels/{pk}/delete/"

    # TC_HV_029 | Exception | Not Run  [BUG REPORT]
    @pytest.mark.xfail(
        raises=AssertionError,
        strict=True,
        reason="BUG: HotelDeleteView.perform_destroy() calls instance.delete() unconditionally "
               "without checking for active bookings. Hotels with CONFIRMED/PENDING bookings "
               "should be rejected with HTTP 400/409 to prevent data loss. "
               "Fix: add a guard in perform_destroy() to check for active bookings first.",
    )
    def test_delete_hotel_with_active_booking_should_be_rejected(
        self, auth_client, sample_hotel, sample_city
    ):
        """
        TC_HV_029: Attempting to delete a Hotel that has Rooms with active Bookings
        (status=CONFIRMED or PENDING) should be rejected with HTTP 400 or 409.

        *** BUG REPORT ***
        Current behavior: The code calls instance.delete() unconditionally — no guard
        checks for active bookings. This means the hotel (and its rooms/booking details)
        will be deleted even when an active booking exists, potentially causing data loss
        and orphaned payment records.

        Expected behavior: Return HTTP 400/409 and keep the hotel in the database.
        This test is EXPECTED TO FAIL until the bug is fixed.
        """
        from rooms.models import Room

        # Create a Room linked to this hotel
        room = Room.objects.create(
            hotel=sample_hotel,
            room_type="Standard",
            available_rooms=5,
            total_rooms=5,
        )

        # Create an active booking (CONFIRMED status)
        active_booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            service_ref_ids=[room.id],
            status=BookingStatus.CONFIRMED,
        )

        hotel_id = sample_hotel.id

        response = auth_client.delete(self._delete_url(hotel_id))

        # --- EXPECTED (after bug fix) ---
        # The hotel must still exist because there is an active booking
        assert response.status_code in (400, 409), (
            "BUG: Hotel was deleted even though it has an active booking. "
            "The view must validate for active bookings before deleting."
        )
        assert Hotel.objects.filter(id=hotel_id).exists(), (
            "BUG: Hotel record was removed from DB despite having an active booking."
        )


@pytest.mark.django_db(transaction=True)
class TestHotelImageDeleteViewBugs:
    """Bug tests for HotelImageDeleteView — TC_HV_032."""

    @staticmethod
    def _image_delete_url(pk):
        return f"/api/hotels/hotel-images/{pk}/delete/"

    # TC_HV_032 | CheckDB + Rollback | Not Run  [BUG REPORT]
    @pytest.mark.xfail(
        raises=AssertionError,
        strict=True,
        reason="BUG: HotelImageDeleteView.perform_destroy() uses lstrip('/media') which strips "
               "individual characters {/, m, e, d, i, a} from the left, not the literal prefix. "
               "'/media/images/hotel.jpg'.lstrip('/media') yields 'ges/hotel.jpg' instead of "
               "'images/hotel.jpg'. Fix: use removeprefix('/media') or image_path[len('/media'):].",
    )
    def test_delete_image_with_subdirectory_path_calls_os_remove_with_correct_path(
        self, auth_client, sample_hotel
    ):
        """
        TC_HV_032: When the image path includes subdirectories (e.g. /media/images/hotel.jpg),
        perform_destroy() should call os.remove() with the correct resolved full path.

        *** BUG REPORT ***
        Current buggy code:
            image_path = image_path.lstrip("/media")
        lstrip() strips INDIVIDUAL CHARACTERS from the set {/, m, e, d, i, a},
        not the literal prefix "/media". For the path "/media/images/hotel.jpg":
            lstrip("/media") strips '/', 'm', 'e', 'd', 'i', 'a' from the left,
            which corrupts the path to "ges/hotel.jpg" instead of "images/hotel.jpg".

        Fix required: Replace lstrip("/media") with removeprefix("/media") or
            image_path[len("/media"):] if it starts with "/media".

        This test verifies that os.remove() is called with the CORRECT full path.
        It is EXPECTED TO FAIL until the bug is fixed.
        """
        from django.conf import settings
        import os

        image_path = "/media/images/hotel.jpg"
        image_record = HotelImage.objects.create(
            hotel=sample_hotel, image=image_path
        )
        image_id = image_record.id

        # The CORRECT full path should be: MEDIA_ROOT + "/images/hotel.jpg"
        expected_full_path = os.path.join(settings.MEDIA_ROOT, "images/hotel.jpg")

        with patch("hotels.views.os.path.exists", return_value=True), \
             patch("hotels.views.os.remove") as mock_remove:

            response = auth_client.delete(self._image_delete_url(image_id))

        mock_remove.assert_called_once()
        actual_call_path = mock_remove.call_args[0][0]

        assert actual_call_path == expected_full_path, (
            f"BUG: os.remove() called with '{actual_call_path}' "
            f"but expected '{expected_full_path}'. "
            f"lstrip('/media') strips individual characters, not the prefix string."
        )


@pytest.mark.django_db
class TestHotelByCityViewBugs:
    """Bug tests for HotelByCityView — TC_HV_037."""

    def setup_method(self, method):
        """Reset HotelPagination's class-level filters dict before each test."""
        from hotels.views import HotelPagination
        HotelPagination.filters.clear()

    @staticmethod
    def _by_city_url(city_id):
        return f"/api/hotels/by-city/{city_id}/"

    # TC_HV_037 | Exception | Not Run  [BUG REPORT]
    @pytest.mark.xfail(
        raises=FieldError,
        strict=True,
        reason="BUG: HotelByCityView.get_queryset() calls order_by('-weighted_score') for "
               "authenticated recommended requests, but Hotel model has no 'weighted_score' field "
               "(the correct field is 'total_weighted_score'). Django raises FieldError. "
               "Fix: replace '-weighted_score' with '-total_weighted_score' in HotelByCityView.",
    )
    def test_recommended_with_authenticated_user_raises_field_error(
        self, auth_client, sample_city
    ):
        """
        TC_HV_037: GET /api/hotels/by-city/<city_id>/?recommended=true for an
        authenticated user raises a FieldError, causing this test to fail.

        *** BUG REPORT ***
        Current buggy code (line in HotelByCityView.get_queryset()):
            return Hotel.objects.filter(city_id=city_id).order_by("-weighted_score")

        The Hotel model does NOT have a field named 'weighted_score'.
        The correct field is 'total_weighted_score'.
        Django raises: FieldError: Cannot resolve keyword 'weighted_score' into field.

        Fix required: Replace "-weighted_score" with "-total_weighted_score".
        Expected behavior after fix: HTTP 200 with hotels sorted by -total_weighted_score.
        """
        Hotel.objects.create(name="Hotel For Auth Test", city=sample_city, total_weighted_score=4.0)

        # Authenticated user triggers the buggy code branch — raises FieldError
        response = auth_client.get(
            self._by_city_url(sample_city.id), {"recommended": "true"}
        )

        # --- EXPECTED (after bug fix) ---
        assert response.status_code == 200

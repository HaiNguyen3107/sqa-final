"""
Unit Tests — rooms/views.py
Module  : Room Management
Tester  : Hai Nguyen
Date    : 15/4/2026

Test Cases covered:
    TC_RV_001  RoomListView.get_queryset()              — filter by hotel_id
    TC_RV_002  RoomListView.get_queryset()              — filter by owner_id
    TC_RV_003  RoomListView.get_queryset()              — filter by hotel_name (icontains)
    TC_RV_004  RoomListView.get_queryset()              — filter by adults capacity
    TC_RV_005  RoomListView.get_queryset()              — filter by stay_type
    TC_RV_006  RoomListView.get_queryset()              — only rooms with available_rooms > 0
    TC_RV_007  RoomListView.get_queryset()              — only rooms with valid date range
    TC_RV_008  RoomListView.get_queryset()              — date range excludes fully booked rooms
    TC_RV_009  RoomListView.get_queryset()              — sort by price_per_night-desc
    TC_RV_010  RoomListView.get_queryset()              — invalid filter params returns empty
    TC_RV_011  RoomListView.get_queryset()              — [BUG] date range multi-room booking Count vs Sum
    TC_RV_012  RoomListView.list()                     — paginated response format
    TC_RV_013  RoomAdminListView.get_queryset()         — filter by room_type (icontains)
    TC_RV_014  RoomAdminListView.get_queryset()         — filter by overnight price range
    TC_RV_015  RoomAdminListView.get_queryset()         — filter by dayuse price range
    TC_RV_016  RoomAdminListView.get_queryset()         — filter by available flag
    TC_RV_017  RoomAdminListView.get_queryset()         — filter by adults capacity range
    TC_RV_018  RoomSearchView.get()                    — valid hotel_name returns data
    TC_RV_019  RoomSearchView.get()                    — missing hotel_name returns 400
    TC_RV_020  RoomSearchView.get()                    — hotel not found returns 404
    TC_RV_021  RoomSearchView.get()                    — capacity filters applied
    TC_RV_022  RoomDetailView.retrieve()               — room exists returns 200
    TC_RV_023  RoomDetailView.retrieve()               — room not found returns 400
    TC_RV_024  RoomCreateView.create()                 — create room with images
    TC_RV_025  RoomCreateView.create()                 — create room without images
    TC_RV_026  RoomCreateView.create()                 — invalid data returns 400
    TC_RV_027  RoomUpdateView.update()                 — update with image replacement
    TC_RV_028  RoomUpdateView.update()                 — partial update single field
    TC_RV_029  RoomUpdateView.update()                 — invalid data returns 400
    TC_RV_030  RoomDeleteView.perform_destroy()        — delete room successfully
    TC_RV_031  RoomDeleteView.perform_destroy()        — delete triggers hotel price update
    TC_RV_032  RoomDeleteView.perform_destroy()        — [BUG] delete with active booking not blocked
    TC_RV_033  RoomImageDeleteView.perform_destroy()   — deletes record + physical file
    TC_RV_034  RoomImageDeleteView.perform_destroy()   — file missing on disk, no error
    TC_RV_035  RoomAmenityListView.get_queryset()      — filter by room_id
    TC_RV_036  RoomAmenityListView.get_queryset()      — no filters returns all
    TC_RV_037  RoomAmenityDetailView.retrieve()        — amenity exists returns 200
    TC_RV_038  RoomAmenityCreateView.create()          — create amenity successfully
    TC_RV_039  RoomAmenityCreateView.create()          — invalid data (missing room) returns 400
    TC_RV_040  RoomAmenityUpdateView.update()          — update amenity name
    TC_RV_041  RoomAmenityUpdateView.update()          — invalid data returns 400
    TC_RV_042  RoomAmenityDeleteView.destroy()         — delete amenity successfully
    TC_RV_043  RoomBookingDetailView.retrieve()        — booking detail exists returns 200
    TC_RV_044  RoomBookingDetailView.retrieve()        — booking detail not found returns 400
    TC_RV_045  CommonPagination.get_paginated_response() — standard meta format

Run with:
    pytest rooms/tests/test_views.py -v --cov=rooms --cov-branch
"""

import pytest
from datetime import date, timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone

from rest_framework.test import APIClient

from accounts.models import CustomUser
from bookings.constants.booking_status import BookingStatus
from bookings.constants.service_type import ServiceType
from bookings.models import Booking
from cities.models import City
from countries.models import Country
from hotels.models import Hotel
from rooms.models import Room, RoomAmenity, RoomBookingDetail, RoomImage


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def api_client():
    """Unauthenticated DRF test client."""
    return APIClient()


@pytest.fixture
def sample_country(db):
    """Country record required by City."""
    return Country.objects.create(name="Vietnam")


@pytest.fixture
def sample_city(db, sample_country):
    """City record required by Hotel."""
    return City.objects.create(name="Da Nang", country=sample_country)


@pytest.fixture
def hotel_owner(db):
    """User acting as hotel owner."""
    return CustomUser.objects.create_user(
        username="owner_views", password="pass", role="owner"
    )


@pytest.fixture
def base_hotel(db, sample_city, hotel_owner):
    """Hotel used across view tests."""
    return Hotel.objects.create(name="Vinpearl", city=sample_city, owner=hotel_owner)


@pytest.fixture
def base_room(db, base_hotel):
    """Active room available today through next year."""
    return Room.objects.create(
        hotel=base_hotel,
        room_type="Deluxe",
        price_per_night=500_000.0,
        stay_type="overnight",
        adults_capacity=3,
        children_capacity=1,
        total_rooms=5,
        available_rooms=5,
        start_date=date.today(),
        end_date=date.today() + timedelta(days=365),
    )


@pytest.fixture
def base_room_image(db, base_room):
    """RoomImage attached to base_room."""
    return RoomImage.objects.create(room=base_room, image="/media/rooms/test.jpg")


@pytest.fixture
def base_amenity(db, base_room):
    """RoomAmenity attached to base_room."""
    return RoomAmenity.objects.create(room=base_room, name="WiFi")


@pytest.fixture
def sample_booking(db):
    """Bare Booking with no detail."""
    return Booking.objects.create(service_type=ServiceType.HOTEL)


@pytest.fixture
def base_booking_detail(db, base_room, sample_booking):
    """RoomBookingDetail linked to base_room and sample_booking."""
    check_in = timezone.now() + timedelta(days=5)
    check_out = check_in + timedelta(days=2)
    return RoomBookingDetail.objects.create(
        booking=sample_booking,
        room=base_room,
        check_in=check_in,
        check_out=check_out,
        num_guests=2,
        room_count=1,
    )


# =============================================================================
# Section 1 — RoomListView.get_queryset()
# =============================================================================

class TestRoomListViewGetQueryset:
    """Tests for GET /api/rooms/rooms/ filtering and sorting logic."""

    def test_filter_by_hotel_id(self, db, api_client, base_hotel, base_room, sample_city):
        """TC_RV_001: ?hotel_id=<id> returns only rooms in that hotel."""
        # Create another hotel + room that should NOT appear
        other_hotel = Hotel.objects.create(
            name="OtherHotel", city=sample_city
        )
        Room.objects.create(
            hotel=other_hotel,
            room_type="Other",
            available_rooms=2,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=100),
        )
        url = reverse("room-list") + f"?hotel_id={base_hotel.id}"
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert base_room.id in room_ids          # CheckDB — base_room returned
        assert all(
            Room.objects.get(id=rid).hotel_id == base_hotel.id
            for rid in room_ids
        ), "All returned rooms must belong to the specified hotel"

    def test_filter_by_owner_id(self, db, api_client, hotel_owner, base_hotel, base_room, sample_city):
        """TC_RV_002: ?owner_id=<id> returns only rooms owned by that user."""
        other_owner = CustomUser.objects.create_user(username="other_own", password="x")
        other_hotel = Hotel.objects.create(
            name="OtherOwner", city=sample_city, owner=other_owner
        )
        Room.objects.create(
            hotel=other_hotel,
            room_type="OtherRoom",
            available_rooms=2,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=100),
        )
        url = reverse("room-list") + f"?owner_id={hotel_owner.id}"
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert base_room.id in room_ids  # CheckDB

    def test_filter_by_hotel_name(self, db, api_client, base_hotel, base_room, sample_city):
        """TC_RV_003: ?hotel_name= uses icontains — partial match is enough."""
        url = reverse("room-list") + "?hotel_name=vinpearl"  # lower-case partial
        response = api_client.get(url)
        assert response.status_code == 200
        assert any(r["id"] == base_room.id for r in response.data["data"])  # CheckDB

    def test_filter_by_adults_capacity(self, db, api_client, base_hotel, base_room, sample_city):
        """TC_RV_004: ?adults=3 returns only rooms with adults_capacity >= 3."""
        # base_room has adults_capacity=3
        small_room = Room.objects.create(
            hotel=base_hotel,
            room_type="Small",
            adults_capacity=1,
            available_rooms=3,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=100),
        )
        url = reverse("room-list") + "?adults=3"
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert base_room.id in room_ids    # capacity=3 passes
        assert small_room.id not in room_ids  # capacity=1 filtered out

    def test_filter_by_stay_type(self, db, api_client, base_hotel, base_room, sample_city):
        """TC_RV_005: ?stay_type=dayuse returns only dayuse rooms."""
        dayuse_room = Room.objects.create(
            hotel=base_hotel,
            room_type="DayUse",
            stay_type="dayuse",
            available_rooms=2,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=100),
        )
        url = reverse("room-list") + "?stay_type=dayuse"
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert dayuse_room.id in room_ids     # dayuse returned
        assert base_room.id not in room_ids   # overnight filtered out

    def test_auto_excludes_unavailable_rooms(self, db, api_client, base_hotel, base_room, sample_city):
        """TC_RV_006: Rooms with available_rooms=0 are automatically excluded."""
        unavail_room = Room.objects.create(
            hotel=base_hotel,
            room_type="Unavailable",
            available_rooms=0,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=100),
        )
        url = reverse("room-list")
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert unavail_room.id not in room_ids  # available_rooms=0 filtered out

    def test_auto_excludes_expired_rooms(self, db, api_client, base_hotel, base_room):
        """TC_RV_007: Rooms with end_date in the past are excluded."""
        expired_room = Room.objects.create(
            hotel=base_hotel,
            room_type="Expired",
            available_rooms=3,
            start_date=date.today() - timedelta(days=30),
            end_date=date.today() - timedelta(days=1),  # yesterday = expired
        )
        url = reverse("room-list")
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert expired_room.id not in room_ids  # expired room excluded

    def test_date_range_excludes_fully_booked_rooms(self, db, api_client, base_hotel, sample_city):
        """TC_RV_008: ?start_date+end_date excludes rooms with all slots booked."""
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="BookedOut",
            total_rooms=1,
            available_rooms=1,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=365),
        )
        existing_booking = Booking.objects.create(service_type=ServiceType.HOTEL)
        sd = date.today() + timedelta(days=10)
        ed = date.today() + timedelta(days=15)
        # Use bulk_create to avoid triggering save() side-effects on available_rooms
        RoomBookingDetail.objects.bulk_create([
            RoomBookingDetail(
                booking=existing_booking,
                room=room,
                check_in=timezone.make_aware(
                    timezone.datetime(sd.year, sd.month, sd.day)
                ),
                check_out=timezone.make_aware(
                    timezone.datetime(ed.year, ed.month, ed.day)
                ),
                num_guests=1,
                room_count=1,
                total_price=500_000.0,
                final_price=500_000.0,
            )
        ])
        url = (
            reverse("room-list")
            + f"?start_date={sd}&end_date={ed}&hotel_id={base_hotel.id}"
        )
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert room.id not in room_ids  # fully booked for date range, excluded

    def test_sort_by_price_per_night_desc(self, db, api_client, base_hotel):
        """TC_RV_009: ?sort=price_per_night-desc returns rooms sorted highest price first."""
        # base_room has price 500,000; create a cheaper one
        cheap_room = Room.objects.create(
            hotel=base_hotel,
            room_type="Budget",
            price_per_night=200_000.0,
            available_rooms=2,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=100),
        )
        url = reverse("room-list") + f"?hotel_id={base_hotel.id}&sort=price_per_night-desc"
        response = api_client.get(url)
        assert response.status_code == 200
        prices = [r["price_per_night"] for r in response.data["data"]]
        assert prices == sorted(prices, reverse=True)  # descending order

    def test_invalid_filter_param_returns_empty(self, db, api_client):
        """TC_RV_010: ?hotel_id=abc (non-integer) triggers the except branch → empty list."""
        url = reverse("room-list") + "?hotel_id=abc"
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data["data"] == []  # except branch → Room.objects.none()

    def test_date_range_bug_count_vs_sum_room_count(self, db, api_client, base_hotel):
        """
        TC_RV_011: [BUG] Date range filter uses Count("id") instead of Sum("room_count").
        Two bookings each with room_count=2 give Count=2, but total booked=4 > available_rooms=3.
        The room should be excluded but the bug causes it to remain in results.
        This test is expected to FAIL until the bug is fixed.
        """
        # Room with 3 slots available
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="BugRoom",
            total_rooms=3,
            available_rooms=3,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=365),
        )
        sd = date.today() + timedelta(days=10)
        ed = date.today() + timedelta(days=15)

        # Two separate bookings, each booking 2 rooms (total=4 > available=3)
        b1 = Booking.objects.create(service_type=ServiceType.HOTEL)
        b2 = Booking.objects.create(service_type=ServiceType.HOTEL)
        check_in = timezone.make_aware(timezone.datetime(sd.year, sd.month, sd.day))
        check_out = timezone.make_aware(timezone.datetime(ed.year, ed.month, ed.day))

        # bulk_create to avoid decreasing available_rooms
        RoomBookingDetail.objects.bulk_create([
            RoomBookingDetail(
                booking=b1, room=room,
                check_in=check_in, check_out=check_out,
                num_guests=2, room_count=2,
                total_price=1_000_000.0, final_price=1_000_000.0,
            ),
            RoomBookingDetail(
                booking=b2, room=room,
                check_in=check_in, check_out=check_out,
                num_guests=2, room_count=2,
                total_price=1_000_000.0, final_price=1_000_000.0,
            ),
        ])

        url = (
            reverse("room-list")
            + f"?start_date={sd}&end_date={ed}&hotel_id={base_hotel.id}"
        )
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        # BUG: Count("id")=2 < available_rooms=3, so room is NOT excluded
        # Correct behavior: Sum("room_count")=4 > 3, so room SHOULD be excluded
        assert room.id not in room_ids  # Expected: room excluded — FAILS due to bug


# =============================================================================
# Section 2 — RoomListView.list() — pagination
# =============================================================================

class TestRoomListViewList:
    """Tests for the paginated list response format."""

    def test_paginated_response_format(self, db, api_client, base_hotel):
        """TC_RV_012: list() returns {isSuccess, meta, data} with correct meta fields."""
        # Create 25 rooms to force pagination
        for i in range(25):
            Room.objects.create(
                hotel=base_hotel,
                room_type=f"Type{i}",
                available_rooms=1,
                start_date=date.today(),
                end_date=date.today() + timedelta(days=100),
            )
        url = reverse("room-list") + f"?hotel_id={base_hotel.id}&pageSize=10&current=1"
        response = api_client.get(url)
        assert response.status_code == 200
        body = response.data
        assert body["isSuccess"] is True
        assert "meta" in body
        assert body["meta"]["totalItems"] == 25
        assert body["meta"]["currentPage"] == 1
        assert body["meta"]["itemsPerPage"] == 10


# =============================================================================
# Section 3 — RoomAdminListView.get_queryset()
# =============================================================================

class TestRoomAdminListViewGetQueryset:
    """Tests for the admin room list view filtering."""

    def test_filter_by_room_type_icontains(self, db, api_client, base_hotel, base_room):
        """TC_RV_013: ?room_type=deluxe (case-insensitive) returns matching rooms."""
        url = reverse("room-admin-list") + "?room_type=deluxe"
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert base_room.id in room_ids  # CheckDB — icontains match

    def test_filter_by_overnight_price_range(self, db, api_client, base_hotel):
        """TC_RV_014: ?min_price_per_night + max_price_per_night filters overnight rooms only."""
        room_in_range = Room.objects.create(
            hotel=base_hotel,
            room_type="InRange",
            stay_type="overnight",
            price_per_night=500_000.0,
            available_rooms=2,
        )
        room_out_range = Room.objects.create(
            hotel=base_hotel,
            room_type="OutRange",
            stay_type="overnight",
            price_per_night=1_500_000.0,
            available_rooms=2,
        )
        url = (
            reverse("room-admin-list")
            + "?min_price_per_night=300000&max_price_per_night=800000"
        )
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert room_in_range.id in room_ids     # CheckDB — 500k in range
        assert room_out_range.id not in room_ids  # CheckDB — 1.5M out of range

    def test_filter_by_dayuse_price_range(self, db, api_client, base_hotel):
        """TC_RV_015: ?min_price_per_day + max_price_per_day filters dayuse rooms only."""
        dayuse_in = Room.objects.create(
            hotel=base_hotel,
            room_type="DayIn",
            stay_type="dayuse",
            price_per_day=300_000.0,
            available_rooms=2,
        )
        dayuse_out = Room.objects.create(
            hotel=base_hotel,
            room_type="DayOut",
            stay_type="dayuse",
            price_per_day=900_000.0,
            available_rooms=2,
        )
        url = (
            reverse("room-admin-list")
            + "?min_price_per_day=200000&max_price_per_day=500000"
        )
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert dayuse_in.id in room_ids      # CheckDB
        assert dayuse_out.id not in room_ids  # CheckDB

    def test_filter_by_available_flag(self, db, api_client, base_hotel, base_room):
        """TC_RV_016: ?available=True returns only available rooms."""
        unavail_room = Room.objects.create(
            hotel=base_hotel,
            room_type="Unavail",
            available_rooms=0,
            available=False,
        )
        url = reverse("room-admin-list") + "?available=True"
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert base_room.id in room_ids         # CheckDB — available
        assert unavail_room.id not in room_ids   # CheckDB — unavailable filtered

    def test_filter_by_adults_capacity_range(self, db, api_client, base_hotel, base_room):
        """TC_RV_017: ?min_adults_capacity=2&max_adults_capacity=4 returns rooms in range."""
        # base_room has adults_capacity=3 → in range
        small_room = Room.objects.create(
            hotel=base_hotel,
            room_type="TinyRoom",
            adults_capacity=1,  # below min
            available_rooms=2,
        )
        large_room = Room.objects.create(
            hotel=base_hotel,
            room_type="BigRoom",
            adults_capacity=6,  # above max
            available_rooms=2,
        )
        url = (
            reverse("room-admin-list")
            + "?min_adults_capacity=2&max_adults_capacity=4"
        )
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]]
        assert base_room.id in room_ids      # CheckDB — capacity=3 in [2,4]
        assert small_room.id not in room_ids  # CheckDB — capacity=1 below min
        assert large_room.id not in room_ids  # CheckDB — capacity=6 above max


# =============================================================================
# Section 4 — RoomSearchView
# =============================================================================

class TestRoomSearchView:
    """Tests for GET /api/rooms/rooms/search/ endpoint."""

    def test_valid_hotel_name_returns_hotel_and_rooms(self, db, api_client, base_hotel, base_room):
        """TC_RV_018: ?hotel_name=Vinpearl returns hotel details with nested rooms."""
        url = reverse("room-search") + "?hotel_name=Vinpearl"
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        hotel_data = response.data["data"]
        assert hotel_data["name"] == "Vinpearl"
        assert any(r["id"] == base_room.id for r in hotel_data["rooms"])

    def test_missing_hotel_name_returns_400(self, db, api_client):
        """TC_RV_019: Request without ?hotel_name returns 400 with isSuccess=False."""
        url = reverse("room-search")
        response = api_client.get(url)
        assert response.status_code == 400
        assert response.data["isSuccess"] is False

    def test_hotel_not_found_returns_404(self, db, api_client):
        """TC_RV_020: Hotel with non-existent name returns 404 with isSuccess=False."""
        url = reverse("room-search") + "?hotel_name=NonExistentHotelXYZ"
        response = api_client.get(url)
        assert response.status_code == 404
        assert response.data["isSuccess"] is False

    def test_capacity_filter_applied_to_rooms(self, db, api_client, base_hotel, base_room):
        """TC_RV_021: ?adults=&children= filters rooms by capacity in search results."""
        # Create a room that does NOT meet the capacity requirement
        small_room = Room.objects.create(
            hotel=base_hotel,
            room_type="Small",
            adults_capacity=1,
            children_capacity=0,
            available_rooms=2,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=100),
        )
        # base_room has adults_capacity=3, children_capacity=1 — satisfies adults>=3, children>=1
        url = reverse("room-search") + "?hotel_name=Vinpearl&adults=3&children=1"
        response = api_client.get(url)
        assert response.status_code == 200
        room_ids = [r["id"] for r in response.data["data"]["rooms"]]
        assert base_room.id in room_ids       # CheckDB — capacity satisfied
        assert small_room.id not in room_ids   # CheckDB — too small


# =============================================================================
# Section 5 — RoomDetailView
# =============================================================================

class TestRoomDetailView:
    """Tests for GET /api/rooms/rooms/<pk>/ detail endpoint."""

    def test_existing_room_returns_200(self, db, api_client, base_room):
        """TC_RV_022: Valid room pk returns 200 with isSuccess=True and room data."""
        url = reverse("room-detail", kwargs={"pk": base_room.id})
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        assert response.data["data"]["id"] == base_room.id

    def test_missing_room_returns_400(self, db, api_client):
        """TC_RV_023: Non-existent room pk triggers the except block, returns 400."""
        url = reverse("room-detail", kwargs={"pk": 999999})
        response = api_client.get(url)
        assert response.status_code == 400


# =============================================================================
# Section 6 — RoomCreateView
# =============================================================================

class TestRoomCreateView:
    """Tests for POST /api/rooms/rooms/create/ endpoint."""

    def _room_payload(self, hotel_id, extra=None):
        """Build a valid room creation payload."""
        payload = {
            "hotel": hotel_id,
            "room_type": "Suite",
            "price_per_night": 800_000.0,
            "stay_type": "overnight",
            "adults_capacity": 2,
            "children_capacity": 0,
            "total_rooms": 3,
            "available_rooms": 3,
            "beds": 1,
        }
        if extra:
            payload.update(extra)
        return payload

    def test_create_room_with_images(self, db, api_client, base_hotel):
        """TC_RV_024: POST with images list creates Room + RoomImage records in DB."""
        payload = self._room_payload(base_hotel.id, extra={"images": ["/img1.jpg"]})
        url = reverse("room-create")
        response = api_client.post(url, data=payload, format="json")
        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        room_id = response.data["data"]["id"]
        assert RoomImage.objects.filter(room_id=room_id).count() == 1  # CheckDB

    def test_create_room_without_images(self, db, api_client, base_hotel):
        """TC_RV_025: POST without images creates Room only (no RoomImage records)."""
        payload = self._room_payload(base_hotel.id)
        url = reverse("room-create")
        response = api_client.post(url, data=payload, format="json")
        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        room_id = response.data["data"]["id"]
        assert RoomImage.objects.filter(room_id=room_id).count() == 0  # CheckDB

    def test_create_room_invalid_data_returns_400(self, db, api_client):
        """TC_RV_026: POST with missing required field (hotel) returns 400 with isSuccess=False."""
        payload = {"room_type": "Suite"}  # missing 'hotel'
        url = reverse("room-create")
        response = api_client.post(url, data=payload, format="json")
        assert response.status_code == 400
        assert response.data["isSuccess"] is False


# =============================================================================
# Section 7 — RoomUpdateView
# =============================================================================

class TestRoomUpdateView:
    """Tests for PUT/PATCH /api/rooms/rooms/<pk>/update/ endpoint."""

    def test_update_room_replaces_images(self, db, api_client, base_hotel, base_room, base_room_image):
        """TC_RV_027: PUT with new images list deletes old images and creates new ones."""
        url = reverse("room-update", kwargs={"pk": base_room.id})
        payload = {
            "hotel": base_hotel.id,
            "room_type": "Updated Suite",
            "price_per_night": 700_000.0,
            "stay_type": "overnight",
            "adults_capacity": 2,
            "children_capacity": 0,
            "total_rooms": 3,
            "available_rooms": 3,
            "beds": 1,
            "images": ["/new_img.jpg"],
        }
        response = api_client.put(url, data=payload, format="json")
        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        # Old image gone, new image created — CheckDB
        assert not RoomImage.objects.filter(id=base_room_image.id).exists()
        assert RoomImage.objects.filter(room=base_room, image="/new_img.jpg").exists()

    def test_partial_update_single_field(self, db, api_client, base_hotel, base_room):
        """TC_RV_028: PATCH with one field changes only that field in DB."""
        url = reverse("room-update", kwargs={"pk": base_room.id})
        response = api_client.patch(
            url, data={"price_per_night": 600_000.0}, format="json"
        )
        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        base_room.refresh_from_db()
        assert base_room.price_per_night == 600_000.0  # CheckDB — only price updated

    def test_update_invalid_data_returns_400(self, db, api_client, base_room):
        """TC_RV_029: PUT with invalid hotel pk returns 400 with isSuccess=False."""
        url = reverse("room-update", kwargs={"pk": base_room.id})
        response = api_client.put(
            url, data={"hotel": 999999, "room_type": ""}, format="json"
        )
        assert response.status_code == 400
        assert response.data["isSuccess"] is False


# =============================================================================
# Section 8 — RoomDeleteView
# =============================================================================

class TestRoomDeleteView:
    """Tests for DELETE /api/rooms/rooms/<pk>/delete/ endpoint."""

    def test_delete_room_successfully(self, db, api_client, base_hotel, sample_city):
        """TC_RV_030: DELETE removes the room record from DB and returns 204."""
        room_to_delete = Room.objects.create(
            hotel=base_hotel,
            room_type="ToDelete",
            available_rooms=1,
            end_date=date.today() + timedelta(days=30),
        )
        room_id = room_to_delete.id
        url = reverse("room-delete", kwargs={"pk": room_id})
        response = api_client.delete(url)
        assert response.status_code == 204
        assert not Room.objects.filter(id=room_id).exists()  # CheckDB — room is gone

    def test_delete_triggers_hotel_min_price_update(self, db, api_client, base_hotel):
        """TC_RV_031: Deleting a room cascades to update hotel.min_price in DB."""
        cheap_room = Room.objects.create(
            hotel=base_hotel,
            room_type="Cheap",
            price_per_night=100_000.0,
            available_rooms=1,
            end_date=date.today() + timedelta(days=30),
        )
        expensive_room = Room.objects.create(
            hotel=base_hotel,
            room_type="Expensive",
            price_per_night=900_000.0,
            available_rooms=1,
            end_date=date.today() + timedelta(days=30),
        )
        base_hotel.refresh_from_db()
        price_before = base_hotel.min_price

        url = reverse("room-delete", kwargs={"pk": cheap_room.id})
        api_client.delete(url)

        base_hotel.refresh_from_db()
        assert base_hotel.min_price != price_before  # CheckDB — recalculated

    def test_delete_with_active_booking_should_fail(self, db, api_client, base_hotel):
        """
        TC_RV_032: [BUG] Deleting a room that has an active booking should return 400/409.
        Current implementation does not block the deletion — test is expected to FAIL.
        """
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="ActiveBookingRoom",
            available_rooms=1,
            end_date=date.today() + timedelta(days=365),
        )
        active_booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            status=BookingStatus.CONFIRMED,
        )
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=2)
        RoomBookingDetail.objects.bulk_create([
            RoomBookingDetail(
                booking=active_booking,
                room=room,
                check_in=check_in,
                check_out=check_out,
                num_guests=1,
                room_count=1,
                total_price=500_000.0,
                final_price=500_000.0,
            )
        ])

        url = reverse("room-delete", kwargs={"pk": room.id})
        response = api_client.delete(url)
        # BUG: code does not prevent deletion → returns 204 instead of 400/409
        # Expected: 400 or 409 — room still in DB
        assert response.status_code in (400, 409), (
            f"Expected 400 or 409 but got {response.status_code}. "
            "BUG: Room was deleted despite having active booking."
        )
        assert Room.objects.filter(id=room.id).exists()  # CheckDB — room should still exist


# =============================================================================
# Section 9 — RoomImageDeleteView
# =============================================================================

class TestRoomImageDeleteView:
    """Tests for DELETE /api/rooms/room-images/<pk>/delete/ endpoint."""

    def test_delete_image_calls_os_remove_when_file_exists(
        self, db, api_client, base_room
    ):
        """TC_RV_033: When file exists on disk, os.remove() is called and record is deleted."""
        room_image = RoomImage.objects.create(
            room=base_room, image="/media/rooms/existing.jpg"
        )
        url = reverse("room-image-delete", kwargs={"pk": room_image.id})
        # Mock filesystem calls to avoid real file operations
        with patch("rooms.views.os.path.exists", return_value=True) as mock_exists:
            with patch("rooms.views.os.remove") as mock_remove:
                response = api_client.delete(url)

        assert response.status_code == 204
        assert not RoomImage.objects.filter(id=room_image.id).exists()  # CheckDB
        mock_remove.assert_called_once()  # os.remove was invoked

    def test_delete_image_no_error_when_file_missing(
        self, db, api_client, base_room
    ):
        """TC_RV_034: When file does not exist on disk, deletion still succeeds without error."""
        room_image = RoomImage.objects.create(
            room=base_room, image="/media/rooms/missing.jpg"
        )
        url = reverse("room-image-delete", kwargs={"pk": room_image.id})
        # Mock os.path.exists to return False (file not on disk)
        with patch("rooms.views.os.path.exists", return_value=False) as mock_exists:
            with patch("rooms.views.os.remove") as mock_remove:
                response = api_client.delete(url)

        assert response.status_code == 204
        assert not RoomImage.objects.filter(id=room_image.id).exists()  # CheckDB
        mock_remove.assert_not_called()  # os.remove should NOT have been called


# =============================================================================
# Section 10 — RoomAmenityListView
# =============================================================================

class TestRoomAmenityListView:
    """Tests for GET /api/rooms/amenities/ endpoint."""

    def test_filter_by_room_id(self, db, api_client, base_room, base_amenity):
        """TC_RV_035: ?room_id=<id> returns only amenities for that room."""
        # Create another room + amenity that should NOT appear
        other_room = Room.objects.create(
            hotel=base_room.hotel,
            room_type="Other",
            available_rooms=1,
        )
        other_amenity = RoomAmenity.objects.create(room=other_room, name="TV")

        url = reverse("amenities-list") + f"?room_id={base_room.id}"
        response = api_client.get(url)
        assert response.status_code == 200
        amenity_ids = [a["id"] for a in response.data["data"]]
        assert base_amenity.id in amenity_ids       # CheckDB
        assert other_amenity.id not in amenity_ids   # CheckDB

    def test_no_filters_returns_all_amenities(self, db, api_client, base_amenity):
        """TC_RV_036: No query params returns all RoomAmenity records."""
        url = reverse("amenities-list")
        response = api_client.get(url)
        assert response.status_code == 200
        amenity_ids = [a["id"] for a in response.data["data"]]
        assert base_amenity.id in amenity_ids  # CheckDB — amenity present


# =============================================================================
# Section 11 — RoomAmenityDetailView
# =============================================================================

class TestRoomAmenityDetailView:
    """Tests for GET /api/rooms/amenities/<pk>/ endpoint."""

    def test_existing_amenity_returns_200(self, db, api_client, base_amenity):
        """TC_RV_037: Valid amenity pk returns 200 with isSuccess=True."""
        url = reverse("amenities-detail", kwargs={"pk": base_amenity.id})
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data["isSuccess"] is True


# =============================================================================
# Section 12 — RoomAmenityCreateView
# =============================================================================

class TestRoomAmenityCreateView:
    """Tests for POST /api/rooms/amenities/create/ endpoint."""

    def test_create_amenity_successfully(self, db, api_client, base_room):
        """TC_RV_038: Valid POST creates a RoomAmenity in DB and returns 200."""
        url = reverse("amenities-create")
        payload = {"room": base_room.id, "name": "Free WiFi"}
        response = api_client.post(url, data=payload, format="json")
        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        assert RoomAmenity.objects.filter(room=base_room, name="Free WiFi").exists()  # CheckDB

    def test_create_amenity_missing_room_returns_400(self, db, api_client):
        """TC_RV_039: POST without 'room' field returns 400 with isSuccess=False."""
        url = reverse("amenities-create")
        payload = {"name": "WiFi"}  # missing room
        response = api_client.post(url, data=payload, format="json")
        assert response.status_code == 400
        assert response.data["isSuccess"] is False


# =============================================================================
# Section 13 — RoomAmenityUpdateView
# =============================================================================

class TestRoomAmenityUpdateView:
    """Tests for PATCH/PUT /api/rooms/amenities/<pk>/update/ endpoint."""

    def test_update_amenity_name(self, db, api_client, base_amenity):
        """TC_RV_040: PATCH updates the amenity name in DB and returns 200."""
        url = reverse("amenities-update", kwargs={"pk": base_amenity.id})
        response = api_client.patch(
            url, data={"name": "Premium WiFi"}, format="json"
        )
        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        base_amenity.refresh_from_db()
        assert base_amenity.name == "Premium WiFi"  # CheckDB

    def test_update_amenity_invalid_data_returns_400(self, db, api_client, base_amenity):
        """TC_RV_041: PUT with invalid room pk returns 400 with isSuccess=False."""
        url = reverse("amenities-update", kwargs={"pk": base_amenity.id})
        response = api_client.put(
            url,
            data={"room": 999999, "name": "X"},  # non-existent room
            format="json",
        )
        assert response.status_code == 400
        assert response.data["isSuccess"] is False


# =============================================================================
# Section 14 — RoomAmenityDeleteView
# =============================================================================

class TestRoomAmenityDeleteView:
    """Tests for DELETE /api/rooms/amenities/<pk>/delete/ endpoint."""

    def test_delete_amenity_successfully(self, db, api_client, base_amenity):
        """TC_RV_042: DELETE removes the amenity from DB and returns 200."""
        amenity_id = base_amenity.id
        url = reverse("amenities-delete", kwargs={"pk": amenity_id})
        response = api_client.delete(url)
        assert response.status_code == 200
        assert response.data["isSuccess"] is True
        assert not RoomAmenity.objects.filter(id=amenity_id).exists()  # CheckDB


# =============================================================================
# Section 15 — RoomBookingDetailView
# =============================================================================

class TestRoomBookingDetailView:
    """Tests for GET /api/rooms/rooms-booking/<pk>/ booking detail endpoint."""

    def test_existing_booking_detail_returns_200(
        self, db, api_client, base_booking_detail
    ):
        """TC_RV_043: Valid pk returns 200 with isSuccess=True and booking detail data."""
        url = reverse("room-booking-detail", kwargs={"pk": base_booking_detail.id})
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data["isSuccess"] is True

    def test_missing_booking_detail_returns_400(self, db, api_client):
        """TC_RV_044: Non-existent pk triggers the except block, returns 400."""
        url = reverse("room-booking-detail", kwargs={"pk": 999999})
        response = api_client.get(url)
        assert response.status_code == 400


# =============================================================================
# Section 16 — CommonPagination.get_paginated_response()
# =============================================================================

class TestCommonPagination:
    """Tests for the shared pagination class used across list views."""

    def test_paginated_response_meta_format(self, db, api_client, base_hotel):
        """
        TC_RV_045: Paginated response includes isSuccess, message, meta and data.
        meta must contain totalItems, currentPage, itemsPerPage, totalPages.
        """
        for i in range(30):
            Room.objects.create(
                hotel=base_hotel,
                room_type=f"PagRoom{i}",
                available_rooms=1,
                start_date=date.today(),
                end_date=date.today() + timedelta(days=100),
            )
        url = (
            reverse("room-list")
            + f"?hotel_id={base_hotel.id}&pageSize=10&current=2"
        )
        response = api_client.get(url)
        assert response.status_code == 200
        meta = response.data["meta"]
        assert meta["totalItems"] == 30
        assert meta["currentPage"] == 2
        assert meta["itemsPerPage"] == 10
        assert meta["totalPages"] == 3

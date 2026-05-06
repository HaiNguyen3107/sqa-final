"""
Unit Tests — rooms/models.py
Module  : Room Management
Tester  : Hai Nguyen
Date    : 15/4/2026

Test Cases covered:
    TC_RM_001  Room.capacity                — normal adult + children
    TC_RM_002  Room.capacity                — children = 0
    TC_RM_003  Room.__str__()               — normal room
    TC_RM_004  Room.save()                  — available_rooms = 0 sets available=False
    TC_RM_005  Room.save()                  — end_date in the past sets available=False
    TC_RM_006  Room.save()                  — valid rooms & end_date sets available=True
    TC_RM_007  Room.save()                  — hotel min_price update trigger (cascade)
    TC_RM_008  Room.save()                  — end_date = today (boundary) sets available=True
    TC_RM_009  Room.decrease_available_rooms() — decrease by 1
    TC_RM_010  Room.decrease_available_rooms() — decrease to 0, cannot go below 0
    TC_RM_011  Room.decrease_available_rooms() — sets available=False when rooms hit 0
    TC_RM_012  Room.delete()               — triggers hotel.update_min_price()
    TC_RM_013  Room.get_active_promotion() — returns highest discount among active promos
    TC_RM_014  Room.get_active_promotion() — no promotions returns None
    TC_RM_015  Room.get_active_promotion() — expired promotion returns None
    TC_RM_016  Room.get_active_promotion() — inactive promotion (is_active=False) returns None
    TC_RM_017  RoomImage.__str__()         — normal format
    TC_RM_018  RoomAmenity.__str__()       — normal format
    TC_RM_019  RoomBookingDetail.save()    — overnight 2 nights, 1 room
    TC_RM_020  RoomBookingDetail.save()    — overnight 3 nights, 2 rooms
    TC_RM_021  RoomBookingDetail.save()    — dayuse pricing
    TC_RM_022  RoomBookingDetail.save()    — check-in same day as check-out (min 1 night)
    TC_RM_023  RoomBookingDetail.save()    — promotion percent only
    TC_RM_024  RoomBookingDetail.save()    — promotion percent + max amount cap
    TC_RM_025  RoomBookingDetail.save()    — promotion fixed amount only
    TC_RM_026  RoomBookingDetail.save()    — no promotion
    TC_RM_027  RoomBookingDetail.save()    — auto-assign room_type from room
    TC_RM_028  RoomBookingDetail.save()    — auto-assign owner_hotel from room.hotel.owner
    TC_RM_029  RoomBookingDetail.save()    — new booking decreases available_rooms
    TC_RM_030  RoomBookingDetail.save()    — syncs total_price/discount/final_price to Booking
    TC_RM_031  RoomBookingDetail.save()    — missing room or dates yields total_price = 0
    TC_RM_032  RoomBookingDetail.__str__() — normal format

Run with:
    pytest rooms/tests/test_models.py -v --cov=rooms --cov-branch
"""

import pytest
from datetime import date, timedelta
from unittest.mock import patch

from django.utils import timezone

from accounts.models import CustomUser
from bookings.constants.service_type import ServiceType
from bookings.models import Booking
from cities.models import City
from countries.models import Country
from hotels.models import Hotel
from promotions.models import Promotion, RoomPromotion
from rooms.models import Room, RoomAmenity, RoomBookingDetail, RoomImage


# =============================================================================
# Fixtures — shared setup objects
# =============================================================================

@pytest.fixture
def sample_country(db):
    """Create a Country required by City."""
    return Country.objects.create(name="Vietnam")


@pytest.fixture
def sample_city(db, sample_country):
    """Create a City required by Hotel."""
    return City.objects.create(name="Hanoi", country=sample_country)


@pytest.fixture
def hotel_owner(db):
    """Create a CustomUser acting as hotel owner."""
    return CustomUser.objects.create_user(
        username="owner_rm", password="pass", role="owner"
    )


@pytest.fixture
def base_hotel(db, sample_city, hotel_owner):
    """Create a Hotel with basic fields; min_price starts at 0."""
    return Hotel.objects.create(
        name="Vinpearl", city=sample_city, owner=hotel_owner, min_price=0.0
    )


@pytest.fixture
def base_room(db, base_hotel):
    """
    Create a Room with valid future end_date and available_rooms > 0.
    Available will be set to True by Room.save().
    """
    return Room.objects.create(
        hotel=base_hotel,
        room_type="Deluxe",
        price_per_night=500_000.0,
        adults_capacity=2,
        children_capacity=1,
        total_rooms=5,
        available_rooms=5,
        start_date=date.today(),
        end_date=date.today() + timedelta(days=365),
    )


@pytest.fixture
def sample_booking(db, base_hotel):
    """Create a bare Booking (no RoomBookingDetail attached yet)."""
    return Booking.objects.create(service_type=ServiceType.HOTEL)


@pytest.fixture
def active_promotion(db):
    """Create a Promotion that is currently active."""
    now = timezone.now()
    return Promotion.objects.create(
        title="Summer Sale",
        discount_percent=20.0,
        discount_amount=0.0,
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=30),
        is_active=True,
    )


# =============================================================================
# Section 1 — Room.capacity (property)
# =============================================================================

class TestRoomCapacityProperty:
    """Tests for the Room.capacity computed property."""

    def test_capacity_with_adults_and_children(self, db, base_hotel):
        """TC_RM_001: capacity = adults + children when both > 0."""
        room = Room(
            hotel=base_hotel,
            room_type="Family",
            adults_capacity=2,
            children_capacity=1,
            available_rooms=3,
            end_date=date.today() + timedelta(days=10),
        )
        assert room.capacity == 3  # 2 + 1

    def test_capacity_children_zero(self, db, base_hotel):
        """TC_RM_002: capacity = adults_capacity only when children = 0."""
        room = Room(
            hotel=base_hotel,
            room_type="Standard",
            adults_capacity=3,
            children_capacity=0,
        )
        assert room.capacity == 3  # 3 + 0


# =============================================================================
# Section 2 — Room.__str__()
# =============================================================================

class TestRoomStr:
    """Tests for Room.__str__() string representation."""

    def test_str_normal_room(self, db, base_room):
        """TC_RM_003: __str__ returns '<hotel_name> - <room_type>' format."""
        assert str(base_room) == "Vinpearl - Deluxe"


# =============================================================================
# Section 3 — Room.save() — availability auto-flag
# =============================================================================

class TestRoomSave:
    """Tests for Room.save() automatic availability management."""

    def test_save_sets_available_false_when_no_rooms(self, db, base_hotel):
        """TC_RM_004: available_rooms=0 forces available=False regardless of end_date."""
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="Economy",
            available_rooms=0,
            end_date=date.today() + timedelta(days=30),
        )
        room.refresh_from_db()
        assert room.available is False  # CheckDB

    def test_save_sets_available_false_when_past_end_date(self, db, base_hotel):
        """TC_RM_005: end_date in the past forces available=False even if rooms left."""
        # Use timezone.now().date() (UTC) to match what Room.save() compares against
        past_date = timezone.now().date() - timedelta(days=1)
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="Economy",
            available_rooms=5,
            end_date=past_date,
        )
        room.refresh_from_db()
        assert room.available is False  # CheckDB

    def test_save_sets_available_true_when_valid(self, db, base_hotel):
        """TC_RM_006: available_rooms>0 and future end_date sets available=True."""
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="Superior",
            available_rooms=3,
            end_date=date.today() + timedelta(days=30),
        )
        room.refresh_from_db()
        assert room.available is True  # CheckDB

    def test_save_triggers_hotel_min_price_update(self, db, base_hotel):
        """TC_RM_007: Creating a room cascades to update hotel.min_price in DB."""
        previous_min_price = base_hotel.min_price
        Room.objects.create(
            hotel=base_hotel,
            room_type="Budget",
            price_per_night=300_000.0,
            available_rooms=2,
            end_date=date.today() + timedelta(days=10),
        )
        base_hotel.refresh_from_db()
        # Hotel.update_min_price() sets min_price to avg of available rooms
        assert base_hotel.min_price != previous_min_price  # CheckDB — cascading update

    def test_save_available_true_when_end_date_is_today(self, db, base_hotel):
        """TC_RM_008: end_date = today is NOT past (strict today > end_date), so available=True."""
        today = date.today()
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="Boundary",
            available_rooms=3,
            end_date=today,
        )
        room.refresh_from_db()
        # Condition in save(): today > end_date (strict greater-than)
        # When end_date == today, condition is False → available=True
        assert room.available is True  # CheckDB


# =============================================================================
# Section 4 — Room.decrease_available_rooms()
# =============================================================================

class TestDecreaseAvailableRooms:
    """Tests for Room.decrease_available_rooms()."""

    def test_decrease_by_one(self, db, base_room):
        """TC_RM_009: Decreasing by 1 reduces available_rooms by exactly 1."""
        initial = base_room.available_rooms  # 5
        base_room.decrease_available_rooms(1)
        base_room.refresh_from_db()
        assert base_room.available_rooms == initial - 1  # CheckDB

    def test_decrease_cannot_go_below_zero(self, db, base_hotel):
        """TC_RM_010: available_rooms is clamped to 0 via max(0, ...) when over-decreased."""
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="Clamped",
            available_rooms=1,
            end_date=date.today() + timedelta(days=10),
        )
        room.decrease_available_rooms(3)  # decrease by more than available
        room.refresh_from_db()
        assert room.available_rooms == 0  # CheckDB — cannot go negative

    def test_decrease_to_zero_sets_available_false(self, db, base_hotel):
        """TC_RM_011: available_rooms reaching 0 triggers save() which sets available=False."""
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="TightRoom",
            available_rooms=1,
            end_date=date.today() + timedelta(days=10),
        )
        room.decrease_available_rooms(1)  # exactly empties the room
        room.refresh_from_db()
        assert room.available_rooms == 0    # CheckDB
        assert room.available is False       # CheckDB — save() triggered inside decrease


# =============================================================================
# Section 5 — Room.delete()
# =============================================================================

class TestRoomDelete:
    """Tests for Room.delete() — cascade hotel price update."""

    def test_delete_triggers_hotel_min_price_update(self, db, base_hotel):
        """TC_RM_012: Deleting a room calls hotel.update_min_price() in DB."""
        room_cheap = Room.objects.create(
            hotel=base_hotel,
            room_type="Cheap",
            price_per_night=100_000.0,
            available_rooms=1,
            end_date=date.today() + timedelta(days=10),
        )
        room_expensive = Room.objects.create(
            hotel=base_hotel,
            room_type="Expensive",
            price_per_night=900_000.0,
            available_rooms=1,
            end_date=date.today() + timedelta(days=10),
        )
        base_hotel.refresh_from_db()
        price_before_delete = base_hotel.min_price

        room_cheap.delete()  # removing lowest–price room should raise the average

        base_hotel.refresh_from_db()
        assert base_hotel.min_price != price_before_delete  # CheckDB


# =============================================================================
# Section 6 — Room.get_active_promotion()
# =============================================================================

class TestGetActivePromotion:
    """Tests for Room.get_active_promotion() business logic."""

    def test_returns_highest_discount_among_active_promos(self, db, base_room):
        """TC_RM_013: When multiple active promos exist, returns the one with highest discount."""
        now = timezone.now()

        promo_low = Promotion.objects.create(
            title="Promo 10%",
            discount_percent=10.0,
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=30),
            is_active=True,
        )
        promo_high = Promotion.objects.create(
            title="Promo 20%",
            discount_percent=20.0,
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=30),
            is_active=True,
        )
        RoomPromotion.objects.create(
            promotion=promo_low, room=base_room, discount_percent=10.0
        )
        RoomPromotion.objects.create(
            promotion=promo_high, room=base_room, discount_percent=20.0
        )

        result = base_room.get_active_promotion()
        assert result is not None
        assert result["discount_percent"] == 20.0  # highest discount selected

    def test_returns_none_when_no_promotions(self, db, base_room):
        """TC_RM_014: Returns None when the room has no linked promotions."""
        result = base_room.get_active_promotion()
        assert result is None

    def test_returns_none_when_promotion_expired(self, db, base_room):
        """TC_RM_015: Expired promotions (end_date in past) are ignored."""
        now = timezone.now()
        expired_promo = Promotion.objects.create(
            title="Expired Promo",
            discount_percent=15.0,
            start_date=now - timedelta(days=30),
            end_date=now - timedelta(days=1),  # already expired
            is_active=True,
        )
        RoomPromotion.objects.create(
            promotion=expired_promo, room=base_room, discount_percent=15.0
        )

        result = base_room.get_active_promotion()
        assert result is None

    def test_returns_none_when_promotion_inactive(self, db, base_room):
        """TC_RM_016: Promotions with is_active=False are skipped."""
        now = timezone.now()
        inactive_promo = Promotion.objects.create(
            title="Inactive Promo",
            discount_percent=10.0,
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=30),
            is_active=False,  # disabled
        )
        RoomPromotion.objects.create(
            promotion=inactive_promo, room=base_room, discount_percent=10.0
        )

        result = base_room.get_active_promotion()
        assert result is None


# =============================================================================
# Section 7 — RoomImage.__str__() / RoomAmenity.__str__()
# =============================================================================

class TestRoomImageAndAmenityStr:
    """Tests for RoomImage.__str__() and RoomAmenity.__str__()."""

    def test_room_image_str(self, db, base_room):
        """TC_RM_017: RoomImage.__str__() returns 'Image for <room_type> in <hotel_name>'."""
        image = RoomImage.objects.create(room=base_room, image="/media/rooms/test.jpg")
        assert str(image) == "Image for Deluxe in Vinpearl"

    def test_room_amenity_str(self, db, base_room):
        """TC_RM_018: RoomAmenity.__str__() returns '<name> (<room_type>)'."""
        amenity = RoomAmenity.objects.create(room=base_room, name="WiFi")
        assert str(amenity) == "WiFi (Deluxe)"


# =============================================================================
# Section 8 — RoomBookingDetail.save() — pricing logic
# =============================================================================

class TestRoomBookingDetailSave:
    """Tests for RoomBookingDetail.save() price calculation and side effects."""

    def _make_booking_detail(
        self,
        db,
        base_hotel,
        room_kwargs=None,
        detail_kwargs=None,
    ):
        """Helper: create a Room + Booking + RoomBookingDetail in one call."""
        room_defaults = dict(
            hotel=base_hotel,
            room_type="Suite",
            price_per_night=500_000.0,
            price_per_day=300_000.0,
            stay_type="overnight",
            total_rooms=10,
            available_rooms=10,
            end_date=date.today() + timedelta(days=365),
        )
        if room_kwargs:
            room_defaults.update(room_kwargs)
        room = Room.objects.create(**room_defaults)

        booking = Booking.objects.create(service_type=ServiceType.HOTEL)

        future_check_in = timezone.now() + timedelta(days=10)
        future_check_out = timezone.now() + timedelta(days=12)

        detail_defaults = dict(
            booking=booking,
            room=room,
            check_in=future_check_in,
            check_out=future_check_out,
            num_guests=1,
            room_count=1,
        )
        if detail_kwargs:
            detail_defaults.update(detail_kwargs)
        detail = RoomBookingDetail.objects.create(**detail_defaults)
        return room, booking, detail

    # --- Pricing ---

    def test_overnight_2_nights_1_room(self, db, base_hotel):
        """TC_RM_019: Overnight stay, 2 nights × 1 room = 1,000,000."""
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=2)  # 2 nights
        _, _, detail = self._make_booking_detail(
            db, base_hotel,
            room_kwargs={"price_per_night": 500_000.0},
            detail_kwargs={"check_in": check_in, "check_out": check_out, "room_count": 1},
        )
        assert detail.total_price == pytest.approx(1_000_000.0)  # CheckDB

    def test_overnight_3_nights_2_rooms(self, db, base_hotel):
        """TC_RM_020: Overnight stay, 3 nights × 2 rooms = 2,400,000."""
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=3)  # 3 nights
        _, _, detail = self._make_booking_detail(
            db, base_hotel,
            room_kwargs={"price_per_night": 400_000.0},
            detail_kwargs={"check_in": check_in, "check_out": check_out, "room_count": 2},
        )
        assert detail.total_price == pytest.approx(2_400_000.0)  # CheckDB

    def test_dayuse_pricing(self, db, base_hotel):
        """TC_RM_021: Day-use stay uses price_per_day, 2 rooms = 600,000."""
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(hours=8)
        _, _, detail = self._make_booking_detail(
            db, base_hotel,
            room_kwargs={"stay_type": "dayuse", "price_per_day": 300_000.0},
            detail_kwargs={"check_in": check_in, "check_out": check_out, "room_count": 2},
        )
        assert detail.total_price == pytest.approx(600_000.0)  # CheckDB

    def test_same_checkin_checkout_min_1_night(self, db, base_hotel):
        """TC_RM_022: check_in == check_out means 0 days, code forces num_nights=1, total=500,000."""
        same_time = timezone.now() + timedelta(days=5)
        _, _, detail = self._make_booking_detail(
            db, base_hotel,
            room_kwargs={"price_per_night": 500_000.0},
            detail_kwargs={"check_in": same_time, "check_out": same_time, "room_count": 1},
        )
        assert detail.total_price == pytest.approx(500_000.0)  # CheckDB — min 1 night applied

    # --- Promotions ---

    def test_promotion_percent_only(self, db, base_hotel):
        """TC_RM_023: Percent-only promo: 10% of 1,000,000 = discount 100,000, final 900,000."""
        now = timezone.now()
        promo = Promotion.objects.create(
            title="10% Off",
            discount_percent=10.0,
            discount_amount=0.0,
            start_date=now - timedelta(hours=1),
            end_date=now + timedelta(days=30),
            is_active=True,
        )
        check_in = now + timedelta(days=5)
        check_out = check_in + timedelta(days=2)  # 2 nights → total 1,000,000
        room, booking, detail = self._make_booking_detail(
            db, base_hotel,
            room_kwargs={"price_per_night": 500_000.0},
            detail_kwargs={"check_in": check_in, "check_out": check_out, "room_count": 1},
        )
        RoomPromotion.objects.create(
            promotion=promo, room=room, discount_percent=10.0, discount_amount=0.0
        )
        # Re-save so promotion logic is applied
        detail.save()
        detail.refresh_from_db()
        assert detail.discount_amount == pytest.approx(100_000.0)  # CheckDB
        assert detail.final_price == pytest.approx(900_000.0)       # CheckDB

    def test_promotion_percent_capped_by_max_amount(self, db, base_hotel):
        """TC_RM_024: 20% of 1,000,000 = 200,000 but discount_amount cap is 150,000."""
        now = timezone.now()
        promo = Promotion.objects.create(
            title="20% capped",
            discount_percent=20.0,
            discount_amount=150_000.0,  # cap in promo itself
            start_date=now - timedelta(hours=1),
            end_date=now + timedelta(days=30),
            is_active=True,
        )
        check_in = now + timedelta(days=5)
        check_out = check_in + timedelta(days=2)  # 2 nights → total 1,000,000
        room, booking, detail = self._make_booking_detail(
            db, base_hotel,
            room_kwargs={"price_per_night": 500_000.0},
            detail_kwargs={"check_in": check_in, "check_out": check_out, "room_count": 1},
        )
        RoomPromotion.objects.create(
            promotion=promo, room=room, discount_percent=20.0, discount_amount=150_000.0
        )
        detail.save()
        detail.refresh_from_db()
        assert detail.discount_amount == pytest.approx(150_000.0)  # CheckDB — capped
        assert detail.final_price == pytest.approx(850_000.0)       # CheckDB

    def test_promotion_fixed_amount_only(self, db, base_hotel):
        """TC_RM_025: Fixed-amount promo (percent=0): discount=200,000, final=800,000."""
        now = timezone.now()
        promo = Promotion.objects.create(
            title="Flat 200k Off",
            discount_percent=0.0,
            discount_amount=200_000.0,
            start_date=now - timedelta(hours=1),
            end_date=now + timedelta(days=30),
            is_active=True,
        )
        check_in = now + timedelta(days=5)
        check_out = check_in + timedelta(days=2)  # 2 nights → total 1,000,000
        room, booking, detail = self._make_booking_detail(
            db, base_hotel,
            room_kwargs={"price_per_night": 500_000.0},
            detail_kwargs={"check_in": check_in, "check_out": check_out, "room_count": 1},
        )
        RoomPromotion.objects.create(
            promotion=promo, room=room, discount_percent=0.0, discount_amount=200_000.0
        )
        detail.save()
        detail.refresh_from_db()
        assert detail.discount_amount == pytest.approx(200_000.0)  # CheckDB
        assert detail.final_price == pytest.approx(800_000.0)       # CheckDB

    def test_no_promotion_applied(self, db, base_hotel):
        """TC_RM_026: Room without any promotion: discount=0, final_price=total_price."""
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=2)  # 2 nights → total 1,000,000
        _, _, detail = self._make_booking_detail(
            db, base_hotel,
            room_kwargs={"price_per_night": 500_000.0},
            detail_kwargs={"check_in": check_in, "check_out": check_out, "room_count": 1},
        )
        detail.refresh_from_db()
        assert detail.discount_amount == pytest.approx(0.0)          # CheckDB
        assert detail.final_price == pytest.approx(detail.total_price)  # CheckDB

    # --- Auto-assignment ---

    def test_auto_assign_room_type_from_room(self, db, base_hotel):
        """TC_RM_027: If room_type is blank, save() copies it from room.room_type."""
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=1)
        room, booking, detail = self._make_booking_detail(
            db, base_hotel,
            room_kwargs={"room_type": "Suite"},
            detail_kwargs={
                "check_in": check_in,
                "check_out": check_out,
                "room_type": "",  # intentionally blank
            },
        )
        detail.refresh_from_db()
        assert detail.room_type == "Suite"  # CheckDB — copied from room

    def test_auto_assign_owner_hotel_from_room(self, db, base_hotel):
        """TC_RM_028: If owner_hotel is None, save() copies room.hotel.owner."""
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=1)
        room, booking, detail = self._make_booking_detail(
            db, base_hotel,
            detail_kwargs={
                "check_in": check_in,
                "check_out": check_out,
                "owner_hotel": None,  # explicitly blank
            },
        )
        detail.refresh_from_db()
        assert detail.owner_hotel == base_hotel.owner  # CheckDB — copied from hotel.owner

    # --- Side effects ---

    def test_new_booking_decreases_available_rooms(self, db, base_hotel):
        """TC_RM_029: Creating a new RoomBookingDetail reduces room.available_rooms by room_count."""
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="AvailRoom",
            available_rooms=5,
            total_rooms=10,
            end_date=date.today() + timedelta(days=365),
        )
        booking = Booking.objects.create(service_type=ServiceType.HOTEL)
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=1)

        RoomBookingDetail.objects.create(
            booking=booking,
            room=room,
            check_in=check_in,
            check_out=check_out,
            num_guests=2,
            room_count=2,
        )
        room.refresh_from_db()
        assert room.available_rooms == 3  # CheckDB — 5 - 2 = 3

    def test_booking_syncs_prices_to_booking_record(self, db, base_hotel):
        """TC_RM_030: Creating RoomBookingDetail updates Booking.total_price/discount/final_price."""
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="SyncRoom",
            price_per_night=500_000.0,
            available_rooms=5,
            total_rooms=10,
            end_date=date.today() + timedelta(days=365),
        )
        booking = Booking.objects.create(service_type=ServiceType.HOTEL)
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=2)  # 2 nights

        detail = RoomBookingDetail.objects.create(
            booking=booking,
            room=room,
            check_in=check_in,
            check_out=check_out,
            num_guests=1,
            room_count=1,
        )
        booking.refresh_from_db()
        # Booking should mirror the detail's prices
        assert booking.total_price == pytest.approx(detail.total_price)     # CheckDB
        assert booking.discount_amount == pytest.approx(detail.discount_amount)  # CheckDB
        assert booking.final_price == pytest.approx(detail.final_price)     # CheckDB

    def test_total_price_zero_when_data_incomplete(self, db, base_room, sample_booking):
        """TC_RM_031: When room or dates are missing, total_price is set to 0."""
        # Use patch to skip the actual DB write so we can set non-nullable fields to None
        from django.db import models as django_models
        detail = RoomBookingDetail(
            booking=sample_booking,
            room=base_room,
            check_in=timezone.now() + timedelta(days=5),
            check_out=timezone.now() + timedelta(days=7),
            num_guests=1,
        )
        # Override check_in to None to force the else-branch in save()
        # Patch super().save() to prevent IntegrityError from null DateTimeField
        with patch.object(django_models.Model, "save", lambda self, *a, **kw: None):
            detail.check_in = None
            detail.save()
        assert detail.total_price == 0


# =============================================================================
# Section 9 — RoomBookingDetail.__str__()
# =============================================================================

class TestRoomBookingDetailStr:
    """Tests for RoomBookingDetail.__str__() string representation."""

    def test_str_normal_format(self, db, base_hotel):
        """TC_RM_032: __str__ returns 'HotelBooking for <code> | <room_type> x <count>'."""
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="Deluxe",
            available_rooms=5,
            total_rooms=10,
            end_date=date.today() + timedelta(days=365),
        )
        booking = Booking.objects.create(service_type=ServiceType.HOTEL)
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=1)
        detail = RoomBookingDetail.objects.create(
            booking=booking,
            room=room,
            check_in=check_in,
            check_out=check_out,
            num_guests=2,
            room_count=2,
            room_type="Deluxe",
        )
        expected = f"HotelBooking for {booking.booking_code} | Deluxe x 2"
        assert str(detail) == expected

"""
Unit Tests — rooms/serializers.py
Module  : Room Management
Tester  : Hai Nguyen
Date    : 15/4/2026

Test Cases covered:
    TC_RS_001  RoomSerializer.get_promotion()            — room has active promotion
    TC_RS_002  RoomSerializer.get_promotion()            — no promotion returns None
    TC_RS_003  RoomSerializer.get_has_promotion()        — active promotion returns True
    TC_RS_004  RoomSerializer.get_has_promotion()        — no promotion returns False
    TC_RS_005  RoomCreateSerializer.create()             — with amenities
    TC_RS_006  RoomCreateSerializer.create()             — without amenities
    TC_RS_007  RoomCreateSerializer.create()             — default start/end dates
    TC_RS_008  RoomCreateSerializer.create()             — custom start/end dates preserved
    TC_RS_009  RoomBookingDetailCreateSerializer.validate() — valid data passes
    TC_RS_010  RoomBookingDetailCreateSerializer.validate() — check_in >= check_out raises error
    TC_RS_011  RoomBookingDetailCreateSerializer.validate() — check_in in the past raises error
    TC_RS_012  RoomBookingDetailCreateSerializer.validate() — guests exceed capacity raises error
    TC_RS_013  RoomBookingDetailCreateSerializer.validate() — room_count exceeds available raises error
    TC_RS_014  RoomBookingDetailCreateSerializer.validate() — overlap fully booked raises error
    TC_RS_015  RoomBookingDetailCreateSerializer.validate() — overlap but rooms still available passes
    TC_RS_016  RoomBookingDetailCreateSerializer.validate() — cancelled bookings excluded from overlap
    TC_RS_021  RoomBookingDetailCreateSerializer.validate() — same-day boundary is not an overlap
    TC_RS_022  RoomBookingDetailCreateSerializer.validate() — [BUG] check_out beyond room.end_date
    TC_RS_023  RoomBookingDetailCreateSerializer.validate() — [BUG] negative price / zero capacity

Run with:
    pytest rooms/tests/test_serializers.py -v --cov=rooms --cov-branch
"""

import pytest
from datetime import date, timedelta

from django.utils import timezone

from accounts.models import CustomUser
from bookings.constants.booking_status import BookingStatus
from bookings.constants.service_type import ServiceType
from bookings.models import Booking
from cities.models import City
from countries.models import Country
from hotels.models import Hotel
from promotions.models import Promotion, RoomPromotion
from rooms.models import Room, RoomAmenity, RoomBookingDetail
from rooms.serializers import (
    RoomBookingDetailCreateSerializer,
    RoomCreateSerializer,
    RoomSerializer,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def sample_country(db):
    """Country required by City."""
    return Country.objects.create(name="TestCountry")


@pytest.fixture
def sample_city(db, sample_country):
    """City required by Hotel."""
    return City.objects.create(name="TestCity", country=sample_country)


@pytest.fixture
def hotel_owner(db):
    """Hotel owner account."""
    return CustomUser.objects.create_user(
        username="owner_ser", password="pass", role="owner"
    )


@pytest.fixture
def base_hotel(db, sample_city, hotel_owner):
    """Hotel with one owner."""
    return Hotel.objects.create(name="TestHotel", city=sample_city, owner=hotel_owner)


@pytest.fixture
def base_room(db, base_hotel):
    """Standard Room with generous available_rooms and a future end_date."""
    return Room.objects.create(
        hotel=base_hotel,
        room_type="Standard",
        price_per_night=500_000.0,
        adults_capacity=2,
        children_capacity=1,
        total_rooms=5,
        available_rooms=5,
        start_date=date.today(),
        end_date=date.today() + timedelta(days=365),
    )


@pytest.fixture
def active_promotion(db):
    """An active promotion valid for 30 more days."""
    now = timezone.now()
    return Promotion.objects.create(
        title="Active Promo",
        discount_percent=15.0,
        discount_amount=0.0,
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=30),
        is_active=True,
    )


@pytest.fixture
def sample_booking(db):
    """Bare Booking record with no detail yet."""
    return Booking.objects.create(service_type=ServiceType.HOTEL)


# =============================================================================
# Section 1 — RoomSerializer.get_promotion() / get_has_promotion()
# =============================================================================

class TestRoomSerializerPromotionFields:
    """Tests for RoomSerializer's two SerializerMethodFields related to promotions."""

    def test_get_promotion_returns_promo_data_when_active(
        self, db, base_room, active_promotion
    ):
        """TC_RS_001: get_promotion() returns a dict with promotion details."""
        RoomPromotion.objects.create(
            promotion=active_promotion,
            room=base_room,
            discount_percent=15.0,
        )
        serializer = RoomSerializer(base_room)
        promo_data = serializer.data["promotion"]

        assert promo_data is not None
        assert promo_data["title"] == "Active Promo"
        assert promo_data["discount_percent"] == 15.0

    def test_get_promotion_returns_none_when_no_promotions(self, db, base_room):
        """TC_RS_002: get_promotion() returns None when room has no promotions."""
        serializer = RoomSerializer(base_room)
        assert serializer.data["promotion"] is None

    def test_get_has_promotion_true_when_active(
        self, db, base_room, active_promotion
    ):
        """TC_RS_003: get_has_promotion() returns True when an active promotion exists."""
        RoomPromotion.objects.create(
            promotion=active_promotion,
            room=base_room,
            discount_percent=15.0,
        )
        serializer = RoomSerializer(base_room)
        assert serializer.data["has_promotion"] is True

    def test_get_has_promotion_false_when_no_promotions(self, db, base_room):
        """TC_RS_004: get_has_promotion() returns False when no promotions are linked."""
        serializer = RoomSerializer(base_room)
        assert serializer.data["has_promotion"] is False


# =============================================================================
# Section 2 — RoomCreateSerializer.create()
# =============================================================================

class TestRoomCreateSerializerCreate:
    """Tests for RoomCreateSerializer.create() — room + amenity creation."""

    def _make_room_payload(self, hotel, extra=None):
        """Build a minimal valid payload for RoomCreateSerializer."""
        payload = {
            "hotel": hotel.id,
            "room_type": "Deluxe",
            "price_per_night": 600_000.0,
            "stay_type": "overnight",
            "adults_capacity": 2,
            "children_capacity": 0,
            "total_rooms": 5,
            "available_rooms": 5,
            "beds": 2,
        }
        if extra:
            payload.update(extra)
        return payload

    def test_create_room_with_amenities(self, db, base_hotel):
        """TC_RS_005: create() creates Room + RoomAmenity records from amenities_data."""
        payload = self._make_room_payload(
            base_hotel,
            extra={
                "amenities_data": [{"name": "WiFi"}, {"name": "TV"}],
            },
        )
        serializer = RoomCreateSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors

        room = serializer.save()

        assert room.pk is not None  # CheckDB — room created
        amenity_names = list(
            RoomAmenity.objects.filter(room=room).values_list("name", flat=True)
        )
        assert set(amenity_names) == {"WiFi", "TV"}  # CheckDB — 2 amenities created

    def test_create_room_without_amenities(self, db, base_hotel):
        """TC_RS_006: create() creates Room only when no amenities_data provided."""
        payload = self._make_room_payload(base_hotel)
        serializer = RoomCreateSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors

        room = serializer.save()

        assert room.pk is not None  # CheckDB — room created
        assert RoomAmenity.objects.filter(room=room).count() == 0  # CheckDB — no amenities

    def test_create_room_auto_sets_default_dates(self, db, base_hotel):
        """TC_RS_007: If start_date/end_date not supplied, create() uses today and today+365."""
        # Use timezone.now().date() (UTC) to match what the serializer stores via timezone.now().date()
        today = timezone.now().date()
        payload = self._make_room_payload(base_hotel)
        # Explicitly omit start_date and end_date from payload
        payload.pop("start_date", None)
        payload.pop("end_date", None)

        serializer = RoomCreateSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        room = serializer.save()

        assert room.start_date == today                          # CheckDB
        assert room.end_date == today + timedelta(days=365)     # CheckDB

    def test_create_room_preserves_custom_dates(self, db, base_hotel):
        """TC_RS_008: Provided start_date/end_date are preserved and not overwritten."""
        custom_start = date(2026, 6, 1)
        custom_end = date(2026, 12, 31)
        payload = self._make_room_payload(
            base_hotel,
            extra={"start_date": str(custom_start), "end_date": str(custom_end)},
        )
        serializer = RoomCreateSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        room = serializer.save()

        assert room.start_date == custom_start  # CheckDB
        assert room.end_date == custom_end      # CheckDB


# =============================================================================
# Section 3 — RoomBookingDetailCreateSerializer.validate()
# =============================================================================

class TestRoomBookingDetailCreateSerializerValidate:
    """Tests for the validate() method covering all business-rule branches."""

    def _build_validate_data(self, room, check_in=None, check_out=None, extra=None):
        """Build a data dict for calling serializer.validate() directly."""
        if check_in is None:
            check_in = timezone.now() + timedelta(days=3)
        if check_out is None:
            check_out = check_in + timedelta(days=2)
        data = {
            "room": room,
            "check_in": check_in,
            "check_out": check_out,
            "num_guests": 2,
            "room_count": 1,
        }
        if extra:
            data.update(extra)
        return data

    def test_valid_booking_passes_validation(self, db, base_room):
        """TC_RS_009: All rules satisfied — validate() returns the data unchanged."""
        data = self._build_validate_data(base_room)
        serializer = RoomBookingDetailCreateSerializer()
        result = serializer.validate(data)
        assert result == data  # all fields returned intact

    def test_check_in_not_before_check_out_raises(self, db, base_room):
        """TC_RS_010: check_in >= check_out must raise ValidationError."""
        from rest_framework.exceptions import ValidationError
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in - timedelta(days=2)  # check_out before check_in
        data = self._build_validate_data(base_room, check_in=check_in, check_out=check_out)
        serializer = RoomBookingDetailCreateSerializer()
        with pytest.raises(ValidationError, match="Check-out must be after check-in"):
            serializer.validate(data)

    def test_check_in_in_past_raises(self, db, base_room):
        """TC_RS_011: check_in in the past must raise ValidationError."""
        from rest_framework.exceptions import ValidationError
        past_date = timezone.now() - timedelta(days=1)
        data = self._build_validate_data(
            base_room,
            check_in=past_date,
            check_out=past_date + timedelta(days=2),
        )
        serializer = RoomBookingDetailCreateSerializer()
        with pytest.raises(ValidationError, match="Check-in cannot be in the past"):
            serializer.validate(data)

    def test_guests_exceed_capacity_raises(self, db, base_room):
        """TC_RS_012: num_guests > room.capacity (adults+children) must raise ValidationError."""
        from rest_framework.exceptions import ValidationError
        data = self._build_validate_data(
            base_room,
            extra={"num_guests": 10},  # capacity is adults(2)+children(1)=3
        )
        serializer = RoomBookingDetailCreateSerializer()
        with pytest.raises(ValidationError, match="exceeds room capacity"):
            serializer.validate(data)

    def test_room_count_exceeds_available_raises(self, db, base_room):
        """TC_RS_013: room_count > room.available_rooms must raise ValidationError."""
        from rest_framework.exceptions import ValidationError
        data = self._build_validate_data(
            base_room,
            extra={"room_count": 99},  # far more than available_rooms=5
        )
        serializer = RoomBookingDetailCreateSerializer()
        with pytest.raises(ValidationError, match="rooms available"):
            serializer.validate(data)

    def test_overlapping_fully_booked_raises(self, db, base_hotel):
        """TC_RS_014: Overlapping bookings that fully book the room raise ValidationError."""
        from rest_framework.exceptions import ValidationError

        # Room with only 1 available slot
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="Tight",
            adults_capacity=2,
            children_capacity=0,
            total_rooms=1,
            available_rooms=1,
            end_date=date.today() + timedelta(days=365),
        )

        # Create an existing booking occupying the same dates via bulk_create
        # (bulk_create skips save() so available_rooms stays intact for filter logic)
        existing_booking = Booking.objects.create(service_type=ServiceType.HOTEL)
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=4)
        RoomBookingDetail.objects.bulk_create([
            RoomBookingDetail(
                booking=existing_booking,
                room=room,
                check_in=check_in,
                check_out=check_out,
                num_guests=1,
                room_count=1,
                total_price=500_000.0,
                final_price=500_000.0,
            )
        ])

        # New booking overlaps the same window
        data = self._build_validate_data(
            room,
            check_in=check_in + timedelta(days=1),
            check_out=check_out - timedelta(days=1),
            extra={"num_guests": 1, "room_count": 1},
        )
        serializer = RoomBookingDetailCreateSerializer()
        with pytest.raises(ValidationError, match="Room not available for selected dates"):
            serializer.validate(data)

    def test_overlapping_but_rooms_still_available_passes(self, db, base_hotel):
        """TC_RS_015: Overlap exists but total booked < total_rooms — validation passes."""
        # Room with 3 total rooms; only 1 is booked for the overlap window
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="Wide",
            adults_capacity=2,
            children_capacity=0,
            total_rooms=3,
            available_rooms=3,
            end_date=date.today() + timedelta(days=365),
        )
        existing_booking = Booking.objects.create(service_type=ServiceType.HOTEL)
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=4)
        RoomBookingDetail.objects.bulk_create([
            RoomBookingDetail(
                booking=existing_booking,
                room=room,
                check_in=check_in,
                check_out=check_out,
                num_guests=1,
                room_count=1,
                total_price=500_000.0,
                final_price=500_000.0,
            )
        ])

        # New booking: 1 more room in same window → 1+1=2 ≤ 3 total → should pass
        data = self._build_validate_data(
            room,
            check_in=check_in + timedelta(days=1),
            check_out=check_out - timedelta(days=1),
            extra={"num_guests": 1, "room_count": 1},
        )
        serializer = RoomBookingDetailCreateSerializer()
        result = serializer.validate(data)
        assert result["room"] == room  # validation passed

    def test_cancelled_booking_excluded_from_overlap(self, db, base_hotel):
        """TC_RS_016: Cancelled bookings are not counted in the overlap check."""
        # Room with only 1 slot
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="CancelRoom",
            adults_capacity=2,
            children_capacity=0,
            total_rooms=1,
            available_rooms=1,
            end_date=date.today() + timedelta(days=365),
        )
        # A CANCELLED booking for the same period — should be ignored
        cancelled_booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            status=BookingStatus.CANCELLED,
        )
        check_in = timezone.now() + timedelta(days=5)
        check_out = check_in + timedelta(days=4)
        RoomBookingDetail.objects.bulk_create([
            RoomBookingDetail(
                booking=cancelled_booking,
                room=room,
                check_in=check_in,
                check_out=check_out,
                num_guests=1,
                room_count=1,
                total_price=500_000.0,
                final_price=500_000.0,
            )
        ])

        # New booking for the same window — should pass because cancelled is excluded
        data = self._build_validate_data(
            room,
            check_in=check_in + timedelta(days=1),
            check_out=check_out - timedelta(days=1),
            extra={"num_guests": 1, "room_count": 1},
        )
        serializer = RoomBookingDetailCreateSerializer()
        result = serializer.validate(data)
        assert result["room"] == room  # validation passed

    def test_same_day_boundary_adjacent_bookings_not_overlap(self, db, base_hotel):
        """TC_RS_021: check_out of A == check_in of B is not an overlap (strict < / > query)."""
        room = Room.objects.create(
            hotel=base_hotel,
            room_type="BoundaryRoom",
            adults_capacity=2,
            children_capacity=0,
            total_rooms=1,
            available_rooms=1,
            end_date=date.today() + timedelta(days=365),
        )
        existing_booking = Booking.objects.create(service_type=ServiceType.HOTEL)
        first_check_in = timezone.now() + timedelta(days=5)
        first_check_out = first_check_in + timedelta(days=2)  # ends on day 7

        RoomBookingDetail.objects.bulk_create([
            RoomBookingDetail(
                booking=existing_booking,
                room=room,
                check_in=first_check_in,
                check_out=first_check_out,
                num_guests=1,
                room_count=1,
                total_price=500_000.0,
                final_price=500_000.0,
            )
        ])

        # New booking starts exactly when the old one ends — should NOT be an overlap
        data = self._build_validate_data(
            room,
            check_in=first_check_out,              # starts exactly at prior check_out
            check_out=first_check_out + timedelta(days=2),
            extra={"num_guests": 1, "room_count": 1},
        )
        serializer = RoomBookingDetailCreateSerializer()
        result = serializer.validate(data)
        assert result["room"] == room  # adjacent bookings are allowed

    def test_check_out_beyond_room_end_date_should_raise(self, db, base_hotel):
        """
        TC_RS_022: [BUG] check_out beyond room.end_date should raise ValidationError.
        Current implementation does NOT validate this constraint — test is expected to FAIL.
        """
        from rest_framework.exceptions import ValidationError

        room = Room.objects.create(
            hotel=base_hotel,
            room_type="ShortAvail",
            adults_capacity=2,
            children_capacity=0,
            total_rooms=3,
            available_rooms=3,
            end_date=date(2026, 12, 31),  # room availability ends 2026-12-31
        )
        # Booking check_out goes past room.end_date
        check_in = timezone.now() + timedelta(days=3)
        check_out_beyond = timezone.make_aware(
            timezone.datetime(2027, 2, 1, 12, 0, 0)
        )
        data = self._build_validate_data(
            room,
            check_in=check_in,
            check_out=check_out_beyond,
            extra={"num_guests": 1, "room_count": 1},
        )
        serializer = RoomBookingDetailCreateSerializer()
        # BUG: code does not validate check_out <= room.end_date → ValidationError is NOT raised
        with pytest.raises(ValidationError):
            serializer.validate(data)

    def test_invalid_room_data_should_raise(self, db, base_hotel):
        """
        TC_RS_023: [BUG] Room with negative price or capacity=0 should raise ValidationError.
        Current implementation has no MinValueValidator on these fields — test is expected to FAIL.
        """
        from rest_framework.exceptions import ValidationError

        # Room with negative price_per_night (invalid data)
        invalid_room = Room.objects.create(
            hotel=base_hotel,
            room_type="BadRoom",
            price_per_night=-500_000.0,   # negative price — should be rejected
            adults_capacity=0,            # zero capacity — should be rejected
            total_rooms=1,
            available_rooms=1,
            end_date=date.today() + timedelta(days=365),
        )
        data = self._build_validate_data(
            invalid_room,
            extra={"num_guests": 0, "room_count": 1},
        )
        serializer = RoomBookingDetailCreateSerializer()
        # BUG: no MinValueValidator enforced → ValidationError is NOT raised
        with pytest.raises(ValidationError):
            serializer.validate(data)

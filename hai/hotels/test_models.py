"""
Unit Tests — hotels/models.py
Module  : Hotel Management
Tester  : Hai Nguyen
Date    : 12/4/2026

Test Cases covered:
    TC_HM_001  Hotel.__str__() — normal name
    TC_HM_002  Hotel.__str__() — empty name
    TC_HM_003  Hotel.update_min_price() — 3 available rooms
    TC_HM_004  Hotel.update_min_price() — mix available/unavailable rooms
    TC_HM_005  Hotel.update_min_price() — no rooms
    TC_HM_006  Hotel.update_min_price() — single room
    TC_HM_007  Hotel.update_min_price() — cascade when room becomes unavailable
    TC_HM_008  Hotel.sentiment_score — mixed reviews
    TC_HM_009  Hotel.sentiment_score — all zeros
    TC_HM_010  Hotel.sentiment_score — only negative
    TC_HM_011  Hotel.sentiment_score — only positive
    TC_HM_012  Hotel.click_score    — many clicks
    TC_HM_013  Hotel.click_score    — no clicks
    TC_HM_014  Hotel.click_score    — one click
    TC_HM_015  Hotel.calc_total_weighted_score — normal values
    TC_HM_016  Hotel.calc_total_weighted_score — all zeros
    TC_HM_017  Hotel.update_total_weighted_score() — persists to DB
    TC_HM_018  Hotel.save() — auto-calculates score on create
    TC_HM_019  Hotel.save() — fallback to 0.0 on exception
    TC_HM_020  Hotel.save() — recalculates on avg_star change
    TC_HM_021  HotelImage.__str__() — normal image

Run with:
    pytest hotels/tests/test_models.py -v --cov=hotels --cov-branch
"""

import math
import pytest
from unittest.mock import patch, PropertyMock
from hotels.models import Hotel, HotelImage
from countries.models import Country
from cities.models import City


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
    return City.objects.create(name="Ho Chi Minh City", country=sample_country)


@pytest.fixture
def base_hotel(db, sample_city):
    """
    Create a minimal Hotel with deterministic stat values for score tests.
    avg_star=4.5, total_click=99, total_positive=10, total_negative=2,
    total_neutral=3 → used in TC_HM_014.
    """
    return Hotel.objects.create(
        name="Vinpearl Resort",
        city=sample_city,
        avg_star=4.5,
        total_click=99,
        total_positive=10,
        total_negative=2,
        total_neutral=3,
    )


# =============================================================================
# Section 1 — Hotel.__str__()
# =============================================================================

class TestHotelStr:
    """Tests for Hotel.__str__() — TC_HM_001, TC_HM_002."""

    # TC_HM_001 | Normal | Not Run
    def test_str_returns_hotel_name(self, base_hotel):
        """
        TC_HM_001: Hotel.__str__() with a normal name should return the hotel name.
        Input  : Hotel(name="Vinpearl Resort")
        Expect : "Vinpearl Resort"
        """
        assert str(base_hotel) == "Vinpearl Resort"

    # TC_HM_002 | Normal | Not Run  (edge case)
    def test_str_returns_empty_string_for_empty_name(self, db, sample_city):
        """
        TC_HM_002: Hotel.__str__() with an empty name should return an empty string.
        Input  : Hotel(name="")
        Expect : ""
        Note   : Edge case — validates __str__ does not add extra characters.
        """
        hotel_with_empty_name = Hotel(name="", city=sample_city)
        assert str(hotel_with_empty_name) == ""


# =============================================================================
# Section 2 — Hotel.update_min_price()
# =============================================================================

@pytest.mark.django_db
class TestUpdateMinPrice:
    """Tests for Hotel.update_min_price() — TC_HM_003 to TC_HM_006."""

    # TC_HM_003 | CheckDB | Not Run
    def test_avg_of_three_available_rooms(self, db, sample_city):
        """
        TC_HM_003: update_min_price() should calculate the average price_per_night
        of all available rooms (avg of 500000, 700000, 900000 → 700000).
        CheckDB: verifies Hotel.min_price is correctly stored in the database.
        """
        from rooms.models import Room
        hotel = Hotel.objects.create(name="Test Hotel", city=sample_city)

        # Create 3 available rooms (available_rooms > 0 → Room.save() sets available=True)
        Room.objects.create(hotel=hotel, room_type="Standard", price_per_night=500_000, available_rooms=5, total_rooms=5)
        Room.objects.create(hotel=hotel, room_type="Deluxe",   price_per_night=700_000, available_rooms=5, total_rooms=5)
        Room.objects.create(hotel=hotel, room_type="Suite",    price_per_night=900_000, available_rooms=5, total_rooms=5)

        hotel.update_min_price()

        # Reload from DB to verify persistence
        hotel.refresh_from_db()
        assert hotel.min_price == pytest.approx(700_000.0)

    # TC_HM_004 | CheckDB | Not Run
    def test_skips_unavailable_rooms(self, db, sample_city):
        """
        TC_HM_004: update_min_price() must exclude rooms with available=False.
        Input  : Room(500000, available=True), Room(900000, available=False)
        Expect : Hotel.min_price = 500000 (only the available room counts)
        CheckDB: verifies correct value is persisted.
        """
        from rooms.models import Room
        hotel = Hotel.objects.create(name="Mixed Room Hotel", city=sample_city)

        Room.objects.create(
            hotel=hotel,
            room_type="Standard",
            price_per_night=500_000,
            available_rooms=5,
            total_rooms=5,
        )
        # To force available=False, set available_rooms=0.
        # Room.save() derives the `available` flag from available_rooms (not from the passed value),
        # so passing available=False alone is ignored when available_rooms > 0.
        Room.objects.create(
            hotel=hotel,
            room_type="VIP",
            price_per_night=900_000,
            available_rooms=0,   # → Room.save() sets available=False
            total_rooms=5,
        )

        hotel.update_min_price()
        hotel.refresh_from_db()

        assert hotel.min_price == pytest.approx(500_000.0)

    # TC_HM_005 | CheckDB | Not Run
    def test_returns_zero_when_no_rooms(self, db, sample_city):
        """
        TC_HM_005: update_min_price() should set min_price = 0 when the hotel has no rooms.
        The aggregate returns None; the code converts None → 0 via (avg or 0).
        CheckDB: verifies 0 is stored in the database.
        """
        hotel = Hotel.objects.create(name="Empty Hotel", city=sample_city)
        hotel.update_min_price()
        hotel.refresh_from_db()

        assert hotel.min_price == 0.0

    # TC_HM_006 | CheckDB | Not Run
    def test_single_available_room_returns_its_price(self, db, sample_city):
        """
        TC_HM_006: update_min_price() with a single available room should return
        exactly that room's price_per_night.
        CheckDB: verifies the value is correctly persisted.
        """
        from rooms.models import Room
        hotel = Hotel.objects.create(name="Single Room Hotel", city=sample_city)
        Room.objects.create(hotel=hotel, room_type="Standard", price_per_night=800_000, available_rooms=3, total_rooms=3)

        hotel.update_min_price()
        hotel.refresh_from_db()

        assert hotel.min_price == pytest.approx(800_000.0)


# =============================================================================
# Section 3 — Hotel.sentiment_score (property)
# =============================================================================

class TestSentimentScore:
    """Tests for Hotel.sentiment_score — TC_HM_008 to TC_HM_011."""

    def _make_hotel(self, positive, negative, neutral):
        """Helper: build an unsaved Hotel with given review counts."""
        return Hotel(
            name="Score Hotel",
            total_positive=positive,
            total_negative=negative,
            total_neutral=neutral,
        )

    # TC_HM_008 | Normal | Not Run
    def test_mixed_reviews_formula(self):
        """
        TC_HM_008: sentiment_score = (positive - negative) / (total + 1)
        Input  : positive=10, negative=2, neutral=3  → total=15
        Expect : (10-2) / (15+1) = 8/16 = 0.5
        """
        hotel = self._make_hotel(positive=10, negative=2, neutral=3)
        expected = (10 - 2) / (15 + 1)
        assert hotel.sentiment_score == pytest.approx(expected)

    # TC_HM_009 | Normal | Not Run
    def test_all_zeros_avoids_division_by_zero(self):
        """
        TC_HM_009: With all counts at 0, the formula must not raise ZeroDivisionError.
        Expect : (0-0) / (0+1) = 0.0
        """
        hotel = self._make_hotel(positive=0, negative=0, neutral=0)
        assert hotel.sentiment_score == pytest.approx(0.0)

    # TC_HM_010 | Normal | Not Run
    def test_only_negative_reviews_returns_negative_score(self):
        """
        TC_HM_010: When only negative reviews exist, sentiment_score should be negative.
        Input  : positive=0, negative=5, neutral=0  → total=5
        Expect : (0-5) / (5+1) ≈ -0.8333
        """
        hotel = self._make_hotel(positive=0, negative=5, neutral=0)
        expected = (0 - 5) / (5 + 1)
        assert hotel.sentiment_score == pytest.approx(expected)

    # TC_HM_011 | Normal | Not Run
    def test_only_positive_reviews_returns_high_score(self):
        """
        TC_HM_011: When only positive reviews exist, sentiment_score should be close to 1.
        Input  : positive=8, negative=0, neutral=0  → total=8
        Expect : (8-0) / (8+1) ≈ 0.8889
        """
        hotel = self._make_hotel(positive=8, negative=0, neutral=0)
        expected = 8 / (8 + 1)
        assert hotel.sentiment_score == pytest.approx(expected)


# =============================================================================
# Section 4 — Hotel.click_score (property)
# =============================================================================

class TestClickScore:
    """Tests for Hotel.click_score — TC_HM_012 to TC_HM_014."""

    # TC_HM_012 | Normal | Not Run
    def test_many_clicks_returns_log_value(self):
        """
        TC_HM_012: click_score = math.log(1 + total_click)
        Input  : total_click=99
        Expect : math.log(100) ≈ 4.6052
        """
        hotel = Hotel(name="Popular Hotel", total_click=99)
        assert hotel.click_score == pytest.approx(math.log(100))

    # TC_HM_013 | Normal | Not Run
    def test_zero_clicks_returns_zero(self):
        """
        TC_HM_013: With no clicks, click_score should be math.log(1) = 0.0
        Input  : total_click=0
        Expect : 0.0
        """
        hotel = Hotel(name="New Hotel", total_click=0)
        assert hotel.click_score == pytest.approx(0.0)

    # TC_HM_014 | Normal | Not Run
    def test_one_click_returns_log_two(self):
        """
        TC_HM_014: With 1 click, click_score = math.log(2) ≈ 0.6931
        Input  : total_click=1
        Expect : math.log(2) ≈ 0.6931
        """
        hotel = Hotel(name="New Hotel", total_click=1)
        assert hotel.click_score == pytest.approx(math.log(2))


# =============================================================================
# Section 5 — Hotel.calc_total_weighted_score (property)
# =============================================================================

class TestCalcTotalWeightedScore:
    """Tests for Hotel.calc_total_weighted_score — TC_HM_015, TC_HM_016."""

    # TC_HM_015 | Normal | Not Run
    def test_formula_with_normal_values(self):
        """
        TC_HM_015: calc_total_weighted_score = 0.6*avg_star + 0.3*click_score + 0.1*sentiment_score
        Input  : avg_star=4.5, total_click=99, positive=10, negative=2, neutral=3
        Expect : 0.6×4.5 + 0.3×log(100) + 0.1×0.5
               = 2.7 + 0.3×4.6052 + 0.05
               ≈ 4.132
        """
        hotel = Hotel(
            name="Scored Hotel",
            avg_star=4.5,
            total_click=99,
            total_positive=10,
            total_negative=2,
            total_neutral=3,
        )
        w1, w2, w3 = 0.6, 0.3, 0.1
        expected = (
            w1 * hotel.avg_star
            + w2 * hotel.click_score
            + w3 * hotel.sentiment_score
        )
        assert hotel.calc_total_weighted_score == pytest.approx(expected)

    # TC_HM_016 | Normal | Not Run
    def test_all_zeros_returns_zero(self):
        """
        TC_HM_016: When avg_star=0, total_click=0, and all review counts=0,
        calc_total_weighted_score should return exactly 0.0.
        This validates the formula handles the new-hotel base case.
        """
        hotel = Hotel(
            name="Brand New Hotel",
            avg_star=0.0,
            total_click=0,
            total_positive=0,
            total_negative=0,
            total_neutral=0,
        )
        assert hotel.calc_total_weighted_score == pytest.approx(0.0)


# =============================================================================
# Section 6 — Hotel.update_total_weighted_score()
# =============================================================================

@pytest.mark.django_db(transaction=True)
class TestUpdateTotalWeightedScore:
    """Tests for Hotel.update_total_weighted_score() — TC_HM_017."""

    # TC_HM_017 | CheckDB + Rollback | Not Run
    def test_persists_score_to_database(self, db, sample_city):
        """
        TC_HM_017: update_total_weighted_score() should calculate the weighted score
        and save it to the DB using save(update_fields=['total_weighted_score']).

        CheckDB + Rollback: creates a Hotel, calls the method, reloads from DB,
        and verifies the stored value matches the calculated value.
        """
        hotel = Hotel.objects.create(
            name="Scored Hotel DB",
            city=sample_city,
            avg_star=4.0,
            total_click=50,
            total_positive=8,
            total_negative=1,
            total_neutral=2,
        )

        # Capture the expected value before calling the method
        expected_score = hotel.calc_total_weighted_score

        hotel.update_total_weighted_score()

        # Reload from DB to confirm the value was persisted
        hotel.refresh_from_db()
        assert hotel.total_weighted_score == pytest.approx(expected_score)


# =============================================================================
# Section 7 — Hotel.save()
# =============================================================================

@pytest.mark.django_db(transaction=True)
class TestHotelSave:
    """Tests for Hotel.save() auto-score logic — TC_HM_018, TC_HM_019, TC_HM_020."""

    # TC_HM_018 | CheckDB + Rollback | Not Run
    def test_save_auto_calculates_total_weighted_score(self, db, sample_city):
        """
        TC_HM_018: When a new Hotel is saved, save() should automatically compute
        total_weighted_score from calc_total_weighted_score and persist it.

        CheckDB + Rollback: creates Hotel, verifies total_weighted_score != 0
        and matches the formula. DB is rolled back by pytest-django after the test.
        """
        hotel = Hotel.objects.create(
            name="Auto Score Hotel",
            city=sample_city,
            avg_star=4.5,
            total_click=10,
            total_positive=5,
            total_negative=0,
            total_neutral=2,
        )
        hotel.refresh_from_db()

        expected_score = (
            0.6 * hotel.avg_star
            + 0.3 * hotel.click_score
            + 0.1 * hotel.sentiment_score
        )
        assert hotel.total_weighted_score == pytest.approx(expected_score)

    # TC_HM_019 | Exception | Not Run
    def test_save_falls_back_to_zero_on_exception(self, db, sample_city):
        """
        TC_HM_019: If calc_total_weighted_score raises an exception during save(),
        the try/except block should catch it and set total_weighted_score = 0.0
        instead of propagating the error.

        We mock the calc_total_weighted_score property to raise a RuntimeError,
        simulating unexpected data corruption or missing dependency.
        """
        hotel = Hotel(
            name="Exception Hotel",
            city=sample_city,
            avg_star=4.0,
            total_click=5,
        )

        # Force calc_total_weighted_score to raise an exception during save()
        with patch.object(
            type(hotel),
            "calc_total_weighted_score",
            new_callable=PropertyMock,
            side_effect=RuntimeError("Simulated error"),
        ):
            hotel.save()

        assert hotel.total_weighted_score == pytest.approx(0.0)

    # TC_HM_020 | CheckDB + Rollback | Not Run
    def test_save_recalculates_score_when_avg_star_changes(self, db, sample_city):
        """
        TC_HM_020: Changing avg_star and calling save() should increase
        total_weighted_score because avg_star has the highest weight (0.6).

        CheckDB + Rollback: creates Hotel with avg_star=3.0, stores initial score,
        updates avg_star to 5.0, calls save(), then verifies total_weighted_score
        is higher than the initial value.
        """
        hotel = Hotel.objects.create(
            name="Score Change Hotel",
            city=sample_city,
            avg_star=3.0,
            total_click=10,
            total_positive=5,
            total_negative=1,
            total_neutral=2,
        )
        hotel.refresh_from_db()
        initial_score = hotel.total_weighted_score

        # Update avg_star to maximum value and re-save
        hotel.avg_star = 5.0
        hotel.save()
        hotel.refresh_from_db()

        assert hotel.total_weighted_score > initial_score


# =============================================================================
# Section 8 — HotelImage.__str__()
# =============================================================================

class TestHotelImageStr:
    """Tests for HotelImage.__str__() — TC_HM_021."""

    # TC_HM_021 | Normal | Not Run
    def test_str_returns_image_for_hotel_name(self, base_hotel):
        """
        TC_HM_021: HotelImage.__str__() should return "Image for {hotel.name}".
        Input  : HotelImage linked to Hotel(name="Vinpearl Resort")
        Expect : "Image for Vinpearl Resort"
        """
        hotel_image = HotelImage(hotel=base_hotel, image="/media/vinpearl.jpg")
        assert str(hotel_image) == "Image for Vinpearl Resort"


# =============================================================================
# Section 9 — Hotel.update_min_price() cascade  TC_HM_007
# =============================================================================

@pytest.mark.django_db
class TestUpdateMinPriceCascade:
    """Tests for Hotel.update_min_price() cascade — TC_HM_007."""

    # TC_HM_007 | CheckDB + Rollback | Not Run
    def test_min_price_recalculates_when_room_becomes_unavailable(self, db, sample_city):
        """
        TC_HM_007: When a Room's available flag changes to False and Room.save() is called,
        the cascade should trigger Hotel.update_min_price() automatically.

        Scenario:
            - Hotel has 2 rooms: 500000 (available) and 900000 (available)
            - We set the 900000 room to available=False then call save()
            - Expect Hotel.min_price = 500000 (the unavailable room is excluded)

        CheckDB + Rollback: DB is changed and then rolled back by pytest-django.
        Note: relies on Room.save() → Hotel.update_min_price() cascade in rooms/models.py
        """
        from rooms.models import Room
        hotel = Hotel.objects.create(name="Cascade Hotel", city=sample_city)

        cheaper_room = Room.objects.create(
            hotel=hotel,
            room_type="Standard",
            price_per_night=500_000,
            available_rooms=5,
            total_rooms=5,
        )
        expensive_room = Room.objects.create(
            hotel=hotel,
            room_type="Suite",
            price_per_night=900_000,
            available_rooms=5,
            total_rooms=5,
        )

        # Verify both rooms are currently available
        hotel.refresh_from_db()
        assert cheaper_room.available is True
        assert expensive_room.available is True

        # Set expensive room as unavailable and trigger the cascade via save()
        expensive_room.available_rooms = 0
        expensive_room.save()  # → triggers Room.save() → Hotel.update_min_price()

        hotel.refresh_from_db()
        assert hotel.min_price == pytest.approx(500_000.0)

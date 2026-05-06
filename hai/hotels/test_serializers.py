"""
Unit Tests — hotels/serializers.py
Module  : Hotel Management
Tester  : Hai Nguyen
Date    : 12/4/2026

Test Cases covered:
    TC_HS_001  HotelSimpleSerializer.get_thumbnail() — hotel has images
    TC_HS_002  HotelSimpleSerializer.get_thumbnail() — hotel has no images
    TC_HS_003  HotelSerializer.get_owner()           — hotel has owner
    TC_HS_004  HotelSerializer.get_owner()           — hotel has no owner

Note:
    TC_HS_005–012 were intentionally removed: HotelImageSerializer,
    HotelCreateSerializer, and HotelSearchSerializer contain no custom
    application logic — only DRF field declarations. Testing them would
    only verify DRF framework behavior, not this application's logic.

Run with:
    pytest hotels/tests/test_serializers.py -v --cov=hotels --cov-branch
"""

import pytest
from hotels.models import Hotel, HotelImage
from hotels.serializers import HotelSimpleSerializer, HotelSerializer
from accounts.models import CustomUser
from countries.models import Country
from cities.models import City


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def sample_country(db):
    """Create a Country required by City."""
    return Country.objects.create(name="Vietnam")


@pytest.fixture
def sample_city(db, sample_country):
    """Create a City required by Hotel."""
    return City.objects.create(name="Da Nang", country=sample_country)


@pytest.fixture
def hotel_owner(db):
    """Create a CustomUser acting as hotel owner."""
    return CustomUser.objects.create_user(
        username="admin1",
        password="securepassword123",
        email="admin1@example.com",
    )


@pytest.fixture
def hotel_without_owner(db, sample_city):
    """Create a Hotel with no owner and no images."""
    return Hotel.objects.create(
        name="Orphan Hotel",
        city=sample_city,
        owner=None,
    )


@pytest.fixture
def hotel_with_owner(db, sample_city, hotel_owner):
    """Create a Hotel that has an owner."""
    return Hotel.objects.create(
        name="Owned Hotel",
        city=sample_city,
        owner=hotel_owner,
    )


# =============================================================================
# Section 1 — HotelSimpleSerializer.get_thumbnail()
# =============================================================================

@pytest.mark.django_db
class TestHotelSimpleSerializerGetThumbnail:
    """Tests for get_thumbnail() — TC_HS_001, TC_HS_002."""

    # TC_HS_001 | Normal | Not Run
    def test_get_thumbnail_returns_first_image_when_images_exist(
        self, hotel_without_owner
    ):
        """
        TC_HS_001: get_thumbnail() should return the image path of the FIRST
        HotelImage when the hotel has images.

        Setup  : Hotel with 3 HotelImages; first image path = "/media/hotel1.jpg"
        Expect : "/media/hotel1.jpg"
        """
        first_image_path  = "/media/hotel1.jpg"
        second_image_path = "/media/hotel2.jpg"
        third_image_path  = "/media/hotel3.jpg"

        # Insert images in order (smallest pk = first)
        HotelImage.objects.create(hotel=hotel_without_owner, image=first_image_path)
        HotelImage.objects.create(hotel=hotel_without_owner, image=second_image_path)
        HotelImage.objects.create(hotel=hotel_without_owner, image=third_image_path)

        serializer = HotelSimpleSerializer(hotel_without_owner)
        thumbnail = serializer.data["thumbnail"]

        assert thumbnail == first_image_path

    # TC_HS_002 | Normal | Not Run  (edge case)
    def test_get_thumbnail_returns_none_when_no_images(self, hotel_without_owner):
        """
        TC_HS_002: get_thumbnail() should return None when the hotel has no images.
        This verifies the `if obj.images.exists()` branch returns None correctly.

        Setup  : Hotel with zero HotelImage records.
        Expect : None
        """
        # Confirm there are no images for this hotel
        assert hotel_without_owner.images.count() == 0

        serializer = HotelSimpleSerializer(hotel_without_owner)
        thumbnail = serializer.data["thumbnail"]

        assert thumbnail is None


# =============================================================================
# Section 2 — HotelSerializer.get_owner()
# =============================================================================

@pytest.mark.django_db
class TestHotelSerializerGetOwner:
    """Tests for get_owner() — TC_HS_003, TC_HS_004."""

    # TC_HS_003 | Normal | Not Run
    def test_get_owner_returns_user_dict_when_owner_exists(self, hotel_with_owner, hotel_owner):
        """
        TC_HS_003: get_owner() should return a serialized dict of the owner's
        UserSerializer data when the hotel has an owner.

        Setup  : Hotel with owner=CustomUser(username="admin1")
        Expect : A dict containing at minimum a "username" key with value "admin1".
                 (The full UserSerializer structure is returned, but we validate
                  the key identifying field to keep the test decoupled from the
                  UserSerializer internal implementation.)
        """
        serializer = HotelSerializer(hotel_with_owner)
        owner_data = serializer.data.get("owner")

        # Owner data must be a non-null dictionary
        assert owner_data is not None
        assert isinstance(owner_data, dict)

        # Verify the correct user is returned
        assert owner_data.get("username") == "admin1"

    # TC_HS_004 | Normal | Not Run
    def test_get_owner_returns_none_when_owner_is_null(self, hotel_without_owner):
        """
        TC_HS_004: get_owner() should return None when the hotel has no owner.
        This verifies the `if obj.owner` guard in the serializer method.

        Setup  : Hotel with owner=None
        Expect : None
        """
        serializer = HotelSerializer(hotel_without_owner)
        owner_data = serializer.data.get("owner")

        assert owner_data is None

"""
reviews/conftest.py – Shared fixtures for all test files in reviews/
=====================================================================
Fixtures defined here are automatically available to every test file
inside the reviews/ directory (test_models.py, test_serializers.py,
test_views_additional.py, and test_views.py).

When a test file also defines a fixture with the same name, pytest uses
the local definition (closer scope wins), so no conflict occurs.
"""

import pytest
from unittest.mock import patch

from rest_framework.test import APIClient

from accounts.models import CustomUser
from activities.models import Activity, UserActivityInteraction
from bookings.constants.service_type import ServiceType
from cities.models import City
from countries.models import Country
from handbooks.models import Handbook, UserHandbookInteraction
from hotels.models import Hotel, UserHotelInteraction
from reviews.models import Review


# =============================================================================
# ── API CLIENT ────────────────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def api_client():
    """Return a bare (unauthenticated) DRF APIClient instance."""
    return APIClient()


# =============================================================================
# ── GEOGRAPHY ─────────────────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def country(db):
    """Minimal Country record required by City FK."""
    return Country.objects.create(
        name="Fixture Country",
        calling_code="+84",
    )


@pytest.fixture
def city(db, country):
    """Minimal City record required by Hotel / Activity / Handbook FKs."""
    return City.objects.create(
        name="Fixture City",
        country=country,
    )


# =============================================================================
# ── SERVICE RECORDS ───────────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def hotel(db, city):
    """
    Hotel with pre-populated stats.

    Initial state is non-zero so that tests can verify stats CHANGE rather
    than merely transition from zero.
        review_count=2, avg_star=4.0, total_positive=1, total_negative=0, total_neutral=1
    """
    return Hotel.objects.create(
        name="Fixture Hotel",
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
    """Activity record with minimal required fields."""
    return Activity.objects.create(
        name="Fixture Activity",
        city=city,
        total_time=3,
        avg_star=3.5,
        review_count=1,
    )


@pytest.fixture
def handbook(db, city):
    """Handbook record for handbook-type review tests."""
    return Handbook.objects.create(
        title="Fixture Handbook",
        city=city,
        category="cuisine",
    )


# =============================================================================
# ── USERS ─────────────────────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def owner_user(db):
    """User A – the original author of test reviews."""
    return CustomUser.objects.create_user(
        username="fixture_owner_user",
        password="SecureOwner123!",
        email="fixture_owner@test.com",
    )


@pytest.fixture
def other_user(db):
    """User B – a different user who does NOT own the test reviews."""
    return CustomUser.objects.create_user(
        username="fixture_other_user",
        password="SecureOther456!",
        email="fixture_other@test.com",
    )


# =============================================================================
# ── AUTHENTICATED CLIENTS ─────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def owner_client(api_client, owner_user):
    """APIClient pre-authenticated as owner_user."""
    api_client.force_authenticate(user=owner_user)
    return api_client


@pytest.fixture
def other_client(api_client, other_user):
    """APIClient pre-authenticated as other_user."""
    api_client.force_authenticate(user=other_user)
    return api_client


# =============================================================================
# ── REVIEW RECORDS ────────────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def existing_hotel_review(db, owner_user, hotel):
    """
    Pre-existing HOTEL review owned by owner_user.

    Inserted directly into DB (bypasses API) so that detail, update, and
    delete tests have a stable target object.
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
def existing_activity_review(db, owner_user, activity):
    """Pre-existing ACTIVITY review owned by owner_user."""
    return Review.objects.create(
        user=owner_user,
        service_type=ServiceType.ACTIVITY,
        service_ref_id=activity.id,
        rating=3,
        comment="Okay activity",
        sentiment="neutral",
        confidence=0.70,
    )


@pytest.fixture
def existing_handbook_review(db, owner_user, handbook):
    """Pre-existing HANDBOOK review owned by owner_user."""
    return Review.objects.create(
        user=owner_user,
        service_type=ServiceType.HANDBOOK,
        service_ref_id=handbook.id,
        rating=4,
        comment="Useful handbook",
        sentiment="positive",
        confidence=0.80,
    )


# =============================================================================
# ── SENTIMENT MOCKS ───────────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def mock_sentiment_positive():
    """Override autouse mock to return POS / 0.9500."""
    with patch("reviews.views._sentiment_analyzer") as m:
        m.return_value = [{"label": "POS", "score": 0.9500}]
        yield m


@pytest.fixture
def mock_sentiment_negative():
    """Override autouse mock to return NEG / 0.8800."""
    with patch("reviews.views._sentiment_analyzer") as m:
        m.return_value = [{"label": "NEG", "score": 0.8800}]
        yield m


@pytest.fixture
def mock_sentiment_neutral():
    """Override autouse mock to return NEU / 0.7500."""
    with patch("reviews.views._sentiment_analyzer") as m:
        m.return_value = [{"label": "NEU", "score": 0.7500}]
        yield m

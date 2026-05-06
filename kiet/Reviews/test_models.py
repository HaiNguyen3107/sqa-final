"""
test_models.py – Unit tests for reviews/models.py
==================================================
Project  : Agoda Clone – Hotel Booking System
Module   : Reviews – Model Layer
Reference: test/unit-test-reviews-module.md  (Section 1)

Test-case coverage
------------------
  __str__ method          : TC_RV_001 – TC_RV_008
  service_type_name prop  : TC_RV_009 – TC_RV_016
  get_service_instance()  : TC_RV_017 – TC_RV_025
  Model Fields / DB       : TC_RV_026 – TC_RV_034

Conventions
-----------
* Tests that do NOT touch the database do not need @pytest.mark.django_db;
  they create unsaved model instances in memory only.
* Tests that do touch the database are grouped in @pytest.mark.django_db
  classes.
* CheckDB – DB-state assertions are labelled with ``# CheckDB:`` comments.
* Rollback – pytest-django wraps every DB test in a transaction that is
  rolled back automatically after the test completes.
* Known defects are annotated with ``DEFECT:`` in the docstring.
"""

import pytest
from django.core.exceptions import ValidationError
from django.db.utils import IntegrityError

from accounts.models import CustomUser
from bookings.constants.service_type import ServiceType
from reviews.models import Review


# =============================================================================
# ── HELPER ────────────────────────────────────────────────────────────────────
# =============================================================================


def _make_unsaved_review(username: str, service_type, service_ref_id: int = 1) -> Review:
    """Return an unsaved Review backed by an unsaved CustomUser (no DB hit)."""
    user = CustomUser(username=username)
    return Review(user=user, service_type=service_type, service_ref_id=service_ref_id)


# =============================================================================
# ── TEST CLASS 1: Review.__str__ ─────────────────────────────────────────────
# =============================================================================


class TestReviewStrMethod:
    """
    Unit tests for Review.__str__
    TCs: TC_RV_001 – TC_RV_008

    No database access required – model instances are created in memory only.
    """

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-STR-01
    def test_tc_rv_001_str_hotel_service_type(self):
        """
        TC_RV_001 – service_type=HOTEL (1), service_ref_id=5

        Expected: "Review(john) - Hotel #5"
        """
        review = _make_unsaved_review("john", ServiceType.HOTEL, service_ref_id=5)
        assert str(review) == "Review(john) - Hotel #5"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-STR-02
    def test_tc_rv_002_str_activity_service_type(self):
        """
        TC_RV_002 – service_type=ACTIVITY (4), service_ref_id=10

        Expected: "Review(anna) - Activity #10"
        """
        review = _make_unsaved_review("anna", ServiceType.ACTIVITY, service_ref_id=10)
        assert str(review) == "Review(anna) - Activity #10"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-STR-03
    def test_tc_rv_003_str_handbook_service_type(self):
        """
        TC_RV_003 – service_type=HANDBOOK (5), service_ref_id=3

        Expected: "Review(bob) - Handbook #3"
        """
        review = _make_unsaved_review("bob", ServiceType.HANDBOOK, service_ref_id=3)
        assert str(review) == "Review(bob) - Handbook #3"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-STR-04
    def test_tc_rv_004_str_car_service_type(self):
        """
        TC_RV_004 – service_type=CAR (2), service_ref_id=7

        Expected: "Review(lisa) - Car #7"
        """
        review = _make_unsaved_review("lisa", ServiceType.CAR, service_ref_id=7)
        assert str(review) == "Review(lisa) - Car #7"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-STR-05
    def test_tc_rv_005_str_flight_service_type(self):
        """
        TC_RV_005 – service_type=FLIGHT (3), service_ref_id=1

        Expected: "Review(mike) - Flight #1"
        """
        review = _make_unsaved_review("mike", ServiceType.FLIGHT, service_ref_id=1)
        assert str(review) == "Review(mike) - Flight #1"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-STR-06
    def test_tc_rv_006_str_with_user_none(self):
        """
        TC_RV_006 – user=None, service_type=HOTEL, service_ref_id=1

        Expected: "Review(None) - Hotel #1"
        Django renders str(None) as "None" in the f-string.
        """
        review = Review(user=None, service_type=ServiceType.HOTEL, service_ref_id=1)
        assert str(review) == "Review(None) - Hotel #1"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-STR-07
    def test_tc_rv_007_str_with_service_type_none_raises_error(self):
        """
        TC_RV_007 – service_type=None → __str__ raises ValueError / TypeError.

        DEFECT: __str__ calls ServiceType(None) with no guard, which raises
        an exception because None is not a valid ServiceType value.
        """
        review = Review(
            user=CustomUser(username="test"),
            service_type=None,
            service_ref_id=1,
        )
        with pytest.raises((ValueError, TypeError)):
            str(review)

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-STR-08
    def test_tc_rv_008_str_with_invalid_service_type_raises_value_error(self):
        """
        TC_RV_008 – service_type=99 (outside IntegerChoices range)

        Expected: ValueError from ServiceType(99).
        Boundary value: outside valid range 1–5.
        """
        review = Review(
            user=CustomUser(username="test"),
            service_type=99,
            service_ref_id=1,
        )
        with pytest.raises(ValueError):
            str(review)


# =============================================================================
# ── TEST CLASS 2: service_type_name property ─────────────────────────────────
# =============================================================================


class TestServiceTypeNameProperty:
    """
    Unit tests for Review.service_type_name
    TCs: TC_RV_009 – TC_RV_016

    No database access required.
    """

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PROP-01
    def test_tc_rv_009_service_type_name_hotel(self):
        """TC_RV_009 – service_type=1 → 'Hotel'"""
        review = Review(service_type=ServiceType.HOTEL)
        assert review.service_type_name == "Hotel"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PROP-02
    def test_tc_rv_010_service_type_name_car(self):
        """TC_RV_010 – service_type=2 → 'Car'"""
        review = Review(service_type=ServiceType.CAR)
        assert review.service_type_name == "Car"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PROP-03
    def test_tc_rv_011_service_type_name_flight(self):
        """TC_RV_011 – service_type=3 → 'Flight'"""
        review = Review(service_type=ServiceType.FLIGHT)
        assert review.service_type_name == "Flight"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PROP-04
    def test_tc_rv_012_service_type_name_activity(self):
        """TC_RV_012 – service_type=4 → 'Activity'"""
        review = Review(service_type=ServiceType.ACTIVITY)
        assert review.service_type_name == "Activity"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PROP-05
    def test_tc_rv_013_service_type_name_handbook(self):
        """TC_RV_013 – service_type=5 → 'Handbook'"""
        review = Review(service_type=ServiceType.HANDBOOK)
        assert review.service_type_name == "Handbook"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PROP-06
    def test_tc_rv_014_service_type_name_with_none_raises_error(self):
        """
        TC_RV_014 – service_type=None raises ValueError / TypeError.

        DEFECT: service_type_name calls ServiceType(None) without a try/except,
        unlike the serializer's get_service_type_name which is safe.
        """
        review = Review(service_type=None)
        with pytest.raises((ValueError, TypeError)):
            _ = review.service_type_name

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PROP-07
    def test_tc_rv_015_service_type_name_boundary_zero_raises_value_error(self):
        """
        TC_RV_015 – service_type=0 (below valid minimum of 1) raises ValueError.

        Boundary: min - 1 (0 is not in ServiceType choices 1–5).
        """
        review = Review(service_type=0)
        with pytest.raises(ValueError):
            _ = review.service_type_name

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-PROP-08
    def test_tc_rv_016_service_type_name_boundary_six_raises_value_error(self):
        """
        TC_RV_016 – service_type=6 (above valid maximum of 5) raises ValueError.

        Boundary: max + 1.
        """
        review = Review(service_type=6)
        with pytest.raises(ValueError):
            _ = review.service_type_name


# =============================================================================
# ── TEST CLASS 3: get_service_instance() ─────────────────────────────────────
# =============================================================================


@pytest.mark.django_db
class TestGetServiceInstance:
    """
    Unit tests for Review.get_service_instance()
    TCs: TC_RV_017 – TC_RV_025

    DB access required: creates Hotel / Activity records.
    CheckDB: verifies the correct ORM object (or None) is returned.
    Rollback: pytest-django rolls back the transaction after each test.
    """

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SVC-01
    def test_tc_rv_017_hotel_exists_returns_hotel_instance(self, hotel):
        """
        TC_RV_017 – service_type=HOTEL, hotel exists in DB.

        CheckDB: get_service_instance() returns the matching Hotel instance.
        """
        review = Review(service_type=ServiceType.HOTEL, service_ref_id=hotel.id)
        result = review.get_service_instance()

        # CheckDB: correct instance returned
        assert result is not None
        assert result.id == hotel.id
        assert result.__class__.__name__ == "Hotel"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SVC-02
    def test_tc_rv_018_hotel_not_in_db_returns_none(self):
        """
        TC_RV_018 – service_type=HOTEL, service_ref_id=999_999 (does not exist).

        CheckDB: DB query returns empty queryset → get_service_instance() returns None.
        """
        review = Review(service_type=ServiceType.HOTEL, service_ref_id=999_999)
        result = review.get_service_instance()

        assert result is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SVC-03
    def test_tc_rv_019_activity_exists_returns_activity_instance(self, activity):
        """
        TC_RV_019 – service_type=ACTIVITY, activity exists in DB.

        CheckDB: get_service_instance() returns the matching Activity instance.
        """
        review = Review(service_type=ServiceType.ACTIVITY, service_ref_id=activity.id)
        result = review.get_service_instance()

        # CheckDB: correct instance returned
        assert result is not None
        assert result.id == activity.id
        assert result.__class__.__name__ == "Activity"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SVC-04
    def test_tc_rv_020_activity_not_in_db_returns_none(self):
        """
        TC_RV_020 – service_type=ACTIVITY, service_ref_id=999_999 (does not exist).

        CheckDB: DB query returns empty queryset → None.
        """
        review = Review(service_type=ServiceType.ACTIVITY, service_ref_id=999_999)
        result = review.get_service_instance()

        assert result is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SVC-05
    def test_tc_rv_021_car_type_returns_none(self):
        """
        TC_RV_021 – service_type=CAR is not handled in get_service_instance().

        Expected: None (falls through all elif to final return None).
        """
        review = Review(service_type=ServiceType.CAR, service_ref_id=1)
        assert review.get_service_instance() is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SVC-06
    def test_tc_rv_022_flight_type_returns_none(self):
        """
        TC_RV_022 – service_type=FLIGHT is not handled.

        Expected: None.
        """
        review = Review(service_type=ServiceType.FLIGHT, service_ref_id=1)
        assert review.get_service_instance() is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SVC-07
    def test_tc_rv_023_handbook_type_returns_none(self, handbook):
        """
        TC_RV_023 – service_type=HANDBOOK is not handled in get_service_instance().

        DEFECT: get_service_instance() has no HANDBOOK branch (returns None),
        but ReviewCreateView and ReviewUpdateView in views.py DO handle HANDBOOK.
        This inconsistency means the model method is less useful than the view logic.

        CheckDB: handbook exists in DB but method still returns None.
        """
        review = Review(service_type=ServiceType.HANDBOOK, service_ref_id=handbook.id)
        result = review.get_service_instance()

        # Method returns None (no HANDBOOK handler)
        assert result is None, (
            "DEFECT TC_RV_023: get_service_instance() should handle HANDBOOK "
            "type but returns None instead of the Handbook instance."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SVC-08
    def test_tc_rv_024_service_type_none_returns_none(self):
        """
        TC_RV_024 – service_type=None.

        All if/elif branches compare with ServiceType constants, so None
        does not match any and the final return None is reached.
        """
        review = Review(service_type=None, service_ref_id=1)
        assert review.get_service_instance() is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SVC-09
    def test_tc_rv_025_service_ref_id_none_returns_none(self):
        """
        TC_RV_025 – service_type=HOTEL, service_ref_id=None.

        CheckDB: Hotel.objects.filter(id=None).first() returns None.
        """
        review = Review(service_type=ServiceType.HOTEL, service_ref_id=None)
        result = review.get_service_instance()

        assert result is None


# =============================================================================
# ── TEST CLASS 4: Model Fields & DB Constraints ───────────────────────────────
# =============================================================================


@pytest.mark.django_db
class TestReviewModelFields:
    """
    Unit tests for Review model fields and database constraints.
    TCs: TC_RV_026 – TC_RV_034

    CheckDB: all tests verify the database state directly after operations.
    Rollback: pytest-django rolls back the transaction after each test.
    """

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-FIELD-01
    def test_tc_rv_026_create_review_with_all_valid_fields(self, owner_user, hotel):
        """
        TC_RV_026 – Create Review with all valid fields populated.

        CheckDB: record is saved, created_at is auto-generated (not None).
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=5,
            comment="Great hotel",
            sentiment="positive",
            confidence=0.95,
        )

        # CheckDB: retrieve and verify every field
        saved = Review.objects.get(pk=review.pk)
        assert saved.user_id == owner_user.id
        assert saved.service_type == ServiceType.HOTEL
        assert saved.service_ref_id == hotel.id
        assert saved.rating == 5
        assert saved.comment == "Great hotel"
        assert saved.sentiment == "positive"
        assert abs(saved.confidence - 0.95) < 1e-6
        assert saved.created_at is not None  # auto_now_add

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-FIELD-02
    def test_tc_rv_027_create_review_with_all_nullable_fields_as_none(self):
        """
        TC_RV_027 – Create Review with all nullable fields set to None.

        CheckDB: Review is saved; confidence defaults to 0.0 (FloatField default=0.0).
        """
        review = Review.objects.create(
            user=None,
            service_type=None,
            service_ref_id=None,
            rating=None,
            comment=None,
            sentiment=None,
        )

        # CheckDB
        saved = Review.objects.get(pk=review.pk)
        assert saved.user is None
        assert saved.service_type is None
        assert saved.rating is None
        assert saved.confidence == 0.0  # default value

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-FIELD-03
    def test_tc_rv_028_rating_zero_is_accepted_by_positivesmallintegerfield(
        self, owner_user
    ):
        """
        TC_RV_028 – rating=0 (lower boundary).

        Django's PositiveSmallIntegerField allows 0 at the DB level (range 0–32767).
        CheckDB: Review saved successfully with rating=0.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=1,
            rating=0,
        )

        # CheckDB
        saved = Review.objects.get(pk=review.pk)
        assert saved.rating == 0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-FIELD-04
    def test_tc_rv_029_rating_32767_is_upper_boundary_of_smallinteger(
        self, owner_user
    ):
        """
        TC_RV_029 – rating=32767 (upper boundary of SmallIntegerField).

        CheckDB: Review saved successfully with maximum value.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=1,
            rating=32767,
        )

        # CheckDB
        saved = Review.objects.get(pk=review.pk)
        assert saved.rating == 32767

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-FIELD-05
    def test_tc_rv_030_rating_negative_raises_integrity_error(self, owner_user):
        """
        TC_RV_030 – rating=-1 (negative value, boundary: min-1).

        Django 4.2 adds a database-level CHECK constraint for
        PositiveSmallIntegerField (>= 0).  With SQLite, this constraint IS
        enforced, so saving -1 raises IntegrityError.
        Alternatively, calling full_clean() raises ValidationError.

        CheckDB: record is NOT saved to DB.
        """
        with pytest.raises((IntegrityError, ValidationError)):
            Review.objects.create(
                user=owner_user,
                service_type=ServiceType.HOTEL,
                service_ref_id=1,
                rating=-1,
            )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-FIELD-06
    def test_tc_rv_031_confidence_default_is_zero(self, owner_user):
        """
        TC_RV_031 – confidence defaults to 0.0 when not provided.

        CheckDB: saved record has confidence == 0.0.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=1,
            rating=5,
        )

        # CheckDB
        saved = Review.objects.get(pk=review.pk)
        assert saved.confidence == 0.0

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-FIELD-07
    def test_tc_rv_032_cascade_delete_user_also_deletes_review(
        self, owner_user, hotel
    ):
        """
        TC_RV_032 – Deleting the user cascades to delete all their reviews.

        CheckDB: After owner_user.delete(), the review no longer exists.
        Rollback: Entire operation is rolled back after the test.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=4,
        )
        review_pk = review.pk

        # Act – delete the user
        owner_user.delete()

        # CheckDB – review should be deleted via CASCADE
        assert not Review.objects.filter(pk=review_pk).exists(), (
            "Review should be deleted when its owner is deleted (on_delete=CASCADE)."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-FIELD-08
    def test_tc_rv_033_sentiment_accepts_exactly_255_chars(self, owner_user):
        """
        TC_RV_033 – sentiment field with exactly 255 characters (max_length boundary).

        CheckDB: Review saved successfully; length is preserved.
        """
        max_length_sentiment = "p" * 255
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=1,
            sentiment=max_length_sentiment,
        )

        # CheckDB
        saved = Review.objects.get(pk=review.pk)
        assert len(saved.sentiment) == 255

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-FIELD-09
    def test_tc_rv_034_sentiment_exceeding_max_length_raises_validation_error(
        self, owner_user
    ):
        """
        TC_RV_034 – sentiment with 256 characters (max_length + 1).

        Django's full_clean() enforces max_length=255 at the Python level
        (raises ValidationError) for all DB backends.
        Note: SQLite does NOT enforce VARCHAR length at the raw DB level,
        so model.save() alone would NOT raise an error – you must call
        full_clean() first.

        CheckDB: ValidationError is raised by full_clean().
        """
        over_length_sentiment = "p" * 256
        review = Review(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=1,
            sentiment=over_length_sentiment,
        )

        with pytest.raises(ValidationError):
            review.full_clean()

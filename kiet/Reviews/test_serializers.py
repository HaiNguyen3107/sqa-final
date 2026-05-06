"""
test_serializers.py – Unit tests for reviews/serializers.py
============================================================
Project  : Agoda Clone – Hotel Booking System
Module   : Reviews – Serializer Layer
Reference: test/unit-test-reviews-module.md  (Section 2)

Test-case coverage
------------------
  get_service_type_name() : TC_RS_001 – TC_RS_005
  get_hotel_detail()      : TC_RS_006 – TC_RS_009
  get_activity_detail()   : TC_RS_010 – TC_RS_013
  get_handbook_detail()   : TC_RS_014 – TC_RS_016, TC_RS_027
  to_representation()     : TC_RS_017 – TC_RS_021
  Read-only fields        : TC_RS_022 – TC_RS_026

Conventions
-----------
* Tests that call serializer methods directly (without hitting the DB) do
  not need @pytest.mark.django_db.
* Tests that require real DB objects (hotel, activity, handbook) are grouped
  in @pytest.mark.django_db classes.
* CheckDB – DB-state or serialized-output assertions are labelled with
  ``# CheckDB:`` comments.
* Rollback – all DB tests are automatically rolled back by pytest-django.
"""

import pytest

from bookings.constants.service_type import ServiceType
from reviews.models import Review
from reviews.serializers import ReviewSerializer


# =============================================================================
# ── TEST CLASS 1: get_service_type_name() ────────────────────────────────────
# =============================================================================


class TestGetServiceTypeName:
    """
    Unit tests for ReviewSerializer.get_service_type_name()
    TCs: TC_RS_001 – TC_RS_005

    No database access required. The method only resolves a ServiceType label.
    Unlike the model's service_type_name property, this method has a
    try/except and therefore never raises for invalid inputs.
    """

    def _call(self, service_type):
        """Directly invoke the serializer's SerializerMethodField handler."""
        return ReviewSerializer().get_service_type_name(
            Review(service_type=service_type)
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-STYPE-01
    def test_tc_rs_001_hotel_returns_hotel_label(self):
        """TC_RS_001 – service_type=1 → 'Hotel'"""
        assert self._call(ServiceType.HOTEL) == "Hotel"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-STYPE-02
    def test_tc_rs_002_activity_returns_activity_label(self):
        """TC_RS_002 – service_type=4 → 'Activity'"""
        assert self._call(ServiceType.ACTIVITY) == "Activity"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-STYPE-03
    def test_tc_rs_003_handbook_returns_handbook_label(self):
        """TC_RS_003 – service_type=5 → 'Handbook'"""
        assert self._call(ServiceType.HANDBOOK) == "Handbook"

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-STYPE-04
    def test_tc_rs_004_service_type_none_returns_none_safely(self):
        """
        TC_RS_004 – service_type=None → returns None (safe, no exception).

        The serializer method wraps the call in try/except, unlike the model
        property which raises ValueError.
        """
        result = self._call(None)
        assert result is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-STYPE-05
    def test_tc_rs_005_invalid_service_type_returns_none(self):
        """
        TC_RS_005 – service_type=99 (not in choices) → returns None.

        The try/except swallows the ValueError from ServiceType(99).
        """
        result = self._call(99)
        assert result is None


# =============================================================================
# ── TEST CLASS 2: get_hotel_detail() ─────────────────────────────────────────
# =============================================================================


@pytest.mark.django_db
class TestGetHotelDetail:
    """
    Unit tests for ReviewSerializer.get_hotel_detail()
    TCs: TC_RS_006 – TC_RS_009

    DB access required for TC_RS_006 and TC_RS_007.
    CheckDB: verifies the returned data is derived from the actual DB record.
    """

    def _call(self, service_type, service_ref_id):
        """Call get_hotel_detail() directly on a serializer instance."""
        return ReviewSerializer().get_hotel_detail(
            Review(service_type=service_type, service_ref_id=service_ref_id)
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-HTL-01
    def test_tc_rs_006_hotel_exists_returns_hotel_data(self, hotel):
        """
        TC_RS_006 – service_type=HOTEL, hotel in DB.

        CheckDB: method returns a dict containing Hotel information.
        """
        result = self._call(ServiceType.HOTEL, hotel.id)

        # CheckDB: result is a non-empty dict with identifying field
        assert result is not None
        assert isinstance(result, dict)
        assert result.get("id") == hotel.id

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-HTL-02
    def test_tc_rs_007_hotel_not_in_db_returns_none(self):
        """
        TC_RS_007 – service_type=HOTEL, service_ref_id=999_999 (no such hotel).

        CheckDB: DB query returns empty → method returns None.
        """
        result = self._call(ServiceType.HOTEL, 999_999)
        assert result is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-HTL-03
    def test_tc_rs_008_non_hotel_service_type_returns_none(self):
        """
        TC_RS_008 – service_type=ACTIVITY (not HOTEL) → early return None.

        Guard: ``if obj.service_type != ServiceType.HOTEL`` triggers.
        """
        result = self._call(ServiceType.ACTIVITY, 1)
        assert result is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-HTL-04
    def test_tc_rs_009_service_ref_id_none_returns_none(self):
        """
        TC_RS_009 – service_type=HOTEL, service_ref_id=None.

        Guard: ``if not obj.service_ref_id`` triggers → returns None.
        """
        result = self._call(ServiceType.HOTEL, None)
        assert result is None


# =============================================================================
# ── TEST CLASS 3: get_activity_detail() ──────────────────────────────────────
# =============================================================================


@pytest.mark.django_db
class TestGetActivityDetail:
    """
    Unit tests for ReviewSerializer.get_activity_detail()
    TCs: TC_RS_010 – TC_RS_013

    DB access required for TC_RS_010 and TC_RS_011.
    """

    def _call(self, service_type, service_ref_id):
        return ReviewSerializer().get_activity_detail(
            Review(service_type=service_type, service_ref_id=service_ref_id)
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-ACT-01
    def test_tc_rs_010_activity_exists_returns_activity_data(self, activity):
        """
        TC_RS_010 – service_type=ACTIVITY, activity in DB.

        CheckDB: returns dict with Activity information.
        """
        result = self._call(ServiceType.ACTIVITY, activity.id)

        assert result is not None
        assert isinstance(result, dict)
        assert result.get("id") == activity.id

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-ACT-02
    def test_tc_rs_011_activity_not_in_db_returns_none(self):
        """
        TC_RS_011 – service_type=ACTIVITY, service_ref_id=999_999.

        CheckDB: no such Activity → returns None.
        """
        result = self._call(ServiceType.ACTIVITY, 999_999)
        assert result is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-ACT-03
    def test_tc_rs_012_non_activity_service_type_returns_none(self):
        """
        TC_RS_012 – service_type=HOTEL (not ACTIVITY) → early return None.
        """
        result = self._call(ServiceType.HOTEL, 1)
        assert result is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-ACT-04
    def test_tc_rs_013_service_ref_id_none_returns_none(self):
        """
        TC_RS_013 – service_type=ACTIVITY, service_ref_id=None.

        Guard: ``if not obj.service_ref_id`` triggers → returns None.
        """
        result = self._call(ServiceType.ACTIVITY, None)
        assert result is None


# =============================================================================
# ── TEST CLASS 4: get_handbook_detail() ──────────────────────────────────────
# =============================================================================


@pytest.mark.django_db
class TestGetHandbookDetail:
    """
    Unit tests for ReviewSerializer.get_handbook_detail()
    TCs: TC_RS_014 – TC_RS_016, TC_RS_027

    DB access required for TC_RS_014 and TC_RS_015.
    """

    def _call(self, service_type, service_ref_id):
        return ReviewSerializer().get_handbook_detail(
            Review(service_type=service_type, service_ref_id=service_ref_id)
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-HBK-01
    def test_tc_rs_014_handbook_exists_returns_handbook_data(self, handbook):
        """
        TC_RS_014 – service_type=HANDBOOK, handbook in DB.

        CheckDB: returns dict with Handbook information.
        """
        result = self._call(ServiceType.HANDBOOK, handbook.id)

        assert result is not None
        assert isinstance(result, dict)
        assert result.get("id") == handbook.id

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-HBK-02
    def test_tc_rs_015_handbook_not_in_db_returns_none(self):
        """
        TC_RS_015 – service_type=HANDBOOK, service_ref_id=999_999.

        CheckDB: no such Handbook → returns None.
        """
        result = self._call(ServiceType.HANDBOOK, 999_999)
        assert result is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-HBK-03
    def test_tc_rs_016_non_handbook_service_type_returns_none(self):
        """
        TC_RS_016 – service_type=HOTEL (not HANDBOOK) → early return None.
        """
        result = self._call(ServiceType.HOTEL, 1)
        assert result is None

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-HBK-04
    def test_tc_rs_017_service_ref_id_none_returns_none(self):
        """
        TC_RS_017 – service_type=HANDBOOK, service_ref_id=None.

        Guard: ``if not obj.service_ref_id`` triggers → returns None.
        """
        result = self._call(ServiceType.HANDBOOK, None)
        assert result is None


# =============================================================================
# ── TEST CLASS 5: to_representation() ────────────────────────────────────────
# =============================================================================


@pytest.mark.django_db
class TestToRepresentation:
    """
    Unit tests for ReviewSerializer.to_representation()
    TCs: TC_RS_017 – TC_RS_021

    CheckDB: serializes real Review instances to verify which detail keys
    are present / absent in the output based on service_type.
    Rollback: pytest-django rolls back after each test.
    """

    def _serialize(self, review):
        """Return the full serialized dict for a Review instance."""
        return ReviewSerializer(review).data

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-REP-01
    def test_tc_rs_018_hotel_type_keeps_hotel_detail_removes_others(
        self, owner_user, hotel
    ):
        """
        TC_RS_018 – service_type=HOTEL.

        Expected: 'hotel_detail' is present; 'activity_detail' and
        'handbook_detail' are popped by to_representation().

        CheckDB: Review saved, serialized, output inspected.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=4,
        )

        data = self._serialize(review)

        # CheckDB: hotel_detail present, others removed
        assert "hotel_detail" in data
        assert "activity_detail" not in data
        assert "handbook_detail" not in data

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-REP-02
    def test_tc_rs_019_activity_type_keeps_activity_detail_removes_others(
        self, owner_user, activity
    ):
        """
        TC_RS_019 – service_type=ACTIVITY.

        Expected: 'activity_detail' present; 'hotel_detail' and
        'handbook_detail' removed.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.ACTIVITY,
            service_ref_id=activity.id,
            rating=3,
        )

        data = self._serialize(review)

        assert "activity_detail" in data
        assert "hotel_detail" not in data
        assert "handbook_detail" not in data

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-REP-03
    def test_tc_rs_020_handbook_type_keeps_handbook_detail_removes_others(
        self, owner_user, handbook
    ):
        """
        TC_RS_020 – service_type=HANDBOOK.

        Expected: 'handbook_detail' present; 'hotel_detail' and
        'activity_detail' removed.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HANDBOOK,
            service_ref_id=handbook.id,
            rating=5,
        )

        data = self._serialize(review)

        assert "handbook_detail" in data
        assert "hotel_detail" not in data
        assert "activity_detail" not in data

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-REP-04
    def test_tc_rs_021_car_type_removes_all_three_detail_fields(self, owner_user):
        """
        TC_RS_021 – service_type=CAR (else branch).

        Expected: 'hotel_detail', 'activity_detail', and 'handbook_detail'
        are all removed from the output.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.CAR,
            service_ref_id=1,
            rating=4,
        )

        data = self._serialize(review)

        assert "hotel_detail" not in data
        assert "activity_detail" not in data
        assert "handbook_detail" not in data

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-REP-05
    def test_tc_rs_022_flight_type_removes_all_three_detail_fields(self, owner_user):
        """
        TC_RS_022 – service_type=FLIGHT (else branch).

        Expected: same as CAR – all three detail fields removed.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.FLIGHT,
            service_ref_id=1,
            rating=3,
        )

        data = self._serialize(review)

        assert "hotel_detail" not in data
        assert "activity_detail" not in data
        assert "handbook_detail" not in data


# =============================================================================
# ── TEST CLASS 6: Read-only Fields & Serialization ───────────────────────────
# =============================================================================


@pytest.mark.django_db
class TestReadOnlyFieldsAndSerialization:
    """
    Unit tests for read_only_fields behaviour and full serialization.
    TCs: TC_RS_022 – TC_RS_026

    Validates that the serializer correctly ignores read-only fields supplied
    in request data and includes all required keys in the output.
    Rollback: pytest-django rolls back after each test.
    """

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-RO-01
    def test_tc_rs_023_sentiment_in_input_is_ignored_read_only(self):
        """
        TC_RS_023 – 'sentiment' is in read_only_fields.

        Even if the client sends {"sentiment": "positive"} in POST data,
        the serializer should NOT include 'sentiment' in validated_data
        (it is stripped at validation time).
        """
        data = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": 1,
            "rating": 4,
            "comment": "Test comment",
            "sentiment": "positive",  # read-only → should be ignored
        }
        serializer = ReviewSerializer(data=data)
        is_valid = serializer.is_valid()

        assert is_valid, serializer.errors
        # CheckDB: sentiment is NOT present in the cleaned input
        assert "sentiment" not in serializer.validated_data, (
            "'sentiment' is declared read_only but was found in validated_data."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-RO-02
    def test_tc_rs_024_confidence_in_input_is_ignored_read_only(self):
        """
        TC_RS_024 – 'confidence' is in read_only_fields.

        Sending confidence in POST data should have no effect on validated_data.
        """
        data = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": 1,
            "rating": 4,
            "confidence": 0.99,  # read-only → should be ignored
        }
        serializer = ReviewSerializer(data=data)
        is_valid = serializer.is_valid()

        assert is_valid, serializer.errors
        assert "confidence" not in serializer.validated_data, (
            "'confidence' is declared read_only but was found in validated_data."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-RO-03
    def test_tc_rs_025_id_in_input_is_ignored_read_only(self):
        """
        TC_RS_025 – 'id' is in read_only_fields.

        Sending {"id": 999} in POST data should not set the PK.
        """
        data = {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": 1,
            "rating": 4,
            "id": 999,  # read-only → should be ignored
        }
        serializer = ReviewSerializer(data=data)
        is_valid = serializer.is_valid()

        assert is_valid, serializer.errors
        assert "id" not in serializer.validated_data, (
            "'id' is declared read_only but was found in validated_data."
        )

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-RO-04
    def test_tc_rs_026_serialized_review_contains_all_required_fields(
        self, owner_user, hotel
    ):
        """
        TC_RS_026 – Serializing a complete Review should produce all documented fields.

        CheckDB: Review is saved and serialized; output contains all expected keys.
        """
        review = Review.objects.create(
            user=owner_user,
            service_type=ServiceType.HOTEL,
            service_ref_id=hotel.id,
            rating=5,
            comment="Excellent",
            sentiment="positive",
            confidence=0.97,
        )

        data = ReviewSerializer(review).data

        # CheckDB: verify all expected top-level keys are present
        expected_keys = {
            "id",
            "user",
            "service_type",
            "service_type_name",
            "service_ref_id",
            "rating",
            "comment",
            "sentiment",
            "confidence",
            "created_at",
        }
        for key in expected_keys:
            assert key in data, f"Expected key '{key}' missing from serialized output."

    # ─────────────────────────────────────────────────────────────────────
    # MD: RV-SER-RO-05
    def test_tc_rs_027_service_ref_id_is_optional_in_input(self):
        """
        TC_RS_027 – 'service_ref_id' is optional in POST data.

        The field is declared with ``required=False, allow_null=True``.
        Sending data without service_ref_id should still pass validation
        with service_ref_id=None in validated_data.
        """
        data = {
            "service_type": ServiceType.HOTEL,
            "rating": 5,
            # service_ref_id intentionally omitted
        }
        serializer = ReviewSerializer(data=data)
        is_valid = serializer.is_valid()

        assert is_valid, serializer.errors
        # service_ref_id either absent (not required) or None
        ref_id = serializer.validated_data.get("service_ref_id")
        assert ref_id is None or "service_ref_id" not in serializer.validated_data or ref_id is None

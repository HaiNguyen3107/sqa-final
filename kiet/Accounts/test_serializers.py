"""
test_serializers.py – Unit tests for accounts/serializers.py
=============================================================
Project  : Agoda Clone – Hotel Booking System
Module   : Accounts – Serializer Layer

Test-case coverage
------------------
RegisterSerializer       : ACC-SER-REG-01, ACC-SER-REG-02, ACC-SER-REG-03,
                           ACC-SER-REG-04, ACC-SER-REG-05
CreateUserSerializer     : ACC-SER-CREATE-01, ACC-SER-CREATE-02,
                           ACC-SER-CREATE-03, ACC-SER-CREATE-04
UserStaffSimpleSerializer: ACC-SER-STAFF-01, ACC-SER-STAFF-02
UserSimpleSerializer     : ACC-SER-SIMPLE-01, ACC-SER-SIMPLE-02
UserSerializer           : ACC-SER-USER-01, ACC-SER-USER-02,
                           ACC-SER-USER-03, ACC-SER-USER-04
UserAndPasswordSerializer: ACC-SER-PWD-01, ACC-SER-PWD-02,
                           ACC-SER-PWD-03, ACC-SER-PWD-04

Conventions
-----------
* Every test method carries a ``TC: <TC_ID>`` annotation in its docstring.
* **CheckDB** – Assertions verifying DB state are marked with ``# CheckDB:``
  comments.
* **Rollback** – pytest-django wraps every ``@pytest.mark.django_db`` test in
  a transaction that is rolled back automatically after the test, restoring
  the database to its pre-test state.
* Tests that only instantiate and call serializer methods without touching the
  database do NOT use ``@pytest.mark.django_db``.
* Variable and function names follow ``snake_case`` with the pattern
  ``<subject>_<state_or_action>`` (e.g. ``user_data_valid``,
  ``serializer_with_invalid_email``).
"""

import pytest
from django.contrib.auth import authenticate

from accounts.models import CustomUser
from accounts.serializers import (
    AvatarImageSerializer,
    CreateUserSerializer,
    RegisterSerializer,
    UserAndPasswordSerializer,
    UserSerializer,
    UserSimpleSerializer,
    UserStaffSimpleSerializer,
)


# =============================================================================
# ── SHARED FIXTURES ───────────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def persisted_customer_user(db):
    """
    Create and return a minimal CustomUser with the 'customer' role.

    Used as the base object for serializer read/update tests.
    """
    return CustomUser.objects.create_user(
        username="serializer_test_user",
        email="ser_test@example.com",
        password="TestPass123!",
        first_name="Ser",
        last_name="Tester",
        phone_number="0900000001",
        gender="male",
        role="customer",
    )


@pytest.fixture
def valid_register_data():
    """
    Return a dictionary that satisfies every required field in
    RegisterSerializer (i.e. all fields except the optional 'birthday').
    """
    return {
        "username": "reg_ser_user",
        "email": "regser@example.com",
        "first_name": "Reg",
        "last_name": "Ser",
        "password": "RegSerPass789!",
        "phone_number": "0911000001",
        "gender": "female",
        "role": "customer",
    }


@pytest.fixture
def valid_create_user_data():
    """
    Return a dictionary that satisfies every required field in
    CreateUserSerializer.  Optional fields are intentionally omitted to
    verify that the serializer handles their absence correctly.
    """
    return {
        "username": "create_ser_user",
        "email": "createser@example.com",
        "first_name": "Create",
        "last_name": "Ser",
        "password": "CreateSerPass789!",
        "phone_number": "0922000002",
        "gender": "male",
        "role": "customer",
    }


# =============================================================================
# ── REGISTER SERIALIZER ───────────────────────────────────────────────────────
# =============================================================================


class TestRegisterSerializer:
    """
    Unit tests for RegisterSerializer.

    Covers field validation, the custom ``create()`` method, write-only
    password handling, and optional birthday field.
    """

    # ------------------------------------------------------------------
    # ACC-SER-REG-01 – Serializer must report is_valid() == True when all required
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_valid_data_is_valid(self, valid_register_data):
        """
        TC: ACC-SER-REG-01
        Serializer must report ``is_valid() == True`` when all required
        fields are provided with acceptable values.

        No DB access needed – only validation logic is exercised.
        """
        serializer = RegisterSerializer(data=valid_register_data)

        result = serializer.is_valid()

        assert result is True
        assert serializer.errors == {}

    # ------------------------------------------------------------------
    # ACC-SER-REG-02 – Omitting 'password' (the only field without required=False or
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_missing_required_field_fails_validation(self, valid_register_data):
        """
        TC: ACC-SER-REG-02
        Omitting 'password' (the only field without ``required=False`` or
        ``allow_blank=True`` on the underlying AbstractUser) must cause
        ``is_valid()`` to return False and populate ``errors`` with
        'password'.

        Note: 'email' is declared ``required=False`` by Django's
        AbstractUser, so it cannot be used to trigger a missing-field error.
        """
        # Remove the required 'password' field from an otherwise valid payload
        data_missing_password = {k: v for k, v in valid_register_data.items() if k != "password"}

        serializer = RegisterSerializer(data=data_missing_password)

        assert serializer.is_valid() is False
        assert "password" in serializer.errors

    # ------------------------------------------------------------------
    # ACC-SER-REG-03 – The 'password' field is declared write_only=True, so it must
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_password_is_write_only_not_in_serialized_output(self, valid_register_data):
        """
        TC: ACC-SER-REG-03
        The 'password' field is declared ``write_only=True``, so it must
        never appear in the serialized representation of a saved user.

        CheckDB: A user row is created; we verify its serialized form.
        Rollback: Transaction rollback removes the row after the test.
        """
        serializer = RegisterSerializer(data=valid_register_data)
        assert serializer.is_valid()

        created_user = serializer.save()

        # Serialize the saved instance and confirm 'password' is absent
        output_serializer = RegisterSerializer(created_user)
        output_data = output_serializer.data

        # CheckDB: user exists in DB
        assert CustomUser.objects.filter(pk=created_user.pk).exists()
        # 'password' must be absent from the serialized representation
        assert "password" not in output_data

    # ------------------------------------------------------------------
    # ACC-SER-REG-04 – After create() is called the user's DB password column must be
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_create_stores_hashed_password_not_plain_text(self, valid_register_data):
        """
        TC: ACC-SER-REG-04
        After ``create()`` is called the user's DB password column must be
        a hash, not the raw plain-text string, and ``check_password()``
        must return True for the original plain-text value.

        CheckDB: Verify the password column is hashed.
        Rollback: Transaction rollback removes the created user row.
        """
        plain_text_password = valid_register_data["password"]

        serializer = RegisterSerializer(data=valid_register_data)
        assert serializer.is_valid()

        created_user = serializer.save()

        # CheckDB: raw password must not be stored in the DB column
        assert created_user.password != plain_text_password
        # CheckDB: the stored hash must validate against the original password
        assert created_user.check_password(plain_text_password) is True

    # ------------------------------------------------------------------
    # ACC-SER-REG-05 – The 'birthday' field is declared required=False, so a payload
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_birthday_optional_field_is_not_required(self, valid_register_data):
        """
        TC: ACC-SER-REG-05
        The 'birthday' field is declared ``required=False``, so a payload
        that omits it must still pass validation and successfully create a
        user with ``birthday=None``.

        CheckDB: Verify the created user has birthday=None.
        Rollback: Transaction rollback removes the created user row.
        """
        # Ensure birthday is absent from the test payload
        data_without_birthday = {k: v for k, v in valid_register_data.items() if k != "birthday"}

        serializer = RegisterSerializer(data=data_without_birthday)

        # Validation must succeed without birthday
        assert serializer.is_valid(), serializer.errors

        created_user = serializer.save()

        # CheckDB: birthday must default to None
        assert created_user.birthday is None


# =============================================================================
# ── CREATE USER SERIALIZER ────────────────────────────────────────────────────
# =============================================================================


class TestCreateUserSerializer:
    """
    Unit tests for CreateUserSerializer.

    Used by the admin create-user endpoint.  Covers required-field validation,
    optional-field omission, password hashing, and the custom ``create()``
    method which uses ``set_password()`` rather than ``create_user()``.
    """

    # ------------------------------------------------------------------
    # ACC-SER-CREATE-01 – All required fields provided → is_valid() must return True.
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_valid_data_is_valid(self, valid_create_user_data):
        """
        TC: ACC-SER-CREATE-01
        All required fields provided → ``is_valid()`` must return True.

        No DB access needed.
        """
        serializer = CreateUserSerializer(data=valid_create_user_data)

        assert serializer.is_valid() is True
        assert serializer.errors == {}

    # ------------------------------------------------------------------
    # ACC-SER-CREATE-02 – Optional fields (avatar, manager, flight_operation_manager,
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_optional_fields_can_be_omitted(self, valid_create_user_data):
        """
        TC: ACC-SER-CREATE-02
        Optional fields (avatar, manager, flight_operation_manager,
        driver_status, driver_area) must all be absent from the payload
        without causing a validation error.

        No DB access needed.
        """
        # Confirm none of the optional fields appear in the payload
        optional_field_names = [
            "avatar", "manager", "flight_operation_manager",
            "driver_status", "driver_area",
        ]
        for optional_field in optional_field_names:
            assert optional_field not in valid_create_user_data

        serializer = CreateUserSerializer(data=valid_create_user_data)
        assert serializer.is_valid() is True

    # ------------------------------------------------------------------
    # ACC-SER-CREATE-03 – The custom create() method calls set_password() when a
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_create_stores_hashed_password(self, valid_create_user_data):
        """
        TC: ACC-SER-CREATE-03
        The custom ``create()`` method calls ``set_password()`` when a
        password is provided, so the stored value must be a hash.

        CheckDB: Verify that the password column is not the plain-text
        string and that ``check_password()`` returns True.
        Rollback: Transaction rollback removes the created user row.
        """
        plain_text_password = valid_create_user_data["password"]

        serializer = CreateUserSerializer(data=valid_create_user_data)
        assert serializer.is_valid()

        created_user = serializer.save()

        # CheckDB: password column must not equal the raw string
        assert created_user.password != plain_text_password
        # CheckDB: the hash must authenticate correctly
        assert created_user.check_password(plain_text_password) is True

    # ------------------------------------------------------------------
    # ACC-SER-CREATE-04 – Calling save() on a valid CreateUserSerializer must persist
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_create_inserts_new_user_row(self, valid_create_user_data):
        """
        TC: ACC-SER-CREATE-04
        Calling ``save()`` on a valid CreateUserSerializer must persist
        a new CustomUser row to the database.

        CheckDB: User count increases by one; the row's fields match the
        submitted payload.
        Rollback: Transaction rollback removes the inserted row.
        """
        initial_user_count = CustomUser.objects.count()

        serializer = CreateUserSerializer(data=valid_create_user_data)
        assert serializer.is_valid()

        created_user = serializer.save()

        # CheckDB: exactly one new row must have been inserted
        assert CustomUser.objects.count() == initial_user_count + 1

        # CheckDB: the row's fields must reflect the submitted data
        db_user = CustomUser.objects.get(pk=created_user.pk)
        assert db_user.username == valid_create_user_data["username"]
        assert db_user.email == valid_create_user_data["email"]
        assert db_user.role == valid_create_user_data["role"]


# =============================================================================
# ── USER STAFF SIMPLE SERIALIZER ─────────────────────────────────────────────
# =============================================================================


class TestUserStaffSimpleSerializer:
    """
    Unit tests for UserStaffSimpleSerializer.

    This read-only serializer is used to embed staff member info in nested
    responses.  Tests verify the correct fields are serialized.
    """

    # ------------------------------------------------------------------
    # ACC-SER-STAFF-01 – The serialized representation must contain exactly the fields
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_serialized_output_contains_expected_fields(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-STAFF-01
        The serialized representation must contain exactly the fields
        declared in UserStaffSimpleSerializer.Meta.fields.

        CheckDB: Read-only; a DB object is required to instantiate the
        serializer, but no changes are made.
        """
        expected_fields = {
            "id", "username", "first_name", "last_name",
            "email", "avatar", "role", "gender", "phone_number", "birthday",
        }

        serializer = UserStaffSimpleSerializer(persisted_customer_user)
        output_fields = set(serializer.data.keys())

        assert output_fields == expected_fields

    # ------------------------------------------------------------------
    # ACC-SER-STAFF-02 – Each serialized field value must correspond to the actual value
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_serialized_field_values_match_model_instance(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-STAFF-02
        Each serialized field value must correspond to the actual value
        stored on the model instance.

        CheckDB: Read-only.
        """
        serializer = UserStaffSimpleSerializer(persisted_customer_user)
        output_data = serializer.data

        assert output_data["id"] == persisted_customer_user.pk
        assert output_data["username"] == persisted_customer_user.username
        assert output_data["email"] == persisted_customer_user.email
        assert output_data["role"] == persisted_customer_user.role
        assert output_data["gender"] == persisted_customer_user.gender


# =============================================================================
# ── USER SIMPLE SERIALIZER ────────────────────────────────────────────────────
# =============================================================================


class TestUserSimpleSerializer:
    """
    Unit tests for UserSimpleSerializer.

    A lightweight read-only serializer used for embedding user summaries
    in other responses (e.g. the 'manager' field inside UserSerializer).
    """

    # ------------------------------------------------------------------
    # ACC-SER-SIMPLE-01 – The serialized representation must contain exactly the fields
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_serialized_output_contains_expected_fields(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-SIMPLE-01
        The serialized representation must contain exactly the fields
        declared in UserSimpleSerializer.Meta.fields.

        CheckDB: Read-only.
        """
        expected_fields = {
            "id", "username", "first_name", "last_name",
            "email", "avatar", "role", "gender", "phone_number", "birthday",
        }

        serializer = UserSimpleSerializer(persisted_customer_user)
        output_fields = set(serializer.data.keys())

        assert output_fields == expected_fields

    # ------------------------------------------------------------------
    # ACC-SER-SIMPLE-02 – Each serialized field value must correspond to the actual attribute
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_serialized_field_values_match_model_instance(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-SIMPLE-02
        Each serialized field value must correspond to the actual attribute
        on the model instance.

        CheckDB: Read-only.
        """
        serializer = UserSimpleSerializer(persisted_customer_user)
        output_data = serializer.data

        assert output_data["id"] == persisted_customer_user.pk
        assert output_data["username"] == persisted_customer_user.username
        assert output_data["first_name"] == persisted_customer_user.first_name
        assert output_data["last_name"] == persisted_customer_user.last_name
        assert output_data["email"] == persisted_customer_user.email


# =============================================================================
# ── USER SERIALIZER ───────────────────────────────────────────────────────────
# =============================================================================


class TestUserSerializer:
    """
    Unit tests for UserSerializer.

    UserSerializer is the full read serializer used on the profile and user
    detail endpoints.  It includes nested SerializerMethodFields for hotel,
    airline, manager, hotel_staffs, flight_staffs, and driver_area.
    """

    # ------------------------------------------------------------------
    # ACC-SER-USER-01 – The serialized representation must contain the full set of fields
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_serialized_output_contains_all_declared_fields(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-USER-01
        The serialized representation must contain the full set of fields
        declared in UserSerializer.Meta.fields.

        CheckDB: Read-only.
        """
        expected_fields = {
            "id", "username", "email", "first_name", "last_name",
            "birthday", "phone_number", "gender", "role", "avatar",
            "is_active", "date_joined", "hotel", "manager", "hotel_staffs",
            "airline", "flight_operation_manager", "flight_staffs",
            "driver_status", "driver_area", "chat_id",
        }

        serializer = UserSerializer(persisted_customer_user)
        output_fields = set(serializer.data.keys())

        assert output_fields == expected_fields

    # ------------------------------------------------------------------
    # ACC-SER-USER-02 – When the user has no associated hotel (hotel FK is None),
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_get_hotel_returns_none_when_user_has_no_hotel(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-USER-02
        When the user has no associated hotel (hotel FK is None),
        ``get_hotel()`` must return None so the serialized 'hotel' field
        is null.

        CheckDB: Read-only; no hotel FK on the test user.
        """
        # Confirm the fixture user has no hotel
        assert persisted_customer_user.hotel is None

        serializer = UserSerializer(persisted_customer_user)

        assert serializer.data["hotel"] is None

    # ------------------------------------------------------------------
    # ACC-SER-USER-03 – When the user has no associated airline (airline FK is None),
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_get_airline_returns_none_when_user_has_no_airline(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-USER-03
        When the user has no associated airline (airline FK is None),
        the serialized 'airline' field must be null.

        CheckDB: Read-only.
        """
        assert persisted_customer_user.airline is None

        serializer = UserSerializer(persisted_customer_user)

        assert serializer.data["airline"] is None

    # ------------------------------------------------------------------
    # ACC-SER-USER-04 – When the user has no driver_area city (FK is None), the serialized
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_get_driver_area_returns_none_when_not_set(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-USER-04
        When the user has no driver_area city (FK is None), the serialized
        'driver_area' field must be null.

        CheckDB: Read-only.
        """
        assert persisted_customer_user.driver_area is None

        serializer = UserSerializer(persisted_customer_user)

        assert serializer.data["driver_area"] is None


# =============================================================================
# ── USER AND PASSWORD SERIALIZER ─────────────────────────────────────────────
# =============================================================================


class TestUserAndPasswordSerializer:
    """
    Unit tests for UserAndPasswordSerializer.

    Used on the admin user-update endpoint.  Key behaviours:
    - password field is optional and write-only
    - update() calls set_password() when a new password is provided
    - update() only modifies supplied fields; other fields are unchanged
    """

    # ------------------------------------------------------------------
    # ACC-SER-PWD-01 – A PATCH payload that does not include 'password' must not change
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_update_without_password_leaves_password_unchanged(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-PWD-01
        A PATCH payload that does not include 'password' must not change
        the user's current password hash.

        CheckDB: The password column value must be identical before and
        after the update call.
        Rollback: Transaction rollback restores the original state.
        """
        original_password_hash = persisted_customer_user.password

        update_payload = {"first_name": "UpdatedName"}

        serializer = UserAndPasswordSerializer(
            persisted_customer_user, data=update_payload, partial=True
        )
        assert serializer.is_valid(), serializer.errors

        serializer.save()

        # CheckDB: reload and verify password column is unchanged
        persisted_customer_user.refresh_from_db()
        assert persisted_customer_user.password == original_password_hash

    # ------------------------------------------------------------------
    # ACC-SER-PWD-02 – When 'password' is included in the update payload the custom
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_update_with_password_stores_hashed_value(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-PWD-02
        When 'password' is included in the update payload the custom
        ``update()`` method must call ``set_password()``, resulting in a
        new hash that is different from the old one and that validates
        correctly with ``check_password()``.

        CheckDB: The password column must be updated; the new hash must
        authenticate with the provided plain-text value.
        Rollback: Transaction rollback restores the original password hash.
        """
        new_plain_password = "BrandNewPassword999!"

        serializer = UserAndPasswordSerializer(
            persisted_customer_user,
            data={"password": new_plain_password},
            partial=True,
        )
        assert serializer.is_valid(), serializer.errors

        serializer.save()

        # CheckDB: reload from DB and verify the hash was updated
        persisted_customer_user.refresh_from_db()
        # The stored value must not be the raw plain-text string
        assert persisted_customer_user.password != new_plain_password
        # The new hash must authenticate correctly
        assert persisted_customer_user.check_password(new_plain_password) is True

    # ------------------------------------------------------------------
    # ACC-SER-PWD-03 – The 'password' field is declared write_only=True, so it must
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_password_is_write_only_not_in_serialized_output(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-PWD-03
        The 'password' field is declared ``write_only=True``, so it must
        never appear in the serialized representation.

        CheckDB: Read-only on the instance side; no DB changes needed.
        """
        serializer = UserAndPasswordSerializer(persisted_customer_user)
        output_data = serializer.data

        assert "password" not in output_data

    # ------------------------------------------------------------------
    # ACC-SER-PWD-04 – A partial update must change only the supplied field and leave all
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_partial_update_only_modifies_supplied_fields(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-PWD-04
        A partial update must change only the supplied field and leave all
        other fields at their original values.

        CheckDB: Only the target field must differ; email must be unchanged.
        Rollback: Transaction rollback restores original field values.
        """
        original_email = persisted_customer_user.email
        original_last_name = persisted_customer_user.last_name

        update_payload = {"first_name": "PatchedFirstName"}

        serializer = UserAndPasswordSerializer(
            persisted_customer_user, data=update_payload, partial=True
        )
        assert serializer.is_valid(), serializer.errors

        serializer.save()

        # CheckDB: reload from DB
        persisted_customer_user.refresh_from_db()

        # Modified field must reflect the new value
        assert persisted_customer_user.first_name == "PatchedFirstName"
        # Unchanged fields must retain their original values
        assert persisted_customer_user.email == original_email
        assert persisted_customer_user.last_name == original_last_name


# =============================================================================
# ── AVATAR IMAGE SERIALIZER ───────────────────────────────────────────────────
# =============================================================================


class TestAvatarImageSerializer:
    """
    Unit tests for AvatarImageSerializer.

    Verifies that the 'avatar' field is the only exposed field and that it
    is marked as read-only in the serializer's Meta configuration.
    """

    # ------------------------------------------------------------------
    # ACC-SER-AVATAR-01 – AvatarImageSerializer must expose only the 'avatar' field.
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_only_avatar_field_in_serialized_output(
        self, persisted_customer_user
    ):
        """
        TC: ACC-SER-AVATAR-01
        AvatarImageSerializer must expose only the 'avatar' field.

        CheckDB: Read-only.
        """
        serializer = AvatarImageSerializer(persisted_customer_user)
        output_fields = set(serializer.data.keys())

        assert output_fields == {"avatar"}

    # ------------------------------------------------------------------
    # ACC-SER-AVATAR-02 – The Meta class of AvatarImageSerializer declares 'avatar' in
    # ------------------------------------------------------------------
    def test_avatar_field_is_read_only(self):
        """
        TC: ACC-SER-AVATAR-02
        The Meta class of AvatarImageSerializer declares 'avatar' in
        ``read_only_fields``, preventing direct writes through this
        serializer.

        No DB access needed – this is a static introspection test.
        """
        # Introspect the Meta class for the read_only_fields declaration
        read_only_fields = AvatarImageSerializer.Meta.read_only_fields

        assert "avatar" in read_only_fields

"""
test_models.py – Unit tests for accounts/models.py
===================================================
Project  : Agoda Clone – Hotel Booking System
Module   : Accounts – Model Layer (CustomUser)

Test-case coverage
------------------
CustomUser.__str__       : ACC-MDL-STR-01, ACC-MDL-STR-02
Field Defaults           : ACC-MDL-DEFAULT-01, ACC-MDL-DEFAULT-02,
                           ACC-MDL-DEFAULT-03
Field Constraints        : ACC-MDL-FIELD-01, ACC-MDL-FIELD-02,
                           ACC-MDL-FIELD-03, ACC-MDL-FIELD-04,
                           ACC-MDL-FIELD-05, ACC-MDL-FIELD-06,
                           ACC-MDL-FIELD-07
FK Behaviors             : ACC-MDL-FK-01, ACC-MDL-FK-02, ACC-MDL-FK-03,
                           ACC-MDL-FK-04, ACC-MDL-FK-05, ACC-MDL-FK-06,
                           ACC-MDL-FK-07, ACC-MDL-FK-08, ACC-MDL-FK-09,
                           ACC-MDL-FK-10

Conventions
-----------
* Every test method carries a ``TC: <TC_ID>`` annotation in its docstring.
* **CheckDB** – Assertions verifying DB state are marked with ``# CheckDB:``
  comments, placed immediately after the state-changing call.
* **Rollback** – pytest-django wraps every ``@pytest.mark.django_db`` test
  inside a transaction that is rolled back automatically after the test,
  returning the database to the exact state it was in before the test ran.
* Variable and function names follow ``snake_case`` with a
  ``<subject>_<state_or_action>`` pattern to make intent self-documenting.
"""

import datetime

import pytest
from django.core.exceptions import ValidationError

from accounts.models import CustomUser


# =============================================================================
# ── SHARED FIXTURES ───────────────────────────────────────────────────────────
# =============================================================================


@pytest.fixture
def basic_user(db):
    """
    Create and return a minimal CustomUser with all required fields set.

    Used as a ready-made instance for read-only tests that need a persisted
    user without specific field specialization.
    """
    return CustomUser.objects.create_user(
        username="model_test_user",
        email="modeltest@example.com",
        password="ModelTest123!",
        first_name="Model",
        last_name="Test",
        phone_number="0900000001",
        gender="male",
        role="customer",
    )


@pytest.fixture
def manager_user(db):
    """
    Create and return a user that will act as a manager / FK target.

    Used by FK tests to assign as the ``manager`` or
    ``flight_operation_manager`` of another user.
    """
    return CustomUser.objects.create_user(
        username="manager_test_user",
        email="manager_test@example.com",
        password="Manager123!",
        first_name="Manager",
        last_name="Test",
        phone_number="0900000002",
        role="hotel_staff",
    )


@pytest.fixture
def sample_hotel(db):
    """
    Create and return a minimal Hotel instance.

    The ``city`` FK is left as None (nullable) to avoid needing a Country →
    City chain for every FK test.
    """
    from hotels.models import Hotel

    return Hotel.objects.create(name="Test Hotel FK")


@pytest.fixture
def sample_airline(db):
    """
    Create and return a minimal Airline instance with required fields only.
    """
    from airlines.models import Airline

    return Airline.objects.create(name="Test Airline FK", code="TF")


@pytest.fixture
def sample_city(db):
    """
    Create and return a minimal City instance backed by a throw-away Country.

    Both rows are removed by transaction rollback after the test.
    """
    from cities.models import City
    from countries.models import Country

    country = Country.objects.create(name="Test Country FK")
    return City.objects.create(name="Test City FK", country=country)


# =============================================================================
# ── __str__ METHOD ────────────────────────────────────────────────────────────
# =============================================================================


class TestCustomUserStr:
    """
    Tests for ``CustomUser.__str__``.

    The method simply returns ``self.username``, so the contract is:
    the string representation of a user must equal their username.
    """

    # ------------------------------------------------------------------
    # ACC-MDL-STR-01 – __str__ returns the username for a normal user
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_str_returns_username(self, basic_user):
        """
        TC: ACC-MDL-STR-01
        Verify that ``str(user)`` is identical to ``user.username``.

        CheckDB: Read-only; no DB modifications expected.
        """
        assert str(basic_user) == basic_user.username
        assert str(basic_user) == "model_test_user"

    # ------------------------------------------------------------------
    # ACC-MDL-STR-02 – __str__ works correctly with alphanumeric username
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_str_with_alphanumeric_username(self, db):
        """
        TC: ACC-MDL-STR-02
        Verify that ``__str__`` returns the exact username when it contains
        numbers, underscores, and mixed case (all valid Django username chars).

        CheckDB: A user row is created then the string repr is checked.
        Rollback: Transaction rollback removes the created row.
        """
        user = CustomUser.objects.create_user(
            username="User_42_test",
            email="user42@example.com",
            password="UserPass42!",
        )

        # CheckDB: __str__ must equal the stored username exactly
        assert str(user) == "User_42_test"


# =============================================================================
# ── FIELD DEFAULTS ────────────────────────────────────────────────────────────
# =============================================================================


class TestCustomUserFieldDefaults:
    """
    Tests verifying that model fields carry the documented default values
    when a user is created without explicitly setting those fields.
    """

    # ------------------------------------------------------------------
    # ACC-MDL-DEFAULT-01 – role defaults to "customer"
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_role_defaults_to_customer(self, db):
        """
        TC: ACC-MDL-DEFAULT-01
        When a CustomUser is created without specifying a ``role``, the
        field must default to ``"customer"`` as declared in the model.

        CheckDB: Verify the persisted row's role column equals "customer".
        Rollback: Transaction rollback removes the created row.
        """
        user = CustomUser.objects.create_user(
            username="default_role_user",
            email="default_role@example.com",
            password="DefaultRole123!",
        )

        # CheckDB: reload from DB to confirm the column value
        user.refresh_from_db()
        assert user.role == "customer"

    # ------------------------------------------------------------------
    # ACC-MDL-DEFAULT-02 – driver_status defaults to "idle"
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_driver_status_defaults_to_idle(self, db):
        """
        TC: ACC-MDL-DEFAULT-02
        When a CustomUser is created without specifying ``driver_status``,
        the field must default to ``"idle"`` as declared in the model.

        CheckDB: Verify the persisted row's driver_status column equals "idle".
        Rollback: Transaction rollback removes the created row.
        """
        user = CustomUser.objects.create_user(
            username="default_status_user",
            email="default_status@example.com",
            password="DefaultStatus123!",
        )

        # CheckDB: reload from DB to confirm the column value
        user.refresh_from_db()
        assert user.driver_status == "idle"

    # ------------------------------------------------------------------
    # ACC-MDL-DEFAULT-03 – All optional / FK fields default to None
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_optional_fields_default_to_none(self, db):
        """
        TC: ACC-MDL-DEFAULT-03
        All nullable fields (gender, birthday, phone_number, avatar,
        manager, hotel, flight_operation_manager, airline, driver_area,
        chat_id) must default to None when a user is created without
        providing those fields.

        CheckDB: Verify each nullable column is NULL in the database.
        Rollback: Transaction rollback removes the created row.
        """
        user = CustomUser.objects.create_user(
            username="all_defaults_user",
            email="all_defaults@example.com",
            password="AllDefaults123!",
        )

        # CheckDB: reload from DB and verify each nullable column
        user.refresh_from_db()
        assert user.gender is None
        assert user.birthday is None
        assert user.phone_number is None
        assert user.avatar is None
        assert user.manager is None
        assert user.hotel is None
        assert user.flight_operation_manager is None
        assert user.airline is None
        assert user.driver_area is None
        assert user.chat_id is None


# =============================================================================
# ── FIELD CONSTRAINTS & ACCEPTED VALUES ──────────────────────────────────────
# =============================================================================


class TestCustomUserFieldConstraints:
    """
    Tests verifying that each model field correctly accepts its documented
    valid values and enforces its declared constraints (max_length, choices).
    """

    # ------------------------------------------------------------------
    # ACC-MDL-FIELD-01 – gender accepts all valid choices
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_gender_accepts_all_valid_choices(self, db):
        """
        TC: ACC-MDL-FIELD-01
        Verify that the ``gender`` field can be set to each of its three
        declared choices (male, female, other) and that the value is
        persisted correctly.

        CheckDB: After saving each value the DB column is verified.
        Rollback: Transaction rollback removes the created user after the test.
        """
        valid_genders = ["male", "female", "other"]

        for idx, gender_value in enumerate(valid_genders):
            user = CustomUser.objects.create_user(
                username=f"gender_test_{gender_value}",
                email=f"gender_{idx}@example.com",
                password="GenderTest123!",
                gender=gender_value,
            )
            # CheckDB: column must reflect the stored value
            user.refresh_from_db()
            assert user.gender == gender_value

    # ------------------------------------------------------------------
    # ACC-MDL-FIELD-02 – role accepts all 9 valid choices
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_role_accepts_all_valid_choices(self, db):
        """
        TC: ACC-MDL-FIELD-02
        Verify that the ``role`` field can be set to each of its nine
        declared choices and that the value is persisted correctly.

        CheckDB: After saving each value the DB column is verified.
        Rollback: Transaction rollback removes all created users.
        """
        valid_roles = [
            "customer",
            "admin",
            "hotel_staff",
            "driver",
            "owner",
            "event_organizer",
            "marketing_manager",
            "flight_operations_staff",
            "airline_ticketing_staff",
        ]

        for idx, role_value in enumerate(valid_roles):
            user = CustomUser.objects.create_user(
                username=f"role_test_{idx}",
                email=f"role_{idx}@example.com",
                password="RoleTest123!",
                role=role_value,
            )
            # CheckDB: column must reflect the stored role
            user.refresh_from_db()
            assert user.role == role_value

    # ------------------------------------------------------------------
    # ACC-MDL-FIELD-03 – driver_status accepts both valid choices
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_driver_status_accepts_idle_and_busy(self, db):
        """
        TC: ACC-MDL-FIELD-03
        Verify that the ``driver_status`` field can be set to both of its
        declared choices ("idle" and "busy") and that values are persisted.

        CheckDB: After saving each value the DB column is verified.
        Rollback: Transaction rollback removes both created users.
        """
        for idx, status_value in enumerate(["idle", "busy"]):
            user = CustomUser.objects.create_user(
                username=f"status_test_{status_value}",
                email=f"status_{idx}@example.com",
                password="StatusTest123!",
                driver_status=status_value,
            )
            # CheckDB: column must reflect the stored status
            user.refresh_from_db()
            assert user.driver_status == status_value

    # ------------------------------------------------------------------
    # ACC-MDL-FIELD-04 – phone_number max_length boundary (15 chars)
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_phone_number_max_length_boundary(self, basic_user):
        """
        TC: ACC-MDL-FIELD-04
        Verify that ``phone_number`` accepts a string of exactly 15
        characters (the declared max_length) and rejects a string of
        16 characters via Django's model-level ``full_clean()`` validation.

        CheckDB: The 15-char value is confirmed in the DB column;
        the 16-char value never reaches the DB (ValidationError raised).
        Rollback: Transaction rollback restores the original phone_number.
        """
        # 15 chars is the boundary maximum — must be accepted
        basic_user.phone_number = "1" * 15
        basic_user.save()
        basic_user.refresh_from_db()

        # CheckDB: 15-char value must be stored correctly
        assert basic_user.phone_number == "1" * 15
        assert len(basic_user.phone_number) == 15

        # 16 chars exceeds the declared max_length — must be rejected
        basic_user.phone_number = "1" * 16
        with pytest.raises(ValidationError):
            basic_user.full_clean()

    # ------------------------------------------------------------------
    # ACC-MDL-FIELD-05 – birthday accepts a valid date
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_birthday_accepts_valid_date(self, basic_user):
        """
        TC: ACC-MDL-FIELD-05
        Verify that the ``birthday`` DateField stores a valid
        ``datetime.date`` value correctly in the database.

        CheckDB: Reload the row and confirm the column value matches.
        Rollback: Transaction rollback restores the original birthday (None).
        """
        target_date = datetime.date(1995, 8, 20)

        basic_user.birthday = target_date
        basic_user.save()

        # CheckDB: reload from DB and verify the stored date
        basic_user.refresh_from_db()
        assert basic_user.birthday == target_date

    # ------------------------------------------------------------------
    # ACC-MDL-FIELD-06 – avatar stores a URL string correctly
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_avatar_stores_url_string(self, basic_user):
        """
        TC: ACC-MDL-FIELD-06
        Verify that the ``avatar`` CharField stores any URL string up to
        255 characters and that the persisted value matches the input.

        CheckDB: Reload the row and confirm the column equals the saved URL.
        Rollback: Transaction rollback restores the original avatar (None).
        """
        avatar_url = "https://cdn.example.com/avatars/user_avatar_001.png"

        basic_user.avatar = avatar_url
        basic_user.save()

        # CheckDB: reload from DB and verify the stored URL
        basic_user.refresh_from_db()
        assert basic_user.avatar == avatar_url

    # ------------------------------------------------------------------
    # ACC-MDL-FIELD-07 – chat_id accepts a positive integer value
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_chat_id_accepts_integer_value(self, basic_user):
        """
        TC: ACC-MDL-FIELD-07
        Verify that the ``chat_id`` IntegerField stores an integer value
        and that the persisted value matches the input.

        CheckDB: Reload the row and confirm the column equals the saved int.
        Rollback: Transaction rollback restores the original chat_id (None).
        """
        basic_user.chat_id = 42
        basic_user.save()

        # CheckDB: reload from DB and verify the stored integer
        basic_user.refresh_from_db()
        assert basic_user.chat_id == 42


# =============================================================================
# ── FOREIGN KEY BEHAVIORS ─────────────────────────────────────────────────────
# =============================================================================


class TestCustomUserForeignKeys:
    """
    Tests for every ForeignKey on CustomUser, verifying:
    - ``on_delete=SET_NULL``: deleting the FK target sets the FK to None.
    - Reverse relations: the declared ``related_name`` returns the expected
      QuerySet from the target model side.
    """

    # ------------------------------------------------------------------
    # ACC-MDL-FK-01 – manager FK becomes None when manager user is deleted
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_manager_fk_set_null_on_manager_deletion(
        self, basic_user, manager_user
    ):
        """
        TC: ACC-MDL-FK-01
        Verify that deleting the user referenced by ``manager`` sets the
        ``manager`` FK to None on all dependent users (on_delete=SET_NULL).

        CheckDB: After deletion, ``basic_user.manager`` must be None.
        Rollback: Transaction rollback restores both user rows.
        """
        # Assign manager_user as the manager of basic_user
        basic_user.manager = manager_user
        basic_user.save()

        # CheckDB: confirm the FK is set before deletion
        basic_user.refresh_from_db()
        assert basic_user.manager == manager_user

        # Delete the manager – SET_NULL must propagate
        manager_user.delete()

        # CheckDB: manager FK must now be None
        basic_user.refresh_from_db()
        assert basic_user.manager is None

    # ------------------------------------------------------------------
    # ACC-MDL-FK-02 – hotel_staffs reverse relation returns managed users
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_manager_reverse_relation_hotel_staffs(
        self, basic_user, manager_user
    ):
        """
        TC: ACC-MDL-FK-02
        Verify that ``manager_user.hotel_staffs.all()`` (the reverse relation
        on the ``manager`` FK) returns the users for whom ``manager_user``
        is the manager.

        CheckDB: After assigning the manager FK, the reverse queryset must
        contain ``basic_user``.
        Rollback: Transaction rollback restores both user rows.
        """
        basic_user.manager = manager_user
        basic_user.save()

        # CheckDB: reverse relation from manager_user must include basic_user
        managed_users = manager_user.hotel_staffs.all()
        assert basic_user in managed_users

    # ------------------------------------------------------------------
    # ACC-MDL-FK-03 – hotel FK becomes None when hotel is deleted
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_hotel_fk_set_null_on_hotel_deletion(
        self, basic_user, sample_hotel
    ):
        """
        TC: ACC-MDL-FK-03
        Verify that deleting a ``Hotel`` instance sets the ``hotel`` FK to
        None on all CustomUser rows that referenced it (on_delete=SET_NULL).

        CheckDB: After hotel deletion, ``basic_user.hotel`` must be None.
        Rollback: Transaction rollback restores the user row and removes the
        hotel row that was physically deleted.
        """
        # Assign the hotel to the user
        basic_user.hotel = sample_hotel
        basic_user.save()

        # CheckDB: confirm the FK is set before deletion
        basic_user.refresh_from_db()
        assert basic_user.hotel == sample_hotel

        # Delete the hotel – SET_NULL must propagate
        sample_hotel.delete()

        # CheckDB: hotel FK must now be None
        basic_user.refresh_from_db()
        assert basic_user.hotel is None

    # ------------------------------------------------------------------
    # ACC-MDL-FK-04 – hotel_staffs reverse relation from Hotel returns users
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_hotel_reverse_relation_hotel_staffs(
        self, basic_user, sample_hotel
    ):
        """
        TC: ACC-MDL-FK-04
        Verify that ``sample_hotel.hotel_staffs.all()`` (the reverse relation
        on the ``hotel`` FK) returns the users assigned to that hotel.

        CheckDB: After assigning the hotel FK, the reverse queryset must
        contain ``basic_user``.
        Rollback: Transaction rollback restores both rows.
        """
        basic_user.hotel = sample_hotel
        basic_user.save()

        # CheckDB: reverse relation from sample_hotel must include basic_user
        hotel_staff_members = sample_hotel.hotel_staffs.all()
        assert basic_user in hotel_staff_members

    # ------------------------------------------------------------------
    # ACC-MDL-FK-05 – flight_operation_manager FK becomes None on deletion
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_flight_operation_manager_fk_set_null_on_deletion(
        self, basic_user, manager_user
    ):
        """
        TC: ACC-MDL-FK-05
        Verify that deleting the user referenced by
        ``flight_operation_manager`` sets that FK to None on all dependent
        users (on_delete=SET_NULL).

        CheckDB: After deletion, ``basic_user.flight_operation_manager``
        must be None.
        Rollback: Transaction rollback restores both user rows.
        """
        # Assign manager_user as the flight operation manager of basic_user
        basic_user.flight_operation_manager = manager_user
        basic_user.save()

        # CheckDB: confirm the FK is set before deletion
        basic_user.refresh_from_db()
        assert basic_user.flight_operation_manager == manager_user

        # Delete the flight operation manager – SET_NULL must propagate
        manager_user.delete()

        # CheckDB: FK must now be None
        basic_user.refresh_from_db()
        assert basic_user.flight_operation_manager is None

    # ------------------------------------------------------------------
    # ACC-MDL-FK-06 – flight_staffs reverse relation from manager user
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_flight_operation_manager_reverse_relation_flight_staffs(
        self, basic_user, manager_user
    ):
        """
        TC: ACC-MDL-FK-06
        Verify that ``manager_user.flight_staffs.all()`` (the reverse
        relation on the ``flight_operation_manager`` FK) returns the users
        for whom ``manager_user`` is the flight operation manager.

        CheckDB: After assigning the FK, the reverse queryset must contain
        ``basic_user``.
        Rollback: Transaction rollback restores both user rows.
        """
        basic_user.flight_operation_manager = manager_user
        basic_user.save()

        # CheckDB: reverse relation from manager_user must include basic_user
        flight_staff_members = manager_user.flight_staffs.all()
        assert basic_user in flight_staff_members

    # ------------------------------------------------------------------
    # ACC-MDL-FK-07 – airline FK becomes None when airline is deleted
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_airline_fk_set_null_on_airline_deletion(
        self, basic_user, sample_airline
    ):
        """
        TC: ACC-MDL-FK-07
        Verify that deleting an ``Airline`` instance sets the ``airline``
        FK to None on all CustomUser rows that referenced it
        (on_delete=SET_NULL).

        CheckDB: After airline deletion, ``basic_user.airline`` must be None.
        Rollback: Transaction rollback restores the user row and removes the
        airline row that was physically deleted.
        """
        # Assign the airline to the user
        basic_user.airline = sample_airline
        basic_user.save()

        # CheckDB: confirm the FK is set before deletion
        basic_user.refresh_from_db()
        assert basic_user.airline == sample_airline

        # Delete the airline – SET_NULL must propagate
        sample_airline.delete()

        # CheckDB: airline FK must now be None
        basic_user.refresh_from_db()
        assert basic_user.airline is None

    # ------------------------------------------------------------------
    # ACC-MDL-FK-08 – flight_staffs reverse relation from Airline instance
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_airline_reverse_relation_flight_staffs(
        self, basic_user, sample_airline
    ):
        """
        TC: ACC-MDL-FK-08
        Verify that ``sample_airline.flight_staffs.all()`` (the reverse
        relation on the ``airline`` FK) returns the users assigned to that
        airline.

        CheckDB: After assigning the airline FK, the reverse queryset must
        contain ``basic_user``.
        Rollback: Transaction rollback restores both rows.
        """
        basic_user.airline = sample_airline
        basic_user.save()

        # CheckDB: reverse relation from sample_airline must include basic_user
        airline_staff_members = sample_airline.flight_staffs.all()
        assert basic_user in airline_staff_members

    # ------------------------------------------------------------------
    # ACC-MDL-FK-09 – driver_area FK becomes None when city is deleted
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_driver_area_fk_set_null_on_city_deletion(
        self, basic_user, sample_city
    ):
        """
        TC: ACC-MDL-FK-09
        Verify that deleting a ``City`` instance sets the ``driver_area``
        FK to None on all CustomUser rows that referenced it
        (on_delete=SET_NULL).

        CheckDB: After city deletion, ``basic_user.driver_area`` must be None.
        Rollback: Transaction rollback restores the user row and removes
        city + country rows that were physically deleted.
        """
        # Assign the city as the driver area for basic_user
        basic_user.driver_area = sample_city
        basic_user.save()

        # CheckDB: confirm the FK is set before deletion
        basic_user.refresh_from_db()
        assert basic_user.driver_area == sample_city

        # Delete the city – SET_NULL must propagate
        sample_city.delete()

        # CheckDB: driver_area FK must now be None
        basic_user.refresh_from_db()
        assert basic_user.driver_area is None

    # ------------------------------------------------------------------
    # ACC-MDL-FK-10 – drivers reverse relation from City instance
    # ------------------------------------------------------------------
    @pytest.mark.django_db
    def test_driver_area_reverse_relation_drivers(
        self, basic_user, sample_city
    ):
        """
        TC: ACC-MDL-FK-10
        Verify that ``sample_city.drivers.all()`` (the reverse relation
        on the ``driver_area`` FK) returns the users assigned to that city
        as their driver area.

        CheckDB: After assigning the driver_area FK, the reverse queryset
        must contain ``basic_user``.
        Rollback: Transaction rollback restores both rows.
        """
        basic_user.driver_area = sample_city
        basic_user.save()

        # CheckDB: reverse relation from sample_city must include basic_user
        city_drivers = sample_city.drivers.all()
        assert basic_user in city_drivers

"""
Test module cho bookings/models.py
  - Booking.save()   : tự sinh booking_code
  - GuestInfo        : liên kết OneToOne với Booking
  - RefundPolicy     : giá trị mặc định

CheckDB : dùng .refresh_from_db() để xác nhận dữ liệu đã ghi vào DB.
Rollback: Django TestCase bọc mỗi test trong 1 transaction và tự rollback.
"""

from django.test import TestCase

from bookings.models import Booking, GuestInfo, RefundPolicy
from bookings.constants.service_type import ServiceType
from bookings.constants.booking_status import BookingStatus


# ===========================================================================
# Booking.save() — tự sinh booking_code
# ===========================================================================

class BookingSaveTest(TestCase):
    """Kiểm tra logic Booking.save() — tự sinh booking_code."""

    def test_TC_BK_MDL_001_booking_code_auto_generated_on_create(self):
        """TC_BK_MDL_001: Tạo Booking mới → booking_code được sinh tự động (không rỗng).
        CheckDB: reload từ DB và xác nhận booking_code tồn tại."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        # CheckDB
        booking.refresh_from_db()
        self.assertIsNotNone(booking.booking_code)
        self.assertNotEqual(booking.booking_code, "")

    def test_TC_BK_MDL_002_booking_code_starts_with_AGD(self):
        """TC_BK_MDL_002: booking_code phải có prefix 'AGD'."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=100_000.0,
            final_price=100_000.0,
        )
        self.assertTrue(
            booking.booking_code.startswith("AGD"),
            f"booking_code '{booking.booking_code}' phải bắt đầu bằng 'AGD'",
        )

    def test_TC_BK_MDL_003_booking_code_length_is_9(self):
        """TC_BK_MDL_003: booking_code có đúng 9 ký tự (AGD + 6 hex uppercase)."""
        booking = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=2_000_000.0,
            final_price=2_000_000.0,
        )
        self.assertEqual(
            len(booking.booking_code),
            9,
            f"booking_code '{booking.booking_code}' phải dài đúng 9 ký tự",
        )

    def test_TC_BK_MDL_004_booking_code_unchanged_on_update(self):
        """TC_BK_MDL_004: booking_code không thay đổi khi save() lần thứ 2.
        CheckDB: reload và so sánh booking_code trước/sau update."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=300_000.0,
            final_price=300_000.0,
        )
        original_code = booking.booking_code

        # Cập nhật 1 field khác và save lại
        booking.total_price = 400_000.0
        booking.save()

        # CheckDB
        booking.refresh_from_db()
        self.assertEqual(
            booking.booking_code,
            original_code,
            "booking_code không được thay đổi sau khi update",
        )

    def test_TC_BK_MDL_005_booking_codes_are_unique(self):
        """TC_BK_MDL_005: Hai Booking khác nhau phải có booking_code khác nhau."""
        booking1 = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=100_000.0,
            final_price=100_000.0,
        )
        booking2 = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=200_000.0,
            final_price=200_000.0,
        )
        self.assertNotEqual(
            booking1.booking_code,
            booking2.booking_code,
            "Mỗi Booking phải có booking_code duy nhất",
        )

    def test_TC_BK_MDL_006_default_status_is_pending(self):
        """TC_BK_MDL_006: Booking mới tạo phải có status mặc định là PENDING (1).
        CheckDB: xác nhận giá trị status trong DB."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=100_000.0,
            final_price=100_000.0,
        )
        # CheckDB
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.PENDING)

    def test_TC_BK_MDL_007_default_total_price_is_zero(self):
        """TC_BK_MDL_007: Booking tạo không truyền total_price → mặc định = 0.0."""
        booking = Booking.objects.create(service_type=ServiceType.HOTEL)
        self.assertEqual(booking.total_price, 0.0)


# ===========================================================================
# GuestInfo
# ===========================================================================

class GuestInfoModelTest(TestCase):
    """Kiểm tra model GuestInfo — liên kết OneToOne với Booking."""

    def setUp(self):
        """Tạo Booking dùng chung cho các test trong class."""
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_BK_MDL_008_guest_info_linked_to_booking(self):
        """TC_BK_MDL_008: GuestInfo phải liên kết đúng với Booking (OneToOne).
        CheckDB: lấy lại GuestInfo qua FK và xác nhận các field."""
        guest = GuestInfo.objects.create(
            booking=self.booking,
            full_name="Nguyen Van A",
            email="nguyenvana@test.com",
            phone="0901234567",
        )
        # CheckDB
        retrieved = GuestInfo.objects.get(booking=self.booking)
        self.assertEqual(retrieved.full_name, "Nguyen Van A")
        self.assertEqual(retrieved.email, "nguyenvana@test.com")
        self.assertEqual(retrieved.booking_id, self.booking.id)
        self.assertEqual(retrieved.id, guest.id)


# ===========================================================================
# RefundPolicy
# ===========================================================================

class RefundPolicyModelTest(TestCase):
    """Kiểm tra model RefundPolicy — giá trị mặc định."""

    def test_TC_BK_MDL_009_default_policy_type_is_full_refund(self):
        """TC_BK_MDL_009: RefundPolicy không chỉ định policy_type → mặc định FULL_REFUND (1).
        CheckDB: xác nhận giá trị trong DB."""
        policy = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Policy test mặc định",
        )
        # CheckDB
        policy.refresh_from_db()
        self.assertEqual(
            policy.policy_type,
            RefundPolicy.PolicyType.FULL_REFUND,
            "policy_type mặc định phải là FULL_REFUND (1)",
        )

    def test_TC_BK_MDL_010_is_active_default_true(self):
        """TC_BK_MDL_010: RefundPolicy mới phải có is_active = True theo mặc định."""
        policy = RefundPolicy.objects.create(
            service_type=ServiceType.FLIGHT,
            name="Policy flight test",
        )
        self.assertTrue(policy.is_active)

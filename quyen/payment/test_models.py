"""
Test module cho payments/models.py
  - Payment : fields, relationship với Booking, default values

CheckDB : dùng .refresh_from_db() để xác nhận dữ liệu đã ghi vào DB.
Rollback: Django TestCase bọc mỗi test trong 1 transaction và tự rollback.
"""

from django.test import TestCase

from payments.models import Payment
from payments.constants.payment_status import PaymentStatus
from payments.constants.payment_method import PaymentMethod
from bookings.models import Booking
from bookings.constants.service_type import ServiceType


class PaymentModelTest(TestCase):
    """Kiểm tra Payment model — fields, default values, relationship."""

    def setUp(self):
        """Tạo Booking mẫu dùng chung cho tất cả test trong class."""
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_PAY_MDL_001_payment_linked_to_correct_booking(self):
        """TC_PAY_MDL_001: Tạo Payment → liên kết đúng với Booking.
        CheckDB: Payment.booking_id == booking.id sau khi lưu."""
        payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
        )
        # CheckDB: reload từ DB
        retrieved = Payment.objects.get(id=payment.id)
        self.assertEqual(retrieved.booking_id, self.booking.id)

    def test_TC_PAY_MDL_002_default_status_is_pending(self):
        """TC_PAY_MDL_002: Khi không truyền status, Payment mặc định là PENDING (1).
        CheckDB: xác nhận giá trị status trong DB bằng cách so sánh trực tiếp với hằng số."""
        payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
        )
        # CheckDB
        payment.refresh_from_db()
        self.assertEqual(payment.status, PaymentStatus.PENDING)

    def test_TC_PAY_MDL_003_amount_stored_correctly(self):
        """TC_PAY_MDL_003: amount được lưu đúng giá trị vào DB.
        CheckDB: reload và so sánh amount."""
        expected_amount = 1_250_000.0
        payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.CASH,
            amount=expected_amount,
        )
        # CheckDB
        payment.refresh_from_db()
        self.assertEqual(payment.amount, expected_amount)

    def test_TC_PAY_MDL_004_transaction_id_default_null(self):
        """TC_PAY_MDL_004: transaction_id mặc định là null (chưa thanh toán qua gateway).
        CheckDB: xác nhận transaction_id = None trong DB."""
        payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=300_000.0,
        )
        # CheckDB
        payment.refresh_from_db()
        self.assertIsNone(payment.transaction_id)

    def test_TC_PAY_MDL_005_payment_accessible_via_booking_related_name(self):
        """TC_PAY_MDL_005: Từ Booking có thể lấy các Payment qua related_name 'payments'.
        CheckDB: booking.payments.count() == 1 sau khi tạo 1 Payment."""
        Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
        )
        # CheckDB: truy cập ngược qua related_name
        self.assertEqual(self.booking.payments.count(), 1)

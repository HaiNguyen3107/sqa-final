"""
Test module cho payments/serializers.py
  - PaymentSerializer       : serialize đúng dữ liệu Payment (read, có nested Booking)
  - PaymentCreateSerializer : validate input khi tạo Payment qua serializer

Không ghi vào DB trong serializer tests (chỉ tạo object để serialize).
Rollback: Django TestCase bọc mỗi test trong 1 transaction và tự rollback.
"""

from django.test import TestCase

from payments.serializers import PaymentSerializer, PaymentCreateSerializer
from payments.models import Payment
from payments.constants.payment_status import PaymentStatus
from payments.constants.payment_method import PaymentMethod
from bookings.models import Booking
from bookings.constants.service_type import ServiceType


# ===========================================================================
# PaymentSerializer — kiểm tra serialize output (read-only, nested booking)
# ===========================================================================

class PaymentSerializerTest(TestCase):
    """TC_PAY_SRL_001 – TC_PAY_SRL_002: Kiểm tra PaymentSerializer output."""

    def setUp(self):
        """Tạo Booking và Payment mẫu dùng chung cho các test trong class."""
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=750_000.0,
            status=PaymentStatus.PENDING,
        )

    def test_TC_PAY_SRL_001_serializer_contains_expected_fields(self):
        """TC_PAY_SRL_001: PaymentSerializer trả về đầy đủ các field cần thiết.
        Input : Payment object hợp lệ có đủ thông tin.
        Expected: data chứa các key: id, amount, method, status,
                  transaction_id, booking, created_at."""
        serializer = PaymentSerializer(self.payment)
        data = serializer.data

        expected_fields = ["id", "amount", "method", "status", "transaction_id",
                           "booking", "created_at"]
        for field in expected_fields:
            self.assertIn(
                field, data,
                f"Field '{field}' bị thiếu trong PaymentSerializer output",
            )

    def test_TC_PAY_SRL_002_serializer_has_nested_booking_with_booking_code(self):
        """TC_PAY_SRL_002: PaymentSerializer serialize nested booking object,
        booking_code tồn tại và đúng định dạng 'AGD...'.
        Input : Payment liên kết với Booking hợp lệ.
        Expected: data['booking'] là dict, chứa 'booking_code' bắt đầu bằng 'AGD'."""
        serializer = PaymentSerializer(self.payment)
        data = serializer.data

        # Kiểm tra booking là nested dict (không phải pk)
        self.assertIsInstance(
            data["booking"], dict,
            "PaymentSerializer phải serialize 'booking' thành nested object (dict)",
        )
        self.assertIn("booking_code", data["booking"])
        self.assertTrue(
            data["booking"]["booking_code"].startswith("AGD"),
            f"booking_code '{data['booking']['booking_code']}' phải bắt đầu bằng 'AGD'",
        )


# ===========================================================================
# PaymentCreateSerializer — kiểm tra validation input (write)
# ===========================================================================

class PaymentCreateSerializerTest(TestCase):
    """TC_PAY_SRL_003 – TC_PAY_SRL_005: Kiểm tra PaymentCreateSerializer validation."""

    def setUp(self):
        """Tạo Booking hợp lệ để dùng trong các test validation."""
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_PAY_SRL_003_valid_data_passes_validation(self):
        """TC_PAY_SRL_003: PaymentCreateSerializer hợp lệ khi có đủ booking và method.
        Input : booking (pk hợp lệ), method=ONLINE, amount=500_000.
        Expected: is_valid() = True, không có errors."""
        data = {
            "booking": self.booking.id,
            "method": PaymentMethod.ONLINE,
            "amount": 500_000.0,
        }
        serializer = PaymentCreateSerializer(data=data)

        self.assertTrue(
            serializer.is_valid(),
            f"Serializer phải valid với dữ liệu đầy đủ. Errors: {serializer.errors}",
        )
        self.assertEqual(serializer.errors, {})

    def test_TC_PAY_SRL_004_missing_booking_fails_validation(self):
        """TC_PAY_SRL_004: PaymentCreateSerializer không hợp lệ khi thiếu booking.
        Input : data không có trường 'booking'.
        Expected: is_valid() = False, 'booking' có trong errors."""
        data = {
            "method": PaymentMethod.ONLINE,
            "amount": 500_000.0,
        }
        serializer = PaymentCreateSerializer(data=data)

        self.assertFalse(serializer.is_valid())
        self.assertIn(
            "booking", serializer.errors,
            "Lỗi validation phải chỉ rõ field 'booking' bị thiếu",
        )

    def test_TC_PAY_SRL_005_nonexistent_booking_id_fails_validation(self):
        """TC_PAY_SRL_005: PaymentCreateSerializer không hợp lệ khi booking_id không tồn tại.
        Input : booking=99999 (ID không tồn tại trong DB).
        Expected: is_valid() = False, 'booking' có trong errors
                  (PrimaryKeyRelatedField reject pk không hợp lệ)."""
        data = {
            "booking": 99999,
            "method": PaymentMethod.ONLINE,
            "amount": 500_000.0,
        }
        serializer = PaymentCreateSerializer(data=data)

        self.assertFalse(serializer.is_valid())
        self.assertIn(
            "booking", serializer.errors,
            "Lỗi validation phải chỉ rõ booking_id=99999 không tồn tại",
        )

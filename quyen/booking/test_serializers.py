"""
Test module cho bookings/serializers.py
  - GuestInfoSerializer : validation các trường bắt buộc
  - BookingSerializer   : serialize đúng dữ liệu Booking

Không có DB write trực tiếp trong serializer tests → không cần CheckDB/Rollback
ngoại trừ test serialize dùng object từ DB.
Rollback: Django TestCase tự rollback.
"""

from django.test import TestCase

from bookings.serializers import GuestInfoSerializer, BookingSerializer
from bookings.models import Booking
from bookings.constants.service_type import ServiceType


# ===========================================================================
# GuestInfoSerializer
# ===========================================================================

class GuestInfoSerializerTest(TestCase):
    """Kiểm tra GuestInfoSerializer — validation input."""

    def test_TC_BK_SRL_001_valid_data_passes_validation(self):
        """TC_BK_SRL_001: GuestInfoSerializer hợp lệ khi cung cấp đủ các trường bắt buộc.
        Input : full_name, email, phone, country đều hợp lệ.
        Expected: is_valid() = True, không có errors."""
        data = {
            "full_name": "Tran Thi B",
            "email": "tranthib@test.com",
            "phone": "0912345678",
            "country": "Vietnam",
        }
        serializer = GuestInfoSerializer(data=data)
        self.assertTrue(
            serializer.is_valid(),
            f"Serializer phải valid với dữ liệu đầy đủ. Errors: {serializer.errors}",
        )

    def test_TC_BK_SRL_002_missing_full_name_fails_validation(self):
        """TC_BK_SRL_002: GuestInfoSerializer không hợp lệ khi thiếu full_name.
        Input : data không có full_name.
        Expected: is_valid() = False, 'full_name' có trong errors."""
        data = {
            "email": "test@test.com",
            "phone": "0912345678",
        }
        serializer = GuestInfoSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("full_name", serializer.errors)

    def test_TC_BK_SRL_003_invalid_email_format_fails_validation(self):
        """TC_BK_SRL_003: GuestInfoSerializer không hợp lệ khi email sai định dạng.
        Input : email = 'not-an-email'.
        Expected: is_valid() = False, 'email' có trong errors."""
        data = {
            "full_name": "Test User",
            "email": "not-an-email",
            "phone": "0912345678",
        }
        serializer = GuestInfoSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("email", serializer.errors)

    def test_TC_BK_SRL_004_missing_phone_fails_validation(self):
        """TC_BK_SRL_004: GuestInfoSerializer không hợp lệ khi thiếu phone.
        Input : data không có phone.
        Expected: is_valid() = False, 'phone' có trong errors."""
        data = {
            "full_name": "Test User",
            "email": "test@test.com",
        }
        serializer = GuestInfoSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("phone", serializer.errors)

    def test_TC_BK_SRL_005_optional_fields_not_required(self):
        """TC_BK_SRL_005: country và special_request là tùy chọn — không cần thiết để valid.
        Input : chỉ có full_name, email, phone.
        Expected: is_valid() = True."""
        data = {
            "full_name": "Le Van C",
            "email": "levanc@test.com",
            "phone": "0933445566",
        }
        serializer = GuestInfoSerializer(data=data)
        self.assertTrue(
            serializer.is_valid(),
            f"Serializer phải valid khi thiếu các field tùy chọn. Errors: {serializer.errors}",
        )


# ===========================================================================
# BookingSerializer
# ===========================================================================

class BookingSerializerTest(TestCase):
    """Kiểm tra BookingSerializer — serialize đúng dữ liệu."""

    def setUp(self):
        """Tạo Booking mẫu để kiểm tra serialize."""
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=450_000.0,
            discount_amount=50_000.0,
        )

    def test_TC_BK_SRL_006_serializer_contains_booking_code(self):
        """TC_BK_SRL_006: BookingSerializer phải trả về đúng booking_code.
        Expected: data['booking_code'] == booking.booking_code."""
        serializer = BookingSerializer(self.booking)
        data = serializer.data
        self.assertIn("booking_code", data)
        self.assertEqual(data["booking_code"], self.booking.booking_code)

    def test_TC_BK_SRL_007_serializer_contains_service_type(self):
        """TC_BK_SRL_007: BookingSerializer phải trả về service_type = HOTEL (1).
        Expected: data['service_type'] == 1."""
        serializer = BookingSerializer(self.booking)
        self.assertEqual(serializer.data["service_type"], ServiceType.HOTEL)

    def test_TC_BK_SRL_008_serializer_contains_price_fields(self):
        """TC_BK_SRL_008: BookingSerializer phải trả về đúng total_price, final_price, discount_amount.
        Expected: giá trị khớp với dữ liệu đã tạo."""
        serializer = BookingSerializer(self.booking)
        data = serializer.data
        self.assertEqual(data["total_price"], 500_000.0)
        self.assertEqual(data["final_price"], 450_000.0)
        self.assertEqual(data["discount_amount"], 50_000.0)

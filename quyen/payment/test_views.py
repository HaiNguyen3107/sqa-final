"""
Test module cho payments/views.py
  - PaymentViewSet.create()  : tạo Payment mới
  - PaymentViewSet.pay()     : khởi tạo Stripe Checkout Session
  - PaymentViewSet.capture() : xác nhận thanh toán sau khi Stripe callback

Stripe được MOCK với unittest.mock.patch → không gọi API thật.
CheckDB : dùng .refresh_from_db() để xác nhận thay đổi trong DB.
Rollback: Django TestCase bọc mỗi test trong 1 transaction và tự rollback.
"""

from unittest.mock import patch, MagicMock

from django.test import TestCase
from rest_framework.test import APIClient

from payments.models import Payment
from payments.views import PaymentViewSet
from payments.constants.payment_status import PaymentStatus
from payments.constants.payment_method import PaymentMethod
from bookings.models import Booking, GuestInfo
from bookings.constants.service_type import ServiceType
from bookings.constants.booking_status import BookingStatus
from accounts.models import CustomUser


# ===========================================================================
# PaymentViewSet.create()  — POST /api/payments/
# ===========================================================================

class PaymentCreateViewTest(TestCase):
    """TC_PAY_VW_001 – TC_PAY_VW_003: Kiểm tra POST /api/payments/."""

    def setUp(self):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_PAY_VW_001_missing_booking_id_returns_400(self):
        """TC_PAY_VW_001: POST /api/payments/ không có booking_id → HTTP 400.
        Input : body rỗng {}.
        Expected: status_code=400, detail='booking_id is required'."""
        response = self.client.post("/api/payments/", data={}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("booking_id", response.data.get("detail", ""))

    def test_TC_PAY_VW_002_nonexistent_booking_id_returns_404(self):
        """TC_PAY_VW_002: POST /api/payments/ với booking_id không tồn tại → HTTP 404.
        Input : booking_id=99999 (không tồn tại trong DB).
        Expected: status_code=404."""
        response = self.client.post(
            "/api/payments/",
            data={"booking_id": 99999},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_TC_PAY_VW_003_valid_booking_creates_payment_in_db(self):
        """TC_PAY_VW_003: POST /api/payments/ hợp lệ → HTTP 201, Payment được tạo trong DB.
        Input : booking_id hợp lệ, amount=500_000, method=ONLINE.
        CheckDB: Payment.objects.count() tăng 1, status=PENDING, booking_id đúng.
        Rollback: Django TestCase tự rollback."""
        count_before = Payment.objects.count()

        response = self.client.post(
            "/api/payments/",
            data={
                "booking_id": self.booking.id,
                "amount": 500_000.0,
                "method": PaymentMethod.ONLINE,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        # CheckDB: đếm số Payment tăng lên
        self.assertEqual(Payment.objects.count(), count_before + 1)
        # CheckDB: Payment vừa tạo có đúng trạng thái
        payment = Payment.objects.filter(booking=self.booking).first()
        self.assertIsNotNone(payment)
        self.assertEqual(payment.status, PaymentStatus.PENDING)
        self.assertEqual(payment.booking_id, self.booking.id)


# ===========================================================================
# PaymentViewSet.pay()  — POST /api/payments/{id}/pay/
# ===========================================================================

class PaymentPayViewTest(TestCase):
    """TC_PAY_VW_004 – TC_PAY_VW_006: Kiểm tra POST /api/payments/{id}/pay/."""

    def setUp(self):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
        )

    def test_TC_PAY_VW_004_already_success_payment_returns_400(self):
        """TC_PAY_VW_004: pay() khi payment đã SUCCESS → kỳ vọng HTTP 400 'already processed'.
        Input : payment.status = SUCCESS.
        Expected: status_code=400, detail chứa 'already processed'."""
        self.payment.status = PaymentStatus.SUCCESS
        self.payment.save()

        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={
                "success_url": "http://localhost:3000/success",
                "cancel_url": "http://localhost:3000/cancel",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("already processed", response.data.get("detail", ""))

    def test_TC_PAY_VW_005_missing_cancel_url_returns_400(self):
        """TC_PAY_VW_005: pay() thiếu cancel_url → HTTP 400.
        Input : chỉ có success_url, không có cancel_url.
        Expected: status_code=400."""
        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={"success_url": "http://localhost:3000/success"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_TC_PAY_VW_005b_missing_success_url_returns_400(self):
        """TC_PAY_VW_005b: pay() thiếu success_url → HTTP 400.
        Input : chỉ có cancel_url, không có success_url.
        Expected: status_code=400."""
        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={"cancel_url": "http://localhost:3000/cancel"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    @patch("payments.views.stripe.checkout.Session.create")
    def test_TC_PAY_VW_006_valid_pay_returns_checkout_url_and_saves_transaction_id(
        self, mock_stripe_create
    ):
        """TC_PAY_VW_006: pay() hợp lệ → Stripe session được tạo (mock), trả checkout_url.
        Input : payment PENDING, đủ success_url và cancel_url.
        Mock  : stripe.checkout.Session.create trả về session giả.
        CheckDB: payment.transaction_id = session.id sau khi xử lý.
        Rollback: Django TestCase tự rollback."""
        # Cấu hình mock Stripe Session
        mock_session = MagicMock()
        mock_session.id = "cs_test_session_abc123"
        mock_session.url = "https://checkout.stripe.com/pay/cs_test_session_abc123"
        mock_stripe_create.return_value = mock_session

        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={
                "success_url": "http://localhost:3000/success",
                "cancel_url": "http://localhost:3000/cancel",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("checkout_url", response.data)
        self.assertEqual(response.data["checkout_session_id"], "cs_test_session_abc123")
        # CheckDB: transaction_id đã được lưu vào payment
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.transaction_id, "cs_test_session_abc123")


# ===========================================================================
# PaymentViewSet.capture()  — POST /api/payments/{id}/capture/
# ===========================================================================

class PaymentCaptureViewTest(TestCase):
    """TC_PAY_VW_007 – TC_PAY_VW_008: Kiểm tra POST /api/payments/{id}/capture/.

    Booking không có user và không có guest_info → email_to = None
    → toàn bộ code gửi Notification bị bỏ qua → tránh AttributeError
    khi truy cập các related objects như booking.hotel_detail, v.v.
    """

    def setUp(self):
        self.client = APIClient()
        # Booking không có user → email_to sẽ = None trong get_booking_email()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
            status=BookingStatus.PENDING,
            payment_status=PaymentStatus.PENDING,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
            transaction_id="cs_test_existing_session_xyz",
        )

    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_TC_PAY_VW_007_capture_paid_confirms_booking_and_payment(
        self, mock_stripe_retrieve
    ):
        """TC_PAY_VW_007: capture() khi Stripe session.payment_status='paid'
        → payment.status=SUCCESS, booking.payment_status=PAID, booking.status=CONFIRMED.
        Mock  : stripe.checkout.Session.retrieve trả về session có payment_status='paid'.
        CheckDB: verify tất cả 3 thay đổi trạng thái trong DB.
        Rollback: Django TestCase tự rollback."""
        # Mock Stripe Session trả về trạng thái "paid"
        mock_session = MagicMock()
        mock_session.payment_status = "paid"
        mock_stripe_retrieve.return_value = mock_session

        response = self.client.post(f"/api/payments/{self.payment.id}/capture/")

        self.assertEqual(response.status_code, 200)

        # CheckDB: payment.status == SUCCESS
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, PaymentStatus.SUCCESS)

        # CheckDB: booking.payment_status == PAID
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.payment_status, PaymentStatus.PAID)

        # CheckDB: booking.status == CONFIRMED
        self.assertEqual(self.booking.status, BookingStatus.CONFIRMED)

    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_TC_PAY_VW_008_capture_not_paid_returns_400_and_payment_unchanged(self, mock_stripe_retrieve):
        """TC_PAY_VW_008: capture() khi Stripe session chưa thanh toán → HTTP 400.
        Mock  : stripe.checkout.Session.retrieve trả về payment_status='unpaid'.
        Expected: status_code=400.
        CheckDB: payment.status không thay đổi (vẫn PENDING), booking.status vẫn PENDING.
        Rollback: Django TestCase tự rollback."""
        mock_session = MagicMock()
        mock_session.payment_status = "unpaid"
        mock_stripe_retrieve.return_value = mock_session

        response = self.client.post(f"/api/payments/{self.payment.id}/capture/")

        self.assertEqual(response.status_code, 400)
        # CheckDB: payment.status không bị thay đổi
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, PaymentStatus.PENDING)
        # CheckDB: booking.status không bị thay đổi
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, BookingStatus.PENDING)


# ===========================================================================
# PaymentListView  — GET /api/payments/payments/
# ===========================================================================

class PaymentListViewTest(TestCase):
    """TC_PAY_VW_009 – TC_PAY_VW_010: Kiểm tra GET /api/payments/payments/."""

    def setUp(self):
        self.client = APIClient()
        # Tạo 2 booking và 1 payment cho mỗi booking
        self.booking_a = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        self.booking_b = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=2_000_000.0,
            final_price=2_000_000.0,
        )
        self.payment_a = Payment.objects.create(
            booking=self.booking_a,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
        )
        self.payment_b = Payment.objects.create(
            booking=self.booking_b,
            method=PaymentMethod.CASH,
            amount=2_000_000.0,
            status=PaymentStatus.PENDING,
        )

    def test_TC_PAY_VW_009_list_payments_returns_200(self):
        """TC_PAY_VW_009: GET /api/payments/payments/ → HTTP 200.
        Input : không có filter.
        Expected: status_code=200, có dữ liệu trong response."""
        response = self.client.get("/api/payments/payments/")

        self.assertEqual(response.status_code, 200)

    def test_TC_PAY_VW_010_list_payments_filter_by_booking_code(self):
        """TC_PAY_VW_010: GET /api/payments/payments/?booking__booking_code=... → chỉ trả payment đúng booking.
        Input : booking__booking_code = booking_a.booking_code.
        Expected: status_code=200, chỉ payment_a có trong kết quả.
        PaymentPagination trả về response format {isSuccess, meta, data: [...]}."""
        url = f"/api/payments/payments/?booking__booking_code={self.booking_a.booking_code}"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        # PaymentPagination.get_paginated_response trả về key 'data'
        data_list = response.data.get("data", [])
        returned_ids = [item["id"] for item in data_list]
        self.assertIn(self.payment_a.id, returned_ids)
        self.assertNotIn(self.payment_b.id, returned_ids)


# ===========================================================================
# PaymentDetailView  — GET /api/payments/payments/{id}/
# ===========================================================================

class PaymentDetailViewTest(TestCase):
    """TC_PAY_VW_011 – TC_PAY_VW_012: Kiểm tra GET /api/payments/payments/{id}/."""

    def setUp(self):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=800_000.0,
            final_price=800_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=800_000.0,
            status=PaymentStatus.PENDING,
        )

    def test_TC_PAY_VW_011_get_payment_detail_returns_200_and_isSuccess(self):
        """TC_PAY_VW_011: GET /api/payments/payments/{id}/ → HTTP 200, isSuccess=True.
        Input : id của payment hợp lệ.
        Expected: status_code=200, isSuccess=True, data chứa đúng payment."""
        response = self.client.get(f"/api/payments/payments/{self.payment.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("isSuccess"))
        self.assertEqual(response.data["data"]["id"], self.payment.id)

    def test_TC_PAY_VW_012_get_nonexistent_payment_detail_returns_404(self):
        """TC_PAY_VW_012: GET /api/payments/payments/{id}/ với id không tồn tại → HTTP 404.
        Input : id = 99999 (không có trong DB).
        Expected: status_code=404."""
        response = self.client.get("/api/payments/payments/99999/")

        self.assertEqual(response.status_code, 404)


# ===========================================================================
# PaymentViewSet.create() — guard check khi booking đã có payment
# ===========================================================================

class PaymentCreateDuplicateTest(TestCase):
    """TC_PAY_VW_013: Guard check `hasattr(booking, 'payment')` sai khi tạo payment trùng."""

    def setUp(self):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        # Tạo sẵn 1 payment cho booking
        Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
        )

    def test_TC_PAY_VW_013_create_when_payment_exists_expects_400(self):
        """TC_PAY_VW_013: POST /api/payments/ khi booking đã có Payment → kỳ vọng HTTP 400.
        Input : booking_id của booking đã có sẵn 1 Payment trong DB.
        Expected (nghiệp vụ): status_code=400, detail chứa 'already exists'.
        Actual (BUG): status_code=201 — guard `hasattr(booking, 'payment')` sai vì
        Payment dùng ForeignKey với related_name='payments' (plural), nhưng code
        check 'payment' (singular) → hasattr luôn trả False → tạo được payment thứ 2.
        Rollback: Django TestCase tự rollback."""
        response = self.client.post(
            "/api/payments/",
            data={
                "booking_id": self.booking.id,
                "amount": 500_000.0,
                "method": PaymentMethod.ONLINE,
            },
            format="json",
        )

        # BUG: kỳ vọng 400 nhưng thực tế 201 do guard check hasattr dùng sai tên accessor
        self.assertEqual(response.status_code, 400)
        self.assertIn("already exists", response.data.get("detail", ""))


# ===========================================================================
# PaymentViewSet.pay() — guard bypass khi payment.status = PAID
# ===========================================================================

class PaymentPayPaidStatusTest(TestCase):
    """TC_PAY_VW_014: pay() với payment.status = PAID → guard bị bypass do CharField bug."""

    def setUp(self):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
        )

    @patch("payments.views.stripe.checkout.Session.create")
    def test_TC_PAY_VW_014_pay_with_paid_status_expects_400(self, mock_stripe_create):
        """TC_PAY_VW_014: pay() khi payment.status = PAID → kỳ vọng HTTP 400 'already processed'.
        Input : payment.status = PAID (6), có đủ success_url và cancel_url.
        Expected (nghiệp vụ): status_code=400, detail chứa 'already processed'.
        Actual (BUG): guard check `payment.status in [SUCCESS, PAID, UNPAID]`
        so sánh '6' (CharField – str) với [2, 6, 5] (IntegerChoices – int) → luôn False
        → bypass guard, Stripe được gọi → trả 200 thay vì 400.
        Rollback: Django TestCase tự rollback."""
        # Cập nhật status = PAID (lưu vào DB dưới dạng string '6')
        self.payment.status = PaymentStatus.PAID
        self.payment.save()

        # Mock Stripe để loại bỏ lỗi invalid API key và kiểm tra hành vi thuần túy
        mock_session = MagicMock()
        mock_session.id = "cs_test_bypass_paid"
        mock_session.url = "https://checkout.stripe.com/pay/cs_test_bypass_paid"
        mock_stripe_create.return_value = mock_session

        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={
                "success_url": "http://localhost:3000/success",
                "cancel_url": "http://localhost:3000/cancel",
            },
            format="json",
        )

        # BUG: kỳ vọng 400 nhưng thực tế 200 do guard strcmp('6' in [2,6,5]) → False → bypass
        self.assertEqual(response.status_code, 400)
        self.assertIn("already processed", response.data.get("detail", ""))


# ===========================================================================
# PaymentViewSet.capture() — không có error handling khi transaction_id = None
# ===========================================================================

class PaymentCaptureEdgeCaseTest(TestCase):
    """TC_PAY_VW_015: capture() khi transaction_id = None → không có try/except → 500."""

    def setUp(self):
        # raise_request_exception=False: nhận HTTP 500 thay vì exception được re-raise
        self.client = APIClient(raise_request_exception=False)
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        # Payment chưa qua pay() → transaction_id = None
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
            transaction_id=None,
        )

    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_TC_PAY_VW_015_capture_with_null_transaction_id_expects_400(
        self, mock_stripe_retrieve
    ):
        """TC_PAY_VW_015: capture() khi payment.transaction_id = None và Stripe raise exception
        → view không có try/except quanh stripe.checkout.Session.retrieve() → HTTP 500.
        Input : payment.transaction_id = None, Mock Stripe raise InvalidRequestError.
        Expected (nghiệp vụ): status_code=400, thông báo lỗi rõ ràng.
        Actual (BUG): status_code=500 do unhandled exception — capture() thiếu try/except
        quanh stripe.checkout.Session.retrieve(), khác với pay() đã có try/except.
        Rollback: Django TestCase tự rollback."""
        # Mock Stripe raise exception khi retrieve transaction_id=None
        mock_stripe_retrieve.side_effect = Exception(
            "No such checkout.session: 'None'"
        )

        response = self.client.post(f"/api/payments/{self.payment.id}/capture/")

        # BUG: kỳ vọng 400, nhưng thực tế 500 do không có error handling
        self.assertEqual(response.status_code, 400)


# ===========================================================================
# PaymentViewSet.get_booking_email() — gọi trực tiếp method
# ===========================================================================

class GetBookingEmailTest(TestCase):
    """TC_PAY_VW_016 – TC_PAY_VW_018: Kiểm tra get_booking_email() trực tiếp."""

    def setUp(self):
        self.viewset = PaymentViewSet()

    def test_TC_PAY_VW_016_booking_with_user_email_returns_user_email(self):
        """TC_PAY_VW_016: Booking có user với email → trả về user.email.
        Input : Booking với user.email='user@test.com'.
        Expected: return 'user@test.com'."""
        user = CustomUser.objects.create_user(
            username="testuser_email",
            email="user@test.com",
            password="pass",
        )
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
            user=user,
        )

        result = self.viewset.get_booking_email(booking)

        self.assertEqual(result, "user@test.com")

    def test_TC_PAY_VW_017_booking_without_user_with_guest_info_returns_guest_email(
        self,
    ):
        """TC_PAY_VW_017: Booking không có user, có guest_info → trả về guest_info.email.
        Input : Booking(user=None) + GuestInfo(email='guest@test.com').
        Expected: return 'guest@test.com'."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        GuestInfo.objects.create(
            booking=booking,
            full_name="Guest User",
            email="guest@test.com",
            phone="0123456789",
        )

        result = self.viewset.get_booking_email(booking)

        self.assertEqual(result, "guest@test.com")

    def test_TC_PAY_VW_018_booking_without_user_and_guest_info_returns_none(self):
        """TC_PAY_VW_018: Booking không có user và không có guest_info → trả về None.
        Input : Booking(user=None), không tạo GuestInfo.
        Expected: return None."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

        result = self.viewset.get_booking_email(booking)

        self.assertIsNone(result)


# ===========================================================================
# PaymentViewSet.pay() — Stripe exception branch (TC_PAY_VW_019)
# ===========================================================================

class PaymentPayStripeExceptionTest(TestCase):
    """TC_PAY_VW_019: pay() → Stripe exception → 400 với detail=str(e)."""

    def setUp(self):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=str(PaymentStatus.PENDING),
        )

    @patch("payments.views.stripe.checkout.Session.create")
    def test_TC_PAY_VW_019_pay_stripe_exception_returns_400(self, mock_create):
        """TC_PAY_VW_019: pay() → Stripe.checkout.Session.create raises Exception → HTTP 400.
        Input : PENDING payment, valid success_url + cancel_url, Mock Stripe raises Exception('stripe test error').
        Expected: status=400, detail contains 'stripe test error'."""
        mock_create.side_effect = Exception("stripe test error")

        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={
                "success_url": "http://localhost:3000/success",
                "cancel_url": "http://localhost:3000/cancel",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("stripe test error", response.data.get("detail", ""))


# ===========================================================================
# PaymentViewSet.capture() — email_to=None branch (TC_PAY_VW_020)
# ===========================================================================

class PaymentCaptureEmailNoneTest(TestCase):
    """TC_PAY_VW_020: capture() → email_to=None → 'if email_to:' skipped, booking still confirmed."""

    def setUp(self):
        self.client = APIClient()
        # Booking không có user, không có GuestInfo → email_to=None
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=600_000.0,
            final_price=600_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=600_000.0,
            transaction_id="cs_test_email_none_xxx",
        )

    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_TC_PAY_VW_020_capture_email_to_none_still_confirms_booking(self, mock_retrieve):
        """TC_PAY_VW_020: capture() với email_to=None → notification block bị bỏ qua.
        Booking vẫn được xác nhận, trả về 200.
        Input : Booking(no user, no guest_info), Mock session.payment_status='paid'.
        Expected: status=200, response detail='Payment completed successfully'."""
        mock_session = MagicMock()
        mock_session.payment_status = "paid"
        mock_retrieve.return_value = mock_session

        response = self.client.post(f"/api/payments/{self.payment.id}/capture/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data.get("detail"), "Payment completed successfully"
        )


# ===========================================================================
# PaymentDetailView.update() and destroy() (TC_PAY_VW_021 – TC_PAY_VW_022)
# ===========================================================================

class PaymentDetailViewUpdateDestroyTest(TestCase):
    """TC_PAY_VW_021 – TC_PAY_VW_022: Kiểm tra PUT và DELETE /api/payments/payments/{pk}/."""

    def setUp(self):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
        )

    def test_TC_PAY_VW_021_update_payment_returns_200_and_persists(self):
        """TC_PAY_VW_021: PUT /api/payments/payments/{pk}/ → 200, amount cập nhật vào DB.
        Input : PUT {booking: id, method: ONLINE, amount: 999_000, status: '1'}.
        Expected: status=200.
        CheckDB: payment.amount == 999_000."""
        response = self.client.put(
            f"/api/payments/payments/{self.payment.id}/",
            data={
                "booking": self.booking.id,
                "method": PaymentMethod.ONLINE,
                "amount": 999_000.0,
                "status": str(PaymentStatus.PENDING),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        # CheckDB
        self.payment.refresh_from_db()
        self.assertAlmostEqual(self.payment.amount, 999_000.0)

    def test_TC_PAY_VW_022_destroy_payment_returns_204_and_removes_from_db(self):
        """TC_PAY_VW_022: DELETE /api/payments/payments/{pk}/ → 204, Payment xóa khỏi DB.
        Input : DELETE /api/payments/payments/{pk}/.
        Expected: status=204, Payment.objects.count() giảm 1.
        CheckDB: Payment.objects.filter(id=pk).exists() == False."""
        pk = self.payment.id
        count_before = Payment.objects.count()

        response = self.client.delete(f"/api/payments/payments/{self.payment.id}/")

        self.assertEqual(response.status_code, 204)
        # CheckDB
        self.assertEqual(Payment.objects.count(), count_before - 1)
        self.assertFalse(Payment.objects.filter(id=pk).exists())


# ===========================================================================
# PaymentListOverviewView — statistic_by branches (TC_PAY_VW_023 – 026)
# ===========================================================================

import datetime as _dt


def _make_payment_with_date(service_type, amount, date_obj):
    """Helper: tạo Booking + Payment rồi gán created_at theo date_obj."""
    booking = Booking.objects.create(
        service_type=service_type,
        total_price=amount,
        final_price=amount,
    )
    p = Payment.objects.create(
        booking=booking,
        method=PaymentMethod.ONLINE,
        amount=amount,
    )
    aware_dt = _dt.datetime(
        date_obj.year, date_obj.month, date_obj.day,
        tzinfo=_dt.timezone.utc,
    )
    Payment.objects.filter(id=p.id).update(created_at=aware_dt)
    return p


class PaymentListOverviewStatisticByTest(TestCase):
    """TC_PAY_VW_023 – TC_PAY_VW_026: Kiểm tra 4 nhánh statistic_by."""

    def setUp(self):
        self.client = APIClient()
        # 2 payments trong 2 tháng khác nhau
        _make_payment_with_date(ServiceType.HOTEL, 300_000.0, _dt.date(2025, 3, 15))
        _make_payment_with_date(ServiceType.FLIGHT, 500_000.0, _dt.date(2025, 6, 20))

    def test_TC_PAY_VW_023_overview_statistic_by_month_returns_200(self):
        """TC_PAY_VW_023: GET ?statistic_by=month → 200, isSuccess=True, labels không rỗng.
        Expected: data chứa keys labels/revenues/revenue_growth; label dạng 'Mon YYYY'."""
        response = self.client.get(
            "/api/payments/payments/overview/?statistic_by=month"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("isSuccess"))
        data = response.data.get("data", {})
        self.assertIn("labels", data)
        self.assertIn("revenues", data)
        self.assertIn("revenue_growth", data)
        self.assertGreater(len(data["labels"]), 0)

    def test_TC_PAY_VW_024_overview_statistic_by_day_labels_not_year_only(self):
        """TC_PAY_VW_024: GET ?statistic_by=day → labels dạng 'DD Mon YYYY' (không chỉ là năm).
        Expected: mỗi label không khớp regex r'^\\d{4}$'."""
        response = self.client.get(
            "/api/payments/payments/overview/?statistic_by=day"
        )

        self.assertEqual(response.status_code, 200)
        data = response.data.get("data", {})
        labels = data.get("labels", [])
        self.assertGreater(len(labels), 0)
        for label in labels:
            self.assertNotRegex(label, r"^\d{4}$")

    def test_TC_PAY_VW_025_overview_statistic_by_quarter_labels_start_with_Q(self):
        """TC_PAY_VW_025: GET ?statistic_by=quarter → labels dạng 'Qn YYYY'.
        Expected: mỗi label bắt đầu bằng 'Q'."""
        response = self.client.get(
            "/api/payments/payments/overview/?statistic_by=quarter"
        )

        self.assertEqual(response.status_code, 200)
        data = response.data.get("data", {})
        labels = data.get("labels", [])
        self.assertGreater(len(labels), 0)
        for label in labels:
            self.assertTrue(
                label.startswith("Q"), f"Label '{label}' phải bắt đầu bằng 'Q'"
            )

    def test_TC_PAY_VW_026_overview_statistic_by_year_labels_are_4digit(self):
        """TC_PAY_VW_026: GET ?statistic_by=year → labels là chuỗi 4 chữ số 'YYYY'.
        Expected: mỗi label khớp regex r'^\\d{4}$'."""
        response = self.client.get(
            "/api/payments/payments/overview/?statistic_by=year"
        )

        self.assertEqual(response.status_code, 200)
        data = response.data.get("data", {})
        labels = data.get("labels", [])
        self.assertGreater(len(labels), 0)
        for label in labels:
            self.assertRegex(label, r"^\d{4}$")


# ===========================================================================
# PaymentListOverviewView — calc_growth() branches (TC_PAY_VW_027 – 028)
# ===========================================================================

class PaymentListOverviewCalcGrowthTest(TestCase):
    """TC_PAY_VW_027 – TC_PAY_VW_028: Kiểm tra calc_growth() qua response."""

    def setUp(self):
        self.client = APIClient()

    def test_TC_PAY_VW_027_overview_empty_db_returns_zero_growth(self):
        """TC_PAY_VW_027: DB không có Payment → revenues=[] (len<2) → calc_growth trả 0.0.
        Input : GET /api/payments/payments/overview/ với DB trống.
        Expected: data.revenue_growth == 0.0, data.customer_growth == 0.0."""
        response = self.client.get("/api/payments/payments/overview/")

        self.assertEqual(response.status_code, 200)
        data = response.data.get("data", {})
        self.assertEqual(data.get("revenue_growth"), 0.0)
        self.assertEqual(data.get("customer_growth"), 0.0)
        self.assertEqual(data.get("order_growth"), 0.0)

    def test_TC_PAY_VW_028_overview_single_period_returns_zero_growth(self):
        """TC_PAY_VW_028: Tất cả Payment cùng tháng → revenues=[X] (len=1) → calc_growth trả 0.0.
        Input : 2 Payments cùng tháng 4/2025.
        Expected: data.revenue_growth == 0.0 (chỉ có 1 period, len<2)."""
        _make_payment_with_date(ServiceType.HOTEL, 200_000.0, _dt.date(2025, 4, 5))
        _make_payment_with_date(ServiceType.HOTEL, 150_000.0, _dt.date(2025, 4, 20))

        response = self.client.get(
            "/api/payments/payments/overview/?statistic_by=month"
        )

        self.assertEqual(response.status_code, 200)
        data = response.data.get("data", {})
        self.assertEqual(data.get("revenue_growth"), 0.0)


# ===========================================================================
# PaymentListOverviewView — filter branches (TC_PAY_VW_029 – 030)
# ===========================================================================

class PaymentListOverviewFilterTest(TestCase):
    """TC_PAY_VW_029 – TC_PAY_VW_030: Kiểm tra filter của PaymentListOverviewView."""

    def setUp(self):
        self.client = APIClient()
        self.pay_hotel = _make_payment_with_date(
            ServiceType.HOTEL, 300_000.0, _dt.date(2025, 1, 15)
        )
        self.pay_flight = _make_payment_with_date(
            ServiceType.FLIGHT, 900_000.0, _dt.date(2025, 5, 20)
        )

    def test_TC_PAY_VW_029_overview_filter_min_max_date_returns_only_matching(self):
        """TC_PAY_VW_029: ?min_date=2025-01-01&max_date=2025-02-28 → chỉ HOTEL payment tháng 1.
        Expected: revenues có 1 entry = 300_000."""
        response = self.client.get(
            "/api/payments/payments/overview/"
            "?statistic_by=month&min_date=2025-01-01&max_date=2025-02-28"
        )

        self.assertEqual(response.status_code, 200)
        data = response.data.get("data", {})
        revenues = data.get("revenues", [])
        self.assertEqual(len(revenues), 1)
        self.assertAlmostEqual(revenues[0], 300_000.0)

    def test_TC_PAY_VW_030_overview_filter_service_type_flight_returns_only_flight(self):
        """TC_PAY_VW_030: ?booking__service_type=FLIGHT → chỉ FLIGHT payment.
        Expected: tổng revenue = 900_000."""
        response = self.client.get(
            f"/api/payments/payments/overview/"
            f"?booking__service_type={ServiceType.FLIGHT}&statistic_by=year"
        )

        self.assertEqual(response.status_code, 200)
        data = response.data.get("data", {})
        revenues = data.get("revenues", [])
        self.assertAlmostEqual(sum(revenues), 900_000.0)


# ===========================================================================
# PaymentCreateView (TC_PAY_VW_031 – 032)
# ===========================================================================

class PaymentCreateViewEndpointTest(TestCase):
    """TC_PAY_VW_031 – TC_PAY_VW_032: Kiểm tra POST /api/payments/payments/create/."""

    def setUp(self):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="createview_user",
            email="createview@test.com",
            password="pass",
        )
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=400_000.0,
            final_price=400_000.0,
        )

    def test_TC_PAY_VW_031_create_view_valid_data_returns_200_isSuccess(self):
        """TC_PAY_VW_031: POST /api/payments/payments/create/ (IsAuthenticated) → 200, isSuccess=True.
        Input : {booking: id, method: ONLINE, amount: 400_000}.
        Expected: status=200, isSuccess=True.
        CheckDB: Payment.objects.count() tăng 1."""
        self.client.force_authenticate(user=self.user)
        count_before = Payment.objects.count()

        response = self.client.post(
            "/api/payments/payments/create/",
            data={
                "booking": self.booking.id,
                "method": PaymentMethod.ONLINE,
                "amount": 400_000.0,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.assertEqual(Payment.objects.count(), count_before + 1)

    def test_TC_PAY_VW_032_create_view_invalid_data_returns_400_isSuccess_false(self):
        """TC_PAY_VW_032: POST với dữ liệu thiếu (no booking) → 400, isSuccess=False.
        Input : {method: ONLINE, amount: 400_000} — không có booking.
        Expected: status=400, isSuccess=False."""
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            "/api/payments/payments/create/",
            data={
                "method": PaymentMethod.ONLINE,
                "amount": 400_000.0,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data.get("isSuccess"))


# ===========================================================================
# PaymentUpdateView (TC_PAY_VW_033 – 034)
# ===========================================================================

class PaymentUpdateViewEndpointTest(TestCase):
    """TC_PAY_VW_033 – TC_PAY_VW_034: Kiểm tra PATCH /api/payments/payments/{pk}/update/."""

    def setUp(self):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="updateview_user",
            email="updateview@test.com",
            password="pass",
        )
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
        )

    def test_TC_PAY_VW_033_update_view_valid_data_returns_200_isSuccess(self):
        """TC_PAY_VW_033: PATCH /api/payments/payments/{pk}/update/ → 200, isSuccess=True.
        Input : PATCH {amount: 750_000}.
        Expected: status=200, isSuccess=True.
        CheckDB: payment.amount == 750_000."""
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            f"/api/payments/payments/{self.payment.id}/update/",
            data={"amount": 750_000.0},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.payment.refresh_from_db()
        self.assertAlmostEqual(self.payment.amount, 750_000.0)

    def test_TC_PAY_VW_034_update_view_invalid_booking_returns_400_isSuccess_false(self):
        """TC_PAY_VW_034: PATCH với booking không tồn tại → 400, isSuccess=False.
        Input : PATCH {booking: 99999} (không có trong DB).
        Expected: status=400, isSuccess=False."""
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            f"/api/payments/payments/{self.payment.id}/update/",
            data={"booking": 99999},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data.get("isSuccess"))


# ===========================================================================
# PaymentDeleteView (TC_PAY_VW_035)
# ===========================================================================

class PaymentDeleteViewEndpointTest(TestCase):
    """TC_PAY_VW_035: Kiểm tra DELETE /api/payments/payments/{pk}/delete/."""

    def setUp(self):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(
            username="deleteview_user",
            email="deleteview@test.com",
            password="pass",
        )
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=200_000.0,
            final_price=200_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=200_000.0,
        )

    def test_TC_PAY_VW_035_delete_view_returns_200_and_removes_from_db(self):
        """TC_PAY_VW_035: DELETE /api/payments/payments/{pk}/delete/ → 200, isSuccess=True.
        Input : DELETE valid payment (authenticated user).
        Expected: status=200, isSuccess=True.
        CheckDB: Payment không còn tồn tại."""
        self.client.force_authenticate(user=self.user)
        pk = self.payment.id
        count_before = Payment.objects.count()

        response = self.client.delete(
            f"/api/payments/payments/{self.payment.id}/delete/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.assertEqual(Payment.objects.count(), count_before - 1)
        self.assertFalse(Payment.objects.filter(id=pk).exists())

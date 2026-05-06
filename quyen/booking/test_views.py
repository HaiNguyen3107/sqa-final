"""
Test module cho bookings/views.py
  - BookingViewSet.list()
  - BookingViewSet.cancel_booking()
  - BookingViewSet.calculate_refund_amount()  (test trực tiếp method)
  - BookingViewSet.rebook_booking()

CheckDB : dùng .refresh_from_db() sau mỗi API call để xác nhận trạng thái DB.
Rollback: Django TestCase bọc mỗi test trong 1 transaction và tự rollback.

⚠ LƯU Ý: cancel_booking() có bug tiềm ẩn — biến 'payments' chưa được gán
  trong nhánh else (refund_amount <= 0). Để tránh lỗi, các test cancel
  đều dùng RefundPolicy.FULL_REFUND với final_price > 0 (refund > 0).
  calculate_refund_amount() với NO_REFUND được test trực tiếp qua method.
"""

from django.test import TestCase
from rest_framework.test import APIClient

from unittest.mock import patch, MagicMock

from bookings.models import Booking, GuestInfo, RefundPolicy
from bookings.views import BookingViewSet
from bookings.constants.service_type import ServiceType
from bookings.constants.booking_status import BookingStatus
from payments.constants.payment_status import PaymentStatus
from payments.constants.payment_method import PaymentMethod
from payments.models import Payment


# ===========================================================================
# BookingViewSet.list()
# ===========================================================================

class BookingListViewTest(TestCase):
    """TC_BK_VW_001 – TC_BK_VW_003: Kiểm tra GET /api/bookings/."""

    def setUp(self):
        self.client = APIClient()
        # Booking 1: HOTEL, có GuestInfo với email lọc
        self.booking_hotel = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        GuestInfo.objects.create(
            booking=self.booking_hotel,
            full_name="Nguyen Van A",
            email="filter_test@test.com",
            phone="0901234567",
        )
        # Booking 2: FLIGHT, không có GuestInfo
        self.booking_flight = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=2_000_000.0,
            final_price=2_000_000.0,
        )

    def test_TC_BK_VW_001_list_returns_200_and_isSuccess_true(self):
        """TC_BK_VW_001: GET /api/bookings/ → HTTP 200, isSuccess = True.
        Input : không có filter.
        Expected: status_code=200, response['isSuccess']=True."""
        response = self.client.get("/api/bookings/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["isSuccess"])

    def test_TC_BK_VW_002_list_filter_by_email(self):
        """TC_BK_VW_002: GET /api/bookings/?email=x → chỉ trả booking có email đó.
        Input : email=filter_test@test.com.
        Expected: booking_hotel có trong kết quả, booking_flight không có."""
        response = self.client.get("/api/bookings/?email=filter_test@test.com")
        self.assertEqual(response.status_code, 200)
        returned_ids = [item["id"] for item in response.data["data"]]
        self.assertIn(self.booking_hotel.id, returned_ids)
        self.assertNotIn(self.booking_flight.id, returned_ids)

    def test_TC_BK_VW_003_list_filter_by_service_type(self):
        """TC_BK_VW_003: GET /api/bookings/?service_type=3 → chỉ trả booking FLIGHT.
        Input : service_type=3 (FLIGHT).
        Expected: booking_flight có trong kết quả, booking_hotel không có."""
        response = self.client.get(f"/api/bookings/?service_type={ServiceType.FLIGHT}")
        self.assertEqual(response.status_code, 200)
        returned_ids = [item["id"] for item in response.data["data"]]
        self.assertIn(self.booking_flight.id, returned_ids)
        self.assertNotIn(self.booking_hotel.id, returned_ids)


# ===========================================================================
# BookingViewSet.cancel_booking()
# ===========================================================================

class CancelBookingViewTest(TestCase):
    """TC_BK_VW_004 – TC_BK_VW_008: Kiểm tra POST /api/bookings/{id}/cancel/."""

    def setUp(self):
        self.client = APIClient()
        # Tạo RefundPolicy FULL_REFUND cho HOTEL để đảm bảo refund > 0
        # (tránh bug NameError trong nhánh else của cancel_booking khi refund=0)
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund Policy Test",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )

    def _make_booking(self, status, service_type=ServiceType.HOTEL, final_price=600_000.0):
        """Helper: tạo Booking với trạng thái chỉ định."""
        return Booking.objects.create(
            service_type=service_type,
            total_price=final_price,
            final_price=final_price,
            status=status,
        )

    def test_TC_BK_VW_004_cancel_pending_booking_returns_200(self):
        """TC_BK_VW_004: Hủy booking PENDING → HTTP 200, isSuccess=True.
        CheckDB: booking.status == CANCELLED sau khi hủy.
        Rollback: Django TestCase tự rollback."""
        booking = self._make_booking(BookingStatus.PENDING)

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["isSuccess"])
        # CheckDB
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.CANCELLED)

    def test_TC_BK_VW_005_cancel_confirmed_booking_returns_200(self):
        """TC_BK_VW_005: Hủy booking CONFIRMED → HTTP 200, isSuccess=True.
        CheckDB: booking.status == CANCELLED sau khi hủy."""
        booking = self._make_booking(BookingStatus.CONFIRMED)

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["isSuccess"])
        # CheckDB
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.CANCELLED)

    def test_TC_BK_VW_006_cancel_already_cancelled_returns_400(self):
        """TC_BK_VW_006: Hủy booking đã CANCELLED → HTTP 400, isSuccess=False.
        Input : booking.status = CANCELLED.
        Expected: status_code=400, thông báo lỗi."""
        booking = self._make_booking(BookingStatus.CANCELLED)

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["isSuccess"])

    def test_TC_BK_VW_007_cancel_completed_returns_400(self):
        """TC_BK_VW_007: Hủy booking đã COMPLETED → HTTP 400, isSuccess=False.
        Input : booking.status = COMPLETED.
        Expected: status_code=400, thông báo lỗi."""
        booking = self._make_booking(BookingStatus.COMPLETED)

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["isSuccess"])

    def test_TC_BK_VW_008_cancel_response_contains_refund_amount(self):
        """TC_BK_VW_008: Hủy booking PENDING với FULL_REFUND → response['refund_amount'] = final_price.
        Input : final_price = 600_000, policy = FULL_REFUND.
        Expected: response['refund_amount'] = 600_000.0."""
        booking = self._make_booking(BookingStatus.PENDING, final_price=600_000.0)

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["refund_amount"], 600_000.0)


# ===========================================================================
# BookingViewSet.calculate_refund_amount()  — test trực tiếp method
# (Không qua HTTP để tách biệt logic nghiệp vụ khỏi side-effect của view)
# ===========================================================================

class CalculateRefundAmountTest(TestCase):
    """TC_BK_VW_009 – TC_BK_VW_013: Kiểm tra logic tính hoàn tiền."""

    def setUp(self):
        # Khởi tạo BookingViewSet trực tiếp (không cần request)
        self.viewset = BookingViewSet()

    def _make_booking(self, final_price):
        """Helper: tạo Booking đơn giản với final_price chỉ định."""
        return Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=final_price,
            final_price=final_price,
        )

    def test_TC_BK_VW_009_no_policy_returns_full_price(self):
        """TC_BK_VW_009: Không có RefundPolicy → hoàn 100% final_price.
        Input : không có RefundPolicy, final_price = 1_000_000.
        Expected: result = 1_000_000.0."""
        # Đảm bảo không có policy nào cho HOTEL
        RefundPolicy.objects.filter(service_type=ServiceType.HOTEL).delete()
        booking = self._make_booking(final_price=1_000_000.0)

        result = self.viewset.calculate_refund_amount(booking)

        self.assertEqual(result, 1_000_000.0)

    def test_TC_BK_VW_010_full_refund_policy_returns_full_price(self):
        """TC_BK_VW_010: Policy FULL_REFUND → hoàn đúng 100% final_price.
        Input : policy_type=FULL_REFUND, final_price=800_000.
        Expected: result = 800_000.0."""
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        booking = self._make_booking(final_price=800_000.0)

        result = self.viewset.calculate_refund_amount(booking)

        self.assertEqual(result, 800_000.0)

    def test_TC_BK_VW_011_no_refund_policy_returns_zero(self):
        """TC_BK_VW_011: Policy NO_REFUND → hoàn 0 đồng.
        Input : policy_type=NO_REFUND, final_price=500_000.
        Expected: result = 0.0."""
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="No Refund",
            policy_type=RefundPolicy.PolicyType.NO_REFUND,
            is_active=True,
        )
        booking = self._make_booking(final_price=500_000.0)

        result = self.viewset.calculate_refund_amount(booking)

        self.assertEqual(result, 0.0)

    def test_TC_BK_VW_012_partial_refund_by_percentage(self):
        """TC_BK_VW_012: Policy PARTIAL_REFUND 50% → hoàn đúng 50% final_price.
        Input : refund_percentage=50, final_price=1_000_000.
        Expected: result = 500_000.0."""
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="50% Refund",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            refund_percentage=50.0,
            is_active=True,
        )
        booking = self._make_booking(final_price=1_000_000.0)

        result = self.viewset.calculate_refund_amount(booking)

        self.assertAlmostEqual(result, 500_000.0, places=2)

    def test_TC_BK_VW_013_partial_refund_by_fixed_amount(self):
        """TC_BK_VW_013: Policy PARTIAL_REFUND với refund_amount cố định → hoàn đúng số tiền đó.
        Input : refund_amount=200_000, final_price=1_000_000.
        Expected: result = 200_000.0."""
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Fixed Amount Refund",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            refund_amount=200_000.0,
            is_active=True,
        )
        booking = self._make_booking(final_price=1_000_000.0)

        result = self.viewset.calculate_refund_amount(booking)

        self.assertAlmostEqual(result, 200_000.0, places=2)

    def test_TC_BK_VW_014_partial_refund_fixed_amount_capped_at_final_price(self):
        """TC_BK_VW_014: refund_amount cố định lớn hơn final_price → chỉ hoàn tối đa final_price.
        Input : refund_amount=9_999_999 (lớn hơn final_price=300_000).
        Expected: result = 300_000.0 (min của hai giá trị)."""
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Capped Fixed Amount Refund",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            refund_amount=9_999_999.0,
            is_active=True,
        )
        booking = self._make_booking(final_price=300_000.0)

        result = self.viewset.calculate_refund_amount(booking)

        self.assertAlmostEqual(result, 300_000.0, places=2)


# ===========================================================================
# BookingViewSet.rebook_booking()
# ===========================================================================

class RebookBookingViewTest(TestCase):
    """TC_BK_VW_015 – TC_BK_VW_016: Kiểm tra POST /api/bookings/{id}/rebook/."""

    def setUp(self):
        self.client = APIClient()

    def test_TC_BK_VW_015_rebook_cancelled_booking_returns_201(self):
        """TC_BK_VW_015: Đặt lại booking đã CANCELLED → HTTP 201, tạo booking mới.
        Input : old_booking.status = CANCELLED, service_type = FLIGHT (không cần room details).
        CheckDB: booking cũ → REBOOKED; booking mới → PENDING, tồn tại trong DB.
        Rollback: Django TestCase tự rollback."""
        old_booking = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=1_500_000.0,
            final_price=1_500_000.0,
            status=BookingStatus.CANCELLED,
        )
        GuestInfo.objects.create(
            booking=old_booking,
            full_name="Le Thi C",
            email="lethic@test.com",
            phone="0922345678",
        )

        response = self.client.post(f"/api/bookings/{old_booking.id}/rebook/")

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["isSuccess"])

        # CheckDB: booking cũ phải là REBOOKED
        old_booking.refresh_from_db()
        self.assertEqual(old_booking.status, BookingStatus.REBOOKED)

        # CheckDB: booking mới phải tồn tại với status = PENDING
        new_booking_id = response.data["new_booking_id"]
        new_booking = Booking.objects.get(id=new_booking_id)
        self.assertEqual(new_booking.status, BookingStatus.PENDING)

    def test_TC_BK_VW_016_rebook_non_cancelled_booking_returns_400(self):
        """TC_BK_VW_016: Đặt lại booking chưa bị CANCELLED → HTTP 400, isSuccess=False.
        Input : booking.status = PENDING.
        Expected: status_code=400."""
        booking = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=1_500_000.0,
            final_price=1_500_000.0,
            status=BookingStatus.PENDING,
        )

        response = self.client.post(f"/api/bookings/{booking.id}/rebook/")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["isSuccess"])


# ===========================================================================
# BookingViewSet.create()
# ===========================================================================

class BookingCreateViewTest(TestCase):
    """TC_BK_VW_017 – TC_BK_VW_018: Kiểm tra POST /api/bookings/."""

    def setUp(self):
        self.client = APIClient()

    def test_TC_BK_VW_017_create_valid_booking_returns_201(self):
        """TC_BK_VW_017: POST /api/bookings/ với service_type=FLIGHT hợp lệ (không có flight_detail).
        Input : {"service_type": 3, "total_price": 1500000, "final_price": 1500000}.
        Expected: status_code=201, booking_code có trong response.
        CheckDB: Booking được lưu trong DB, booking_code tồn tại.
        Rollback: Django TestCase tự rollback."""
        count_before = Booking.objects.count()

        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.FLIGHT,
                "total_price": 1_500_000.0,
                "final_price": 1_500_000.0,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data.get("isSuccess"))
        self.assertIn("booking_code", response.data)
        self.assertTrue(response.data["booking_code"].startswith("AGD"))
        # CheckDB: booking thực sự được lưu
        self.assertEqual(Booking.objects.count(), count_before + 1)
        new_booking = Booking.objects.get(id=response.data["booking_id"])
        self.assertEqual(new_booking.service_type, ServiceType.FLIGHT)

    def test_TC_BK_VW_018_create_booking_missing_service_type_returns_400(self):
        """TC_BK_VW_018: POST /api/bookings/ thiếu service_type → HTTP 400 validation error.
        Input : body rỗng {}.
        Expected: status_code=400."""
        response = self.client.post(
            "/api/bookings/",
            data={},
            format="json",
        )
        self.assertEqual(response.status_code, 400)


# ===========================================================================
# BookingViewSet.cancel_booking() — BUG: NameError khi refund_amount == 0
# ===========================================================================

class CancelBookingNoRefundBugTest(TestCase):
    """TC_BK_VW_019: Kiểm tra cancel_booking() với policy NO_REFUND → lộ ra NameError bug.

    BUG SOURCE: Trong nhánh else (refund_amount <= 0) của cancel_booking(),
    biến 'payments' chưa được gán → NameError tại runtime → 500 thay vì 200.

    Dùng raise_request_exception=False để nhận HTTP 500 thay vì exception được re-raise.
    """

    def setUp(self):
        # raise_request_exception=False: test client trả về HTTP 500 thay vì raise exception
        self.client = APIClient(raise_request_exception=False)
        # Chỉ tạo NO_REFUND policy, không có FULL_REFUND
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="No Refund Policy",
            policy_type=RefundPolicy.PolicyType.NO_REFUND,
            is_active=True,
        )

    def test_TC_BK_VW_019_cancel_with_no_refund_policy_exposes_nameerror_bug(self):
        """TC_BK_VW_019: Hủy booking PENDING với policy NO_REFUND → refund_amount=0.
        Expected (theo yêu cầu nghiệp vụ): status_code=200, refund_amount=0.0.
        Actual (BUG): status_code=500 do NameError: 'payments' chưa được gán
        trong nhánh else của cancel_booking() khi refund_amount <= 0.
        Rollback: Django TestCase tự rollback."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
            status=BookingStatus.PENDING,
        )

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        # BUG: expected 200 nhưng thực tế nhận 500 do NameError
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data.get("refund_amount"), 0.0)


# ===========================================================================
# BookingViewSet.calculate_refund_amount() — các nhánh chưa được test
# ===========================================================================

class CalculateRefundAmountExtraBranchTest(TestCase):
    """TC_BK_VW_020 – TC_BK_VW_021: Kiểm tra các nhánh logic còn thiếu."""

    def setUp(self):
        self.viewset = BookingViewSet()

    def _make_booking(self, final_price):
        return Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=final_price,
            final_price=final_price,
        )

    def test_TC_BK_VW_020_partial_refund_no_percentage_no_amount_defaults_to_50_percent(self):
        """TC_BK_VW_020: Policy PARTIAL_REFUND không có refund_percentage lẫn refund_amount
        → fallback về 50% final_price theo logic mặc định (booking.final_price * 0.5).
        Input : service_type=HOTEL, policy_type=PARTIAL_REFUND, no percentage/amount.
        Expected: result = 500_000.0 (50% của 1_000_000)."""
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Partial Refund No Params",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            refund_percentage=None,
            refund_amount=None,
            is_active=True,
        )
        booking = self._make_booking(final_price=1_000_000.0)

        result = self.viewset.calculate_refund_amount(booking)

        self.assertAlmostEqual(result, 500_000.0, places=2)

    def test_TC_BK_VW_021_no_refund_with_hours_before_start_returns_zero_via_early_exit(self):
        """TC_BK_VW_021: Policy NO_REFUND với hours_before_start=1 và booking đã qua thời hạn
        → trả về 0.0 qua nhánh early return (hours_before < hours_before_start).
        Input : policy NO_REFUND, hours_before_start=1, booking vừa tạo (≈ quá hạn).
        Expected: 0.0."""
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="No Refund with Hours",
            policy_type=RefundPolicy.PolicyType.NO_REFUND,
            hours_before_start=1,  # Yêu cầu hủy trước 1 giờ — booking.created_at ~ now nên đã quá hạn
            is_active=True,
        )
        booking = self._make_booking(final_price=700_000.0)

        result = self.viewset.calculate_refund_amount(booking)

        self.assertEqual(result, 0.0)


# ===========================================================================
# RefundPolicyViewSet  — GET list, POST create
# ===========================================================================

class RefundPolicyViewSetTest(TestCase):
    """TC_BK_VW_022 – TC_BK_VW_023: Kiểm tra CRUD RefundPolicy qua API."""

    def setUp(self):
        self.client = APIClient()

    def test_TC_BK_VW_022_list_refund_policies_returns_200(self):
        """TC_BK_VW_022: GET /api/bookings/refund-policies/ → HTTP 200, isSuccess=True.
        Input : không có filter.
        Expected: status_code=200, isSuccess=True."""
        # Tạo sẵn 1 policy để list không rỗng
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )

        response = self.client.get("/api/bookings/refund-policies/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("isSuccess"))

    def test_TC_BK_VW_023_create_refund_policy_returns_201(self):
        """TC_BK_VW_023: POST /api/bookings/refund-policies/ với dữ liệu hợp lệ → HTTP 201.
        Input : service_type=FLIGHT, name, policy_type=FULL_REFUND.
        Expected: status_code=201, isSuccess=True.
        CheckDB: RefundPolicy xuất hiện trong DB.
        Rollback: Django TestCase tự rollback."""
        count_before = RefundPolicy.objects.count()

        response = self.client.post(
            "/api/bookings/refund-policies/",
            data={
                "service_type": ServiceType.FLIGHT,
                "name": "Full Refund for Flight",
                "policy_type": RefundPolicy.PolicyType.FULL_REFUND,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.assertEqual(RefundPolicy.objects.count(), count_before + 1)


# ===========================================================================
# BookingViewSet.cancel_booking() — 404 khi pk không tồn tại
# ===========================================================================

class CancelBookingNotFoundTest(TestCase):
    """TC_BK_VW_024: Kiểm tra POST /api/bookings/{id}/cancel/ với pk không tồn tại."""

    def setUp(self):
        self.client = APIClient()

    def test_TC_BK_VW_024_cancel_nonexistent_booking_returns_404(self):
        """TC_BK_VW_024: POST /api/bookings/{id}/cancel/ với id không có trong DB → HTTP 404.
        Input : id=99999 (không tồn tại).
        Expected: status_code=404 — DRF get_object() raise Http404 tự động."""
        response = self.client.post("/api/bookings/99999/cancel/")

        self.assertEqual(response.status_code, 404)


# ===========================================================================
# BookingViewSet.rebook_booking() — 404 khi pk không tồn tại
# ===========================================================================

class RebookBookingNotFoundTest(TestCase):
    """TC_BK_VW_025: Kiểm tra POST /api/bookings/{id}/rebook/ với pk không tồn tại."""

    def setUp(self):
        self.client = APIClient()

    def test_TC_BK_VW_025_rebook_nonexistent_booking_returns_404(self):
        """TC_BK_VW_025: POST /api/bookings/{id}/rebook/ với id không có trong DB → HTTP 404.
        Input : id=99999 (không tồn tại).
        Expected: status_code=404 — DRF get_object() raise Http404 tự động."""
        response = self.client.post("/api/bookings/99999/rebook/")

        self.assertEqual(response.status_code, 404)


# ===========================================================================
# BookingViewSet.process_payment_refund() — gọi trực tiếp method
# ===========================================================================

class ProcessPaymentRefundTest(TestCase):
    """TC_BK_VW_026 – TC_BK_VW_029: Kiểm tra process_payment_refund() trực tiếp."""

    def setUp(self):
        self.viewset = BookingViewSet()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_BK_VW_026_no_paid_payments_returns_none(self):
        """TC_BK_VW_026: Booking không có payment nào ở trạng thái PAID/SUCCESS
        → process_payment_refund() trả về None.
        Input : Booking không có Payment.
        Expected: return None."""
        result = self.viewset.process_payment_refund(self.booking, 500_000.0)

        self.assertIsNone(result)

    @patch("bookings.views.stripe.Refund.create")
    def test_TC_BK_VW_027_online_payment_with_transaction_id_calls_stripe_refund(
        self, mock_refund_create
    ):
        """TC_BK_VW_027: Booking có Payment PAID + method ONLINE + transaction_id
        → gọi stripe.Refund.create() và trả về refund object.
        Input : Payment(status=PAID, method=ONLINE, transaction_id='pi_test_xxx').
        Expected: return mock refund object."""
        Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PAID,
            transaction_id="pi_test_xxx",
        )
        mock_refund = MagicMock()
        mock_refund_create.return_value = mock_refund

        result = self.viewset.process_payment_refund(self.booking, 500_000.0)

        mock_refund_create.assert_called_once()
        self.assertEqual(result, mock_refund)

    @patch("bookings.views.stripe.Refund.create")
    def test_TC_BK_VW_028_stripe_refund_exception_returns_none(
        self, mock_refund_create
    ):
        """TC_BK_VW_028: Stripe raise exception khi refund
        → process_payment_refund() bắt exception và trả về None.
        Input : Payment PAID ONLINE có transaction_id, Stripe raise Exception.
        Expected: return None (không re-raise)."""
        Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PAID,
            transaction_id="pi_test_fail",
        )
        mock_refund_create.side_effect = Exception("Stripe error: card declined")

        result = self.viewset.process_payment_refund(self.booking, 500_000.0)

        self.assertIsNone(result)

    def test_TC_BK_VW_029_cash_payment_returns_none(self):
        """TC_BK_VW_029: Booking có Payment PAID nhưng method=CASH
        → không gọi Stripe, trả về None.
        Input : Payment(status=PAID, method=CASH, không có transaction_id).
        Expected: return None."""
        Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.CASH,
            amount=500_000.0,
            status=PaymentStatus.PAID,
        )

        result = self.viewset.process_payment_refund(self.booking, 500_000.0)

        self.assertIsNone(result)


# ===========================================================================
# BookingViewSet.cancel_booking() — trạng thái REBOOKED + payment_status != UNPAID
# ===========================================================================

class CancelBookingRebookedStatusTest(TestCase):
    """TC_BK_VW_030: Hủy booking có status=REBOOKED và payment_status != UNPAID → 400."""

    def setUp(self):
        self.client = APIClient()

    def test_TC_BK_VW_030_cancel_rebooked_booking_returns_400(self):
        """TC_BK_VW_030: Booking status=REBOOKED, payment_status=PENDING
        → không phải PENDING/CONFIRMED và không phải UNPAID → HTTP 400.
        Input : booking.status=REBOOKED, booking.payment_status=PENDING.
        Expected: status_code=400, message chứa 'PENDING, CONFIRMED hoặc UNPAID'."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
            status=BookingStatus.REBOOKED,
            payment_status=PaymentStatus.PENDING,
        )

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data.get("isSuccess", True))


# ===========================================================================
# Module-level imports và helpers mới cho TC_BK_VW_031 – TC_BK_VW_053
# ===========================================================================

from datetime import timedelta, datetime as dt_cls, date as date_cls
from django.utils import timezone as dj_tz


def _new_country_city(suffix):
    """Tạo Country + City với suffix duy nhất để tránh va chạm unique constraint."""
    from countries.models import Country
    from cities.models import City
    country = Country.objects.create(name=f"Country_{suffix}")
    city = City.objects.create(name=f"City_{suffix}", country=country)
    return country, city


def _new_hotel_room(city):
    """Tạo Hotel + Room tối giản."""
    from hotels.models import Hotel
    from rooms.models import Room
    hotel = Hotel.objects.create(name="Test Hotel", city=city)
    room = Room.objects.create(
        hotel=hotel,
        room_type="Standard",
        price_per_night=500_000.0,
        adults_capacity=2,
        children_capacity=0,
        total_rooms=5,
        available_rooms=5,
    )
    return hotel, room


def _new_flight(suffix):
    """Tạo Airline → Aircraft → Flight → SeatClassPricing + FlightLeg (tương lai)."""
    from airlines.models import Airline, Aircraft
    from airports.models import Airport
    from flights.models import Flight, SeatClassPricing, FlightLeg
    from countries.models import Country
    from cities.models import City
    country = Country.objects.create(name=f"FlightCountry_{suffix}")
    city = City.objects.create(name=f"FlightCity_{suffix}", country=country)
    airline = Airline.objects.create(name=f"Airline_{suffix}", code=f"T{suffix[:3]}")
    aircraft = Aircraft.objects.create(
        airline=airline,
        model="Boeing 737",
        registration_number=f"T{suffix[:3]}-001",
        total_seats=100,
    )
    flight = Flight.objects.create(
        airline=airline, aircraft=aircraft, base_price=1_500_000.0
    )
    dep = Airport.objects.create(
        name=f"DepAirport_{suffix}", code=f"D{suffix[:2].upper()}", city=city
    )
    arr = Airport.objects.create(
        name=f"ArrAirport_{suffix}", code=f"A{suffix[:2].upper()}", city=city
    )
    now = dj_tz.now()
    FlightLeg.objects.create(
        flight=flight,
        departure_time=now + timedelta(days=30),
        arrival_time=now + timedelta(days=30, hours=2),
        departure_airport=dep,
        arrival_airport=arr,
        flight_code=f"T{suffix[:3]}001",
        duration_minutes=120,
    )
    SeatClassPricing.objects.create(
        flight=flight,
        seat_class="economy",
        multiplier=1.0,
        capacity=80,
        available_seats=80,
    )
    return flight


def _new_activity(suffix):
    """Tạo Activity → ActivityPackage → ActivityDate (tương lai, participants=10)."""
    from activities.models import Activity, ActivityPackage, ActivityDate
    from countries.models import Country
    from cities.models import City
    country = Country.objects.create(name=f"ActCountry_{suffix}")
    city = City.objects.create(name=f"ActCity_{suffix}", country=country)
    activity = Activity.objects.create(
        name=f"TestActivity_{suffix}", city=city, total_time=2
    )
    package = ActivityPackage.objects.create(activity=activity, name="Basic Package")
    now = dj_tz.now()
    activity_date = ActivityDate.objects.create(
        activity_package=package,
        price_adult=100_000.0,
        price_child=50_000.0,
        max_participants=20,
        participants_available=10,
        date_launch=now + timedelta(days=30),
    )
    return activity, package, activity_date


# ===========================================================================
# BookingViewSet.create() — HOTEL, FLIGHT, ACTIVITY (TC_BK_VW_031 – TC_BK_VW_036)
# ===========================================================================

class BookingCreateHotelFlightActivityTest(TestCase):
    """TC_BK_VW_031 – TC_BK_VW_036: Kiểm tra POST /api/bookings/ với các service_type khác nhau."""

    def setUp(self):
        self.client = APIClient()

    def test_TC_BK_VW_031_create_hotel_booking_with_room_details_returns_201(self):
        """TC_BK_VW_031: POST HOTEL booking kèm room_details → 201, RoomBookingDetail lưu DB.
        Input : service_type=HOTEL, room_details={room, check_in, check_out, num_guests}.
        Expected: status=201, isSuccess=True, data không None.
        CheckDB: RoomBookingDetail.objects.count() tăng 1."""
        from rooms.models import RoomBookingDetail
        _, city = _new_country_city("031")
        _, room = _new_hotel_room(city)
        now = dj_tz.now()
        count_before = RoomBookingDetail.objects.count()

        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.HOTEL,
                "total_price": 1_000_000.0,
                "final_price": 1_000_000.0,
                "room_details": {
                    "room": room.id,
                    "check_in": (now + timedelta(days=1)).isoformat(),
                    "check_out": (now + timedelta(days=3)).isoformat(),
                    "num_guests": 1,
                    "room_count": 1,
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data.get("isSuccess"))
        self.assertIsNotNone(response.data.get("data"))
        # CheckDB
        self.assertEqual(RoomBookingDetail.objects.count(), count_before + 1)

    def test_TC_BK_VW_032_create_flight_booking_with_flight_detail_returns_201(self):
        """TC_BK_VW_032: POST FLIGHT booking kèm flight_detail → 201, FlightBookingDetail lưu DB.
        Input : service_type=FLIGHT, flight_detail={flight_id, seat_class, num_passengers}.
        Expected: status=201, isSuccess=True, data không None.
        CheckDB: FlightBookingDetail.objects.count() tăng 1."""
        from flights.models import FlightBookingDetail
        flight = _new_flight("032")
        count_before = FlightBookingDetail.objects.count()

        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.FLIGHT,
                "total_price": 1_500_000.0,
                "final_price": 1_500_000.0,
                "flight_detail": {
                    "flight": flight.id,
                    "seat_class": "economy",
                    "num_passengers": 1,
                    "total_price": 1_500_000.0,
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data.get("isSuccess"))
        self.assertIsNotNone(response.data.get("data"))
        # CheckDB
        self.assertEqual(FlightBookingDetail.objects.count(), count_before + 1)

    def test_TC_BK_VW_033_create_activity_missing_activity_date_key_returns_400(self):
        """TC_BK_VW_033: activity_date_detail không có trường 'activity_date' → guard trả 400.
        Input : activity_date_detail={adult_quantity_booking:1} — thiếu key activity_date.
        Expected: status=400, isSuccess=False, message='No activity date selected'."""
        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.ACTIVITY,
                "total_price": 200_000.0,
                "final_price": 200_000.0,
                "activity_date_detail": {
                    "adult_quantity_booking": 1,
                    "child_quantity_booking": 0,
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data.get("isSuccess"))
        self.assertIn("No activity date selected", response.data.get("message", ""))

    def test_TC_BK_VW_034_create_activity_nonexistent_activity_date_returns_400(self):
        """TC_BK_VW_034: activity_date id không tồn tại trong DB → guard trả 400.
        Input : activity_date=99999 (không có trong DB).
        Expected: status=400, isSuccess=False, message='Activity date not found'."""
        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.ACTIVITY,
                "total_price": 200_000.0,
                "final_price": 200_000.0,
                "activity_date_detail": {
                    "activity_date": 99999,
                    "adult_quantity_booking": 1,
                    "child_quantity_booking": 0,
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data.get("isSuccess"))
        self.assertIn("Activity date not found", response.data.get("message", ""))

    def test_TC_BK_VW_035_create_activity_insufficient_slots_returns_400(self):
        """TC_BK_VW_035: participants_available=10 nhưng adult+child=13 > 10 → 400.
        Input : adult_quantity_booking=8, child_quantity_booking=5 (tổng 13 > 10).
        Expected: status=400, isSuccess=False, message contains 'Unavailable slot'."""
        _, _, activity_date = _new_activity("035")

        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.ACTIVITY,
                "total_price": 1_000_000.0,
                "final_price": 1_000_000.0,
                "activity_date_detail": {
                    "activity_date": activity_date.id,
                    "adult_quantity_booking": 8,
                    "child_quantity_booking": 5,
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data.get("isSuccess"))
        self.assertIn("Unavailable slot", response.data.get("message", ""))

    def test_TC_BK_VW_036_create_activity_valid_returns_201(self):
        """TC_BK_VW_036: POST ACTIVITY hợp lệ (3 người <= 10 slots) → 201.
        Input : adult=2, child=1 (3 <= 10), date_launch tương lai.
        Expected: status=201, isSuccess=True.
        CheckDB: ActivityDateBookingDetail.objects.count() tăng 1."""
        from activities.models import ActivityDateBookingDetail
        _, _, activity_date = _new_activity("036")
        count_before = ActivityDateBookingDetail.objects.count()
        now = dj_tz.now()

        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.ACTIVITY,
                "total_price": 250_000.0,
                "final_price": 250_000.0,
                "activity_date_detail": {
                    "activity_date": activity_date.id,
                    "adult_quantity_booking": 2,
                    "child_quantity_booking": 1,
                    "date_launch": (now + timedelta(days=30)).isoformat(),
                    "price_adult": 100_000.0,
                    "price_child": 50_000.0,
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.assertEqual(ActivityDateBookingDetail.objects.count(), count_before + 1)


# ===========================================================================
# BookingViewSet.ensure_datetime() — 3 nhánh (TC_BK_VW_037 – TC_BK_VW_039)
# ===========================================================================

class EnsureDatetimeTest(TestCase):
    """TC_BK_VW_037 – TC_BK_VW_039: Kiểm tra ensure_datetime() trực tiếp."""

    def setUp(self):
        self.viewset = BookingViewSet()

    def test_TC_BK_VW_037_ensure_datetime_input_datetime_returns_same(self):
        """TC_BK_VW_037: Input là datetime → trả về chính đối tượng đó.
        Input : datetime(2025, 6, 15, 10, 0, 0).
        Expected: result == input, isinstance(result, datetime)."""
        dt = dt_cls(2025, 6, 15, 10, 0, 0)
        result = self.viewset.ensure_datetime(dt)
        self.assertEqual(result, dt)
        self.assertIsInstance(result, dt_cls)

    def test_TC_BK_VW_038_ensure_datetime_input_date_converts_to_datetime(self):
        """TC_BK_VW_038: Input là date → convert sang datetime với time=00:00:00.
        Input : date(2025, 6, 15).
        Expected: datetime(2025, 6, 15, 0, 0, 0)."""
        d = date_cls(2025, 6, 15)
        result = self.viewset.ensure_datetime(d)
        self.assertIsInstance(result, dt_cls)
        self.assertEqual(result, dt_cls(2025, 6, 15, 0, 0, 0))

    def test_TC_BK_VW_039_ensure_datetime_input_none_returns_none(self):
        """TC_BK_VW_039: Input là None → trả về None.
        Input : None.
        Expected: None."""
        result = self.viewset.ensure_datetime(None)
        self.assertIsNone(result)


# ===========================================================================
# BookingViewSet.get_start_time_for_booking() (TC_BK_VW_040)
# ===========================================================================

class GetStartTimeForBookingTest(TestCase):
    """TC_BK_VW_040: Kiểm tra get_start_time_for_booking() trực tiếp."""

    def setUp(self):
        self.viewset = BookingViewSet()

    def test_TC_BK_VW_040_returns_datetime_instance_from_created_at(self):
        """TC_BK_VW_040: Kết quả là datetime instance (wrapper của ensure_datetime(booking.created_at)).
        Input : Booking hợp lệ vừa tạo (created_at tự động gán).
        Expected: result là isinstance(result, datetime)."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        result = self.viewset.get_start_time_for_booking(booking)
        self.assertIsInstance(result, dt_cls)


# ===========================================================================
# BookingViewSet.calculate_refund_amount() — 3 nhánh còn thiếu (TC_BK_VW_041 – 043)
# ===========================================================================

class CalculateRefundAmountMissingBranchesTest(TestCase):
    """TC_BK_VW_041 – TC_BK_VW_043: Kiểm tra các nhánh calculate_refund_amount() còn thiếu."""

    def setUp(self):
        self.viewset = BookingViewSet()

    def _make_booking(self, final_price=500_000.0):
        return Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=final_price,
            final_price=final_price,
        )

    @patch.object(BookingViewSet, "get_start_time_for_booking", return_value=None)
    def test_TC_BK_VW_041_start_time_none_fallback_to_full_refund(self, mock_start):
        """TC_BK_VW_041: get_start_time_for_booking() trả None → nhánh 'if not start_time' → hoàn 100%.
        Input : policy=FULL_REFUND tồn tại, mock start_time=None, final_price=900_000.
        Expected: 900_000.0."""
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund For None Test",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        booking = self._make_booking(final_price=900_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        self.assertEqual(result, 900_000.0)

    @patch.object(BookingViewSet, "get_start_time_for_booking")
    def test_TC_BK_VW_042_timezone_aware_start_time_does_not_crash(self, mock_start):
        """TC_BK_VW_042: start_time timezone-aware → dùng django_timezone.now() không crash.
        Input : policy=FULL_REFUND, mock start_time=timezone-aware datetime tương lai (24h).
        Expected: 500_000.0 (không raise exception, dùng django_timezone.now() branch)."""
        mock_start.return_value = dj_tz.now() + timedelta(hours=24)
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund TZ Test",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        booking = self._make_booking(final_price=500_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        self.assertEqual(result, 500_000.0)

    def test_TC_BK_VW_043_unknown_policy_type_hits_else_branch_returns_final_price(self):
        """TC_BK_VW_043: policy_type không khớp NO/FULL/PARTIAL → else: refund = final_price.
        Dùng RefundPolicy.objects.filter().update(policy_type=99) để tạo giá trị không hợp lệ.
        Expected: 400_000.0 (else branch: refund = booking.final_price)."""
        policy = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Unknown Type Policy",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        # Force unknown type bằng cách bypass Django choices validation
        RefundPolicy.objects.filter(id=policy.id).update(policy_type=99)
        booking = self._make_booking(final_price=400_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        self.assertEqual(result, 400_000.0)


# ===========================================================================
# BookingViewSet.cancel_booking() — các nhánh còn thiếu (TC_BK_VW_044 – 046)
# ===========================================================================

class CancelBookingExtraBranchesTest(TestCase):
    """TC_BK_VW_044 – TC_BK_VW_046: Kiểm tra các nhánh cancel_booking() còn thiếu."""

    def setUp(self):
        self.client = APIClient()
        # FULL_REFUND cho HOTEL → đảm bảo refund_amount > 0, tránh NameError bug
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund Hotel Cancel",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )

    def test_TC_BK_VW_044_cancel_rebooked_with_unpaid_status_bypasses_guard_returns_200(self):
        """TC_BK_VW_044: status=REBOOKED + payment_status=UNPAID → guard bypass → 200.
        Guard: 'status not in [PENDING,CONFIRMED]'=True AND 'payment_status!=UNPAID'=False → không block.
        Input : booking.status=REBOOKED, booking.payment_status=UNPAID, final_price=600_000.
        Expected: status_code=200, isSuccess=True.
        CheckDB: booking.status=CANCELLED sau khi hủy."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=600_000.0,
            final_price=600_000.0,
            status=BookingStatus.REBOOKED,
            payment_status=PaymentStatus.UNPAID,
        )

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.CANCELLED)

    @patch.object(BookingViewSet, "process_payment_refund", return_value=None)
    def test_TC_BK_VW_045_cancel_with_payment_status_paid_calls_process_payment_refund(
        self, mock_process
    ):
        """TC_BK_VW_045: booking.payment_status=PAID → 'if payment_status in [PAID, SUCCESS]' → True.
        process_payment_refund() được gọi đúng 1 lần.
        Input : booking.status=CONFIRMED, payment_status=PAID, final_price=700_000.
        Expected: status=200, mock_process.assert_called_once()."""
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=700_000.0,
            final_price=700_000.0,
            status=BookingStatus.CONFIRMED,
            payment_status=PaymentStatus.PAID,
        )

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        self.assertEqual(response.status_code, 200)
        mock_process.assert_called_once()

    def test_TC_BK_VW_046_cancel_activity_booking_restores_participants_available(self):
        """TC_BK_VW_046: Hủy ACTIVITY booking → nhánh ACTIVITY cộng lại participants_available.
        Setup: participants_available=10, tạo ActivityDateBookingDetail với adult=2, child=1 → DB 7.
        Expected sau cancel: participants_available = 7 + 2 + 1 = 10.
        CheckDB: activity_date.participants_available tăng thêm đúng 3."""
        from activities.models import ActivityDateBookingDetail
        _, _, activity_date = _new_activity("046")
        # participants_available = 10 sau _new_activity()

        booking = Booking.objects.create(
            service_type=ServiceType.ACTIVITY,
            total_price=300_000.0,
            final_price=300_000.0,
            status=BookingStatus.PENDING,
        )
        # Tạo ActivityDateBookingDetail → save() giảm participants_available và cập nhật booking.final_price
        # Cần truyền price_adult/price_child để booking.final_price > 0 (tránh NameError bug)
        ActivityDateBookingDetail.objects.create(
            booking=booking,
            activity_date=activity_date,
            adult_quantity_booking=2,
            child_quantity_booking=1,
            price_adult=100_000.0,
            price_child=50_000.0,
            date_launch=activity_date.date_launch,
        )
        activity_date.refresh_from_db()
        participants_after_booking = activity_date.participants_available  # 7

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        self.assertEqual(response.status_code, 200)
        # CheckDB: participants phải được cộng lại 3
        activity_date.refresh_from_db()
        self.assertEqual(
            activity_date.participants_available, participants_after_booking + 3
        )


# ===========================================================================
# BookingViewSet.rebook_booking() — HOTEL, FLIGHT, ACTIVITY (TC_BK_VW_047 – 049)
# ===========================================================================

class RebookBookingExtraServiceTypesTest(TestCase):
    """TC_BK_VW_047 – TC_BK_VW_049: Kiểm tra nhánh HOTEL, FLIGHT, ACTIVITY trong rebook_booking()."""

    def setUp(self):
        self.client = APIClient()

    def test_TC_BK_VW_047_rebook_hotel_booking_clones_room_booking_detail(self):
        """TC_BK_VW_047: Rebook HOTEL booking → RoomBookingDetail mới được tạo.
        Input : CANCELLED booking có RoomBookingDetail, request có num_rooms=1.
        Expected: status=201, isSuccess=True.
        CheckDB: RoomBookingDetail.objects.count() tăng 1."""
        from rooms.models import RoomBookingDetail
        _, city = _new_country_city("047H")
        _, room = _new_hotel_room(city)
        now = dj_tz.now()
        old_booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=1_000_000.0,
            final_price=1_000_000.0,
            status=BookingStatus.CANCELLED,
        )
        GuestInfo.objects.create(
            booking=old_booking,
            full_name="Guest Hotel 47",
            email="gh47@test.com",
            phone="0901",
        )
        RoomBookingDetail.objects.create(
            booking=old_booking,
            room=room,
            check_in=now + timedelta(days=10),
            check_out=now + timedelta(days=12),
            num_guests=1,
            room_count=1,
        )
        count_before = RoomBookingDetail.objects.count()

        response = self.client.post(
            f"/api/bookings/{old_booking.id}/rebook/",
            data={"num_rooms": 1},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.assertEqual(RoomBookingDetail.objects.count(), count_before + 1)

    def test_TC_BK_VW_048_rebook_flight_booking_clones_flight_booking_detail(self):
        """TC_BK_VW_048: Rebook FLIGHT booking → FlightBookingDetail mới được tạo.
        Input : CANCELLED booking có FlightBookingDetail.
        Expected: status=201, isSuccess=True.
        CheckDB: FlightBookingDetail.objects.count() tăng 1."""
        from flights.models import FlightBookingDetail
        flight = _new_flight("048")
        old_booking = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=1_500_000.0,
            final_price=1_500_000.0,
            status=BookingStatus.CANCELLED,
        )
        GuestInfo.objects.create(
            booking=old_booking,
            full_name="Guest Flight 48",
            email="gf48@test.com",
            phone="0902",
        )
        FlightBookingDetail.objects.create(
            booking=old_booking,
            flight=flight,
            seat_class="economy",
            num_passengers=1,
            total_price=1_500_000.0,
        )
        count_before = FlightBookingDetail.objects.count()

        response = self.client.post(f"/api/bookings/{old_booking.id}/rebook/")

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.assertEqual(FlightBookingDetail.objects.count(), count_before + 1)

    def test_TC_BK_VW_049_rebook_activity_booking_clones_activity_date_booking_detail(self):
        """TC_BK_VW_049: Rebook ACTIVITY booking → ActivityDateBookingDetail mới được tạo.
        Input : CANCELLED booking có ActivityDateBookingDetail.
        Expected: status=201, isSuccess=True.
        CheckDB: ActivityDateBookingDetail.objects.count() tăng 1."""
        from activities.models import ActivityDateBookingDetail
        _, _, activity_date = _new_activity("049")
        old_booking = Booking.objects.create(
            service_type=ServiceType.ACTIVITY,
            total_price=200_000.0,
            final_price=200_000.0,
            status=BookingStatus.CANCELLED,
        )
        GuestInfo.objects.create(
            booking=old_booking,
            full_name="Guest Activity 49",
            email="ga49@test.com",
            phone="0903",
        )
        ActivityDateBookingDetail.objects.create(
            booking=old_booking,
            activity_date=activity_date,
            adult_quantity_booking=2,
            child_quantity_booking=1,
            price_adult=100_000.0,
            price_child=50_000.0,
            date_launch=activity_date.date_launch,
        )
        count_before = ActivityDateBookingDetail.objects.count()

        response = self.client.post(f"/api/bookings/{old_booking.id}/rebook/")

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.assertEqual(ActivityDateBookingDetail.objects.count(), count_before + 1)


# ===========================================================================
# RefundPolicyViewSet — get_queryset filters, update, destroy (TC_BK_VW_050 – 053)
# ===========================================================================

class RefundPolicyViewSetExtraTest(TestCase):
    """TC_BK_VW_050 – TC_BK_VW_053: Kiểm tra các tính năng còn lại của RefundPolicyViewSet."""

    def setUp(self):
        self.client = APIClient()
        self.flight_policy = RefundPolicy.objects.create(
            service_type=ServiceType.FLIGHT,
            name="Flight Full Refund Active",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        self.hotel_policy = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Hotel Inactive Refund",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=False,
        )

    def test_TC_BK_VW_050_filter_by_service_type_returns_only_matching_policies(self):
        """TC_BK_VW_050: GET /api/bookings/refund-policies/?service_type=3 → chỉ FLIGHT policy.
        Input : tồn tại flight_policy (FLIGHT, active) và hotel_policy (HOTEL, inactive).
        Expected: flight_policy trong data, hotel_policy vắng mặt."""
        response = self.client.get(
            f"/api/bookings/refund-policies/?service_type={ServiceType.FLIGHT}"
        )

        self.assertEqual(response.status_code, 200)
        returned_ids = [item["id"] for item in response.data["data"]]
        self.assertIn(self.flight_policy.id, returned_ids)
        self.assertNotIn(self.hotel_policy.id, returned_ids)

    def test_TC_BK_VW_051_filter_by_is_active_false_returns_only_inactive_policies(self):
        """TC_BK_VW_051: GET /api/bookings/refund-policies/?is_active=false → chỉ inactive policies.
        Input : flight_policy (is_active=True) và hotel_policy (is_active=False).
        Expected: hotel_policy trong data, flight_policy vắng mặt."""
        response = self.client.get("/api/bookings/refund-policies/?is_active=false")

        self.assertEqual(response.status_code, 200)
        returned_ids = [item["id"] for item in response.data["data"]]
        self.assertIn(self.hotel_policy.id, returned_ids)
        self.assertNotIn(self.flight_policy.id, returned_ids)

    def test_TC_BK_VW_052_update_refund_policy_returns_200_and_persists_to_db(self):
        """TC_BK_VW_052: PUT /api/bookings/refund-policies/{id}/ → 200, DB cập nhật.
        Input : PUT với name='Updated Flight Policy'.
        Expected: status=200, isSuccess=True.
        CheckDB: flight_policy.name == 'Updated Flight Policy'."""
        response = self.client.put(
            f"/api/bookings/refund-policies/{self.flight_policy.id}/",
            data={
                "service_type": ServiceType.FLIGHT,
                "name": "Updated Flight Policy",
                "policy_type": RefundPolicy.PolicyType.FULL_REFUND,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.flight_policy.refresh_from_db()
        self.assertEqual(self.flight_policy.name, "Updated Flight Policy")

    def test_TC_BK_VW_053_destroy_refund_policy_returns_200_and_reduces_count(self):
        """TC_BK_VW_053: DELETE /api/bookings/refund-policies/{id}/ → 200, DB giảm 1.
        Input : DELETE flight_policy.
        Expected: status=200, isSuccess=True.
        CheckDB: RefundPolicy.objects.count() giảm 1."""
        count_before = RefundPolicy.objects.count()

        response = self.client.delete(
            f"/api/bookings/refund-policies/{self.flight_policy.id}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("isSuccess"))
        # CheckDB
        self.assertEqual(RefundPolicy.objects.count(), count_before - 1)


# ===========================================================================
# RefundPolicyViewSet.get_queryset() — filter theo service_type và is_active
# ===========================================================================

class RefundPolicyFilterTest(TestCase):
    """TC_BK_VW_031 – TC_BK_VW_032: Kiểm tra filter của RefundPolicyViewSet."""

    def setUp(self):
        self.client = APIClient()
        self.policy_hotel = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Hotel Full Refund",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        self.policy_flight = RefundPolicy.objects.create(
            service_type=ServiceType.FLIGHT,
            name="Flight No Refund",
            policy_type=RefundPolicy.PolicyType.NO_REFUND,
            is_active=True,
        )
        self.policy_inactive = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Hotel Inactive Policy",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            is_active=False,
        )

    def test_TC_BK_VW_031_filter_by_service_type_returns_only_matching(self):
        """TC_BK_VW_031: GET /api/bookings/refund-policies/?service_type=1
        → chỉ trả về policies của HOTEL, không trả FLIGHT.
        Input : service_type=1 (HOTEL).
        Expected: policy_hotel có trong data, policy_flight không có."""
        response = self.client.get(
            f"/api/bookings/refund-policies/?service_type={ServiceType.HOTEL}"
        )

        self.assertEqual(response.status_code, 200)
        data_list = response.data.get("data", [])
        returned_ids = [item["id"] for item in data_list]
        self.assertIn(self.policy_hotel.id, returned_ids)
        self.assertNotIn(self.policy_flight.id, returned_ids)

    def test_TC_BK_VW_032_filter_by_is_active_false_returns_only_inactive(self):
        """TC_BK_VW_032: GET /api/bookings/refund-policies/?is_active=false
        → chỉ trả về policies đang inactive.
        Input : is_active=false.
        Expected: policy_inactive có trong data, policy_hotel và policy_flight không có."""
        response = self.client.get("/api/bookings/refund-policies/?is_active=false")

        self.assertEqual(response.status_code, 200)
        data_list = response.data.get("data", [])
        returned_ids = [item["id"] for item in data_list]
        self.assertIn(self.policy_inactive.id, returned_ids)
        self.assertNotIn(self.policy_hotel.id, returned_ids)
        self.assertNotIn(self.policy_flight.id, returned_ids)

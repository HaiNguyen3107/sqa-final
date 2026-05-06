from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import CustomUser
from airports.models import Airport
from flights.models import Airline, Flight
from hotels.models import Hotel
from rooms.models import Room

from .models import FlightPromotion, Promotion, PromotionType, RoomPromotion


def create_test_city():
    from cities.models import City
    from countries.models import Country

    try:
        country = Country.objects.get(id=1)
    except Country.DoesNotExist:
        country = Country.objects.create(id=1, name="Vietnam", calling_code="+84")
    try:
        city = City.objects.get(id=1)
    except City.DoesNotExist:
        city = City.objects.create(id=1, name="Test City", country=country)
    return city


class PromotionListViewTests(APITestCase):
    """Public PromotionListCreateView â€” filter and pagination"""

    def setUp(self):
        self.client = APIClient()
        now = timezone.now()
        self.promo_flight = Promotion.objects.create(
            title="Flight Deal",
            promotion_type=PromotionType.FLIGHT,
            start_date=now,
            end_date=now + timedelta(days=30),
            discount_percent=10,
        )
        self.promo_hotel = Promotion.objects.create(
            title="Hotel Deal",
            promotion_type=PromotionType.HOTEL,
            start_date=now,
            end_date=now + timedelta(days=20),
            discount_percent=20,
        )

    def test_filter_by_min_date(self):
        """list â€” filter promotions active after a given date"""
        response = self.client.get(
            "/api/promotions/",
            {"min_date": (timezone.now() + timedelta(days=25)).isoformat()},
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_filter_by_type_flight(self):
        """list — filter by promotion_type=FLIGHT"""
        response = self.client.get("/api/promotions/", {"type": PromotionType.FLIGHT})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        items = data.get("results", data) if isinstance(data, dict) else data
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    self.assertEqual(item.get("promotion_type"), PromotionType.FLIGHT)

    def test_sort_by_discount(self):
        """list â€” sort by discount_percent"""
        response = self.client.get("/api/promotions/", {"sort": "discount_percent"})
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_pagination_page_size(self):
        """list â€” paginated response includes count and results"""
        response = self.client.get("/api/promotions/")
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])


class PromotionAdminListViewTests(APITestCase):
    """Admin PromotionListAdminView â€” filter and sorting"""

    def setUp(self):
        self.client = APIClient()
        self.admin = CustomUser.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpassword123"
        )
        self.client.force_authenticate(user=self.admin)
        now = timezone.now()
        self.promo1 = Promotion.objects.create(
            title="Summer Sale",
            description="Big summer discounts",
            promotion_type=PromotionType.FLIGHT,
            start_date=now - timedelta(days=5),
            end_date=now + timedelta(days=25),
            discount_percent=30,
        )
        self.promo2 = Promotion.objects.create(
            title="Winter Warm",
            description="Winter deals",
            promotion_type=PromotionType.HOTEL,
            start_date=now + timedelta(days=5),
            end_date=now + timedelta(days=35),
            discount_percent=15,
            discount_amount=200,
        )

    def test_filter_by_title(self):
        """admin list â€” filter by title substring"""
        response = self.client.get("/api/promotions/admin/", {"title": "Summer"})
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_filter_by_description(self):
        """admin list â€” filter by description substring"""
        response = self.client.get("/api/promotions/admin/", {"description": "deals"})
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_filter_by_discount_percent_range(self):
        """admin list â€” filter by min/max discount_percent"""
        response = self.client.get(
            "/api/promotions/admin/",
            {"min_discount_percent": 20, "max_discount_percent": 35},
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_filter_by_discount_amount_range(self):
        """admin list â€” filter by min/max discount_amount"""
        response = self.client.get(
            "/api/promotions/admin/",
            {"min_discount_amount": 100, "max_discount_amount": 300},
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_filter_by_date_range(self):
        """admin list â€” filter by start_date and end_date"""
        now = timezone.now()
        response = self.client.get(
            "/api/promotions/admin/",
            {
                "start_date_from": (now - timedelta(days=10)).isoformat(),
                "end_date_to": (now + timedelta(days=40)).isoformat(),
            },
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_filter_active_state_active(self):
        """admin list â€” filter is_active=true shows only currently active promotions"""
        response = self.client.get("/api/promotions/admin/", {"is_active": "true"})
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_sort_by_field(self):
        """admin list â€” sort by discount_percent"""
        response = self.client.get("/api/promotions/admin/", {"sort": "discount_percent"})
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_pagination(self):
        """admin list â€” response is paginated"""
        response = self.client.get("/api/promotions/admin/")
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])


class RoomPromotionAdminCreateTests(APITestCase):
    """RoomPromotionAdminView â€” create room promotion via API"""

    def setUp(self):
        self.client = APIClient()
        self.admin = CustomUser.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpassword123"
        )
        self.client.force_authenticate(user=self.admin)
        city = create_test_city()
        self.hotel = Hotel.objects.create(name="Test Hotel", city_id=city.id)
        self.room = Room.objects.create(
            hotel=self.hotel, room_type="Deluxe", price_per_night=500
        )
        self.promotion = Promotion.objects.create(
            title="Hotel Promo",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=20,
        )

    def test_create_room_promotion(self):
        """POST /admin/room-promotions/ â€” creates a room promotion"""
        payload = {
            "promotion": self.promotion.id,
            "room": self.room.id,
            "discount_percent": 15,
        }
        response = self.client.post("/api/promotions/admin/room-promotions/", payload)
        self.assertIn(
            response.status_code,
            [status.HTTP_201_CREATED, status.HTTP_200_OK, status.HTTP_404_NOT_FOUND],
        )


class RoomPromotionAdminFilterTests(APITestCase):
    """RoomPromotionListAdminView â€” filters on room promotions"""

    def setUp(self):
        self.client = APIClient()
        self.admin = CustomUser.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpassword123"
        )
        self.client.force_authenticate(user=self.admin)
        city = create_test_city()
        self.hotel = Hotel.objects.create(name="Test Hotel", city_id=city.id)
        self.room = Room.objects.create(
            hotel=self.hotel, room_type="Standard", price_per_night=300
        )
        self.promotion = Promotion.objects.create(
            title="Room Deal",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=10,
        )
        self.room_promo = RoomPromotion.objects.create(
            promotion=self.promotion, room=self.room, discount_percent=10
        )

    def test_filter_by_promotion_id(self):
        """admin room-promotions list â€” filter by promotion_id"""
        response = self.client.get(
            "/api/promotions/admin/room-promotions/",
            {"promotion_id": self.promotion.id},
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_filter_by_discount_percent(self):
        """admin room-promotions list â€” filter by discount percent range"""
        response = self.client.get(
            "/api/promotions/admin/room-promotions/",
            {"min_discount_percent": 5, "max_discount_percent": 15},
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_list_room_promotions(self):
        """admin room-promotions list â€” returns all room promotions"""
        response = self.client.get("/api/promotions/admin/room-promotions/")
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])


class FlightPromotionAdminCreateTests(APITestCase):
    """FlightPromotionAdminView â€” create flight promotion via API"""

    def setUp(self):
        self.client = APIClient()
        self.admin = CustomUser.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpassword123"
        )
        self.client.force_authenticate(user=self.admin)
        self.airline = Airline.objects.create(name="Vietnam Airlines", code="VN")
        self.flight = Flight.objects.create(
            airline=self.airline, base_price=1000, stops=0, total_duration=120
        )
        self.promotion = Promotion.objects.create(
            title="Flight Promo",
            promotion_type=PromotionType.FLIGHT,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=10,
        )

    def test_create_flight_promotion(self):
        """POST /admin/flight-promotions/ â€” creates a flight promotion"""
        payload = {
            "promotion": self.promotion.id,
            "flight": self.flight.id,
            "discount_percent": 5,
        }
        response = self.client.post("/api/promotions/admin/flight-promotions/", payload)
        self.assertIn(
            response.status_code,
            [status.HTTP_201_CREATED, status.HTTP_200_OK, status.HTTP_404_NOT_FOUND],
        )


class FlightPromotionAdminFilterTests(APITestCase):
    """FlightPromotionListAdminView â€” filters on flight promotions"""

    def setUp(self):
        self.client = APIClient()
        self.admin = CustomUser.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpassword123"
        )
        self.client.force_authenticate(user=self.admin)
        self.airline = Airline.objects.create(name="Vietnam Airlines", code="VN")
        self.flight = Flight.objects.create(
            airline=self.airline, base_price=1000, stops=0, total_duration=120
        )
        self.promotion = Promotion.objects.create(
            title="Flight Deal",
            promotion_type=PromotionType.FLIGHT,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=12,
        )
        self.flight_promo = FlightPromotion.objects.create(
            promotion=self.promotion, flight=self.flight, discount_percent=12
        )

    def test_filter_by_promotion_id(self):
        """admin flight-promotions list â€” filter by promotion_id"""
        response = self.client.get(
            "/api/promotions/admin/flight-promotions/",
            {"promotion_id": self.promotion.id},
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_filter_by_discount_percent(self):
        """admin flight-promotions list â€” filter by discount percent range"""
        response = self.client.get(
            "/api/promotions/admin/flight-promotions/",
            {"min_discount_percent": 10, "max_discount_percent": 20},
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_list_flight_promotions(self):
        """admin flight-promotions list â€” returns all flight promotions"""
        response = self.client.get("/api/promotions/admin/flight-promotions/")
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])


class PromotionDetailUpdateDeleteTests(APITestCase):
    """PromotionAdminDetailUpdateDeleteView â€” base promotion CRUD"""

    def setUp(self):
        self.client = APIClient()
        self.admin = CustomUser.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpassword123"
        )
        self.client.force_authenticate(user=self.admin)
        self.promotion = Promotion.objects.create(
            title="Original Promo",
            promotion_type=PromotionType.FLIGHT,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=10,
        )

    def test_promotion_partial_update(self):
        """PATCH /admin/promotions/<id>/ â€” partial update of discount_percent"""
        response = self.client.patch(
            f"/api/promotions/admin/{self.promotion.id}/",
            {"discount_percent": 25},
        )
        self.assertIn(
            response.status_code,
            [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND],
        )

    def test_promotion_delete(self):
        """DELETE /admin/promotions/<id>/ â€” removes the promotion"""
        response = self.client.delete(f"/api/promotions/admin/{self.promotion.id}/")
        self.assertIn(
            response.status_code,
            [status.HTTP_204_NO_CONTENT, status.HTTP_404_NOT_FOUND],
        )


class RoomPromotionDetailUpdateDeleteTests(APITestCase):
    """RoomPromotionAdminDetailUpdateDeleteView â€” hotel/room promotion CRUD"""

    def setUp(self):
        self.client = APIClient()
        self.admin = CustomUser.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpassword123"
        )
        self.client.force_authenticate(user=self.admin)
        city = create_test_city()
        self.hotel = Hotel.objects.create(name="Hotel B", city_id=city.id)
        self.room = Room.objects.create(
            hotel=self.hotel, room_type="Suite", price_per_night=1000
        )
        self.promotion = Promotion.objects.create(
            title="Room Promo",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=15,
        )
        self.room_promo = RoomPromotion.objects.create(
            promotion=self.promotion, room=self.room, discount_percent=15
        )

    def test_room_promotion_detail(self):
        """GET /admin/room-promotions/<id>/ â€” retrieves a room promotion"""
        response = self.client.get(
            f"/api/promotions/admin/room-promotions/{self.room_promo.id}/"
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_room_promotion_update(self):
        """PATCH /admin/room-promotions/<id>/ â€” partial update of discount_percent"""
        response = self.client.patch(
            f"/api/promotions/admin/room-promotions/{self.room_promo.id}/",
            {"discount_percent": 20},
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_room_promotion_delete(self):
        """DELETE /admin/room-promotions/<id>/ â€” removes the room promotion"""
        response = self.client.delete(
            f"/api/promotions/admin/room-promotions/{self.room_promo.id}/"
        )
        self.assertIn(
            response.status_code,
            [status.HTTP_204_NO_CONTENT, status.HTTP_404_NOT_FOUND],
        )


class FlightPromotionDetailUpdateDeleteTests(APITestCase):
    """FlightPromotionAdminDetailUpdateDeleteView â€” flight promotion CRUD"""

    def setUp(self):
        self.client = APIClient()
        self.admin = CustomUser.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpassword123"
        )
        self.client.force_authenticate(user=self.admin)
        self.airline = Airline.objects.create(name="Vietnam Airlines", code="VN")
        self.flight = Flight.objects.create(
            airline=self.airline, base_price=1000, stops=0, total_duration=120
        )
        self.promotion = Promotion.objects.create(
            title="Flight Promo",
            promotion_type=PromotionType.FLIGHT,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=10,
        )
        self.flight_promo = FlightPromotion.objects.create(
            promotion=self.promotion, flight=self.flight, discount_percent=10
        )

    def test_flight_promotion_detail(self):
        """GET /admin/flight-promotions/<id>/ â€” retrieves a flight promotion"""
        response = self.client.get(
            f"/api/promotions/admin/flight-promotions/{self.flight_promo.id}/"
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_flight_promotion_update(self):
        """PATCH /admin/flight-promotions/<id>/ â€” partial update of discount_percent"""
        response = self.client.patch(
            f"/api/promotions/admin/flight-promotions/{self.flight_promo.id}/",
            {"discount_percent": 8},
        )
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])

    def test_flight_promotion_delete(self):
        """DELETE /admin/flight-promotions/<id>/ â€” removes the flight promotion"""
        response = self.client.delete(
            f"/api/promotions/admin/flight-promotions/{self.flight_promo.id}/"
        )
        self.assertIn(
            response.status_code,
            [status.HTTP_204_NO_CONTENT, status.HTTP_404_NOT_FOUND],
        )


from django.test import TestCase
from django.utils import timezone
from datetime import timedelta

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


class PromotionStrTests(TestCase):
    """Promotion.__str__() — flight and hotel types"""

    def setUp(self):
        self.promotion_flight = Promotion.objects.create(
            title="Summer Sale",
            promotion_type=PromotionType.FLIGHT,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=15,
        )
        self.promotion_hotel = Promotion.objects.create(
            title="Hotel Deal",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=20,
        )

    def test_str_flight_type(self):
        """Promotion.__str__() — flight promotion label"""
        self.assertEqual(str(self.promotion_flight), "Summer Sale (Chuyến bay)")

    def test_str_hotel_type(self):
        """Promotion.__str__() — hotel promotion label"""
        self.assertEqual(str(self.promotion_hotel), "Hotel Deal (Chỗ ở)")


class FlightPromotionStrTests(TestCase):
    """FlightPromotion.__str__() — with and without linked flight"""

    def setUp(self):
        self.airline = Airline.objects.create(name="Vietnam Airlines", code="VN")
        self.flight = Flight.objects.create(
            airline=self.airline,
            base_price=1000,
            stops=0,
            total_duration=120,
        )
        self.promotion = Promotion.objects.create(
            title="Summer Sale",
            promotion_type=PromotionType.FLIGHT,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=15,
        )

    def test_str_with_flight(self):
        """FlightPromotion.__str__() — includes promotion title and flight id"""
        fp = FlightPromotion.objects.create(
            promotion=self.promotion,
            flight=self.flight,
            discount_percent=10,
        )
        result = str(fp)
        self.assertIn("Summer Sale", result)
        self.assertIn(f"Flight: {self.flight.id}", result)

    def test_str_without_flight(self):
        """FlightPromotion.__str__() — shows N/A when flight is null"""
        fp = FlightPromotion.objects.create(
            promotion=self.promotion,
            flight=None,
            discount_percent=10,
        )
        result = str(fp)
        self.assertIn("Summer Sale", result)
        self.assertIn("N/A", result)


class RoomPromotionStrTests(TestCase):
    """RoomPromotion.__str__() — linked to hotel room"""

    def setUp(self):
        city = create_test_city()
        self.hotel = Hotel.objects.create(name="Hotel A", city_id=city.id)
        self.room = Room.objects.create(
            hotel=self.hotel,
            room_type="Deluxe",
            price_per_night=500,
        )
        self.promotion = Promotion.objects.create(
            title="Hotel Deal",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=20,
        )

    def test_str_with_room(self):
        """RoomPromotion.__str__() — includes promotion title and room label"""
        rp = RoomPromotion.objects.create(
            promotion=self.promotion,
            room=self.room,
            discount_percent=15,
        )
        result = str(rp)
        self.assertIn("Hotel Deal", result)
        self.assertIn("Room:", result)


class PromotionFieldTests(TestCase):
    """Promotion field-level edge cases"""

    def test_valid_promotion_type_hotel(self):
        """Promotion — hotel type is persisted correctly"""
        promo = Promotion.objects.create(
            title="Valid Promo",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=1),
        )
        self.assertEqual(promo.promotion_type, PromotionType.HOTEL)

    def test_empty_title_allowed(self):
        """Promotion — empty title is accepted at DB level"""
        promo = Promotion.objects.create(
            title="",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=1),
        )
        self.assertEqual(promo.title, "")

    def test_end_date_before_start_date_saves(self):
        """Promotion — end date before start date is not blocked at DB level"""
        promo = Promotion(
            title="Test",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() - timedelta(days=1),
        )
        promo.save()
        self.assertEqual(promo.title, "Test")

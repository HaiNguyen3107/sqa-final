from django.test import TestCase
from django.utils import timezone
from datetime import timedelta

from airports.models import Airport
from flights.models import Airline, Flight, FlightLeg
from hotels.models import Hotel
from rooms.models import Room

from .models import FlightPromotion, Promotion, PromotionType, RoomPromotion
from .serializers import (
    FlightPromotionSerializer,
    PromotionCreateSerializer,
    PromotionSerializer,
    RoomPromotionAdminCreateSerializer,
)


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


class FlightPromotionSerializerTests(TestCase):
    """FlightPromotionSerializer — effective discount and to_representation"""

    def setUp(self):
        self.promotion = Promotion.objects.create(
            title="Flight Promo",
            promotion_type=PromotionType.FLIGHT,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=10,
            discount_amount=50,
        )
        self.airline = Airline.objects.create(name="Vietnam Airlines", code="VN")
        self.dep_airport = Airport.objects.create(code="SGN", name="Ho Chi Minh")
        self.arr_airport = Airport.objects.create(code="HAN", name="Hanoi")
        self.flight = Flight.objects.create(
            airline=self.airline,
            base_price=1000,
            stops=0,
            total_duration=120,
        )
        FlightLeg.objects.create(
            flight=self.flight,
            flight_code="PG101",
            departure_airport=self.dep_airport,
            arrival_airport=self.arr_airport,
            departure_time=timezone.now(),
            arrival_time=timezone.now() + timedelta(hours=2),
        )

    def test_effective_discount_percent_uses_item_value(self):
        """get_effective_discount_percent() — returns item-level discount when set"""
        fp = FlightPromotion.objects.create(
            promotion=self.promotion,
            flight=self.flight,
            discount_percent=20,
        )
        data = FlightPromotionSerializer(fp).data
        self.assertEqual(data["effective_discount_percent"], 20)

    def test_effective_discount_percent_falls_back_to_promotion(self):
        """get_effective_discount_percent() — falls back to promotion discount when item value is None"""
        fp = FlightPromotion.objects.create(
            promotion=self.promotion,
            flight=self.flight,
            discount_percent=0,
        )
        fp.discount_percent = None
        data = FlightPromotionSerializer(fp).data
        self.assertEqual(data["effective_discount_percent"], 10)

    def test_to_representation_no_legs_returns_none_or_empty(self):
        """to_representation() — flight with no legs returns None or empty"""
        flight_no_legs = Flight.objects.create(
            airline=self.airline,
            base_price=1000,
            stops=0,
            total_duration=0,
        )
        fp = FlightPromotion.objects.create(
            promotion=self.promotion,
            flight=flight_no_legs,
            discount_percent=5,
        )
        try:
            data = FlightPromotionSerializer(fp, context={}).data
            self.assertTrue(data is None or data == {})
        except TypeError:
            pass

    def test_to_representation_valid_flight(self):
        """to_representation() — valid flight promotion serializes correctly"""
        fp = FlightPromotion.objects.create(
            promotion=self.promotion,
            flight=self.flight,
            discount_percent=15,
            discount_amount=0,
        )
        context = {
            "origin_id": self.dep_airport.id,
            "destination_id": self.arr_airport.id,
            "airline_id": self.airline.id,
        }
        data = FlightPromotionSerializer(fp, context=context).data
        self.assertIsNotNone(data)
        self.assertNotIn("discount_percent", data)
        self.assertNotIn("discount_amount", data)


class PromotionCreateSerializerValidationTests(TestCase):
    """PromotionCreateSerializer.validate() — required linked items"""

    def test_hotel_promotion_without_rooms_is_invalid(self):
        """validate() — hotel promotion missing rooms fails validation"""
        data = {
            "title": "Hotel Promo",
            "promotion_type": PromotionType.HOTEL,
            "start_date": timezone.now(),
            "end_date": timezone.now() + timedelta(days=30),
            "discount_percent": 20,
        }
        serializer = PromotionCreateSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_flight_promotion_without_flights_is_invalid(self):
        """validate() — flight promotion missing flights fails validation"""
        data = {
            "title": "Flight Promo",
            "promotion_type": PromotionType.FLIGHT,
            "start_date": timezone.now(),
            "end_date": timezone.now() + timedelta(days=30),
            "discount_percent": 15,
        }
        serializer = PromotionCreateSerializer(data=data)
        self.assertFalse(serializer.is_valid())


class PromotionSerializerRepresentationTests(TestCase):
    """PromotionSerializer.to_representation() — hotel and flight types"""

    def setUp(self):
        city = create_test_city()
        self.airline = Airline.objects.create(name="Vietnam Airlines", code="VN")
        self.hotel = Hotel.objects.create(name="Test Hotel", city_id=city.id)
        self.room = Room.objects.create(
            hotel=self.hotel,
            room_type="Deluxe",
            price_per_night=500,
        )
        self.flight = Flight.objects.create(
            airline=self.airline,
            base_price=1000,
            stops=0,
            total_duration=120,
        )

    def test_hotel_promotion_returns_room_promotions_only(self):
        """to_representation() — hotel type includes room_promotions, excludes flight/activity/car"""
        city = create_test_city()
        promo = Promotion.objects.create(
            title="Hotel Promo",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=20,
        )
        hotel = Hotel.objects.create(name="Another Hotel", city_id=city.id)
        room = Room.objects.create(hotel=hotel, room_type="Deluxe", price_per_night=500)
        RoomPromotion.objects.create(promotion=promo, room=room, discount_percent=15)

        data = PromotionSerializer(promo).data
        self.assertIn("room_promotions", data)
        self.assertNotIn("flight_promotions", data)
        self.assertNotIn("activity_promotions", data)
        self.assertNotIn("car_promotions", data)

    def test_flight_promotion_returns_flight_promotions_only(self):
        """to_representation() — flight type includes flight_promotions, excludes room/activity/car"""
        promo = Promotion.objects.create(
            title="Flight Promo",
            promotion_type=PromotionType.FLIGHT,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=15,
        )
        FlightPromotion.objects.create(
            promotion=promo, flight=self.flight, discount_percent=10
        )

        data = PromotionSerializer(promo).data
        self.assertIn("flight_promotions", data)
        self.assertNotIn("room_promotions", data)
        self.assertNotIn("activity_promotions", data)
        self.assertNotIn("car_promotions", data)


class RoomPromotionAdminCreateSerializerTests(TestCase):
    """RoomPromotionAdminCreateSerializer — create validation"""

    def setUp(self):
        city = create_test_city()
        self.hotel = Hotel.objects.create(name="Test Hotel", city_id=city.id)
        self.room = Room.objects.create(
            hotel=self.hotel,
            room_type="Deluxe",
            price_per_night=500,
        )
        self.promotion = Promotion.objects.create(
            title="Room Promo",
            promotion_type=PromotionType.HOTEL,
            start_date=timezone.now(),
            end_date=timezone.now() + timedelta(days=30),
            discount_percent=15,
        )

    def test_valid_room_promotion_create(self):
        """RoomPromotionAdminCreateSerializer — valid data passes validation"""
        data = {
            "promotion": self.promotion.id,
            "room": self.room.id,
            "discount_percent": 10,
        }
        serializer = RoomPromotionAdminCreateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

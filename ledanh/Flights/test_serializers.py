from datetime import datetime, timedelta, timezone as dt_timezone
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone

from airlines.models import Airline
from airports.models import Airport
from bookings.constants.service_type import ServiceType
from bookings.models import Booking
from flights.models import Flight, FlightBookingDetail, FlightLeg, SeatClassPricing
from flights.serializers import (
    FlightBookingDetailCreateSerializer,
    FlightGetListSerializer,
    FlightSerializer,
    FlightSimpleSerializer,
    SeatClassPricingSerializer,
)
from promotions.models import FlightPromotion, Promotion


class FlightSerializersTestCase(TestCase):
    def _token(self, prefix="T"):
        return f"{prefix}{uuid4().hex[:8]}"

    def _aware(self, year, month, day, hour, minute=0):
        return datetime(year, month, day, hour, minute, tzinfo=dt_timezone.utc)

    def _make_airline(self, name=None):
        token = self._token("AL")
        return Airline.objects.create(
            name=name if name is not None else f"Airline {token}",
            code=token,
        )

    def _make_airport(self, code=None, name=None):
        token = self._token("AP")
        return Airport.objects.create(
            code=code if code is not None else token,
            name=name if name is not None else f"Airport {token}",
        )

    def _make_flight(self, airline=None, base_price=1000.0):
        airline = airline or self._make_airline()
        return Flight.objects.create(
            airline=airline,
            base_price=base_price,
        )

    def _make_leg(
        self,
        flight,
        departure_airport,
        arrival_airport,
        departure_time,
        arrival_time,
        flight_code=None,
        duration_minutes=0,
    ):
        return FlightLeg.objects.create(
            flight=flight,
            departure_airport=departure_airport,
            arrival_airport=arrival_airport,
            departure_time=departure_time,
            arrival_time=arrival_time,
            flight_code=flight_code or self._token("FC"),
            duration_minutes=duration_minutes,
        )

    def _make_booking(self):
        return Booking.objects.create(service_type=ServiceType.FLIGHT, booking_code="")

    def _make_promotion(self, discount_percent=0.0, discount_amount=0.0, active=True):
        now = timezone.now()
        return Promotion.objects.create(
            title=f"Promo {self._token('PR')}",
            discount_percent=discount_percent,
            discount_amount=discount_amount,
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=1),
            is_active=active,
            promotion_type=2,
        )

    def test_seat_class_pricing_get_price(self):
        flight = self._make_flight(base_price=1000)
        pricing = SeatClassPricing.objects.create(
            flight=flight,
            seat_class="economy",
            multiplier=1.5,
            capacity=10,
            available_seats=10,
        )

        data = SeatClassPricingSerializer(pricing).data
        self.assertEqual(float(data["price"]), 1500.0)

    def test_flight_simple_serializer_departure_and_arrival_time(self):
        flight = self._make_flight()
        a1 = self._make_airport()
        a2 = self._make_airport()
        a3 = self._make_airport()
        self._make_leg(
            flight,
            a2,
            a3,
            self._aware(2026, 4, 14, 11),
            self._aware(2026, 4, 14, 13),
            flight_code="PG102",
        )
        self._make_leg(
            flight,
            a1,
            a2,
            self._aware(2026, 4, 14, 8),
            self._aware(2026, 4, 14, 10),
            flight_code="PG101",
        )

        data = FlightSimpleSerializer(flight).data
        self.assertEqual(data["departure_time"], self._aware(2026, 4, 14, 8))
        self.assertEqual(data["arrival_time"], self._aware(2026, 4, 14, 13))

    def test_flight_simple_serializer_departure_airport(self):
        flight = self._make_flight()
        departure = self._make_airport(code="SGN")
        arrival = self._make_airport(code="HAN")
        self._make_leg(
            flight,
            departure,
            arrival,
            self._aware(2026, 4, 14, 8),
            self._aware(2026, 4, 14, 10),
            flight_code="PG201",
        )

        data = FlightSimpleSerializer(flight).data
        self.assertEqual(data["departure_airport"]["code"], "SGN")

    def test_flight_simple_serializer_arrival_airport(self):
        flight = self._make_flight()
        a1 = self._make_airport(code="SGN")
        a2 = self._make_airport(code="HAN")
        self._make_leg(
            flight,
            a1,
            a2,
            self._aware(2026, 4, 14, 8),
            self._aware(2026, 4, 14, 10),
            flight_code="PG301",
        )

        data = FlightSimpleSerializer(flight).data
        self.assertEqual(data["arrival_airport"]["code"], "HAN")

    def test_flight_get_list_serializer_get_promotion(self):
        flight = self._make_flight()
        promo = self._make_promotion(discount_percent=15, discount_amount=0)
        FlightPromotion.objects.create(
            promotion=promo,
            flight=flight,
            discount_percent=15,
            discount_amount=0,
        )
        data = FlightGetListSerializer(flight).data
        self.assertEqual(data["promotion"]["discount_percent"], 15)

    def test_flight_get_list_serializer_get_has_promotion(self):
        flight = self._make_flight()
        data = FlightGetListSerializer(flight).data
        self.assertFalse(data["has_promotion"])

    def test_flight_serializer_create_with_nested_data(self):
        airline = self._make_airline()
        dep = self._make_airport()
        arr = self._make_airport()
        payload = {
            "airline_id": airline.id,
            "base_price": 1000,
            "baggage_included": True,
            "legs_data": [
                {
                    "departure_time": "2026-04-14T08:00:00Z",
                    "arrival_time": "2026-04-14T10:00:00Z",
                    "departure_airport_id": dep.id,
                    "arrival_airport_id": arr.id,
                    "flight_code": "PG401",
                }
            ],
            "seat_classes_data": [
                {
                    "seat_class": "economy",
                    "multiplier": 1.2,
                    "capacity": 10,
                    "available_seats": 10,
                }
            ],
        }

        serializer = FlightSerializer(data=payload)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        flight = serializer.save()

        self.assertEqual(flight.legs.count(), 1)
        self.assertEqual(flight.seat_classes.count(), 1)
        self.assertEqual(flight.total_duration, 120)
        self.assertEqual(flight.stops, 0)

    def test_flight_serializer_get_departure_time(self):
        flight = self._make_flight()
        a1 = self._make_airport()
        a2 = self._make_airport()
        self._make_leg(
            flight,
            a1,
            a2,
            self._aware(2026, 4, 14, 8),
            self._aware(2026, 4, 14, 10),
            flight_code="PG501",
        )
        data = FlightSerializer(flight).data
        self.assertEqual(data["departure_time"], self._aware(2026, 4, 14, 8))

    def test_flight_serializer_get_arrival_time(self):
        flight = self._make_flight()
        a1 = self._make_airport()
        a2 = self._make_airport()
        self._make_leg(
            flight,
            a1,
            a2,
            self._aware(2026, 4, 14, 8),
            self._aware(2026, 4, 14, 10),
            flight_code="PG601",
        )
        data = FlightSerializer(flight).data
        self.assertEqual(data["arrival_time"], self._aware(2026, 4, 14, 10))

    def test_flight_serializer_get_departure_airport(self):
        flight = self._make_flight()
        dep = self._make_airport(code="DAD")
        arr = self._make_airport(code="HAN")
        self._make_leg(
            flight,
            dep,
            arr,
            self._aware(2026, 4, 14, 8),
            self._aware(2026, 4, 14, 10),
            flight_code="PG701",
        )
        data = FlightSerializer(flight).data
        self.assertEqual(data["departure_airport"]["code"], "DAD")

    def test_flight_serializer_get_arrival_airport(self):
        flight = self._make_flight()
        dep = self._make_airport(code="DAD")
        arr = self._make_airport(code="HAN")
        self._make_leg(
            flight,
            dep,
            arr,
            self._aware(2026, 4, 14, 8),
            self._aware(2026, 4, 14, 10),
            flight_code="PG801",
        )
        data = FlightSerializer(flight).data
        self.assertEqual(data["arrival_airport"]["code"], "HAN")

    def test_flight_serializer_get_promotion_and_has_promotion(self):
        flight = self._make_flight()
        promo = self._make_promotion(discount_percent=20, discount_amount=0)
        FlightPromotion.objects.create(
            promotion=promo,
            flight=flight,
            discount_percent=20,
            discount_amount=0,
        )
        data = FlightSerializer(flight).data
        self.assertEqual(data["promotion"]["discount_percent"], 20)
        self.assertTrue(data["has_promotion"])

    def test_flight_booking_detail_create_serializer_validate_seat_class_not_available(self):
        flight = self._make_flight()
        serializer = FlightBookingDetailCreateSerializer(
            data={
                "flight": flight.id,
                "seat_class": "economy",
                "num_passengers": 1,
                "total_price": 0,
            }
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("Seat class", str(serializer.errors))

    def test_flight_booking_detail_create_serializer_validate_insufficient_seats(self):
        flight = self._make_flight()
        SeatClassPricing.objects.create(
            flight=flight,
            seat_class="economy",
            multiplier=1.0,
            capacity=2,
            available_seats=2,
        )
        serializer = FlightBookingDetailCreateSerializer(
            data={
                "flight": flight.id,
                "seat_class": "economy",
                "num_passengers": 3,
                "total_price": 0,
            }
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("Only 2 seats available", str(serializer.errors))

    def test_flight_booking_detail_create_serializer_validate_departure_in_past(self):
        flight = self._make_flight()
        dep = self._make_airport()
        arr = self._make_airport()
        SeatClassPricing.objects.create(
            flight=flight,
            seat_class="economy",
            multiplier=1.0,
            capacity=10,
            available_seats=10,
        )
        self._make_leg(
            flight,
            dep,
            arr,
            timezone.now() - timedelta(hours=2),
            timezone.now() - timedelta(hours=1),
            flight_code="PG901",
        )
        serializer = FlightBookingDetailCreateSerializer(
            data={
                "flight": flight.id,
                "seat_class": "economy",
                "num_passengers": 1,
                "total_price": 0,
            }
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("departure time is in the past", str(serializer.errors))

    def test_flight_booking_detail_create_serializer_validate_success(self):
        flight = self._make_flight()
        dep = self._make_airport()
        arr = self._make_airport()
        SeatClassPricing.objects.create(
            flight=flight,
            seat_class="economy",
            multiplier=1.0,
            capacity=10,
            available_seats=10,
        )
        self._make_leg(
            flight,
            dep,
            arr,
            timezone.now() + timedelta(hours=2),
            timezone.now() + timedelta(hours=4),
            flight_code="PG1001",
        )
        serializer = FlightBookingDetailCreateSerializer(
            data={
                "flight": flight.id,
                "seat_class": "economy",
                "num_passengers": 1,
                "total_price": 0,
            }
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_flight_simple_serializer_no_legs(self):
        flight = self._make_flight()
        data = FlightSimpleSerializer(flight).data
        self.assertIsNone(data["departure_time"])
        self.assertIsNone(data["arrival_time"])
        self.assertIsNone(data["departure_airport"])
        self.assertIsNone(data["arrival_airport"])

    def test_flight_serializer_no_legs(self):
        flight = self._make_flight()
        data = FlightSerializer(flight).data
        self.assertIsNone(data["departure_time"])
        self.assertIsNone(data["arrival_time"])
        self.assertIsNone(data["departure_airport"])
        self.assertIsNone(data["arrival_airport"])

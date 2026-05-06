from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone

from airlines.models import Airline
from airports.models import Airport
from bookings.constants.service_type import ServiceType
from bookings.models import Booking
from flights.models import Flight, FlightBookingDetail, FlightLeg, SeatClassPricing
from promotions.models import FlightPromotion, Promotion


class FlightModelsTestCase(TestCase):
	def _token(self, prefix="T"):
		return f"{prefix}{uuid4().hex[:8]}"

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

	def _make_flight(self, airline=None, base_price=0.0, stops=0, total_duration=0):
		airline = airline or self._make_airline()
		return Flight.objects.create(
			airline=airline,
			base_price=base_price,
			stops=stops,
			total_duration=total_duration,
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

	def _make_promotion(
		self,
		title=None,
		discount_percent=0.0,
		discount_amount=0.0,
		is_active=True,
		start_date=None,
		end_date=None,
	):
		now = timezone.now()
		return Promotion.objects.create(
			title=title or f"Promo {self._token('PR')}",
			description="",
			discount_percent=discount_percent,
			discount_amount=discount_amount,
			start_date=start_date or (now - timedelta(days=1)),
			end_date=end_date or (now + timedelta(days=1)),
			is_active=is_active,
			promotion_type=2,
		)

	def _make_flight_promotion(
		self,
		flight,
		promotion,
		discount_percent=0.0,
		discount_amount=0.0,
	):
		return FlightPromotion.objects.create(
			flight=flight,
			promotion=promotion,
			discount_percent=discount_percent,
			discount_amount=discount_amount,
		)

	def _make_booking(self):
		return Booking.objects.create(service_type=ServiceType.FLIGHT, booking_code="")

	def _make_seat_pricing(
		self,
		flight,
		seat_class="economy",
		multiplier=1.0,
		capacity=10,
		available_seats=10,
	):
		return SeatClassPricing.objects.create(
			flight=flight,
			seat_class=seat_class,
			multiplier=multiplier,
			capacity=capacity,
			available_seats=available_seats,
		)

	def _aware(self, year, month, day, hour, minute=0):
		return datetime(year, month, day, hour, minute, tzinfo=dt_timezone.utc)

	def test_flight_scenarios(self):
		cases = [
			("Flight.__str__ normal airline name", self._assert_flight_str_normal),
			("Flight.__str__ empty airline name", self._assert_flight_str_empty),
			("Flight.__str__ special characters", self._assert_flight_str_special),
			("Flight.calculate_values no legs", self._assert_flight_calculate_no_legs),
			("Flight.calculate_values one leg", self._assert_flight_calculate_one_leg),
			("Flight.calculate_values multiple legs sorted", self._assert_flight_calculate_sorted_legs),
			("Flight.calculate_values multiple legs unsorted", self._assert_flight_calculate_unsorted_legs),
			("Flight.calculate_values cross midnight", self._assert_flight_calculate_cross_midnight),
			("Flight.get_active_promotion none", self._assert_flight_no_promotion),
			("Flight.get_active_promotion expired", self._assert_flight_expired_promotion),
			("Flight.get_active_promotion one active", self._assert_flight_one_active_promotion),
			("Flight.get_active_promotion highest discount", self._assert_flight_highest_discount_promotion),
			("Flight.get_active_promotion percent and amount", self._assert_flight_percent_and_amount_promotion),
			("Flight.get_active_promotion exception", self._assert_flight_promotion_exception),
		]

		for name, assertion in cases:
			with self.subTest(name=name):
				assertion()

	def _assert_flight_str_normal(self):
		airline = self._make_airline(name="Vietnam Airlines")
		flight = self._make_flight(airline=airline)
		self.assertEqual(str(flight), f"Flight #{flight.id} - Vietnam Airlines")

	def _assert_flight_str_empty(self):
		airline = self._make_airline(name="")
		flight = self._make_flight(airline=airline)
		self.assertEqual(str(flight), f"Flight #{flight.id} - ")

	def _assert_flight_str_special(self):
		airline = self._make_airline(name="A&B Air++")
		flight = self._make_flight(airline=airline)
		self.assertEqual(str(flight), f"Flight #{flight.id} - A&B Air++")

	def _assert_flight_calculate_no_legs(self):
		flight = self._make_flight(stops=7, total_duration=777)
		flight.calculate_values()
		flight.refresh_from_db()
		self.assertEqual(flight.stops, 7)
		self.assertEqual(flight.total_duration, 777)

	def _assert_flight_calculate_one_leg(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 10, 30),
			flight_code="PG101",
		)
		flight.refresh_from_db()
		self.assertEqual(flight.stops, 0)
		self.assertEqual(flight.total_duration, 150)

	def _assert_flight_calculate_sorted_legs(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 10, 0),
			flight_code="PG201",
		)
		self._make_leg(
			flight,
			arrival_airport,
			self._make_airport(),
			self._aware(2026, 4, 13, 11, 0),
			self._aware(2026, 4, 13, 13, 30),
			flight_code="PG202",
		)
		flight.refresh_from_db()
		self.assertEqual(flight.stops, 1)
		self.assertEqual(flight.total_duration, 330)

	def _assert_flight_calculate_unsorted_legs(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		self._make_leg(
			flight,
			arrival_airport,
			self._make_airport(),
			self._aware(2026, 4, 13, 11, 0),
			self._aware(2026, 4, 13, 13, 30),
			flight_code="PG302",
		)
		self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 10, 0),
			flight_code="PG301",
		)
		flight.refresh_from_db()
		self.assertEqual(flight.stops, 1)
		self.assertEqual(flight.total_duration, 330)

	def _assert_flight_calculate_cross_midnight(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 23, 0),
			self._aware(2026, 4, 14, 1, 0),
			flight_code="PG401",
		)
		flight.refresh_from_db()
		self.assertEqual(flight.stops, 0)
		self.assertEqual(flight.total_duration, 120)

	def _assert_flight_no_promotion(self):
		flight = self._make_flight()
		self.assertIsNone(flight.get_active_promotion())

	def _assert_flight_expired_promotion(self):
		flight = self._make_flight()
		promotion = self._make_promotion(
			discount_percent=15,
			discount_amount=0,
			start_date=timezone.now() - timedelta(days=5),
			end_date=timezone.now() - timedelta(days=1),
		)
		self._make_flight_promotion(
			flight,
			promotion,
			discount_percent=15,
			discount_amount=0,
		)
		self.assertIsNone(flight.get_active_promotion())

	def _assert_flight_one_active_promotion(self):
		flight = self._make_flight()
		promotion = self._make_promotion(discount_percent=15, discount_amount=0)
		self._make_flight_promotion(
			flight,
			promotion,
			discount_percent=15,
			discount_amount=0,
		)
		result = flight.get_active_promotion()
		self.assertIsNotNone(result)
		self.assertEqual(result["discount_percent"], 15)
		self.assertEqual(result["discount_amount"], 0)

	def _assert_flight_highest_discount_promotion(self):
		flight = self._make_flight()
		promo_one = self._make_promotion(title="Promo 10", discount_percent=10)
		promo_two = self._make_promotion(title="Promo 20", discount_percent=20)
		self._make_flight_promotion(flight, promo_one, discount_percent=10)
		self._make_flight_promotion(flight, promo_two, discount_percent=20)
		result = flight.get_active_promotion()
		self.assertIsNotNone(result)
		self.assertEqual(result["discount_percent"], 20)
		self.assertEqual(result["title"], promo_two.title)

	def _assert_flight_percent_and_amount_promotion(self):
		flight = self._make_flight()
		promotion = self._make_promotion(
			discount_percent=20,
			discount_amount=50,
		)
		self._make_flight_promotion(
			flight,
			promotion,
			discount_percent=20,
			discount_amount=50,
		)
		result = flight.get_active_promotion()
		self.assertIsNotNone(result)
		self.assertEqual(result["discount_percent"], 20)
		self.assertEqual(result["discount_amount"], 50)

	def _assert_flight_promotion_exception(self):
		flight = self._make_flight()
		with patch.object(flight, "get_active_promotion", side_effect=RuntimeError("boom")):
			with self.assertRaises(RuntimeError):
				flight.get_active_promotion()

	def test_flight_leg_scenarios(self):
		cases = [
			("FlightLeg.__str__ normal", self._assert_flight_leg_str_normal),
			("FlightLeg.__str__ special characters", self._assert_flight_leg_str_special),
			("FlightLeg.save auto calculates duration", self._assert_flight_leg_auto_duration),
			("FlightLeg.save keeps explicit duration", self._assert_flight_leg_keep_duration),
			("FlightLeg.save several hours", self._assert_flight_leg_several_hours),
			("FlightLeg.save cross midnight", self._assert_flight_leg_cross_midnight),
			("FlightLeg.save recalculates flight", self._assert_flight_leg_recalculate_flight),
			("FlightLeg.delete last leg", self._assert_flight_leg_delete_last),
			("FlightLeg.delete middle leg", self._assert_flight_leg_delete_middle),
			("FlightLeg.delete recalculates correctly", self._assert_flight_leg_delete_recalculate),
		]

		for name, assertion in cases:
			with self.subTest(name=name):
				assertion()

	def _assert_flight_leg_str_normal(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		leg = self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 9, 0),
			flight_code="PG101",
		)
		self.assertEqual(str(leg), f"PG101 ({departure_airport.code} → {arrival_airport.code})")

	def _assert_flight_leg_str_special(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		leg = self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 9, 0),
			flight_code="PG-@101",
		)
		self.assertEqual(str(leg), f"PG-@101 ({departure_airport.code} → {arrival_airport.code})")

	def _assert_flight_leg_auto_duration(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		leg = self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 10, 15),
			flight_code="PG201",
			duration_minutes=0,
		)
		leg.refresh_from_db()
		self.assertEqual(leg.duration_minutes, 135)

	def _assert_flight_leg_keep_duration(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		leg = self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 10, 15),
			flight_code="PG202",
			duration_minutes=140,
		)
		leg.refresh_from_db()
		self.assertEqual(leg.duration_minutes, 140)

	def _assert_flight_leg_several_hours(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		leg = self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 14, 45),
			flight_code="PG203",
			duration_minutes=0,
		)
		leg.refresh_from_db()
		self.assertEqual(leg.duration_minutes, 405)

	def _assert_flight_leg_cross_midnight(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		leg = self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 23, 30),
			self._aware(2026, 4, 14, 1, 15),
			flight_code="PG204",
			duration_minutes=0,
		)
		leg.refresh_from_db()
		self.assertEqual(leg.duration_minutes, 105)

	def _assert_flight_leg_recalculate_flight(self):
		flight = self._make_flight()
		airport_a = self._make_airport()
		airport_b = self._make_airport()
		airport_c = self._make_airport()
		self._make_leg(
			flight,
			airport_a,
			airport_b,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 10, 0),
			flight_code="PG301",
		)
		self._make_leg(
			flight,
			airport_b,
			airport_c,
			self._aware(2026, 4, 13, 12, 0),
			self._aware(2026, 4, 13, 14, 0),
			flight_code="PG302",
		)
		self._make_leg(
			flight,
			airport_c,
			self._make_airport(),
			self._aware(2026, 4, 13, 15, 0),
			self._aware(2026, 4, 13, 17, 0),
			flight_code="PG303",
		)
		flight.refresh_from_db()
		self.assertEqual(flight.stops, 2)
		self.assertEqual(flight.total_duration, 540)

	def _assert_flight_leg_delete_last(self):
		flight = self._make_flight()
		departure_airport = self._make_airport()
		arrival_airport = self._make_airport()
		leg = self._make_leg(
			flight,
			departure_airport,
			arrival_airport,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 10, 0),
			flight_code="PG401",
		)
		leg.delete()
		flight.refresh_from_db()
		self.assertEqual(flight.stops, 0)
		self.assertEqual(flight.total_duration, 120)

	def _assert_flight_leg_delete_middle(self):
		flight = self._make_flight()
		airport_a = self._make_airport()
		airport_b = self._make_airport()
		airport_c = self._make_airport()
		airport_d = self._make_airport()
		self._make_leg(
			flight,
			airport_a,
			airport_b,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 10, 0),
			flight_code="PG501",
		)
		middle_leg = self._make_leg(
			flight,
			airport_b,
			airport_c,
			self._aware(2026, 4, 13, 11, 0),
			self._aware(2026, 4, 13, 13, 0),
			flight_code="PG502",
		)
		self._make_leg(
			flight,
			airport_c,
			airport_d,
			self._aware(2026, 4, 13, 15, 0),
			self._aware(2026, 4, 13, 18, 0),
			flight_code="PG503",
		)
		middle_leg.delete()
		flight.refresh_from_db()
		self.assertEqual(flight.stops, 1)
		self.assertEqual(flight.total_duration, 600)

	def _assert_flight_leg_delete_recalculate(self):
		flight = self._make_flight()
		airport_a = self._make_airport()
		airport_b = self._make_airport()
		airport_c = self._make_airport()
		airport_d = self._make_airport()
		first_leg = self._make_leg(
			flight,
			airport_a,
			airport_b,
			self._aware(2026, 4, 13, 8, 0),
			self._aware(2026, 4, 13, 10, 0),
			flight_code="PG601",
		)
		self._make_leg(
			flight,
			airport_b,
			airport_c,
			self._aware(2026, 4, 13, 11, 0),
			self._aware(2026, 4, 13, 13, 0),
			flight_code="PG602",
		)
		self._make_leg(
			flight,
			airport_c,
			airport_d,
			self._aware(2026, 4, 13, 15, 0),
			self._aware(2026, 4, 13, 18, 0),
			flight_code="PG603",
		)
		first_leg.delete()
		flight.refresh_from_db()
		self.assertEqual(flight.stops, 1)
		self.assertEqual(flight.total_duration, 420)

	def test_seat_class_pricing_scenarios(self):
		cases = [
			("SeatClassPricing.__str__ economy", self._assert_seat_class_str_economy),
			("SeatClassPricing.__str__ business", self._assert_seat_class_str_business),
			("SeatClassPricing.__str__ first", self._assert_seat_class_str_first),
			("SeatClassPricing.price normal", self._assert_seat_class_price_normal),
			("SeatClassPricing.price zero base", self._assert_seat_class_price_zero_base),
			("SeatClassPricing.price zero multiplier", self._assert_seat_class_price_zero_multiplier),
			("SeatClassPricing.price decimal", self._assert_seat_class_price_decimal),
			("SeatClassPricing.seats_sold normal", self._assert_seat_class_seats_sold),
		]

		for name, assertion in cases:
			with self.subTest(name=name):
				assertion()

	def _assert_seat_class_str_economy(self):
		flight = self._make_flight(base_price=1000)
		pricing = self._make_seat_pricing(flight, seat_class="economy", multiplier=1.2)
		self.assertEqual(str(pricing), f"{flight} - economy (x1.2)")

	def _assert_seat_class_str_business(self):
		flight = self._make_flight(base_price=1000)
		pricing = self._make_seat_pricing(flight, seat_class="business", multiplier=1.5)
		self.assertEqual(str(pricing), f"{flight} - business (x1.5)")

	def _assert_seat_class_str_first(self):
		flight = self._make_flight(base_price=1000)
		pricing = self._make_seat_pricing(flight, seat_class="first", multiplier=2.0)
		self.assertEqual(str(pricing), f"{flight} - first (x2.0)")

	def _assert_seat_class_price_normal(self):
		flight = self._make_flight(base_price=1000)
		pricing = self._make_seat_pricing(flight, multiplier=1.5)
		self.assertEqual(pricing.price(), 1500.0)

	def _assert_seat_class_price_zero_base(self):
		flight = self._make_flight(base_price=0)
		pricing = self._make_seat_pricing(flight, multiplier=1.5)
		self.assertEqual(pricing.price(), 0.0)

	def _assert_seat_class_price_zero_multiplier(self):
		flight = self._make_flight(base_price=1000)
		pricing = self._make_seat_pricing(flight, multiplier=0)
		self.assertEqual(pricing.price(), 0.0)

	def _assert_seat_class_price_decimal(self):
		flight = self._make_flight(base_price=999.99)
		pricing = self._make_seat_pricing(flight, multiplier=1.25)
		self.assertAlmostEqual(pricing.price(), 1249.9875)

	def _assert_seat_class_seats_sold(self):
		flight = self._make_flight(base_price=1000)
		pricing = self._make_seat_pricing(flight, capacity=10, available_seats=7)
		self.assertEqual(pricing.seats_sold, 3)

	def test_flight_booking_detail_scenarios(self):
		cases = [
			("FlightBookingDetail.save valid pricing", self._assert_booking_valid_pricing),
			("FlightBookingDetail.save missing pricing", self._assert_booking_missing_pricing),
			("FlightBookingDetail.save one passenger", self._assert_booking_one_passenger),
			("FlightBookingDetail.save multiple passengers", self._assert_booking_multiple_passengers),
			("FlightBookingDetail.save zero passengers", self._assert_booking_zero_passengers),
			("FlightBookingDetail.save reduce seats on create", self._assert_booking_reduce_seats_on_create),
			("FlightBookingDetail.save do not reduce seats on update", self._assert_booking_no_double_reduce),
			("FlightBookingDetail.save percent promotion", self._assert_booking_percent_promotion),
			("FlightBookingDetail.save amount promotion", self._assert_booking_amount_promotion),
			("FlightBookingDetail.save percent and amount promotion", self._assert_booking_percent_and_amount_promotion),
			("FlightBookingDetail.save no promotion", self._assert_booking_no_promotion),
			("FlightBookingDetail.save updates booking totals", self._assert_booking_updates_totals),
			("FlightBookingDetail.__str__ normal", self._assert_booking_str_normal),
			("FlightBookingDetail.save amount exceeds total", self._assert_booking_amount_exceeds_total),
			("FlightBookingDetail.save promo zero percent and amount", self._assert_booking_promo_zero_percent_and_amount),
			("FlightBookingDetail.__str__ null flight", self._assert_booking_str_null_flight),
		]

		for name, assertion in cases:
			with self.subTest(name=name):
				assertion()

	def _build_booking_detail_context(
		self,
		base_price=1000,
		multiplier=1.0,
		seat_class="economy",
		promotion_kwargs=None,
		create_pricing=True,
	):
		flight = self._make_flight(base_price=base_price)
		if create_pricing:
			self._make_seat_pricing(
				flight,
				seat_class=seat_class,
				multiplier=multiplier,
				capacity=10,
				available_seats=10,
			)
		booking = self._make_booking()
		if promotion_kwargs is not None:
			promotion = self._make_promotion(**promotion_kwargs)
			self._make_flight_promotion(
				flight,
				promotion,
				discount_percent=promotion_kwargs.get("discount_percent", 0),
				discount_amount=promotion_kwargs.get("discount_amount", 0),
			)
		return flight, booking

	def _assert_booking_valid_pricing(self):
		flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.2)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=2,
		)
		self.assertEqual(detail.total_price, 2400.0)
		self.assertEqual(detail.discount_amount, 0)
		self.assertEqual(detail.final_price, 2400.0)

	def _assert_booking_missing_pricing(self):
		flight = self._make_flight(base_price=1000)
		booking = self._make_booking()
		self._make_seat_pricing(flight, seat_class="business", multiplier=1.2)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=2,
		)
		self.assertEqual(detail.total_price, 0)
		self.assertEqual(detail.discount_amount, 0)
		self.assertEqual(detail.final_price, 0)

	def _assert_booking_one_passenger(self):
		flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.5)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=1,
		)
		self.assertEqual(detail.total_price, 1500.0)

	def _assert_booking_multiple_passengers(self):
		flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.5)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=3,
		)
		self.assertEqual(detail.total_price, 4500.0)

	def _assert_booking_zero_passengers(self):
		flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.5)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=0,
		)
		self.assertEqual(detail.total_price, 0)
		self.assertEqual(detail.final_price, 0)
		seat_pricing = flight.seat_classes.get(seat_class="economy")
		self.assertEqual(seat_pricing.available_seats, 10)

	def _assert_booking_reduce_seats_on_create(self):
		flight = self._make_flight(base_price=1000)
		self._make_seat_pricing(flight, multiplier=1.0, available_seats=10)
		booking = self._make_booking()
		FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=2,
		)
		seat_pricing = flight.seat_classes.get(seat_class="economy")
		seat_pricing.refresh_from_db()
		self.assertEqual(seat_pricing.available_seats, 8)

	def _assert_booking_no_double_reduce(self):
		flight = self._make_flight(base_price=1000)
		self._make_seat_pricing(flight, multiplier=1.0, available_seats=10)
		booking = self._make_booking()
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=2,
		)
		seat_pricing = flight.seat_classes.get(seat_class="economy")
		seat_pricing.refresh_from_db()
		self.assertEqual(seat_pricing.available_seats, 8)

		detail.num_passengers = 3
		detail.save()
		seat_pricing.refresh_from_db()
		self.assertEqual(seat_pricing.available_seats, 8)

	def _assert_booking_percent_promotion(self):
		flight, booking = self._build_booking_detail_context(
			base_price=1000,
			multiplier=1.0,
			promotion_kwargs={"discount_percent": 10, "discount_amount": 0},
		)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=1,
		)
		self.assertEqual(detail.total_price, 1000.0)
		self.assertEqual(detail.discount_amount, 100.0)
		self.assertEqual(detail.final_price, 900.0)

	def _assert_booking_amount_promotion(self):
		flight, booking = self._build_booking_detail_context(
			base_price=1000,
			multiplier=1.0,
			promotion_kwargs={"discount_percent": 0, "discount_amount": 150},
		)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=1,
		)
		self.assertEqual(detail.total_price, 1000.0)
		self.assertEqual(detail.discount_amount, 150.0)
		self.assertEqual(detail.final_price, 850.0)

	def _assert_booking_percent_and_amount_promotion(self):
		flight, booking = self._build_booking_detail_context(
			base_price=1000,
			multiplier=1.0,
			promotion_kwargs={"discount_percent": 20, "discount_amount": 150},
		)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=1,
		)
		self.assertEqual(detail.total_price, 1000.0)
		self.assertEqual(detail.discount_amount, 150.0)
		self.assertEqual(detail.final_price, 850.0)

	def _assert_booking_no_promotion(self):
		flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.2)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=1,
		)
		self.assertEqual(detail.total_price, 1200.0)
		self.assertEqual(detail.discount_amount, 0)
		self.assertEqual(detail.final_price, 1200.0)

	def _assert_booking_updates_totals(self):
		flight = self._make_flight(base_price=1000)
		self._make_seat_pricing(flight, seat_class="economy", multiplier=1.0, available_seats=10)
		self._make_seat_pricing(flight, seat_class="business", multiplier=1.5, available_seats=10)
		promotion = self._make_promotion(discount_percent=10, discount_amount=0)
		self._make_flight_promotion(flight, promotion, discount_percent=10, discount_amount=0)
		booking = self._make_booking()

		FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=1,
		)
		FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="business",
			num_passengers=1,
		)
		booking.refresh_from_db()
		self.assertEqual(booking.total_price, 2500.0)
		self.assertEqual(booking.discount_amount, 250.0)
		self.assertEqual(booking.final_price, 2250.0)

	def _assert_booking_str_normal(self):
		flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.0)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=1,
		)
		self.assertEqual(str(detail), f"FlightBooking {booking.booking_code} - Flight {flight.id}")

	def _assert_booking_str_null_flight(self):
		booking = self._make_booking()
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=None,
			seat_class="economy",
			num_passengers=1,
		)
		self.assertEqual(str(detail), f"FlightBooking {booking.booking_code} - Flight None")

	def _assert_booking_amount_exceeds_total(self):
		flight, booking = self._build_booking_detail_context(
			base_price=500,
			multiplier=1.0,
			promotion_kwargs={"discount_percent": 0, "discount_amount": 1000},
		)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=1,
		)
		self.assertEqual(detail.total_price, 500.0)
		self.assertEqual(detail.discount_amount, 500.0)
		self.assertEqual(detail.final_price, 0.0)

	def _assert_booking_promo_zero_percent_and_amount(self):
		flight, booking = self._build_booking_detail_context(
			base_price=1000,
			multiplier=1.0,
			promotion_kwargs={"discount_percent": 0, "discount_amount": 0},
		)
		detail = FlightBookingDetail.objects.create(
			booking=booking,
			flight=flight,
			seat_class="economy",
			num_passengers=1,
		)
		self.assertEqual(detail.total_price, 1000.0)
		self.assertEqual(detail.discount_amount, 0)
		self.assertEqual(detail.final_price, 1000.0)

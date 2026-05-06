from datetime import datetime, timedelta, timezone as dt_timezone
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from airlines.models import Airline
from airports.models import Airport
from flights.models import Flight, FlightLeg, SeatClassPricing
from flights.views import FlightLegViewSet, FlightListView, FlightViewSet, SeatClassPricingViewSet


class FlightViewsTestCase(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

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

    def _make_flight(self, airline=None, base_price=1000, baggage=False, stops=0):
        airline = airline or self._make_airline()
        return Flight.objects.create(
            airline=airline,
            base_price=base_price,
            baggage_included=baggage,
            stops=stops,
        )

    def _make_leg(self, flight, dep, arr, dep_time, arr_time, code=None):
        return FlightLeg.objects.create(
            flight=flight,
            departure_airport=dep,
            arrival_airport=arr,
            departure_time=dep_time,
            arrival_time=arr_time,
            flight_code=code or self._token("FC"),
            duration_minutes=0,
        )

    def test_flight_list_view_filters_by_airline(self):
        airline_1 = self._make_airline(name="A1")
        airline_2 = self._make_airline(name="A2")
        flight_1 = self._make_flight(airline=airline_1)
        self._make_flight(airline=airline_2)

        req = self.factory.get(f"/flights/list/?airline_id={flight_1.airline_id}")
        resp = FlightListView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["meta"]["totalItems"], 1)

    def test_flight_list_view_sorts_by_base_price_desc(self):
        self._make_flight(base_price=100)
        self._make_flight(base_price=200)

        req = self.factory.get("/flights/list/?sort=base_price-desc")
        resp = FlightListView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(resp.data["data"][0]["base_price"], resp.data["data"][1]["base_price"])

    def test_flight_viewset_get_queryset_filters_baggage(self):
        self._make_flight(baggage=True)
        self._make_flight(baggage=False)

        req = self.factory.get("/flights/?baggageIncluded=true")
        view = FlightViewSet()
        view.request = Request(req)
        queryset = view.get_queryset()

        self.assertEqual(queryset.count(), 1)
        self.assertTrue(queryset.first().baggage_included)

    def test_flight_viewset_get_queryset_filters_by_airline(self):
        airline = self._make_airline(name="Main")
        self._make_flight(airline=airline)
        self._make_flight()

        req = self.factory.get(f"/flights/?airline={airline.id}")
        view = FlightViewSet()
        view.request = Request(req)
        queryset = view.get_queryset()

        self.assertEqual(queryset.count(), 1)
        self.assertEqual(queryset.first().airline_id, airline.id)

    def test_flight_viewset_get_queryset_filters_stops(self):
        self._make_flight(stops=0)
        self._make_flight(stops=2)

        req = self.factory.get("/flights/?stops%5B%5D=%3E2")
        view = FlightViewSet()
        view.request = Request(req)
        queryset = view.get_queryset()

        self.assertEqual(queryset.count(), 1)
        self.assertGreaterEqual(queryset.first().stops, 2)

    def test_flight_viewset_get_queryset_filters_seat_class(self):
        f1 = self._make_flight()
        f2 = self._make_flight()
        SeatClassPricing.objects.create(
            flight=f1,
            seat_class="economy",
            multiplier=1.0,
            capacity=10,
            available_seats=10,
        )
        SeatClassPricing.objects.create(
            flight=f2,
            seat_class="business",
            multiplier=1.0,
            capacity=10,
            available_seats=10,
        )

        req = self.factory.get("/flights/?seatClass=economy")
        view = FlightViewSet()
        view.request = Request(req)
        queryset = view.get_queryset()

        self.assertEqual(queryset.count(), 1)
        self.assertEqual(queryset.first().id, f1.id)

    def test_flight_viewset_get_queryset_filters_max_duration_and_price(self):
        f1 = self._make_flight(base_price=100)
        f2 = self._make_flight(base_price=500)
        f1.total_duration = 120
        f2.total_duration = 400
        f1.save(update_fields=["total_duration"])
        f2.save(update_fields=["total_duration"])

        req = self.factory.get("/flights/?maxDuration=200&maxPrice=200")
        view = FlightViewSet()
        view.request = Request(req)
        queryset = view.get_queryset()

        self.assertEqual(queryset.count(), 1)
        self.assertEqual(queryset.first().id, f1.id)

    def test_flight_viewset_list_filters_origin_and_destination(self):
        dep = self._make_airport(code="SGN")
        arr = self._make_airport(code="HAN")
        other = self._make_airport(code="DAD")
        f1 = self._make_flight()
        f2 = self._make_flight()
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 10))
        self._make_leg(f2, other, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 10))

        view = FlightViewSet.as_view({"get": "list"})
        req = self.factory.get(f"/flights/?origin={dep.id}&destination={arr.id}")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["meta"]["totalItems"], 1)

    def test_flight_viewset_list_sort_by_price_desc(self):
        dep = self._make_airport()
        arr = self._make_airport()
        f1 = self._make_flight(base_price=100)
        f2 = self._make_flight(base_price=300)
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 9))
        self._make_leg(f2, dep, arr, self._aware(2026, 4, 14, 10), self._aware(2026, 4, 14, 11))

        view = FlightViewSet.as_view({"get": "list"})
        req = self.factory.get("/flights/?sortBy=price_desc")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(resp.data["data"][0]["base_price"], resp.data["data"][1]["base_price"])

    def test_flight_viewset_get_serializer_context(self):
        req = self.factory.get("/flights/?origin=1&destination=2&departureDate=2026-04-14&seatClass=economy&airline=3&stops=1")
        view = FlightViewSet()
        view.request = Request(req)
        view.args = ()
        view.kwargs = {}
        view.format_kwarg = None
        ctx = view.get_serializer_context()

        self.assertEqual(ctx["origin"], "1")
        self.assertEqual(ctx["destination"], "2")
        self.assertEqual(ctx["departureDate"], "2026-04-14")
        self.assertEqual(ctx["seatClass"], "economy")
        self.assertEqual(ctx["airline"], "3")
        self.assertEqual(ctx["stops"], "1")

    def test_flight_leg_viewset_get_serializer_class(self):
        view = FlightLegViewSet()
        view.action = "list"
        self.assertEqual(view.get_serializer_class().__name__, "FlightLegGetListSerializer")
        view.action = "create"
        self.assertEqual(view.get_serializer_class().__name__, "FlightLegSerializer")

    def test_flight_leg_viewset_get_queryset_filter_by_flight(self):
        f1 = self._make_flight()
        f2 = self._make_flight()
        dep = self._make_airport()
        arr = self._make_airport()
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 10))
        self._make_leg(f2, dep, arr, self._aware(2026, 4, 14, 11), self._aware(2026, 4, 14, 13))

        req = self.factory.get(f"/flight-legs/?flight_id={f1.id}")
        view = FlightLegViewSet()
        view.request = Request(req)
        queryset = view.get_queryset()

        self.assertEqual(queryset.count(), 1)
        self.assertEqual(queryset.first().flight_id, f1.id)

    def test_flight_leg_viewset_list_success(self):
        f1 = self._make_flight()
        dep = self._make_airport()
        arr = self._make_airport()
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 10))

        view = FlightLegViewSet.as_view({"get": "list"})
        req = self.factory.get("/flight-legs/")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["isSuccess"])

    def test_seat_class_viewset_get_serializer_class(self):
        view = SeatClassPricingViewSet()
        view.action = "retrieve"
        self.assertEqual(view.get_serializer_class().__name__, "SeatClassPricingGetListSerializer")
        view.action = "update"
        self.assertEqual(view.get_serializer_class().__name__, "SeatClassPricingSerializer")

    def test_seat_class_viewset_get_queryset_filter_by_flight(self):
        f1 = self._make_flight()
        f2 = self._make_flight()
        SeatClassPricing.objects.create(flight=f1, seat_class="economy", multiplier=1, capacity=10, available_seats=10)
        SeatClassPricing.objects.create(flight=f2, seat_class="economy", multiplier=1, capacity=10, available_seats=10)

        req = self.factory.get(f"/seat-classes/?flight_id={f1.id}")
        view = SeatClassPricingViewSet()
        view.request = Request(req)
        queryset = view.get_queryset()

        self.assertEqual(queryset.count(), 1)
        self.assertEqual(queryset.first().flight_id, f1.id)

    def test_seat_class_viewset_list_success(self):
        flight = self._make_flight()
        SeatClassPricing.objects.create(flight=flight, seat_class="economy", multiplier=1, capacity=10, available_seats=10)

        view = SeatClassPricingViewSet.as_view({"get": "list"})
        req = self.factory.get("/seat-classes/")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["isSuccess"])

    # ── FlightViewSet.list: date/hour filters ──

    def test_flight_viewset_list_filter_departure_date(self):
        dep = self._make_airport()
        arr = self._make_airport()
        f1 = self._make_flight()
        f2 = self._make_flight()
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 10))
        self._make_leg(f2, dep, arr, self._aware(2026, 4, 15, 8), self._aware(2026, 4, 15, 10))

        view = FlightViewSet.as_view({"get": "list"})
        req = self.factory.get("/flights/?departureDate=2026-04-14")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["meta"]["totalItems"], 1)

    def test_flight_viewset_list_filter_departure_hour(self):
        dep = self._make_airport()
        arr = self._make_airport()
        f1 = self._make_flight()
        f2 = self._make_flight()
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 10))
        self._make_leg(f2, dep, arr, self._aware(2026, 4, 14, 12), self._aware(2026, 4, 14, 14))

        view = FlightViewSet.as_view({"get": "list"})
        req = self.factory.get("/flights/?departureHour=10")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["meta"]["totalItems"], 1)

    def test_flight_viewset_list_filter_arrival_hour(self):
        dep = self._make_airport()
        arr = self._make_airport()
        f1 = self._make_flight()
        f2 = self._make_flight()
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 10))
        self._make_leg(f2, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 14))

        view = FlightViewSet.as_view({"get": "list"})
        req = self.factory.get("/flights/?arrivalHour=12")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["meta"]["totalItems"], 1)

    # ── FlightViewSet.list: additional sort options ──

    def test_flight_viewset_list_sort_by_price_asc(self):
        dep = self._make_airport()
        arr = self._make_airport()
        f1 = self._make_flight(base_price=300)
        f2 = self._make_flight(base_price=100)
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 9))
        self._make_leg(f2, dep, arr, self._aware(2026, 4, 14, 10), self._aware(2026, 4, 14, 11))

        view = FlightViewSet.as_view({"get": "list"})
        req = self.factory.get("/flights/?sortBy=price_asc")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertLessEqual(resp.data["data"][0]["base_price"], resp.data["data"][1]["base_price"])

    def test_flight_viewset_list_sort_by_duration_asc(self):
        dep = self._make_airport()
        arr = self._make_airport()
        f1 = self._make_flight()
        f2 = self._make_flight()
        f1.total_duration = 300
        f2.total_duration = 100
        f1.save(update_fields=["total_duration"])
        f2.save(update_fields=["total_duration"])
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 9))
        self._make_leg(f2, dep, arr, self._aware(2026, 4, 14, 10), self._aware(2026, 4, 14, 11))

        view = FlightViewSet.as_view({"get": "list"})
        req = self.factory.get("/flights/?sortBy=duration_asc")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertLessEqual(resp.data["data"][0]["total_duration"], resp.data["data"][1]["total_duration"])

    def test_flight_viewset_list_sort_by_duration_desc(self):
        dep = self._make_airport()
        arr = self._make_airport()
        f1 = self._make_flight()
        f2 = self._make_flight()
        f1.total_duration = 100
        f2.total_duration = 300
        f1.save(update_fields=["total_duration"])
        f2.save(update_fields=["total_duration"])
        self._make_leg(f1, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 9))
        self._make_leg(f2, dep, arr, self._aware(2026, 4, 14, 10), self._aware(2026, 4, 14, 11))

        view = FlightViewSet.as_view({"get": "list"})
        req = self.factory.get("/flights/?sortBy=duration_desc")
        resp = view(req)

        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(resp.data["data"][0]["total_duration"], resp.data["data"][1]["total_duration"])

    # ── FlightViewSet CRUD ──

    def test_flight_viewset_retrieve(self):
        flight = self._make_flight()
        view = FlightViewSet.as_view({"get": "retrieve"})
        req = self.factory.get(f"/flights/{flight.id}/")
        resp = view(req, pk=flight.id)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["isSuccess"])
        self.assertEqual(resp.data["data"]["id"], flight.id)

    def test_flight_viewset_create_valid(self):
        airline = self._make_airline()
        view = FlightViewSet.as_view({"post": "create"})
        req = self.factory.post(
            "/flights/",
            {
                "airline_id": airline.id,
                "base_price": 500,
                "baggage_included": True,
            },
            format="json",
        )
        resp = view(req)

        self.assertEqual(resp.status_code, 201)
        self.assertTrue(resp.data["isSuccess"])

    def test_flight_viewset_create_invalid(self):
        view = FlightViewSet.as_view({"post": "create"})
        req = self.factory.post("/flights/", {}, format="json")
        resp = view(req)

        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.data["isSuccess"])

    def test_flight_viewset_update(self):
        airline = self._make_airline()
        flight = self._make_flight(airline=airline, base_price=500)
        view = FlightViewSet.as_view({"put": "update"})
        req = self.factory.put(
            f"/flights/{flight.id}/",
            {
                "airline_id": airline.id,
                "base_price": 999,
                "baggage_included": False,
            },
            format="json",
        )
        resp = view(req, pk=flight.id)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["isSuccess"])
        self.assertEqual(resp.data["data"]["base_price"], 999)

    def test_flight_viewset_destroy(self):
        flight = self._make_flight()
        view = FlightViewSet.as_view({"delete": "destroy"})
        req = self.factory.delete(f"/flights/{flight.id}/")
        resp = view(req, pk=flight.id)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["isSuccess"])
        self.assertFalse(Flight.objects.filter(id=flight.id).exists())

    # ── FlightLegViewSet CRUD ──

    def test_flight_leg_viewset_create(self):
        flight = self._make_flight()
        dep = self._make_airport()
        arr = self._make_airport()
        view = FlightLegViewSet.as_view({"post": "create"})
        req = self.factory.post(
            "/flight-legs/",
            {
                "flight_id": flight.id,
                "departure_airport_id": dep.id,
                "arrival_airport_id": arr.id,
                "departure_time": "2026-04-14T08:00:00Z",
                "arrival_time": "2026-04-14T10:00:00Z",
                "flight_code": "PG999",
            },
            format="json",
        )
        resp = view(req)

        self.assertEqual(resp.status_code, 201)
        self.assertTrue(resp.data["isSuccess"])

    def test_flight_leg_viewset_destroy(self):
        flight = self._make_flight()
        dep = self._make_airport()
        arr = self._make_airport()
        leg = self._make_leg(flight, dep, arr, self._aware(2026, 4, 14, 8), self._aware(2026, 4, 14, 10))
        view = FlightLegViewSet.as_view({"delete": "destroy"})
        req = self.factory.delete(f"/flight-legs/{leg.id}/")
        resp = view(req, pk=leg.id)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["isSuccess"])
        self.assertFalse(FlightLeg.objects.filter(id=leg.id).exists())

    # ── SeatClassPricingViewSet CRUD ──

    def test_seat_class_viewset_create(self):
        flight = self._make_flight()
        view = SeatClassPricingViewSet.as_view({"post": "create"})
        req = self.factory.post(
            "/seat-classes/",
            {
                "flight_id": flight.id,
                "seat_class": "economy",
                "multiplier": 1.2,
                "capacity": 100,
                "available_seats": 100,
            },
            format="json",
        )
        resp = view(req)

        self.assertEqual(resp.status_code, 201)
        self.assertTrue(resp.data["isSuccess"])

    def test_seat_class_viewset_destroy(self):
        flight = self._make_flight()
        pricing = SeatClassPricing.objects.create(
            flight=flight, seat_class="economy", multiplier=1, capacity=10, available_seats=10
        )
        view = SeatClassPricingViewSet.as_view({"delete": "destroy"})
        req = self.factory.delete(f"/seat-classes/{pricing.id}/")
        resp = view(req, pk=pricing.id)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["isSuccess"])
        self.assertFalse(SeatClassPricing.objects.filter(id=pricing.id).exists())

    # ── FlightListView additional filters ──

    def test_flight_list_view_filters_by_min_base_price(self):
        self._make_flight(base_price=300)
        self._make_flight(base_price=700)

        req = self.factory.get("/flights/list/?min_base_price=500")
        resp = FlightListView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["meta"]["totalItems"], 1)

    def test_flight_list_view_filters_by_max_base_price(self):
        self._make_flight(base_price=300)
        self._make_flight(base_price=700)

        req = self.factory.get("/flights/list/?max_base_price=500")
        resp = FlightListView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["meta"]["totalItems"], 1)

    def test_flight_list_view_filters_by_baggage_included(self):
        self._make_flight(baggage=True)
        self._make_flight(baggage=False)

        req = self.factory.get("/flights/list/?baggage_included=True")
        resp = FlightListView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["meta"]["totalItems"], 1)

    def test_flight_list_view_filters_by_stops_range(self):
        self._make_flight(stops=0)
        self._make_flight(stops=1)
        self._make_flight(stops=3)

        req = self.factory.get("/flights/list/?min_stops=1&max_stops=2")
        resp = FlightListView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["meta"]["totalItems"], 1)

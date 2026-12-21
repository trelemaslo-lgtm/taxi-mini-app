import tempfile
import unittest
from unittest.mock import patch

import db


class OrderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        database = patch.object(db, "DB_PATH", folder.name + "/orders.db")
        database.start()
        self.addCleanup(database.stop)
        from app import app
        db.init_db()
        self.client = app.test_client()

    def submit(self, count, destination="Ingichka"):
        return self.client.post("/api/orders", json={
            "client_phone": "123", "from": "Samarqand", "to": destination,
            "ride_time": "2030-01-01T10:00", "people_count": count,
        })

    def test_invalid_counts(self):
        for value in (0, -1, 1.5, True, "3a", "0", 2**64):
            with self.subTest(value=value):
                self.assertEqual(self.submit(value).status_code, 400)

    @patch.object(db, "now_ts", return_value=1700000000)
    def test_distinct_orders_in_same_second(self, _clock):
        first = self.submit("2")
        second = self.submit(1, "Kattaqo‘rg‘on")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json["order"]["people_count"], 2)
        self.assertNotEqual(first.json["order"]["id"], second.json["order"]["id"])

    def test_booking_claims_only_available_driver_seats(self):
        db.insert_ad({"id": "trip", "role": "driver", "name": "Test", "phone": "456",
                      "from": "A", "to": "B", "type": "now", "price": "123",
                      "seats": 2, "created_at": db.now_ts()})

        def book(seats, phone="456", ad="trip"):
            return self.client.post("/api/bookings", json={
                "client_phone": "123", "driver_phone": phone, "ad_id": ad,
                "booking_time": "2030-01-01T10:00", "seats": seats,
            }).status_code

        for count in (-1, 0, 1.5, True):
            self.assertEqual(book(count), 400)
        self.assertEqual(book(1, phone="999"), 409)
        self.assertEqual(book(1), 200)
        self.assertEqual(book(2), 409)
        self.assertEqual(db.get_ad("trip")["seats"], 1)
        self.assertEqual(len(db.list_bookings()), 1)
        self.assertEqual(book(1, ad=""), 200)
        self.assertEqual(db.get_ad("trip")["seats"], 1)

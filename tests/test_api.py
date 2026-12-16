# -*- coding: utf-8 -*-
import json
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta

from ticket_system.services import BookingService
from ticket_system.web.api import AuthService, TicketApi
from ticket_system.web.server import make_handler
from http.server import ThreadingHTTPServer

NOW = datetime(2026, 11, 11, 10, 0)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make_api():
    s = BookingService(clock=lambda: NOW)
    s.add_trip("تهران", "اراک", NOW + timedelta(days=10), 500_000, 5)
    clock = Clock()
    auth = AuthService(clock=clock)
    auth.add_user("a@x.com", "pw1")
    auth.add_user("b@x.com", "pw2")
    return TicketApi(s, auth), clock


def login(api, email="a@x.com", pw="pw1"):
    st, r = api.handle("POST", "/api/login", body={"email": email, "password": pw})
    assert st == 200, r
    return r["token"]


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.api, self.clock = make_api()

    def test_login_ok_and_case_insensitive_email(self):
        st, r = self.api.handle("POST", "/api/login", body={"email": " A@X.com ", "password": "pw1"})
        self.assertEqual(st, 200)
        self.assertTrue(r["token"])

    def test_wrong_password(self):
        st, r = self.api.handle("POST", "/api/login", body={"email": "a@x.com", "password": "bad"})
        self.assertEqual(st, 401)

    def test_unknown_user_same_message(self):
        st, r = self.api.handle("POST", "/api/login", body={"email": "z@x.com", "password": "x"})
        self.assertEqual((st, r["error"]), (401, "ایمیل یا رمز عبور اشتباه است."))

    def test_rate_limit_after_5_fails_then_recovers(self):
        for _ in range(4):
            self.assertEqual(self.api.handle("POST", "/api/login", body={"email": "a@x.com", "password": "x"})[0], 401)
        self.assertEqual(self.api.handle("POST", "/api/login", body={"email": "a@x.com", "password": "x"})[0], 429)
        # حتی رمز درست هم در زمان توقف پذیرفته نمی‌شود
        self.assertEqual(self.api.handle("POST", "/api/login", body={"email": "a@x.com", "password": "pw1"})[0], 429)
        self.clock.t += 31
        self.assertEqual(self.api.handle("POST", "/api/login", body={"email": "a@x.com", "password": "pw1"})[0], 200)

    def test_protected_routes_need_token(self):
        for method, path in [("GET", "/api/trips"), ("POST", "/api/reserve"), ("GET", "/api/bookings"),
                             ("POST", "/api/pay"), ("POST", "/api/cancel"), ("GET", "/api/ticket")]:
            self.assertEqual(self.api.handle(method, path)[0], 401, path)
        self.assertEqual(self.api.handle("GET", "/api/trips", token="fake")[0], 401)

    def test_logout_invalidates_token(self):
        tok = login(self.api)
        self.api.handle("POST", "/api/logout", token=tok)
        self.assertEqual(self.api.handle("GET", "/api/trips", token=tok)[0], 401)


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.api, _ = make_api()
        self.tok = login(self.api)

    def call(self, method, path, body=None, query=None, tok=None):
        return self.api.handle(method, path, query=query, body=body, token=tok or self.tok)

    def reserve(self, passengers=None, **kw):
        body = {"trip_id": 1, "passengers": passengers or [{"name": "علی", "age": 30}]}
        body.update(kw)
        return self.call("POST", "/api/reserve", body)

    def test_trips_listing_and_filter(self):
        st, r = self.call("GET", "/api/trips")
        self.assertEqual(st, 200)
        self.assertEqual(r["trips"][0]["free_seats"], 5)
        st, r = self.call("GET", "/api/trips", query={"destination": "شیراز"})
        self.assertEqual(r["trips"], [])

    def test_full_flow_reserve_pay_ticket_cancel(self):
        st, r = self.reserve()
        self.assertEqual((st, r["booking"]["total"], r["booking"]["status"]), (200, 545_000, "HELD"))
        bid = r["booking"]["id"]
        st, r = self.call("POST", "/api/pay", {"booking_id": bid, "card_token": "OK"})
        self.assertEqual(st, 200)
        tid = r["tickets"][0]["id"]
        st, r = self.call("GET", "/api/ticket", query={"id": str(tid)})
        self.assertIn("علی", r["text"])
        st, r = self.call("GET", "/api/bookings")
        self.assertEqual(r["bookings"][0]["status"], "PAID")
        st, r = self.call("POST", "/api/cancel", {"ticket_ids": [tid]})
        self.assertEqual((st, r["penalty"], r["refund"]), (200, 54_500, 490_500))
        st, r = self.call("POST", "/api/cancel", {"ticket_ids": [tid]})
        self.assertEqual(st, 400)            # لغو مجدد

    def test_payment_failure_returns_400_and_frees_seat(self):
        bid = self.reserve()[1]["booking"]["id"]
        st, r = self.call("POST", "/api/pay", {"booking_id": bid, "card_token": "BAD"})
        self.assertEqual(st, 400)
        self.assertEqual(self.call("GET", "/api/trips")[1]["trips"][0]["free_seats"], 5)

    def test_users_are_isolated(self):
        bid = self.reserve()[1]["booking"]["id"]
        other = login(self.api, "b@x.com", "pw2")
        self.assertEqual(self.call("POST", "/api/pay", {"booking_id": bid, "card_token": "OK"}, tok=other)[0], 404)
        self.assertEqual(self.call("GET", "/api/bookings", tok=other)[1]["bookings"], [])
        tid = self.call("POST", "/api/pay", {"booking_id": bid, "card_token": "OK"})[1]["tickets"][0]["id"]
        self.assertEqual(self.call("POST", "/api/cancel", {"ticket_ids": [tid]}, tok=other)[0], 404)
        self.assertEqual(self.call("GET", "/api/ticket", query={"id": str(tid)}, tok=other)[0], 404)

    def test_bad_inputs_give_400_not_crash(self):
        bad = [
            {"trip_id": "1", "passengers": [{"name": "a", "age": 3}]},
            {"trip_id": 1, "passengers": []},
            {"trip_id": 1, "passengers": "x"},
            {"trip_id": 1, "passengers": [{"name": "a", "age": "30"}]},
            {"trip_id": 1, "passengers": [{"name": "a", "age": 30.5}]},
            {"trip_id": 1, "passengers": [{"name": "a", "age": True}]},
            {"trip_id": 1, "passengers": [{"name": " ", "age": 30}]},
            {"trip_id": 1, "passengers": [{"name": "a", "age": 30}], "ticket_class": "gold"},
            {"trip_id": 1, "passengers": [{"name": "a", "age": 30}], "promo": 99},
            {"trip_id": 1, "passengers": [{"name": "a", "age": 200}]},
            {"trip_id": 1, "passengers": [5]},
            {},
        ]
        for body in bad:
            st, r = self.call("POST", "/api/reserve", body)
            self.assertIn(st, (400, 404), str(body))
            self.assertIn("error", r)
        self.assertEqual(self.call("POST", "/api/reserve", {"trip_id": 99, "passengers": [{"name": "a", "age": 5}]})[0], 404)
        self.assertEqual(self.call("POST", "/api/cancel", {"ticket_ids": "x"})[0], 400)
        self.assertEqual(self.call("GET", "/api/ticket", query={"id": "abc"})[0], 400)
        self.assertEqual(self.call("GET", "/api/nothing")[0], 404)

    def test_group_total_matches_calculator(self):
        st, r = self.reserve([{"name": "p%d" % i, "age": 30} for i in range(5)])
        self.assertEqual(r["booking"]["total"], 5 * 517_800)


class HttpSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        api, _ = make_api()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(api))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def req(self, method, path, body=None, token=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, method=method)
        r.add_header("Content-Type", "application/json")
        if token:
            r.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_index_page_served(self):
        st, body = self.req("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("بلیت‌یار".encode(), body)

    def test_login_and_trips_over_http(self):
        st, body = self.req("POST", "/api/login", {"email": "a@x.com", "password": "pw1"})
        tok = json.loads(body)["token"]
        st, body = self.req("GET", "/api/trips", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["trips"][0]["origin"], "تهران")

    def test_invalid_json_and_unknown_path(self):
        self.assertEqual(self.req("POST", "/api/login", raw=b"{not json")[0], 400)
        self.assertEqual(self.req("POST", "/api/login", raw=b"[1,2]")[0], 400)
        self.assertEqual(self.req("GET", "/nope")[0], 404)


if __name__ == "__main__":
    unittest.main()

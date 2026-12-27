"""Who may come in, notifications and QR codes."""
from __future__ import annotations

import io
import json
import ssl
import time
import unittest
import urllib.error
from unittest import mock

from restaurant import paths, system
from restaurant.errors import Refused
from restaurant.server import access, push, qr
from restaurant.server.access import COMPUTER, Access

from .support import Case, read_qr

PASSWORD = "a long test password"
# The phone in appendix A of RFC 8291.
PHONE = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
SUBSCRIPTION = {"endpoint": "https://web.push.apple.com/Qx", "expirationTime": None, "keys": {"p256dh": PHONE, "auth": AUTH}}


class Devices(Case):
    def setUp(self) -> None:
        super().setUp()
        self.access = Access()

    def test_the_key_of_the_computer_opens_only_the_local_door(self):
        key = self.access.computer_key
        self.assertEqual((self.access.who(key, True), self.access.who(key, False), self.access.who("", True)), (COMPUTER, None, None))
        self.assertEqual(Access().computer_key, key)

    def test_every_device_has_a_key_of_its_own(self):
        first, second = (self.access.enter_with_code(self.access.qr_code(), False, name) for name in ("iPhone", "iPad"))
        self.assertNotEqual(first, second)
        ids = [self.access.who(key, False) for key in (first, second)]
        self.assertEqual({one["name"] for one in self.access.devices()}, {"iPhone", "iPad"})
        self.access.sign_out(ids[0])
        self.assertEqual((self.access.who(first, False), self.access.who(second, False)), (None, ids[1]))
        self.assertEqual(Access().who(second, False), ids[1])  # Also after a restart.
        text = paths.ACCESS.read_text(encoding="utf-8")
        self.assertNotIn(second, text)
        self.access.sign_out()
        self.assertEqual(self.access.devices(), [])

    def test_only_the_most_recent_devices_are_kept(self):
        with mock.patch.object(access, "_MOST_DEVICES", 3):
            keys = []
            for number in range(5):
                with mock.patch.object(access.time, "time", return_value=1000 + number):
                    keys.append(self.access._admit(str(number)))
        self.assertEqual([bool(self.access.who(key, False)) for key in keys], [False, False, True, True, True])

    def test_a_damaged_file_does_not_open_the_door(self):
        paths.ACCESS.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            Access()

    @unittest.skipIf(system.WINDOWS, "file permissions")
    def test_only_the_user_can_read_the_file(self):
        self.assertEqual(paths.ACCESS.stat().st_mode & 0o777, 0o600)


class Password(Case):
    def setUp(self) -> None:
        super().setUp()
        self.access = Access()

    def test_the_password_works_only_while_the_door_is_open(self):
        with self.assertRaises(Refused):
            self.access.set_password("short")
        self.access.set_password(PASSWORD)
        self.assertTrue(self.access.door_seconds)
        key = self.access.enter_with_password(PASSWORD, "Phone")
        self.assertTrue(self.access.who(key, False))
        with self.assertRaises(Refused):  # The door has closed behind the first one.
            self.access.enter_with_password(PASSWORD, "Somebody else")
        self.assertNotIn(PASSWORD, paths.ACCESS.read_text(encoding="utf-8"))

    def test_guessing_gets_slower_and_slower(self):
        self.access.set_password(PASSWORD)
        for _ in range(5):
            with self.assertRaises(Refused):
                self.access.enter_with_password("wrong", "x")
        with self.assertRaisesRegex(Refused, "60|59"):
            self.access.enter_with_password(PASSWORD, "x")  # Even the right one has to wait now.
        with mock.patch.object(access.time, "time", return_value=time.time() + 61):
            self.assertTrue(self.access.enter_with_password(PASSWORD, "x"))

    def test_a_new_password_signs_everybody_out(self):
        self.access.set_password(PASSWORD)
        key = self.access.enter_with_password(PASSWORD, "Phone")
        self.access.subscribe({**push.read_subscription(SUBSCRIPTION), "origin": "https://x", "device": self.access.who(key, False)})
        self.access.set_password(PASSWORD + "2")
        self.assertEqual((self.access.who(key, False), self.access.subscriptions()), (None, []))


class Codes(Case):
    def setUp(self) -> None:
        super().setUp()
        self.access = Access()

    def test_a_code_works_once_and_not_for_long(self):
        code = self.access.qr_code()
        self.assertTrue(self.access.qr_seconds)
        self.assertTrue(self.access.enter_with_code(code, False, "Phone"))
        self.assertEqual((self.access.arrived, self.access.qr_seconds), (1, 0))
        with self.assertRaises(Refused):
            self.access.enter_with_code(code, False, "Phone")
        old = self.access.qr_code()
        with mock.patch.object(access.time, "time", return_value=time.time() + access.DOOR_SECONDS + 1), self.assertRaises(Refused):
            self.access.enter_with_code(old, False, "Phone")

    def test_a_new_qr_code_replaces_the_old_one_and_closing_ends_it(self):
        first, second = self.access.qr_code(), self.access.qr_code()
        with self.assertRaises(Refused):
            self.access.enter_with_code(first, False, "Phone")
        icon = self.access.icon_code()
        self.access.close_qr()
        with self.assertRaises(Refused):
            self.access.enter_with_code(second, False, "Phone")
        self.assertTrue(self.access.enter_with_code(icon, False, "Phone"))

    def test_only_a_browser_on_the_computer_gets_its_rights(self):
        codes = [self.access.link_code() for _ in range(3)]
        with self.assertRaises(Refused):
            self.access.enter_with_code(codes[0], False, "Phone")
        self.assertEqual([self.access.enter_with_code(code, True, "Browser") for code in codes], [self.access.computer_key] * 3)

    def test_names_of_devices(self):
        for text, name in (("Mozilla/5.0 (iPhone; CPU iPhone OS 19_1 like Mac OS X) AppleWebKit/605.1.15 Version/19.1 Mobile/15E148 Safari/604.1", "iPhone · Safari"),
                           ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/143.0 Safari/537.36 Edg/143.0", "Windows · Edge"),
                           ("Mozilla/5.0 (Linux; Android 16) Chrome/143.0 Mobile Safari/537.36", "Android · Chrome"), ("curl/8", "")):
            self.assertEqual(access.device_name(text), name)


class Encryption(unittest.TestCase):
    def test_the_examples_of_the_standards(self):
        self.assertEqual(push.encode(push.encrypt(  # RFC 8291, appendix A.
            b"When I grow up, I want to be a watermelon", push.decode(PHONE), push.decode(AUTH),
            int.from_bytes(push.decode("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), push.decode("DGv6ra1nlYgDCS1FRnbzlw"))),
            "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl"
            "7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
        self.assertEqual(push.sign(  # RFC 6979, A.2.5.
            0xC9AFA9D845BA75166B5C215767B1D6934E50C3DB36E89B127B8A622B120F6721, b"sample",
            0xA6E3C57DD01ABE90086538398355DD4C3B17AA873382B0F24D6129493D8AAD60).hex(),
            "efd48b2aacb6a8fd1140dd9cd45e81d69d2c877b56aaf991c34d0ea84eaf3716"
            "f7cb1c942d657c41d436c7a1b6e29f65f3e900dbb9aff4064dc4ab2f843acda8")
        self.assertEqual(push._aes(bytes(range(16)), bytes.fromhex("00112233445566778899aabbccddeeff")).hex(),  # FIPS 197, C.1.
                         "69c4e0d86a7b0430d8cdb78070b4c55a")

    def test_only_known_servers_get_something(self):
        for address in ("https://web.push.apple.com/Q", "https://fcm.googleapis.com/fcm/send/x", "https://wns2-par02p.notify.windows.com/w/?token=x"):
            self.assertEqual(push.read_subscription({**SUBSCRIPTION, "endpoint": address}), {"endpoint": address, "key": PHONE, "auth": AUTH})
        for address in ("http://web.push.apple.com/Q", "https://192.168.1.1/x", "https://badpush.apple.com.evil.example/x", "https://xpush.apple.com/x",
                        "https://web.push.apple.com@evil.example/x", "https://web.push.apple.com:22/x", "https://localhost/x", "", "x"):
            with self.assertRaises(ValueError, msg=address):
                push.read_subscription({**SUBSCRIPTION, "endpoint": address})
        for wrong in ({"p256dh": PHONE[:-4] + "AAAA"}, {"p256dh": "AAAA"}, {"auth": "AAAA"}):  # A point off the curve, keys that are too short.
            with self.assertRaises(ValueError, msg=wrong):
                push.read_subscription({**SUBSCRIPTION, "keys": {**SUBSCRIPTION["keys"], **wrong}})


class Sending(unittest.TestCase):
    def send(self, *answers):
        with mock.patch.object(push.urllib.request, "urlopen", side_effect=answers) as opened, mock.patch.object(push.system, "root_certificate") as fetched:
            try:
                return push.send(7, push.read_subscription(SUBSCRIPTION), "Chat", "Work finished", "https://home.example/?s=1"), opened, fetched
            except OSError as error:
                return str(error), opened, fetched

    @staticmethod
    def refusal(status, reason):
        return urllib.error.HTTPError("https://web.push.apple.com/Qx", status, "", {}, io.BytesIO(json.dumps({"reason": reason}).encode()))

    def test_what_is_sent_and_what_the_answer_means(self):
        result, opened, _ = self.send(mock.MagicMock())
        request = opened.call_args[0][0]
        self.assertTrue(result)
        self.assertEqual((request.get_method(), request.get_header("Ttl"), request.get_header("Content-encoding")), ("POST", "86400", "aes128gcm"))
        self.assertNotIn(b"Chat", request.data)
        # Apple doesn't want the permit to be renewed more than once an hour.
        self.assertEqual(self.send(mock.MagicMock())[1].call_args[0][0].get_header("Authorization"), request.get_header("Authorization"))
        self.assertIs(self.send(self.refusal(410, "Unregistered"))[0], False)
        self.assertIn("web.push.apple.com 403", self.send(self.refusal(403, "BadJwtToken"))[0])

    def test_a_missing_root_certificate_is_fetched_once(self):
        missing = urllib.error.URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate"))
        result, opened, fetched = self.send(missing, mock.MagicMock())
        self.assertEqual((result, opened.call_count, fetched.call_args[0][0]), (True, 2, "https://web.push.apple.com"))
        result, opened, _ = self.send(missing, missing)
        self.assertEqual(opened.call_count, 2)
        self.assertIn("unable to get local issuer", result)
        _, opened, fetched = self.send(urllib.error.URLError("no network"))
        self.assertEqual((opened.call_count, fetched.called), (1, False))


class QrCode(unittest.TestCase):
    def test_the_fixed_parts(self):
        for text in ("a", "http://100.79.0.1:8765/#k=" + "x" * 22, "x" * 134):
            rows = qr.matrix(text)
            side = len(rows)
            self.assertEqual({len(row) for row in rows}, {side})
            eye = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
            for top, left in ((0, 0), (0, side - 7), (side - 7, 0)):
                self.assertEqual([row[left:left + 7] for row in rows[top:top + 7]], eye)
            self.assertEqual(rows[6][8:side - 8], ("10" * side)[:side - 16])  # The line that tells the camera how big a square is.
        with self.assertRaises(ValueError):
            qr.matrix("x" * 135)

    def test_it_can_be_read_again(self):
        """Reads the squares the way a camera does and gets the text back."""
        for text in ("https://restaurant.example.ts.net/#k=" + "Ab_-" * 5, "http://100.79.0.1:8765/#k=x"):
            self.assertEqual(read_qr(qr.matrix(text)), text)

    def test_in_a_terminal(self):
        lines = qr.for_terminal(qr.matrix("x")).split("\n")
        self.assertEqual({len(line) for line in lines}, {25})
        self.assertEqual(lines[0], "█" * 25)


if __name__ == "__main__":
    unittest.main()

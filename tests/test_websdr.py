"""The optional web SDR (GTP_WEBSDR=1): the password gate, the usage log, the units, the installer.

No root, network, dongle or OpenWebRX+ is needed: the gate is tested against a local echo
server, the usage log with injected readers and a manual clock, the units statically, and the
script under POSIX bash with stub commands and every path under a temp root.
"""
import asyncio
import base64
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gps_time_pi import websdr, websdr_gate as gate

ROOT = Path(__file__).resolve().parents[1]
SYSTEM = ROOT / "system"
SCRIPT = ROOT / "scripts" / "websdr.sh"
FPR = "82B2AC14962B3C75FAC97206B64EADD5CB69C981"


def unit(name):
    return (SYSTEM / name).read_text(encoding="utf-8")


def auth(user, pw):
    return "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


# ── the gate ───────────────────────────────────────────────────────────────

class TestGateCredentials(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.file = self.tmp / "password"

    def write(self, user="radio", pw="correct horse battery"):
        self.file.write_text(f"# comment\n{user}:{gate.hash_password(pw, iterations=1000)}\n")

    def test_hash_round_trip_and_wrong_password(self):
        self.write()
        cred = gate.load(self.file)
        self.assertTrue(gate.check(cred, "radio", "correct horse battery"))
        self.assertFalse(gate.check(cred, "radio", "wrong"))
        self.assertFalse(gate.check(cred, "other", "correct horse battery"))
        self.assertNotIn("correct horse", self.file.read_text())

    def test_missing_or_placeholder_file_keeps_the_gate_closed(self):
        g = gate.Gate(self.file, clock=Clock())
        self.assertEqual(g.decide("192.168.1.5", auth("radio", "x"))[0], 503)
        self.file.write_text("# No password yet\n")
        self.assertIsNone(gate.load(self.file))
        self.file.write_text("radio:plain-text-password\n")
        self.assertIsNone(gate.load(self.file))

    def test_decide_asks_passes_and_backs_off(self):
        self.write()
        clock = Clock()
        g = gate.Gate(self.file, clock=clock)
        self.assertEqual(g.decide("192.168.1.5", None)[0], 401)
        self.assertEqual(g.decide("192.168.1.5", auth("radio", "correct horse battery"))[0], 200)
        with self.assertLogs("gps_time_pi.websdr_gate", "WARNING") as logs:
            for _ in range(gate.FAIL_LIMIT):
                self.assertEqual(g.decide("192.168.1.9", auth("radio", "guess"))[0], 401)
        self.assertFalse(any("guess" in m for m in logs.output))          # the password is never logged
        self.assertEqual(g.decide("192.168.1.9", auth("radio", "correct horse battery"))[0], 429)
        self.assertEqual(g.decide("192.168.1.5", auth("radio", "correct horse battery"))[0], 200)   # others unaffected
        clock.t += gate.BACKOFF_S + 1
        self.assertEqual(g.decide("192.168.1.9", auth("radio", "correct horse battery"))[0], 200)

    def test_basic_parsing(self):
        self.assertEqual(gate.basic(auth("a", "b:c")), ("a", "b:c"))
        self.assertIsNone(gate.basic("Bearer abc"))
        self.assertIsNone(gate.basic("Basic !!!"))
        self.assertIsNone(gate.basic(None))

    def test_authorization_is_stripped_before_openwebrx(self):
        lines = ["GET / HTTP/1.1", "Host: x", "Authorization: Basic abc", "authorization: Basic d"]
        self.assertEqual(gate.strip_auth(lines), ["GET / HTTP/1.1", "Host: x"])

    def test_401_asks_for_basic_credentials(self):
        a = gate.answer(401, "x").decode()
        self.assertIn("WWW-Authenticate: Basic realm=", a)
        self.assertTrue(a.startswith("HTTP/1.1 401 "))


class TestGateProxy(unittest.TestCase):
    """End to end on the loopback: the gate in front of a small upstream that records what it got."""

    def test_only_a_checked_connection_reaches_upstream(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "password").write_text(f"radio:{gate.hash_password('correct horse battery', iterations=1000)}\n")
        seen = []

        async def upstream(reader, writer):
            data = await reader.readuntil(b"\r\n\r\n")
            seen.append(data)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
            await writer.drain()
            extra = await reader.read(5)      # bytes after the head pass through (WebSocket frames)
            writer.write(extra)
            await writer.drain()
            writer.close()

        async def request(port, headers):
            r, w = await asyncio.open_connection("127.0.0.1", port)
            w.write(("GET / HTTP/1.1\r\nHost: station\r\n" + "".join(f"{k}: {v}\r\n" for k, v in headers.items())
                     + "\r\n").encode() + b"hello")
            await w.drain()
            out = await asyncio.wait_for(r.read(), 5)
            w.close()
            return out

        async def main():
            up = await asyncio.start_server(upstream, "127.0.0.1", 0)
            g = gate.Gate(tmp / "password", ("127.0.0.1", up.sockets[0].getsockname()[1]))
            front = await asyncio.start_server(lambda r, w: gate.handle(g, r, w), "127.0.0.1", 0)
            port = front.sockets[0].getsockname()[1]
            async with up, front:
                denied = await request(port, {})
                wrong = await request(port, {"Authorization": auth("radio", "nope")})
                ok = await request(port, {"Authorization": auth("radio", "correct horse battery")})
            return denied, wrong, ok

        denied, wrong, ok = asyncio.run(main())
        self.assertTrue(denied.startswith(b"HTTP/1.1 303"))                     # a browser: the sign-in page
        self.assertIn(b"Location: /gps-time-login?next=/", denied)
        self.assertTrue(wrong.startswith(b"HTTP/1.1 401"))
        self.assertTrue(ok.startswith(b"HTTP/1.1 200 OK"))
        self.assertTrue(ok.endswith(b"hello"))
        self.assertEqual(len(seen), 1)                      # the refused ones never reached it
        self.assertNotIn(b"Authorization", seen[0])


class TestGateLogin(unittest.TestCase):
    """The optional login: off by default, the sign-in page, remembered browsers and revocation."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pw = self.tmp / "password"
        self.key = self.tmp / "cookie-key"
        self.set_password("correct horse battery")
        gate.write_key(str(self.key))
        self.wall = Clock()
        self.clock = Clock(100.0)

    def set_password(self, pw):
        self.pw.write_text(f"radio:{gate.hash_password(pw, iterations=1000)}\n")

    def gate(self, **kw):
        return gate.Gate(self.pw, clock=self.clock, wall=self.wall, cookie_key_file=self.key, **kw)

    def reread(self):
        self.clock.t += 11                      # the gate re-reads its files every 10 s

    def cookie_of(self, set_cookie):
        return set_cookie.split(";")[0]

    def test_login_off_lets_the_lan_in_without_credentials(self):
        g = self.gate(auth=False)
        self.assertEqual(g.decide("192.168.1.5", None), (200, "login off"))
        self.pw.write_text("# none\n")       # even with no password: the login is off
        self.reread()
        self.assertEqual(g.decide("192.168.1.5", None)[0], 200)
        self.assertFalse(gate.env_flag(None))
        self.assertFalse(gate.env_flag("0"))
        self.assertTrue(gate.env_flag("1"))

    def test_remember_sets_a_signed_httponly_strict_cookie_for_the_configured_days(self):
        g = self.gate(remember_days=30)
        c = g.new_cookie(True)
        self.assertIn("HttpOnly", c)
        self.assertIn("SameSite=Strict", c)
        self.assertIn("Path=/", c)
        self.assertIn(f"Max-Age={30 * 86400}", c)
        self.assertNotIn("Secure", c)                         # plain HTTP on the LAN: documented
        self.assertNotIn("correct horse", c)
        self.assertEqual(g.decide("192.168.1.5", None, self.cookie_of(c))[0], 200)
        self.assertEqual(g.decide("192.168.1.5", None, "other=1; " + self.cookie_of(c))[0], 200)
        self.wall.t += 30 * 86400 + 1
        self.assertEqual(g.decide("192.168.1.5", None, self.cookie_of(c))[0], 401)   # expired
        self.assertIn("Max-Age=604800", self.gate(remember_days=7).new_cookie(True))
        self.assertEqual(gate.env_days("7"), 7)
        self.assertEqual(gate.env_days("0"), gate.REMEMBER_DAYS)
        self.assertEqual(gate.env_days("abc"), gate.REMEMBER_DAYS)

    def test_without_remember_the_cookie_ends_with_the_browser(self):
        g = self.gate()
        c = g.new_cookie(False)
        self.assertNotIn("Max-Age", c)
        self.assertEqual(g.decide("192.168.1.5", None, self.cookie_of(c))[0], 200)
        self.wall.t += gate.SESSION_COOKIE_S + 1
        self.assertEqual(g.decide("192.168.1.5", None, self.cookie_of(c))[0], 401)

    def test_a_forged_or_altered_cookie_is_refused(self):
        g = self.gate()
        value = self.cookie_of(g.new_cookie(True)).split("=", 1)[1]
        v, exp, nonce, mac = value.split(".")
        flipped = mac[:-1] + ("A" if mac[-1] != "A" else "B")
        for bad in (f"{v}.{int(exp) + 999999}.{nonce}.{mac}", f"{v}.{exp}.{nonce}.{flipped}", "1.9999999999.x.y", "", "junk"):
            self.assertEqual(g.decide("192.168.1.5", None, f"gtp_websdr={bad}")[0], 401, bad)

    def test_a_new_password_signs_every_browser_out(self):
        g = self.gate()
        c = self.cookie_of(g.new_cookie(True))
        self.set_password("another long password")
        self.reread()
        self.assertEqual(g.decide("192.168.1.5", None, c)[0], 401)
        # The same password set again is a new salt: the old cookie stays dead.
        self.set_password("correct horse battery")
        self.reread()
        self.assertEqual(g.decide("192.168.1.5", None, c)[0], 401)

    def test_signout_all_writes_a_new_key_and_restarts_a_running_gate(self):
        g = self.gate()
        c = self.cookie_of(g.new_cookie(True))
        runs = []
        with mock.patch("builtins.print"):
            rc = gate.signout_all(str(self.key), run=lambda argv, **kw: runs.append(argv) or mock.Mock(returncode=0))
        self.assertEqual(rc, 0)
        self.assertEqual(runs, [["systemctl", "try-restart", "gps-time-websdr-gate.service"]])
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.key.stat().st_mode), 0o600)
        self.reread()
        self.assertEqual(g.decide("192.168.1.5", None, c)[0], 401)
        self.assertEqual(g.decide("192.168.1.5", None, self.cookie_of(g.new_cookie(True)))[0], 200)

    def test_no_cookie_key_means_no_cookies_but_basic_still_works(self):
        self.key.unlink()
        g = self.gate()
        self.assertIsNone(g.new_cookie(True))
        self.assertEqual(g.login("192.168.1.5", "radio", "correct horse battery")[0], 503)
        self.assertEqual(g.decide("192.168.1.5", auth("radio", "correct horse battery"))[0], 200)

    def test_next_never_leaves_the_station(self):
        for bad in ("//evil.example/", "http://evil.example/", "/\\evil", "/a\r\nSet-Cookie: x", "/gps-time-login", ""):
            self.assertEqual(gate.safe_next(bad), "/", bad)
        self.assertEqual(gate.safe_next("/#freq=145800000"), "/#freq=145800000")
        self.assertEqual(gate.safe_next("/map"), "/map")

    def test_the_sign_in_page_escapes_and_offers_remember(self):
        page = gate.login_page('/x"><script>', user='<b>', error="Wrong user or password.", days=30).decode()
        self.assertIn("Remember this browser (30 days)", page)
        self.assertNotIn("<script>", page)
        self.assertNotIn("<b>", page)
        self.assertNotIn("http", page.lower().replace('http-equiv', '').replace('plain http', ''))   # loads nothing
        self.assertNotIn("700", page)
        self.assertNotIn("bold", page)

    def test_the_gate_cookie_is_stripped_and_openwebrx_cookies_kept(self):
        lines = ["GET / HTTP/1.1", "Cookie: owrx-session=abc; gtp_websdr=1.2.3.4", "Cookie: gtp_websdr=x"]
        self.assertEqual(gate.strip_auth(lines), ["GET / HTTP/1.1", "Cookie: owrx-session=abc"])

    def test_end_to_end_sign_in_then_the_cookie_reaches_openwebrx(self):
        seen = []

        async def upstream(reader, writer):
            seen.append(await reader.readuntil(b"\r\n\r\n"))
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
            await writer.drain()
            writer.close()

        async def send(port, raw):
            r, w = await asyncio.open_connection("127.0.0.1", port)
            w.write(raw)
            await w.drain()
            out = await asyncio.wait_for(r.read(), 5)
            w.close()
            return out

        def post(form, origin=None):
            body = form.encode()
            extra = f"Origin: {origin}\r\n" if origin else ""
            return (f"POST /gps-time-login HTTP/1.1\r\nHost: station:8073\r\n{extra}"
                    f"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body

        async def main():
            up = await asyncio.start_server(upstream, "127.0.0.1", 0)
            g = gate.Gate(self.pw, ("127.0.0.1", up.sockets[0].getsockname()[1]), cookie_key_file=self.key)
            front = await asyncio.start_server(lambda r, w: gate.handle(g, r, w), "127.0.0.1", 0)
            port = front.sockets[0].getsockname()[1]
            async with up, front:
                page = await send(port, b"GET /gps-time-login?next=/map HTTP/1.1\r\nHost: station:8073\r\n\r\n")
                wrong = await send(port, post("user=radio&password=nope&next=/map"))
                foreign = await send(port, post("user=radio&password=correct+horse+battery", "http://evil.example"))
                good = await send(port, post("user=radio&password=correct+horse+battery&remember=1&next=/map",
                                             "http://station:8073"))
                cookie = next(ln.split(":", 1)[1].strip() for ln in good.decode().split("\r\n")
                              if ln.lower().startswith("set-cookie:")).split(";")[0]
                ws = await send(port, b"GET /ws/ HTTP/1.1\r\nHost: station\r\nUpgrade: websocket\r\n\r\n")
                through = await send(port, f"GET /map HTTP/1.1\r\nHost: station\r\nCookie: {cookie}; owrx-session=k\r\n\r\n".encode())
                out = await send(port, b"GET /gps-time-logout HTTP/1.1\r\nHost: station\r\n\r\n")
            return page, wrong, foreign, good, ws, through, out

        with self.assertLogs("gps_time_pi.websdr_gate", "WARNING"):
            page, wrong, foreign, good, ws, through, out = asyncio.run(main())
        self.assertTrue(page.startswith(b"HTTP/1.1 200"))
        self.assertIn(b'name="next" value="/map"', page)
        self.assertTrue(wrong.startswith(b"HTTP/1.1 401"))
        self.assertIn(b"Wrong user or password.", wrong)
        self.assertTrue(foreign.startswith(b"HTTP/1.1 403"))
        self.assertTrue(good.startswith(b"HTTP/1.1 303"))
        self.assertIn(b"Location: /map", good)
        self.assertIn(b"HttpOnly; SameSite=Strict; Max-Age=2592000", good)
        self.assertTrue(ws.startswith(b"HTTP/1.1 401"))                   # WebSockets get the plain 401
        self.assertTrue(through.startswith(b"HTTP/1.1 200 OK"))
        self.assertIn(b"Max-Age=0", out)
        self.assertEqual(len(seen), 1)                                      # only the signed-in request
        self.assertNotIn(b"gtp_websdr", seen[0])
        self.assertIn(b"Cookie: owrx-session=k", seen[0])


# ── decoders, bookmarks and band profiles ──────────────────────────────────

class TestDecoderBookmarks(unittest.TestCase):
    def setUp(self):
        self.marks = json.loads((SYSTEM / "openwebrx-gps-time-decoders.json").read_text(encoding="utf-8"))
        self.prof = json.loads((SYSTEM / "openwebrx-gps-time-profiles.json").read_text(encoding="utf-8"))

    def test_every_decoder_the_owner_asked_for_has_bookmarks(self):
        mods = {b["modulation"] for b in self.marks}
        # SSTV, FT8, FT4, WSPR, APRS/packet, CW, RTTY, fax (OpenWebRX+ mode names, owrx/modes.py)
        self.assertTrue({"sstv", "ft8", "ft4", "wspr", "packet", "cwdecoder", "rtty170", "fax"} <= mods)
        self.assertTrue(any(b["modulation"] == "packet" and b["frequency"] == 144390000 for b in self.marks))   # APRS

    def test_bookmarks_have_openwebrx_fields_and_valid_underlying_modes(self):
        under = {"ft8": {"usb"}, "ft4": {"usb"}, "wspr": {"usb"}, "packet": {"nfm"}, "sstv": {"usb", "lsb", "nfm"},
                 "fax": {"usb"}, "cwdecoder": {"usb", "lsb"}, "rtty170": {"usb", "lsb"}}
        for b in self.marks:
            with self.subTest(b=b["name"]):
                self.assertTrue({"name", "frequency", "modulation", "underlying"} <= set(b))
                self.assertIsInstance(b["frequency"], int)
                self.assertIn(b["underlying"], under[b["modulation"]])
                self.assertTrue(500_000 <= b["frequency"] <= 450_000_000)
        self.assertEqual(len({(b["name"]) for b in self.marks}), len(self.marks))

    def test_every_bookmark_is_inside_a_station_profile(self):
        prof = {**self.prof["managed"], **self.prof["hf"]}
        for b in self.marks:
            hit = [k for k, p in prof.items() if abs(b["frequency"] - p["center_freq"]) < p["samp_rate"] * 0.45]
            self.assertTrue(hit, b["name"])

    def test_without_hf_only_24_mhz_and_up_is_reachable(self):
        for k, p in self.prof["managed"].items():
            self.assertGreaterEqual(p["center_freq"] - p["samp_rate"] / 2, 24_000_000, k)
        for k, p in self.prof["hf"].items():
            self.assertTrue(k.startswith("gtp-hf-"))
            self.assertNotIn("direct_sampling", p)          # set by the installer from GTP_WEBSDR_HF
            self.assertLess(p["center_freq"], 28_800_000, k)
        self.assertTrue(all(k.startswith("gtp-") for k in self.prof["managed"]))
        self.assertFalse([k for k in self.prof["base"] if k.startswith("gtp-")])

    def test_nothing_about_a_location(self):
        text = (SYSTEM / "openwebrx-gps-time-decoders.json").read_text(encoding="utf-8").lower()
        for word in ("lat", "lon", "receiver_gps", "locator"):
            self.assertNotIn(f'"{word}', text)


# ── the usage log ──────────────────────────────────────────────────────────

class FakeHost:
    def __init__(self):
        self.active = False
        self.busy, self.total = 0, 0
        self.temp = 50.0
        self.unit_us = 0

    def cpu(self):
        return self.busy, self.total

    def step(self, busy_pct, unit_pct_of_core=0.0, dt=10.0):
        self.total += 400                      # 4 cores x 100 jiffies a second... per 10 s, simplified
        self.busy += int(400 * busy_pct / 100)
        if self.active:
            self.unit_us += int(unit_pct_of_core / 100 * dt * 1e6)


class TestUsageLog(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.clock = Clock(1_800_000_000.0)          # a whole minute
        self.mono = Clock(1000.0)
        self.host = FakeHost()
        self.log = websdr.UsageLog(path=str(self.tmp / "websdr-sessions.jsonl"), clock=self.clock,
                                   active=lambda: self.host.active, cpu=self.host.cpu, temp=lambda: self.host.temp,
                                   unit_cpu=lambda u: self.host.unit_us if u == websdr.UNIT else None,
                                   monotonic=self.mono)

    def run_minutes(self, n, busy, unit_pct=0.0, jitter_s=1e-6):
        for _ in range(n):
            for s in range(60):
                # PPS phase alternating +/- jitter: its standard deviation is about jitter_s.
                base = int(self.clock.t) * 1_000_000_000
                self.log.add_pps(base + round((jitter_s if s % 2 else -jitter_s) * 1e9))
                self.log.add_pps(base + 1000)                        # a repeat of the same second is ignored
                if s % 10 == 0:
                    self.host.step(busy, unit_pct)
                    self.log.sample()
                self.clock.t += 1
                self.mono.t += 1

    def test_a_session_has_a_before_a_during_and_one_line_on_disk(self):
        self.run_minutes(5, busy=10)
        self.host.active = True
        self.run_minutes(3, busy=40, unit_pct=120, jitter_s=3e-6)
        live = self.log.view()["session"]
        self.assertIsNotNone(live)
        self.assertEqual(live["before"]["minutes"], 5)
        self.assertFalse(live["partial"])
        self.assertFalse((self.tmp / "websdr-sessions.jsonl").exists())    # nothing written while it runs
        self.host.active = False
        self.run_minutes(1, busy=10)
        lines = (self.tmp / "websdr-sessions.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 1)
        doc = json.loads(lines[0])
        self.assertEqual(doc["format"], "gps-time.websdr-session/1")
        self.assertEqual(doc["during"]["minutes"], 3)
        self.assertAlmostEqual(doc["during"]["cpu_mean_pct"], 40, delta=1)
        self.assertAlmostEqual(doc["before"]["cpu_mean_pct"], 10, delta=1)
        self.assertAlmostEqual(doc["during"]["websdr_cpu_mean_pct"], 120, delta=2)
        # Integer ns end to end: +/-3 us alternating has a sample SD of 3000 * sqrt(60/59) ns.
        self.assertAlmostEqual(doc["during"]["pps_jitter_median_ns"], 3025.4, delta=0.2)
        self.assertAlmostEqual(doc["before"]["pps_jitter_median_ns"], 1008.4, delta=0.2)
        self.assertEqual(doc["during"]["pps_pulses"], 180)
        self.assertEqual(doc["during"]["pps_expected"], 180)
        self.assertNotIn("lat", lines[0])
        view = self.log.view()
        self.assertIsNone(view["session"])
        self.assertEqual(view["recent"][0]["during"]["pps_jitter_median_ns"]["provenance"], "calculated")
        self.assertEqual(view["recent"][0]["during"]["temp_max_c"]["provenance"], "observed")

    def test_a_session_running_when_the_service_starts_is_partial(self):
        self.host.active = True
        self.run_minutes(1, busy=30)
        self.assertTrue(self.log.view()["session"]["partial"])

    def test_missed_pulses_show(self):
        self.host.active = True
        for s in range(60):
            if s % 3:
                self.log.add_pps(int(self.clock.t) * 1_000_000_000)
            if s % 10 == 0:
                self.host.step(30)
                self.log.sample()
            self.clock.t += 1
        self.host.active = False
        self.log.sample()
        doc = json.loads((self.tmp / "websdr-sessions.jsonl").read_text())
        self.assertEqual(doc["during"]["pps_pulses"], 40)

    def test_the_file_is_capped(self):
        with mock.patch.object(websdr, "MAX_SESSIONS", 3):
            log = websdr.UsageLog(path=str(self.tmp / "s.jsonl"), clock=self.clock, active=lambda: self.host.active,
                                  cpu=self.host.cpu, temp=lambda: None, unit_cpu=lambda u: None, monotonic=self.mono)
            self.log = log
            for _ in range(5):
                self.host.active = True
                self.run_minutes(1, busy=20)
                self.host.active = False
                self.run_minutes(1, busy=5)
        self.assertEqual(len((self.tmp / "s.jsonl").read_text().splitlines()), 3)

    def test_unreadable_cgroups_mean_no_session(self):
        log = websdr.UsageLog(path=str(self.tmp / "x.jsonl"), clock=self.clock, active=lambda: None,
                              cpu=lambda: None, temp=lambda: None, unit_cpu=lambda u: None, monotonic=self.mono)
        log.sample()
        self.assertIsNone(log.view()["session"])


class TestStatus(unittest.TestCase):
    def test_settings_from_the_installer_file(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        f = tmp / "gps-time-websdr"
        f.write_text("# x\nGTP_WEBSDR_SERIAL=00001090\nGTP_WEBSDR_PORT=8073\nGTP_WEBSDR_MAX_HOURS=4\n")
        none = {"port": None, "serial": None, "max_hours": None, "auth": None, "remember_days": None, "hf": None}
        with mock.patch.object(websdr, "ENVFILE", f):   # an install from before the login setting: off, as the gate
            self.assertEqual(websdr.settings(), {**none, "port": 8073, "serial": "00001090", "max_hours": 4.0, "auth": False})
        f.write_text("GTP_WEBSDR_PORT=8073\nGTP_WEBSDR_AUTH=1\nGTP_WEBSDR_REMEMBER_DAYS=30\nGTP_WEBSDR_HF=direct\n")
        with mock.patch.object(websdr, "ENVFILE", f):
            self.assertEqual(websdr.settings(), {**none, "port": 8073, "auth": True, "remember_days": 30, "hf": "direct"})
        with mock.patch.object(websdr, "ENVFILE", tmp / "missing"):
            self.assertEqual(websdr.settings(), none)

    def test_not_installed_and_unknown(self):
        usage = mock.Mock(view=lambda: {"session": None})
        out = mock.Mock(returncode=0, stdout="Id=gps-time-websdr.service\nLoadState=not-found\nActiveState=inactive\n")
        st = websdr.status(usage, run=lambda *a, **k: out)
        self.assertFalse(st["installed"])
        self.assertIsNone(st["active"]["value"])
        bad = mock.Mock(returncode=1, stdout="")
        self.assertIsNone(websdr.status(usage, run=lambda *a, **k: bad)["installed"])

    def test_demo_payload_has_the_station_shape(self):
        from gps_time_pi import demo
        d = demo.websdr_status()
        self.assertEqual(set(d), {"node_host", "installed", "active", "port", "serial", "max_hours", "auth", "hf", "usage", "note"})
        self.assertEqual(set(d["usage"]), {"session", "baseline", "recent", "file", "note"})


# ── the units ──────────────────────────────────────────────────────────────

def keys(text, key):
    return re.findall(rf"^{key}=(.*)$", text, re.M)


class TestUnits(unittest.TestCase):
    def test_openwebrx_is_loopback_only_and_reaches_no_outside_host(self):
        u = unit("gps-time-websdr.service")
        self.assertEqual(keys(u, "IPAddressAllow"), ["localhost"])
        self.assertEqual(keys(u, "IPAddressDeny"), ["any"])
        conf = (SYSTEM / "openwebrx-gps-time.conf").read_text(encoding="utf-8")
        self.assertIn("bind_address = 127.0.0.1", conf)
        self.assertIn("port = 8074", conf)

    def test_gate_is_lan_only(self):
        u = unit("gps-time-websdr-gate.service")
        allow = " ".join(keys(u, "IPAddressAllow")).split()
        self.assertEqual(set(allow), {"localhost", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                                      "169.254.0.0/16", "fc00::/7", "fe80::/10"})
        self.assertEqual(keys(u, "IPAddressDeny"), ["any"])
        self.assertIn("DynamicUser=yes", u)
        self.assertIn("BindsTo=gps-time-websdr.service", u)
        self.assertIn("LoadCredential=password:/etc/gps-time-websdr/password", u)
        self.assertIn("LoadCredential=cookie-key:/etc/gps-time-websdr/cookie-key", u)
        self.assertIn("--cookie-key %d/cookie-key", u)
        self.assertIn("EnvironmentFile=/etc/default/gps-time-websdr", u)     # GTP_WEBSDR_AUTH, REMEMBER_DAYS

    def test_signout_unit_writes_a_key_the_gate_reads(self):
        if os.name == "nt" or not shutil.which("sh") or not shutil.which("od"):
            self.skipTest("POSIX sh and od needed")
        u = unit("gps-time-websdr-signout.service")
        cmd = re.search(r"^ExecStart=/bin/sh -c '(.*)'$", u, re.M).group(1).replace("%%", "%").replace("$$", "$")
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        r = subprocess.run(["sh", "-c", cmd.replace("/etc/gps-time-websdr", str(tmp))], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        key = gate.load_key(tmp / "cookie-key")
        self.assertIsNotNone(key)
        self.assertEqual(len(key), 32)

    def test_signout_unit_only_writes_the_key(self):
        u = unit("gps-time-websdr-signout.service")
        self.assertIn("Type=oneshot", u)
        # Root: no Python, nothing from /opt/gps-time-pi (writable by the web service's user).
        self.assertNotIn("python", u.split("[Service]")[1])
        self.assertNotIn("/opt/gps-time-pi", u.split("[Service]")[1])
        self.assertIn("/etc/gps-time-websdr/cookie-key", u)
        self.assertIn("ExecStartPost=/bin/systemctl try-restart gps-time-websdr-gate.service", u)
        self.assertEqual(keys(u, "ReadWritePaths"), ["/etc/gps-time-websdr"])
        self.assertIn("PrivateNetwork=yes", u)

    def test_the_service_on_its_dongle_stops_while_it_runs_and_comes_back(self):
        u = unit("gps-time-websdr.service")
        # No fixed Conflicts=: which decoder pauses depends on the dongle (gps-time-dongle.conf).
        self.assertEqual(keys(u, "Conflicts"), [])
        self.assertEqual(keys(u, "After"), ["network.target"])
        self.assertIn("ExecStopPost=+/usr/local/lib/gps-time-sdr/websdr-handoff", u)
        self.assertEqual(keys(u, "Restart"), ["no"])
        h = (SYSTEM / "websdr-handoff").read_text(encoding="utf-8")
        self.assertIn("systemctl --no-block start", h)
        self.assertIn("stopping) exit 0", h)
        self.assertIn("GTP_WEBSDR_SHARES", h)

    @unittest.skipIf(os.name == "nt" or not shutil.which("sh"), "POSIX sh needed")
    def test_the_handoff_starts_only_the_units_that_share_the_dongle(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "bin").mkdir()
        log = tmp / "log"
        stub = tmp / "bin" / "systemctl"
        stub.write_text('#!/bin/sh\necho "systemctl $*" >> "$STUB_LOG"\n'
                        '[ "$1" = is-system-running ] && { echo running; exit 0; }\nexit 0\n')
        stub.chmod(0o755)
        env_file = tmp / "gps-time-websdr"
        for shares, want in (('"gps-time-dump978.service gps-time-skyaware978.service"',
                              ["gps-time-dump978.service", "gps-time-skyaware978.service"]),
                             ('"gps-time-readsb.service readsb.service"', ["gps-time-readsb.service", "readsb.service"]),
                             ('""', []), ('"gps-time-pi.service; reboot"', [])):
            with self.subTest(shares):
                log.unlink(missing_ok=True)
                env_file.write_text(f"GTP_WEBSDR_SERIAL=978\nGTP_WEBSDR_SHARES={shares}\n")
                subprocess.run(["sh", str(SYSTEM / "websdr-handoff")], check=True, timeout=10,
                               env={"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "STUB_LOG": str(log),
                                    "GTP_WEBSDR_ENV": str(env_file)})
                calls = log.read_text().splitlines() if log.exists() else []
                started = [c.split()[-1] for c in calls if c.startswith("systemctl --no-block start")]
                self.assertEqual(started, want)
                self.assertFalse([c for c in calls if "gps-time-pi" in c or "reboot" in c])

    def test_never_enabled_at_boot(self):
        for name in ("gps-time-websdr.service", "gps-time-websdr-gate.service", "gps-time-websdr-signout.service"):
            self.assertNotIn("[Install]", unit(name), name)

    def test_nothing_touches_the_timing_core(self):
        for p in (SCRIPT, SYSTEM / "gps-time-websdr.service", SYSTEM / "gps-time-websdr-gate.service",
                  SYSTEM / "gps-time-websdr-signout.service", SYSTEM / "websdr-handoff"):
            code = "\n".join(ln for ln in p.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("#"))
            for word in ("chrony", "gpsd", "pps-gpio", "/boot/", "config.txt"):
                self.assertNotIn(word, code, f"{p.name}: {word}")

    def test_installer_runs_it_without_failing_the_install(self):
        text = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn('bash scripts/websdr.sh \\\n  || echo "Warning:', text)
        self.assertLess(text.index("bash scripts/sdr-stack.sh"), text.index("bash scripts/websdr.sh"))

    def test_signing_key_is_pinned(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(f'KEY_FPR="{FPR}"', text)
        self.assertIn('[ "$GOT" = "$KEY_FPR" ]', text)


STUB = """#!/bin/bash
echo "$(basename "$0") $*" >> "$STUB_LOG"
case "$(basename "$0")" in
  dpkg) exit "${STUB_DPKG_RC:-1}" ;;
  systemctl)
    [ "$1" = is-enabled ] && exit "${STUB_ENABLED_RC:-1}"
    [ "$1" = is-active ] && exit "${STUB_ACTIVE_RC:-3}"
    exit 0 ;;
  curl) out=""; while [ $# -gt 0 ]; do [ "$1" = -o ] && out="$2"; shift; done; echo key > "$out"; exit 0 ;;
  gpg)
    if [ "$1" = --show-keys ]; then echo "pub:-:4096:1:B64EADD5CB69C981:::::"; echo "fpr:::::::::${STUB_FPR}:"; exit 0; fi
    out=""; while [ $# -gt 0 ]; do [ "$1" = -o ] && out="$2"; shift; done; echo binkey > "$out"; exit 0 ;;
  apt-get) exit "${STUB_APT_RC:-0}" ;;
esac
exit 0
"""


@unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "POSIX bash needed")
class TestScript(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for cmd in ("apt-get", "systemctl", "dpkg", "modprobe", "curl", "gpg", "chown", "udevadm",
                    "getent", "groupadd"):
            p = self.bin / cmd
            p.write_text(STUB)
            p.chmod(p.stat().st_mode | stat.S_IXUSR)
        self.root = self.tmp / "root"
        self.log = self.tmp / "calls.log"
        self.osr = self.tmp / "os-release"
        self.osr.write_text('PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\nVERSION_CODENAME=trixie\n')

    def run_script(self, sdr_env=None, **env):
        if sdr_env is not None:
            p = self.root / "etc/default/gps-time-sdr"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(sdr_env)
        base = {k: v for k, v in os.environ.items() if not k.startswith("GTP_")}
        base.update(PATH=f"{self.bin}:{os.environ['PATH']}", GTP_WEBSDR_TEST_ROOT=str(self.root),
                    GTP_WEBSDR_OS_RELEASE=str(self.osr), GTP_WEBSDR_PYTHON=sys.executable,
                    STUB_LOG=str(self.log), STUB_FPR=FPR)
        base.update(env)
        return subprocess.run(["bash", str(SCRIPT)], env=base, capture_output=True, text=True, timeout=60)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_active_session_is_left_alone_during_install_or_removal(self):
        path = self.root / "etc/systemd/system/gps-time-websdr.service"
        path.parent.mkdir(parents=True)
        path.write_text("[Unit]\n")
        for mode in ("1", "0"):
            result = self.run_script(GTP_WEBSDR=mode, STUB_ACTIVE_RC="0")
            self.assertEqual(result.returncode, 1)
            self.assertIn("stop the active web SDR session", result.stderr)
            self.assertEqual(path.read_text(), "[Unit]\n")
        self.assertEqual(self.calls(), ["systemctl is-active --quiet gps-time-websdr.service"] * 2)

    def test_unset_changes_nothing(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("not installed", r.stdout)
        self.assertEqual(self.calls(), [])

    def test_install_uses_the_1090_dongle_and_enables_nothing(self):
        r = self.run_script("GTP_SDR_PPS_SERIAL=00000pps\nGTP_SDR_1090_SERIAL=00001090\n", GTP_WEBSDR="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        env = (self.root / "etc/default/gps-time-websdr").read_text()
        self.assertIn("GTP_WEBSDR_SERIAL=00001090\n", env)
        self.assertIn("GTP_WEBSDR_PORT=8073\n", env)
        self.assertIn("GTP_WEBSDR_AUTH=0\n", env)                          # the login is off by default
        self.assertIn("GTP_WEBSDR_REMEMBER_DAYS=30\n", env)
        self.assertIn("GTP_WEBSDR_HF=off\n", env)
        self.assertIn("login off", r.stdout)
        key = self.root / "etc/gps-time-websdr/cookie-key"
        self.assertIsNotNone(gate.load_key(key))
        self.assertEqual(stat.S_IMODE(key.stat().st_mode), 0o600)
        self.assertTrue((self.root / "etc/systemd/system/gps-time-websdr-signout.service").is_file())
        marks = json.loads((self.root / "etc/openwebrx/bookmarks.d/gps-time-decoders.json").read_text())
        self.assertTrue(any(b["modulation"] == "ft8" for b in marks))
        self.assertIn("RuntimeMaxSec=4h", (self.root / "etc/systemd/system/gps-time-websdr.service.d/gps-time-max.conf").read_text())
        settings = json.loads((self.root / "var/lib/openwebrx/settings.json").read_text())
        self.assertEqual(settings["version"], 8)
        self.assertEqual(settings["sdrs"]["rtlsdr"]["device"], "serial=00001090")
        profiles = settings["sdrs"]["rtlsdr"]["profiles"]
        self.assertTrue({"2m", "70cm", "fm", "air", "noaa", "gtp-10m", "gtp-6m", "gtp-2m-digital"} <= set(profiles))
        self.assertFalse([k for k in profiles if k.startswith("gtp-hf-")])      # no HF unless asked
        self.assertIn("apt-get install -y direwolf wsjtx aprs-symbols csdr-skimmer", self.calls())
        self.assertNotIn("receiver_gps", settings)                         # no position given
        self.assertIn("trixie ./", (self.root / "etc/apt/sources.list.d/gps-time-openwebrx-plus.list").read_text())
        pw = self.root / "etc/gps-time-websdr/password"
        self.assertTrue(pw.is_file())
        self.assertIsNone(gate.load(pw))                                    # closed until the owner sets one
        self.assertEqual(stat.S_IMODE(pw.stat().st_mode), 0o600)
        self.assertNotIn("no password yet", r.stdout)                       # login off: no password asked for
        calls = self.calls()
        self.assertIn("systemctl mask openwebrx.service", calls)
        self.assertIn("blacklist dvb_usb_rtl28xxu", (self.root / "etc/modprobe.d/gps-time-rtl-sdr.conf").read_text())
        self.assertFalse([c for c in calls if c.startswith("systemctl enable") or c.startswith("systemctl start")])
        self.assertFalse([c for c in calls if "chrony" in c or "gpsd" in c])

    def test_an_existing_openwebrx_settings_file_keeps_its_profiles(self):
        data = self.root / "var/lib/openwebrx"
        data.mkdir(parents=True)
        (data / "settings.json").write_text(json.dumps({"version": 8, "receiver_name": "mine", "sdrs": {
            "a": {"type": "rtl_sdr", "device": "0", "profiles": {"x": {}}}, "b": {"type": "airspy"}}}))
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="websdr1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads((data / "settings.json").read_text())
        self.assertEqual(doc["receiver_name"], "mine")
        self.assertEqual(doc["sdrs"]["a"]["device"], "serial=websdr1")
        self.assertIn("x", doc["sdrs"]["a"]["profiles"])                       # the owner's own profile stays
        self.assertIn("gtp-10m", doc["sdrs"]["a"]["profiles"])
        self.assertNotIn("profiles", doc["sdrs"]["b"])
        self.assertNotIn("device", doc["sdrs"]["b"])
        self.assertTrue((data / "settings.json.gps-time-prev").is_file())

    def test_settings_without_an_rtl_sdr_get_one_pinned_to_an_exact_serial(self):
        # The owner's Pi: settings.json had no RTL-SDR device ("0 RTL-SDR device(s) ... set"), so
        # OpenWebRX+ used its built-in device with no serial. 00000001 is a common factory serial,
        # and a bare one is read as device index 1 when the serials can't be read.
        data = self.root / "var/lib/openwebrx"
        data.mkdir(parents=True)
        for before in ({"version": 8, "receiver_name": "mine"},
                       {"version": 8, "sdrs": {"b": {"type": "airspy", "name": "theirs"}}},
                       {"version": 8, "sdrs": {}}):
            (data / "settings.json").write_text(json.dumps(before))
            r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="00000001")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            doc = json.loads((data / "settings.json").read_text())
            rtl = [d for d in doc["sdrs"].values() if d.get("type") == "rtl_sdr"]
            self.assertEqual(len(rtl), 1, doc)
            self.assertEqual(rtl[0]["device"], "serial=00000001")
            self.assertTrue({"2m", "gtp-10m"} <= set(rtl[0]["profiles"]))
            self.assertIn("no RTL-SDR device in settings.json; added", r.stdout)
            self.assertIn("1 RTL-SDR device(s) in OpenWebRX+ set to serial 00000001", r.stdout)
            self.assertNotIn("0 RTL-SDR device(s)", r.stdout)
            if "receiver_name" in before:
                self.assertEqual(doc["receiver_name"], "mine")
            if "b" in before.get("sdrs", {}):
                self.assertEqual(doc["sdrs"]["b"], {"type": "airspy", "name": "theirs"})
        # A second run finds the device it added and doesn't add another.
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="00000001")
        self.assertNotIn("added", r.stdout)
        doc = json.loads((data / "settings.json").read_text())
        self.assertEqual(len([d for d in doc["sdrs"].values() if d.get("type") == "rtl_sdr"]), 1)

    def test_the_dongles_are_given_to_plugdev_and_the_rule_applied_now(self):
        # rtl_connector's "usb_open error -3" is libusb's ACCESS error.
        r = self.run_script("GTP_SDR_1090_SERIAL=00001090\n", GTP_WEBSDR="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rule = (self.root / "etc/udev/rules.d/61-gps-time-rtl-sdr.rules").read_text()
        for product in ("2832", "2838"):
            self.assertIn(f'ATTR{{idVendor}}=="0bda", ATTR{{idProduct}}=="{product}", MODE="0660", GROUP="plugdev"', rule)
        self.assertNotIn("0666", rule)
        calls = self.calls()
        self.assertIn("udevadm control --reload-rules", calls)
        self.assertIn("udevadm trigger --subsystem-match=usb --attr-match=idVendor=0bda", calls)
        self.assertLess(calls.index("udevadm control --reload-rules"),
                        calls.index("udevadm trigger --subsystem-match=usb --attr-match=idVendor=0bda"))
        self.assertIn("no RTL-SDR is plugged in now", r.stdout)
        unit = (SYSTEM / "gps-time-websdr.service").read_text()
        self.assertIn("SupplementaryGroups=plugdev", unit)
        self.assertIn("DeviceAllow=char-usb_device rw", unit)

    def fake_dongle(self, name, serial, mode=0o600, devnum=4):
        d = self.root / "sys/bus/usb/devices" / name
        d.mkdir(parents=True)
        for k, v in {"idVendor": "0bda", "idProduct": "2838", "serial": serial,
                     "busnum": "1", "devnum": str(devnum)}.items():
            (d / k).write_text(v + "\n")
        node = self.root / "dev/bus/usb/001" / ("%03d" % devnum)
        node.parent.mkdir(parents=True, exist_ok=True)
        node.write_text("")
        node.chmod(mode)

    def test_the_dongle_report_names_access_missing_and_shared_serials(self):
        self.fake_dongle("1-1.2", "00000001", devnum=4)
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="00000001")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("RTL-SDR at USB 1-1.2: serial 00000001", r.stdout)
        self.assertIn("plugdev can't open it", r.stdout)              # a root-only node: the -3 case
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="00001090")
        self.assertIn("no plugged-in RTL-SDR has serial 00001090", r.stdout)
        self.fake_dongle("1-1.3", "00000001", devnum=5)
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="00000001")
        self.assertIn("2 RTL-SDRs have serial 00000001", r.stdout)
        self.assertIn("rtl_eeprom", r.stdout)
        self.assertFalse([c for c in self.calls() if c.startswith("rtl_eeprom")])  # never run by us

    def test_online_receiver_lists_are_never_downloaded(self):
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="websdr1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("online receiver, repeater and EIBI lists are off", r.stdout)
        data = self.root / "var/lib/openwebrx"
        for name, period in (("receivers.json", 86400), ("repeaters.json", 7 * 86400), ("eibi.json", 86400)):
            f = data / name
            self.assertEqual(json.loads(f.read_text()), [])
            # OpenWebRX+'s WebAgent.refresh(): fetches only when the file is empty or
            # time.time() - mtime >= its refresh period. Never true before 2037.
            self.assertGreater(f.stat().st_size, 0)
            self.assertEqual(int(f.stat().st_mtime), 2145830400)
            self.assertLess(time.time() - f.stat().st_mtime, period)
            self.assertLess(2145830400, 2 ** 31)                   # a 32-bit time_t holds it

    def dongle_dropin(self):
        return (self.root / "etc/systemd/system/gps-time-websdr.service.d/gps-time-dongle.conf").read_text()

    def test_only_the_service_on_its_dongle_pauses(self):
        sdr_env = "GTP_SDR_1090_SERIAL=1090\nGTP_SDR_978_SERIAL=978\n"
        for serial, conflicts in (("1090", "gps-time-readsb.service readsb.service"),
                                  ("978", "gps-time-dump978.service gps-time-skyaware978.service"),
                                  ("free1", None)):
            with self.subTest(serial):
                r = self.run_script(sdr_env, GTP_WEBSDR="1", GTP_WEBSDR_SERIAL=serial)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                d = self.dongle_dropin()
                env = (self.root / "etc/default/gps-time-websdr").read_text()
                if conflicts:
                    self.assertIn(f"\nConflicts={conflicts}\n", d)
                    self.assertIn(f"\nAfter={conflicts}\n", d)
                    self.assertIn(f'GTP_WEBSDR_SHARES="{conflicts}"\n', env)
                else:
                    self.assertNotIn("Conflicts=", d)
                    self.assertIn('GTP_WEBSDR_SHARES=""\n', env)
                    self.assertIn("nothing pauses", r.stdout)
        self.run_script(GTP_WEBSDR="0")
        self.assertFalse((self.root / "etc/systemd/system/gps-time-websdr.service.d").exists())

    def test_refusals_change_nothing(self):
        cases = [
            ({}, None),                                                                      # no serial at all
            ({"GTP_WEBSDR_SERIAL": "a b; rm -rf /"}, None),
            ({}, "GTP_SDR_PPS_SERIAL=00000pps\nGTP_SDR_1090_SERIAL=00000pps\n"),             # the PPS dongle
            ({"GTP_WEBSDR_SERIAL": "x1", "GTP_WEBSDR_PORT": "80"}, None),
            ({"GTP_WEBSDR_SERIAL": "x1", "GTP_WEBSDR_PORT": "8074"}, None),
            ({"GTP_WEBSDR_SERIAL": "x1", "GTP_WEBSDR_MAX_HOURS": "0"}, None),
            ({"GTP_WEBSDR_SERIAL": "x1", "STUB_FPR": "0" * 40}, None),                      # a different key
            ({"GTP_WEBSDR_SERIAL": "x1", "GTP_WEBSDR_AUTH": "maybe"}, None),
            ({"GTP_WEBSDR_SERIAL": "x1", "GTP_WEBSDR_REMEMBER_DAYS": "0"}, None),
            ({"GTP_WEBSDR_SERIAL": "x1", "GTP_WEBSDR_REMEMBER_DAYS": "366"}, None),
            ({"GTP_WEBSDR_SERIAL": "x1", "GTP_WEBSDR_HF": "upconverter"}, None),
        ]
        for env, sdr_env in cases:
            with self.subTest(env=env, sdr=sdr_env):
                shutil.rmtree(self.root, True)
                self.log.unlink(missing_ok=True)
                r = self.run_script(sdr_env, GTP_WEBSDR="1", **env)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("nothing changed", r.stderr)
                self.assertFalse((self.root / "etc/systemd").exists())
                self.assertFalse([c for c in self.calls() if c.startswith("apt-get")])

    def test_an_unsupported_release_is_refused(self):
        self.osr.write_text("VERSION_CODENAME=bullseye\n")
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="x1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("bookworm and trixie", r.stderr)

    def test_an_owners_own_openwebrx_is_left_alone(self):
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="x1", STUB_DPKG_RC="0", STUB_ENABLED_RC="0")
        self.assertEqual(r.returncode, 1)
        self.assertIn("left as it is", r.stderr)
        self.assertNotIn("systemctl mask openwebrx.service", self.calls())

    def test_apt_failure_takes_the_repository_out_again(self):
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="x1", STUB_APT_RC="100")
        self.assertEqual(r.returncode, 1)
        self.assertFalse((self.root / "etc/apt/sources.list.d/gps-time-openwebrx-plus.list").exists())
        self.assertFalse((self.root / "etc/systemd/system/gps-time-websdr.service").exists())

    def test_hf_profiles_are_added_and_removed_again(self):
        data = self.root / "var/lib/openwebrx/settings.json"
        r = self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="x1", GTP_WEBSDR_HF="direct", GTP_WEBSDR_AUTH="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        prof = json.loads(data.read_text())["sdrs"]["rtlsdr"]["profiles"]
        hf = {k: v for k, v in prof.items() if k.startswith("gtp-hf-")}
        self.assertTrue(hf)
        self.assertEqual({v["direct_sampling"] for v in hf.values()}, {2})      # the Q branch
        self.assertNotIn("direct_sampling", prof["gtp-10m"])
        self.assertIn("login on, but no password yet", r.stdout)
        self.assertIn("GTP_WEBSDR_AUTH=1\n", (self.root / "etc/default/gps-time-websdr").read_text())
        key = (self.root / "etc/gps-time-websdr/cookie-key").read_text()
        self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_HF="native")
        prof = json.loads(data.read_text())["sdrs"]["rtlsdr"]["profiles"]
        self.assertEqual({v["direct_sampling"] for k, v in prof.items() if k.startswith("gtp-hf-")}, {0})
        self.assertEqual((self.root / "etc/gps-time-websdr/cookie-key").read_text(), key)   # kept: no sign-out
        self.assertIn("GTP_WEBSDR_AUTH=1\n", (self.root / "etc/default/gps-time-websdr").read_text())   # kept
        self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_HF="off")
        prof = json.loads(data.read_text())["sdrs"]["rtlsdr"]["profiles"]
        self.assertFalse([k for k in prof if k.startswith("gtp-hf-")])

    def test_settings_are_kept_between_runs_and_off_removes_units(self):
        self.run_script(GTP_WEBSDR="1", GTP_WEBSDR_SERIAL="x1", GTP_WEBSDR_PORT="9073", GTP_WEBSDR_MAX_HOURS="2")
        r = self.run_script(GTP_WEBSDR="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        env = (self.root / "etc/default/gps-time-websdr").read_text()
        self.assertIn("GTP_WEBSDR_SERIAL=x1\n", env)
        self.assertIn("GTP_WEBSDR_PORT=9073\n", env)
        r = self.run_script(GTP_WEBSDR="0")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        units = self.root / "etc/systemd/system"
        self.assertFalse((units / "gps-time-websdr.service").exists())
        self.assertFalse((units / "gps-time-websdr-gate.service").exists())
        self.assertFalse((units / "gps-time-websdr-signout.service").exists())
        self.assertFalse((self.root / "etc/openwebrx/bookmarks.d/gps-time-decoders.json").exists())
        self.assertFalse((self.root / "etc/openwebrx/openwebrx.conf.d/gps-time.conf").exists())
        self.assertTrue((self.root / "etc/default/gps-time-websdr").exists())
        self.assertTrue((self.root / "etc/gps-time-websdr/password").exists())


if __name__ == "__main__":
    unittest.main()

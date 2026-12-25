"""Offline Module A entry point tests with real bar selection and temporary state."""
import io
import os
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from lib.market_hours import ET_TZ


class DailyRangeTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "module_a.json"
        self.original = '{"last_push_date":"2026-12-23"}'
        self.path.write_text(self.original)
        self.enterContext(patch.dict(os.environ, FORCE_RUN="false"))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.send = self.enterContext(patch("lib.telegram.send_message"))
        self.alert = self.enterContext(patch("lib.telegram.send_error_alert"))
        self.clock = self.enterContext(patch("lib.market_hours.now_et"))
        self.enterContext(patch("lib.data.fetch_intraday_bars", side_effect=self.bars))
        self.sessions = self.enterContext(patch(
            "lib.data.fetch_session_aggregates",
            return_value=pd.DataFrame({"High": [110]*10, "Low": [90]*10}),
        ))
        # Bind the mock sender before run() captures its default argument.
        self.main = runpy.run_module("modules.daily_range")["main"]
        self.main.__globals__["STATE_PATH"] = self.path
        self.session("2026-12-24")

    def session(self, day):
        self.target = ET_TZ.localize(datetime.fromisoformat(day + "T18:00"))
        self.clock.return_value = self.target + timedelta(minutes=1)
        self.times = dict.fromkeys(("NQ=F", "YM=F"), self.target)

    def bars(self, ticker, **kwargs):
        stamp = self.times[ticker]
        if stamp is None:
            return pd.DataFrame()
        return pd.DataFrame({"Open": [100.]}, index=pd.DatetimeIndex([stamp]))

    def assert_skipped(self):
        self.assertEqual(self.main(), 0)
        self.send.assert_not_called()
        self.alert.assert_not_called()
        self.sessions.assert_not_called()
        self.assertEqual(self.path.read_text(), self.original)
        self.assertIn("expected=" + self.target.isoformat(), self.output.getvalue())

    def test_holiday_fallback(self):
        for day in ("2026-12-24", "2026-12-31"):
            with self.subTest(day=day):
                self.session(day)
                stale = self.target - timedelta(hours=5)
                self.times = dict.fromkeys(self.times, stale)
                self.assert_skipped()
                self.assertIn("actual=" + stale.isoformat(), self.output.getvalue())

    def test_one_wrong_bar(self):
        for ticker, delta in (("NQ=F", -300), ("YM=F", 1), ("YM=F", 300)):
            with self.subTest(ticker=ticker, delta=delta):
                self.session("2026-07-06")
                self.times[ticker] += timedelta(seconds=delta)
                self.assert_skipped()

    def test_force_outside_window(self):
        os.environ["FORCE_RUN"] = "true"
        self.clock.return_value = self.target + timedelta(hours=3)
        self.times["YM=F"] -= timedelta(days=1)
        self.assert_skipped()

    def test_missing_then_retry_and_dedup(self):
        self.times["NQ=F"] = None
        self.assert_skipped()
        self.assertIn("actual=missing", self.output.getvalue())
        self.times["NQ=F"] = self.target
        self.clock.return_value += timedelta(minutes=15)
        self.assertEqual(self.main(), 0)
        self.assertIn("2026-12-24", self.path.read_text())
        self.assertEqual(self.main(), 0)
        self.send.assert_called_once()

    def test_exact_across_dst(self):
        for day in ("2026-01-05", "2026-03-08", "2026-07-06", "2026-11-01"):
            with self.subTest(day=day):
                self.session(day)
                self.send.reset_mock()
                self.assertEqual(self.main(), 0)
                self.send.assert_called_once()
                self.assertIn(day, self.path.read_text())
                stamp = self.target.isoformat()
                for ticker in self.times:
                    self.assertIn(
                        f"{ticker} expected={stamp} actual={stamp}, validated",
                        self.output.getvalue(),
                    )

    def test_each_missing_or_stale(self):
        for ticker in ("NQ=F", "YM=F"):
            for missing in (True, False):
                with self.subTest(ticker=ticker, missing=missing):
                    self.session("2026-12-27")
                    stale = self.target - timedelta(days=3)
                    self.times[ticker] = None if missing else stale
                    self.assert_skipped()
                    actual = "missing" if missing else stale.isoformat()
                    self.assertIn(
                        f"{ticker} expected={self.target.isoformat()} actual={actual}",
                        self.output.getvalue(),
                    )

    def test_failed_delivery(self):
        self.send.side_effect = RuntimeError("mock delivery failure")
        self.assertEqual(self.main(), 1)
        self.alert.assert_called_once()
        self.assertEqual(self.path.read_text(), self.original)

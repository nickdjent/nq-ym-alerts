import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

from modules import exhaustion_signal as c


def bars(end, freq, last):
    index = pd.date_range(end=end, freq=freq, periods=50)
    return pd.DataFrame({"Close": [100.] * 49 + [last]}, index=index)


class ModuleCDataTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = pd.Timestamp("2026-12-30 15:47", tz="US/Eastern")
        for key, value in dict(STATE_DIR=Path(tmp.name), now_et=lambda: self.now,
                               is_market_open=lambda: True).items():
            p = patch.object(c, key, value)
            p.start()
            self.addCleanup(p.stop)
        self.hour = bars(self.now.floor("h") - timedelta(hours=1), "h", 101.)
        self.five = bars(self.now.floor("5min") - timedelta(minutes=5), "5min", 99.)

    @patch("modules.exhaustion_signal.fetch_intraday_bars")
    def test_isolated_failure_and_entry_dedup(self, fetch):
        fetch.side_effect = [self.hour, RuntimeError("empty"), self.hour, self.five,
                             self.hour, RuntimeError("empty"), self.hour]
        send = Mock()
        self.assertFalse(c.run(send))
        self.assertFalse(c.run(send))
        self.assertEqual(send.call_count, 2)
        self.assertIn("YM", send.call_args_list[0].args[0])
        self.assertIn("NQ=F", send.call_args.args[0])
        self.assertTrue(c.load_state("YM=F")["alerted_entry"])
        self.assertFalse(c._ticker_to_state_path("NQ=F").exists())

    @patch("modules.exhaustion_signal.fetch_intraday_bars")
    def test_expired_window(self, fetch):
        fetch.return_value = self.hour
        self.now += timedelta(hours=4)
        self.assertTrue(c.run(self.fail))
        self.assertEqual([x.args[1] for x in fetch.call_args_list], ["60m", "60m"])

    @patch("modules.exhaustion_signal.fetch_intraday_bars")
    def test_combined_cooldown(self, fetch):
        fetch.side_effect = RuntimeError("empty")
        send = Mock()
        for minutes in (0, 59, 1):
            self.now += timedelta(minutes=minutes)
            self.assertFalse(c.run(send))
        self.assertEqual(send.call_count, 2)
        for ticker, _ in c.TICKERS:
            self.assertIn(ticker, send.call_args.args[0])

    @patch("modules.exhaustion_signal.fetch_intraday_bars")
    def test_bad_bars(self, fetch):
        fetch.return_value = self.five.iloc[:-1]
        with self.assertRaisesRegex(c.BarsUnavailable, "預期"):
            c._bars("NQ=F", "5m")
        self.five.iloc[-1, 0] = float("inf")
        fetch.return_value = self.five
        with self.assertRaisesRegex(c.BarsUnavailable, "數值"):
            c._bars("NQ=F", "5m")

    @patch("lib.data._time.sleep")
    @patch("lib.data.yf.download")
    def test_fallback(self, download, sleep):
        frame = self.five.assign(Open=100., High=100., Low=99., Volume=1)
        download.side_effect = [pd.DataFrame(), frame]
        with patch("lib.data.now_et", return_value=self.now):
            result = c._bars("NQ=F", "5m")
        self.assertEqual(result.index[-1], frame.index[-1])
        self.assertEqual([x.kwargs["period"] for x in download.call_args_list], ["5d", "1mo"])

import contextlib
import io
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from scripts import check_youtube_oauth as h
from scripts import publish_youtube as p

class OAuthHealthTests(unittest.TestCase):
    def at(self, day): return datetime(2026,12,day,0,0,tzinfo=timezone.utc)
    def test_testing_deadline(self):
        cfg={"mode":"TESTING","renew_before_utc":"2026-12-30T00:00:00+00:00"}
        self.assertIn("PASS",h.check_lifecycle(cfg,self.at(25)))
        self.assertIn("WARN",h.check_lifecycle(cfg,self.at(29)))
        with self.assertRaises(p.GateError): h.check_lifecycle(cfg,self.at(30))
    def test_production_pending_is_not_claimed_durable(self):
        self.assertIn("WARN",h.check_lifecycle({"mode":"PRODUCTION_PENDING_VALIDATION"},self.at(25)))
    def test_unknown_mode_fails_closed(self):
        with self.assertRaises(p.GateError):h.check_lifecycle({"mode":"UNKNOWN"},self.at(25))
    def test_health_calls_only_read_channel(self):
        with patch.object(p,"oauth",return_value="DUMMY_TEST_TOKEN") as auth, patch.object(p,"channel",return_value="uploads") as channel, patch.object(p,"upload") as upload, patch.object(p,"persist") as persist, contextlib.redirect_stdout(io.StringIO()) as out:
            h.health({"mode":"PRODUCTION_AUTHENTICATED"},self.at(25))
            auth.assert_called_once()
            channel.assert_called_once_with("DUMMY_TEST_TOKEN")
            upload.assert_not_called()
            persist.assert_not_called()
            self.assertNotIn("DUMMY_TEST_TOKEN",out.getvalue())
    def test_bad_channel_blocks(self):
        with patch.object(p,"oauth",return_value="DUMMY_TEST_TOKEN"),patch.object(p,"channel",side_effect=p.GateError("wrong channel")),patch.object(p,"upload") as upload:
            with self.assertRaises(p.GateError): h.health({"mode":"PRODUCTION_AUTHENTICATED"},self.at(25))
            upload.assert_not_called()

if __name__=="__main__":unittest.main()

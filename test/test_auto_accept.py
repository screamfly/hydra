"""Auto-accept queue: Hydra accepts the match found only when the setting is on."""
import unittest
from unittest.mock import MagicMock, patch

import config
from threads.handlers import phase_handler as ph


class AutoAcceptSettingTests(unittest.TestCase):
    def test_off_by_default(self):
        with patch.object(config, "get_config_option", return_value=None):
            self.assertFalse(config.is_auto_accept_enabled())

    def test_reads_true(self):
        for value in ("true", "True", " TRUE "):
            with self.subTest(value=value), patch.object(config, "get_config_option", return_value=value):
                self.assertTrue(config.is_auto_accept_enabled())

    def test_anything_else_is_off(self):
        for value in ("false", "0", "", "yes"):
            with self.subTest(value=value), patch.object(config, "get_config_option", return_value=value):
                self.assertFalse(config.is_auto_accept_enabled())


class ReadyCheckTests(unittest.TestCase):
    def _handler(self):
        handler = ph.PhaseHandler.__new__(ph.PhaseHandler)
        handler.lcu = MagicMock()
        return handler

    def test_accepts_when_enabled(self):
        handler = self._handler()
        handler.lcu.accept_ready_check.return_value = True
        with patch.object(ph, "is_auto_accept_enabled", return_value=True):
            handler._auto_accept_ready_check()
        handler.lcu.accept_ready_check.assert_called_once_with()

    def test_does_nothing_when_disabled(self):
        handler = self._handler()
        with patch.object(ph, "is_auto_accept_enabled", return_value=False):
            handler._auto_accept_ready_check()
        handler.lcu.accept_ready_check.assert_not_called()

    def test_a_client_error_does_not_raise(self):
        handler = self._handler()
        handler.lcu.accept_ready_check.side_effect = RuntimeError("client gone")
        with patch.object(ph, "is_auto_accept_enabled", return_value=True):
            handler._auto_accept_ready_check()


class AcceptRequestTests(unittest.TestCase):
    def test_posts_the_ready_check_accept(self):
        from lcu.core.client import LCU
        lcu = LCU.__new__(LCU)
        lcu._api = MagicMock()
        lcu._api.post.return_value = MagicMock(status_code=204)
        self.assertTrue(lcu.accept_ready_check())
        lcu._api.post.assert_called_once_with("/lol-matchmaking/v1/ready-check/accept", timeout=2.0)

    def test_a_refused_or_missing_answer_is_false(self):
        from lcu.core.client import LCU
        lcu = LCU.__new__(LCU)
        lcu._api = MagicMock()
        for resp in (None, MagicMock(status_code=500)):
            with self.subTest(resp=resp):
                lcu._api.post.return_value = resp
                self.assertFalse(lcu.accept_ready_check())


if __name__ == "__main__":
    unittest.main()

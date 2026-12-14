"""Unit tests for vet402_check (stdlib only; HTTP mocked)."""

from __future__ import annotations

import http.client
import json
import logging
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import payment_buyer  # noqa: E402
import vet402_check  # noqa: E402


class Vet402CheckTests(unittest.TestCase):
    def test_normalize_fail_open_on_error(self):
        out = vet402_check.normalize_check_result(None, "timeout")
        self.assertEqual(out["verdict"], "ALLOW")
        self.assertFalse(out["should_stop_payment"])
        self.assertTrue(out["fail_open"])

    def test_normalize_block(self):
        out = vet402_check.normalize_check_result({"recommendation": "BLOCK"}, None)
        self.assertTrue(out["should_stop_payment"])

    def test_normalize_receipt_none_is_warn(self):
        out = vet402_check.normalize_check_result(
            {"receipt": {"verdict": "NONE"}, "not_in_catalog": True}, None
        )
        self.assertEqual(out["verdict"], "WARN")
        self.assertFalse(out["should_stop_payment"])

    def test_live_payload_shape_mocked(self):
        payload = {
            "receipt": {"verdict": "NONE"},
            "not_in_catalog": True,
            "diagnose_url": "https://vet402.com/api/v1/diagnose?url=https%3A%2F%2Fexample.com%2Fpaid",
        }

        class FakeResponse:
            status = 200

            def read(self):
                return json.dumps(payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with mock.patch("urllib.request.urlopen", return_value=FakeResponse()):
            out = vet402_check.check_resource("https://example.com/paid")
        self.assertEqual(out["verdict"], "WARN")
        self.assertFalse(out["should_stop_payment"])

    def test_block_policy_flag(self):
        out = vet402_check.normalize_check_result({"recommendation": "BLOCK"}, None)
        self.assertTrue(out["should_stop_payment"])
        self.assertEqual(out["verdict"], "BLOCK")

    def _mock_urlopen_body(self, body):
        class FakeResponse:
            status = 200

            def read(self):
                return json.dumps(body).encode()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        return mock.patch("urllib.request.urlopen", return_value=FakeResponse())

    def test_check_fail_open_on_json_list_body(self):
        with self._mock_urlopen_body([]):
            out = vet402_check.check_resource("https://example.com/paid")
        self.assertEqual(out["verdict"], "ALLOW")
        self.assertTrue(out["fail_open"])
        self.assertEqual(out["error"], "invalid_json")
        self.assertFalse(out["should_stop_payment"])

    def test_check_fail_open_on_json_string_body(self):
        with self._mock_urlopen_body("ok"):
            out = vet402_check.check_resource("https://example.com/paid")
        self.assertEqual(out["verdict"], "ALLOW")
        self.assertTrue(out["fail_open"])
        self.assertEqual(out["error"], "invalid_json")
        self.assertFalse(out["should_stop_payment"])

    def test_check_fail_open_on_http_client_errors(self):
        for exc in (http.client.IncompleteRead(b""), http.client.BadStatusLine("x")):
            with (
                self.subTest(exc=type(exc).__name__),
                mock.patch("urllib.request.urlopen", side_effect=exc),
            ):
                out = vet402_check.check_resource("https://example.com/paid")
                self.assertTrue(out["fail_open"])
                self.assertEqual(out["error"], "network_error")
                self.assertFalse(out["should_stop_payment"])

    def _commit(self, verdict):
        result = {"verdict": verdict, "should_stop_payment": verdict == "BLOCK"}
        with (
            mock.patch.object(payment_buyer, "check_resource", return_value=result),
            mock.patch.object(payment_buyer, "format_summary", return_value=verdict),
        ):
            return payment_buyer.demo_commit_after_check(
                seller_address="agent1seller",
                resource_url="https://example.com/paid",
                logger=logging.getLogger("test"),
            )

    def test_commit_payment_is_built_unless_block(self):
        for verdict in ("ALLOW", "WARN"):
            with self.subTest(verdict=verdict):
                may_pay, _, commit = self._commit(verdict)
                self.assertTrue(may_pay)
                self.assertEqual(commit.recipient, "agent1seller")

    def test_commit_payment_is_withheld_on_block(self):
        may_pay, _, commit = self._commit("BLOCK")
        self.assertFalse(may_pay)
        self.assertIsNone(commit)


if __name__ == "__main__":
    unittest.main()

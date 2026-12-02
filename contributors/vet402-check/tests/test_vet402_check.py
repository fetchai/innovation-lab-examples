"""Unit tests for vet402_check (stdlib only; HTTP mocked)."""

from __future__ import annotations

import http.client
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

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


if __name__ == "__main__":
    unittest.main()

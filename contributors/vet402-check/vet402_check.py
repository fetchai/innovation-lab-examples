"""
Free vet402 delivery check before paying an external x402 HTTP URL.

Policy encoded here (matches innovation-lab demo buyer guidance and keeps
fail-open when the check cannot be completed):
  * Only explicit BLOCK stops payment.
  * WARN is logged by the caller; payment may continue.
  * Transport/HTTP/JSON failures fail-open to ALLOW.
  * Successful check with no ALLOW/WARN/BLOCK recommendation → WARN (not BLOCK).
"""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

CHECK_BASE = "https://vet402.com/api/v1/check"
VERDICTS = frozenset({"ALLOW", "WARN", "BLOCK"})
HTTP_TIMEOUT_S = 15.0


def _upper_verdict(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    candidate = value.strip().upper()
    return candidate if candidate in VERDICTS else None


def fetch_check_payload(url: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """GET vet402 check JSON. Returns (payload, error_tag)."""
    query = urllib.parse.urlencode({"url": url})
    request = urllib.request.Request(
        f"{CHECK_BASE}?{query}",
        headers={
            "Accept": "application/json",
            "User-Agent": "innovation-lab-vet402-check/0.1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:
            if response.status != 200:
                return None, f"http_{response.status}"
            body = response.read().decode("utf-8", errors="replace")
            data = json.loads(body)
            if not isinstance(data, dict):
                return None, "invalid_json"
            return data, None
    except urllib.error.HTTPError as exc:
        return None, f"http_{exc.code}"
    except urllib.error.URLError:
        return None, "network_error"
    except json.JSONDecodeError:
        return None, "invalid_json"
    except TimeoutError:
        return None, "timeout"
    except (OSError, http.client.HTTPException):
        return None, "network_error"


def normalize_check_result(
    data: Optional[Dict[str, Any]], error: Optional[str]
) -> Dict[str, Any]:
    """Map vet402 JSON to buyer policy fields."""
    if error is not None or data is None:
        return {
            "verdict": "ALLOW",
            "should_stop_payment": False,
            "fail_open": True,
            "error": error or "check_unavailable",
            "record_url": None,
            "diagnose_url": None,
            "as_of": None,
        }

    verdict = _upper_verdict(data.get("recommendation"))
    if verdict is None:
        receipt = data.get("receipt") if isinstance(data.get("receipt"), dict) else {}
        verdict = _upper_verdict(receipt.get("verdict"))
    if verdict is None or verdict not in VERDICTS:
        verdict = "WARN"

    return {
        "verdict": verdict,
        "should_stop_payment": verdict == "BLOCK",
        "fail_open": False,
        "error": None,
        "record_url": data.get("record_url"),
        "diagnose_url": data.get("diagnose_url"),
        "as_of": data.get("as_of"),
        "not_in_catalog": data.get("not_in_catalog"),
        "note": data.get("note"),
    }


def check_resource(url: str) -> Dict[str, Any]:
    """Run one live check (or fail-open) for an x402 resource URL."""
    url = (url or "").strip()
    if not url:
        return {
            "verdict": "WARN",
            "should_stop_payment": False,
            "fail_open": False,
            "error": "missing_url",
            "record_url": None,
            "diagnose_url": None,
            "as_of": None,
        }
    payload, err = fetch_check_payload(url)
    out = normalize_check_result(payload, err)
    out["checked_url"] = url
    return out


def format_summary(result: Dict[str, Any]) -> str:
    """Human-readable one-liner for chat logs."""
    verdict = result.get("verdict", "?")
    parts = [f"vet402 verdict: {verdict}"]
    if result.get("fail_open"):
        parts.append("(check unavailable — fail-open)")
    if result.get("not_in_catalog"):
        parts.append("not_in_catalog")
    record = result.get("record_url")
    if record:
        parts.append(f"record: {record}")
    return " | ".join(parts)


if __name__ == "__main__":
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "https://example.com/paid"
    summary = check_resource(target)
    print(format_summary(summary))
    if summary.get("should_stop_payment"):
        raise SystemExit(2)

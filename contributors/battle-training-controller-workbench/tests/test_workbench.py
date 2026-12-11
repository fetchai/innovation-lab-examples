"""Offline unit tests for workbench.py — no network, no battle.training key.

Run:  python -m pytest tests/ -q

The local-test summary sample below is the real format of local-test.mjs
(captured from a 50-seed Season 3 run). The gate tests use the numbers from
a real 20-seed run, where brawler came in at 57.5% and failed the gate even
though the same controller passes at 50 seeds — that is why the default
seed count is 50, not 20.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx2

import workbench

SAMPLE_SUMMARY = """\
=== summary ===
games 400  W-L-D 278-122-0  win rate 69.5%  (192 ms/game)
  vs brawler  65-35-0
  vs holder   63-37-0
  vs random   93-7-0
  vs hunter   57-43-0
damage dealt/taken per game 392/372   refused orders per game 0.0   tick errors 0 in 0/400 games   matches aborted 0
replays verified 400/400
"""


def test_parser_defaults_to_demo():
    args = workbench.build_parser().parse_args([])
    assert args.command == "demo"
    assert args.controller == "controller.js"
    assert args.label == "v1"
    assert args.seeds == 50
    assert args.vs_opponents == "brawler,holder,random,hunter"
    assert args.rules == "s3"
    assert args.family is None


def test_parser_test_command_flags():
    args = workbench.build_parser().parse_args(
        [
            "test",
            "--seeds",
            "10",
            "--vs-opponents",
            "brawler",
            "--rules",
            "s2",
            "--family",
            "city",
        ]
    )
    assert args.command == "test"
    assert args.seeds == 10
    assert args.vs_opponents == "brawler"
    assert args.rules == "s2"
    assert args.family == "city"


def test_parser_upload_flags():
    args = workbench.build_parser().parse_args(
        ["upload", "--bot", "my-bot", "--label", "v2"]
    )
    assert args.command == "upload"
    assert args.bot == "my-bot"
    assert args.label == "v2"


def test_try_json_parses_and_falls_back():
    assert workbench.try_json('{"a": 1}') == {"a": 1}
    assert workbench.try_json("not json") == "not json"
    assert workbench.try_json("") == ""


def test_parse_local_test_output_real_format():
    results = workbench.parse_local_test_output(SAMPLE_SUMMARY)
    assert results["games"] == 400
    assert (results["wins"], results["losses"], results["draws"]) == (278, 122, 0)
    assert results["win_rate"] == 69.5
    assert results["vs"]["brawler"] == (65, 35, 0)
    assert results["vs"]["holder"] == (63, 37, 0)
    assert results["vs"]["random"] == (93, 7, 0)
    assert results["vs"]["hunter"] == (57, 43, 0)
    assert results["damage_dealt"] == 392
    assert results["damage_taken"] == 372
    assert results["refused_per_game"] == 0.0
    assert results["tick_errors"] == 0


def test_parse_local_test_output_raises_without_summary():
    try:
        workbench.parse_local_test_output("no games here\n")
    except ValueError as exc:
        assert "no summary block" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def _results(win_rate, brawler, hunter, tick_errors=0):
    return {
        "games": 400,
        "wins": 278,
        "losses": 122,
        "draws": 0,
        "win_rate": win_rate,
        "vs": {"brawler": brawler, "hunter": hunter},
        "damage_dealt": 392,
        "damage_taken": 372,
        "refused_per_game": 0.0,
        "tick_errors": tick_errors,
    }


def test_check_gates_passes_good_result():
    passed, reasons = workbench.check_gates(_results(69.5, (65, 35, 0), (57, 43, 0)))
    assert passed is True
    assert reasons == []


def test_check_gates_fails_low_brawler():
    # Real 20-seed numbers: brawler 23-17-0 = 57.5% < 60% gate.
    passed, reasons = workbench.check_gates(_results(66.3, (23, 17, 0), (24, 16, 0)))
    assert passed is False
    assert any("brawler" in reason for reason in reasons)


def test_check_gates_fails_low_overall_and_hunter():
    passed, reasons = workbench.check_gates(_results(45.0, (65, 35, 0), (40, 60, 0)))
    assert passed is False
    assert any("overall" in reason for reason in reasons)
    assert any("hunter" in reason for reason in reasons)


def test_check_gates_fails_on_tick_errors():
    passed, reasons = workbench.check_gates(
        _results(69.5, (65, 35, 0), (57, 43, 0), tick_errors=3)
    )
    assert passed is False
    assert any("tick errors" in reason for reason in reasons)


def test_ensure_sdk_skips_existing_files(tmp_path):
    for name in ("arena-sim.mjs", "local-test.mjs"):
        (tmp_path / name).write_text("// existing\n", encoding="utf-8")
    workbench.ensure_sdk(tmp_path)
    for name in ("arena-sim.mjs", "local-test.mjs"):
        assert (tmp_path / name).read_text(encoding="utf-8") == "// existing\n"


class _FakeResponse:
    """Minimal httpx response: bytes + a Content-Length header."""

    def __init__(self, data, content_length=None):
        self.content = data
        self.headers = {
            "Content-Length": str(
                len(data) if content_length is None else content_length
            )
        }

    def raise_for_status(self):
        return None


class _FakeClient:
    """Minimal httpx.Client returning canned responses in order."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, url):
        self.calls += 1
        resp = self._responses.pop(0)
        if isinstance(resp, Exception):
            raise resp
        return resp


def test_ensure_sdk_retries_after_failed_attempt(tmp_path, monkeypatch):
    timeout = httpx2.ReadTimeout(
        "timed out", request=httpx2.Request("GET", "https://example.invalid")
    )
    fake = _FakeClient(
        [timeout, _FakeResponse(b"// fake\n"), _FakeResponse(b"// fake\n")]
    )
    monkeypatch.setattr(httpx2, "Client", lambda *a, **k: fake)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    workbench.ensure_sdk(tmp_path)
    assert fake.calls == 3  # 1 failed + 2 files downloaded
    for name in ("arena-sim.mjs", "local-test.mjs"):
        assert (tmp_path / name).read_text(encoding="utf-8") == "// fake\n"


def test_ensure_sdk_raises_after_repeated_truncation(tmp_path, monkeypatch):
    fake = _FakeClient([_FakeResponse(b"// part", content_length=100)] * 3)
    monkeypatch.setattr(httpx2, "Client", lambda *a, **k: fake)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    try:
        workbench.ensure_sdk(tmp_path)
    except RuntimeError as exc:
        assert "could not download" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")
    assert fake.calls == 3
    assert not (tmp_path / "arena-sim.mjs").exists()

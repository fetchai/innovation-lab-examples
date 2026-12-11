import csv
import importlib.util
import io
from pathlib import Path
from unittest import mock
from urllib.error import URLError

spec = importlib.util.spec_from_file_location(
    "version_audit", Path(__file__).resolve().parents[1] / "version-audit.py"
)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_exports_each_version_and_distinguishes_zero_from_missing():
    profile = {
        "name": "sample",
        "versions": [
            {"id": "ver_a", "label": "v1", "active": False, "rating": 980},
            {"id": "ver_b", "label": "=1+2", "active": True, "games": 0,
             "health": {"timeouts": 0, "exceptions": 2}},
        ],
    }
    output = io.StringIO()
    audit.export(audit.rows(profile), output)
    older, active = list(csv.DictReader(io.StringIO(output.getvalue())))
    assert older["timeouts"] == ""
    assert older["rating"] == "980"
    assert active["timeouts"] == active["games"] == "0"
    assert active["exceptions"] == "2"
    assert active["version"] == "'=1+2"


def test_failed_lookup_produces_no_partial_csv():
    with (
        mock.patch.object(audit, "fetch_profile", side_effect=[
            {"name": "sample", "versions": []}, URLError("unavailable"),
        ]),
        mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
        mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
    ):
        assert audit.main(["sample", "missing"]) == 1
        assert stdout.getvalue() == ""
        assert "unavailable" in stderr.getvalue()

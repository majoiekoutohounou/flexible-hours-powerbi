"""Checks on the structure of the report. The figures are recalculated by tools/expected_figures.py."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "flexible-hours.SemanticModel" / "definition"


def names():
    found = {}
    for f in (MODEL / "tables").glob("*.tmdl"):
        for kind in ("column", "measure"):
            for a, b in re.findall(rf"^\t{kind} (?:'([^']+)'|(\S+))", f.read_text(encoding="utf-8"), re.M):
                found[f.stem, a or b] = kind
    return found


def test_every_field_in_the_report_exists():
    known, used = names(), 0
    for f in (ROOT / "flexible-hours.Report").rglob("visual.json"):
        roles = json.loads(f.read_text(encoding="utf-8"))["visual"].get("query", {}).get("queryState", {})
        for role in roles.values():
            for p in role["projections"]:
                (kind, v), = p["field"].items()
                assert known[v["Expression"]["SourceRef"]["Entity"], v["Property"]] == kind.lower()
                used += 1
    assert used > 30


def test_every_measure_reference_exists():
    text = (MODEL / "tables" / "Hours.tmdl").read_text(encoding="utf-8").split("partition")[0]
    assert set(re.findall(r"\[([^\]]+)\]", text)) <= {n for (_, n) in names()}


def test_no_measure_has_the_name_of_a_column():
    low = [n.lower() for (_, n), kind in names().items() if kind == "measure"]
    assert len(low) == len(set(low))
    assert not set(low) & {n.lower() for (_, n), kind in names().items() if kind == "column"}


def test_a_day_with_a_repeated_time_is_left_out():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from expected_figures import days
    clock = [f"{h:02d}:{m}" for h in range(24) for m in ("00", "30")]
    good = pd.DataFrame(dict(date="2026-05-01", clock=clock, hour=[int(c[:2]) for c in clock], nature="Live",
                             consommation=np.arange(48.0), left=np.arange(48.0)[::-1], prevision_j1=1.0))
    bad = good.assign(date="2026-05-02")
    bad.loc[4, "clock"] = bad.loc[5, "clock"]
    t = days(pd.concat([good, bad, good.assign(date="2026-05-03")]))
    assert list(t.status) == ["OK", "Clock change: same time twice", "OK"]
    assert (t.naive[0], t.real[0]) == (0, 21)

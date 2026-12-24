"""Recalculate the figures of the report in Python, with the same rules.

python tools/expected_figures.py folder_with_the_two_csv_files
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def load(folder):
    d = pd.concat([pd.read_csv(Path(folder) / f"eco2mix-national-{k}.csv", encoding="utf-8-sig") for k in ("cons-def", "tr")])
    t = pd.to_datetime(d["date_heure"], utc=True).dt.tz_convert("Europe/Paris")
    d = d.assign(date=t.dt.strftime("%Y-%m-%d"), hour=t.dt.hour, clock=t.dt.strftime("%H:%M"), nature=np.where(d["nature"].str.contains("temps"), "Live", "Verified"))
    d = d[t.dt.minute.isin([0, 30])]
    d["left"] = d["consommation"] - d["solaire"] - d["eolien"]
    return d.assign(gap=d["consommation"] - d["prevision_j1"])


def best_start(rows, col):
    v = rows.groupby("hour")[col].mean().to_numpy()
    return int(np.argmin(v[:-2] + v[1:-1] + v[2:]))


def days(d):
    out, last = [], d["date"].max()
    for date, g in d.groupby("date"):
        ok = g["left"].notna().sum() == 48 and g["clock"].nunique() == 48 and len(g) == 48
        status = "OK" if ok else "Day in progress" if date == last else "Clock change: same time twice" if len(g) > g["clock"].nunique() else "Values missing"
        out.append(dict(date=date, status=status, nature=g["nature"].iloc[0], peak=g["consommation"].max(), forecast=g["prevision_j1"].max(),
                        real=best_start(g, "left") if ok else None, naive=best_start(g, "consommation") if ok else None))
    t = pd.DataFrame(out)
    t["summer"] = t["date"].str[5:7].astype(int).between(4, 9)
    return t


def figures(d):
    t = days(d)
    ok, h = t[t.status == "OK"], d.merge(t.loc[t.status == "OK", ["date", "summer"]], on="date")
    pm = lambda s: round(100 * s.between(10, 16).mean(), 1)
    live = h[h.nature == "Live"]
    line, real = np.percentile(ok.forecast, 90), np.percentile(ok.peak, 90)
    alert = ok[ok.forecast >= line]
    slot = h["hour"].map(lambda x: "evening" if 18 <= x <= 20 else "night" if 3 <= x <= 5 else "afternoon" if 13 <= x <= 15 else None)
    s = h.assign(slot=slot).dropna(subset=["slot"]).groupby(["summer", "slot"])[["left", "consommation", "taux_co2"]].mean().round(1)
    return {"days": t.status.value_counts().to_dict(), "refused": t[t.status != "OK"][["date", "status"]].values.tolist(), "last_ok": ok.date.max(),
            "afternoon_best_demand_only": pm(ok.naive), "afternoon_best": pm(ok.real), "summer": pm(ok[ok.summer].real), "winter": pm(ok[~ok.summer].real),
            "live_error_pct": round(100 * live.gap.abs().sum() / live.consommation.sum(), 2), "alert_line": round(line), "alert_days": len(alert),
            "justified": int((alert.peak >= real).sum()), "today_forecast_peak": int(t.forecast.iloc[-1]),
            "gap_by_month": h.groupby([h.date.str[:7], "nature"]).gap.mean().round(0).astype(int).rename(lambda x: x).reset_index().values.tolist(),
            "slots": [[("summer" if i[0] else "winter"), i[1], *map(float, r)] for i, r in zip(s.index, s.values)]}


if __name__ == "__main__":
    print(json.dumps(figures(load(sys.argv[1])), indent=1, ensure_ascii=False))

"""Tests synthétiques de l'étude de confluence (screener/htf/confluence_study.py)."""
import pandas as pd

from screener.htf.confluence_study import _outcome, trigger_outcome


def _df(rows, freq="1h", start="2026-01-01"):
    idx = pd.date_range(start, periods=len(rows), freq=freq, tz="UTC")
    o, h, l, c = zip(*rows)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "volume": 1.0}, index=idx)


def test_outcome_reaction_and_failure():
    base = [(100, 100.5, 99.5, 100)]
    react = _df(base + [(100, 105.2, 100, 105), (105, 105.1, 98, 98.5)])
    assert _outcome(react, 0, 105, 106, a=5, horizon=5) == "réaction"
    fail = _df(base + [(100, 105.2, 103, 105), (105, 110, 105, 109)])
    assert _outcome(fail, 0, 105, 106, a=5, horizon=5) == "échec"
    assert _outcome(_df(base * 3), 0, 105, 106, a=5, horizon=2) == "non touchée"


def test_trigger_sweep_mss_gain():
    rows = [(100, 101, 99, 100), (100, 101.5, 99.6, 101), (101, 101.2, 98, 98.5),   # pivot bas 98
            (98.5, 102, 98.4, 101.8), (101.8, 105.5, 101.5, 105),                  # touche + balayage
            (105, 105.2, 100, 100.4), (100.4, 100.5, 97, 97.4),                    # MSS : clôture < 98
            (97.4, 97.5, 75, 76)]                                                  # cible 2 R
    h1 = _df(rows)
    t0 = h1.index[2]
    r = trigger_outcome(h1, t0, 104, 106, a=2, above=True, swing=1)
    assert r == "gain"

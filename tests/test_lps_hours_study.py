"""Étude des heures de LPS / LPSY (30/12) : fonctions pures, hors ligne."""
import numpy as np
import pandas as pd

from screener.htf.lps_hours_study import SESSIONS, best_window, lpsy, mc_test, mirror, race, session, shares, zigzag


def _df(path, start="2026-01-01"):
    c = np.array(path, float)
    i = pd.date_range(start, periods=len(c), freq="15min", tz="UTC")
    return pd.DataFrame({"open": c, "high": c + .2, "low": c - .2, "close": c, "volume": 1.0}, index=i)


def _scene(end):
    """Plage 100-110 (8 jours), cassure à 94, rebond à 98, puis `end`."""
    t = np.arange(8 * 96)
    rng = 105 + 5 * np.sin(2 * np.pi * t / 128)
    k = int(np.argmin(np.abs(rng[-128:] - 105))) - 128
    leg = lambda a, b: np.linspace(a, b, 40)
    return _df(np.concatenate([rng[:k], leg(rng[k], 94), leg(94, 98), leg(98, end), np.full(40, end)]))


def test_lpsy_validated_then_failed():
    ev, _ = lpsy(_scene(80))
    e = ev[(ev.ou == "apres") & ev.ok.eq(True)]
    assert len(e) == 1 and abs(e.prix.iloc[0] - 98.2) < .01 and e.t_casse.iloc[0] > e.t.iloc[0]
    ev, _ = lpsy(_scene(96.0 + 12))        # retour dans la plage : aucun LPSY après la cassure
    assert not ev[ev.ou == "apres"].ok.eq(True).any()


def test_lps_is_the_mirror():
    df = _scene(80)
    up = mirror(df).assign(**{c: lambda d, c=c: d[c] + 400 for c in ("open", "high", "low", "close")})
    a, b = lpsy(df)[0], lpsy(mirror(up))[0]
    assert list(a.t) == list(b.t) and list(a.ok) == list(b.ok)


def test_zigzag_confirms_after_the_pivot():
    c = np.array([0, 1, 2, 3, 2.5, 1.5, 1, 2, 3, 4.0])
    p = zigzag(c, c, np.ones(len(c)))
    assert (3, "H", 3.0, 5) in p and (6, "L", 1.0, 7) in p and all(x[3] > x[0] for x in p)


def test_race_same_bar_is_a_failure():
    assert race([1, 5], [0, -5], 0, 4, -4, 10) == (False, 1)
    assert race([1, 1], [0, -5], 0, 4, -4, 10) == (True, 1)
    assert race([1, 1], [0, 0], 0, 4, -4, 10)[0] is None


def test_sessions_cover_the_day_in_paris_time():
    assert sorted(h for v in SESSIONS.values() for h in v) == list(range(24))
    assert session(0) == "Creux 22h-1h"
    # 14h30 UTC = 15h30 l'hiver ; 13h30 UTC = 15h30 l'été : séance US dans les deux cas
    ts = pd.DatetimeIndex(["2026-01-05 14:30", "2026-07-06 13:30"], tz="UTC")
    assert shares(ts)[2] == 2


def test_mc_test():
    p = np.full(4, .25)
    assert mc_test(np.array([25, 25, 25, 25]), p) > .9 and mc_test(np.array([70, 10, 10, 10]), p) < .001


def test_best_window_corrects_for_the_choice():
    p = np.full(24, 1 / 24)
    o = np.full(24, 5)
    assert best_window(o, p, n=2000)[3] > .9
    o[[22, 23, 0]] = 25                      # fenêtre qui passe minuit
    w, a, b, pv = best_window(o, p, n=2000)
    assert w == (22, 1) and a > b and pv < .01

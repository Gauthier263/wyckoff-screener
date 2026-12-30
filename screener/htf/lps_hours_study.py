"""lps_hours_study.py — à quelle heure (Paris) se forment les LPSY et les LPS ? (30/12/2026)

Définitions **sur le prix seul**. Aucun filtre de volume : le Rvol(20) est bas la nuit par construction,
un critère « volume sec » fabriquerait donc une heure préférée. BTC et ETH spot Binance, 15m, 2018 → 2026.

- **Plage** : extrêmes des 5 jours d'avant (30 bougies 4h), haute de 2,5 à 10 ATR 4h, borne posée depuis ≥ 24 h.
- **Cassure** (SOW ; SOS en miroir) : clôture 1h au-delà de la borne.
- **Rebond** : pivot d'un zigzag de 1 ATR 4h (sommet confirmé quand le cours s'en écarte d'1 ATR).
- **Après la cassure** (`apres`) : rebond sous le haut de la plage, parti d'un creux sous la borne cassée. C'est un
  LPSY si le cours perd ensuite 2 ATR sous ce creux **avant** de redépasser le sommet (markdown) ; sinon raté.
- **Avant la cassure** (`avant`) : dernier sommet du zigzag dans la plage, plus bas que le haut de la plage ; LPSY si
  le cours perd 2 ATR sous la borne avant de redépasser ce sommet.
- LPS et markup : mêmes règles, prix inversés.

**Témoins** : (1) tous les pivots de même taille, qui portent déjà le rythme de volatilité de la journée ;
(2) les rebonds ratés du même contexte, qui disent si l'heure *prédit* quelque chose.

`python -m screener.htf.lps_hours_study --dir <dossier des données>` (télécharge l'archive publique Binance au premier
appel ; `--detail` : autres réglages, volume sec, délai jusqu'au départ, week-end)
"""
from __future__ import annotations

import argparse
import io
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ..clock import TZ
from ..features import atr as _atr
from ..session import session_rvol
from .rules_study import wilson

# séances en heure de Paris : [début, fin[ ; la dernière passe minuit
SESSIONS = {"Asie 1h-9h": range(1, 9), "Europe 9h-15h": range(9, 15), "US 15h-22h": range(15, 22),
            "Creux 22h-1h": (22, 23, 0)}
RANGE_H, OLD_H, HMIN, HMAX = 120, 24, 2.5, 10.0
SWING, TARGET, MAX_H = 1.0, 2.0, 240


ARCHIVE = "https://data.binance.vision/data/spot"


def _month(url: str) -> pd.DataFrame | None:
    for k in range(4):
        try:
            z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url, timeout=60).read()))
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if k == 3:
                raise
        except OSError:
            if k == 3:
                raise
    d = pd.read_csv(z.open(z.namelist()[0]), header=None).iloc[:, :6].astype(float)
    d.columns = ["ts", "open", "high", "low", "close", "volume"]
    d["ts"] = d["ts"].where(d["ts"] < 1e14, d["ts"] / 1000)      # microsecondes depuis 2025
    return d


def load_15m(symbol: str, folder: str, start: str = "2018-01") -> pd.DataFrame:
    """OHLCV 15m spot depuis l'archive publique Binance, gardé en parquet dans `folder`."""
    f = Path(folder) / f"{symbol}_15m.parquet"
    if f.exists():
        d = pd.read_parquet(f)
    else:
        now = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
        first = now.replace(day=1)
        urls = [f"{ARCHIVE}/monthly/klines/{symbol}/15m/{symbol}-15m-{m:%Y-%m}.zip"
                for m in pd.date_range(start, first - pd.Timedelta("1D"), freq="MS")]
        urls += [f"{ARCHIVE}/daily/klines/{symbol}/15m/{symbol}-15m-{x:%Y-%m-%d}.zip"
                 for x in pd.date_range(first, now - pd.Timedelta("1D"))]
        with ThreadPoolExecutor(12) as ex:
            d = pd.concat([x for x in ex.map(_month, urls) if x is not None])
        d.index = pd.to_datetime(d.pop("ts"), unit="ms", utc=True)
        d = d.sort_index()
        d.to_parquet(f)
    d.index = d.index.floor("15min")
    return d[~d.index.duplicated()]


def session(hour: int) -> str:
    return next(k for k, v in SESSIONS.items() if hour in v)


def mirror(df: pd.DataFrame) -> pd.DataFrame:
    """Prix changés de signe : un LPS devient un LPSY."""
    return df.assign(open=-df["open"], high=-df["low"], low=-df["high"], close=-df["close"])


def atr_4h(df: pd.DataFrame) -> pd.Series:
    """ATR(14) de la dernière bougie 4h **close**, posé sur l'index 15m."""
    a = _atr(resample(df, "4h"))
    a.index = a.index + pd.Timedelta("4h")
    return a.reindex(df.index, method="ffill")


def resample(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    return df.resample(tf).agg({"open": "first", "high": "max", "low": "min", "close": "last",
                                "volume": "sum"}).dropna()


def zigzag(h, l, a, k: float = SWING) -> list[tuple]:
    """Pivots (i, 'H' | 'L', prix, i de confirmation) : confirmé quand le cours s'en écarte de `k` × ATR."""
    out, d = [], 0
    ih = il = next((i for i, x in enumerate(a) if x == x), len(a))
    for i in range(ih, len(h)):
        if d >= 0 and h[i] > h[ih]:
            ih = i
        elif d >= 0 and h[ih] - l[i] >= k * a[i]:
            out.append((ih, "H", h[ih], i))
            d, il = -1, i
            continue
        if d <= 0 and l[i] < l[il]:
            il = i
        elif d <= 0 and h[i] - l[il] >= k * a[i]:
            out.append((il, "L", l[il], i))
            d, ih = 1, i
    return out


def race(h, l, i0: int, top: float, target: float, n: int):
    """(True, i) si `target` (dessous) est touché avant que `top` soit dépassé, (False, i) sinon,
    (None, i) si rien en `n` bougies. Les deux dans la même bougie : raté."""
    for i in range(i0, min(len(h), i0 + n)):
        if h[i] > top:
            return False, i
        if l[i] <= target:
            return True, i
    return None, min(len(h), i0 + n) - 1


def lpsy(df: pd.DataFrame, range_h: int = RANGE_H, swing: float = SWING, target: float = TARGET):
    """Rebonds candidats après / avant la cassure d'une plage, avec leur issue ; et tous les sommets du zigzag."""
    a = atr_4h(df).to_numpy()
    h, l = df["high"].to_numpy(), df["low"].to_numpy()
    piv = zigzag(h, l, a, swing)
    ip = np.array([p[0] for p in piv])
    h1 = resample(df, "1h")
    lo = h1["low"].rolling(range_h).min().shift(1).to_numpy()
    hi = h1["high"].rolling(range_h).max().shift(1).to_numpy()
    age = h1["low"].rolling(range_h).apply(lambda x: range_h - 1 - x.argmin(), raw=True).shift(1).to_numpy()
    c1, close_at = h1["close"].to_numpy(), df.index.searchsorted(h1.index + pd.Timedelta("1h"))
    rows, busy = [], -1
    for j in range(range_h + 1, len(h1)):
        t = close_at[j]                     # première bougie 15m après la clôture 1h
        if t <= busy or t >= len(df) or not a[t] == a[t]:
            continue
        s, r, at = lo[j], hi[j], a[t]
        if not (c1[j] < s and age[j] >= OLD_H and HMIN * at <= r - s <= HMAX * at):
            continue
        end = t + MAX_H * 4
        n0 = int(np.searchsorted(ip, t))
        # avant la cassure : dernier sommet du zigzag dans la plage, sous son haut
        b = next((p for p in reversed(piv[max(0, n0 - 6):n0]) if p[1] == "H"), None)
        if b and b[2] < r and b[2] > s and t - b[0] <= range_h * 4:
            ok, k = race(h, l, t, b[2], s - target * at, MAX_H * 4)
            rows.append(dict(t=df.index[b[0]], i=b[0], ou="avant", ok=ok, prix=b[2], reb=np.nan, t_casse=df.index[t]))
        # après la cassure : rebonds successifs, jusqu'au premier LPSY ou au retour au-dessus de la plage
        stop = end
        for m in range(n0, len(piv)):
            i, typ, px, conf = piv[m]
            if i > end or px > r and typ == "H":
                stop = min(i, end)
                break
            if typ != "H" or m == 0 or piv[m - 1][2] >= s:
                continue
            low, il = piv[m - 1][2], piv[m - 1][0]
            ok, k = race(h, l, conf, px, low - target * a[conf], MAX_H * 4)
            new = next((q for q in range(conf, k + 1) if l[q] < low), None) if ok else None
            rows.append(dict(t=df.index[i], i=i, ou="apres", ok=ok, prix=px, reb=(px - low) / a[conf],
                             t_casse=df.index[new] if new is not None else pd.NaT))
            if ok:
                stop = k
                break
        busy = stop
    ev = pd.DataFrame(rows).drop_duplicates(["i", "ou"])
    return ev, df.index[[p[0] for p in piv if p[1] == "H"]]


def shares(ts) -> np.ndarray:
    x = pd.Series(pd.DatetimeIndex(ts).tz_convert(TZ).hour).map(session).value_counts()
    return np.array([x.get(k, 0) for k in SESSIONS])


def mc_test(obs: np.ndarray, p: np.ndarray, n: int = 20000, seed: int = 0) -> float:
    """p-valeur du khi-deux par tirage multinomial (pas d'approximation sur les petits effectifs)."""
    e = obs.sum() * p
    sim = np.random.default_rng(seed).multinomial(obs.sum(), p, size=n)
    return float(((((sim - e) ** 2 / e).sum(1) >= ((obs - e) ** 2 / e).sum() - 1e-9).sum() + 1) / (n + 1))


def hours(ts) -> np.ndarray:
    return np.bincount(pd.DatetimeIndex(ts).tz_convert(TZ).hour, minlength=24)


def best_window(o: np.ndarray, p: np.ndarray, sizes=range(3, 9), n: int = 20000, seed: int = 1) -> tuple:
    """Fenêtre d'heures (début, fin) où les cas dépassent le plus le témoin, sa part, celle du témoin, et la p-valeur
    **corrigée du choix de la fenêtre** (le même balayage est refait sur chaque tirage)."""
    wins = [(s, k) for s in range(24) for k in sizes]
    m = np.array([[(h - s) % 24 < k for h in range(24)] for s, k in wins], float)
    e = m @ p
    z = lambda x: (x @ m.T - o.sum() * e) / np.sqrt(o.sum() * e * (1 - e))
    zo, sim = z(o), z(np.random.default_rng(seed).multinomial(o.sum(), p, size=n)).max(1)
    b = int(zo.argmax())
    return (wins[b][0], sum(wins[b]) % 24), float(o @ m[b] / o.sum()), float(e[b]), float((sim >= zo[b]).mean())


def run(df: pd.DataFrame, **kw) -> dict:
    """{'LPSY' | 'LPS': (événements, tous les pivots de même sens)}"""
    return {"LPSY": lpsy(df, **kw), "LPS": lpsy(mirror(df), **kw)}


def report(df: pd.DataFrame, label: str, **kw) -> dict:
    res = run(df, **kw)
    names = list(SESSIONS)
    print(f"\n===== {label} {df.index[0]:%Y-%m} → {df.index[-1]:%Y-%m}")
    for kind, (ev, allp) in res.items():
        for ou in ("avant", "apres"):
            e = ev[ev.ou == ou]
            ok, bad = e[e.ok.eq(True)], e[e.ok.eq(False)]
            ctl = allp.difference(pd.DatetimeIndex(ok.t))
            o, c = shares(ok.t), shares(ctl)
            p = c / c.sum()
            print(f"\n-- {kind} {ou} la cassure : {len(ok)} validés, {len(bad)} ratés, "
                  f"{int(e.ok.isna().sum())} non tranchés ; témoin {len(ctl)} pivots ; p = {mc_test(o, p):.3f}")
            rate_all = len(ok) / max(1, len(ok) + len(bad))
            b = shares(bad.t)
            for k, nm in enumerate(names):
                w = wilson(int(o[k]), int(o.sum()))
                r = wilson(int(o[k]), int(o[k] + b[k]))
                print(f"  {nm:14s} {o[k]:3d} = {o[k] / o.sum():4.0%} [{w[0]:.0%}-{w[1]:.0%}]  témoin {p[k]:4.0%}  "
                      f"horloge {len(SESSIONS[nm]) / 24:4.0%} | taux de réussite {o[k] / max(1, o[k] + b[k]):4.0%} "
                      f"[{r[0]:.0%}-{r[1]:.0%}] (moyenne {rate_all:.0%})")
    return res


def dry_by_session(df: pd.DataFrame, dry: float = 0.85) -> pd.DataFrame:
    """Part des bougies 1h « à volume sec » par séance : Rvol(20) contre volume à la même heure (semaine)."""
    h1 = resample(df, "1h")
    r20 = h1["volume"] / h1["volume"].rolling(20).mean()
    s = pd.Series(h1.index.tz_convert(TZ).hour, index=h1.index).map(session)
    wk = h1.index.dayofweek < 5
    return pd.DataFrame({"rvol20_sec": (r20[wk] <= dry).groupby(s[wk]).mean(),
                         "rvol_meme_heure_sec": (session_rvol(h1)[wk] <= dry).groupby(s[wk]).mean()}).loc[list(SESSIONS)]


def dry_4h(df: pd.DataFrame, dry: float = 0.85) -> pd.DataFrame:
    """La même chose pour les bougies 4h de semaine, par heure d'ouverture UTC."""
    h4 = resample(df, "4h")
    r20, wk = h4["volume"] / h4["volume"].rolling(20).mean(), h4.index.dayofweek < 5
    return pd.DataFrame({"rvol20_median": r20[wk].groupby(h4.index.hour[wk]).median(),
                         "rvol20_sec": (r20[wk] <= dry).groupby(h4.index.hour[wk]).mean(),
                         "rvol_meme_heure_sec": (session_rvol(h4)[wk] <= dry).groupby(h4.index.hour[wk]).mean()})


def detail(df: pd.DataFrame, label: str) -> None:
    """Autres réglages (p-valeur de chacun), hasard du taux de réussite, volume sec, délai, week-end."""
    print(f"\n===== {label} : détail")
    for kw in ({}, dict(range_h=80), dict(range_h=240), dict(swing=.7), dict(swing=1.5), dict(target=1.), dict(target=3.)):
        for kind, (ev, allp) in run(df, **kw).items():
            ok = ev[ev.ok.eq(True)]
            o, c = shares(ok.t), shares(allp.difference(pd.DatetimeIndex(ok.t)))
            print(f"  {kind:4s} {str(kw):18s} n={o.sum():3d} parts {(o / o.sum()).round(2)} témoin "
                  f"{(c / c.sum()).round(2)} p={mc_test(o, c / c.sum()):.3f}")
    res = run(df)
    for since in ("2018", "2024"):
        o, e = np.zeros(24, int), np.zeros(24)
        for ev, allp in res.values():
            ts = pd.DatetimeIndex(ev[ev.ok.eq(True)].t)
            c = hours((x := allp.difference(ts))[x >= since])
            o, e = o + hours(ts[ts >= since]), e + hours(ts[ts >= since]).sum() * c / c.sum()
        w, a, b, pv = best_window(o, e / e.sum())
        print(f"  LPS + LPSY depuis {since} : meilleure fenêtre {w[0]}h-{w[1]}h = {a:.0%} de {o.sum()}, témoin {b:.0%}, p corrigé {pv:.3f}")
    h1 = resample(df, "1h")
    r20, same = h1["volume"] / h1["volume"].rolling(20).mean(), session_rvol(h1)
    for kind, (ev, allp) in res.items():
        ok, ap = ev[ev.ok.eq(True)], ev[(ev.ou == "apres") & ev.ok.notna()]
        ctl, ts = allp.difference(pd.DatetimeIndex(ok.t)), pd.DatetimeIndex(ok.t)
        print(f"  {kind} après cassure : réussite {ap.ok.astype(float).mean():.1%}, marche aléatoire {(1 / (ap.reb + 2)).mean():.1%}")
        for nm, v in (("Rvol(20)", r20), ("même heure", same)):
            d = ts[(v.reindex(ts.floor("h")) <= .85).to_numpy()]
            print(f"  {kind} secs au {nm} : {len(d)}, parts {(shares(d) / max(1, len(d))).round(2)}")
        for nm, a, b in (("tout", ts, ctl), ("depuis 2024", ts[ts >= "2024"], ctl[ctl >= "2024"])):
            f = lambda x: np.isin(x.tz_convert(TZ).hour, range(14, 19)).mean()
            print(f"  {kind} entre 14h et 19h, {nm} : {f(a):.0%} de {len(a)}, témoin {f(b):.0%}")
        g = lambda x: (x.tz_convert(TZ).dayofweek >= 5).mean()
        print(f"  {kind} week-end : {g(ts):.0%}, témoin {g(ctl):.0%}")
        for ou in ("avant", "apres"):
            y = ok[(ok.ou == ou) & ok.t_casse.notna()]
            q = ((y.t_casse - y.t).dt.total_seconds() / 3600).quantile([.25, .5, .75])
            print(f"  {kind} {ou} : délai jusqu'à la cassure {q.iloc[1]:.0f} h (de {q.iloc[0]:.0f} à {q.iloc[2]:.0f} h)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", nargs="+", default=["BTCUSDT", "ETHUSDT"])
    ap.add_argument("--dir", required=True, help="dossier des données (parquet, hors dépôt)")
    ap.add_argument("--split", default="2024-01-01", help="date qui sépare les deux périodes (ETF spot)")
    ap.add_argument("--detail", action="store_true")
    a = ap.parse_args()
    for s in a.symbols:
        df = load_15m(s, a.dir)
        report(df, s)
        report(df[df.index < a.split], s + ", 1re période")
        report(df[df.index >= a.split], s + ", 2e période")
        print("\nBougies 1h à volume sec, semaine\n", dry_by_session(df).round(2).to_string())
        print("\nBougies 4h à volume sec, semaine (heure UTC)\n", dry_4h(df).round(2).to_string())
        if a.detail:
            detail(df, s)


if __name__ == "__main__":
    main()

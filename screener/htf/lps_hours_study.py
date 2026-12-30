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
appel ; `--tf 1h` ou `--tf 4h` : tout est lu sur les bougies de cette unité ; `--detail` : autres réglages, volume sec, délai jusqu'au départ, week-end)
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


def _events(df: pd.DataFrame, a: np.ndarray, breaks, look: int, max_n: int, swing: float, target: float):
    """Coeur commun. `breaks` = cassures (t = première bougie de `df` après la clôture, borne cassée, haut de la plage)."""
    h, l, c = (df[x].to_numpy() for x in ("high", "low", "close"))
    piv = zigzag(h, l, a, swing)
    ip = np.array([p[0] for p in piv])
    rows, busy = [], -1
    for t, s, r in breaks:
        if t <= busy or t >= len(df):
            continue
        end = t + max_n
        n0 = int(np.searchsorted(ip, t))
        # avant la cassure : dernier sommet du zigzag dans la plage, sous son haut
        b = next((p for p in reversed(piv[max(0, n0 - 6):n0]) if p[1] == "H"), None)
        if b and s < b[2] < r and t - b[0] <= look:
            ok, k = race(h, l, t, b[2], s - target * a[t], max_n)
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
            low = piv[m - 1][2]
            goal = low - target * a[conf]
            ok, k = race(h, l, conf, px, goal, max_n)
            new = next((q for q in range(conf, k + 1) if l[q] < low), None) if ok else None
            rows.append(dict(t=df.index[i], i=i, ou="apres", ok=ok, prix=px, reb=(px - low) / a[conf],
                             t_casse=df.index[new] if new is not None else pd.NaT,
                             # course équitable : depuis la clôture de la confirmation, hasard = distance au sommet ÷ total
                             ok_c=race(h, l, conf + 1, px, goal, max_n)[0] if l[conf] > goal else None,
                             p0=(px - c[conf]) / (px - goal)))
            if ok:
                stop = k
                break
        busy = stop
    ev = pd.DataFrame(rows, columns=["t", "i", "ou", "ok", "prix", "reb", "t_casse", "ok_c", "p0"]).drop_duplicates(["i", "ou"])
    return ev, df.index[[p[0] for p in piv if p[1] == "H"]]


def _range(d: pd.DataFrame, n: int, gap: int = 0):
    """Bas, haut et âge du bas de la plage des `n` bougies d'avant, sans les `gap` dernières : une mèche qui perce la
    borne juste avant la clôture de cassure ne la remplace pas."""
    age = d["low"].rolling(n).apply(lambda x: n - 1 - x.argmin(), raw=True).shift(1 + gap)
    return (d["low"].rolling(n).min().shift(1 + gap).to_numpy(), d["high"].rolling(n).max().shift(1 + gap).to_numpy(),
            age.to_numpy() + gap)


def lpsy(df: pd.DataFrame, range_h: int = RANGE_H, swing: float = SWING, target: float = TARGET):
    """Structure 4h datée à 15 min près : rebonds candidats après / avant la cassure, et tous les sommets du zigzag."""
    a = atr_4h(df).to_numpy()
    h1 = resample(df, "1h")
    (lo, hi, age), c = _range(h1, range_h), h1["close"].to_numpy()
    at = df.index.searchsorted(h1.index + pd.Timedelta("1h"))
    br = [(t, lo[j], hi[j]) for j, t in enumerate(at) if t < len(df) and c[j] < lo[j] and age[j] >= OLD_H
          and HMIN * a[t] <= hi[j] - lo[j] <= HMAX * a[t]]
    return _events(df, a, br, range_h * 4, MAX_H * 4, swing, target)


def lpsy_tf(d: pd.DataFrame, n: int = 30, swing: float = SWING, target: float = TARGET, gap: int = 3):
    """Tout se lit sur les bougies `d` de l'unité étudiée (1h ou 4h) : plage de `n` bougies dont la borne a au moins
    n/5 bougies, mesurée sans les `gap` dernières (comme `buffer` du screener), cassure en clôture, pivots et objectif en ATR(14) de cette unité (bougie d'avant), issue en 2n bougies."""
    a = _atr(d).shift(1).to_numpy()
    (lo, hi, age), c = _range(d, n, gap), d["close"].to_numpy()
    br = [(j + 1, lo[j], hi[j]) for j in range(n + gap, len(d) - 1) if c[j] < lo[j] and age[j] >= n // 5
          and HMIN * a[j] <= hi[j] - lo[j] <= HMAX * a[j]]
    return _events(d, a, br, n, 2 * n, swing, target)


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


def same_rate(ok: np.ndarray, bad: np.ndarray, n: int = 20000, seed: int = 0) -> float:
    """p-valeur : le taux de réussite est-il le même dans toutes les tranches ? (réussites redistribuées au hasard)"""
    tot = ok + bad
    keep = tot > 0
    ok, tot = ok[keep], tot[keep]
    e = tot * ok.sum() / tot.sum()
    sim = np.random.default_rng(seed).multivariate_hypergeometric(tot, int(ok.sum()), size=n)
    return float(((((sim - e) ** 2 / e).sum(1) >= ((ok - e) ** 2 / e).sum() - 1e-9).sum() + 1) / (n + 1))


SLOTS = [f"{h + 1}h" for h in range(0, 24, 4)]        # bougies 4h : heure d'ouverture CET (une heure de plus l'été)


def slots(ts) -> np.ndarray:
    return np.bincount(pd.DatetimeIndex(ts).hour // 4, minlength=6)


def report_tf(df: pd.DataFrame, tf: str, label: str, since: str | None = None, **kw) -> dict:
    """Étude lue sur les bougies `tf` (1h : par séance ; 4h : par bougie)."""
    d = resample(df, tf)
    count, names = (shares, list(SESSIONS)) if tf == "1h" else (slots, SLOTS)
    r20, same = d["volume"] / d["volume"].rolling(20).mean(), session_rvol(d)
    tot_o, tot_e, out = np.zeros(24, int), np.zeros(24), {}
    print(f"\n===== {label} {tf} {kw or ''} {'depuis ' + since if since else ''}")
    for kind, dd in (("LPSY", d), ("LPS", mirror(d))):
        ev, allp = lpsy_tf(dd, **kw)
        if since:
            ev, allp = ev[ev.t >= since], allp[allp >= since]
        ok, bad = ev[ev.ok.eq(True)], ev[ev.ok.eq(False)]
        ts, ap = pd.DatetimeIndex(ok.t), ev[(ev.ou == "apres") & ev.ok_c.notna()].assign(ok=lambda x: x.ok_c)
        ctl = allp.difference(ts)
        o, c = count(ts), count(ctl)
        win, lose = count(ap[ap.ok.eq(True)].t), count(ap[ap.ok.eq(False)].t)
        tot_o, tot_e = tot_o + hours(ts), tot_e + len(ts) * hours(ctl) / len(ctl)
        print(f"-- {kind} : {len(ok)} validés ({int((ok.ou == 'avant').sum())} avant cassure, {int((ok.ou == 'apres').sum())} après), "
              f"témoin {len(ctl)} ; heure p = {mc_test(o, c / c.sum()):.3f} ; réussite après cassure {win.sum() / (win + lose).sum():.1%} "
              f"(marche aléatoire {ap.p0.mean():.1%}), par tranche p = {same_rate(win, lose):.3f}")
        for k, nm in enumerate(names):
            w, r = wilson(int(o[k]), int(o.sum())), wilson(int(win[k]), int(win[k] + lose[k]))
            print(f"  {nm:14s} {o[k]:4d} = {o[k] / o.sum():4.0%} [{w[0]:.0%}-{w[1]:.0%}] témoin {c[k] / c.sum():4.0%} | "
                  f"réussite {win[k] / max(1, win[k] + lose[k]):4.0%} [{r[0]:.0%}-{r[1]:.0%}] n={win[k] + lose[k]}")
        for nm, v in (("Rvol(20)", r20), ("même heure", same)):
            x = v.reindex(pd.DatetimeIndex(ap.t)).to_numpy()
            m, y = x <= .85, ap.ok.astype(bool).to_numpy()
            q = ap.p0.to_numpy()
            f = lambda k: "{:.0%} [{:.0%}-{:.0%}], hasard {:.0%}, n={}".format(
                y[k].mean(), *wilson(int(y[k].sum()), int(k.sum())), q[k].mean(), k.sum())
            print(f"  sec au {nm:10s} : {m.mean():.0%} des rebonds ; réussite sec {f(m)} ; pas sec {f(~m)}")
        out[kind] = (ev, ctl)
    if tf == "1h":
        w, a, b, pv = best_window(tot_o, tot_e / tot_e.sum())
        print(f"  LPS + LPSY : meilleure fenêtre {w[0]}h-{w[1]}h = {a:.0%}, témoin {b:.0%}, p corrigé {pv:.3f} ; "
              f"13h-19h = {tot_o[13:19].sum() / tot_o.sum():.0%}, témoin {tot_e[13:19].sum() / tot_e.sum():.0%} (n={tot_o.sum()})")
    return out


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
    ap.add_argument("--tf", choices=("1h", "4h"), help="étude lue sur les bougies de cette unité")
    a = ap.parse_args()
    for s in a.symbols:
        df = load_15m(s, a.dir)
        if a.tf:
            report_tf(df, a.tf, s)
            report_tf(df, a.tf, s, since=a.split)
            for kw in ((dict(gap=0), dict(n=20), dict(n=50), dict(swing=1.5), dict(swing=2.), dict(target=3.)) if a.detail else ()):
                report_tf(df, a.tf, s, **kw)
            continue
        report(df, s)
        report(df[df.index < a.split], s + ", 1re période")
        report(df[df.index >= a.split], s + ", 2e période")
        print("\nBougies 1h à volume sec, semaine\n", dry_by_session(df).round(2).to_string())
        print("\nBougies 4h à volume sec, semaine (heure UTC)\n", dry_4h(df).round(2).to_string())
        if a.detail:
            detail(df, s)


if __name__ == "__main__":
    main()

"""ls_study.py — étude rejouable des ratios long/short (positionnement).

Reproduit les quatre mesures de `research/ls_top_traders.md` à partir des archives
publiques Binance (fichiers *metrics* 5 min + bougies perp), sans clé API :

  1. `axis_redundancy` — combien d'axes indépendants dans les 4 séries ? (réponse : 2)
  2. `mirror_beta`     — à quel point le ratio de comptes est-il un miroir du prix ?
  3. `range_tell`      — le seul tell directionnel mesurable, et son contrôle au momentum
  4. `pivot_profile`   — profil moyen du positionnement autour des creux / sommets majeurs

Protocole commun, volontairement sévère : échantillons **non chevauchants** (une barre
tous les `h`), bootstrap par **blocs de dates partagés par tous les actifs** (6 cryptos ne
sont pas 6 échantillons indépendants), et cohérence exigée actif par actif + sous-période
par sous-période. Un résultat qui ne survit pas à ça n'est pas rapporté comme un tell.

CLI : `python -m screener.ls_study --what all --assets BTC/USDT,ETH/USDT --start 2023-12-01`
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import fetch_binance_klines_archive, fetch_binance_ls_archive
from .positioning import price_adjusted_change, range_gate

RATIOS = ["top_positions", "top_accounts", "all_accounts", "taker_ratio"]
DEFAULT_ASSETS = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "BNB/USDT", "DOGE/USDT"]


# ----------------------------------------------------------------- chargement

def load(symbol: str = "BTC/USDT", timeframe: str = "1h", start="2023-12-01",
         end=None) -> "pd.DataFrame | None":
    """Bougies perp + ratios de l'archive, alignés sur la même grille."""
    k = fetch_binance_klines_archive(symbol, timeframe, start=start, end=end)
    ls = fetch_binance_ls_archive(symbol, timeframe, start=start, end=end, cap=2000)
    if k is None or ls is None:
        return None
    d = k.join(ls, how="inner").dropna(subset=["close", "top_positions", "all_accounts"])
    d["px24"] = np.log(d["close"]).diff(24)
    for c in RATIOS:
        if c in d:
            d[f"d24_{c}"] = np.log(d[c].clip(lower=1e-9)).diff(24)
    g = range_gate(d)
    d["width"], d["pos"], d["in_range"] = g["width"], g["pos"], g["in_range"]
    pa = price_adjusted_change(d["all_accounts"], d["close"])
    d["res_all"], d["beta_all"] = pa["res"], pa["beta"]
    d["res_top"] = price_adjusted_change(d["top_positions"], d["close"])["res"]
    return d


def load_many(assets=None, timeframe="1h", start="2023-12-01", end=None) -> dict:
    out = {}
    for s in (assets or DEFAULT_ASSETS):
        d = load(s, timeframe, start, end)
        if d is not None and len(d) > 500:
            out[s] = d
    return out


# ----------------------------------------------------------------- 1 & 2 : structure

def axis_redundancy(frames: dict) -> pd.DataFrame:
    """Les 4 séries se ramènent-elles à moins d'axes ? Corrélations deux à deux."""
    rows = []
    for t, d in frames.items():
        r = {"actif": t}
        for a, b in [("top_accounts", "all_accounts"), ("top_positions", "all_accounts"),
                     ("top_positions", "top_accounts")]:
            r[f"niv {a[:6]}~{b[:6]}"] = d[a].corr(d[b])
            r[f"var {a[:6]}~{b[:6]}"] = d[a].diff().corr(d[b].diff())
        rows.append(r)
    return pd.DataFrame(rows).set_index("actif").round(3)


def mirror_beta(frames: dict, bars: int = 24) -> pd.DataFrame:
    """β et R² de la variation du ratio sur la variation du prix (effet miroir)."""
    rows = []
    for t, d in frames.items():
        r = {"actif": t}
        x = d["px24"]
        for c in ["all_accounts", "top_accounts", "top_positions"]:
            y = d[f"d24_{c}"]
            ok = x.notna() & y.notna()
            if ok.sum() < 200:
                continue
            r[f"beta {c}"] = np.polyfit(x[ok], y[ok], 1)[0]
            r[f"R2 {c}"] = np.corrcoef(x[ok], y[ok])[0, 1] ** 2
        rows.append(r)
    return pd.DataFrame(rows).set_index("actif").round(3)


# ----------------------------------------------------------------- 3 : le tell

def _pool(frames: dict, feats, h: int, cond=None) -> "pd.DataFrame | None":
    """Empile les actifs en ne gardant qu'une barre tous les `h` (aucun recouvrement)."""
    rows = []
    for t, d in frames.items():
        y = d["close"].shift(-h) / d["close"] - 1.0
        m = y.notna()
        if cond is not None:
            m &= cond(d).fillna(False)
        for f in feats:
            m &= d[f].notna()
        keep = np.zeros(len(d), bool); keep[::h] = True
        m &= pd.Series(keep, index=d.index)
        if m.sum() < 10:
            continue
        s = pd.DataFrame({f: d[f][m] for f in feats})
        s["actif"], s["y"] = t, y[m] * 100
        for f in feats:
            s[f"r_{f}"] = s[f].rank(pct=True)
        rows.append(s)
    if not rows:
        return None
    p = pd.concat(rows)
    p["date"] = p.index
    return p


def _spread_test(p: pd.DataFrame, feat: str, nboot: int = 2000, bl: int = 4,
                 seed: int = 0) -> dict:
    """Écart de rendement futur (tercile haut − tercile bas) + IC par blocs de dates."""
    xr, y = p[f"r_{feat}"].values, p["y"].values
    hi, lo = xr >= 2 / 3, xr <= 1 / 3
    obs = y[hi].mean() - y[lo].mean()
    dates, dinv = np.unique(p["date"].values, return_inverse=True)
    order = np.argsort(dinv, kind="stable")
    counts = np.bincount(dinv, minlength=len(dates))
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    rng = np.random.default_rng(seed)
    boot = []
    for _ in range(nboot):
        st = rng.integers(0, max(1, len(dates) - bl), max(1, len(dates) // bl))
        sel = np.concatenate([np.arange(s, min(s + bl, len(dates))) for s in st])
        idx = np.concatenate([order[starts[k]:starts[k] + counts[k]] for k in sel])
        a, b = y[idx][xr[idx] >= 2 / 3], y[idx][xr[idx] <= 1 / 3]
        if len(a) > 5 and len(b) > 5:
            boot.append(a.mean() - b.mean())
    boot = np.array(boot)
    if not len(boot):          # échantillon trop maigre pour borner : on le dit, on n'invente pas
        boot = np.array([np.nan])
    per = {}
    for t, g in p.groupby("actif"):
        a, b = g.loc[g[f"r_{feat}"] >= 2 / 3, "y"], g.loc[g[f"r_{feat}"] <= 1 / 3, "y"]
        per[t] = a.mean() - b.mean() if len(a) > 3 and len(b) > 3 else np.nan
    sg = [v for v in per.values() if np.isfinite(v)]
    return {"n": len(p), "ecart": obs,
            "ic95": (np.nanpercentile(boot, 2.5), np.nanpercentile(boot, 97.5)),
            "p": (2 * min((boot > 0).mean(), (boot < 0).mean())
                  if np.isfinite(boot).all() else np.nan),
            "haut": y[hi].mean(), "bas": y[lo].mean(),
            "hit_haut": (y[hi] > 0).mean() * 100, "hit_bas": (y[lo] > 0).mean() * 100,
            "coherence": f"{sum(1 for v in sg if v < 0)}-/{sum(1 for v in sg if v > 0)}+"}


def unconditional_ic(frames: dict, horizons=(4, 12, 24, 72, 168), win: int = 24 * 30) -> pd.DataFrame:
    """IC de Spearman du **niveau** (z glissant) de chaque série vs rendement futur.

    Échantillons non chevauchants (moyenne des phases possibles). Sert de ligne de base :
    aucune des quatre séries ne bat le bruit sans condition de régime."""
    rows = []
    for t, d in frames.items():
        for c in [x for x in RATIOS if x in d]:
            lr = np.log(d[c].clip(lower=1e-9))
            z = (lr - lr.rolling(win).mean()) / lr.rolling(win).std()
            r = {"actif": t, "serie": c}
            for h in horizons:
                y = d["close"].shift(-h) / d["close"] - 1.0
                ok = z.notna() & y.notna()
                ics = []
                for ph in range(0, h, max(1, h // 8)):
                    sel = np.zeros(len(d), bool); sel[ph::h] = True
                    s = ok & pd.Series(sel, index=d.index)
                    if s.sum() > 30:
                        ics.append(z[s].rank().corr(y[s].rank()))
                r[f"IC{h}"] = np.mean(ics) if ics else np.nan
            rows.append(r)
    return pd.DataFrame(rows).set_index(["actif", "serie"]).round(4)


def range_tell(frames: dict, h: int = 72) -> pd.DataFrame:
    """Le tell : variation du ratio de comptes corrigée du prix, **dans une plage**.

    Compare au momentum nu (`px24`) et à l'équivalent côté baleines (`res_top`), dans la
    plage et hors plage — c'est la comparaison qui fait la conclusion, pas la ligne isolée.
    """
    out = []
    feats = ["res_all", "d24_all_accounts", "res_top", "d24_top_positions", "px24"]
    for lab, cond in [("plage", lambda d: d["in_range"]), ("hors plage", lambda d: ~d["in_range"])]:
        p = _pool(frames, feats, h, cond)
        if p is None:
            continue
        for f in feats:
            r = _spread_test(p, f)
            r.update({"regime": lab, "variable": f})
            out.append(r)
    df = pd.DataFrame(out)
    return df.set_index(["regime", "variable"])[
        ["n", "ecart", "ic95", "p", "haut", "bas", "hit_haut", "hit_bas", "coherence"]].round(3)


def momentum_control(frames: dict, h: int = 72) -> pd.DataFrame:
    """Le tell survit-il au retrait du momentum, et le momentum survit-il au retrait du tell ?"""
    p = _pool(frames, ["res_all", "px24"], h, lambda d: d["in_range"])
    if p is None:
        return pd.DataFrame()
    rows = []
    for a, b in [("res_all", "px24"), ("px24", "res_all")]:
        x, z = p[a].values, p[b].values
        ok = np.isfinite(x) & np.isfinite(z)
        beta = np.polyfit(z[ok], x[ok], 1)
        p[f"o_{a}"] = x - (beta[0] * z + beta[1])
        p[f"r_o_{a}"] = pd.Series(p[f"o_{a}"], index=p.index).rank(pct=True)
        r = _spread_test(p, f"o_{a}")
        r.update({"variable": f"{a} | {b}"})
        rows.append(r)
    return pd.DataFrame(rows).set_index("variable").round(3)


# ----------------------------------------------------------------- 4 : profil autour des pivots

def pivot_profile(frames: dict, half: int = 24 * 21, kind: str = "bas",
                  cols=("top_positions", "all_accounts", "oi_coin", "taker_ratio"),
                  offsets=(-14, -7, -3, -1, 0, 1, 3, 7, 14)) -> pd.DataFrame:
    """Profil moyen (en z, fenêtre 30 j) autour des creux (`bas`) ou sommets (`haut`) majeurs.

    Un pivot = extrême d'une fenêtre centrée de ±`half` barres, espacés d'au moins `half`.
    Normalisation en z glissant : seule la **forme** se compare d'un actif à l'autre."""
    acc = {c: [] for c in cols}
    acc["prix"] = []
    n = 0
    for _, d in frames.items():
        c = d["close"]
        roll = c.rolling(2 * half + 1, center=True)
        isp = (c == roll.min()) if kind == "bas" else (c == roll.max())
        last = -10 ** 9
        for i, v in enumerate(isp.values):
            if not v or i < half or i >= len(d) - half or i - last < half:
                continue
            last = i
            s = d.iloc[i - half:i + half + 1]
            acc["prix"].append((s["close"] / s["close"].iloc[half]).values)
            for col in cols:
                v2 = np.log(s[col].astype(float).clip(lower=1e-9))
                z = (v2 - v2.rolling(24 * 30, min_periods=50).mean()) / \
                    v2.rolling(24 * 30, min_periods=50).std()
                acc[col].append(z.values)
            n += 1
    rows = []
    for off in offsets:
        j = half + off * 24
        r = {"jour": off, "n": n}
        for col in acc:
            r[col if col == "prix" else f"z_{col}"] = np.nanmean([a[j] for a in acc[col]]) if n else np.nan
        rows.append(r)
    return pd.DataFrame(rows).set_index("jour").round(3)


def pivot_discrimination(frames: dict, half: int = 24 * 21, markup: float = 0.15,
                         cols=("all_accounts", "top_positions", "oi_coin", "taker_ratio"),
                         nperm: int = 20000, seed: int = 0) -> pd.DataFrame:
    """Ce qui, **avant** le creux, sépare un creux suivi d'un markup d'un creux mou.

    Variables lues sur les 7 derniers jours avant le creux (variation du z) : aucune n'est
    utilisée après coup. Test de permutation **groupé par semaine de date** : les 6 actifs
    tournent ensemble, permuter ligne à ligne surestimerait la significativité."""
    rows = []
    for t, d in frames.items():
        c = d["close"]
        roll = c.rolling(2 * half + 1, center=True)
        isp = (c == roll.min())
        zs = {}
        for col in cols:
            v = np.log(d[col].astype(float).clip(lower=1e-9))
            zs[col] = (v - v.rolling(24 * 30, min_periods=50).mean()) / \
                v.rolling(24 * 30, min_periods=50).std()
        last = -10 ** 9
        for i, v in enumerate(isp.values):
            if not v or i < half or i >= len(d) - half or i - last < half:
                continue
            last = i
            r = {"actif": t, "date": d.index[i],
                 "bon": c.iloc[i + half] / c.iloc[i] - 1 > markup}
            for col in cols:
                r[f"d7_{col}"] = zs[col].iloc[i] - zs[col].iloc[i - 7 * 24]
            rows.append(r)
    E = pd.DataFrame(rows).dropna()
    if E.empty:
        return E
    rng = np.random.default_rng(seed)
    blocks = [g.index.values for _, g in E.groupby(E["date"].dt.floor("7D"))]
    blab = [E.loc[b, "bon"].values for b in blocks]
    out = []
    for col in [c for c in E.columns if c.startswith("d7_")]:
        obs = E.loc[E.bon, col].mean() - E.loc[~E.bon, col].mean()
        cnt = 0
        for _ in range(nperm):
            perm = rng.permutation(len(blocks))
            lab = pd.Series(False, index=E.index)
            for b, pi in zip(blocks, perm):
                lab.loc[b] = np.resize(blab[pi], len(b))
            a, b2 = E.loc[lab.values, col], E.loc[~lab.values, col]
            if len(a) > 5 and len(b2) > 5 and abs(a.mean() - b2.mean()) >= abs(obs):
                cnt += 1
        per = E.groupby("actif").apply(
            lambda g: g.loc[g.bon, col].mean() - g.loc[~g.bon, col].mean(), include_groups=False)
        sg = [v for v in per.values if np.isfinite(v)]
        out.append({"variable": col, "creux suivis d'un markup": E.loc[E.bon, col].mean(),
                    "creux mous": E.loc[~E.bon, col].mean(), "ecart": obs, "p": cnt / nperm,
                    "coherence": f"{sum(1 for v in sg if v < 0)}-/{sum(1 for v in sg if v > 0)}+"})
    res = pd.DataFrame(out).set_index("variable").round(3)
    res.attrs["n"] = (int(E["bon"].sum()), int((~E["bon"]).sum()))
    return res


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Étude des ratios long/short (positionnement)")
    ap.add_argument("--what", default="all",
                    choices=["all", "axes", "miroir", "ic", "tell", "pivots"])
    ap.add_argument("--assets", default=",".join(DEFAULT_ASSETS))
    ap.add_argument("--timeframe", default="1h")
    ap.add_argument("--start", default="2023-12-01")
    ap.add_argument("--end", default=None)
    ap.add_argument("--horizon", type=int, default=72, help="horizon du tell, en barres")
    a = ap.parse_args(argv)
    pd.set_option("display.width", 220)
    F = load_many(a.assets.split(","), a.timeframe, a.start, a.end)
    if not F:
        print("archive indisponible"); return
    print(f"actifs chargés : { {k: len(v) for k, v in F.items()} }")
    if a.what in ("all", "axes"):
        print("\n== 1. Combien d'axes indépendants ? ==\n", axis_redundancy(F).to_string())
    if a.what in ("all", "miroir"):
        print("\n== 2. Le ratio est-il un miroir du prix ? ==\n", mirror_beta(F).to_string())
    if a.what in ("all", "ic"):
        print("\n== 2bis. Pouvoir directionnel inconditionnel (IC du niveau) ==\n",
              unconditional_ic(F).to_string())
    if a.what in ("all", "tell"):
        print(f"\n== 3. Tell directionnel, horizon {a.horizon} barres ==\n",
              range_tell(F, a.horizon).to_string())
        print("\n-- contrôle du momentum (dans la plage) --\n",
              momentum_control(F, a.horizon).to_string())
    if a.what in ("all", "pivots"):
        print("\n== 4. Profil autour des creux majeurs ==\n", pivot_profile(F, kind="bas").to_string())
        print("\n== 4bis. Profil autour des sommets majeurs ==\n", pivot_profile(F, kind="haut").to_string())
        disc = pivot_discrimination(F)
        print(f"\n== 4ter. Ce qui separe un bon creux d'un creux mou (n={disc.attrs.get('n')}) ==\n",
              disc.to_string())


if __name__ == "__main__":
    main()

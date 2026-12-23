"""xposts.py — derniers tweets avec image d'un compte X public (Eliz, demande de Gauthier, 23/12).

    python -m screener.xposts --user eliz883 --days 4 --match BTC --images <dossier>

Lecture seule via FxTwitter (`profile/statuses` puis `profile/media`, avec pagination), comme
`crypnuevo.py`. `--match` ne garde que les tweets dont le texte contient le mot ; un graphe BTC peut
être publié sans le mot (« 10% up ✅ ») : sans `--match`, ouvrir les images et trier à l'œil.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from . import clock
from .crypnuevo import FX, _get, parse_tweet


def own_photos(results: list[dict], user: str) -> list[dict]:
    """Tweets du compte lui-même qui portent au moins une photo (pur) ; réponses à d'autres écartées."""
    out = []
    for t in results:
        if (t.get("author") or {}).get("screen_name", "").lower() != user.lower():
            continue
        p = parse_tweet(t)
        if p["images"] and not p["reply"]:
            out.append({**p, "url": f"https://x.com/{user}/status/{p['id']}"})
    return out


def fetch(user: str, days: float = 4, pages: int = 6) -> tuple[list[dict], dict]:
    """Tweets avec photo des `days` derniers jours, du plus récent au plus ancien, et état des sources."""
    since, seen, state = datetime.now(timezone.utc) - timedelta(days=days), {}, {}
    for name in ("statuses", "media"):
        cur, n = "", 0
        for _ in range(pages):
            d, err = None, ""
            for k in range(2):
                try:
                    d = json.loads(_get(f"{FX}/profile/{user}/{name}" + (f"?cursor={quote(cur)}" if cur else "")))
                    break
                except Exception as e:
                    err = str(e)
                    time.sleep(1.5)
            if d is None:
                state[name] = f"HS : {err}"
                break
            res = d.get("results") or []
            n += len(res)
            state[name] = f"ok ({n})" if n else "HS : réponse vide"
            for p in own_photos(res, user):
                seen[p["id"]] = p
            nxt = (d.get("cursor") or {}).get("bottom")
            if not res or not nxt or nxt == cur or min(parse_tweet(t)["at"] for t in res) < since:
                break
            cur = nxt
    return sorted((p for p in seen.values() if p["at"] >= since), key=lambda p: -int(p["id"])), state


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--user", default="eliz883")
    ap.add_argument("--days", type=float, default=4)
    ap.add_argument("--match", default="")
    ap.add_argument("--images")
    a = ap.parse_args(argv)
    posts, state = fetch(a.user, a.days)
    posts = [p for p in posts if a.match.lower() in p["text"].lower()]
    print("Sources : " + ", ".join(f"{k} {v}" for k, v in state.items()))
    for p in posts:
        print(f"\n## {clock.fmt(p['at'], '%d/%m %Hh%M')} — {p['url']}\n{p['text']}")
        for k, u in enumerate(p["images"]):
            print(f"[image] {u}")
            if a.images:
                os.makedirs(a.images, exist_ok=True)
                try:
                    with open(os.path.join(a.images, f"{p['id']}_{k}.img"), "wb") as f:
                        f.write(_get(u))
                except Exception as e:
                    print(f"image non lue ({e})")
    return 0 if posts else 1


if __name__ == "__main__":
    raise SystemExit(main())

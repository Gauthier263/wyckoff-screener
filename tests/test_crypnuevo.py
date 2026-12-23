"""Posts de CrypNuevo : analyse des réponses, fusion, rendu (hors ligne)."""
from datetime import datetime, timezone

import screener.crypnuevo as C


def _tw(i, at="Mon Dec 21 21:18:21 +0000 2026", text="$BTC update", media=None):
    return {"id": i, "created_at": at, "text": text, "author": {"screen_name": "CrypNuevo"},
            "media": {"all": media or []}}


TG = '''<div class="tgme_widget_message_wrap"><div data-post="CrypNuevoTA/1582">
<div class="tgme_widget_message_text js-message_text" dir="auto">UPDATE<br/>a &amp; b
<a href="https://x.com/CrypNuevo/status/111?s=20">l</a></div>
<time datetime="2026-12-21T01:09:00+00:00">x</time></div></div>
<div class="tgme_widget_message_wrap"><div data-post="CrypNuevoTA/1583">
<a class="tgme_widget_message_photo_wrap" style="background-image:url('https://c/i.jpg')"></a>
<time datetime="2026-12-22T01:09:00+00:00">x</time></div></div>'''


def test_parse_tweet_photos_seules_et_reponses():
    t = C.parse_tweet(_tw(1, media=[{"type": "photo", "url": "p"}, {"type": "video", "url": "v"}]))
    assert t["images"] == ["p"] and not t["reply"] and t["at"].hour == 21
    assert C.parse_tweet(_tw(2, text="@x Ok"))["reply"]


def test_parse_telegram_texte_image_et_lien_de_fil():
    a, b = C.parse_telegram(TG)
    assert a["text"].startswith("UPDATE\na & b") and a["tweets"] == ["111"]
    assert b["images"] == ["https://c/i.jpg"] and b["text"] == ""


def test_merge_dedoublonne_filtre_et_trie():
    since = datetime(2026, 12, 16, tzinfo=timezone.utc)
    p = [C.parse_tweet(x) for x in (_tw(5), _tw(5), _tw(6, text="@x Ok"),
                                   _tw(4, at="Sun Dec 20 10:00:00 +0000 2026"),
                                   _tw(3, at="Tue Dec 01 10:00:00 +0000 2026"))]
    assert [x["id"] for x in C.merge(p, since)] == ["4", "5"]


def test_fetch_sources_hs_signalees(monkeypatch):
    def get(url, timeout=20):
        if "t.me" in url:
            return TG.encode()
        raise OSError("500")
    monkeypatch.setattr(C, "_get", get)
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    posts, state = C.fetch(7, now=datetime(2026, 12, 23, tzinfo=timezone.utc))
    assert [p["id"] for p in posts] == ["1582", "1583"]
    assert state["media"].startswith("HS") and state["fils"].startswith("HS")
    txt = C.render(posts, state, 7)
    assert "peut manquer" in txt and "21/12 02h09" in txt        # heure de Paris


def test_archive_complete_une_source_hs(monkeypatch, tmp_path):
    path = str(tmp_path / "a.json")
    C.save_archive([C.parse_tweet(_tw(9))], path)
    C.save_archive([C.parse_tweet(_tw(9)), C.parse_tweet(_tw(10))], path)

    def get(url, timeout=20):
        raise OSError("404")
    monkeypatch.setattr(C, "_get", get)
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    posts, state = C.fetch(7, now=datetime(2026, 12, 23, tzinfo=timezone.utc),
                           archive=C.load_archive(path))
    assert [p["id"] for p in posts] == ["9", "10"] and state["archive"].startswith("2 ")

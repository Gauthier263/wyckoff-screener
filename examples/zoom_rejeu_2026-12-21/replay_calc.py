import pandas as pd, json
from screener import clock, confluence as cf, zoom
from screener.features import add_features
SP="/tmp/claude-0/s/267260271212/scratchpad/zoom/"
u=lambda s: pd.Timestamp(s, tz="UTC")
h1=pd.read_parquet(SP+"ohlcv_1h.parquet"); m15=pd.read_parquet(SP+"ohlcv_15m.parquet"); h4=pd.read_parquet(SP+"ohlcv_4h.parquet")
# 7h30 CET = 06:30 UTC : 1h jusqu'à 05:00 UTC close (bougie 06h CET), bougie 07h CET partielle (15m 06:00, 06:15 UTC)
cut=h1[h1.index<=u("2026-12-21 05:00")].copy()
p=m15[(m15.index>=u("2026-12-21 06:00"))&(m15.index<=u("2026-12-21 06:15"))]
part=pd.DataFrame({"open":[p.open.iloc[0]],"high":[p.high.max()],"low":[p.low.min()],"close":[p.close.iloc[-1]],"volume":[p.volume.sum()]},index=[u("2026-12-21 06:00")])
raw=pd.concat([cut,part]); raw.index.name=h1.index.name
raw.to_parquet(SP+"ohlcv_1h_0730.parquet")
print("partielle 07h CET", part.round(1).to_dict("records"))
df=add_features(raw)
print("ATR 1h", round(df.atr.iloc[-1],1))
oi=pd.read_pickle(SP+"oi_1h.pkl")["close"]; pdl=pd.read_pickle(SP+"pdelta_1h.pkl"); sdl=pd.read_pickle(SP+"sdelta_1h.pkl")
# rebond depuis le creux 45 391 (05h CET = 04:00 UTC), bougies closes seulement (jusqu'à 06h CET)
closed=df[df.index<=u("2026-12-21 05:00")]
st=zoom.rebound_stats(closed, u("2026-12-21 04:00"), oi, pdl, sdl, leg_high=46999.8)
print({k:(round(v,3) if isinstance(v,float) else v) for k,v in st.items()}); print(zoom.who_acts(st))
st2=zoom.rebound_stats(closed, u("2026-12-21 05:00"), oi, pdl, sdl)
print("06h seule", {k:(round(v,3) if isinstance(v,float) else v) for k,v in st2.items()})
# confluences à 7h30
h4c=h4[h4.index<=u("2026-12-21 04:00")]
d1=None
lv=[]
lv+=cf.order_blocks(h4c, 120, "4h")
lv+=cf.order_blocks(df, 120, "1h")
lv+=cf.fair_value_gaps(df, 120, "1h")+cf.fair_value_gaps(h4c, 60, "4h")
lv+=cf.fib_levels(46999.8, 45391.25, "jambe 20/12 19h → 21/12 5h (46 999 → 45 391)", mode="deep")
lv+=cf.fib_levels(46999.8, 45391.25, "jambe 20/12 19h → 21/12 5h (46 999 → 45 391)", mode="shallow")
lv+=cf.liquidity_pools(df, 120, tf="1h") if "tf" in cf.liquidity_pools.__code__.co_varnames else cf.liquidity_pools(df,120)
lv+=cf.volume_profile(df[df.index>=u("2026-12-15 04:00")])
lv+=cf.anchored_vwap(df, u("2026-12-21 04:00"), "creux 21/12 5h")
lv+=cf.ema_levels({"4h":h4c})
for l in sorted(lv,key=lambda l:l.mid):
    if 45300<=l.mid<=47100: print(f"{l.family:8s} {l.lo:9.0f} {l.hi:9.0f}  {l.label}")
atr8=1336
for name,(lo,hi) in {"K4":(45649,46067)}.items():
    z=zoom.ice_zone(lo,hi,"CP – T3 (K4)")
    cz=zoom.zone_confluence([l for l in lv], z, atr8)
    print(name, cz["core"] and (round(cz["core"].lo),round(cz["core"].hi),cz["core"].score, cz["core"].reasons()), "outside", cz["outside"])
    cz1=zoom.zone_confluence(lv, z, df.atr.iloc[-1])
    print(name,"atr1h", cz1["core"] and (round(cz1["core"].lo),round(cz1["core"].hi),cz1["core"].score, cz1["core"].reasons()))
import pickle; pickle.dump(lv, open(SP+"levels_0730.pkl","wb"))
# tiers
fr=pd.read_pickle(SP+"fr_1h.pkl"); ls=pd.read_pickle(SP+"ls_1h.pkl"); liq=pd.read_pickle(SP+"liq_1h.pkl")
t=pd.concat([fr.rename("funding"),ls,liq],axis=1); t=t[(t.index>=u("2026-12-20 22:00"))&(t.index<=u("2026-12-21 06:00"))]; t.index=clock.wall_index(t.index); print(t.round(4))

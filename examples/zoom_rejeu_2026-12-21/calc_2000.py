import pandas as pd, pickle
from screener import confluence as cf, zoom
from screener.features import add_features
SP="/tmp/claude-0/s/267260271212/scratchpad/zoom20/"
u=lambda s: pd.Timestamp(s,tz="UTC")
h1=pd.read_parquet(SP+"ohlcv_1h.parquet"); h4=pd.read_parquet(SP+"ohlcv_4h.parquet")
raw=h1[h1.index<=u("2026-12-21 18:00")]; raw.to_parquet(SP+"ohlcv_1h_2000.parquet")
df=add_features(raw); h4c=h4[h4.index<=u("2026-12-21 16:00")].copy()
# bougie 4h de 17h CET en cours à 20h : reconstruite depuis le 1h
p=h1[(h1.index>=u("2026-12-21 16:00"))&(h1.index<=u("2026-12-21 18:00"))]
h4c.loc[u("2026-12-21 16:00")]=[p.open.iloc[0],p.high.max(),p.low.min(),p.close.iloc[-1],p.volume.sum()]
print("4h en cours", h4c.iloc[-1].round(1).to_dict())
lv=[]
lv+=cf.order_blocks(h4c,120,"4h")+cf.order_blocks(df,150,"1h")
lv+=cf.fair_value_gaps(df,150,"1h")+cf.fair_value_gaps(h4c,60,"4h")
leg="jambe 21/12 8h → 15h (46 085 → 44 673)"
lv+=cf.fib_levels(46085.11,44673.05,leg,mode="deep")+cf.fib_levels(46085.11,44673.05,leg,mode="shallow")
lv+=cf.liquidity_pools(df,150)
lv+=cf.volume_profile(df[df.index>=u("2026-12-15 04:00")])
lv+=cf.anchored_vwap(df,u("2026-12-21 14:00"),"creux 21/12 15h")+cf.anchored_vwap(df,u("2026-12-21 08:00"),"SOW 21/12 9h")
lv+=cf.ema_levels({"4h":h4c})
lv+=[cf.Level("wyckoff",45391,45391,"creux 45 391 : creux du SOW cassé à 9h"),cf.Level("wyckoff",45649,45649,"T3 45 649 : bas de K4"),
     cf.Level("wyckoff",46067,46067,"CP 46 067 : haut de K4"),cf.Level("wyckoff",46148,46148,"LPS 46 148"),
     cf.Level("wyckoff",45480,45480,"sommet de 17h (45 480) : LPSY 1h rejeté")]
for l in sorted(lv,key=lambda l:l.mid):
    if 44400<=l.mid<=46600: print(f"{l.family:8s} {l.lo:9.0f} {l.hi:9.0f}  {l.label}")
pickle.dump(lv,open(SP+"levels_2000.pkl","wb"))
ATR1=float(df.atr.iloc[-1]); print("ATR1h",round(ATR1,1),"close",df.close.iloc[-1])
for name,z in {"ZB":zoom.ice_zone(45391,45649,"creux cassé – T3"),"K4":zoom.ice_zone(45649,46067,"K4")}.items():
    cz=zoom.zone_confluence(lv,z,ATR1,side="short",price=float(df.close.iloc[-1]))
    print(name,[(round(x.lo),round(x.hi),x.score,x.reasons()) for x in cz["all"]], "->", cz["core"] and (round(cz["core"].lo),round(cz["core"].hi)))
oi=pd.read_pickle(SP+"oi_1h.pkl")["close"]; pdl=pd.read_pickle(SP+"pdelta_1h.pkl"); sdl=pd.read_pickle(SP+"sdelta_1h.pkl")
st=zoom.rebound_stats(df,u("2026-12-21 14:00"),oi,pdl,sdl,leg_high=46085.11)
print({k:(round(v,3) if isinstance(v,float) else v) for k,v in st.items()}, zoom.who_acts(st))
st9=zoom.rebound_stats(df,u("2026-12-21 08:00"),oi,pdl,sdl); print("depuis 9h", {k:(round(v,2) if isinstance(v,float) else v) for k,v in st9.items()})

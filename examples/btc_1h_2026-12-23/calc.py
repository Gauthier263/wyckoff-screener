import pandas as pd
from screener import clock, zoom, guard
from screener.features import add_features
SP="/tmp/claude-0/s/267260271212/scratchpad/a1h/"
P=lambda s: clock.parse(s,2026)
fr={tf:add_features(pd.read_parquet(SP+f"ohlcv_{tf}.parquet")) for tf in ["1h","4h","8h","1d"]}
h=fr["1h"].iloc[:-1]  # closes only
for start in ["22/12 23:00","21/12 15:00"]:
    s=guard.structure_tf({k:v.iloc[:-1] for k,v in fr.items()}, P(start))
    print(start, s.header())
s8=guard.StructureTF("8h",1336,40833,51460,50,8.0,True)
print(s8.local_line(46133,49588,"1h",float(h.atr.iloc[-1])))
for t,link,side in [("23/12 17:00","TEST","up"),("23/12 18:00","TEST","up"),("23/12 19:00","TEST","up"),("23/12 15:00","SOW","down"),("23/12 14:00","SOW","down"),
                    ("23/12 20:00","LPSY","down"),("23/12 19:00","LPSY","down"),("22/12 23:00","BC","x"),("23/12 03:00","TEST","up")]:
    b=h.loc[P(t)]; print(t,link, zoom.link_validated(b,link,side))
w=h[h.index>=P("22/12 23:00")]
print("highs after 23h:", [(clock.fmt(i), round(x)) for i,x in w.high.items()][:16])
# rebound stats 17h→20h close
oi=pd.read_pickle(SP+"oi_1h.pkl")["close"]; pdl=pd.read_pickle(SP+"pdelta_1h.pkl"); sd=pd.read_pickle(SP+"sdelta_1h.pkl"); liq=pd.read_pickle(SP+"liq_1h.pkl")
pdl=pdl if isinstance(pdl,pd.Series) else pdl.iloc[:,0]; sd=sd if isinstance(sd,pd.Series) else sd.iloc[:,0]
def seg(a,b):
    i=(h.index>=P(a))&(h.index<=P(b)); x=h[i]
    o0=oi.reindex(h.index).ffill().shift(1)[i].iloc[0]; o1=oi.reindex(h.index)[i].iloc[-1]
    return dict(px=f"{x.open.iloc[0]:.0f}->{x.close.iloc[-1]:.0f}", oi=round((o1/o0-1)*100,2), perp=round(pdl.reindex(x.index).sum()), spot=round(sd.reindex(x.index).sum()),
                ll=round(liq.long_liq.reindex(x.index).sum()), sl=round(liq.short_liq.reindex(x.index).sum()), vol=round(x.vol_ratio.mean(),2))
for a,b,n in [("22/12 21:00","22/12 23:00","markup"),("23/12 00:00","23/12 03:00","AR"),("23/12 04:00","23/12 13:00","compression"),("23/12 14:00","23/12 16:00","cassure"),("23/12 17:00","23/12 20:00","rebond"),("22/12 18:00","22/12 20:00","base")]:
    print(n, seg(a,b))
print("retracement", (49588-46133)/(49588-44953))
print("short stock", zoom.short_stock(oi, pdl, liq["short_liq"], P("22/12 23:00"), P("23/12 20:00")))
print("ATR 1h", h.atr.iloc[-1], "ATR4h", fr["4h"].atr.iloc[-2], "ATR8h", fr["8h"].atr.iloc[-2])
fr_=pd.read_pickle(SP+"fr_1h.pkl"); print(fr_.tail(3)); ls=pd.read_pickle(SP+"ls_1h.pkl"); print(ls.tail(2))

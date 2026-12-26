import json, pandas as pd
from screener import clock, zoom, session, scenario_cores as SC
from screener.guard import StructureTF
from screener.features import add_features
SP="/tmp/claude-0/s/267260271212/scratchpad/b1h/"; P=lambda s: clock.parse(s,2026)
h=add_features(pd.read_parquet(SP+"ohlcv_1h.parquet")).iloc[:-1]
oi=pd.read_pickle(SP+"oi_1h.pkl")["close"]; pdl=pd.read_pickle(SP+"pdelta_1h.pkl"); sd=pd.read_pickle(SP+"sdelta_1h.pkl"); liq=pd.read_pickle(SP+"liq_1h.pkl"); ls=pd.read_pickle(SP+"ls_1h.pkl")
pdl=pdl if isinstance(pdl,pd.Series) else pdl.iloc[:,0]; sd=sd if isinstance(sd,pd.Series) else sd.iloc[:,0]
def seg(a,b):
    i=(h.index>=P(a))&(h.index<=P(b)); x=h[i]; O=oi.reindex(h.index).ffill()
    o0=O.shift(1)[i].iloc[0]; o1=O[i].iloc[-1]
    return dict(px=f"{x.open.iloc[0]:.0f}->{x.close.iloc[-1]:.0f} (h {x.high.max():.0f} l {x.low.min():.0f})", oi=round((o1/o0-1)*100,2), perp=round(pdl.reindex(x.index).sum()), spot=round(sd.reindex(x.index).sum()),
                ll=round(liq.long_liq.reindex(x.index).sum()), sl=round(liq.short_liq.reindex(x.index).sum()), vol=round(x.vol_ratio.mean(),2),
                L=f"{ls.pct_long.reindex(x.index).iloc[0]:.1f}->{ls.pct_long.reindex(x.index).iloc[-1]:.1f}")
S={"M1 hausse":("24/12 06:00","24/12 17:00"),"M2 réaction AR":("24/12 18:00","24/12 21:00"),"M3 retour ST":("24/12 22:00","25/12 07:00"),"M4 UTAD":("25/12 08:00","25/12 11:00"),
   "M5 SOW1":("25/12 12:00","25/12 15:00"),"M6 plage":("25/12 16:00","25/12 21:00"),"M7 LPSY1":("25/12 22:00","26/12 02:00"),"M8 SOW2":("26/12 03:00","26/12 05:00"),"M9 LPSY2":("26/12 06:00","26/12 09:00"),"M10 repli":("26/12 10:00","26/12 10:00")}
for k,(a,b) in S.items(): print(k,a,b,seg(a,b))
print("stock shorts depuis UTAD", zoom.short_stock(oi,pdl,liq["short_liq"],P("25/12 10:00"),P("26/12 10:00")))
try:
    r=session.session_rvol(h); print("rvol séance", r.tail(4).round(2).to_dict())
except Exception as e: print("session", e)
print("fr", pd.read_pickle(SP+"fr_1h.pkl").tail(3).to_dict())
# cœurs
frames={tf:pd.read_parquet(SP+f"ohlcv_{tf}.parquet")[["open","high","low","close","volume"]].iloc[:-1] for tf in ("1h","4h")}
legs=[{"name":"jambe 50 299 → 48 741","from":["25/12 23:00",50299],"to":["26/12 05:00",48741],"mode":"deep"},
      {"name":"jambe 50 705 → 48 741","from":["25/12 11:00",50705],"to":["26/12 05:00",48741],"mode":"deep"}]
lv=SC.collect_levels(frames, legs, "24/12 16:00", 2026)
scen=json.load(open(SP+"scen.json"))
cores=SC.build_cores({"forecast":{"scenarios":scen}}, lv, 399.0, float(h.close.iloc[-1]), floor="1h")
for c in cores:
    z=c["zone"]; print(c["id"],c["scenario"],z["lo"],z["hi"],z["t0"],z["t1"],"→",c["lo"],c["hi"],"score",c["score"],"ordre",c["order"])
    for it in c["items"]: print("    ",it["family"],it["label"],it["lo"],it["hi"])
    if c["ignored"]: print("     ignorées:",c["ignored"])
json.dump(cores,open(SP+"cores.json","w"),ensure_ascii=False)

import pandas as pd, pickle
from screener import zoom, confluence as cf, clock
from screener.features import add_features
from screener.interactive import scenario_track_state
SP="/tmp/claude-0/s/267260271212/scratchpad/zoom22/"
u=lambda s: pd.Timestamp(s,tz="UTC")
h1=pd.read_parquet(SP+"ohlcv_1h.parquet"); h4=pd.read_parquet(SP+"ohlcv_4h.parquet")
raw=h1[h1.index<=u("2026-12-22 16:00")]; raw.to_parquet(SP+"ohlcv_1h_1800.parquet")
df=add_features(raw); PRICE=float(df.close.iloc[-1]); ATR1=float(df.atr.iloc[-1])
print("prix 18h", PRICE, "ATR1", round(ATR1))
# 1. état des trajets du plan 4h (ancre : bougie 4h de 1h le 21/12, cours 45 581) à la bougie 4h de 17h le 22/12 (j = 10)
m=zoom.load_master("analyses/btc_4h/2026-12-21_1630.json"); mp=zoom.master_probs(m)
for sc in m["forecast"]["scenarios"]:
    st,gap=scenario_track_state(sc["points"],45581,10,PRICE,1336)
    print(f"  {sc['id']:3s} {mp[sc['id']]:>4.0f} %  {st:22s} écart {gap:+.0f} ({gap/1336:+.2f} ATR 8h)")
# 2. maillon LPSY : bougie du sommet du dernier rebond (depuis le creux de 14h)
w=df[df.index>=u("2026-12-22 13:00")]; top=w["high"].idxmax(); print("sommet du rebond", clock.fmt(top) if hasattr(clock,'fmt') else top, w.loc[top,"high"])
print("LPSY ?", zoom.link_validated(df.loc[top],"LPSY","down"))
print("bougie 5h (45 917) ?", zoom.link_validated(df.loc[u("2026-12-22 04:00")],"LPSY","down"))
print("SOW 6h ?", zoom.link_validated(df.loc[u("2026-12-22 05:00")],"SOW","down"), "creux", df.loc[u("2026-12-22 05:00"),"low"])
oi=pd.read_pickle(SP+"oi_1h.pkl")["close"]; pdl=pd.read_pickle(SP+"pdelta_1h.pkl"); sdl=pd.read_pickle(SP+"sdelta_1h.pkl"); liq=pd.read_pickle(SP+"liq_1h.pkl")
st=zoom.rebound_stats(df,u("2026-12-22 13:00"),oi,pdl,sdl,leg_high=45737.97)
print("rebond 14h→17h", {k:(round(v,3) if isinstance(v,float) else v) for k,v in st.items()}, zoom.who_acts(st))
st2=zoom.rebound_stats(df,u("2026-12-22 06:00"),oi,pdl,sdl)
print("depuis 7h", {k:(round(v,2) if isinstance(v,float) else v) for k,v in st2.items()}, zoom.who_acts(st2))
ss=zoom.short_stock(oi,pdl,liq["short_liq"],u("2026-12-21 07:00"),u("2026-12-22 16:00")); print("stock de shorts depuis le sommet 46 085", {k:round(v,2) for k,v in ss.items()})
ls=pd.read_pickle(SP+"ls_1h.pkl"); print("foule % longs 7h→17h", ls["pct_long"].reindex(df.index).loc[u("2026-12-22 06:00")], "→", ls["pct_long"].reindex(df.index).iloc[-1])
print("liq 9h-17h: longs", round(liq["long_liq"].reindex(df.index).loc[u("2026-12-22 08:00"):].sum()), "shorts", round(liq["short_liq"].reindex(df.index).loc[u("2026-12-22 08:00"):].sum()))
# 3. confluences
h4c=h4[h4.index<=u("2026-12-22 12:00")].copy()
p=h1[(h1.index>=u("2026-12-22 16:00"))&(h1.index<=u("2026-12-22 16:00"))]
h4c.loc[u("2026-12-22 16:00")]=[p.open.iloc[0],p.high.max(),p.low.min(),p.close.iloc[-1],p.volume.sum()]
lv=cf.order_blocks(h4c,120,"4h")+cf.order_blocks(df,150,"1h")+cf.fair_value_gaps(df,150,"1h")+cf.fair_value_gaps(h4c,60,"4h")
leg="jambe 22/12 5h → 7h (45 917 → 44 640)"
lv+=cf.fib_levels(45917.13,44640.09,leg,mode="deep")+cf.fib_levels(45917.13,44640.09,leg,mode="shallow")
lv+=cf.liquidity_pools(df,150)+cf.volume_profile(df[df.index>=u("2026-12-15 04:00")])
lv+=cf.anchored_vwap(df,u("2026-12-22 06:00"),"creux 22/12 7h")+cf.ema_levels({"4h":h4c})
lv+=[cf.Level("wyckoff",45649,45649,"T3 45 649 : bas de K4, la glace"),cf.Level("wyckoff",46067,46067,"CP 46 067 : haut de K4"),
     cf.Level("wyckoff",46148,46148,"LPS 46 148"),cf.Level("wyckoff",45666,45666,"sommet du LPSY de 17h (45 666)"),
     cf.Level("wyckoff",45917,45917,"sommet du 22/12 5h (45 917)")]
pickle.dump(lv,open(SP+"levels_1800.pkl","wb"))
for l in sorted(lv,key=lambda l:l.mid):
    if 45300<=l.mid<=46200: print(f"   {l.family:8s} {l.lo:8.0f} {l.hi:8.0f} {l.label}")
for name,z in {"LPSY17":zoom.WyckoffZone(45562,45666,"zone du LPSY de 17h"),"K4":zoom.ice_zone(45649,46067,"K4")}.items():
    cz=zoom.zone_confluence(lv,z,ATR1,side="short",price=PRICE)
    print(name,[(round(x.lo),round(x.hi),x.score,x.reasons()) for x in cz["all"]],"->",cz["core"] and (round(cz["core"].lo),round(cz["core"].hi)))
print("extrême 24 h", df[df.index>u("2026-12-21 16:00")]["high"].max())

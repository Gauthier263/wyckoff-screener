import json, pandas as pd
from screener import clock, scenario_cores as SC
SP="/tmp/claude-0/s/267260271212/scratchpad/a1h/"
frames={}
for tf in ("1h","4h"):
    d=pd.read_parquet(SP+f"ohlcv_{tf}.parquet")[["open","high","low","close","volume"]]
    frames[tf]=d.iloc[:-1]          # bougies closes (1h : 20h CET ; 4h : 17h CET)
start=float(frames["1h"].close.iloc[-1])
cfg={"legs":[{"name":"jambe 44 953 → 49 588","from":["22/12 18:00",44953],"to":["22/12 23:00",49588],"mode":"deep"}],"vp_from":"21/12 15:00"}
lv=SC.collect_levels(frames, cfg["legs"], cfg["vp_from"], 2026)
scen=json.load(open(SP+"scen.json"))
cores=SC.build_cores({"forecast":{"scenarios":scen}}, lv, 368.0, start, floor="1h")
for c in cores:
    z=c["zone"]; print(c["id"],c["scenario"],z["lo"],z["hi"],z["t0"],z["t1"],"→",c["lo"],c["hi"],"score",c["score"],"ordre",c["order"])
    for it in c["items"]: print("    ",it["family"],it["label"],it["lo"],it["hi"])
    if c["ignored"]: print("     ignorées:",c["ignored"])
json.dump(cores,open(SP+"cores.json","w"),ensure_ascii=False)

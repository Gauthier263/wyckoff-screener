import pandas as pd
from screener import data as d
SP="/tmp/claude-0/s/267260271212/scratchpad/a1h/"
ex=d.get_exchange("binance"); S="BTC/USDT"
for tf,n in [("1h",400),("30m",400),("4h",400),("8h",300),("1d",200)]:
    r=ex.fetch_ohlcv(S,tf,limit=n); df=pd.DataFrame(r,columns=["ts","open","high","low","close","volume"]); df.index=pd.to_datetime(df.ts,unit="ms",utc=True); df.drop(columns="ts").to_parquet(SP+f"ohlcv_{tf}.parquet")
for tf in ["1h","30m"]:
    d.fetch_open_interest_ohlc(S,tf,400).to_pickle(SP+f"oi_{tf}.pkl")
    d.fetch_taker_delta(S,tf,400).to_pickle(SP+f"sdelta_{tf}.pkl")
    d.fetch_perp_taker_delta(S,tf,400).to_pickle(SP+f"pdelta_{tf}.pkl")
    d.fetch_liquidations(S,tf,400).to_pickle(SP+f"liq_{tf}.pkl")
d.fetch_funding_rate(S,"1h",400).to_pickle(SP+"fr_1h.pkl")
d.fetch_long_short_ratio(S,"1h",400).to_pickle(SP+"ls_1h.pkl")
print("ok")

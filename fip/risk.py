"""Build factor inputs and implement the monthly risk controls."""

import zipfile

import numpy as np
import pandas as pd


def factors(raw, dest):
    def french(file, daily, cols):
        with zipfile.ZipFile(raw / file) as z:
            lines = z.read(z.namelist()[0]).decode("latin1").splitlines()
        data = [line.strip().split(",") for line in lines]
        data = [
            r
            for r in data
            if r[0].isdigit()
            and len(r[0]) == (8 if daily else 6)
            and "1979" <= r[0][:4] <= "2025"
        ]
        f = pd.DataFrame(data, columns=["date"] + cols).set_index("date").astype(float)
        f.index = pd.to_datetime(f.index, format="%Y%m%d" if daily else "%Y%m")
        assert not f.isin([-99.99, -999]).any().any()
        return f / 100

    cols = ["market", "smb", "hml", "rf"]
    m = french("F-F_Research_Data_Factors_CSV.zip", False, cols).drop(columns="rf")
    d = french("F-F_Research_Data_Factors_daily_CSV.zip", True, cols)
    mom = french("F-F_Momentum_Factor_daily_CSV.zip", True, ["mom"])
    assert d.index.equals(mom.index)
    m["mom"] = (1 + mom.mom).resample("MS").prod() - 1
    # Compress daily market observations into exact hedge P&L coefficients.
    # The old hedge earns day one. The new hedge earns subsequent days.
    rows = []
    for month, block in d.groupby(pd.Grouper(freq="MS")):
        r = block.market.values
        growth = 1 + r + block.rf.values
        path = np.cumprod(np.r_[1.0, growth[1:]])
        rows.append((month, r[0], growth[0], path[:-1] @ r[1:], path[-1]))
    h = pd.DataFrame(
        rows, columns=["date", "first", "first_growth", "rest", "rest_growth"]
    ).set_index("date")
    assert len(m) == 564 and m.index.equals(h.index)
    m.join(h).to_csv(dest / "factors.csv")


def controls(g, market):
    """Use only observations known at the previous month-end."""
    beta = (g.rolling(36, 12).cov(market) / market.rolling(36, 12).var()).shift().fillna(0)
    scale = (0.15 / (np.sqrt(12) * g.rolling(12).std())).shift().clip(upper=1).fillna(1)
    return beta, scale


def manage(folder):
    a = pd.read_csv(folder / "stocks.csv", parse_dates=["date"])
    f = pd.read_csv(folder / "factors.csv", parse_dates=["date"]).set_index("date")
    market = f.market
    records = {}
    for book, z in a.groupby("book"):
        raw = z[z.scaled == 0].set_index("date").sort_index()
        scaled = z[z.scaled == 1].set_index("date").sort_index()
        assert raw.index.equals(f.index) and scaled.index.equals(f.index)
        g = raw.long + raw.short
        beta, scale = controls(g, market)
        styles = ["both"]
        if book in ["MOM", "FIP", "Value", "FIP11", "LargeFIP", "P20FIP"]:
            styles.append("base")
        if book == "FIP":
            styles += ["vol", "hedge"]
        for rule in styles:
            use_scale = rule in ["both", "vol"]
            v = (scaled if use_scale else raw).copy()
            v["h"] = -beta * (scale if use_scale else 1) if rule in ["both", "hedge"] else 0.0
            prior = (v.h * f.rest_growth).shift().fillna(0)
            v["hpnl"] = prior * f["first"] + v.h * f.rest
            v["hturn"] = (v.h - prior * f.first_growth).abs()
            v.loc[v.index[-1], "hturn"] += abs(v.h.iloc[-1] * f.rest_growth.iloc[-1])
            v["cost"] = v.fee + 0.0005 * v.hturn
            v["gross"] = v.long + v.short + v.hpnl
            v["ret"] = v.gross - v.cost
            records[book, rule] = v.loc["1980":]
    return records, f[["market", "smb", "hml", "mom"]]

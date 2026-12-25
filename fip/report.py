"""Compute the eight tables and in-text statistics for the paper."""

from math import erfc, sqrt

import numpy as np
import pandas as pd
from .risk import manage

PERIODS = {"IS": ("1980", "2007"), "OOS": ("2008", "2025"), "Full": ("1980", "2025")}
LABELS = {"MOM": "MOM", "FIP": "12M FIP EW", "FIP11": "11M FIP EW", "Value": "12M FIP VW"}


def fit(series, factors=None):
    """OLS, Bartlett HAC with six lags, no small-sample correction."""
    y = np.asarray(series)
    X = np.ones((len(y), 1))
    if factors is not None:
        assert series.index.equals(factors.index)
        X = np.column_stack((X, factors))
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    score = X * (y - X @ b)[:, None]
    meat = score.T @ score
    for lag in range(1, 7):
        cross = score[lag:].T @ score[:-lag]
        meat += (1 - lag / 7) * (cross + cross.T)
    inv = np.linalg.inv(X.T @ X)
    return b, b / np.sqrt(np.diag(inv @ meat @ inv))


def perf(x):
    equity = np.r_[1, 1 + x.cumsum()]
    return (
        1200 * x.mean(),
        100 * sqrt(12) * x.std(),
        sqrt(12) * x.mean() / x.std(),
        100 * (equity / np.maximum.accumulate(equity) - 1).min(),
    )


def report(folder, dest):
    books, factors = manage(folder)

    def series(name="FIP", rule="both", period="OOS"):
        a, b = PERIODS.get(period, period)
        return books[name, rule].loc[a:b]

    def table(n, columns, rows):
        data = pd.DataFrame(rows, columns=columns.split())
        assert data.notna().all().all()
        data.to_csv(dest / "tables" / f"table_{n}.csv", index=False, float_format="%.10f")

    # Table 1. Each observation is a six-month return for one formation cohort.
    cells = pd.read_csv(folder / "cohorts.csv").pivot(
        index="skip_end", columns=["id_q", "pret_q"], values="ret6"
    )
    assert cells.shape == (966, 25) and not cells.isna().any().any()
    original = pd.read_csv(folder / "published.csv")
    rows = []
    for i, row in enumerate(original.itertuples(), 1):
        z = cells[i] if i <= 5 else cells[5] - cells[1]
        spread = z[1] - z[5]
        rows.append(
            [
                row.group,
                *list(100 * z.mean()),
                100 * spread.mean(),
                fit(spread)[1][0],
                row.spread,
                row.t,
            ]
        )
    table(1, "Group P1 P2 P3 P4 P5 Spread NW_t Published Published_t", rows)

    # Table 2. Each reporting window starts at unit equity.
    rows = []
    for name, label in LABELS.items():
        for rule in ("base", "both"):
            out = [label, "Raw" if rule == "base" else "Managed"]
            for ph in PERIODS:
                ann, _, sr, _ = perf(series(name, rule, ph).ret)
                out.extend([ann, sr])
            rows.append(out)
    table(2, "Portfolio Rule IS_net IS_SR OOS_net OOS_SR Full_net Full_SR", rows)

    # Table 3. A positive cost difference reduces the net spread.
    rows = []
    for panel, rule in [("A", "base"), ("B", "both")]:

        def legs(name, rule=rule):
            return (
                1200 * series(name, rule)[["long", "short", "hpnl", "cost", "ret"]].mean().values
            )

        m, x = legs("MOM"), legs("FIP")
        rows.extend([[panel, "MOM", *m], [panel, "FIP", *x], [panel, "FIP - MOM", *(x - m)]])
    table(3, "Panel Portfolio Long Short Hedge Cost Net", rows)

    x = series().ret
    m = series("MOM").ret
    raw = series("FIP", "base").ret
    f = factors.loc[x.index]
    rows = []
    for rule, label in [
        ("base", "Raw"),
        ("vol", "Volatility only"),
        ("hedge", "Hedge only"),
        ("both", "Both"),
    ]:
        z = series("FIP", rule).ret
        b, t = fit(z, f.market)
        rows.append([label, *perf(z), b[1], t[1], 100 * z.min()])
    table(4, "Rule Net Volatility SR Max_DD Beta Beta_t Worst_month", rows)

    # Table 5. Resample months in 18 circular blocks of length 12.
    rng = np.random.default_rng(42)
    idx = (rng.integers(0, 216, (5000, 18, 1)) + np.arange(12)) % 216
    rows = []
    for panel, label, y in [
        ("A", "Managed MOM", m),
        ("A", "Managed FIP", x),
        ("A", "Raw FIP - raw MOM", raw - series("MOM", "base").ret),
        ("A", "Managed FIP - managed MOM", x - m),
        ("B", "Managed - raw FIP", x - raw),
        ("B", "11M - 12M", series("FIP11").ret - x),
        ("B", "Value - equal", series("Value").ret - x),
        ("B", "Value FIP - value MOM", series("Value").ret - series("ValueMOM").ret),
    ]:
        lo, hi = np.quantile(y.values[idx].mean((1, 2)) * 1200, [0.025, 0.975])
        alpha, t = fit(y, f)
        rows.append([panel, label, 1200 * y.mean(), fit(y)[1][0], lo, hi, 1200 * alpha[0], t[0]])
    table(5, "Panel Comparison Mean Mean_t Lower_95 Upper_95 Alpha Alpha_t", rows)

    rows = []
    for a, b in [("2008", "2009"), ("2016", "2025"), ("2022", "2025")]:
        r, v = perf(raw.loc[a:b]), perf(x.loc[a:b])
        rows.append([a + "-" + b, r[0], v[0], r[2], v[2], 1200 * m.loc[a:b].mean()])
    table(6, "Period Raw Managed Raw_SR Managed_SR Managed_MOM", rows)

    rows = []
    for label, prefix in [("No size cutoff", ""), ("NYSE P20", "P20"), ("NYSE median", "Large")]:
        v = series(prefix + "FIP")
        rows.append(
            [
                label,
                1200 * series(prefix + "FIP", "base").ret.mean(),
                1200 * v.ret.mean(),
                perf(v.ret)[2],
                1200 * (v.ret - 0.02 * v.borrow).mean(),
                1200 * series(prefix + "Value").ret.mean(),
                1200 * (v.ret - series(prefix + "MOM").ret).mean(),
            ]
        )
    table(7, "Minimum_size Raw Managed SR Borrow_2pct VW Versus_MOM", rows)

    rows = []
    for name, label in LABELS.items():
        z = series(name)
        rows.append(
            [
                label,
                *[
                    1200 * r.mean()
                    for r in [
                        z.gross,
                        z.cost,
                        z.ret,
                        z.ret - 0.02 * z.borrow,
                        z.ret - 0.05 * z.borrow,
                        z.ret - z.cost,
                    ]
                ],
            ]
        )
    table(8, "Portfolio Gross Cost Net Borrow_2pct Borrow_5pct Double_cost", rows)

    v = series()
    cap = pd.read_csv(folder / "concentration.csv").largest
    count = pd.read_csv(folder / "universe.csv").eligible
    large = series("LargeFIP").ret - series("LargeMOM").ret
    assert len(cap) == 432 and len(count) == 552
    ann = (x - m).groupby(x.index.year).sum()
    facts = {
        "2.1 Eligible mean": count.mean(),
        "2.1 Eligible min": count.min(),
        "2.1 Eligible max": count.max(),
        "3.1 Cohorts": len(cells),
        "5.2 Short contribution share (%)": 100
        * (v.short - series("MOM").short).mean()
        / (x - m).mean(),
        "5.3 Scaling gain t": fit(series("FIP", "vol").ret - raw)[1][0],
        "5.3 Hedge gain t": fit(series("FIP", "hedge").ret - raw)[1][0],
        "5.3 Long hedge months": (series("FIP", "hedge").h > 0).sum(),
        "5.3 Raw worst month": raw.idxmin().strftime("%Y-%m"),
        "5.3 Managed worst month": x.idxmin().strftime("%Y-%m"),
        "5.4 Standalone alpha p": erfc(abs(fit(x, f)[1][0]) / sqrt(2)),
        "5.4 Managed FIP momentum loading": fit(x, f)[0][-1],
        "5.4 Managed MOM momentum loading": fit(m, f)[0][-1],
        "5.4 Loading difference t": fit(x - m, f)[1][-1],
        "5.4 Years ahead": (ann > 0).sum(),
        "5.4 FIP 2009 (%)": 100 * x.loc["2009"].sum(),
        "5.4 MOM 2009 (%)": 100 * m.loc["2009"].sum(),
        "6.1 In-sample 11M minus 12M t": fit(
            series("FIP11", "both", "IS").ret - series("FIP", "both", "IS").ret
        )[1][0],
        "6.1 Drift 11M (%)": 1200 * series("Drift11").ret.mean(),
        "6.1 Drift 12M (%)": 1200 * series("Drift12").ret.mean(),
        "6.2 VW drawdown magnitude (%)": -perf(series("Value").ret)[3],
        "6.2 Median maximum weight (%)": 100 * cap.median(),
        "6.2 Largest weight (%)": 100 * cap.max(),
        "6.4 Large spread t": fit(large)[1][0],
        "6.4 Large alpha (pp)": 1200 * fit(large, f)[0][0],
        "6.4 Large alpha t": fit(large, f)[1][0],
        "7 Annual stock volume (%)": 1200 * v.turn.mean(),
        "7 Annual hedge volume (%)": 1200 * v.hturn.mean(),
        "7 Average short exposure (%)": 1200 * v.borrow.mean(),
        "7 Break-even annual borrow fee (%)": 100 * x.mean() / v.borrow.mean(),
    }
    pd.Series(facts, name="Value").to_csv(
        dest / "text_statistics.csv", index_label="Paper statistic"
    )
    return series

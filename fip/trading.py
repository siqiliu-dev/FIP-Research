"""Six monthly cohorts plus a slot for delayed exits."""

import duckdb
import numpy as np
import pandas as pd

# Name, universe, formation months, continuity filter, weighting.
BOOKS = [
    ("MOM", 0, 12, False, "EW"),
    ("FIP", 0, 12, True, "EW"),
    ("FIP11", 0, 11, True, "EW"),
    ("Value", 0, 12, True, "VW"),
    ("ValueMOM", 0, 12, False, "VW"),
    ("Drift12", 0, 12, True, "Drift"),
    ("Drift11", 0, 11, True, "Drift"),
]
for number, prefix in [(1, "P20"), (2, "Large")]:
    BOOKS.extend(
        [
            (prefix + "MOM", number, 12, False, "EW"),
            (prefix + "FIP", number, 12, True, "EW"),
            (prefix + "Value", number, 12, True, "VW"),
        ]
    )


def formation_weights(a, ids, date):
    """Build signed one-sixth sleeves for the new formation month."""
    year, K, N = date.year, len(BOOKS), len(ids)
    concentration = []
    target = np.zeros((K, N))
    for row, (name, pool, months, screen, weight) in enumerate(BOOKS):
        subset = a[(a.pool == pool) & (a.lookback == months)]
        if screen:
            subset = subset[subset.g == 5]
        for side, sign in [(1, 1), (5, -1)]:
            leg = subset[subset.p == side]
            idx = np.searchsorted(ids, leg.permno)
            size = (
                leg.mthcap.fillna(0).clip(lower=0).values
                if weight == "VW"
                else np.ones(len(idx))
            )
            shares = size / size.sum()
            target[row, idx] = sign * shares / 6
            if name == "Value" and year >= 2008:
                concentration.append(
                    (date, "Long" if side == 1 else "Short", shares.max())
                )
    assert np.allclose(abs(target).sum(1), 1 / 3) and np.allclose(target.sum(1), 0)
    return target, concentration


def simulate(folder, dest):
    db = duckdb.connect(config={"threads": 4})

    def read(name, condition=""):
        path = (folder / (name + ".parquet")).as_posix().replace("'", "''")
        return db.sql(f"select * from '{path}' {condition}").df()

    S = read("sel").groupby("skip_end")
    caps = read("caps").groupby("eom")
    K = len(BOOKS)
    oldids = np.array([], int)
    w = np.zeros((7, 2 * K, 0))
    mem = w[:6].copy()
    age = np.zeros(0, int)
    rows, history, concentration = [], [], []
    drift = np.tile([b[-1] == "Drift" for b in BOOKS], 2)
    for year in range(1979, 2026):
        y = read("tape", f"where year(dt)={year}")
        assert not y.duplicated(["permno", "dt"]).any()
        for month, t in y.groupby(y.dt.dt.month):
            date = pd.Timestamp(year, month, 1)
            e = date - pd.Timedelta(days=1)
            a = S.get_group(e)
            ids = np.union1d(a.permno.unique(), oldids[w.any(axis=(0, 1))])
            _, before_idx, after_idx = np.intersect1d(oldids, ids, return_indices=True)
            oldids = ids
            N = len(ids)

            def align(arr, N=N, after_idx=after_idx, before_idx=before_idx):
                result = np.zeros((*arr.shape[:-1], N), dtype=arr.dtype)
                result[..., after_idx] = arr[..., before_idx]
                return result

            w, mem, age = map(align, (w, mem, age))
            target, maxima = formation_weights(a, ids, date)
            concentration.extend(maxima)
            target = np.tile(target, (2, 1))
            # All estimates stop at the previous month.
            scale = (
                np.minimum(1, 0.15 / (np.std(history[-12:], axis=0, ddof=1) * np.sqrt(12)))
                if len(history) >= 12
                else np.ones(K)
            )
            # Earn the first session on the old book, then rebalance at the close.
            D = np.sort(t.dt.unique())
            t = t[t.permno.isin(ids)]
            loc = np.searchsorted(D, t.dt), np.searchsorted(ids, t.permno)
            r = np.full((len(D), N), np.nan)
            r[loc] = t.r
            ex = np.zeros_like(r, bool)
            ex[loc] = t.exited
            can = np.zeros_like(ex)
            can[loc] = t.tradeable
            can = can[0]
            # A missing return is distinct from an observed zero. Exit on day 21.
            stale = np.zeros_like(ex)
            for d in range(len(D)):
                age = np.where(np.isnan(r[d]) & ~ex[d], age + 1, 0)
                stale[d] = age == 21
            r = np.nan_to_num(r)
            mult = (1 + r) * ~(ex | stale)
            old = w.sum(0)
            w *= mult[0]
            before = w.sum(0)
            # Keep untradable expiries in slot 6 and retry next month.
            w[6] = (w[6] + w[0]) * ~can
            w[:5] = w[1:6].copy()
            w[5] = target * can
            mem[:5] = mem[1:].copy()
            mem[5] = target * can
            np.copyto(w[:6], mem, where=(w[:6] != 0) & can & ~drift[None, :, None])
            # Match the unscaled shadow book at this close, except blocked names.
            np.copyto(w[:6, K:], w[:6, :K] * scale[None, :, None], where=can)
            book = w.sum(0)
            delta = book - before
            assert np.max(abs(delta[:, ~can]), initial=0) < 1e-11
            path = np.vstack([np.ones(N), np.cumprod(mult[1:], axis=0)])
            per = (path[:-1] * r[1:]).sum(0)

            def dot(x, v):
                return np.einsum("ij,j->i", x, v)

            gross = dot(old, r[0]) + dot(book, per)
            long = dot(old.clip(min=0), r[0]) + dot(book.clip(min=0), per)
            # Charge on net orders, stale exits and final liquidation.
            reserve = abs(old) * stale[0] + abs(book) * (path[:-1] * stale[1:]).sum(0)
            trade = abs(delta) + reserve
            if date == pd.Timestamp(2025, 12, 1):
                trade += abs(book * path[-1])
            cap = caps.get_group(e).set_index("permno").mthcap.reindex(ids).values
            fee = dot(trade, np.where(cap >= a.p50.iloc[0], 0.0005, 0.0015))
            # Daily short exposure averaged over the month, divided by twelve.
            borrow = (
                (-old.clip(max=0).sum(1) - dot(book.clip(max=0), path[:-1].sum(0))) / len(D) / 12
            )
            history.append(gross[:K].copy())
            for i, (name, *_) in enumerate(BOOKS):
                for scaled in (0, 1):
                    j = i + scaled * K
                    rows.append(
                        (
                            date,
                            name,
                            scaled,
                            long[j],
                            gross[j] - long[j],
                            fee[j],
                            trade[j].sum(),
                            borrow[j],
                        )
                    )
            w *= path[-1]
        print("Completed", year, flush=True)
    pd.DataFrame(
        rows, columns=["date", "book", "scaled", "long", "short", "fee", "turn", "borrow"]
    ).to_csv(dest / "stocks.csv", index=False)
    pd.DataFrame(concentration, columns=["date", "side", "largest"]).to_csv(
        dest / "concentration.csv", index=False
    )
    db.close()

"""Reproduce Figures 2-4 and export the plotted values."""

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def draw(returns, dest, show=None):
    names = {"FIP": "12M FIP EW", "FIP11": "11M FIP EW", "Value": "12M FIP VW"}
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "axes.spines.bottom": False,
            "axes.axisbelow": True,
            "axes.labelcolor": "#24334d",
            "xtick.color": "#465265",
            "ytick.color": "#465265",
            "pdf.fonttype": 42,
        }
    )
    colors = ["#124672", "#b95329", "#168173"]

    def finish(fig, axs, name):
        for ax in axs:
            ax.grid(axis="y", color="#dce3e9", linewidth=0.65)
            ax.axhline(0, color="#697889", lw=0.7)
            ax.tick_params(length=0, pad=4)
            ax.margins(x=0.012)
        if name != "active":
            for i, ax in enumerate(axs):
                lines = [line for line in ax.get_lines() if not line.get_label().startswith("_")]
                pd.DataFrame(
                    {line.get_label(): line.get_ydata() for line in lines},
                    index=lines[0].get_xdata(),
                ).dropna().to_csv(
                    dest
                    / "series"
                    / (
                        {"path": ["figure_2_pnl", "figure_2_drawdown"], "rolling": ["figure_4"]}[
                            name
                        ][i]
                        + ".csv"
                    ),
                    index_label="month_end",
                )
        fig.tight_layout(pad=0.5)
        fig.savefig(
            dest
            / "figures"
            / ({"path": "figure_2", "active": "figure_3", "rolling": "figure_4"}[name] + ".pdf"),
            bbox_inches="tight",
            pad_inches=0.04,
        )
        if show is not None:
            show(fig)
        plt.close(fig)

    fig, axs = plt.subplots(2, 1, figsize=(7, 3.65), sharex=True)
    for j, (k, s, n) in enumerate(
        [
            ("FIP", "both", "Managed FIP"),
            ("FIP", "base", "Raw FIP"),
            ("MOM", "both", "Managed MOM"),
        ]
    ):
        x = returns(k, s).ret
        eq = pd.concat(
            [
                pd.Series([1.0], index=[pd.Timestamp("2007-12-31")]),
                pd.Series(1 + x.cumsum().values, index=x.index + pd.offsets.MonthEnd()),
            ]
        )
        for ax, y in zip(axs, [eq - 1, eq / eq.cummax() - 1]):
            ax.plot(
                eq.index,
                y * 100,
                lw=1.5 if j == 0 else 1.1,
                color=colors[j],
                label=n,
                ls=["-", "--", "-."][j],
            )
    axs[0].set_ylabel("P&L ($)")
    axs[1].set_ylabel("Drawdown (%)")
    axs[0].legend(ncol=3, loc="upper left", fontsize=8, frameon=False)
    axs[0].set_ylim(top=205)
    finish(fig, axs, "path")
    fig, ax = plt.subplots(figsize=(7, 2.4))
    x = returns("FIP", "both").ret - returns("MOM", "both").ret
    y = x.groupby(x.index.year).sum() * 100
    y.rename("FIP_minus_MOM_pp").to_csv(dest / "series/figure_3.csv", index_label="year")
    ax.bar(y.index, y, color=[colors[0] if v >= 0 else colors[1] for v in y], width=0.74)
    ax.set_xticks(y.index, [str(z)[2:] for z in y.index])
    ax.set_ylabel("FIP minus MOM (pp)")
    ax.set_xlabel("Calendar year (2008 to 2025)")
    finish(fig, [ax], "active")
    fig, ax = plt.subplots(figsize=(7, 2.65))
    for j, k in enumerate(["FIP", "FIP11", "Value"]):
        x = returns(k, "both").ret
        y = x.rolling(36).mean() * np.sqrt(12) / x.rolling(36).std()
        ax.plot(
            x.index + pd.offsets.MonthEnd(),
            y,
            color=colors[j],
            lw=1.35,
            ls=["-", "--", "-."][j],
            label=names[k],
        )
    ax.legend(ax.get_lines(), ["12M equal", "11M equal", "12M value"],
              ncol=3, loc="upper left", bbox_to_anchor=(0, 1.19), frameon=False)
    ax.set_ylabel("36-month Sharpe ratio")
    finish(fig, [ax], "rolling")

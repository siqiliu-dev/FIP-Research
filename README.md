# Does Information Continuity Improve Momentum?

This project tests whether continuous price changes improve momentum returns after trading costs. It compares equal-weighted 12-month FIP with conventional momentum, an 11-month lookback and value weighting. The evaluation covers 1980-2025, with 2008-2025 used for the out-of-sample comparison.

## Read the research

Both notebooks include saved outputs and can be read directly on GitHub.

1. [Data and portfolio construction](01_Research.ipynb) covers CRSP and Compustat, delistings, PRET and ID, double sorts and daily trading with six overlapping cohorts.
2. [Performance and risk](02_Analysis.ipynb) covers volatility targeting, beta hedging, factor regressions, costs and the paper's exhibits.

[Tables](reference/outputs/tables/) | [Figures](reference/outputs/figures/) | [Plot data](reference/outputs/series/) | [Data sources](SOURCES.md)

## Run locally

Use Python 3.14 in a virtual environment from the repository root.

~~~bash
python -m pip install -r requirements.txt
python -m jupyterlab
~~~

**Full study.** Place the ten files listed in [SOURCES.md](SOURCES.md) in a new `data/raw/` directory or set `FIP_RAW`. Run notebooks 01 and 02 in order, or use `python run.py`. New results go to `results/`. Licensed raw data are excluded.

**Analysis only.** Set `USE_REFERENCE = True` in notebook 02 or run `python run.py --start reference`. This uses the included aggregate inputs and writes to `preview/`. [Figure 1](figure_1.tex) is a separate TikZ diagram.

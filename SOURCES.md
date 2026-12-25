# Data sources and variable definitions

## Published comparison

Da, Zhi, Umit G. Gurun and Mitch Warachka (2014). [Frog in the Pan: Continuous Information and Momentum](https://doi.org/10.1093/rfs/hhu003), Review of Financial Studies 27(7), 2171-2218. The last two columns of Table 1 are transcribed from the unadjusted 1927 sample in Table 2, Panel A ([author copy, page 14](https://academicweb.nd.edu/~zda/Frog.pdf#page=14)). reference/inputs/published.csv contains these six published spread and t pairs only. The replicated columns are calculated separately.

## Stock and accounting data

The security-level source is [WRDS](https://wrds-www.wharton.upenn.edu/). Obtain the exports through an authorized account. The supplement excludes the underlying WRDS files. Use comma-separated headers, ISO dates, unmodified identifiers and decimal returns. Column names are case-insensitive. The filenames below are local export names.

| Export | Source and fields used |
|---|---|
| Stock1925-1999.csv and Stock2000-2025.csv | CRSP US Stock, daily CIZ. PERMNO, DlyCalDt, DlyRet, TradingStatusFlg, DlyPrc, DlyVol. These are ordinary daily records. Separate exit rows must not be duplicated here. |
| StockMonth1925-2025.csv | CRSP monthly CIZ. PERMNO, MthCalDt, MthPrc, MthRet, MthCap, PrimaryExch, MthDelFlg, USIncFlg, SecurityType, SecuritySubType, ShareType, IssuerType, ConditionalType, TradingStatusFlg. |
| CRSP_Delisting1925-2026.csv | CRSP daily delisting records. PERMNO, DlyCalDt, DlyPrevDt, DlyRet, DlyRetx, DlyRetMissFlg, DlyDelFlg. |
| CRSP_Delisting_Information.csv | CRSP Delisting Information. PERMNO, PrimaryExch, DelistingDt, DelDlyDt, DelRet, DelNextDt, DelAmtDt, DelDivAmt, DelNextPrc, DelDtPrc, DelRetMissType, DelActionType, DelReasonType, DelPaymentType, DelStatusType. |
| Compustat_Annual1950-2025.csv | Compustat North America, Fundamentals Annual. GVKEY, DataDate, IndFmt, DataFmt, Consol, SEQ, CEQ, PSTK, AT, LT, TXDITC, PSTKRV, PSTKL. |
| Linking Table.csv | CRSP/Compustat Merged link history. GVKEY, LPERMNO, LINKDT, LINKENDDT, LINKTYPE, LINKPRIM. |

The original ordinary stock extract covers US-incorporated common shares (EQTY, COM, NS, CORP or ACOR) on N, A and Q. The monthly screen further requires active regular-way trading and an absolute price of at least USD 5. For a security with an unambiguous LC/LU and P/C link, annual accounts enter the July screen following fiscal year-end. The book equity proxy takes SEQ, then CEQ plus PSTK, then AT minus LT, adds deferred taxes and subtracts preferred stock. Negative values are excluded and missing values retained.

prepare.py reconciles daily exits and delisting information. Reported monthly returns take precedence. When the monthly row is absent, reconstruction requires complete daily returns, the last ordinary observation, no later ordinary observation in the month, and an exit return. Replication cohorts omit incomplete or uncertain holding returns and hold cash after identified exits. In daily trading a missing exit payoff is zero. A position with 21 consecutive missing observations is closed at its recorded value with a fee.

## Factors

Use the US CSV archives from the [Kenneth R. French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html). risk.py converts percent to decimal units and uses 1979-2025.

| Archive | Use |
|---|---|
| F-F_Research_Data_Factors_CSV.zip | Monthly Mkt-RF, SMB and HML for hedge estimates and attribution |
| F-F_Research_Data_Factors_daily_CSV.zip | Daily Mkt-RF for the hedge payoff and RF for notional growth |
| F-F_Momentum_Factor_daily_CSV.zip | Daily momentum compounded by calendar month for the four-factor model |

Historical data may be revised. The included aggregates capture the version used in the paper. A fresh download may change estimates.

## Generated work/aggregates and frozen reference/inputs

- **universe.csv**: eligible counts at the preceding month-end for the 552 evaluation months.
- **cohorts.csv**: 966 monthly formation cohorts times 25 cells. PRET quintile 1 is the winner group, 5 the loser group. ID quintile 1 is discrete, 5 continuous. ret6 is the available-stock mean six-month return in decimals. C-D subtracts discrete from continuous within each cohort.
- **concentration.csv**: maximum within-side weight at formation for 216 months and two legs of 12M FIP VW. No security identifiers are included.
- **stocks.csv**: monthly long and signed short contributions before costs, stock fee, absolute trading volume (turn), and monthly borrowing base (borrow). All are fractions of fixed capital. The borrowing base is average daily short exposure divided by 12. The scaled flag distinguishes original and volatility-adjusted stock books before a market hedge.
- **factors.csv**: monthly market excess return, size, value and compounded momentum. first and first_growth are the first session's market excess return and gross market growth. rest is the sum of subsequent daily excess returns weighted by cumulative prior growth since the first close. rest_growth is the remaining gross market growth. These coefficients reproduce daily hedge accounting at monthly frequency.
- **published.csv**: original paper comparison described above.

Book identifiers are MOM (12M EW), FIP (12M FIP EW), FIP11 (11M FIP EW), Value and ValueMOM (12M VW), and Drift11/Drift12 for Section 6.1. P20 and Large prefixes denote the two minimum NYSE size screens in Table 7. No prefix means the price screen without a size floor. Each comparison uses the universe described in the paper.

## Statistical conventions

report.py uses ordinary least squares with an intercept, six-lag Bartlett Newey-West standard errors, and two-sided asymptotic inference. Market beta is the single-factor slope. Four-factor alpha is 12 times the monthly intercept. Table 5 reports percentile intervals for means and paired differences from 5,000 circular bootstrap draws of 18 twelve-month blocks (seed 42). Sharpe ratios use the monthly sample standard deviation and zero net financing income. Figure 2 tracks additive P&L per USD 100 and month-end drawdowns. Figure 3 sums monthly return differences by year. Figure 4 uses trailing 36-month windows.

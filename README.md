# Corporate Credit & Cash-Flow Stress Test: Volvo Car Group

A credit analysis of Volvo Cars built from public filings. It computes historical credit ratios, stresses them under three scenarios, and summarises the result in a credit memo.

**Finding:** leverage is still low, but free cash flow is about -19bn over the last twelve months. Liquidity, not interest cover, is the binding constraint. In a severe downturn it falls below the company's own 10%-of-revenue policy minimum unless capex is cut quickly.

![Cash flow and liquidity under stress](outputs/fcf_and_liquidity.png)

Read the full analysis in [`memo/credit_memo.md`](memo/credit_memo.md).

## What it does

1. **Data** (`data/processed/`): hand-checked figures from the Annual Report 2025 and the Q1-Q3 2026 interim reports, in long CSV format. One number per row, with source document and page.
2. **Metrics** (`src/metrics.py`): free cash flow, net debt (with and without leases), net leverage, EBITDA and FCF interest coverage, liquidity, for FY2024, FY2025 and the last twelve months (LTM) to Sep 2026.
3. **Stress test** (`src/stress_test.py`): Base, Mild and Severe scenarios for the next 12 months. Shocks: revenue contraction, margin compression, higher interest rates, and capex rigidity.
4. **Charts** (`src/charts.py`): free cash flow and liquidity, net leverage, interest coverage.

## Key definitions

| Metric | Definition |
|---|---|
| Free cash flow | Operating cash flow + capex (tangible + intangible) |
| Financial debt | Bonds + liabilities to credit institutions. Buyback obligations excluded |
| Net debt | Financial debt + IFRS 16 leases - cash - marketable securities |
| Net leverage | Net debt / EBITDA (company definition) |
| Interest coverage | EBITDA / interest expense, and FCF / interest expense |
| Liquidity | Cash + marketable securities + undrawn committed facilities |
| LTM | FY2025 + 9M 2026 - 9M 2025 |

## Results at a glance

| | FY2025 | LTM Sep-26 | Base | Mild | Severe |
|---|---:|---:|---:|---:|---:|
| Free cash flow (SEK m) | -5,452 | -18,979 | -18,979 | -23,736 | -31,621 |
| Net debt / EBITDA | -0.56x | 0.25x | 1.01x | 1.52x | 3.21x |
| EBITDA / interest | 28.5x | 18.7x | 18.7x | 14.1x | 8.0x |
| Headroom above liquidity policy (SEK m) | n/a | n/a | +2,004 | +363 | -2,849 |

Scenario columns are 12-month projections from the LTM. Full tables: `outputs/stress_results.csv`, `outputs/capex_sensitivity.csv`.

## Run it

```bash
pip install -r requirements.txt
python3 src/metrics.py        # historical ratios
python3 src/stress_test.py    # scenarios, writes outputs/*.csv
python3 src/charts.py         # writes outputs/*.png
```

## Project structure

```
data/raw/          Source PDFs (not tracked in git, see data/raw/README.md)
data/processed/    Cleaned CSVs: financials, interim, debt, maturities, credit context
src/               metrics.py, stress_test.py, charts.py
outputs/           Charts and result tables
memo/              Credit memo
```

## Data and method notes

- **Sources:** Volvo Car Group Annual and Sustainability Report 2025, and Interim Reports for Q1, Q2 and Q3 2026. Every row carries its source document and page.
- **Reconciliations:** each statement block was checked (revenue + cost of sales = gross income, down to net income; cash flow sums; assets = equity + liabilities; cash flow closing cash = balance sheet cash). FY2025 liquidity (80,822) matches the company's figure exactly.
- **Scenario assumptions are judgement, not data.** They are documented at the top of `src/stress_test.py` and discussed in the memo.
- **Capex flexibility matters.** The severe liquidity breach depends on how fast capex can be cut. A sensitivity is in the memo.

## Limitations

- Taxes and working capital are held at LTM levels. No dividends, new financing or FX effects.
- Ratings, debt by instrument and the maturity table are as of 31 Dec 2025. The Q3 2026 report does not update them.
- Covenant thresholds are not disclosed, so covenant headroom is not measured.
- The company's own EBITDA measure is used. It includes an add-back of the EX90/ES90 impairment.

*Educational project built from public filings. Not investment advice.*

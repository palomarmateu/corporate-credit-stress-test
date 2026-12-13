"""Core credit metrics for Volvo Car Group.

Reads the CSVs in data/processed/ and computes historical credit ratios for
FY2024, FY2025 and the last twelve months (LTM) to 30 Sep 2026.

DEFINITIONS (decided here, repeated in the credit memo):
- Free cash flow (FCF)  = operating cash flow + capex (intangible + tangible).
  Capex includes capitalised R&D (intangible), which is a real recurring cost
  for a carmaker. The company's own FCF (CFO + CFI) is kept as a second line.
- Financial debt        = bonds + liabilities to credit institutions
  (current + non-current). Buyback obligations ("other interest-bearing
  liabilities") are NOT financial debt, see annual report p97 footnote 4.
- Lease liabilities     = IFRS 16 leases. Included in the headline net debt,
  because EBITDA is before lease depreciation, so debt and EBITDA match.
  The version without leases is shown too, because it matches the company's
  own "net cash" APM.
- Net debt              = financial debt (+ leases) - cash - marketable securities.
  Negative net debt means net cash.
- EBITDA                = company APM (annual report p117, quarterly reports).
  LTM EBITDA = FY2025 + (Q1+Q2+Q3 2026) - (Q1+Q2+Q3 2025), because the
  quarterly reports only print EBITDA per quarter.
- Net leverage          = net debt / EBITDA. Not meaningful (NaN) if EBITDA <= 0.
- Interest coverage     = EBITDA / interest expense, and FCF / interest expense.
  Interest expense = IS "Interest expenses and similar charges", as a positive number.
- Liquidity             = cash + marketable securities + undrawn committed facilities
  (the company's own definition).

All amounts are SEK million unless stated.
"""

import math
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "processed"
NAN = float("nan")

# period name -> (kind, balance sheet / period end date)
PERIODS = {
    "FY2024": ("FY", "2024-12-31"),
    "FY2025": ("FY", "2025-12-31"),
    "LTM Sep-26": ("LTM", "2026-09-30"),
}


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def load_financials() -> pd.DataFrame:
    """Read financials.csv and financials_interim.csv into one table."""
    annual = pd.read_csv(DATA_DIR / "financials.csv", parse_dates=["period_start", "period_end"])
    interim = pd.read_csv(DATA_DIR / "financials_interim.csv", parse_dates=["period_start", "period_end"])
    return pd.concat([annual, interim], ignore_index=True)


def load_context() -> pd.DataFrame:
    """credit_context.csv: ratings, policies, rate sensitivity, liquidity at Sep-26."""
    return pd.read_csv(DATA_DIR / "credit_context.csv", parse_dates=["as_of_date"], dtype={"value": str})


def load_debt_maturity() -> pd.DataFrame:
    """debt_maturity.csv: contractual maturities and undrawn facilities at 31 Dec 2025."""
    return pd.read_csv(DATA_DIR / "debt_maturity.csv", parse_dates=["as_of_date"])


# --------------------------------------------------------------------------
# Lookups
# --------------------------------------------------------------------------
def get_value(df: pd.DataFrame, statement: str, line_item: str,
              period_type: str, period_end: str) -> float:
    """Return the single value matching all four filters.

    Raises ValueError if 0 or more than 1 rows match, so a typo or a
    duplicate row can never pass silently.
    """
    mask = (
        (df["statement"] == statement)
        & (df["line_item"] == line_item)
        & (df["period_type"] == period_type)
        & (df["period_end"] == pd.Timestamp(period_end))
    )
    rows = df[mask]
    if len(rows) != 1:
        raise ValueError(
            f"Expected 1 row for {statement}/{line_item}/{period_type}/{period_end}, "
            f"found {len(rows)}"
        )
    return float(rows["value"].iloc[0])


def get_context(ctx: pd.DataFrame, item: str, as_of: str, in_sek_m: bool = True) -> float:
    """One numeric value from credit_context.csv. SEK_bn is converted to SEK m."""
    rows = ctx[(ctx["item"] == item) & (ctx["as_of_date"] == pd.Timestamp(as_of))]
    if len(rows) != 1:
        raise ValueError(f"Expected 1 context row for {item}/{as_of}, found {len(rows)}")
    value = float(rows["value"].iloc[0])
    if in_sek_m and rows["unit"].iloc[0] == "SEK_bn":
        value *= 1000
    return value


def ltm(df: pd.DataFrame, statement: str, line_item: str) -> float:
    """Last twelve months to 30 Sep 2026: FY2025 + 9M 2026 - 9M 2025."""
    fy_2025 = get_value(df, statement, line_item, "FY", "2025-12-31")
    nine_m_2026 = get_value(df, statement, line_item, "9M", "2026-09-30")
    nine_m_2025 = get_value(df, statement, line_item, "9M", "2025-09-30")
    return fy_2025 + nine_m_2026 - nine_m_2025


# --------------------------------------------------------------------------
# Building blocks per period
# --------------------------------------------------------------------------
def flow(df: pd.DataFrame, statement: str, line_item: str, period: str) -> float:
    """Income statement / cash flow line for a full year or the LTM."""
    kind, end = PERIODS[period]
    if kind == "FY":
        return get_value(df, statement, line_item, "FY", end)
    return ltm(df, statement, line_item)


def balance(df: pd.DataFrame, line_item: str, period: str) -> float:
    """Balance sheet line at the period end (LTM uses the 30 Sep 2026 balance sheet)."""
    kind, end = PERIODS[period]
    return get_value(df, "BS", line_item, "FY" if kind == "FY" else "9M", end)


def ebitda_apm(df: pd.DataFrame, period: str) -> float:
    """Company EBITDA. LTM is built from quarterly figures (see module docstring)."""
    kind, end = PERIODS[period]
    if kind == "FY":
        return get_value(df, "APM", "ebitda", "FY", end)
    q2026 = sum(get_value(df, "APM", "ebitda", q, d)
                for q, d in [("Q1", "2026-03-31"), ("Q2", "2026-06-30"), ("Q3", "2026-09-30")])
    q2025 = sum(get_value(df, "APM", "ebitda", q, d)
                for q, d in [("Q1", "2025-03-31"), ("Q2", "2025-06-30"), ("Q3", "2025-09-30")])
    return get_value(df, "APM", "ebitda", "FY", "2025-12-31") + q2026 - q2025


def financial_debt(df: pd.DataFrame, period: str) -> float:
    """Bonds + bank debt, current and non-current. Leases and buyback obligations excluded."""
    items = ["bank_debt_non_current", "bank_debt_current", "bonds_non_current", "bonds_current"]
    return sum(balance(df, i, period) for i in items)


def lease_liabilities(df: pd.DataFrame, period: str) -> float:
    """IFRS 16 lease liabilities. At Sep-26 only the total is disclosed (Q3 report p22)."""
    if PERIODS[period][0] == "LTM":
        return balance(df, "lease_liabilities_total", period)
    return (balance(df, "lease_liabilities_non_current", period)
            + balance(df, "lease_liabilities_current", period))


def cash_and_securities(df: pd.DataFrame, period: str) -> float:
    return balance(df, "cash_and_equivalents", period) + balance(df, "marketable_securities", period)


def net_debt(df: pd.DataFrame, period: str, include_leases: bool = True) -> float:
    """Financial debt (+ leases) minus cash and marketable securities."""
    debt = financial_debt(df, period)
    if include_leases:
        debt += lease_liabilities(df, period)
    return debt - cash_and_securities(df, period)


def undrawn_facilities(ctx: pd.DataFrame, dm: pd.DataFrame, period: str) -> float:
    """Undrawn committed facilities. FY2024 is not collected (NaN)."""
    if period == "FY2024":
        return NAN
    if period == "FY2025":
        row = dm[dm["item"] == "Undrawn committed credit facilities total"]
        return float(row["amount"].iloc[0])
    return get_context(ctx, "undrawn_facilities", "2026-09-30")


def safe_div(numerator: float, denominator: float) -> float:
    """Division that returns NaN instead of crashing or giving nonsense."""
    if denominator is None or math.isnan(denominator) or denominator == 0:
        return NAN
    return numerator / denominator


# --------------------------------------------------------------------------
# One snapshot = all ratios for one period
# --------------------------------------------------------------------------
def snapshot(df: pd.DataFrame, ctx: pd.DataFrame, dm: pd.DataFrame, period: str) -> dict:
    revenue = flow(df, "IS", "net_sales", period)
    ebitda = ebitda_apm(df, period)
    interest = abs(flow(df, "IS", "interest_expense", period))
    cfo = flow(df, "CF", "cfo", period)
    capex = flow(df, "CF", "capex_intangible", period) + flow(df, "CF", "capex_tangible", period)
    fcf = cfo + capex
    nd_excl = net_debt(df, period, include_leases=False)
    nd_incl = net_debt(df, period, include_leases=True)
    cash = cash_and_securities(df, period)
    undrawn = undrawn_facilities(ctx, dm, period)

    def leverage(nd: float) -> float:
        return safe_div(nd, ebitda) if ebitda > 0 else NAN

    return {
        "revenue": revenue,
        "ebitda": ebitda,
        "ebitda_margin_pct": 100 * safe_div(ebitda, revenue),
        "ebit": flow(df, "IS", "operating_income_ebit", period),
        "interest_expense": interest,
        "cfo": cfo,
        "capex": capex,
        "fcf": fcf,
        "fcf_company_def": cfo + flow(df, "CF", "cfi", period),
        "financial_debt": financial_debt(df, period),
        "lease_liabilities": lease_liabilities(df, period),
        "cash_and_securities": cash,
        "net_debt_excl_leases": nd_excl,
        "net_debt_incl_leases": nd_incl,
        "net_leverage_excl_leases": leverage(nd_excl),
        "net_leverage_incl_leases": leverage(nd_incl),
        "ebitda_interest_cover": safe_div(ebitda, interest),
        "fcf_interest_cover": safe_div(fcf, interest),
        "undrawn_facilities": undrawn,
        "liquidity": cash + undrawn,
    }


def historical_metrics() -> pd.DataFrame:
    """Table of all ratios, one column per period."""
    df, ctx, dm = load_financials(), load_context(), load_debt_maturity()
    return pd.DataFrame({p: snapshot(df, ctx, dm, p) for p in PERIODS})


# --------------------------------------------------------------------------
# Checks against the company's own numbers
# --------------------------------------------------------------------------
def check_against_company(df: pd.DataFrame) -> None:
    """Our net debt without leases should be close to the company's net cash APM.

    FY2025: the company's net cash is 26,871 (p117). The small difference to ours
    comes from bonds being shown at amortised cost in the company's table (p118).
    """
    ours = -net_debt(df, "FY2025", include_leases=False)
    theirs = get_value(df, "APM", "net_cash", "FY", "2025-12-31")
    print(f"FY2025 net cash: ours {ours:,.0f} vs company {theirs:,.0f} (gap {ours - theirs:,.0f})")


if __name__ == "__main__":
    pd.set_option("display.float_format", lambda x: f"{x:,.2f}")
    table = historical_metrics()
    print(table)
    check_against_company(load_financials())

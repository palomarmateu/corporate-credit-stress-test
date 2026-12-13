"""Stress test: Base, Mild Stress and Severe Stress for Volvo Car Group.

Starting point = the last twelve months (LTM) to 30 Sep 2026 from metrics.py.
Each scenario shows what the NEXT 12 MONTHS would look like if the LTM run-rate
is hit by four shocks:

1. Revenue contraction      (% change vs LTM revenue)
2. Margin compression       (percentage points off the EBITDA margin)
3. Higher interest rates    (bps; cost taken from the company's own +1% sensitivity)
4. Capex rigidity           (how much capex follows revenue down: 0 = fully fixed)

SCENARIO ASSUMPTIONS ARE JUDGEMENT CALLS, not reported data. They are chosen to be
plausible and are meant to be challenged and defended in the credit memo:
- Revenue fell 10.7% in FY2025 and the LTM is 12.8% below FY2025, so -10% is a
  "repeat of a normal bad year" and -25% is a deep downturn.
- EBITDA margin was 11.3% (FY2024), 10.0% (FY2025) and 8.1% (LTM): a further
  1pp / 3pp loss is a continuation / a sharp price-and-mix squeeze.
- Capex is committed years ahead (platforms, plants), so only a small share of
  a revenue fall can be cut within 12 months.

SIMPLIFICATIONS (stated so nobody is surprised):
- Taxes and working capital are held at LTM levels.
- No dividends, no new debt, no FX, no change in leases.
- Cash burn is funded from cash and undrawn facilities; net debt rises by the burn.
- Debt due in 12 months = current bonds + current bank debt on the balance sheet
  at 30 Sep 2026 (buyback obligations excluded).
"""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from metrics import (NAN, get_context, historical_metrics, load_context, load_debt_maturity,
                     load_financials, ltm, safe_div, snapshot, get_value)

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "outputs"


@dataclass(frozen=True)
class Scenario:
    name: str
    revenue_change: float      # e.g. -0.10 = revenue falls 10%
    margin_change_pp: float    # e.g. -1.0 = EBITDA margin falls 1 percentage point
    rate_shock_bps: float      # e.g. 100 = rates +1%
    capex_flex: float          # share of the revenue fall that capex follows (0 = fixed)


SCENARIOS = [
    Scenario("Base", 0.00, 0.0, 0, 0.0),
    Scenario("Mild stress", -0.10, -1.0, 100, 0.20),
    Scenario("Severe stress", -0.25, -3.0, 200, 0.10),
]


def run_scenario(base: dict, sc: Scenario, rate_cost_per_100bp: float,
                 lease_repayments: float, debt_due_12m: float,
                 policy_min_pct: float) -> dict:
    """Apply one scenario to the LTM base and return the stressed metrics."""
    revenue = base["revenue"] * (1 + sc.revenue_change)
    base_margin = base["ebitda"] / base["revenue"]
    ebitda = revenue * (base_margin + sc.margin_change_pp / 100)

    interest = base["interest_expense"] + (sc.rate_shock_bps / 100) * rate_cost_per_100bp
    capex = base["capex"] * (1 + sc.capex_flex * sc.revenue_change)   # capex is negative

    # FCF moves with EBITDA, interest and capex; taxes and working capital held flat
    fcf = (base["fcf"]
           + (ebitda - base["ebitda"])
           - (interest - base["interest_expense"])
           + (capex - base["capex"]))

    net_debt_end = base["net_debt_incl_leases"] - fcf
    leverage = safe_div(net_debt_end, ebitda) if ebitda > 0 else NAN

    # liquidity after 12 months: start + FCF - debt maturing - lease repayments
    liquidity_end = base["liquidity"] + fcf - debt_due_12m - lease_repayments
    policy_min = policy_min_pct / 100 * revenue
    burn = -(fcf - lease_repayments)     # cash burn before debt maturities
    runway_years = base["liquidity"] / burn if burn > 0 else float("inf")

    return {
        "scenario": sc.name,
        "revenue": revenue,
        "ebitda": ebitda,
        "ebitda_margin_pct": 100 * ebitda / revenue,
        "interest_expense": interest,
        "capex": capex,
        "fcf": fcf,
        "net_debt_incl_leases": net_debt_end,
        "net_leverage": leverage,
        "ebitda_interest_cover": safe_div(ebitda, interest),
        "fcf_interest_cover": safe_div(fcf, interest),
        "liquidity_end": liquidity_end,
        "liquidity_policy_min": policy_min,
        "liquidity_headroom": liquidity_end - policy_min,
        "runway_years": runway_years,
    }


def _inputs():
    """Base snapshot plus the extra sourced inputs every scenario needs."""
    df, ctx, dm = load_financials(), load_context(), load_debt_maturity()
    base = snapshot(df, ctx, dm, "LTM Sep-26")
    rate_cost = abs(get_context(ctx, "interest_rate_sensitivity_plus_1pct", "2025-12-31"))  # SEK m per +1%
    policy_min_pct = get_context(ctx, "liquidity_policy_min", "2025-12-31")                 # % of revenue
    lease_repay = -ltm(df, "CF", "repay_interest_bearing")                                   # positive outflow
    debt_due = (get_value(df, "BS", "bank_debt_current", "9M", "2026-09-30")
                + get_value(df, "BS", "bonds_current", "9M", "2026-09-30"))
    return base, rate_cost, lease_repay, debt_due, policy_min_pct


def run_all() -> pd.DataFrame:
    """Run Base, Mild and Severe from the LTM Sep-26 snapshot."""
    base, rate_cost, lease_repay, debt_due, policy_min_pct = _inputs()
    rows = [run_scenario(base, sc, rate_cost, lease_repay, debt_due, policy_min_pct)
            for sc in SCENARIOS]
    return pd.DataFrame(rows).set_index("scenario")


def capex_flex_sensitivity(flexes=(0.0, 0.1, 0.25, 0.5, 1.0)) -> pd.DataFrame:
    """Severe stress with different capex flexibility.

    Why: capex in the LTM is 21.8% below FY2025 while revenue is only 12.8% lower,
    so management has cut capex faster than revenue. The Severe liquidity result
    depends heavily on this assumption, so we show it explicitly.
    """
    base, rate_cost, lease_repay, debt_due, policy_min_pct = _inputs()
    severe = SCENARIOS[2]
    rows = []
    for flex in flexes:
        sc = Scenario(f"Severe, capex flex {flex:.0%}", severe.revenue_change,
                      severe.margin_change_pp, severe.rate_shock_bps, flex)
        rows.append(run_scenario(base, sc, rate_cost, lease_repay, debt_due, policy_min_pct))
    return pd.DataFrame(rows).set_index("scenario")[
        ["fcf", "net_leverage", "liquidity_end", "liquidity_headroom", "runway_years"]]


if __name__ == "__main__":
    pd.set_option("display.float_format", lambda x: f"{x:,.2f}")
    pd.set_option("display.width", 200)
    results = run_all()
    print(results.T)
    OUTPUT_DIR.mkdir(exist_ok=True)
    results.to_csv(OUTPUT_DIR / "stress_results.csv")
    sens = capex_flex_sensitivity()
    print("\nSevere stress, sensitivity to capex flexibility:")
    print(sens)
    sens.to_csv(OUTPUT_DIR / "capex_sensitivity.csv")
    print("\nSaved results in", OUTPUT_DIR)

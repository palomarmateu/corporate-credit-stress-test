"""Charts for the credit memo. Saves 3 PNG files in outputs/.

1. fcf_and_liquidity.png  - free cash flow (history + scenarios) and liquidity after 12 months
2. net_leverage.png       - net debt / EBITDA (history + scenarios)
3. interest_coverage.png  - EBITDA / interest and FCF / interest (history + scenarios)

Design: history in grey, the three scenarios in one blue hue from light (Base) to
dark (Severe), because they are ordered by severity. One axis per panel, direct
value labels, no dual axes.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from metrics import historical_metrics
from stress_test import OUTPUT_DIR, run_all

HIST_COLOR = "#9AA3AD"
SCENARIO_COLORS = ["#A9CBEA", "#4F8FCB", "#1F4E8C"]   # Base, Mild, Severe
INK = "#1F2933"
GRID = "#E3E7EB"
POLICY_COLOR = "#B42318"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 10,
    "axes.edgecolor": GRID,
    "axes.labelcolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "text.color": INK,
})


def style_axes(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def bar_panel(ax, labels, values, colors, title, fmt, ylabel="", label_floor=None):
    """Bar chart with a value label on every bar and a zero line.

    label_floor: optional list; a label is never drawn below this level (used to keep
    labels clear of the policy-minimum lines)."""
    bars = ax.bar(range(len(values)), values, color=colors, width=0.62)
    ax.axhline(0, color=INK, linewidth=0.8)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold", pad=12)
    ax.set_ylabel(ylabel)
    span = (max(values + [0]) - min(values + [0])) or 1
    for k, (bar, value) in enumerate(zip(bars, values)):
        offset = 0.02 * span
        top = max(value, label_floor[k]) if label_floor else value
        y = top + offset if value >= 0 else value - offset
        ax.text(bar.get_x() + bar.get_width() / 2, y, fmt(value), ha="center",
                va="bottom" if value >= 0 else "top", fontsize=9, color=INK)
    ax.margins(y=0.15)
    style_axes(ax)


def history_and_scenarios(hist, stress, row, scale=1.0):
    """Values for 3 historical periods + 3 scenarios for one metric."""
    h = [hist.loc[row, p] / scale for p in hist.columns]
    s = [stress.loc[name, row] / scale for name in stress.index]
    return h + s


def main() -> None:
    hist = historical_metrics()
    stress = run_all()
    OUTPUT_DIR.mkdir(exist_ok=True)

    labels = ["FY2024", "FY2025", "LTM\nSep-26", "Base", "Mild\nstress", "Severe\nstress"]
    colors = [HIST_COLOR] * 3 + SCENARIO_COLORS

    # ---- 1. free cash flow and liquidity -------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2), gridspec_kw={"width_ratios": [1.25, 1]})
    fcf = history_and_scenarios(hist, stress, "fcf", scale=1000)
    bar_panel(ax1, labels, fcf, colors, "Free cash flow (CFO + capex), SEK bn",
              lambda v: f"{v:,.1f}")

    liq_labels = ["Liquidity\nSep-26", "Base", "Mild\nstress", "Severe\nstress"]
    liq_values = [hist.loc["liquidity", "LTM Sep-26"] / 1000] + [stress.loc[n, "liquidity_end"] / 1000
                                                                 for n in stress.index]
    bar_panel(ax2, liq_labels, liq_values, [HIST_COLOR] + SCENARIO_COLORS,
              "Liquidity after 12 months vs policy minimum, SEK bn", lambda v: f"{v:,.1f}",
              label_floor=[0] + [stress.loc[n, "liquidity_policy_min"] / 1000 for n in stress.index])
    # policy minimum = 10% of each scenario's revenue (annual report p102)
    for i, name in enumerate(stress.index, start=1):
        m = stress.loc[name, "liquidity_policy_min"] / 1000
        ax2.hlines(m, i - 0.38, i + 0.38, colors=POLICY_COLOR, linewidth=2)
    ax2.text(3.45, stress.loc[stress.index[-1], "liquidity_policy_min"] / 1000, " policy\n minimum\n (10% of\n revenue)",
             color=POLICY_COLOR, fontsize=8, va="center")
    ax2.set_xlim(-0.6, 4.3)
    fig.suptitle("Volvo Cars: cash flow and liquidity under stress", x=0.01, ha="left",
                 fontsize=13, fontweight="bold")
    fig.text(0.01, 0.005, "Source: company reports (data/processed), own calculations. "
             "Scenarios are 12-month projections from the LTM to Sep-26.", fontsize=8, color="#52606D")
    fig.tight_layout(rect=(0, 0.03, 1, 0.94))
    fig.savefig(OUTPUT_DIR / "fcf_and_liquidity.png", dpi=160)
    plt.close(fig)

    # ---- 2. net leverage -------------------------------------------------------
    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    lev = ([hist.loc["net_leverage_incl_leases", p] for p in hist.columns]
           + [stress.loc[n, "net_leverage"] for n in stress.index])
    bar_panel(ax, labels, lev, colors,
              "Net leverage: net debt (incl. leases) / EBITDA, x", lambda v: f"{v:,.2f}x")
    ax.text(0.0, -0.22, "Negative = net cash. History uses year-end / Sep-26 balance sheets; "
            "scenarios add the 12-month cash burn to net debt.",
            transform=ax.transAxes, fontsize=8, color="#52606D")
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "net_leverage.png", dpi=160)
    plt.close(fig)

    # ---- 3. interest coverage ---------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2))
    cov = ([hist.loc["ebitda_interest_cover", p] for p in hist.columns]
           + [stress.loc[n, "ebitda_interest_cover"] for n in stress.index])
    bar_panel(ax1, labels, cov, colors, "EBITDA / interest expense, x", lambda v: f"{v:,.1f}x")
    fcov = ([hist.loc["fcf_interest_cover", p] for p in hist.columns]
            + [stress.loc[n, "fcf_interest_cover"] for n in stress.index])
    bar_panel(ax2, labels, fcov, colors, "FCF / interest expense, x", lambda v: f"{v:,.1f}x")
    fig.suptitle("Volvo Cars: interest coverage under stress", x=0.01, ha="left",
                 fontsize=13, fontweight="bold")
    fig.text(0.01, 0.005, "EBITDA covers interest comfortably in every scenario; "
             "free cash flow does not, because capex is largely fixed.",
             fontsize=8, color="#52606D")
    fig.tight_layout(rect=(0, 0.03, 1, 0.94))
    fig.savefig(OUTPUT_DIR / "interest_coverage.png", dpi=160)
    plt.close(fig)

    print("Saved charts in", OUTPUT_DIR)


if __name__ == "__main__":
    main()

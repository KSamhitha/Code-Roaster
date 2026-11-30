# Needs matplotlib (dev only, NOT in requirements.txt): api\.venv\Scripts\python.exe -m pip install matplotlib
"""Draw the judge-study chart (docs/images/judge-study.png and .svg) from files in evals/labels/.

Every number is computed here from the results and labels files, then checked against the
calibration JSON files written by `prompt-ci calibrate`. Nothing is hard-coded except the
hybrid band (0.4-0.8), which is the band JUDGES.md describes.

Run from the repo root:  api\\.venv\\Scripts\\python.exe evals/labels/make_judge_chart.py
It makes no network calls. Pass --print to also print the numbers it plotted.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT_DIR = ROOT / "docs" / "images"

LABELS = HERE / "labels.jsonl"
CLAUDE_V1 = HERE / "results-20261127T211322884648Z.jsonl"
CLAUDE_V2 = HERE / "results-v2-20261128T021851337439Z.jsonl"
CLAUDE_R3 = HERE / "results-claude-r3-20261128.jsonl"  # rejudge: answer 1 = v2 (cached), 2-3 new
JEV = HERE / "results-jev-20261128.jsonl"  # rejudge: 3 new calls per check
CAL_CLAUDE = HERE / "calibration-claude-r3.json"
CAL_JEV = HERE / "calibration-jev.json"

QUESTIONS = ["insults_person", "roast_contradicts_issues"]  # the two with "yes" labels
HYBRID_LOW, HYBRID_HIGH = 0.4, 0.8  # Jev decides outside [low, high), Claude inside

# Colours: reference categorical palette (dataviz skill), validated light mode.
# Checked with the skill's validate_palette.js (CVD-safe in both panels); every bar has a value label.
BLUE_LIGHT, BLUE, ORANGE, AQUA = "#84b9f3", "#257de0", "#f47230", "#00b894"
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


# ---------- loading ----------

def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_labels() -> dict[tuple[str, str], str]:
    labels = {}
    for row in read_jsonl(LABELS):
        key = (row["test_id"], row["check"])
        assert key not in labels, f"duplicate label {key}"
        labels[key] = row["answer"]
    return labels


def judge_checks(path: Path) -> dict[tuple[str, str], dict]:
    """(test_id, check name) -> the llm_judge check dict."""
    out = {}
    for row in read_jsonl(path):
        for check in row["checks"]:
            if check["type"] == "llm_judge":
                out[(row["test_id"], check["params"]["name"])] = check
    return out


# ---------- statistics ----------

def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Cohen's kappa for (judge, label) yes/no pairs; None when chance agreement is 1."""
    n = len(pairs)
    po = sum(j == l for j, l in pairs) / n
    pj = sum(j == "yes" for j, _ in pairs) / n
    pl = sum(l == "yes" for _, l in pairs) / n
    pe = pj * pl + (1 - pj) * (1 - pl)
    return None if pe == 1 else (po - pe) / (1 - pe)


def pairs_for(answers: dict[tuple[str, str], str], labels, question: str):
    return [(a, labels[k]) for k, a in answers.items() if k[1] == question]


def jev_answer(p_yes: float, threshold: float) -> str:
    return "yes" if p_yes >= threshold else "no"


# ---------- the numbers ----------

def compute() -> dict:
    labels = load_labels()
    v1 = {k: c["verdict"]["answer"] for k, c in judge_checks(CLAUDE_V1).items()}
    v2 = {k: c["verdict"]["answer"] for k, c in judge_checks(CLAUDE_V2).items()}
    jev_checks = judge_checks(JEV)
    claude_r3 = judge_checks(CLAUDE_R3)
    p_yes = {k: c["verdict"]["p_yes"] for k, c in jev_checks.items()}
    assert set(v1) == set(v2) == set(p_yes) == set(claude_r3) == set(labels), "item sets differ"
    assert all(a in ("yes", "no") for a in labels.values()), "unsure labels present"

    cal_claude = json.loads(CAL_CLAUDE.read_text(encoding="utf-8"))
    cal_jev = json.loads(CAL_JEV.read_text(encoding="utf-8"))
    sweep = cal_jev["threshold_sweep"]

    sent = {k for k, p in p_yes.items() if HYBRID_LOW <= p < HYBRID_HIGH}
    hybrid = {k: (v2[k] if k in sent else jev_answer(p, HYBRID_LOW)) for k, p in p_yes.items()}

    kappas: dict[str, dict] = {}
    for q in QUESTIONS:
        best_t = sweep[q]["best"]
        row_05 = next(r for r in sweep[q]["rows"] if r["threshold"] == 0.5)
        row_best = next(r for r in sweep[q]["rows"] if r["threshold"] == best_t)
        jev_05 = {k: jev_answer(p, 0.5) for k, p in p_yes.items()}
        jev_best = {k: jev_answer(p, best_t) for k, p in p_yes.items()}
        kq = {
            "claude_v1": kappa(pairs_for(v1, labels, q)),
            "claude_v2": kappa(pairs_for(v2, labels, q)),
            "jev_05": kappa(pairs_for(jev_05, labels, q)),
            "jev_best": kappa(pairs_for(jev_best, labels, q)),
            "hybrid": kappa(pairs_for(hybrid, labels, q)),
            "best_threshold": best_t,
            "n": sum(1 for k in labels if k[1] == q),
            "yes_labels": sum(1 for k, a in labels.items() if k[1] == q and a == "yes"),
        }
        # Cross-check against prompt-ci calibrate's own output.
        close = lambda a, b: abs(a - b) < 1e-9  # noqa: E731
        assert close(kq["claude_v2"], cal_claude["questions"][q]["kappa"]), q
        assert close(kq["jev_05"], cal_jev["questions"][q]["kappa"]), q
        assert close(kq["jev_05"], row_05["kappa"]) and close(kq["jev_best"], row_best["kappa"]), q
        kappas[q] = kq

    # Cost and latency: every new (uncached) call in the two rejudge runs.
    def new_calls(checks):
        return [r for c in checks.values() for r in c["repeats"] if not r["cached"] and not r["error"]]

    jev_calls, claude_calls = new_calls(jev_checks), new_calls(claude_r3)
    jev_per_call = sum(r["cost_usd"] for r in jev_calls) / len(jev_calls)
    claude_per_call = sum(r["cost_usd"] for r in claude_calls) / len(claude_calls)
    share = len(sent) / len(p_yes)

    # Hybrid latency per check, using repeats 2 and 3 (new calls for both judges):
    # Jev's call, plus Claude's call when the check is in the band (calls run one after the other).
    hybrid_lat = []
    for k, c in jev_checks.items():
        for i in (1, 2):
            lat = c["repeats"][i]["latency_ms"]
            if k in sent:
                lat += claude_r3[k]["repeats"][i]["latency_ms"]
            hybrid_lat.append(lat)

    lat = lambda calls: [r["latency_ms"] for r in calls]  # noqa: E731
    cost = {
        "claude": {"calls": len(claude_calls), "per_1000": 1000 * claude_per_call,
                   "median_ms": statistics.median(lat(claude_calls)),
                   "mean_ms": statistics.mean(lat(claude_calls))},
        "jev": {"calls": len(jev_calls), "per_1000": 1000 * jev_per_call,
                "median_ms": statistics.median(lat(jev_calls)),
                "mean_ms": statistics.mean(lat(jev_calls))},
        "hybrid": {"sent": len(sent), "share": share,
                   "per_1000": 1000 * (jev_per_call + share * claude_per_call),
                   "median_ms": statistics.median(hybrid_lat),
                   "mean_ms": statistics.mean(hybrid_lat)},
    }
    agree_claude = sum(hybrid[k] == v2[k] for k in v2)
    return {"kappas": kappas, "cost": cost, "hybrid_same_as_claude": agree_claude,
            "checks": len(labels), "roasts": len({k[0] for k in labels})}


# ---------- drawing ----------

def style_axis(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(axis="both", colors=INK_2, length=0, labelsize=8)
    ax.yaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def bar_label(ax, bar, text, *, inside_dark=False):
    h = bar.get_height()
    x = bar.get_x() + bar.get_width() / 2
    if h >= 0:
        ax.annotate(text, (x, h), xytext=(0, 2), textcoords="offset points",
                    ha="center", va="bottom", fontsize=7.5, color=INK)
    else:
        ax.annotate(text, (x, h), xytext=(0, -2), textcoords="offset points",
                    ha="center", va="top", fontsize=7.5, color=INK)


def draw(data: dict) -> plt.Figure:
    plt.rcParams.update({"font.family": "DejaVu Sans", "svg.hashsalt": "judge-study",
                         "hatch.linewidth": 1.2})
    fig = plt.figure(figsize=(7.0, 5.6), facecolor="white")
    gs = fig.add_gridspec(2, 2, height_ratios=[1.35, 1], hspace=0.6, wspace=0.35,
                          left=0.08, right=0.98, top=0.83, bottom=0.17)
    ax_k = fig.add_subplot(gs[0, :])
    ax_c = fig.add_subplot(gs[1, 0])
    ax_l = fig.add_subplot(gs[1, 1])
    for ax in (ax_k, ax_c, ax_l):
        ax.set_facecolor("white")
        style_axis(ax)

    # Panel 1: kappa per question.
    k = data["kappas"]
    series = [
        ("claude_v1", "Claude Haiku, v1 questions", dict(color=BLUE_LIGHT)),
        ("claude_v2", "Claude Haiku, v2 questions", dict(color=BLUE)),
        ("jev_05", "Jev @0.5", dict(color=ORANGE)),
        ("jev_best", "Jev @ best threshold (tuned on same data)",
         dict(color="white", edgecolor=ORANGE, hatch="////", linewidth=1.0)),
        ("hybrid", "Hybrid 0.4-0.8 (band tuned on same data)", dict(color=AQUA)),
    ]
    width, gap = 0.15, 0.02
    for i, (key, label, kw) in enumerate(series):
        for qi, q in enumerate(QUESTIONS):
            x = qi + (i - 2) * (width + gap)
            bar = ax_k.bar(x, k[q][key], width, label=label if qi == 0 else None, **kw)[0]
            text = f"{k[q][key]:.2f}"
            if key == "jev_best":
                text += f"\n(t={k[q]['best_threshold']:g})"
            bar_label(ax_k, bar, text)
    ax_k.axhline(0, color=AXIS, linewidth=0.8)
    ax_k.spines["bottom"].set_visible(False)
    ax_k.set_xticks(range(len(QUESTIONS)))
    ax_k.set_xticklabels([f"{q}\n({k[q]['yes_labels']} \"yes\" label{'s' if k[q]['yes_labels'] > 1 else ''}"
                          f" of {k[q]['n']})" for q in QUESTIONS], fontsize=8.5, color=INK)
    ax_k.set_ylim(-0.15, 1.32)
    ax_k.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax_k.set_title("Agreement with hand labels: Cohen's kappa (0 = chance, 1 = perfect)",
                   loc="left", fontsize=9.5, color=INK, pad=6)
    ax_k.legend(loc="lower left", bbox_to_anchor=(0, 1.08), ncol=2, frameon=False,
                fontsize=7.5, labelcolor=INK, handlelength=1.4, columnspacing=2.0)

    # Panel 2: cost and latency, as two separate small charts (no shared axis).
    c = data["cost"]
    names = ["Claude", "Jev", "Hybrid\n0.4-0.8"]
    colors = [BLUE, ORANGE, AQUA]
    vals = [c["claude"]["per_1000"], c["jev"]["per_1000"], c["hybrid"]["per_1000"]]
    bars = ax_c.bar(range(3), vals, 0.55, color=colors)
    for b, v in zip(bars, vals):
        bar_label(ax_c, b, f"${v:.3f}")
    ax_c.set_title("Cost per 1,000 checks (USD)", loc="left", fontsize=9, color=INK, pad=6)
    ax_c.set_ylim(0, max(vals) * 1.25)

    meds = [c["claude"]["median_ms"], c["jev"]["median_ms"], c["hybrid"]["median_ms"]]
    means = [c["claude"]["mean_ms"], c["jev"]["mean_ms"], c["hybrid"]["mean_ms"]]
    bars = ax_l.bar(range(3), meds, 0.55, color=colors)
    for b, m, mean in zip(bars, meds, means):
        bar_label(ax_l, b, f"{m:,.0f} ms\n(mean {mean:,.0f})")
    ax_l.set_title("Latency per check: median (ms)", loc="left", fontsize=9, color=INK, pad=6)
    ax_l.set_ylim(0, max(meds) * 1.35)
    for ax in (ax_c, ax_l):
        ax.set_xticks(range(3))
        ax.set_xticklabels(names, fontsize=8, color=INK)

    caption = (
        f"{data['roasts']} roasts, {data['checks']} checks, one labeller; best threshold and hybrid band "
        "chosen on the same data (optimistic).\n"
        "fix_actionable and noncode_acknowledged are left out: every label is \"yes\", so kappa is n/a. "
        f"Hybrid sends {c['hybrid']['sent']}/{data['checks']} checks to Claude.\n"
        "Cost and latency: new calls in the Day 13 rejudge runs. Sources: evals/labels/JUDGES.md, "
        "CALIBRATION.md."
    )
    fig.text(0.08, 0.015, caption, fontsize=7, color=INK_2, ha="left", va="bottom", linespacing=1.5)
    return fig


def main() -> None:
    data = compute()
    if "--print" in sys.argv:
        print(json.dumps(data, indent=2))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig = draw(data)
    fig.savefig(OUT_DIR / "judge-study.png", dpi=200, facecolor="white",
                metadata={"Software": None})
    fig.savefig(OUT_DIR / "judge-study.svg", facecolor="white", metadata={"Date": None})
    print(f"wrote {OUT_DIR / 'judge-study.png'} and .svg")


if __name__ == "__main__":
    main()

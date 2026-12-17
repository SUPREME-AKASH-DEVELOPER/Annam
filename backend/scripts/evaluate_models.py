"""Model evaluation harness.

The honest weakness of this project has been that its accuracy figures came
from one convenient synthetic series. This script replaces that with a real
evaluation:

  * six demand regimes with genuinely different statistics, including ones
    the model is expected to struggle with (intermittent, regime shift),
  * a rolling origin backtest against three baselines, scored with MASE so
    "better than seasonal naive" is a number rather than a claim,
  * prediction interval coverage, because an interval that says 80 percent
    and delivers 50 percent is worse than no interval at all,
  * discrimination of the waste risk score against simulated ground truth,
    scored with ROC AUC and precision at the operating threshold.

    python -m scripts.evaluate_models                 # synthetic regimes
    python -m scripts.evaluate_models --csv sales.csv # a real export

Everything is seeded, so two runs on the same machine agree exactly.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from app.ml.forecasting import forecast_demand, to_series  # noqa: E402
from app.ml.risk import score_batch  # noqa: E402
from app.services.taxonomy import CATEGORIES  # noqa: E402

SEED = 20261112
HORIZON = 7
TODAY = date.today()


# ---------------------------------------------------------------- regimes

def _series(rng, days: int, fn) -> List[Tuple[date, float]]:
    start = TODAY - timedelta(days=days)
    return [(start + timedelta(days=i), max(0.0, float(fn(rng, i)))) for i in range(days)]


def regimes(days: int = 220) -> Dict[str, List[Tuple[date, float]]]:
    """Six demand shapes a real shop actually produces."""
    rng = np.random.default_rng(SEED)
    start = TODAY - timedelta(days=days)

    def weekday(i: int) -> int:
        return (start + timedelta(days=i)).weekday()

    return {
        # Easy: stable with a weekly cycle.
        "stable_weekly": _series(rng, days, lambda r, i:
            40 + 9 * (weekday(i) >= 5) + r.normal(0, 3)),
        # Growing, so the model must not lag the trend.
        "trending_up": _series(rng, days, lambda r, i:
            18 + 0.09 * i + 6 * (weekday(i) >= 5) + r.normal(0, 3)),
        # Lumpy: most days quiet, occasional large orders.
        "spiky": _series(rng, days, lambda r, i:
            12 + (35 if r.random() < 0.08 else 0) + r.normal(0, 4)),
        # Intermittent: many zero days. Known hard case.
        "intermittent": _series(rng, days, lambda r, i:
            (r.poisson(2.2) if r.random() < 0.45 else 0)),
        # A step change halfway, such as a competitor opening.
        "regime_shift": _series(rng, days, lambda r, i:
            (46 if i < days // 2 else 27) + 7 * (weekday(i) >= 5) + r.normal(0, 3.5)),
        # Festival spikes on fixed days, which nothing tells the model about.
        "festival_spikes": _series(rng, days, lambda r, i:
            25 + (48 if (i % 61) in (0, 1) else 0) + r.normal(0, 3)),
    }


# -------------------------------------------------------------- baselines

def baseline_last_value(history: Sequence[float], horizon: int) -> List[float]:
    return [float(history[-1])] * horizon


def baseline_mean(history: Sequence[float], horizon: int) -> List[float]:
    return [float(np.mean(history[-28:]))] * horizon


def baseline_seasonal_naive(days: Sequence[date], history: Sequence[float],
                            horizon: int) -> List[float]:
    out = []
    for step in range(1, horizon + 1):
        index = len(history) - 7 + ((step - 1) % 7)
        out.append(float(history[index]) if 0 <= index < len(history)
                   else float(np.mean(history)))
    return out


def mase_scale(history: Sequence[float], season: int = 7) -> float:
    """Mean absolute seasonal difference: the denominator of MASE."""
    values = np.asarray(history, dtype=float)
    if values.size <= season:
        return float(np.mean(np.abs(np.diff(values)))) or 1.0
    diffs = np.abs(values[season:] - values[:-season])
    scale = float(np.mean(diffs))
    return scale if scale > 1e-9 else 1.0


# ------------------------------------------------------- forecast scoring

def evaluate_series(name: str, history: List[Tuple[date, float]],
                    folds: int = 12) -> dict:
    """Rolling origin: fit on the past, score the next seven unseen days."""
    days, values = to_series(history)
    results = {
        "regime": name, "observations": int(values.size),
        "zero_day_share": round(float(np.mean(values < 1e-9)) * 100, 1),
        "mean": round(float(values.mean()), 2),
        "cv": round(float(values.std() / (values.mean() or 1)), 3),
    }

    errors: Dict[str, List[float]] = {
        "annam": [], "seasonal_naive": [], "last_value": [], "mean_28": [],
    }
    inside_interval, interval_total = 0, 0
    backends = set()

    first_cut = max(40, len(values) - folds * HORIZON)
    for fold in range(folds):
        cut = first_cut + fold * HORIZON
        if cut + HORIZON > len(values):
            break
        train_days, train_values = days[:cut], values[:cut]
        actual = values[cut:cut + HORIZON]

        result = forecast_demand(list(zip(train_days, train_values)), horizon=HORIZON)
        backends.add(result.backend)
        predicted = np.asarray([p.predicted for p in result.points])

        scale = mase_scale(train_values)
        errors["annam"].extend(np.abs(actual - predicted) / scale)
        errors["seasonal_naive"].extend(
            np.abs(actual - np.asarray(
                baseline_seasonal_naive(train_days, train_values, HORIZON))) / scale)
        errors["last_value"].extend(
            np.abs(actual - np.asarray(baseline_last_value(train_values, HORIZON))) / scale)
        errors["mean_28"].extend(
            np.abs(actual - np.asarray(baseline_mean(train_values, HORIZON))) / scale)

        for point, truth in zip(result.points, actual):
            interval_total += 1
            if point.lower <= truth <= point.upper:
                inside_interval += 1

    for key, values_list in errors.items():
        results[f"mase_{key}"] = round(float(np.mean(values_list)), 3) if values_list else None

    if results["mase_annam"] and results["mase_seasonal_naive"]:
        results["vs_seasonal_naive_pct"] = round(
            (1 - results["mase_annam"] / results["mase_seasonal_naive"]) * 100, 1)
    results["interval_coverage_pct"] = (
        round(inside_interval / interval_total * 100, 1) if interval_total else None)
    results["backends"] = sorted(backends)
    results["folds"] = fold + 1 if interval_total else 0
    return results


# ----------------------------------------------------- risk discrimination

def evaluate_risk(trials: int = 4000) -> dict:
    """Does a high risk score actually predict waste?

    Ground truth is simulated: a batch is wasted when the demand that really
    materialises over its remaining selling days falls short of its stock.
    The forecast the scorer sees is a noisy version of the true rate, so the
    scorer never gets to peek at the answer.
    """
    rng = np.random.default_rng(SEED + 1)
    from app.ml.forecasting import ForecastPoint, ForecastResult

    categories = list(CATEGORIES)
    scores, outcomes = [], []

    for _ in range(trials):
        category = str(rng.choice(categories))
        shelf_life = CATEGORIES[category].default_shelf_life_days
        days_left = int(rng.integers(0, min(shelf_life, 30) + 1))
        true_rate = float(rng.gamma(2.0, 6.0))
        stock = float(rng.integers(1, 260))

        # The model sees a noisy estimate, not the truth.
        observed = max(0.0, true_rate * float(rng.normal(1.0, 0.22)))
        spread = max(1.0, observed * 0.35)
        points = [
            ForecastPoint(TODAY + timedelta(days=i), observed,
                          max(0.0, observed - spread), observed + spread)
            for i in range(HORIZON)
        ]
        forecast = ForecastResult(points=points, backend="ridge",
                                  mae=spread / 2.56, mape=20.0, history_days=90)

        assessment = score_batch(
            category=category, days_to_expiry=days_left, stock_on_hand=stock,
            forecast=forecast, best_before=TODAY + timedelta(days=days_left),
            unit_price=50.0,
        )

        # What really happened over the remaining selling days.
        realised = float(np.sum(rng.poisson(true_rate, size=days_left + 1)))
        wasted = (stock - realised) > max(1.0, 0.05 * stock)

        scores.append(assessment.score)
        outcomes.append(1 if wasted else 0)

    return _classification_report(np.asarray(scores), np.asarray(outcomes))


def _classification_report(scores: np.ndarray, truth: np.ndarray) -> dict:
    """ROC AUC by rank, plus precision and recall at each band threshold."""
    order = np.argsort(scores)
    ranks = np.empty_like(order, dtype=float)
    ranks[order] = np.arange(1, len(scores) + 1)

    # Average ranks for ties, otherwise AUC is biased by the many zero scores.
    unique, inverse, counts = np.unique(scores, return_inverse=True, return_counts=True)
    sums = np.zeros(len(unique))
    np.add.at(sums, inverse, ranks)
    ranks = (sums / counts)[inverse]

    positives = int(truth.sum())
    negatives = int(len(truth) - positives)
    if positives == 0 or negatives == 0:
        return {"auc": None, "note": "one class only"}

    auc = (ranks[truth == 1].sum() - positives * (positives + 1) / 2) / (positives * negatives)

    report = {
        "samples": int(len(truth)),
        "wasted_share_pct": round(positives / len(truth) * 100, 1),
        "roc_auc": round(float(auc), 3),
        "thresholds": {},
    }
    for name, threshold in (("medium", 40), ("high", 70), ("critical", 85)):
        flagged = scores >= threshold
        true_positive = int((flagged & (truth == 1)).sum())
        predicted = int(flagged.sum())
        report["thresholds"][name] = {
            "threshold": threshold,
            "flagged_pct": round(predicted / len(truth) * 100, 1),
            "precision": round(true_positive / predicted, 3) if predicted else None,
            "recall": round(true_positive / positives, 3),
        }
    return report


# ------------------------------------------------------------- real export

def load_csv(path: Path) -> Dict[str, List[Tuple[date, float]]]:
    """Any CSV with product, date and quantity columns."""
    series: Dict[str, List[Tuple[date, float]]] = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            lower = {k.strip().lower(): v for k, v in row.items() if k}
            product = (lower.get("product") or lower.get("name")
                       or lower.get("item") or "all")
            raw_date = lower.get("date") or lower.get("record_date")
            raw_qty = lower.get("quantity") or lower.get("quantity_sold") or lower.get("qty")
            if not raw_date or raw_qty is None:
                continue
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
                try:
                    parsed = date(*map(int, __import__("datetime")
                                       .datetime.strptime(raw_date.strip(), fmt)
                                       .date().timetuple()[:3]))
                    break
                except ValueError:
                    parsed = None
            if parsed is None:
                continue
            try:
                quantity = float(str(raw_qty).replace(",", ""))
            except ValueError:
                continue
            series.setdefault(product, []).append((parsed, quantity))
    return {k: sorted(v) for k, v in series.items() if len(v) >= 60}


# ------------------------------------------------------------------- main

def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the Annam models.")
    parser.add_argument("--csv", type=Path,
                        help="A real sales export to evaluate instead of the regimes.")
    parser.add_argument("--json", type=Path, help="Write the full report here.")
    parser.add_argument("--folds", type=int, default=12)
    args = parser.parse_args()

    if args.csv:
        series = load_csv(args.csv)
        if not series:
            raise SystemExit("No usable series found. Need 60+ rows per product.")
        print(f"Evaluating {len(series)} product series from {args.csv.name}\n")
    else:
        series = regimes()
        print("Evaluating six synthetic demand regimes\n")

    rows = [evaluate_series(name, history, folds=args.folds)
            for name, history in series.items()]

    header = (f"{'regime':18s} {'n':>5s} {'zero%':>6s} {'cv':>6s} "
              f"{'MASE':>6s} {'snaive':>7s} {'better':>8s} {'cover80':>8s}  backend")
    print(header)
    print("-" * len(header))
    for row in rows:
        better = row.get("vs_seasonal_naive_pct")
        print(f"{row['regime']:18s} {row['observations']:5d} "
              f"{row['zero_day_share']:5.1f}% {row['cv']:6.3f} "
              f"{row['mase_annam']:6.3f} {row['mase_seasonal_naive']:7.3f} "
              f"{(f'{better:+.1f}%' if better is not None else '-'):>8s} "
              f"{row['interval_coverage_pct']:7.1f}%  {','.join(row['backends'])}")

    beats = [r for r in rows if (r.get("vs_seasonal_naive_pct") or 0) > 0]
    mean_mase = statistics.mean(r["mase_annam"] for r in rows)
    mean_cover = statistics.mean(r["interval_coverage_pct"] for r in rows)
    print(f"\n  mean MASE {mean_mase:.3f} (below 1.0 beats seasonal naive)")
    print(f"  beats seasonal naive on {len(beats)} of {len(rows)} regimes")
    print(f"  mean 80 percent interval coverage {mean_cover:.1f} percent")

    print("\nWaste risk score against simulated ground truth")
    print("-" * 48)
    risk = evaluate_risk()
    print(f"  samples {risk['samples']}, actually wasted {risk['wasted_share_pct']}%")
    print(f"  ROC AUC {risk['roc_auc']}  (0.5 is a coin toss, 1.0 is perfect)")
    for name, row in risk["thresholds"].items():
        print(f"  {name:9s} >= {row['threshold']:3d}: flags {row['flagged_pct']:5.1f}% "
              f"of batches, precision {row['precision']}, recall {row['recall']}")

    if args.json:
        args.json.write_text(json.dumps(
            {"forecast": rows, "risk": risk}, indent=2, default=str))
        print(f"\nFull report written to {args.json}")


if __name__ == "__main__":
    main()

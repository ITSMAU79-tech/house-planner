"""Train and evaluate the Random Forest cost model (Phase 5).

Run it ONLY on real, completed-project records that you have collected:

    python train_model.py --data datasets/real_projects.csv --confirm-real-data

The CSV format is shown in datasets/real_projects_TEMPLATE.csv (header only).
The script refuses to run if:
  * you did not pass --confirm-real-data (you must state the data is real),
  * required columns are missing or values are out of range,
  * there are fewer than MIN_ROWS records (too few for a meaningful model).

What it does
  1. Loads and validates the CSV.
  2. Splits it 80% train / 20% hold-out (fixed random seed).
  3. Trains a Random Forest on the 80%.
  4. Reports MAE, RMSE, R2 and MAPE on the 20% it never saw, plus a plain
     "median cost per sq ft" baseline so you can see if the forest adds value.
  5. Reports 5-fold cross-validated MAE on all the data.
  6. Saves the model and metrics to models/.

Material cost and labour cost are deliberately NOT model inputs: they are
parts of the total cost we are predicting, so using them would leak the
answer ("data leakage") and give a falsely good score.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

MIN_ROWS = 100
RANDOM_STATE = 42

NUMERIC = ["built_up_area_sqft", "floors", "rooms", "baths", "completion_year"]
CATEGORICAL = ["quality", "construction_type", "pin_region"]
TARGET = "total_cost_inr"
REQUIRED_COLUMNS = NUMERIC + ["quality", "construction_type", "pin_code", TARGET]

QUALITIES = {"economy", "standard", "premium"}
CONSTRUCTION_TYPES = {"framed_rcc", "load_bearing"}


class TrainingError(Exception):
    """Raised for any reason the model should not be trained."""


def load_records(path: Path):
    import pandas as pd

    if not Path(path).is_file():
        raise TrainingError(f"Data file not found: {path}")
    df = pd.read_csv(path, dtype={"pin_code": str})

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise TrainingError(f"Missing required column(s): {', '.join(missing)}")
    df = df[REQUIRED_COLUMNS].copy()

    before = len(df)
    df = df.dropna()
    for col in NUMERIC + [TARGET]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna()
    df = df[
        (df["built_up_area_sqft"].between(200, 50000))
        & (df["floors"].between(1, 10))
        & (df["rooms"].between(1, 100))
        & (df["baths"].between(0, 50))
        & (df["completion_year"].between(2000, 2100))
        & (df[TARGET] > 0)
        & (df["quality"].isin(QUALITIES))
        & (df["construction_type"].isin(CONSTRUCTION_TYPES))
        & (df["pin_code"].str.fullmatch(r"[1-9][0-9]{5}"))
    ].drop_duplicates()
    dropped = before - len(df)

    df["pin_region"] = df["pin_code"].str[:2]
    return df.reset_index(drop=True), dropped


def build_pipeline():
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder

    prep = ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL)],
        remainder="passthrough",
    )
    model = RandomForestRegressor(
        n_estimators=300,
        min_samples_leaf=2,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    return Pipeline([("prep", prep), ("model", model)])


def _scores(y_true, y_pred) -> dict:
    import numpy as np

    err = np.asarray(y_pred) - np.asarray(y_true)
    ss_res = float(np.sum(err**2))
    ss_tot = float(np.sum((np.asarray(y_true) - np.mean(y_true)) ** 2))
    return {
        "mae_inr": float(np.mean(np.abs(err))),
        "rmse_inr": float(np.sqrt(np.mean(err**2))),
        "r2": 1 - ss_res / ss_tot if ss_tot > 0 else float("nan"),
        "mape_pct": float(np.mean(np.abs(err) / np.asarray(y_true)) * 100),
    }


def train(data_path, output_dir, *, confirm_real_data: bool, min_rows: int = MIN_ROWS) -> dict:
    import joblib
    import numpy as np
    import sklearn
    from sklearn.model_selection import KFold, cross_val_score, train_test_split

    if not confirm_real_data:
        raise TrainingError(
            "Refusing to train: pass --confirm-real-data to state that the CSV holds real, "
            "completed-project records. Never train on invented data and report its accuracy."
        )

    df, dropped = load_records(Path(data_path))
    if len(df) < min_rows:
        raise TrainingError(
            f"Only {len(df)} usable record(s) ({dropped} dropped as invalid or duplicate). "
            f"At least {min_rows} are required for a meaningful model."
        )

    features = NUMERIC + CATEGORICAL
    X, y = df[features], df[TARGET]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=RANDOM_STATE)

    pipeline = build_pipeline().fit(X_train, y_train)
    holdout = _scores(y_test, pipeline.predict(X_test))

    # Baseline: median cost per sq ft from the training rows x test area.
    median_rate = float(np.median(y_train / X_train["built_up_area_sqft"]))
    baseline = _scores(y_test, X_test["built_up_area_sqft"] * median_rate)

    folds = KFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    cv_mae = -cross_val_score(build_pipeline(), X, y, cv=folds, scoring="neg_mean_absolute_error")

    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_file": Path(data_path).name,
        "n_rows": int(len(df)),
        "rows_dropped_invalid_or_duplicate": int(dropped),
        "n_train": int(len(X_train)),
        "n_holdout": int(len(X_test)),
        "features": features,
        "target": TARGET,
        "holdout": holdout,
        "baseline_median_rate_holdout": baseline,
        "cross_validation_5fold_mae_inr": {"mean": float(cv_mae.mean()), "std": float(cv_mae.std())},
        "sklearn_version": sklearn.__version__,
        "python_version": platform.python_version(),
        "note": "Metrics are on records supplied by the user. Quality of the result depends entirely on that data.",
    }

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, output_dir / "cost_model.joblib")
    (output_dir / "cost_model_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def _print_report(m: dict) -> None:
    h, b, cv = m["holdout"], m["baseline_median_rate_holdout"], m["cross_validation_5fold_mae_inr"]
    print(f"\nTrained on {m['n_train']} records, tested on {m['n_holdout']} unseen records "
          f"({m['rows_dropped_invalid_or_duplicate']} rows dropped as invalid/duplicate).\n")
    print(f"{'Metric':<24}{'Random Forest':>16}{'Median-rate baseline':>24}")
    print(f"{'MAE (INR)':<24}{h['mae_inr']:>16,.0f}{b['mae_inr']:>24,.0f}")
    print(f"{'RMSE (INR)':<24}{h['rmse_inr']:>16,.0f}{b['rmse_inr']:>24,.0f}")
    print(f"{'R2':<24}{h['r2']:>16.3f}{b['r2']:>24.3f}")
    print(f"{'MAPE (%)':<24}{h['mape_pct']:>16.1f}{b['mape_pct']:>24.1f}")
    print(f"\n5-fold cross-validated MAE: INR {cv['mean']:,.0f} (+/- {cv['std']:,.0f})")
    if h["mae_inr"] >= b["mae_inr"]:
        print("\nWARNING: the forest is NOT better than the simple baseline. Collect more/better data.")
    print("\nSaved: models/cost_model.joblib and models/cost_model_metrics.json")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Train the Random Forest cost model on real project records.")
    parser.add_argument("--data", required=True, help="CSV of real completed projects")
    parser.add_argument("--output-dir", default=str(Path(__file__).parent / "models"))
    parser.add_argument("--confirm-real-data", action="store_true",
                        help="I confirm the CSV contains real, completed-project records")
    args = parser.parse_args(argv)
    try:
        metrics = train(args.data, args.output_dir, confirm_real_data=args.confirm_real_data)
    except TrainingError as exc:
        print(f"Cannot train: {exc}", file=sys.stderr)
        return 1
    _print_report(metrics)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

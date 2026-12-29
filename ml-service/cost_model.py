"""Construction cost prediction (Phase 5).

Two methods, chosen automatically:

1. "random_forest": used ONLY if models/cost_model.joblib and
   models/cost_model_metrics.json exist. They are created by train_model.py
   from real project records that YOU supply. The metrics (MAE etc.) are
   returned with every prediction so the user can see how good the model is.

2. "rate_based_demo": the fallback. Material cost comes from
   material_estimator.py (itemised), plus a demo allowance for unlisted items,
   plus labour as a demo ratio of material cost. All the constants below are
   DEMO values, not measured data. This is NOT machine learning.

Only the standard library is needed for method 2. Method 1 needs pandas,
numpy, scikit-learn and joblib, which are imported lazily.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from material_estimator import (
    MaterialEstimate,
    PlanFeatures,
    estimate_materials,
)

MODEL_DIR = Path(__file__).parent / "models"
MODEL_FILE = "cost_model.joblib"
METRICS_FILE = "cost_model_metrics.json"

# ---- DEMO constants for the rate-based fallback (not measured data) --------
# Allowance for items the material estimator does not itemise: foundation
# excavation, waterproofing, roof finishing, sanitaryware, fittings, transport.
UNLISTED_ALLOWANCE = 0.15
# Labour cost as a fraction of (itemised + unlisted) material cost.
LABOUR_RATIO = {"economy": 0.60, "standard": 0.65, "premium": 0.70}
# +/- band around the rate-based total. It is a rough planning band, NOT a
# statistical confidence interval.
DEMO_RANGE_PCT = 0.20


@dataclass
class CostPrediction:
    method: str  # "random_forest" or "rate_based_demo"
    material_cost_inr: int
    labour_cost_inr: int
    total_cost_inr: int
    cost_per_sqft_inr: int
    range_low_inr: int
    range_high_inr: int
    range_basis: str
    built_up_area_sqft: float
    is_demo: bool
    model_metrics: dict | None = None
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _rate_based(features: PlanFeatures, materials: MaterialEstimate) -> CostPrediction:
    listed = materials.total_material_cost_inr
    material_total = round(listed * (1 + UNLISTED_ALLOWANCE))
    labour = round(material_total * LABOUR_RATIO[features.quality])
    total = material_total + labour
    sqft = features.built_up_area_sqft
    return CostPrediction(
        method="rate_based_demo",
        material_cost_inr=material_total,
        labour_cost_inr=labour,
        total_cost_inr=total,
        cost_per_sqft_inr=round(total / sqft),
        range_low_inr=round(total * (1 - DEMO_RANGE_PCT)),
        range_high_inr=round(total * (1 + DEMO_RANGE_PCT)),
        range_basis=f"+/-{int(DEMO_RANGE_PCT * 100)}% planning band (not a statistical interval)",
        built_up_area_sqft=round(sqft, 1),
        is_demo=True,
        assumptions=[
            "NOT machine learning: this is a rate-based calculation using DEMO constants.",
            f"Material cost = itemised materials + {int(UNLISTED_ALLOWANCE * 100)}% allowance for unlisted items.",
            f"Labour = {int(LABOUR_RATIO[features.quality] * 100)}% of material cost ({features.quality}).",
            "No trained model was found. Train one with train_model.py on real project records.",
        ],
        warnings=list(materials.warnings),
    )


def _trained_model_available() -> bool:
    return (MODEL_DIR / MODEL_FILE).is_file() and (MODEL_DIR / METRICS_FILE).is_file()


def _random_forest(features: PlanFeatures, materials: MaterialEstimate, model_dir: Path) -> CostPrediction:
    import joblib
    import numpy as np
    import pandas as pd
    import sklearn

    metrics = json.loads((model_dir / METRICS_FILE).read_text(encoding="utf-8"))
    warnings = list(materials.warnings)
    if metrics.get("sklearn_version") != sklearn.__version__:
        warnings.append(
            f"Model was trained with scikit-learn {metrics.get('sklearn_version')} but "
            f"{sklearn.__version__} is installed. Retrain with train_model.py."
        )

    # Only load model files that train_model.py created on this machine.
    pipeline = joblib.load(model_dir / MODEL_FILE)
    row = pd.DataFrame(
        [
            {
                "built_up_area_sqft": features.built_up_area_sqft,
                "floors": features.floors,
                "rooms": features.rooms,
                "baths": features.baths,
                "completion_year": date.today().year,
                "quality": features.quality,
                "construction_type": features.construction_type,
                "pin_region": features.pin_code[:2],
            }
        ]
    )
    total = float(pipeline.predict(row)[0])
    prepared = pipeline.named_steps["prep"].transform(row)
    tree_predictions = np.array([tree.predict(prepared)[0] for tree in pipeline.named_steps["model"].estimators_])
    low, high = (float(v) for v in np.percentile(tree_predictions, [10, 90]))

    # The forest predicts only the total. Split it using the proportions of
    # the itemised rate-based estimate.
    base = _rate_based(features, materials)
    material_share = base.material_cost_inr / base.total_cost_inr
    material = round(total * material_share)
    sqft = features.built_up_area_sqft
    return CostPrediction(
        method="random_forest",
        material_cost_inr=material,
        labour_cost_inr=round(total) - material,
        total_cost_inr=round(total),
        cost_per_sqft_inr=round(total / sqft),
        range_low_inr=round(low),
        range_high_inr=round(high),
        range_basis="10th-90th percentile of the individual trees' predictions (model disagreement, not a guaranteed interval)",
        built_up_area_sqft=round(sqft, 1),
        is_demo=False,
        model_metrics=metrics,
        assumptions=[
            f"Random Forest trained on {metrics.get('n_rows')} user-supplied records.",
            f"Hold-out MAE: INR {metrics.get('holdout', {}).get('mae_inr'):,.0f}.",
            "The material/labour split uses the rate-based proportions, because the forest predicts only the total.",
        ],
        warnings=warnings,
    )


def predict_cost(
    features: PlanFeatures,
    materials: MaterialEstimate | None = None,
    *,
    use_trained_model: bool = True,
    model_dir: Path = MODEL_DIR,
) -> CostPrediction:
    """Predict cost. Uses the trained Random Forest if one exists, else the demo rates."""
    materials = materials or estimate_materials(features)
    if use_trained_model and (model_dir / MODEL_FILE).is_file() and (model_dir / METRICS_FILE).is_file():
        return _random_forest(features, materials, model_dir)
    return _rate_based(features, materials)

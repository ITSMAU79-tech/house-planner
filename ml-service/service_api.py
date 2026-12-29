"""Plain-Python request handlers for the ML service.

Each handler takes a dict (decoded JSON) and returns a dict (JSON-ready).
They have no web-framework dependency, so they can be tested on their own.
api_server.py is a thin FastAPI layer on top of these.
"""
from __future__ import annotations

from dataclasses import asdict

import contractor_matcher
import cost_model
import material_estimator

DEMO_NOTICE = (
    "DEMO: prices, rates and contractors are placeholder data, not real quotes. "
    "Use for planning practice only."
)


# Which trade each material category belongs to. Anything not listed here is
# counted as "other" so it still appears in the full-construction total.
CATEGORY_TO_SERVICE = {
    "Cement": "civil_work",
    "Steel": "civil_work",
    "Bricks / blocks": "civil_work",
    "Sand": "civil_work",
    "Aggregates": "civil_work",
    "Tiles (floor)": "flooring_tiling",
    "Tiles (bath/kitchen wall)": "flooring_tiling",
    "Paint (interior)": "painting",
    "Paint (exterior)": "painting",
    "Primer and putty": "painting",
    "Doors": "interior_finishing",
    "Windows": "interior_finishing",
    "Electrical materials": "electrical",
    "Plumbing materials": "plumbing",
}

TRADE_SERVICES = (
    "civil_work",
    "interior_finishing",
    "electrical",
    "plumbing",
    "painting",
    "flooring_tiling",
)


class RequestError(ValueError):
    """The request was invalid. The message is safe to show to the user."""


def _wrap_errors(fn):
    def inner(data):
        try:
            return fn(data)
        except (material_estimator.ValidationError, contractor_matcher.ValidationError) as exc:
            raise RequestError(str(exc)) from exc

    inner.__name__ = fn.__name__
    return inner


def _service_of(category: str) -> str:
    return CATEGORY_TO_SERVICE.get(category, "other")


@_wrap_errors
def handle_materials(data: dict) -> dict:
    estimate = material_estimator.estimate_from_dict(data)
    result = asdict(estimate)
    for line in result["lines"]:
        line["service"] = _service_of(line["category"])
    return {"notice": DEMO_NOTICE, "result": result}


def _by_service(features, materials, prediction) -> dict:
    """Split the demo cost by trade. Uses the same demo labour ratio as cost_model."""
    ratio = cost_model.LABOUR_RATIO[features.quality]
    material = {s: 0 for s in TRADE_SERVICES}
    material["other"] = 0
    for line in materials.lines:
        material[_service_of(line.category)] += line.line_total_inr
    out = {}
    for service in TRADE_SERVICES:
        m = round(material[service])
        lab = round(m * ratio)
        out[service] = {"material_inr": m, "labour_inr": lab, "total_inr": m + lab}
    # Full construction is the headline prediction itself, so the two always agree.
    out["full_construction"] = {
        "material_inr": prediction.material_cost_inr,
        "labour_inr": prediction.labour_cost_inr,
        "total_inr": prediction.total_cost_inr,
    }
    trades_total = sum(out[s]["total_inr"] for s in TRADE_SERVICES)
    out["unlisted_allowance"] = {"total_inr": max(0, prediction.total_cost_inr - trades_total)}
    return out


@_wrap_errors
def handle_cost(data: dict) -> dict:
    features = material_estimator.parse_features(data)
    materials = material_estimator.estimate_materials(features)
    prediction = cost_model.predict_cost(features, materials)
    return {
        "notice": DEMO_NOTICE,
        "result": asdict(prediction),
        "materials_total_inr": materials.total_material_cost_inr,
        "by_service": _by_service(features, materials, prediction),
        "by_service_note": (
            "Each trade is its own material cost plus labour at the same demo ratio. "
            "Full construction also includes an allowance for items not listed per trade "
            "(foundation work, waterproofing, roof, sanitaryware, transport)."
        ),
    }


@_wrap_errors
def handle_contractors(data: dict) -> dict:
    if not isinstance(data, dict):
        raise RequestError("Request body must be a JSON object")
    budget = data.get("budget_inr_per_sqft")
    limit = data.get("limit", 5)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise RequestError("limit must be a whole number from 1 to 20")
    result = contractor_matcher.match_contractors(
        data.get("pin_code"),
        data.get("service"),
        budget_inr_per_sqft=budget,
        limit=limit,
        include_unavailable=bool(data.get("include_unavailable", False)),
    )
    return {"result": asdict(result)}


def handle_health(_data=None) -> dict:
    return {"status": "ok", "services": list(contractor_matcher.SERVICES)}


@_wrap_errors
def handle_add_contractor(data: dict) -> dict:
    return {"result": contractor_matcher.add_contractor(data)}


@_wrap_errors
def handle_list_contractors(_data=None) -> dict:
    return {"result": contractor_matcher.list_user_contractors()}


@_wrap_errors
def handle_remove_contractor(data: dict) -> dict:
    if not isinstance(data, dict):
        raise RequestError("Request body must be a JSON object")
    contractor_matcher.remove_user_contractor(data.get("contractor_id"))
    return {"result": {"removed": data.get("contractor_id")}}

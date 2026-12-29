"""Contractor matching (Phase 6).

Ranks contractors for a PIN code and a required service.

DATA RULES (important)
  * Real contractor details must come from records YOU supply, in
    datasets/contractors.csv (same columns as contractors_TEMPLATE.csv).
  * If that file does not exist, datasets/demo_contractors.csv is used. Its
    records are INVENTED for testing: fake names, fake contact placeholders,
    no ratings, no prices. Results from it are flagged ``is_demo=True``.
  * A rating is only shown as verified, and only used in the score, if the
    record says rating_verified=TRUE and has at least MIN_RATING_COUNT
    reviews. Missing ratings, prices or contacts are reported as missing and
    are never filled in.

Only the standard library is used.
"""

from __future__ import annotations

import csv
import math
import re
from datetime import date
from dataclasses import dataclass, field
from pathlib import Path

DATASET_DIR = Path(__file__).parent / "datasets"
REAL_FILE = "contractors.csv"
DEMO_FILE = "demo_contractors.csv"

SERVICES = (
    "full_construction",
    "civil_work",
    "interior_finishing",
    "electrical",
    "plumbing",
    "painting",
    "flooring_tiling",
    "furniture_carpentry",
)
AVAILABILITY = ("available", "limited", "unavailable", "unknown")
MIN_RATING_COUNT = 5

# Score weights (sum to 1). If a contractor has no verified rating, the rating
# weight is shared out proportionally so they are not punished for missing data.
WEIGHTS = {"location": 0.40, "experience": 0.25, "availability": 0.15, "rating": 0.20}
AVAILABILITY_SCORE = {"available": 1.0, "limited": 0.5, "unknown": 0.25, "unavailable": 0.0}
EXPERIENCE_CAP_YEARS = 20

NOT_AVAILABLE = "not available"
DEMO_NOTICE = (
    "DEMO DATA: these contractors are invented for testing. Names, contacts and "
    "availability are not real. Supply your own datasets/contractors.csv for real results."
)


class ValidationError(ValueError):
    """Raised when the request is invalid."""


@dataclass
class Contractor:
    contractor_id: str
    name: str
    services: list[str]
    base_pin: str
    service_pin_prefixes: list[str]
    experience_years: float
    availability: str
    rating: float | None
    rating_verified: bool
    rating_count: int
    price_min_inr_per_sqft: float | None
    price_max_inr_per_sqft: float | None
    phone: str
    email: str
    source: str
    is_demo: bool
    last_verified_date: str


@dataclass
class Match:
    contractor_id: str
    name: str
    match_score: float  # 0-100
    reasons: list[str]
    services: list[str]
    availability: str
    experience_years: float
    verified_rating: str  # e.g. "4.5 (23 reviews)" or "not available"
    quoted_price_range: str
    phone: str
    email: str
    source: str
    last_verified_date: str
    is_demo: bool


@dataclass
class MatchResult:
    matches: list[Match]
    data_file: str
    is_demo: bool
    notice: str | None
    skipped_records: int = 0
    warnings: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ loading

def _to_bool(value: str) -> bool:
    return str(value).strip().upper() == "TRUE"


def _opt_float(value: str) -> float | None:
    value = (value or "").strip()
    if not value:
        return None
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("not finite")
    return number


def _parse_row(row: dict) -> Contractor:
    services = [s.strip() for s in row["services"].split(";") if s.strip()]
    if not services or any(s not in SERVICES for s in services):
        raise ValueError("bad services")
    base_pin = row["base_pin"].strip()
    if not (len(base_pin) == 6 and base_pin.isdigit() and base_pin[0] != "0"):
        raise ValueError("bad base_pin")
    prefixes = [p.strip() for p in row["service_pin_prefixes"].split(";") if p.strip()]
    if any(not (len(p) == 3 and p.isdigit()) for p in prefixes):
        raise ValueError("bad service_pin_prefixes")
    availability = row["availability"].strip() or "unknown"
    if availability not in AVAILABILITY:
        raise ValueError("bad availability")
    experience = float(row["experience_years"])
    if not (0 <= experience <= 80):
        raise ValueError("bad experience")
    rating = _opt_float(row["rating"])
    if rating is not None and not (1 <= rating <= 5):
        raise ValueError("bad rating")
    pmin, pmax = _opt_float(row["price_min_inr_per_sqft"]), _opt_float(row["price_max_inr_per_sqft"])
    if (pmin is None) != (pmax is None) or (pmin is not None and not (0 < pmin <= pmax)):
        raise ValueError("bad price range")
    name = row["name"].strip()
    if not name or not row["contractor_id"].strip():
        raise ValueError("missing id or name")
    return Contractor(
        contractor_id=row["contractor_id"].strip(),
        name=name,
        services=services,
        base_pin=base_pin,
        service_pin_prefixes=prefixes,
        experience_years=experience,
        availability=availability,
        rating=rating,
        rating_verified=_to_bool(row["rating_verified"]),
        rating_count=int(row["rating_count"] or 0),
        price_min_inr_per_sqft=pmin,
        price_max_inr_per_sqft=pmax,
        phone=row["phone"].strip(),
        email=row["email"].strip(),
        source=row["source"].strip(),
        is_demo=_to_bool(row["is_demo"]),
        last_verified_date=row["last_verified_date"].strip(),
    )


def load_contractors(dataset_dir: Path = DATASET_DIR) -> tuple[list[Contractor], str, int]:
    """Return (contractors, file name used, number of invalid rows skipped)."""
    real = Path(dataset_dir) / REAL_FILE
    path = real if real.is_file() else Path(dataset_dir) / DEMO_FILE
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Contractor file not found: {path}") from exc

    contractors, skipped = [], 0
    for row in rows:
        try:
            contractors.append(_parse_row(row))
        except (KeyError, ValueError, TypeError, AttributeError):
            skipped += 1
    return contractors, path.name, skipped


# ----------------------------------------------------------------- matching

def _location_score(c: Contractor, pin: str) -> tuple[float, str] | None:
    prefix3, prefix2 = pin[:3], pin[:2]
    if c.base_pin[:3] == prefix3:
        return 1.0, "based in your PIN area"
    if prefix3 in c.service_pin_prefixes:
        return 0.8, "serves your PIN area"
    if c.base_pin[:2] == prefix2 or any(p[:2] == prefix2 for p in c.service_pin_prefixes):
        return 0.4, "same region, may need to travel"
    return None


def _has_verified_rating(c: Contractor) -> bool:
    return c.rating is not None and c.rating_verified and c.rating_count >= MIN_RATING_COUNT


def match_contractors(
    pin_code: str,
    service: str,
    *,
    budget_inr_per_sqft: float | None = None,
    limit: int = 5,
    include_unavailable: bool = False,
    dataset_dir: Path = DATASET_DIR,
) -> MatchResult:
    if not isinstance(pin_code, str) or not (len(pin_code) == 6 and pin_code.isdigit() and pin_code[0] != "0"):
        raise ValidationError("pin_code must be a 6-digit Indian PIN code, e.g. '400001'")
    if service not in SERVICES:
        raise ValidationError(f"service must be one of {', '.join(SERVICES)}")
    if budget_inr_per_sqft is not None and (
        isinstance(budget_inr_per_sqft, bool)
        or not isinstance(budget_inr_per_sqft, (int, float))
        or not math.isfinite(budget_inr_per_sqft)
        or budget_inr_per_sqft <= 0
    ):
        raise ValidationError("budget_inr_per_sqft must be a positive number")
    if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 50):
        raise ValidationError("limit must be a whole number between 1 and 50")

    contractors, file_used, skipped = load_contractors(dataset_dir)
    ranked: list[tuple[float, str, Match]] = []

    for c in contractors:
        if service not in c.services:
            continue
        if c.availability == "unavailable" and not include_unavailable:
            continue
        location = _location_score(c, pin_code)
        if location is None:
            continue
        loc_score, loc_reason = location

        parts = {
            "location": loc_score,
            "experience": min(c.experience_years, EXPERIENCE_CAP_YEARS) / EXPERIENCE_CAP_YEARS,
            "availability": AVAILABILITY_SCORE[c.availability],
        }
        reasons = [loc_reason, f"{c.experience_years:g} years of experience", f"availability: {c.availability}"]
        if _has_verified_rating(c):
            parts["rating"] = (c.rating - 1) / 4
            rating_text = f"{c.rating:g} ({c.rating_count} reviews)"
            reasons.append(f"verified rating {rating_text}")
        else:
            rating_text = NOT_AVAILABLE
            if c.rating is not None:
                rating_text = f"{c.rating:g} (UNVERIFIED, not used in ranking)"

        weight_total = sum(WEIGHTS[k] for k in parts)
        score = sum(WEIGHTS[k] * v for k, v in parts.items()) / weight_total * 100

        if c.price_min_inr_per_sqft is not None:
            price_text = f"INR {c.price_min_inr_per_sqft:,.0f}-{c.price_max_inr_per_sqft:,.0f} per sq ft"
            if budget_inr_per_sqft is not None:
                if c.price_min_inr_per_sqft <= budget_inr_per_sqft:
                    reasons.append("quoted price range starts within your budget")
                else:
                    score *= 0.85
                    reasons.append("quoted price range is above your budget")
        else:
            price_text = NOT_AVAILABLE

        ranked.append((
            score,
            c.contractor_id,
            Match(
                contractor_id=c.contractor_id,
                name=c.name,
                match_score=round(score, 1),
                reasons=reasons,
                services=c.services,
                availability=c.availability,
                experience_years=c.experience_years,
                verified_rating=rating_text,
                quoted_price_range=price_text,
                phone=c.phone or NOT_AVAILABLE,
                email=c.email or NOT_AVAILABLE,
                source=c.source or NOT_AVAILABLE,
                last_verified_date=c.last_verified_date or NOT_AVAILABLE,
                is_demo=c.is_demo,
            ),
        ))

    ranked.sort(key=lambda item: (-item[0], item[1]))
    matches = [m for _, _, m in ranked[:limit]]
    any_demo = any(m.is_demo for m in matches) or (file_used == DEMO_FILE)
    warnings = []
    if skipped:
        warnings.append(f"{skipped} invalid record(s) in {file_used} were skipped.")
    if not matches:
        warnings.append("No contractors matched this PIN code and service.")
    return MatchResult(
        matches=matches,
        data_file=file_used,
        is_demo=any_demo,
        notice=DEMO_NOTICE if any_demo else None,
        skipped_records=skipped,
        warnings=warnings,
    )


# --------------------------------------------------- contractors you add

FIELDNAMES = [
    "contractor_id", "name", "services", "base_pin", "service_pin_prefixes",
    "experience_years", "availability", "rating", "rating_verified", "rating_count",
    "price_min_inr_per_sqft", "price_max_inr_per_sqft", "phone", "email", "source",
    "is_demo", "last_verified_date",
]
USER_ID_PREFIX = "USR-"
_PHONE_RE = re.compile(r"^[0-9+()\-\s]{6,20}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _clean_text(value, field: str, max_len: int, required: bool = False) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", " ", str(value or "")).strip()
    if required and not text:
        raise ValidationError(f"{field} is required")
    if len(text) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters")
    if text[:1] in ("=", "@", "+", "-") and field in ("name", "source"):
        raise ValidationError(f"{field} must not start with {text[:1]!r}")
    return text


def _read_user_rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _write_rows(path: Path, rows: list[dict]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def add_contractor(data: dict, dataset_dir: Path = DATASET_DIR) -> dict:
    """Add a contractor the user personally knows. Needs the person's consent flag.

    Saves to datasets/contractors.csv. Once that file exists the matcher uses it
    instead of the invented demo file.
    """
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object")
    if data.get("agreed_to_be_listed") is not True:
        raise ValidationError("Only add people who agreed to be listed. Tick the confirmation box.")
    name = _clean_text(data.get("name"), "name", 80, required=True)
    if len(name) < 2:
        raise ValidationError("name is too short")
    services = data.get("services")
    if not isinstance(services, list) or not services or any(s not in SERVICES for s in services):
        raise ValidationError("Choose at least one valid service")
    services = list(dict.fromkeys(services))
    base_pin = str(data.get("base_pin") or "").strip()
    if not (len(base_pin) == 6 and base_pin.isdigit() and base_pin[0] != "0"):
        raise ValidationError("base_pin must be a 6-digit PIN code that does not start with 0")
    extra = data.get("service_pin_prefixes") or []
    if not isinstance(extra, list) or any(not (isinstance(p, str) and len(p) == 3 and p.isdigit()) for p in extra):
        raise ValidationError("service_pin_prefixes must be 3-digit PIN prefixes")
    prefixes = list(dict.fromkeys([base_pin[:3], *extra]))
    phone = _clean_text(data.get("phone"), "phone", 20)
    email = _clean_text(data.get("email"), "email", 80)
    if not phone and not email:
        raise ValidationError("Give a phone number or an email")
    if phone and not _PHONE_RE.match(phone):
        raise ValidationError("phone looks invalid")
    if email and not _EMAIL_RE.match(email):
        raise ValidationError("email looks invalid")
    try:
        experience = float(data.get("experience_years", 0))
    except (TypeError, ValueError) as exc:
        raise ValidationError("experience_years must be a number") from exc
    if not (0 <= experience <= 80):
        raise ValidationError("experience_years must be between 0 and 80")
    availability = str(data.get("availability") or "unknown")
    if availability not in AVAILABILITY:
        raise ValidationError("availability is not valid")
    how = _clean_text(data.get("how_you_know"), "source", 100)
    source = "Added by user, person agreed to be listed" + (f" ({how})" if how else "")

    path = Path(dataset_dir) / REAL_FILE
    rows = _read_user_rows(path)
    if any(r.get("name", "").strip().lower() == name.lower() and r.get("base_pin", "").strip() == base_pin for r in rows):
        raise ValidationError("A contractor with this name and PIN code is already saved")
    numbers = [int(r["contractor_id"][len(USER_ID_PREFIX):]) for r in rows
               if r.get("contractor_id", "").startswith(USER_ID_PREFIX) and r["contractor_id"][len(USER_ID_PREFIX):].isdigit()]
    new_id = f"{USER_ID_PREFIX}{(max(numbers) if numbers else 0) + 1:03d}"
    rows.append({
        "contractor_id": new_id, "name": name, "services": ";".join(services), "base_pin": base_pin,
        "service_pin_prefixes": ";".join(prefixes), "experience_years": f"{experience:g}",
        "availability": availability, "rating": "", "rating_verified": "FALSE", "rating_count": "0",
        "price_min_inr_per_sqft": "", "price_max_inr_per_sqft": "", "phone": phone, "email": email,
        "source": source, "is_demo": "FALSE", "last_verified_date": date.today().isoformat(),
    })
    _write_rows(path, rows)
    return {"contractor_id": new_id, "name": name}


def list_user_contractors(dataset_dir: Path = DATASET_DIR) -> list[dict]:
    rows = _read_user_rows(Path(dataset_dir) / REAL_FILE)
    return [
        {"contractor_id": r["contractor_id"], "name": r["name"], "services": r["services"].split(";"),
         "base_pin": r["base_pin"], "phone": r["phone"], "email": r["email"],
         "experience_years": r["experience_years"], "last_verified_date": r["last_verified_date"]}
        for r in rows
    ]


def remove_user_contractor(contractor_id: str, dataset_dir: Path = DATASET_DIR) -> None:
    if not isinstance(contractor_id, str) or not contractor_id.startswith(USER_ID_PREFIX):
        raise ValidationError("Only contractors you added can be removed here")
    path = Path(dataset_dir) / REAL_FILE
    rows = _read_user_rows(path)
    kept = [r for r in rows if r.get("contractor_id") != contractor_id]
    if len(kept) == len(rows):
        raise ValidationError("Contractor not found")
    _write_rows(path, kept)

"""Unit definitions, normalisation, and metric/US conversion matrix for RPM-Shop."""

from typing import Any, Optional

US_CUP_ML = 236.5882365
DEFAULT_RECIPE_SERVINGS = 2

MASS_TO_GRAMS: dict[str, float] = {
    "g": 1.0,
    "kg": 1000.0,
    "oz": 28.349523125,
    "lb": 453.59237,
}

VOLUME_TO_ML: dict[str, float] = {
    "ml": 1.0,
    "L": 1000.0,
    "tsp": 4.92892159375,
    "tbsp": 14.78676478125,
    "fl oz": 29.5735295625,
    "cup": US_CUP_ML,
    "pt": 473.176473,
    "qt": 946.352946,
    "gal": 3785.411784,
}

PACKAGING_UNITS: tuple[str, ...] = (
    "jar",
    "tin",
    "pack",
    "bottle",
    "bag",
    "box",
    "bunch",
    "loaf",
    "clove",
)

_EXTRA_SYNONYMS: dict[str, str] = {
    "gram": "g",
    "grams": "g",
    "kilogram": "kg",
    "kilograms": "kg",
    "ounce": "oz",
    "ounces": "oz",
    "pound": "lb",
    "pounds": "lb",
    "lbs": "lb",
    "millilitre": "ml",
    "millilitres": "ml",
    "milliliter": "ml",
    "milliliters": "ml",
    "l": "L",
    "litre": "L",
    "litres": "L",
    "liter": "L",
    "liters": "L",
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "floz": "fl oz",
    "fl_oz": "fl oz",
    "cups": "cup",
    "pint": "pt",
    "pints": "pt",
    "quart": "qt",
    "quarts": "qt",
    "gallon": "gal",
    "gallons": "gal",
    "jars": "jar",
    "tins": "tin",
    "can": "tin",
    "cans": "tin",
    "packs": "pack",
    "bottles": "bottle",
    "bags": "bag",
    "boxes": "box",
    "bunches": "bunch",
    "loaves": "loaf",
    "cloves": "clove",
}

UNIT_LOOKUP: dict[str, str] = {
    **{u.lower(): u for u in MASS_TO_GRAMS},
    **{u.lower(): u for u in VOLUME_TO_ML},
    **{u.lower(): u for u in PACKAGING_UNITS},
    **_EXTRA_SYNONYMS,
}


def _clean_round(value: float, decimals: int) -> float:
    """Round a positive quantity cleanly without floating-point artifacts."""
    rounded = round(float(value), decimals)
    if rounded <= 0:
        rounded = round(float(value), 4)
    return float(int(rounded)) if decimals == 0 else rounded


def normalise_unit(unit: Optional[str]) -> Optional[str]:
    """Return canonical unit code, None if blank, or raise ValueError if unsupported."""
    if unit is None:
        return None
    cleaned = unit.strip()
    if not cleaned:
        return None
    canonical = UNIT_LOOKUP.get(cleaned.lower())
    if canonical is None:
        raise ValueError(f"Unsupported unit: {unit}")
    return canonical


def to_base(
    quantity: float,
    unit: Optional[str],
    grams_per_cup: Optional[float] = None,
) -> tuple[str, float, Optional[str]]:
    """Convert a quantity + unit into a (bucket_key, base_qty, fixed_unit) tuple."""
    u = normalise_unit(unit)
    qty = float(quantity)
    if u is None:
        return ("none", qty, None)
    if u in MASS_TO_GRAMS:
        return ("mass", qty * MASS_TO_GRAMS[u], None)
    if u in VOLUME_TO_ML:
        ml = qty * VOLUME_TO_ML[u]
        if grams_per_cup is not None and grams_per_cup > 0:
            grams = ml * (grams_per_cup / US_CUP_ML)
            return ("mass", grams, None)
        return ("volume", ml, None)
    return (f"pkg:{u}", qty, u)


def from_base_unit(
    quantity: float,
    target_unit: Optional[str],
    bucket_key: str,
    grams_per_cup: Optional[float] = None,
) -> float:
    """Convert an amount expressed in target_unit into base_qty (g or ml) for bucket_key."""
    if target_unit is None:
        return float(quantity)
    u = normalise_unit(target_unit)
    if u is None:
        return float(quantity)
    if bucket_key == "mass":
        if u in MASS_TO_GRAMS:
            return float(quantity) * MASS_TO_GRAMS[u]
        if u in VOLUME_TO_ML and grams_per_cup and grams_per_cup > 0:
            ml = float(quantity) * VOLUME_TO_ML[u]
            return ml * (grams_per_cup / US_CUP_ML)
    elif bucket_key == "volume":
        if u in VOLUME_TO_ML:
            return float(quantity) * VOLUME_TO_ML[u]
        if u in MASS_TO_GRAMS and grams_per_cup and grams_per_cup > 0:
            grams = float(quantity) * MASS_TO_GRAMS[u]
            return grams / (grams_per_cup / US_CUP_ML)
    return float(quantity)


def format_bucket(
    bucket_key: str,
    base_qty: float,
    fixed_unit: Optional[str],
    *,
    system: str,
    freedom_unit: Optional[str] = None,
    grams_per_cup: Optional[float] = None,
) -> dict[str, Any]:
    """Format a bucket quantity in either 'metric' or 'freedoms' units."""
    if bucket_key == "none" or bucket_key.startswith("pkg:"):
        return {"quantity": _clean_round(base_qty, 2), "unit": fixed_unit}

    if system == "metric":
        if bucket_key == "mass":
            if base_qty >= 1000.0:
                return {"quantity": _clean_round(base_qty / 1000.0, 2), "unit": "kg"}
            decimals = 0 if base_qty >= 10.0 else 1
            return {"quantity": _clean_round(base_qty, decimals), "unit": "g"}
        if bucket_key == "volume":
            if base_qty >= 1000.0:
                return {"quantity": _clean_round(base_qty / 1000.0, 2), "unit": "L"}
            decimals = 0 if base_qty >= 10.0 else 1
            return {"quantity": _clean_round(base_qty, decimals), "unit": "ml"}

    # Freedoms mode
    pref = normalise_unit(freedom_unit) if freedom_unit else None
    if pref is not None:
        if bucket_key == "mass":
            if pref in MASS_TO_GRAMS:
                return {"quantity": _clean_round(base_qty / MASS_TO_GRAMS[pref], 2), "unit": pref}
            if pref in VOLUME_TO_ML and grams_per_cup is not None and grams_per_cup > 0:
                ml = base_qty / (grams_per_cup / US_CUP_ML)
                return {"quantity": _clean_round(ml / VOLUME_TO_ML[pref], 2), "unit": pref}
        elif bucket_key == "volume":
            if pref in VOLUME_TO_ML:
                return {"quantity": _clean_round(base_qty / VOLUME_TO_ML[pref], 2), "unit": pref}
            if pref in MASS_TO_GRAMS and grams_per_cup is not None and grams_per_cup > 0:
                grams = base_qty * (grams_per_cup / US_CUP_ML)
                return {"quantity": _clean_round(grams / MASS_TO_GRAMS[pref], 2), "unit": pref}

    if bucket_key == "mass":
        if base_qty >= MASS_TO_GRAMS["lb"]:
            return {"quantity": _clean_round(base_qty / MASS_TO_GRAMS["lb"], 1), "unit": "lb"}
        return {"quantity": _clean_round(base_qty / MASS_TO_GRAMS["oz"], 1), "unit": "oz"}

    if bucket_key == "volume":
        if base_qty < VOLUME_TO_ML["tbsp"]:
            return {"quantity": _clean_round(base_qty / VOLUME_TO_ML["tsp"], 1), "unit": "tsp"}
        if base_qty < 4.0 * VOLUME_TO_ML["tbsp"]:
            return {"quantity": _clean_round(base_qty / VOLUME_TO_ML["tbsp"], 1), "unit": "tbsp"}
        if base_qty < VOLUME_TO_ML["qt"]:
            return {"quantity": _clean_round(base_qty / VOLUME_TO_ML["cup"], 1), "unit": "cup"}
        if base_qty < VOLUME_TO_ML["gal"]:
            return {"quantity": _clean_round(base_qty / VOLUME_TO_ML["qt"], 1), "unit": "qt"}
        return {"quantity": _clean_round(base_qty / VOLUME_TO_ML["gal"], 1), "unit": "gal"}

    return {"quantity": _clean_round(base_qty, 2), "unit": fixed_unit}


def convert_single(
    quantity: float,
    unit: Optional[str],
    *,
    system: str,
    freedom_unit: Optional[str] = None,
    grams_per_cup: Optional[float] = None,
) -> dict[str, Any]:
    """Convert a single quantity + unit into the requested display system."""
    bucket_key, base_qty, fixed_unit = to_base(quantity, unit, grams_per_cup)
    return format_bucket(
        bucket_key,
        base_qty,
        fixed_unit,
        system=system,
        freedom_unit=freedom_unit,
        grams_per_cup=grams_per_cup,
    )


def step_increment_for_unit(unit: Optional[str]) -> tuple[float, float]:
    """Return (step_amount, min_amount) for +/- stepping in a displayed unit."""
    u = normalise_unit(unit)
    if u in ("g", "ml"):
        return (50.0, 50.0)
    if u in ("kg", "L", "lb", "cup"):
        return (0.5, 0.5)
    return (1.0, 1.0)


def scale_ingredient_quantity(
    quantity: Optional[float],
    unit: Optional[str],
    source_servings: int,
    target_servings: int = DEFAULT_RECIPE_SERVINGS,
) -> tuple[Optional[float], Optional[str]]:
    """Deterministically scale an ingredient quantity and tidy metric boundaries."""
    clean_unit = normalise_unit(unit)
    if quantity is None or source_servings <= 0 or target_servings <= 0:
        return (quantity, clean_unit)

    raw_scaled = float(quantity) * (target_servings / source_servings)
    if clean_unit == "kg" and raw_scaled < 1.0:
        grams = raw_scaled * 1000.0
        decimals = 0 if grams >= 10.0 else 1
        return (_clean_round(grams, decimals), "g")
    if clean_unit == "g" and raw_scaled >= 1000.0:
        return (_clean_round(raw_scaled / 1000.0, 2), "kg")
    if clean_unit == "g":
        decimals = 0 if raw_scaled >= 10.0 else 1
        return (_clean_round(raw_scaled, decimals), "g")
    if clean_unit == "L" and raw_scaled < 1.0:
        ml = raw_scaled * 1000.0
        decimals = 0 if ml >= 10.0 else 1
        return (_clean_round(ml, decimals), "ml")
    if clean_unit == "ml" and raw_scaled >= 1000.0:
        return (_clean_round(raw_scaled / 1000.0, 2), "L")
    if clean_unit == "ml":
        decimals = 0 if raw_scaled >= 10.0 else 1
        return (_clean_round(raw_scaled, decimals), "ml")
    return (_clean_round(raw_scaled, 2), clean_unit)


def scale_recipe_ingredients(
    ingredients: list[dict[str, Any]],
    source_servings: int,
    target_servings: int = DEFAULT_RECIPE_SERVINGS,
) -> list[dict[str, Any]]:
    """Return a copy of ingredient dicts scaled from source_servings to target_servings."""
    scaled_items: list[dict[str, Any]] = []
    for ing in ingredients:
        qty, unit = scale_ingredient_quantity(
            ing.get("quantity"),
            ing.get("unit"),
            source_servings,
            target_servings,
        )
        scaled_items.append({**ing, "quantity": qty, "unit": unit})
    return scaled_items


def get_units_metadata() -> dict[str, Any]:
    """Return acceptable units grouped by dimension and conversion factors."""
    return {
        "mass_metric": ["g", "kg"],
        "mass_freedoms": ["oz", "lb"],
        "volume_metric": ["ml", "L"],
        "volume_freedoms": ["tsp", "tbsp", "fl oz", "cup", "pt", "qt", "gal"],
        "packaging": list(PACKAGING_UNITS),
        "convertible_units": list(MASS_TO_GRAMS.keys()) + list(VOLUME_TO_ML.keys()),
        "mass_to_grams": MASS_TO_GRAMS,
        "volume_to_ml": VOLUME_TO_ML,
    }

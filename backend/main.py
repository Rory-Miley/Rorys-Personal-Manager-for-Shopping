"""FastAPI backend for RPM-Shop with REST endpoints and WebSocket live sync."""

import asyncio
from contextlib import asynccontextmanager
import inspect
import json
from pathlib import Path
import sqlite3
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from .db import get_connection, init_db, utc_now_iso
from .recipe_importer import RecipeImportError, get_gemini_config, run_recipe_import
from .units import (
    DEFAULT_RECIPE_SERVINGS,
    convert_single,
    format_bucket,
    from_base_unit,
    get_units_metadata,
    normalise_unit,
    step_increment_for_unit,
    to_base,
)
from .ytdlp_manager import check_latest_ytdlp, get_installed_version, update_ytdlp_binary

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"


class ConnectionManager:
    """Tracks active WebSocket clients and broadcasts change events."""

    def __init__(self) -> None:
        self.active: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        """Accept and register a new WebSocket connection."""
        await websocket.accept()
        self.active.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a closed WebSocket connection."""
        if websocket in self.active:
            self.active.remove(websocket)

    async def broadcast(self, event: str, payload: Optional[dict[str, Any]] = None) -> None:
        """Send a JSON event to all connected clients, pruning dead sockets."""
        message = {"event": event, "payload": payload or {}}
        stale: list[WebSocket] = []
        for connection in self.active:
            try:
                await connection.send_json(message)
            except Exception:
                stale.append(connection)
        for connection in stale:
            self.disconnect(connection)


manager = ConnectionManager()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize SQLite schema on server startup."""
    init_db()
    yield


_fastapi_kwargs: dict[str, Any] = {"title": "RPM-Shoppin' API", "lifespan": lifespan}
if "telemetry" in inspect.signature(FastAPI.__init__).parameters:
    _fastapi_kwargs["telemetry"] = {
        "tracing": False,
        "metrics": False,
        "logs": False,
        "operation_spans": False,
    }

app = FastAPI(**_fastapi_kwargs)


# --- Pydantic Schemas ---


class ItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    quantity: Optional[float] = None
    unit: Optional[str] = Field(default=None, max_length=50)
    category: Optional[str] = Field(default=None, max_length=80)
    notes: Optional[str] = Field(default=None, max_length=300)
    recipe_id: Optional[int] = None


class ItemUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    quantity: Optional[float] = Field(default=None, gt=0)
    step_delta: Optional[float] = None
    unit_system: Optional[str] = None
    unit: Optional[str] = Field(default=None, max_length=50)
    category: Optional[str] = Field(default=None, max_length=80)
    notes: Optional[str] = Field(default=None, max_length=300)
    checked: Optional[bool] = None


class IngredientInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    quantity: Optional[float] = None
    unit: Optional[str] = Field(default=None, max_length=50)
    category: Optional[str] = Field(default=None, max_length=80)


class RecipeCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    servings: int = Field(default=2, ge=1)
    prep_time: Optional[str] = Field(default=None, max_length=50)
    cook_time: Optional[str] = Field(default=None, max_length=50)
    instructions: str = ""
    source_url: Optional[str] = Field(default=None, max_length=500)
    tags: Optional[str] = Field(default=None, max_length=200)
    is_favourite: bool = False
    ingredients: list[IngredientInput] = Field(default_factory=list)


class RecipeUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    servings: Optional[int] = Field(default=None, ge=1)
    prep_time: Optional[str] = Field(default=None, max_length=50)
    cook_time: Optional[str] = Field(default=None, max_length=50)
    instructions: Optional[str] = None
    source_url: Optional[str] = Field(default=None, max_length=500)
    tags: Optional[str] = Field(default=None, max_length=200)
    is_favourite: Optional[bool] = None
    ingredients: Optional[list[IngredientInput]] = None


class AddRecipeToListRequest(BaseModel):
    servings: Optional[int] = Field(default=None, ge=1)
    ingredient_ids: Optional[list[int]] = None


class FavouriteCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)


class AliasCreate(BaseModel):
    alias: str = Field(..., min_length=1, max_length=200)
    canonical: str = Field(..., min_length=1, max_length=200)


class AliasBulkCreate(BaseModel):
    canonical: str = Field(..., min_length=1, max_length=200)
    aliases: list[str] = Field(..., min_length=1)


class CatalogItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    is_favourite: bool = False
    is_pantry: bool = False
    freedom_unit: Optional[str] = Field(default=None, max_length=50)
    grams_per_cup: Optional[float] = Field(default=None, gt=0)
    default_quantity: Optional[float] = Field(default=None, gt=0)
    default_unit: Optional[str] = Field(default=None, max_length=50)
    aliases: list[str] = Field(default_factory=list)


class CatalogItemUpdate(BaseModel):
    is_favourite: Optional[bool] = None
    is_pantry: Optional[bool] = None
    freedom_unit: Optional[str] = Field(default=None, max_length=50)
    grams_per_cup: Optional[float] = Field(default=None, gt=0)
    default_quantity: Optional[float] = Field(default=None, gt=0)
    default_unit: Optional[str] = Field(default=None, max_length=50)


class CatalogMergeRequest(BaseModel):
    target_id: int


# --- Helpers ---


def _clean_optional_text(value: Optional[str]) -> Optional[str]:
    """Trim optional text fields and convert blank strings to None."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _norm_unit(unit: Optional[str]) -> str:
    """Normalise an item unit for case-insensitive matching."""
    return (unit or "").strip().lower()


def _load_alias_map(conn: Any) -> dict[str, str]:
    """Load lowercase alias -> canonical name mapping."""
    rows = conn.execute("SELECT alias, canonical FROM item_aliases").fetchall()
    return {r["alias"].strip().lower(): r["canonical"].strip() for r in rows}


def _resolve_canonical(name: str, alias_map: dict[str, str]) -> tuple[str, str]:
    """Return (lowercase_merge_key, display_name) for an item name."""
    cleaned = name.strip()
    mapped = alias_map.get(cleaned.lower())
    display = mapped if mapped else cleaned
    return display.lower(), display


def _validate_unit(unit: Optional[str]) -> Optional[str]:
    """Validate and normalise a unit string, raising 400 on unsupported units."""
    try:
        return normalise_unit(unit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _load_catalog_map(conn: Any) -> dict[str, dict[str, Any]]:
    """Load catalog_items keyed by lowercase item name."""
    rows = conn.execute("SELECT * FROM catalog_items").fetchall()
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        data = dict(row)
        data["is_favourite"] = bool(data["is_favourite"])
        data["is_pantry"] = bool(data.get("is_pantry", 0))
        result[data["name"].strip().lower()] = data
    return result


def _ensure_catalog_item(conn: Any, name: str, now: str) -> None:
    """Insert a catalog_items row if the item name does not yet exist."""
    cleaned = name.strip()
    if not cleaned:
        return
    conn.execute(
        """
        INSERT OR IGNORE INTO catalog_items (name, is_favourite, created_at, updated_at)
        VALUES (?, 0, ?, ?)
        """,
        (cleaned, now, now),
    )


def _compute_unit_totals(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate raw quantities per normalised unit for storage recalculation."""
    grouped: dict[str, dict[str, Any]] = {}
    for src in sources:
        unit_raw = src.get("unit")
        clean_unit = unit_raw.strip() if isinstance(unit_raw, str) and unit_raw.strip() else None
        key = _norm_unit(clean_unit)
        qty = float(src.get("quantity") or 0)
        if key not in grouped:
            grouped[key] = {"quantity": qty, "unit": clean_unit}
        else:
            grouped[key]["quantity"] += qty
    return [
        {"quantity": round(entry["quantity"], 4), "unit": entry["unit"]}
        for entry in grouped.values()
        if entry["quantity"] > 0
    ]


def _compute_dual_totals(
    sources: list[dict[str, Any]],
    catalog_entry: Optional[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Group sources into base buckets and format totals for both metric and freedoms."""
    freedom_unit = catalog_entry["freedom_unit"] if catalog_entry else None
    grams_per_cup = catalog_entry["grams_per_cup"] if catalog_entry else None

    buckets: dict[tuple[str, Optional[str]], float] = {}
    for src in sources:
        bucket_key, base_qty, fixed_unit = to_base(
            float(src.get("quantity") or 0),
            src.get("unit"),
            grams_per_cup,
        )
        key = (bucket_key, fixed_unit)
        buckets[key] = buckets.get(key, 0.0) + base_qty

    totals_metric = [
        format_bucket(
            bucket_key,
            base_qty,
            fixed_unit,
            system="metric",
            freedom_unit=freedom_unit,
            grams_per_cup=grams_per_cup,
        )
        for (bucket_key, fixed_unit), base_qty in buckets.items()
        if base_qty > 0
    ]
    totals_freedoms = [
        format_bucket(
            bucket_key,
            base_qty,
            fixed_unit,
            system="freedoms",
            freedom_unit=freedom_unit,
            grams_per_cup=grams_per_cup,
        )
        for (bucket_key, fixed_unit), base_qty in buckets.items()
        if base_qty > 0
    ]
    return totals_metric, totals_freedoms


def _attach_sources_to_items(conn: Any, rows: list[Any]) -> list[dict[str, Any]]:
    """Attach source breakdown lists and metric/freedoms totals to item rows."""
    if not rows:
        return []
    item_ids = [r["id"] for r in rows]
    placeholders = ", ".join("?" for _ in item_ids)
    source_rows = conn.execute(
        f"""
        SELECT id, item_id, source_type, recipe_id, source_label, quantity, unit
        FROM item_sources
        WHERE item_id IN ({placeholders})
        ORDER BY id ASC
        """,
        item_ids,
    ).fetchall()

    by_item: dict[int, list[dict[str, Any]]] = {}
    for src in source_rows:
        src_dict = dict(src)
        iid = src_dict.pop("item_id")
        by_item.setdefault(iid, []).append(src_dict)

    alias_map = _load_alias_map(conn)
    catalog_map = _load_catalog_map(conn)

    result = []
    for row in rows:
        data = dict(row)
        data["checked"] = bool(data["checked"])
        data["quantity"] = data["quantity"] if data["quantity"] is not None else 1.0
        canonical_key, _ = _resolve_canonical(data["name"], alias_map)
        catalog_entry = catalog_map.get(canonical_key)
        freedom_unit = catalog_entry["freedom_unit"] if catalog_entry else None
        grams_per_cup = catalog_entry["grams_per_cup"] if catalog_entry else None

        sources = by_item.get(data["id"], [])
        for src in sources:
            src["display_metric"] = convert_single(
                float(src["quantity"]),
                src.get("unit"),
                system="metric",
                freedom_unit=freedom_unit,
                grams_per_cup=grams_per_cup,
            )
            src["display_freedoms"] = convert_single(
                float(src["quantity"]),
                src.get("unit"),
                system="freedoms",
                freedom_unit=freedom_unit,
                grams_per_cup=grams_per_cup,
            )

        totals_metric, totals_freedoms = _compute_dual_totals(sources, catalog_entry)
        data["sources"] = sources
        data["totals_metric"] = totals_metric
        data["totals_freedoms"] = totals_freedoms
        data["totals"] = totals_metric
        result.append(data)
    return result


def _fetch_item_with_sources(conn: Any, item_id: int) -> dict[str, Any]:
    """Fetch a single item with its sources, or raise 404 if missing."""
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return _attach_sources_to_items(conn, [row])[0]


def _recalc_item_quantity(conn: Any, item_id: int, now: str) -> None:
    """Recompute items.quantity and items.unit from its item_sources rows."""
    rows = conn.execute(
        "SELECT quantity, unit FROM item_sources WHERE item_id = ? ORDER BY id ASC",
        (item_id,),
    ).fetchall()
    totals = _compute_unit_totals([dict(r) for r in rows])
    if len(totals) == 1:
        primary_qty = totals[0]["quantity"]
        primary_unit = totals[0]["unit"]
    elif len(totals) > 1:
        unitless = next((t for t in totals if t["unit"] is None), totals[0])
        primary_qty = unitless["quantity"]
        primary_unit = None
    else:
        primary_qty = 0.0
        primary_unit = None

    conn.execute(
        "UPDATE items SET quantity = ?, unit = ?, updated_at = ? WHERE id = ?",
        (primary_qty, primary_unit, now, item_id),
    )


def _add_or_merge_item(
    conn: Any,
    *,
    name: str,
    quantity: Optional[float],
    unit: Optional[str],
    category: Optional[str],
    notes: Optional[str],
    source_type: str,
    recipe_id: Optional[int],
    source_label: str,
) -> int:
    """Add an item or merge its quantity into a matching unchecked item."""
    now = utc_now_iso()
    qty = round(float(quantity), 4) if (quantity is not None and quantity > 0) else 1.0
    clean_unit = _validate_unit(unit)
    target_unit = _norm_unit(clean_unit)
    alias_map = _load_alias_map(conn)
    target_key, display_name = _resolve_canonical(name, alias_map)
    _ensure_catalog_item(conn, display_name, now)

    unchecked_rows = conn.execute(
        "SELECT id, name FROM items WHERE checked = 0 ORDER BY id ASC"
    ).fetchall()
    matched_id: Optional[int] = None
    for row in unchecked_rows:
        row_key, _ = _resolve_canonical(row["name"], alias_map)
        if row_key == target_key:
            matched_id = row["id"]
            break

    if matched_id is not None:
        if recipe_id is None:
            existing_src = conn.execute(
                """
                SELECT id, quantity FROM item_sources
                WHERE item_id = ? AND source_type = ? AND recipe_id IS NULL
                  AND LOWER(TRIM(COALESCE(unit, ''))) = ?
                ORDER BY id ASC LIMIT 1
                """,
                (matched_id, source_type, target_unit),
            ).fetchone()
        else:
            existing_src = conn.execute(
                """
                SELECT id, quantity FROM item_sources
                WHERE item_id = ? AND source_type = ? AND recipe_id = ?
                  AND LOWER(TRIM(COALESCE(unit, ''))) = ?
                ORDER BY id ASC LIMIT 1
                """,
                (matched_id, source_type, recipe_id, target_unit),
            ).fetchone()

        if existing_src is not None:
            conn.execute(
                "UPDATE item_sources SET quantity = ? WHERE id = ?",
                (round(existing_src["quantity"] + qty, 4), existing_src["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO item_sources (item_id, source_type, recipe_id, source_label, quantity, unit)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (matched_id, source_type, recipe_id, source_label, qty, clean_unit),
            )
        _recalc_item_quantity(conn, matched_id, now)
        return matched_id

    cursor = conn.execute(
        """
        INSERT INTO items (name, quantity, unit, category, notes, checked, recipe_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?)
        """,
        (display_name, qty, clean_unit, category, notes, recipe_id, now, now),
    )
    item_id = cursor.lastrowid
    conn.execute(
        """
        INSERT INTO item_sources (item_id, source_type, recipe_id, source_label, quantity, unit)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (item_id, source_type, recipe_id, source_label, qty, clean_unit),
    )
    return item_id


def _step_item_quantity(
    conn: Any,
    item_id: int,
    delta: float,
    now: str,
    unit_system: str = "metric",
) -> None:
    """Increment or decrement an item's primary bucket in the caller's unit system."""
    item_row = conn.execute("SELECT name FROM items WHERE id = ?", (item_id,)).fetchone()
    if item_row is None:
        return

    alias_map = _load_alias_map(conn)
    catalog_map = _load_catalog_map(conn)
    canonical_key, _ = _resolve_canonical(item_row["name"], alias_map)
    catalog_entry = catalog_map.get(canonical_key)
    freedom_unit = catalog_entry["freedom_unit"] if catalog_entry else None
    grams_per_cup = catalog_entry["grams_per_cup"] if catalog_entry else None

    sources = [
        dict(r)
        for r in conn.execute(
            "SELECT id, source_type, quantity, unit FROM item_sources WHERE item_id = ? ORDER BY id ASC",
            (item_id,),
        ).fetchall()
    ]
    if not sources:
        return

    buckets: dict[tuple[str, Optional[str]], list[dict[str, Any]]] = {}
    bucket_totals: dict[tuple[str, Optional[str]], float] = {}
    for src in sources:
        bucket_key, base_qty, fixed_unit = to_base(
            float(src["quantity"]),
            src.get("unit"),
            grams_per_cup,
        )
        bkey = (bucket_key, fixed_unit)
        src["_base_qty"] = base_qty
        buckets.setdefault(bkey, []).append(src)
        bucket_totals[bkey] = bucket_totals.get(bkey, 0.0) + base_qty

    if len(buckets) == 1:
        target_bkey = next(iter(buckets.keys()))
    elif ("none", None) in buckets:
        target_bkey = ("none", None)
    else:
        target_bkey = next(iter(buckets.keys()))

    bucket_key, fixed_unit = target_bkey
    bucket_sources = buckets[target_bkey]
    base_total = bucket_totals[target_bkey]

    disp = format_bucket(
        bucket_key,
        base_total,
        fixed_unit,
        system=unit_system if unit_system in ("metric", "freedoms") else "metric",
        freedom_unit=freedom_unit,
        grams_per_cup=grams_per_cup,
    )
    disp_unit = disp["unit"]
    step_amt, min_amt = step_increment_for_unit(disp_unit)

    if delta > 0:
        add_qty = round(step_amt * delta, 4)
        disp_unit_norm = _norm_unit(disp_unit)
        manual = next(
            (
                s
                for s in bucket_sources
                if s["source_type"] == "manual" and _norm_unit(s.get("unit")) == disp_unit_norm
            ),
            None,
        )
        if manual is not None:
            conn.execute(
                "UPDATE item_sources SET quantity = ? WHERE id = ?",
                (round(float(manual["quantity"]) + add_qty, 4), manual["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO item_sources (item_id, source_type, recipe_id, source_label, quantity, unit)
                VALUES (?, 'manual', NULL, 'Manual', ?, ?)
                """,
                (item_id, add_qty, disp_unit),
            )
    elif delta < 0:
        min_base = from_base_unit(min_amt, disp_unit, bucket_key, grams_per_cup)
        if float(disp["quantity"]) <= min_amt + 1e-4 or base_total <= min_base + 1e-6:
            return
        step_base = from_base_unit(step_amt * abs(delta), disp_unit, bucket_key, grams_per_cup)
        rem_base = min(step_base, max(0.0, base_total - min_base))
        ordered = sorted(
            bucket_sources,
            key=lambda s: (0 if s["source_type"] == "manual" else 1, -s["id"]),
        )
        for src in ordered:
            if rem_base <= 1e-6:
                break
            src_base = float(src["_base_qty"])
            src_qty = float(src["quantity"])
            if src_base <= rem_base + 1e-6:
                conn.execute("DELETE FROM item_sources WHERE id = ?", (src["id"],))
                rem_base -= src_base
            else:
                new_qty = round(src_qty * ((src_base - rem_base) / src_base), 4)
                conn.execute(
                    "UPDATE item_sources SET quantity = ? WHERE id = ?",
                    (new_qty, src["id"]),
                )
                rem_base = 0.0

    _recalc_item_quantity(conn, item_id, now)


def _adjust_item_quantity(conn: Any, item_id: int, new_quantity: float, now: str) -> None:
    """Adjust an item's total quantity by updating manual/recipe sources."""
    sources = conn.execute(
        "SELECT id, source_type, quantity, unit FROM item_sources WHERE item_id = ? ORDER BY id ASC",
        (item_id,),
    ).fetchall()
    current_total = sum(float(s["quantity"]) for s in sources)
    delta = round(new_quantity - current_total, 4)

    if abs(delta) < 1e-6:
        return

    if delta > 0:
        manual = next((s for s in sources if s["source_type"] == "manual"), None)
        if manual is not None:
            conn.execute(
                "UPDATE item_sources SET quantity = ? WHERE id = ?",
                (round(manual["quantity"] + delta, 4), manual["id"]),
            )
        else:
            item_row = conn.execute("SELECT unit FROM items WHERE id = ?", (item_id,)).fetchone()
            item_unit = item_row["unit"] if item_row is not None else None
            conn.execute(
                """
                INSERT INTO item_sources (item_id, source_type, recipe_id, source_label, quantity, unit)
                VALUES (?, 'manual', NULL, 'Manual', ?, ?)
                """,
                (item_id, delta, item_unit),
            )
    else:
        remaining = abs(delta)
        ordered = sorted(
            sources,
            key=lambda s: (0 if s["source_type"] == "manual" else 1, -s["id"]),
        )
        for src in ordered:
            if remaining <= 1e-6:
                break
            src_qty = float(src["quantity"])
            if src_qty <= remaining + 1e-6:
                conn.execute("DELETE FROM item_sources WHERE id = ?", (src["id"],))
                remaining = round(remaining - src_qty, 4)
            else:
                conn.execute(
                    "UPDATE item_sources SET quantity = ? WHERE id = ?",
                    (round(src_qty - remaining, 4), src["id"]),
                )
                remaining = 0.0

    _recalc_item_quantity(conn, item_id, now)


def _remove_recipe_sources(conn: Any, recipe_id: int) -> dict[str, int]:
    """Remove a recipe's ingredient contributions and prune or recalculate items."""
    affected_rows = conn.execute(
        "SELECT DISTINCT item_id FROM item_sources WHERE recipe_id = ?",
        (recipe_id,),
    ).fetchall()
    if not affected_rows:
        return {"removed_items": 0, "updated_items": 0}

    conn.execute("DELETE FROM item_sources WHERE recipe_id = ?", (recipe_id,))
    now = utc_now_iso()
    removed_items = 0
    updated_items = 0

    for row in affected_rows:
        item_id = row["item_id"]
        remaining = conn.execute(
            "SELECT id, recipe_id, quantity FROM item_sources WHERE item_id = ? ORDER BY id ASC",
            (item_id,),
        ).fetchall()
        total = round(sum(float(s["quantity"]) for s in remaining), 4)
        if not remaining or total <= 0:
            conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
            removed_items += 1
        else:
            next_recipe_id = next(
                (s["recipe_id"] for s in remaining if s["recipe_id"] is not None),
                None,
            )
            _recalc_item_quantity(conn, item_id, now)
            conn.execute(
                "UPDATE items SET recipe_id = ? WHERE id = ?",
                (next_recipe_id, item_id),
            )
            updated_items += 1

    return {"removed_items": removed_items, "updated_items": updated_items}


def _attach_recipe_ingredient_displays(conn: Any, recipes: list[dict[str, Any]]) -> None:
    """Attach display_metric and display_freedoms to all ingredients in recipes."""
    alias_map = _load_alias_map(conn)
    catalog_map = _load_catalog_map(conn)
    for recipe in recipes:
        for ing in recipe.get("ingredients", []):
            canonical_key, _ = _resolve_canonical(ing["name"], alias_map)
            entry = catalog_map.get(canonical_key)
            freedom_unit = entry["freedom_unit"] if entry else None
            grams_per_cup = entry["grams_per_cup"] if entry else None
            ing["is_pantry"] = bool(entry["is_pantry"]) if entry else False
            qty = float(ing["quantity"]) if (ing.get("quantity") is not None and ing["quantity"] > 0) else 1.0
            ing["display_metric"] = convert_single(
                qty,
                ing.get("unit"),
                system="metric",
                freedom_unit=freedom_unit,
                grams_per_cup=grams_per_cup,
            )
            ing["display_freedoms"] = convert_single(
                qty,
                ing.get("unit"),
                system="freedoms",
                freedom_unit=freedom_unit,
                grams_per_cup=grams_per_cup,
            )


def _fetch_recipe_with_ingredients(conn: Any, recipe_id: int) -> dict[str, Any]:
    """Fetch a recipe and its ingredients, or raise 404 if missing."""
    recipe_row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if recipe_row is None:
        raise HTTPException(status_code=404, detail="Recipe not found")

    ingredient_rows = conn.execute(
        "SELECT id, name, quantity, unit, category FROM recipe_ingredients WHERE recipe_id = ? ORDER BY id",
        (recipe_id,),
    ).fetchall()
    recipe = dict(recipe_row)
    recipe["is_favourite"] = bool(recipe.get("is_favourite", 0))
    recipe["ingredients"] = [dict(r) for r in ingredient_rows]
    _attach_recipe_ingredient_displays(conn, [recipe])
    return recipe


def _insert_ingredients(conn: Any, recipe_id: int, ingredients: list[IngredientInput]) -> None:
    """Insert validated ingredient rows for a recipe and register items in the catalogue."""
    now = utc_now_iso()
    rows_to_insert = []
    for ing in ingredients:
        clean_name = ing.name.strip()
        clean_unit = _validate_unit(ing.unit)
        _ensure_catalog_item(conn, clean_name, now)
        rows_to_insert.append((recipe_id, clean_name, ing.quantity, clean_unit, ing.category))

    conn.executemany(
        """
        INSERT INTO recipe_ingredients (recipe_id, name, quantity, unit, category)
        VALUES (?, ?, ?, ?, ?)
        """,
        rows_to_insert,
    )


# --- Health & WebSocket ---


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Basic health check endpoint."""
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Keep a live WebSocket connection for real-time list/recipe sync."""
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)


# --- Shopping List Items API ---


@app.get("/api/items")
def list_items() -> list[dict[str, Any]]:
    """Return all shopping list items with source breakdowns."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM items ORDER BY checked ASC, id DESC"
        ).fetchall()
        return _attach_sources_to_items(conn, rows)


@app.post("/api/items", status_code=201)
async def create_item(body: ItemCreate) -> dict[str, Any]:
    """Add or merge an item on the shopping list and notify connected clients."""
    with get_connection() as conn:
        item_id = _add_or_merge_item(
            conn,
            name=body.name,
            quantity=body.quantity,
            unit=body.unit,
            category=body.category,
            notes=body.notes,
            source_type="manual",
            recipe_id=None,
            source_label="Manual",
        )
        item = _fetch_item_with_sources(conn, item_id)
    await manager.broadcast("items_updated")
    await manager.broadcast("catalog_updated")
    return item


@app.patch("/api/items/{item_id}")
async def update_item(item_id: int, body: ItemUpdate) -> dict[str, Any]:
    """Update fields, quantity, or checked state on an existing shopping list item."""
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    new_quantity = updates.pop("quantity", None)
    step_delta = updates.pop("step_delta", None)
    unit_system = updates.pop("unit_system", "metric") or "metric"
    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()
    if "unit" in updates:
        updates["unit"] = _validate_unit(updates["unit"])
    if "checked" in updates and updates["checked"] is not None:
        updates["checked"] = 1 if updates["checked"] else 0

    now = utc_now_iso()
    with get_connection() as conn:
        exists = conn.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="Item not found")

        if step_delta is not None and step_delta != 0:
            _step_item_quantity(conn, item_id, float(step_delta), now, unit_system=unit_system)
        elif new_quantity is not None:
            _adjust_item_quantity(conn, item_id, float(new_quantity), now)

        if updates:
            updates["updated_at"] = now
            set_clause = ", ".join(f"{col} = ?" for col in updates)
            values = list(updates.values()) + [item_id]
            conn.execute(f"UPDATE items SET {set_clause} WHERE id = ?", values)

        item = _fetch_item_with_sources(conn, item_id)

    await manager.broadcast("items_updated")
    return item


@app.delete("/api/items/checked")
async def clear_checked_items() -> dict[str, int]:
    """Delete all checked items from the shopping list."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM items WHERE checked = 1")
        deleted = cursor.rowcount
    await manager.broadcast("items_updated")
    return {"deleted": deleted}


@app.delete("/api/items/{item_id}", status_code=204)
async def delete_item(item_id: int) -> None:
    """Delete a single shopping list item."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found")
    await manager.broadcast("items_updated")


@app.delete("/api/items/{item_id}/sources/{source_id}")
async def delete_item_source(item_id: int, source_id: int) -> dict[str, Any]:
    """Remove a single source contribution from a list item, deleting the item if none remain."""
    now = utc_now_iso()
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM item_sources WHERE id = ? AND item_id = ?",
            (source_id, item_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item source not found")

        remaining = conn.execute(
            "SELECT id, recipe_id, quantity FROM item_sources WHERE item_id = ? ORDER BY id ASC",
            (item_id,),
        ).fetchall()
        total = round(sum(float(s["quantity"]) for s in remaining), 4)
        if not remaining or total <= 0:
            conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
            result: dict[str, Any] = {"deleted_item": True, "item": None}
        else:
            next_recipe_id = next(
                (s["recipe_id"] for s in remaining if s["recipe_id"] is not None),
                None,
            )
            _recalc_item_quantity(conn, item_id, now)
            conn.execute(
                "UPDATE items SET recipe_id = ? WHERE id = ?",
                (next_recipe_id, item_id),
            )
            result = {
                "deleted_item": False,
                "item": _fetch_item_with_sources(conn, item_id),
            }

    await manager.broadcast("items_updated")
    return result


# --- Units & Catalogue API ---


@app.get("/api/units")
def list_units() -> dict[str, Any]:
    """Return acceptable units grouped by dimension and conversion factors."""
    return get_units_metadata()


def _hydrate_catalog_rows(conn: Any, rows: list[Any]) -> list[dict[str, Any]]:
    """Attach aliases list and bool is_favourite to catalog_items rows."""
    alias_rows = conn.execute(
        "SELECT * FROM item_aliases ORDER BY alias COLLATE NOCASE ASC"
    ).fetchall()
    by_canonical: dict[str, list[dict[str, Any]]] = {}
    for al in alias_rows:
        al_dict = dict(al)
        key = al_dict["canonical"].strip().lower()
        by_canonical.setdefault(key, []).append(al_dict)

    result = []
    for r in rows:
        item = dict(r)
        item["is_favourite"] = bool(item["is_favourite"])
        item["is_pantry"] = bool(item.get("is_pantry", 0))
        item["aliases"] = by_canonical.get(item["name"].strip().lower(), [])
        result.append(item)
    return result


@app.get("/api/catalog")
def list_catalog() -> list[dict[str, Any]]:
    """Return all known items in the catalogue with unit preferences and aliases."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM catalog_items ORDER BY name COLLATE NOCASE ASC"
        ).fetchall()
        return _hydrate_catalog_rows(conn, rows)


@app.post("/api/catalog", status_code=201)
async def create_catalog_item(body: CatalogItemCreate) -> dict[str, Any]:
    """Add a new item to the catalogue with optional favourite, unit prefs, and aliases."""
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Item name cannot be empty")
    freedom_unit = _validate_unit(body.freedom_unit)
    default_unit = _validate_unit(body.default_unit)

    now = utc_now_iso()
    with get_connection() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO catalog_items (
                    name, is_favourite, is_pantry, freedom_unit, grams_per_cup,
                    default_quantity, default_unit, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    1 if body.is_favourite else 0,
                    1 if body.is_pantry else 0,
                    freedom_unit,
                    body.grams_per_cup,
                    body.default_quantity,
                    default_unit,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Item already exists in catalogue") from exc

        for raw_alias in body.aliases:
            al = raw_alias.strip().lower()
            if al:
                conn.execute(
                    "INSERT OR IGNORE INTO item_aliases (alias, canonical, created_at) VALUES (?, ?, ?)",
                    (al, name, now),
                )

        row = conn.execute(
            "SELECT * FROM catalog_items WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        item = _hydrate_catalog_rows(conn, [row])[0]

    await manager.broadcast("catalog_updated")
    if body.aliases:
        await manager.broadcast("aliases_updated")
    return item


@app.patch("/api/catalog/{catalog_id}")
async def update_catalog_item(catalog_id: int, body: CatalogItemUpdate) -> dict[str, Any]:
    """Update favourite flag, Freedoms preferred unit, or grams_per_cup on a catalogue item."""
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    if "is_favourite" in updates and updates["is_favourite"] is not None:
        updates["is_favourite"] = 1 if updates["is_favourite"] else 0
    if "is_pantry" in updates and updates["is_pantry"] is not None:
        updates["is_pantry"] = 1 if updates["is_pantry"] else 0
    if "freedom_unit" in updates:
        updates["freedom_unit"] = _validate_unit(updates["freedom_unit"])
    if "default_unit" in updates:
        updates["default_unit"] = _validate_unit(updates["default_unit"])

    updates["updated_at"] = utc_now_iso()
    set_clause = ", ".join(f"{col} = ?" for col in updates)
    values = list(updates.values()) + [catalog_id]

    with get_connection() as conn:
        cursor = conn.execute(f"UPDATE catalog_items SET {set_clause} WHERE id = ?", values)
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Catalogue item not found")
        row = conn.execute("SELECT * FROM catalog_items WHERE id = ?", (catalog_id,)).fetchone()
        item = _hydrate_catalog_rows(conn, [row])[0]

    await manager.broadcast("catalog_updated")
    await manager.broadcast("items_updated")
    await manager.broadcast("recipes_updated")
    return item


@app.delete("/api/catalog/{catalog_id}", status_code=204)
async def delete_catalog_item(catalog_id: int) -> None:
    """Delete a catalogue item and its aliases."""
    with get_connection() as conn:
        row = conn.execute("SELECT name FROM catalog_items WHERE id = ?", (catalog_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Catalogue item not found")
        conn.execute(
            "DELETE FROM item_aliases WHERE LOWER(canonical) = LOWER(?)",
            (row["name"],),
        )
        conn.execute("DELETE FROM catalog_items WHERE id = ?", (catalog_id,))

    await manager.broadcast("catalog_updated")
    await manager.broadcast("aliases_updated")


@app.post("/api/catalog/{source_id}/merge")
async def merge_catalog_item(source_id: int, body: CatalogMergeRequest) -> dict[str, Any]:
    """Merge source catalogue item into target, converting source into an alias."""
    if source_id == body.target_id:
        raise HTTPException(status_code=400, detail="Cannot merge an item into itself")

    now = utc_now_iso()
    with get_connection() as conn:
        source = conn.execute("SELECT * FROM catalog_items WHERE id = ?", (source_id,)).fetchone()
        target = conn.execute("SELECT * FROM catalog_items WHERE id = ?", (body.target_id,)).fetchone()
        if source is None or target is None:
            raise HTTPException(status_code=404, detail="Catalogue item not found")

        merged_fav = 1 if (target["is_favourite"] or source["is_favourite"]) else 0
        merged_pantry = 1 if (target["is_pantry"] or source["is_pantry"]) else 0
        merged_unit = target["freedom_unit"] or source["freedom_unit"]
        merged_grams = target["grams_per_cup"] or source["grams_per_cup"]
        target_name = target["name"].strip()
        source_name = source["name"].strip()

        conn.execute(
            """
            UPDATE catalog_items
            SET is_favourite = ?, is_pantry = ?, freedom_unit = ?, grams_per_cup = ?, updated_at = ?
            WHERE id = ?
            """,
            (merged_fav, merged_pantry, merged_unit, merged_grams, now, body.target_id),
        )

        conn.execute(
            "UPDATE item_aliases SET canonical = ? WHERE LOWER(canonical) = LOWER(?)",
            (target_name, source_name),
        )
        if source_name.lower() != target_name.lower():
            conn.execute(
                """
                INSERT INTO item_aliases (alias, canonical, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(alias) DO UPDATE SET canonical = excluded.canonical
                """,
                (source_name.lower(), target_name, now),
            )

        source_list_items = conn.execute(
            "SELECT id FROM items WHERE checked = 0 AND LOWER(TRIM(name)) = LOWER(?) ORDER BY id ASC",
            (source_name,),
        ).fetchall()
        if source_list_items:
            target_list_row = conn.execute(
                "SELECT id FROM items WHERE checked = 0 AND LOWER(TRIM(name)) = LOWER(?) ORDER BY id ASC LIMIT 1",
                (target_name,),
            ).fetchone()
            target_item_id = target_list_row["id"] if target_list_row else None

            for src_item in source_list_items:
                src_item_id = src_item["id"]
                if target_item_id is None:
                    conn.execute(
                        "UPDATE items SET name = ?, updated_at = ? WHERE id = ?",
                        (target_name, now, src_item_id),
                    )
                    target_item_id = src_item_id
                    continue

                if src_item_id == target_item_id:
                    continue

                src_rows = conn.execute(
                    "SELECT id, source_type, recipe_id, source_label, quantity, unit FROM item_sources WHERE item_id = ?",
                    (src_item_id,),
                ).fetchall()
                for srow in src_rows:
                    sunit = _norm_unit(srow["unit"])
                    if srow["recipe_id"] is None:
                        match = conn.execute(
                            """
                            SELECT id, quantity FROM item_sources
                            WHERE item_id = ? AND source_type = ? AND recipe_id IS NULL
                              AND LOWER(TRIM(COALESCE(unit, ''))) = ?
                            ORDER BY id ASC LIMIT 1
                            """,
                            (target_item_id, srow["source_type"], sunit),
                        ).fetchone()
                    else:
                        match = conn.execute(
                            """
                            SELECT id, quantity FROM item_sources
                            WHERE item_id = ? AND source_type = ? AND recipe_id = ?
                              AND LOWER(TRIM(COALESCE(unit, ''))) = ?
                            ORDER BY id ASC LIMIT 1
                            """,
                            (target_item_id, srow["source_type"], srow["recipe_id"], sunit),
                        ).fetchone()

                    if match is not None:
                        conn.execute(
                            "UPDATE item_sources SET quantity = ? WHERE id = ?",
                            (round(float(match["quantity"]) + float(srow["quantity"]), 4), match["id"]),
                        )
                    else:
                        conn.execute(
                            """
                            INSERT INTO item_sources (item_id, source_type, recipe_id, source_label, quantity, unit)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                target_item_id,
                                srow["source_type"],
                                srow["recipe_id"],
                                srow["source_label"],
                                srow["quantity"],
                                srow["unit"],
                            ),
                        )
                conn.execute("DELETE FROM items WHERE id = ?", (src_item_id,))
            if target_item_id is not None:
                _recalc_item_quantity(conn, target_item_id, now)

        conn.execute("DELETE FROM catalog_items WHERE id = ?", (source_id,))
        merged_row = conn.execute(
            "SELECT * FROM catalog_items WHERE id = ?", (body.target_id,)
        ).fetchone()
        hydrated = _hydrate_catalog_rows(conn, [merged_row])[0]

    await manager.broadcast("catalog_updated")
    await manager.broadcast("aliases_updated")
    await manager.broadcast("items_updated")
    await manager.broadcast("recipes_updated")
    return hydrated


# --- Favourites API (backed by catalog_items.is_favourite) ---


@app.get("/api/favourites")
def list_favourites() -> list[dict[str, Any]]:
    """Return all saved favourite items ordered by name."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, name, default_quantity, default_unit, created_at
            FROM catalog_items
            WHERE is_favourite = 1
            ORDER BY name COLLATE NOCASE ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/favourites", status_code=201)
async def create_favourite(body: FavouriteCreate) -> dict[str, Any]:
    """Mark an item as a favourite in the catalogue."""
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Favourite name cannot be empty")

    now = utc_now_iso()
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id, is_favourite FROM catalog_items WHERE LOWER(name) = LOWER(?)",
            (name,),
        ).fetchone()
        if existing is not None:
            if existing["is_favourite"]:
                raise HTTPException(status_code=409, detail="Favourite already exists")
            conn.execute(
                "UPDATE catalog_items SET is_favourite = 1, updated_at = ? WHERE id = ?",
                (now, existing["id"]),
            )
            fav_id = existing["id"]
        else:
            cursor = conn.execute(
                """
                INSERT INTO catalog_items (name, is_favourite, created_at, updated_at)
                VALUES (?, 1, ?, ?)
                """,
                (name, now, now),
            )
            fav_id = cursor.lastrowid
        row = conn.execute(
            "SELECT id, name, created_at FROM catalog_items WHERE id = ?", (fav_id,)
        ).fetchone()

    await manager.broadcast("favourites_updated")
    await manager.broadcast("catalog_updated")
    return dict(row)


@app.delete("/api/favourites/{favourite_id}", status_code=204)
async def delete_favourite(favourite_id: int) -> None:
    """Unmark a favourite item in the catalogue."""
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE catalog_items SET is_favourite = 0, updated_at = ? WHERE id = ? AND is_favourite = 1",
            (utc_now_iso(), favourite_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Favourite not found")
    await manager.broadcast("favourites_updated")
    await manager.broadcast("catalog_updated")


# --- Recipes API ---


@app.get("/api/recipes")
def list_recipes() -> list[dict[str, Any]]:
    """Return all recipes with their ingredients and dual unit displays."""
    with get_connection() as conn:
        recipe_rows = conn.execute("SELECT * FROM recipes ORDER BY title COLLATE NOCASE ASC").fetchall()
        ingredient_rows = conn.execute(
            "SELECT id, recipe_id, name, quantity, unit, category FROM recipe_ingredients ORDER BY id"
        ).fetchall()

        by_recipe: dict[int, list[dict[str, Any]]] = {}
        for ing in ingredient_rows:
            ing_dict = dict(ing)
            rid = ing_dict.pop("recipe_id")
            by_recipe.setdefault(rid, []).append(ing_dict)

        recipes = []
        for r in recipe_rows:
            recipe = dict(r)
            recipe["is_favourite"] = bool(recipe.get("is_favourite", 0))
            recipe["ingredients"] = by_recipe.get(recipe["id"], [])
            recipes.append(recipe)
        _attach_recipe_ingredient_displays(conn, recipes)
    return recipes


@app.get("/api/recipes/{recipe_id}")
def get_recipe(recipe_id: int) -> dict[str, Any]:
    """Return a single recipe and its ingredients."""
    with get_connection() as conn:
        return _fetch_recipe_with_ingredients(conn, recipe_id)


@app.post("/api/recipes", status_code=201)
async def create_recipe(body: RecipeCreate) -> dict[str, Any]:
    """Create a new recipe with ingredients."""
    clean_title = body.title.strip()
    if not clean_title:
        raise HTTPException(status_code=400, detail="Recipe title cannot be empty")

    now = utc_now_iso()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO recipes (title, servings, prep_time, cook_time, instructions, source_url, tags, is_favourite, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_title,
                body.servings,
                _clean_optional_text(body.prep_time),
                _clean_optional_text(body.cook_time),
                body.instructions,
                _clean_optional_text(body.source_url),
                _clean_optional_text(body.tags),
                1 if body.is_favourite else 0,
                now,
                now,
            ),
        )
        recipe_id = cursor.lastrowid
        if body.ingredients:
            _insert_ingredients(conn, recipe_id, body.ingredients)
        recipe = _fetch_recipe_with_ingredients(conn, recipe_id)

    await manager.broadcast("recipes_updated")
    await manager.broadcast("catalog_updated")
    return recipe


@app.patch("/api/recipes/{recipe_id}")
async def update_recipe(recipe_id: int, body: RecipeUpdate) -> dict[str, Any]:
    """Update a recipe and optionally replace its ingredient list."""
    updates = body.model_dump(exclude_unset=True)
    ingredients = updates.pop("ingredients", None)
    if not updates and ingredients is None:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    if "title" in updates and updates["title"] is not None:
        clean_title = updates["title"].strip()
        if not clean_title:
            raise HTTPException(status_code=400, detail="Recipe title cannot be empty")
        updates["title"] = clean_title
    for field in ("prep_time", "cook_time", "source_url", "tags"):
        if field in updates:
            updates[field] = _clean_optional_text(updates[field])
    if "is_favourite" in updates and updates["is_favourite"] is not None:
        updates["is_favourite"] = 1 if updates["is_favourite"] else 0
    if "is_pantry" in updates and updates["is_pantry"] is not None:
        updates["is_pantry"] = 1 if updates["is_pantry"] else 0

    updated_item_sources = False
    with get_connection() as conn:
        exists = conn.execute("SELECT 1 FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="Recipe not found")

        if updates:
            updates["updated_at"] = utc_now_iso()
            set_clause = ", ".join(f"{col} = ?" for col in updates)
            values = list(updates.values()) + [recipe_id]
            conn.execute(f"UPDATE recipes SET {set_clause} WHERE id = ?", values)
        else:
            conn.execute(
                "UPDATE recipes SET updated_at = ? WHERE id = ?",
                (utc_now_iso(), recipe_id),
            )

        if "title" in updates and updates["title"] is not None:
            src_cursor = conn.execute(
                "UPDATE item_sources SET source_label = ? WHERE recipe_id = ?",
                (updates["title"], recipe_id),
            )
            updated_item_sources = src_cursor.rowcount > 0

        if ingredients is not None:
            conn.execute("DELETE FROM recipe_ingredients WHERE recipe_id = ?", (recipe_id,))
            parsed = [IngredientInput(**ing) if isinstance(ing, dict) else ing for ing in ingredients]
            if parsed:
                _insert_ingredients(conn, recipe_id, parsed)

        recipe = _fetch_recipe_with_ingredients(conn, recipe_id)

    await manager.broadcast("recipes_updated")
    await manager.broadcast("catalog_updated")
    if updated_item_sources:
        await manager.broadcast("items_updated")
    return recipe


@app.delete("/api/recipes/{recipe_id}", status_code=204)
async def delete_recipe(recipe_id: int) -> None:
    """Delete a recipe, remove its items from the shopping list, and broadcast updates."""
    with get_connection() as conn:
        exists = conn.execute("SELECT 1 FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="Recipe not found")
        _remove_recipe_sources(conn, recipe_id)
        conn.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
    await manager.broadcast("recipes_updated")
    await manager.broadcast("items_updated")


@app.post("/api/recipes/{recipe_id}/add-to-list", status_code=201)
async def add_recipe_to_list(recipe_id: int, body: Optional[AddRecipeToListRequest] = None) -> dict[str, int]:
    """Add or merge selected recipe ingredients onto the shopping list, scaled by servings."""
    req = body or AddRecipeToListRequest()

    with get_connection() as conn:
        recipe = _fetch_recipe_with_ingredients(conn, recipe_id)
        ingredients = recipe["ingredients"]
        if req.ingredient_ids is not None:
            allowed = set(req.ingredient_ids)
            ingredients = [ing for ing in ingredients if ing["id"] in allowed]

        scale = (req.servings / recipe["servings"]) if (req.servings and recipe["servings"]) else 1.0
        added = 0
        for ing in ingredients:
            base_qty = ing["quantity"] if (ing["quantity"] is not None and ing["quantity"] > 0) else 1.0
            qty = round(base_qty * scale, 4)
            _add_or_merge_item(
                conn,
                name=ing["name"],
                quantity=qty,
                unit=ing["unit"],
                category=ing["category"],
                notes=None,
                source_type="recipe",
                recipe_id=recipe_id,
                source_label=recipe["title"],
            )
            added += 1

    await manager.broadcast("items_updated")
    return {"added": added}


@app.delete("/api/recipes/{recipe_id}/from-list")
async def remove_recipe_from_list(recipe_id: int) -> dict[str, int]:
    """Remove a recipe's ingredient contributions from the active shopping list."""
    with get_connection() as conn:
        exists = conn.execute("SELECT 1 FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="Recipe not found")
        counts = _remove_recipe_sources(conn, recipe_id)
    await manager.broadcast("items_updated")
    return counts


# --- Aliases API ---


@app.get("/api/aliases")
def list_aliases() -> list[dict[str, Any]]:
    """Return all saved item merge aliases."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM item_aliases ORDER BY alias COLLATE NOCASE ASC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/aliases", status_code=201)
async def create_alias(body: AliasCreate) -> dict[str, Any]:
    """Create an alias rule mapping a variant (lowercase) to a canonical item name."""
    alias = body.alias.strip().lower()
    canonical = body.canonical.strip()
    if not alias or not canonical:
        raise HTTPException(status_code=400, detail="Alias and canonical name cannot be empty")

    now = utc_now_iso()
    with get_connection() as conn:
        _ensure_catalog_item(conn, canonical, now)
        try:
            cursor = conn.execute(
                "INSERT INTO item_aliases (alias, canonical, created_at) VALUES (?, ?, ?)",
                (alias, canonical, now),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Alias already exists") from exc
        row = conn.execute(
            "SELECT * FROM item_aliases WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()

    await manager.broadcast("aliases_updated")
    await manager.broadcast("catalog_updated")
    return dict(row)


@app.post("/api/aliases/bulk", status_code=201)
async def create_aliases_bulk(body: AliasBulkCreate) -> list[dict[str, Any]]:
    """Create multiple alias rules mapped to one canonical item name."""
    canonical = body.canonical.strip()
    if not canonical:
        raise HTTPException(status_code=400, detail="Canonical item name cannot be empty")

    cleaned_aliases: list[str] = []
    seen: set[str] = set()
    for raw in body.aliases:
        val = raw.strip().lower()
        if val and val not in seen:
            seen.add(val)
            cleaned_aliases.append(val)

    if not cleaned_aliases:
        raise HTTPException(status_code=400, detail="Provide at least one non-empty alias")

    now = utc_now_iso()
    created_rows: list[dict[str, Any]] = []
    with get_connection() as conn:
        _ensure_catalog_item(conn, canonical, now)
        for alias in cleaned_aliases:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO item_aliases (alias, canonical, created_at) VALUES (?, ?, ?)",
                (alias, canonical, now),
            )
            if cursor.rowcount > 0:
                row = conn.execute(
                    "SELECT * FROM item_aliases WHERE id = ?", (cursor.lastrowid,)
                ).fetchone()
                if row is not None:
                    created_rows.append(dict(row))

    if not created_rows:
        raise HTTPException(status_code=409, detail="Those aliases already exist")

    await manager.broadcast("aliases_updated")
    await manager.broadcast("catalog_updated")
    return created_rows


@app.delete("/api/aliases/{alias_id}", status_code=204)
async def delete_alias(alias_id: int) -> None:
    """Delete an item merge alias."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM item_aliases WHERE id = ?", (alias_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Alias not found")
    await manager.broadcast("aliases_updated")
    await manager.broadcast("catalog_updated")


async def _prepare_import_context(
    files: list[UploadFile],
) -> tuple[list[tuple[str, Optional[str], bytes]], dict[str, str], dict[str, dict[str, Any]], list[str]]:
    """Read uploaded multipart files and snapshot catalogue/alias lookup maps."""
    uploaded_payloads: list[tuple[str, Optional[str], bytes]] = []
    for upload in files:
        if not upload.filename:
            continue
        raw = await upload.read()
        if not raw:
            continue
        uploaded_payloads.append((upload.filename, upload.content_type, raw))

    with get_connection() as conn:
        alias_map = _load_alias_map(conn)
        catalog_map = _load_catalog_map(conn)
        catalog_names = [
            r["name"].strip()
            for r in conn.execute(
                "SELECT name FROM catalog_items ORDER BY name COLLATE NOCASE ASC"
            ).fetchall()
            if r["name"] and r["name"].strip()
        ]
    return uploaded_payloads, alias_map, catalog_map, catalog_names


@app.post("/api/recipes/import")
async def import_recipe(
    url: Optional[str] = Form(default=None),
    text: Optional[str] = Form(default=None),
    caption_only: bool = Form(default=False),
    target_servings: int = Form(default=DEFAULT_RECIPE_SERVINGS),
    files: list[UploadFile] = File(default=[]),
) -> Any:
    """Extract a structured recipe draft using Gemini without saving to SQLite."""
    uploaded_payloads, alias_map, catalog_map, catalog_names = await _prepare_import_context(files)

    try:
        return await run_recipe_import(
            url=url,
            text=text,
            caption_only=caption_only,
            target_servings=target_servings,
            uploaded_files=uploaded_payloads,
            catalog_names=catalog_names,
            alias_map=alias_map,
            catalog_map=catalog_map,
        )
    except RecipeImportError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "code": exc.code,
                "allow_fallback": exc.allow_fallback,
            },
        )


@app.post("/api/recipes/import/stream")
async def import_recipe_stream(
    url: Optional[str] = Form(default=None),
    text: Optional[str] = Form(default=None),
    caption_only: bool = Form(default=False),
    target_servings: int = Form(default=DEFAULT_RECIPE_SERVINGS),
    files: list[UploadFile] = File(default=[]),
) -> StreamingResponse:
    """Stream NDJSON progress milestones and final extracted recipe draft."""
    uploaded_payloads, alias_map, catalog_map, catalog_names = await _prepare_import_context(files)

    async def event_stream():
        queue: asyncio.Queue[Optional[dict[str, Any]]] = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def on_progress(percent: int, stage: str) -> None:
            payload = {"type": "progress", "percent": percent, "stage": stage}
            try:
                running_loop = asyncio.get_running_loop()
            except RuntimeError:
                running_loop = None
            if running_loop is loop:
                queue.put_nowait(payload)
            else:
                loop.call_soon_threadsafe(queue.put_nowait, payload)

        async def _run_worker() -> None:
            try:
                result = await run_recipe_import(
                    url=url,
                    text=text,
                    caption_only=caption_only,
                    target_servings=target_servings,
                    uploaded_files=uploaded_payloads,
                    catalog_names=catalog_names,
                    alias_map=alias_map,
                    catalog_map=catalog_map,
                    on_progress=on_progress,
                )
                queue.put_nowait({"type": "result", "data": result})
            except RecipeImportError as exc:
                queue.put_nowait(
                    {
                        "type": "error",
                        "status_code": exc.status_code,
                        "detail": exc.detail,
                        "code": exc.code,
                        "allow_fallback": exc.allow_fallback,
                    }
                )
            except Exception as exc:
                queue.put_nowait(
                    {
                        "type": "error",
                        "status_code": 500,
                        "detail": f"Import failed: {exc}",
                        "code": "import_error",
                        "allow_fallback": False,
                    }
                )
            finally:
                queue.put_nowait(None)

        worker = asyncio.create_task(_run_worker())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield json.dumps(item) + "\n"
        finally:
            if not worker.done():
                worker.cancel()

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/system/importer-status")
def get_importer_status() -> dict[str, Any]:
    """Return Gemini configuration status and active yt-dlp/ffmpeg binary details."""
    gemini = get_gemini_config()
    ytdlp = get_installed_version()
    return {
        "gemini_configured": gemini["configured"],
        "gemini_model": gemini["model"],
        "ytdlp_available": ytdlp["available"],
        "ytdlp_version": ytdlp["version"],
        "ytdlp_source": ytdlp["source"],
        "ytdlp_managed_path": ytdlp["managed_path"],
        "ffmpeg_available": ytdlp["ffmpeg_available"],
    }


@app.get("/api/system/ytdlp/check")
async def check_ytdlp_updates() -> dict[str, Any]:
    """Check GitHub Releases for a newer standalone yt-dlp release."""
    try:
        return await check_latest_ytdlp()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not check yt-dlp releases: {exc}") from exc


@app.post("/api/system/ytdlp/update")
async def update_ytdlp() -> dict[str, Any]:
    """Download, SHA-256 verify, and atomically update the managed yt-dlp binary."""
    try:
        return await update_ytdlp_binary()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"yt-dlp update failed: {exc}") from exc


# --- Static Frontend Serving (mounted once frontend/ exists) ---

if FRONTEND_DIR.is_dir():
    @app.get("/")
    def serve_index() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

"""FastAPI backend for RPM-Shop with REST endpoints and WebSocket live sync."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .db import get_connection, init_db, utc_now_iso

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


app = FastAPI(title="RPM-Shop API", lifespan=lifespan)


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
    quantity: Optional[float] = None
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
    ingredients: list[IngredientInput] = Field(default_factory=list)


class RecipeUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    servings: Optional[int] = Field(default=None, ge=1)
    prep_time: Optional[str] = Field(default=None, max_length=50)
    cook_time: Optional[str] = Field(default=None, max_length=50)
    instructions: Optional[str] = None
    source_url: Optional[str] = Field(default=None, max_length=500)
    tags: Optional[str] = Field(default=None, max_length=200)
    ingredients: Optional[list[IngredientInput]] = None


class AddRecipeToListRequest(BaseModel):
    servings: Optional[int] = Field(default=None, ge=1)
    ingredient_ids: Optional[list[int]] = None


# --- Helpers ---


def _row_to_item(row: Any) -> dict[str, Any]:
    """Convert a SQLite item row to a JSON-serializable dict."""
    data = dict(row)
    data["checked"] = bool(data["checked"])
    return data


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
    recipe["ingredients"] = [dict(r) for r in ingredient_rows]
    return recipe


def _insert_ingredients(conn: Any, recipe_id: int, ingredients: list[IngredientInput]) -> None:
    """Insert ingredient rows for a recipe."""
    conn.executemany(
        """
        INSERT INTO recipe_ingredients (recipe_id, name, quantity, unit, category)
        VALUES (?, ?, ?, ?, ?)
        """,
        [(recipe_id, ing.name.strip(), ing.quantity, ing.unit, ing.category) for ing in ingredients],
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
    """Return all shopping list items ordered by checked state then newest first."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM items ORDER BY checked ASC, id DESC"
        ).fetchall()
    return [_row_to_item(r) for r in rows]


@app.post("/api/items", status_code=201)
async def create_item(body: ItemCreate) -> dict[str, Any]:
    """Add a new item to the shopping list and notify connected clients."""
    now = utc_now_iso()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO items (name, quantity, unit, category, notes, checked, recipe_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (body.name.strip(), body.quantity, body.unit, body.category, body.notes, body.recipe_id, now, now),
        )
        row = conn.execute("SELECT * FROM items WHERE id = ?", (cursor.lastrowid,)).fetchone()
    item = _row_to_item(row)
    await manager.broadcast("items_updated")
    return item


@app.patch("/api/items/{item_id}")
async def update_item(item_id: int, body: ItemUpdate) -> dict[str, Any]:
    """Update fields or checked state on an existing shopping list item."""
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()
    if "checked" in updates and updates["checked"] is not None:
        updates["checked"] = 1 if updates["checked"] else 0

    updates["updated_at"] = utc_now_iso()
    set_clause = ", ".join(f"{col} = ?" for col in updates)
    values = list(updates.values()) + [item_id]

    with get_connection() as conn:
        cursor = conn.execute(f"UPDATE items SET {set_clause} WHERE id = ?", values)
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found")
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()

    item = _row_to_item(row)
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


# --- Recipes API ---


@app.get("/api/recipes")
def list_recipes() -> list[dict[str, Any]]:
    """Return all recipes with their ingredients."""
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
        recipe["ingredients"] = by_recipe.get(recipe["id"], [])
        recipes.append(recipe)
    return recipes


@app.get("/api/recipes/{recipe_id}")
def get_recipe(recipe_id: int) -> dict[str, Any]:
    """Return a single recipe and its ingredients."""
    with get_connection() as conn:
        return _fetch_recipe_with_ingredients(conn, recipe_id)


@app.post("/api/recipes", status_code=201)
async def create_recipe(body: RecipeCreate) -> dict[str, Any]:
    """Create a new recipe with ingredients."""
    now = utc_now_iso()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO recipes (title, servings, prep_time, cook_time, instructions, source_url, tags, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                body.title.strip(),
                body.servings,
                body.prep_time,
                body.cook_time,
                body.instructions,
                body.source_url,
                body.tags,
                now,
                now,
            ),
        )
        recipe_id = cursor.lastrowid
        if body.ingredients:
            _insert_ingredients(conn, recipe_id, body.ingredients)
        recipe = _fetch_recipe_with_ingredients(conn, recipe_id)

    await manager.broadcast("recipes_updated")
    return recipe


@app.patch("/api/recipes/{recipe_id}")
async def update_recipe(recipe_id: int, body: RecipeUpdate) -> dict[str, Any]:
    """Update a recipe and optionally replace its ingredient list."""
    updates = body.model_dump(exclude_unset=True)
    ingredients = updates.pop("ingredients", None)
    if not updates and ingredients is None:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    if "title" in updates and updates["title"] is not None:
        updates["title"] = updates["title"].strip()

    with get_connection() as conn:
        exists = conn.execute("SELECT 1 FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="Recipe not found")

        updates["updated_at"] = utc_now_iso()
        set_clause = ", ".join(f"{col} = ?" for col in updates)
        values = list(updates.values()) + [recipe_id]
        conn.execute(f"UPDATE recipes SET {set_clause} WHERE id = ?", values)

        if ingredients is not None:
            conn.execute("DELETE FROM recipe_ingredients WHERE recipe_id = ?", (recipe_id,))
            parsed = [IngredientInput(**ing) if isinstance(ing, dict) else ing for ing in ingredients]
            if parsed:
                _insert_ingredients(conn, recipe_id, parsed)

        recipe = _fetch_recipe_with_ingredients(conn, recipe_id)

    await manager.broadcast("recipes_updated")
    return recipe


@app.delete("/api/recipes/{recipe_id}", status_code=204)
async def delete_recipe(recipe_id: int) -> None:
    """Delete a recipe and its ingredients."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Recipe not found")
    await manager.broadcast("recipes_updated")


@app.post("/api/recipes/{recipe_id}/add-to-list", status_code=201)
async def add_recipe_to_list(recipe_id: int, body: Optional[AddRecipeToListRequest] = None) -> dict[str, int]:
    """Add selected (or all) recipe ingredients to the active shopping list, scaled by servings."""
    req = body or AddRecipeToListRequest()
    now = utc_now_iso()

    with get_connection() as conn:
        recipe = _fetch_recipe_with_ingredients(conn, recipe_id)
        ingredients = recipe["ingredients"]
        if req.ingredient_ids is not None:
            allowed = set(req.ingredient_ids)
            ingredients = [ing for ing in ingredients if ing["id"] in allowed]

        scale = (req.servings / recipe["servings"]) if (req.servings and recipe["servings"]) else 1.0
        rows_to_insert = []
        for ing in ingredients:
            qty = round(ing["quantity"] * scale, 2) if ing["quantity"] is not None else None
            rows_to_insert.append(
                (ing["name"], qty, ing["unit"], ing["category"], recipe["title"], recipe_id, now, now)
            )

        if rows_to_insert:
            conn.executemany(
                """
                INSERT INTO items (name, quantity, unit, category, notes, checked, recipe_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                rows_to_insert,
            )

    await manager.broadcast("items_updated")
    return {"added": len(rows_to_insert)}


# --- Static Frontend Serving (mounted once frontend/ exists) ---

if FRONTEND_DIR.is_dir():
    @app.get("/")
    def serve_index() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

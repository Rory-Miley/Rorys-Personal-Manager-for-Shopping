"""SQLite database connection and schema management for RPM-Shop."""

from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
from typing import Iterator

from .catalog_seed import DEFAULT_CATALOG_ITEMS

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "rpm_shop.db"
DEFAULT_FAVOURITES = ("Cheddar", "Cucumbers", "Bread", "Pasta", "Wheat wraps")
DEFAULT_PANTRY_ITEMS = ("Salt", "Black pepper", "Water")
DEFAULT_CATALOG_UNIT_PREFS = (
    ("Oats", "cup", 100.0),
    ("Flour", "cup", 120.0),
    ("Beef", "lb", None),
)
DEFAULT_ALIASES = (
    ("onions", "Onion"),
    ("cucumber", "Cucumbers"),
    ("tomatoes", "Tomato"),
    ("potatoes", "Potato"),
    ("eggs", "Egg"),
)
DEFAULT_RECIPES = (
    {
        "title": "Pesto Pasta",
        "servings": 2,
        "instructions": "- Boil pasta\n- Add pesto",
        "ingredients": [
            ("Pasta", 200.0, "g", None),
            ("Pesto", 1.0, "jar", None),
        ],
    },
    {
        "title": "Porridge",
        "servings": 2,
        "instructions": (
            "- Combine oats (100g / 1 cup per person) with milk or water in a saucepan\n"
            "- Simmer over low heat for 5 minutes, stirring occasionally\n"
            "- Serve warm with your favourite toppings"
        ),
        "ingredients": [
            ("Oats", 200.0, "g", None),
        ],
    },
)


def get_db_path() -> Path:
    """Return the configured SQLite database path."""
    env_path = os.getenv("RPM_SHOP_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with row factory and foreign keys enabled."""
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create database tables if they do not already exist."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                quantity REAL,
                unit TEXT,
                category TEXT,
                notes TEXT,
                checked INTEGER NOT NULL DEFAULT 0,
                recipe_id INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS recipes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                servings INTEGER NOT NULL DEFAULT 1,
                prep_time TEXT,
                cook_time TEXT,
                instructions TEXT NOT NULL DEFAULT '',
                source_url TEXT,
                tags TEXT,
                is_favourite INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS recipe_ingredients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipe_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                quantity REAL,
                unit TEXT,
                category TEXT,
                FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS favourites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS item_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                source_type TEXT NOT NULL,
                recipe_id INTEGER,
                source_label TEXT NOT NULL,
                quantity REAL NOT NULL DEFAULT 1,
                unit TEXT,
                FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
                FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS item_aliases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alias TEXT NOT NULL UNIQUE COLLATE NOCASE,
                canonical TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS catalog_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                is_favourite INTEGER NOT NULL DEFAULT 0,
                is_pantry INTEGER NOT NULL DEFAULT 0,
                freedom_unit TEXT,
                grams_per_cup REAL,
                default_quantity REAL,
                default_unit TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        recipe_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(recipes)").fetchall()
        }
        if "is_favourite" not in recipe_cols:
            conn.execute(
                "ALTER TABLE recipes ADD COLUMN is_favourite INTEGER NOT NULL DEFAULT 0"
            )

        catalog_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(catalog_items)").fetchall()
        }
        if "default_quantity" not in catalog_cols:
            conn.execute("ALTER TABLE catalog_items ADD COLUMN default_quantity REAL")
        if "default_unit" not in catalog_cols:
            conn.execute("ALTER TABLE catalog_items ADD COLUMN default_unit TEXT")
        if "is_pantry" not in catalog_cols:
            conn.execute(
                "ALTER TABLE catalog_items ADD COLUMN is_pantry INTEGER NOT NULL DEFAULT 0"
            )

        source_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(item_sources)").fetchall()
        }
        if "unit" not in source_cols:
            conn.execute("ALTER TABLE item_sources ADD COLUMN unit TEXT")
            conn.execute(
                """
                UPDATE item_sources
                SET unit = (SELECT i.unit FROM items i WHERE i.id = item_sources.item_id)
                WHERE unit IS NULL
                """
            )

        conn.execute("UPDATE items SET quantity = 1 WHERE quantity IS NULL")
        missing_source_rows = conn.execute(
            """
            SELECT i.id, i.quantity, i.unit, i.recipe_id, r.title AS recipe_title
            FROM items i
            LEFT JOIN recipes r ON r.id = i.recipe_id
            WHERE NOT EXISTS (SELECT 1 FROM item_sources s WHERE s.item_id = i.id)
            """
        ).fetchall()
        for row in missing_source_rows:
            has_recipe = row["recipe_id"] is not None and row["recipe_title"] is not None
            source_type = "recipe" if has_recipe else "manual"
            recipe_id = row["recipe_id"] if has_recipe else None
            source_label = row["recipe_title"] if has_recipe else "Manual"
            qty = row["quantity"] if (row["quantity"] is not None and row["quantity"] > 0) else 1.0
            conn.execute(
                """
                INSERT INTO item_sources (item_id, source_type, recipe_id, source_label, quantity, unit)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (row["id"], source_type, recipe_id, source_label, qty, row["unit"]),
            )

        now = utc_now_iso()
        if conn.execute("SELECT 1 FROM app_meta WHERE key = 'favourites_seeded'").fetchone() is None:
            conn.executemany(
                "INSERT OR IGNORE INTO favourites (name, created_at) VALUES (?, ?)",
                [(name, now) for name in DEFAULT_FAVOURITES],
            )
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('favourites_seeded', '1')")

        if conn.execute("SELECT 1 FROM app_meta WHERE key = 'aliases_seeded'").fetchone() is None:
            conn.executemany(
                "INSERT OR IGNORE INTO item_aliases (alias, canonical, created_at) VALUES (?, ?, ?)",
                [(alias.lower(), canonical, now) for alias, canonical in DEFAULT_ALIASES],
            )
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('aliases_seeded', '1')")

        if conn.execute("SELECT 1 FROM app_meta WHERE key = 'recipes_seeded'").fetchone() is None:
            for recipe in DEFAULT_RECIPES:
                cursor = conn.execute(
                    """
                    INSERT INTO recipes (title, servings, instructions, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (recipe["title"], recipe["servings"], recipe["instructions"], now, now),
                )
                recipe_id = cursor.lastrowid
                conn.executemany(
                    """
                    INSERT INTO recipe_ingredients (recipe_id, name, quantity, unit, category)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [(recipe_id, name, qty, unit, cat) for name, qty, unit, cat in recipe["ingredients"]],
                )
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('recipes_seeded', '1')")

        if conn.execute("SELECT 1 FROM app_meta WHERE key = 'catalog_migrated_favs'").fetchone() is None:
            fav_rows = conn.execute("SELECT name, created_at FROM favourites").fetchall()
            for fav in fav_rows:
                conn.execute(
                    """
                    INSERT INTO catalog_items (name, is_favourite, created_at, updated_at)
                    VALUES (?, 1, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET is_favourite = 1, updated_at = excluded.updated_at
                    """,
                    (fav["name"], fav["created_at"], now),
                )
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('catalog_migrated_favs', '1')")

        seed_names: list[str] = []
        for table, col in (("item_aliases", "canonical"), ("items", "name"), ("recipe_ingredients", "name")):
            rows = conn.execute(f"SELECT DISTINCT {col} AS val FROM {table}").fetchall()
            seed_names.extend(r["val"].strip() for r in rows if r["val"] and r["val"].strip())

        for item_name in seed_names:
            conn.execute(
                """
                INSERT OR IGNORE INTO catalog_items (name, is_favourite, created_at, updated_at)
                VALUES (?, 0, ?, ?)
                """,
                (item_name, now, now),
            )

        if conn.execute("SELECT 1 FROM app_meta WHERE key = 'catalog_units_seeded'").fetchone() is None:
            for item_name, freedom_unit, grams_per_cup in DEFAULT_CATALOG_UNIT_PREFS:
                conn.execute(
                    """
                    INSERT INTO catalog_items (name, is_favourite, freedom_unit, grams_per_cup, created_at, updated_at)
                    VALUES (?, 0, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        freedom_unit = COALESCE(catalog_items.freedom_unit, excluded.freedom_unit),
                        grams_per_cup = COALESCE(catalog_items.grams_per_cup, excluded.grams_per_cup),
                        updated_at = excluded.updated_at
                    """,
                    (item_name, freedom_unit, grams_per_cup, now, now),
                )
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('catalog_units_seeded', '1')")

        if conn.execute("SELECT 1 FROM app_meta WHERE key = 'catalog_top100_seeded'").fetchone() is None:
            for item_name, freedom_unit, grams_per_cup, aliases in DEFAULT_CATALOG_ITEMS:
                conn.execute(
                    """
                    INSERT INTO catalog_items (name, is_favourite, freedom_unit, grams_per_cup, created_at, updated_at)
                    VALUES (?, 0, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        freedom_unit = COALESCE(catalog_items.freedom_unit, excluded.freedom_unit),
                        grams_per_cup = COALESCE(catalog_items.grams_per_cup, excluded.grams_per_cup),
                        updated_at = excluded.updated_at
                    """,
                    (item_name, freedom_unit, grams_per_cup, now, now),
                )
                for alias in aliases:
                    conn.execute(
                        "INSERT OR IGNORE INTO item_aliases (alias, canonical, created_at) VALUES (?, ?, ?)",
                        (alias.strip().lower(), item_name, now),
                    )
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('catalog_top100_seeded', '1')")

        if conn.execute("SELECT 1 FROM app_meta WHERE key = 'catalog_fav_defaults_seeded'").fetchone() is None:
            for item_name, def_qty, def_unit in (("Bread", 1.0, "loaf"), ("Wheat wraps", 1.0, "pack")):
                conn.execute(
                    """
                    UPDATE catalog_items
                    SET default_quantity = COALESCE(default_quantity, ?),
                        default_unit = COALESCE(default_unit, ?),
                        updated_at = ?
                    WHERE LOWER(name) = LOWER(?)
                    """,
                    (def_qty, def_unit, now, item_name),
                )
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('catalog_fav_defaults_seeded', '1')")

        if conn.execute("SELECT 1 FROM app_meta WHERE key = 'pantry_defaults_seeded'").fetchone() is None:
            for item_name in DEFAULT_PANTRY_ITEMS:
                conn.execute(
                    """
                    INSERT INTO catalog_items (name, is_favourite, is_pantry, created_at, updated_at)
                    VALUES (?, 0, 1, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        is_pantry = 1,
                        updated_at = excluded.updated_at
                    """,
                    (item_name, now, now),
                )
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('pantry_defaults_seeded', '1')")

import { useMemo, useState, type FormEvent } from "react";
import { api } from "../api";
import type { Recipe, UnitSystem, UnitsMetadata } from "../types";
import { UnitSelect } from "./UnitSelect";

interface IngredientDraft {
  quantity: string;
  unit: string;
  name: string;
}

interface Props {
  recipes: Recipe[];
  activeRecipeIds?: Set<number>;
  unitSystem: UnitSystem;
  unitsMeta: UnitsMetadata | null;
  onRefresh: () => Promise<void>;
  onAddedToList: () => void;
  onRemoveFromList?: (id: number) => Promise<void>;
}

const emptyIngredient = (): IngredientDraft => ({ quantity: "1", unit: "", name: "" });

function formatQty(qty: number): string {
  return Number.isInteger(qty) ? String(qty) : String(Number(qty.toFixed(2)));
}

export function RecipesView({
  recipes,
  activeRecipeIds,
  unitSystem,
  unitsMeta,
  onRefresh,
  onAddedToList,
  onRemoveFromList,
}: Props) {
  const [showForm, setShowForm] = useState(false);
  const [showSearch, setShowSearch] = useState(false);
  const [search, setSearch] = useState("");
  const [favouritesOnly, setFavouritesOnly] = useState(false);
  const [title, setTitle] = useState("");
  const [servings, setServings] = useState("1");
  const [ingredients, setIngredients] = useState<IngredientDraft[]>([emptyIngredient()]);
  const [instructions, setInstructions] = useState("");
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [modalRecipe, setModalRecipe] = useState<Recipe | null>(null);
  const [modalServings, setModalServings] = useState(1);
  const [selectedIngredientIds, setSelectedIngredientIds] = useState<Set<number>>(new Set());
  const [submittingModal, setSubmittingModal] = useState(false);

  const filteredRecipes = useMemo(() => {
    const q = search.trim().toLowerCase();
    return recipes.filter((recipe) => {
      if (favouritesOnly && !recipe.is_favourite) return false;
      if (!q) return true;
      return (
        recipe.title.toLowerCase().includes(q) ||
        (recipe.tags ?? "").toLowerCase().includes(q) ||
        recipe.ingredients.some((ing) => ing.name.toLowerCase().includes(q))
      );
    });
  }, [recipes, favouritesOnly, search]);

  const updateIngredient = (index: number, patch: Partial<IngredientDraft>) => {
    setIngredients((prev) =>
      prev.map((row, idx) => (idx === index ? { ...row, ...patch } : row))
    );
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;

    const parsedIngredients = ingredients
      .map((row) => ({
        name: row.name.trim(),
        quantity: row.quantity.trim() ? Number(row.quantity) : 1,
        unit: row.unit || null,
      }))
      .filter((row) => row.name.length > 0)
      .map((row) => ({
        ...row,
        quantity: !Number.isNaN(row.quantity) && row.quantity > 0 ? row.quantity : 1,
      }));

    await api.createRecipe({
      title: title.trim(),
      servings: Math.max(1, Number(servings) || 1),
      instructions: instructions.trim(),
      ingredients: parsedIngredients,
    });

    setTitle("");
    setServings("1");
    setIngredients([emptyIngredient()]);
    setInstructions("");
    setShowForm(false);
    await onRefresh();
  };

  const handleAddToList = (recipe: Recipe) => {
    setModalRecipe(recipe);
    setModalServings(Math.max(1, recipe.servings));
    setSelectedIngredientIds(new Set(recipe.ingredients.map((i) => i.id)));
  };

  const handleToggleIngredient = (id: number) => {
    setSelectedIngredientIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const handleConfirmAddToList = async () => {
    if (!modalRecipe || selectedIngredientIds.size === 0 || submittingModal) return;
    setSubmittingModal(true);
    try {
      await api.addRecipeToList(modalRecipe.id, {
        servings: modalServings,
        ingredient_ids: Array.from(selectedIngredientIds),
      });
      setModalRecipe(null);
      onAddedToList();
    } finally {
      setSubmittingModal(false);
    }
  };

  const handleToggleSearch = () => {
    if (showSearch) {
      setShowSearch(false);
      setSearch("");
    } else {
      setShowSearch(true);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
          Recipes ({filteredRecipes.length})
        </h2>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handleToggleSearch}
            aria-label="Search recipes"
            aria-pressed={showSearch}
            className={`rounded-xl px-2.5 py-2 text-sm ring-1 transition active:scale-95 ${
              showSearch || search.trim()
                ? "bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800"
                : "bg-white text-zinc-700 ring-zinc-200 dark:bg-zinc-900 dark:text-zinc-200 dark:ring-zinc-800"
            }`}
          >
            🔍
          </button>
          <button
            type="button"
            onClick={() => setFavouritesOnly((v) => !v)}
            aria-pressed={favouritesOnly}
            className={`rounded-xl px-3 py-2 text-xs font-semibold ring-1 transition active:scale-95 ${
              favouritesOnly
                ? "bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800"
                : "bg-white text-zinc-700 ring-zinc-200 dark:bg-zinc-900 dark:text-zinc-200 dark:ring-zinc-800"
            }`}
          >
            ⭐ Favourites
          </button>
          <button
            type="button"
            onClick={() => setShowForm((v) => !v)}
            className="rounded-xl bg-emerald-600 px-3.5 py-2 text-sm font-medium text-white active:scale-95"
          >
            {showForm ? "Cancel" : "+ New"}
          </button>
        </div>
      </div>

      {showSearch && (
        <div className="rounded-2xl bg-white p-2.5 shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800">
          <input
            type="search"
            autoFocus
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search recipes or ingredients..."
            className="w-full rounded-xl bg-zinc-100 px-3.5 py-2 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
        </div>
      )}

      {showForm && (
        <form
          onSubmit={handleCreate}
          className="space-y-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800"
        >
          <div className="flex gap-2">
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Recipe title..."
              className="min-w-0 flex-1 rounded-xl bg-zinc-100 px-3 py-2 text-base outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
            />
            <input
              type="number"
              min={1}
              value={servings}
              onChange={(e) => setServings(e.target.value)}
              placeholder="Servings"
              className="w-20 rounded-xl bg-zinc-100 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
            />
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                Ingredients
              </span>
              <button
                type="button"
                onClick={() => setIngredients((prev) => [...prev, emptyIngredient()])}
                className="text-xs font-semibold text-emerald-600 hover:underline dark:text-emerald-400"
              >
                + Add ingredient
              </button>
            </div>
            {ingredients.map((ing, index) => (
              <div key={index} className="flex gap-1.5">
                <input
                  type="number"
                  step="any"
                  min="0.01"
                  value={ing.quantity}
                  onChange={(e) => updateIngredient(index, { quantity: e.target.value })}
                  placeholder="Qty"
                  className="w-16 rounded-xl bg-zinc-100 px-2.5 py-2 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
                />
                <UnitSelect
                  value={ing.unit}
                  onChange={(val) => updateIngredient(index, { unit: val })}
                  unitsMeta={unitsMeta}
                  unitSystem={unitSystem}
                  emptyLabel="Unit"
                  className="w-24 rounded-xl bg-zinc-100 px-2 py-2 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
                />
                <input
                  type="text"
                  value={ing.name}
                  onChange={(e) => updateIngredient(index, { name: e.target.value })}
                  placeholder="Ingredient name..."
                  className="min-w-0 flex-1 rounded-xl bg-zinc-100 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
                />
                {ingredients.length > 1 && (
                  <button
                    type="button"
                    onClick={() =>
                      setIngredients((prev) => prev.filter((_, idx) => idx !== index))
                    }
                    aria-label="Remove ingredient row"
                    className="rounded-lg px-2 text-xs text-zinc-400 hover:text-red-500"
                  >
                    ✕
                  </button>
                )}
              </div>
            ))}
          </div>

          <textarea
            rows={3}
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            placeholder="Instructions (e.g., - Boil pasta)..."
            className="w-full rounded-xl bg-zinc-100 p-3 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
          <button
            type="submit"
            disabled={!title.trim()}
            className="w-full rounded-xl bg-emerald-600 py-2.5 font-medium text-white active:scale-95 disabled:opacity-40"
          >
            Save Recipe
          </button>
        </form>
      )}

      {filteredRecipes.length === 0 ? (
        <p className="py-12 text-center text-sm text-zinc-500 dark:text-zinc-400">
          {recipes.length === 0
            ? 'No recipes yet. Tap "+ New" to add your first one.'
            : favouritesOnly && !search.trim()
              ? "No favourited recipes yet. Expand a recipe to favourite it."
              : "No recipes match your search."}
        </p>
      ) : (
        <ul className="space-y-3">
          {filteredRecipes.map((recipe) => {
            const expanded = expandedId === recipe.id;
            const onList = activeRecipeIds?.has(recipe.id) ?? false;
            return (
              <li
                key={recipe.id}
                className={`rounded-2xl p-4 shadow-sm ring-1 transition ${
                  recipe.is_favourite
                    ? "bg-emerald-50 text-emerald-950 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-100 dark:ring-emerald-800"
                    : "bg-white text-zinc-900 ring-zinc-200 dark:bg-zinc-900 dark:text-zinc-100 dark:ring-zinc-800"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => setExpandedId(expanded ? null : recipe.id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold">
                        {recipe.is_favourite ? "⭐ " : ""}
                        {recipe.title}
                      </span>
                      {onList && (
                        <span className="rounded-full bg-emerald-600/15 px-2 py-0.5 text-[11px] font-medium text-emerald-800 dark:bg-emerald-400/20 dark:text-emerald-200">
                          On List
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 text-xs opacity-70">
                      {recipe.servings} {recipe.servings === 1 ? "serving" : "servings"} ·{" "}
                      {recipe.ingredients.length} ingredients
                    </div>
                  </button>
                  <div className="flex shrink-0 items-center gap-1.5">
                    {onList && onRemoveFromList && (
                      <button
                        type="button"
                        onClick={() => void onRemoveFromList(recipe.id)}
                        className="rounded-xl bg-black/5 px-2.5 py-1.5 text-xs font-medium active:scale-95 dark:bg-white/10"
                      >
                        Remove
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleAddToList(recipe)}
                      className="rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white active:scale-95"
                    >
                      + To List
                    </button>
                  </div>
                </div>

                {expanded && (
                  <div className="mt-3 space-y-3 border-t border-black/10 pt-3 text-sm dark:border-white/10">
                    {recipe.ingredients.length > 0 && (
                      <ul className="list-disc space-y-1 pl-5 opacity-90">
                        {recipe.ingredients.map((ing) => {
                          const disp =
                            unitSystem === "freedoms"
                              ? ing.display_freedoms
                              : ing.display_metric;
                          const qtyLabel = disp ? formatQty(disp.quantity) : ing.quantity;
                          const unitLabel = disp ? disp.unit : ing.unit;
                          return (
                            <li key={ing.id}>
                              {[qtyLabel, unitLabel, ing.name].filter(Boolean).join(" ")}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                    {recipe.instructions && (
                      <p className="whitespace-pre-line opacity-80">
                        {recipe.instructions}
                      </p>
                    )}
                    <div className="flex items-center justify-between pt-1">
                      <button
                        type="button"
                        onClick={async () => {
                          await api.toggleRecipeFavourite(recipe.id, !recipe.is_favourite);
                          await onRefresh();
                        }}
                        className={`rounded-full px-3 py-1 text-xs font-semibold ring-1 transition active:scale-95 ${
                          recipe.is_favourite
                            ? "bg-emerald-600 text-white ring-emerald-600"
                            : "bg-zinc-100 text-zinc-700 ring-zinc-300 dark:bg-zinc-800 dark:text-zinc-200 dark:ring-zinc-700"
                        }`}
                      >
                        {recipe.is_favourite ? "⭐ Favourite" : "Set Favourite"}
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          await api.deleteRecipe(recipe.id);
                          await onRefresh();
                        }}
                        className="text-xs text-red-600 hover:underline dark:text-red-400"
                      >
                        Delete recipe
                      </button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {modalRecipe && (
        <div
          onClick={() => !submittingModal && setModalRecipe(null)}
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-3 backdrop-blur-xs sm:items-center"
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label={`Add ${modalRecipe.title} ingredients to list`}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md space-y-4 rounded-2xl bg-white p-4 shadow-xl ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="text-base font-bold leading-snug">{modalRecipe.title}</h3>
                <p className="text-xs text-zinc-500 dark:text-zinc-400">
                  Uncheck anything you already have before adding to your list.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setModalRecipe(null)}
                aria-label="Close"
                className="rounded-lg px-2 py-1 text-sm text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200"
              >
                ✕
              </button>
            </div>

            <div className="flex items-center justify-between rounded-xl bg-zinc-100 px-3 py-2 dark:bg-zinc-800">
              <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                Servings
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={modalServings <= 1}
                  onClick={() => setModalServings((s) => Math.max(1, s - 1))}
                  aria-label="Decrease servings"
                  className="flex h-7 w-7 items-center justify-center rounded-lg bg-white text-sm font-bold shadow-xs active:scale-90 disabled:opacity-30 dark:bg-zinc-700"
                >
                  −
                </button>
                <span className="min-w-[1.5rem] text-center text-sm font-semibold tabular-nums">
                  {modalServings}
                </span>
                <button
                  type="button"
                  onClick={() => setModalServings((s) => s + 1)}
                  aria-label="Increase servings"
                  className="flex h-7 w-7 items-center justify-center rounded-lg bg-white text-sm font-bold text-emerald-600 shadow-xs active:scale-90 dark:bg-zinc-700 dark:text-emerald-400"
                >
                  +
                </button>
              </div>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between px-1">
                <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                  Select ingredients ({selectedIngredientIds.size}/{modalRecipe.ingredients.length})
                </span>
                {modalRecipe.ingredients.length > 0 && (
                  <button
                    type="button"
                    onClick={() => {
                      if (selectedIngredientIds.size === modalRecipe.ingredients.length) {
                        setSelectedIngredientIds(new Set());
                      } else {
                        setSelectedIngredientIds(
                          new Set(modalRecipe.ingredients.map((i) => i.id))
                        );
                      }
                    }}
                    className="text-xs font-semibold text-emerald-600 hover:underline dark:text-emerald-400"
                  >
                    {selectedIngredientIds.size === modalRecipe.ingredients.length
                      ? "None"
                      : "Select all"}
                  </button>
                )}
              </div>

              {modalRecipe.ingredients.length === 0 ? (
                <p className="py-4 text-center text-sm text-zinc-500 dark:text-zinc-400">
                  This recipe has no ingredients yet.
                </p>
              ) : (
                <ul className="max-h-72 space-y-1.5 overflow-y-auto pr-0.5">
                  {modalRecipe.ingredients.map((ing) => {
                    const checked = selectedIngredientIds.has(ing.id);
                    const scale = modalServings / Math.max(1, modalRecipe.servings);
                    const disp =
                      unitSystem === "freedoms" ? ing.display_freedoms : ing.display_metric;
                    const baseQty = disp ? disp.quantity : (ing.quantity ?? 1);
                    const scaledQty = formatQty(Number((baseQty * scale).toFixed(2)));
                    const unitLabel = disp ? disp.unit : ing.unit;
                    return (
                      <li key={ing.id}>
                        <button
                          type="button"
                          onClick={() => handleToggleIngredient(ing.id)}
                          className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm ring-1 transition active:scale-[0.99] ${
                            checked
                              ? "bg-emerald-50/70 text-zinc-900 ring-emerald-200 dark:bg-emerald-950/40 dark:text-zinc-100 dark:ring-emerald-800"
                              : "bg-zinc-50 text-zinc-400 line-through opacity-60 ring-zinc-200 dark:bg-zinc-800/50 dark:ring-zinc-800"
                          }`}
                        >
                          <span
                            className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md text-xs font-bold ${
                              checked
                                ? "bg-emerald-600 text-white"
                                : "border-2 border-zinc-300 dark:border-zinc-600"
                            }`}
                          >
                            {checked ? "✓" : ""}
                          </span>
                          <span className="min-w-0 flex-1 font-medium">{ing.name}</span>
                          <span className="shrink-0 text-xs tabular-nums opacity-75">
                            {[scaledQty, unitLabel].filter(Boolean).join(" ")}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            <div className="flex gap-2 pt-1">
              <button
                type="button"
                disabled={submittingModal}
                onClick={() => setModalRecipe(null)}
                className="flex-1 rounded-xl bg-zinc-100 py-2.5 text-sm font-medium text-zinc-700 active:scale-95 dark:bg-zinc-800 dark:text-zinc-200"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={selectedIngredientIds.size === 0 || submittingModal}
                onClick={() => void handleConfirmAddToList()}
                className="flex-1 rounded-xl bg-emerald-600 py-2.5 text-sm font-semibold text-white active:scale-95 disabled:opacity-40"
              >
                Add {selectedIngredientIds.size}{" "}
                {selectedIngredientIds.size === 1 ? "item" : "items"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

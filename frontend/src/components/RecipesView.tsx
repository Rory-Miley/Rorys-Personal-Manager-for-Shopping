import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { Recipe } from "../types";

interface Props {
  recipes: Recipe[];
  onRefresh: () => Promise<void>;
  onAddedToList: () => void;
}

export function RecipesView({ recipes, onRefresh, onAddedToList }: Props) {
  const [showForm, setShowForm] = useState(false);
  const [title, setTitle] = useState("");
  const [servings, setServings] = useState("2");
  const [ingredientsText, setIngredientsText] = useState("");
  const [instructions, setInstructions] = useState("");
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;

    const ingredients = ingredientsText
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean)
      .map((name) => ({ name }));

    await api.createRecipe({
      title: title.trim(),
      servings: Math.max(1, Number(servings) || 2),
      instructions: instructions.trim(),
      ingredients,
    });

    setTitle("");
    setServings("2");
    setIngredientsText("");
    setInstructions("");
    setShowForm(false);
    await onRefresh();
  };

  const handleAddToList = async (recipe: Recipe) => {
    await api.addRecipeToList(recipe.id);
    onAddedToList();
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
          Saved Recipes ({recipes.length})
        </h2>
        <button
          type="button"
          onClick={() => setShowForm((v) => !v)}
          className="rounded-xl bg-emerald-600 px-3.5 py-2 text-sm font-medium text-white active:scale-95"
        >
          {showForm ? "Cancel" : "+ New Recipe"}
        </button>
      </div>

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
          <textarea
            rows={4}
            value={ingredientsText}
            onChange={(e) => setIngredientsText(e.target.value)}
            placeholder="Ingredients (one per line)..."
            className="w-full rounded-xl bg-zinc-100 p-3 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
          <textarea
            rows={3}
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            placeholder="Instructions (optional)..."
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

      {recipes.length === 0 ? (
        <p className="py-12 text-center text-sm text-zinc-500 dark:text-zinc-400">
          No recipes yet. Tap &ldquo;+ New Recipe&rdquo; to add your first one.
        </p>
      ) : (
        <ul className="space-y-3">
          {recipes.map((recipe) => {
            const expanded = expandedId === recipe.id;
            return (
              <li
                key={recipe.id}
                className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800"
              >
                <div className="flex items-start justify-between gap-3">
                  <button
                    type="button"
                    onClick={() => setExpandedId(expanded ? null : recipe.id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="font-semibold">{recipe.title}</div>
                    <div className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                      {recipe.servings} servings · {recipe.ingredients.length} ingredients
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleAddToList(recipe)}
                    className="shrink-0 rounded-xl bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 active:scale-95 dark:bg-emerald-950 dark:text-emerald-300"
                  >
                    + To List
                  </button>
                </div>

                {expanded && (
                  <div className="mt-3 space-y-2 border-t border-zinc-200 pt-3 text-sm dark:border-zinc-800">
                    {recipe.ingredients.length > 0 && (
                      <ul className="list-disc space-y-1 pl-5 text-zinc-700 dark:text-zinc-300">
                        {recipe.ingredients.map((ing) => (
                          <li key={ing.id}>
                            {[ing.quantity, ing.unit, ing.name].filter(Boolean).join(" ")}
                          </li>
                        ))}
                      </ul>
                    )}
                    {recipe.instructions && (
                      <p className="whitespace-pre-line text-zinc-600 dark:text-zinc-400">
                        {recipe.instructions}
                      </p>
                    )}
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
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

export interface ShoppingItem {
  id: number;
  name: string;
  quantity: number | null;
  unit: string | null;
  category: string | null;
  notes: string | null;
  checked: boolean;
  recipe_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface ItemCreate {
  name: string;
  quantity?: number | null;
  unit?: string | null;
  category?: string | null;
  notes?: string | null;
}

export interface RecipeIngredient {
  id: number;
  name: string;
  quantity: number | null;
  unit: string | null;
  category: string | null;
}

export interface Recipe {
  id: number;
  title: string;
  servings: number;
  prep_time: string | null;
  cook_time: string | null;
  instructions: string;
  source_url: string | null;
  tags: string | null;
  created_at: string;
  updated_at: string;
  ingredients: RecipeIngredient[];
}

export interface RecipeCreate {
  title: string;
  servings: number;
  prep_time?: string | null;
  cook_time?: string | null;
  instructions: string;
  tags?: string | null;
  ingredients: Array<{
    name: string;
    quantity?: number | null;
    unit?: string | null;
    category?: string | null;
  }>;
}

export type SyncEvent = "items_updated" | "recipes_updated";

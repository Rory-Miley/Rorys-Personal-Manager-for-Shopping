export type UnitSystem = "metric" | "freedoms";

export interface ItemUnitTotal {
  quantity: number;
  unit: string | null;
}

export interface UnitsMetadata {
  mass_metric: string[];
  mass_freedoms: string[];
  volume_metric: string[];
  volume_freedoms: string[];
  packaging: string[];
  convertible_units: string[];
  mass_to_grams: Record<string, number>;
  volume_to_ml: Record<string, number>;
}

export interface ItemSource {
  id: number;
  source_type: "manual" | "recipe";
  recipe_id: number | null;
  source_label: string;
  quantity: number;
  unit: string | null;
  display_metric: ItemUnitTotal;
  display_freedoms: ItemUnitTotal;
}

export interface ShoppingItem {
  id: number;
  name: string;
  quantity: number;
  unit: string | null;
  category: string | null;
  notes: string | null;
  checked: boolean;
  recipe_id: number | null;
  created_at: string;
  updated_at: string;
  sources: ItemSource[];
  totals: ItemUnitTotal[];
  totals_metric: ItemUnitTotal[];
  totals_freedoms: ItemUnitTotal[];
}

export interface ItemCreate {
  name: string;
  quantity?: number | null;
  unit?: string | null;
  category?: string | null;
  notes?: string | null;
}

export interface FavouriteItem {
  id: number;
  name: string;
  default_quantity: number | null;
  default_unit: string | null;
  created_at: string;
}

export interface ItemAlias {
  id: number;
  alias: string;
  canonical: string;
  created_at: string;
}

export interface CatalogItem {
  id: number;
  name: string;
  is_favourite: boolean;
  freedom_unit: string | null;
  grams_per_cup: number | null;
  default_quantity: number | null;
  default_unit: string | null;
  created_at: string;
  updated_at: string;
  aliases: ItemAlias[];
}

export interface RecipeIngredient {
  id: number;
  name: string;
  quantity: number | null;
  unit: string | null;
  category: string | null;
  display_metric: ItemUnitTotal;
  display_freedoms: ItemUnitTotal;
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
  is_favourite: boolean;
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
  source_url?: string | null;
  tags?: string | null;
  ingredients: Array<{
    name: string;
    quantity?: number | null;
    unit?: string | null;
    category?: string | null;
  }>;
}

export interface RecipeUpdate {
  title?: string;
  servings?: number;
  prep_time?: string | null;
  cook_time?: string | null;
  instructions?: string;
  source_url?: string | null;
  tags?: string | null;
  is_favourite?: boolean;
  ingredients?: Array<{
    name: string;
    quantity?: number | null;
    unit?: string | null;
    category?: string | null;
  }>;
}

export type SyncEvent =
  | "items_updated"
  | "recipes_updated"
  | "favourites_updated"
  | "aliases_updated"
  | "catalog_updated";

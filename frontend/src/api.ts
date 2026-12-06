import { enqueueMutation } from "./offline";
import type {
  CatalogItem,
  FavouriteItem,
  ItemAlias,
  ItemCreate,
  Recipe,
  RecipeCreate,
  RecipeUpdate,
  ShoppingItem,
  SyncEvent,
  UnitSystem,
  UnitsMetadata,
} from "./types";

function isOfflineError(err: unknown): boolean {
  if (typeof navigator !== "undefined" && !navigator.onLine) return true;
  return err instanceof TypeError;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  });
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${await res.text()}`);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

async function mutateOrQueue<T>(
  path: string,
  method: "POST" | "PATCH" | "DELETE",
  body?: unknown
): Promise<{ queued: boolean; data?: T }> {
  const rawBody = body !== undefined ? JSON.stringify(body) : undefined;
  if (typeof navigator !== "undefined" && !navigator.onLine) {
    await enqueueMutation({ path, method, body: rawBody });
    return { queued: true };
  }
  try {
    const data = await request<T>(path, { method, body: rawBody });
    return { queued: false, data };
  } catch (err) {
    if (isOfflineError(err)) {
      await enqueueMutation({ path, method, body: rawBody });
      return { queued: true };
    }
    throw err;
  }
}

export const api = {
  getUnits: () => request<UnitsMetadata>("/api/units"),

  listItems: () => request<ShoppingItem[]>("/api/items"),
  createItem: (body: ItemCreate) =>
    mutateOrQueue<ShoppingItem>("/api/items", "POST", body),
  toggleItem: (id: number, checked: boolean) =>
    mutateOrQueue<ShoppingItem>(`/api/items/${id}`, "PATCH", { checked }),
  stepItemQuantity: (id: number, stepDelta: number, unitSystem: UnitSystem) =>
    mutateOrQueue<ShoppingItem>(`/api/items/${id}`, "PATCH", {
      step_delta: stepDelta,
      unit_system: unitSystem,
    }),
  deleteItem: (id: number) =>
    mutateOrQueue<void>(`/api/items/${id}`, "DELETE"),
  deleteItemSource: (itemId: number, sourceId: number) =>
    mutateOrQueue<{ deleted_item: boolean; item: ShoppingItem | null }>(
      `/api/items/${itemId}/sources/${sourceId}`,
      "DELETE"
    ),
  clearChecked: () =>
    mutateOrQueue<{ deleted: number }>("/api/items/checked", "DELETE"),

  listCatalog: () => request<CatalogItem[]>("/api/catalog"),
  createCatalogItem: (body: {
    name: string;
    is_favourite?: boolean;
    freedom_unit?: string | null;
    grams_per_cup?: number | null;
    default_quantity?: number | null;
    default_unit?: string | null;
    aliases?: string[];
  }) =>
    request<CatalogItem>("/api/catalog", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateCatalogItem: (
    id: number,
    patch: {
      is_favourite?: boolean;
      freedom_unit?: string | null;
      grams_per_cup?: number | null;
      default_quantity?: number | null;
      default_unit?: string | null;
    }
  ) =>
    request<CatalogItem>(`/api/catalog/${id}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  deleteCatalogItem: (id: number) =>
    request<void>(`/api/catalog/${id}`, { method: "DELETE" }),
  mergeCatalogItem: (sourceId: number, targetId: number) =>
    request<CatalogItem>(`/api/catalog/${sourceId}/merge`, {
      method: "POST",
      body: JSON.stringify({ target_id: targetId }),
    }),

  listFavourites: () => request<FavouriteItem[]>("/api/favourites"),
  createFavourite: (name: string) =>
    request<FavouriteItem>("/api/favourites", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  deleteFavourite: (id: number) =>
    request<void>(`/api/favourites/${id}`, { method: "DELETE" }),

  listAliases: () => request<ItemAlias[]>("/api/aliases"),
  createAlias: (alias: string, canonical: string) =>
    request<ItemAlias>("/api/aliases", {
      method: "POST",
      body: JSON.stringify({ alias, canonical }),
    }),
  createAliasesBulk: (canonical: string, aliases: string[]) =>
    request<ItemAlias[]>("/api/aliases/bulk", {
      method: "POST",
      body: JSON.stringify({ canonical, aliases }),
    }),
  deleteAlias: (id: number) => request<void>(`/api/aliases/${id}`, { method: "DELETE" }),

  listRecipes: () => request<Recipe[]>("/api/recipes"),
  createRecipe: (body: RecipeCreate) =>
    request<Recipe>("/api/recipes", { method: "POST", body: JSON.stringify(body) }),
  updateRecipe: (id: number, body: RecipeUpdate) =>
    request<Recipe>(`/api/recipes/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  toggleRecipeFavourite: (id: number, isFavourite: boolean) =>
    request<Recipe>(`/api/recipes/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_favourite: isFavourite }),
    }),
  deleteRecipe: (id: number) => request<void>(`/api/recipes/${id}`, { method: "DELETE" }),
  addRecipeToList: (
    id: number,
    options?: { servings?: number; ingredient_ids?: number[] }
  ) =>
    request<{ added: number }>(`/api/recipes/${id}/add-to-list`, {
      method: "POST",
      body: JSON.stringify(options ?? {}),
    }),
  removeRecipeFromList: (id: number) =>
    request<{ removed_items: number; updated_items: number }>(`/api/recipes/${id}/from-list`, {
      method: "DELETE",
    }),
};

export function connectSyncSocket(
  onEvent: (event: SyncEvent) => void,
  onStatus: (connected: boolean) => void
): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let retryTimer: number | undefined;

  const connect = () => {
    if (closed) return;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

    ws.onopen = () => onStatus(true);
    ws.onmessage = (msg) => {
      try {
        const data = JSON.parse(msg.data) as { event?: SyncEvent };
        if (data.event) onEvent(data.event);
      } catch {
        // Ignore malformed frames
      }
    };
    ws.onclose = () => {
      onStatus(false);
      if (!closed) {
        retryTimer = window.setTimeout(connect, 2500);
      }
    };
    ws.onerror = () => ws?.close();
  };

  connect();

  return () => {
    closed = true;
    if (retryTimer) window.clearTimeout(retryTimer);
    ws?.close();
  };
}

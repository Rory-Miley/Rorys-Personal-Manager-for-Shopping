import { enqueueMutation } from "./offline";
import type {
  CatalogItem,
  FavouriteItem,
  ImporterStatus,
  ItemAlias,
  ItemCreate,
  Recipe,
  RecipeCreate,
  RecipeImportResult,
  RecipeUpdate,
  ShoppingItem,
  SyncEvent,
  UnitSystem,
  UnitsMetadata,
  YtdlpCheckResult,
  YtdlpUpdateResult,
} from "./types";

export class ImportApiError extends Error {
  status: number;
  code: string;
  allowFallback: boolean;

  constructor(message: string, status: number, code: string, allowFallback: boolean) {
    super(message);
    this.name = "ImportApiError";
    this.status = status;
    this.code = code;
    this.allowFallback = allowFallback;
  }
}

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

async function parseImportErrorResponse(res: Response): Promise<ImportApiError> {
  const rawText = await res.text();
  try {
    const parsed = JSON.parse(rawText) as {
      detail?: string;
      code?: string;
      allow_fallback?: boolean;
    };
    return new ImportApiError(
      parsed.detail || `Import failed (${res.status})`,
      res.status,
      parsed.code || "import_error",
      Boolean(parsed.allow_fallback)
    );
  } catch {
    return new ImportApiError(
      rawText || `Import failed (${res.status})`,
      res.status,
      "import_error",
      false
    );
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
    is_pantry?: boolean;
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
      is_pantry?: boolean;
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
  importRecipe: async (formData: FormData): Promise<RecipeImportResult> => {
    const res = await fetch("/api/recipes/import", {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      throw await parseImportErrorResponse(res);
    }
    return res.json() as Promise<RecipeImportResult>;
  },
  importRecipeStream: async (
    formData: FormData,
    onProgress: (percent: number, stage: string) => void
  ): Promise<RecipeImportResult> => {
    const res = await fetch("/api/recipes/import/stream", {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      throw await parseImportErrorResponse(res);
    }
    if (!res.body) {
      return api.importRecipe(formData);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult: RecipeImportResult | null = null;

    const handleLine = (rawLine: string) => {
      const trimmed = rawLine.trim();
      if (!trimmed) return;
      const evt = JSON.parse(trimmed) as
        | { type: "progress"; percent: number; stage: string }
        | {
            type: "error";
            status_code?: number;
            detail?: string;
            code?: string;
            allow_fallback?: boolean;
          }
        | { type: "result"; data: RecipeImportResult };

      if (evt.type === "progress") {
        onProgress(evt.percent, evt.stage);
      } else if (evt.type === "error") {
        throw new ImportApiError(
          evt.detail || "Import failed",
          evt.status_code ?? 422,
          evt.code || "import_error",
          Boolean(evt.allow_fallback)
        );
      } else if (evt.type === "result") {
        finalResult = evt.data;
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (value) {
        buffer += decoder.decode(value, { stream: !done });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";
        for (const line of lines) {
          handleLine(line);
        }
      }
      if (done) break;
    }

    buffer += decoder.decode();
    if (buffer.trim()) {
      handleLine(buffer);
    }

    if (!finalResult) {
      throw new ImportApiError(
        "Import stream ended without a result.",
        500,
        "import_error",
        false
      );
    }
    return finalResult;
  },

  getImporterStatus: () => request<ImporterStatus>("/api/system/importer-status"),
  checkYtdlpUpdate: () => request<YtdlpCheckResult>("/api/system/ytdlp/check"),
  updateYtdlp: () =>
    request<YtdlpUpdateResult>("/api/system/ytdlp/update", {
      method: "POST",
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

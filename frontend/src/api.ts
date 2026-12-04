import type { ItemCreate, Recipe, RecipeCreate, ShoppingItem, SyncEvent } from "./types";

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

export const api = {
  listItems: () => request<ShoppingItem[]>("/api/items"),
  createItem: (body: ItemCreate) =>
    request<ShoppingItem>("/api/items", { method: "POST", body: JSON.stringify(body) }),
  toggleItem: (id: number, checked: boolean) =>
    request<ShoppingItem>(`/api/items/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ checked }),
    }),
  deleteItem: (id: number) => request<void>(`/api/items/${id}`, { method: "DELETE" }),
  clearChecked: () => request<{ deleted: number }>("/api/items/checked", { method: "DELETE" }),

  listRecipes: () => request<Recipe[]>("/api/recipes"),
  createRecipe: (body: RecipeCreate) =>
    request<Recipe>("/api/recipes", { method: "POST", body: JSON.stringify(body) }),
  deleteRecipe: (id: number) => request<void>(`/api/recipes/${id}`, { method: "DELETE" }),
  addRecipeToList: (id: number, servings?: number) =>
    request<{ added: number }>(`/api/recipes/${id}/add-to-list`, {
      method: "POST",
      body: JSON.stringify(servings ? { servings } : {}),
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

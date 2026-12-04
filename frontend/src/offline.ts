const DB_NAME = "rpm-shoppin-offline";
const DB_VERSION = 1;
const SNAPSHOTS_STORE = "snapshots";
const QUEUE_STORE = "queue";

export interface QueuedMutation {
  qid?: number;
  path: string;
  method: "POST" | "PATCH" | "DELETE";
  body?: string;
  createdAt: string;
}

function openOfflineDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new Error("IndexedDB unavailable"));
      return;
    }
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(SNAPSHOTS_STORE)) {
        db.createObjectStore(SNAPSHOTS_STORE);
      }
      if (!db.objectStoreNames.contains(QUEUE_STORE)) {
        db.createObjectStore(QUEUE_STORE, { keyPath: "qid", autoIncrement: true });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error("Failed to open IndexedDB"));
  });
}

export async function saveSnapshot<T>(key: string, value: T): Promise<void> {
  try {
    const db = await openOfflineDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(SNAPSHOTS_STORE, "readwrite");
      tx.objectStore(SNAPSHOTS_STORE).put(value, key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  } catch {
    // Ignore storage errors (e.g. private browsing quota)
  }
}

export async function loadSnapshot<T>(key: string): Promise<T | null> {
  try {
    const db = await openOfflineDb();
    const result = await new Promise<T | null>((resolve, reject) => {
      const tx = db.transaction(SNAPSHOTS_STORE, "readonly");
      const req = tx.objectStore(SNAPSHOTS_STORE).get(key);
      req.onsuccess = () => resolve((req.result as T | undefined) ?? null);
      req.onerror = () => reject(req.error);
    });
    db.close();
    return result;
  } catch {
    return null;
  }
}

export async function enqueueMutation(
  mutation: Omit<QueuedMutation, "qid" | "createdAt">
): Promise<number> {
  const db = await openOfflineDb();
  const entry: QueuedMutation = {
    ...mutation,
    createdAt: new Date().toISOString(),
  };
  const qid = await new Promise<number>((resolve, reject) => {
    const tx = db.transaction(QUEUE_STORE, "readwrite");
    const req = tx.objectStore(QUEUE_STORE).add(entry);
    req.onsuccess = () => resolve(Number(req.result));
    req.onerror = () => reject(tx.error);
  });
  db.close();
  return qid;
}

async function listQueuedMutations(): Promise<QueuedMutation[]> {
  try {
    const db = await openOfflineDb();
    const items = await new Promise<QueuedMutation[]>((resolve, reject) => {
      const tx = db.transaction(QUEUE_STORE, "readonly");
      const req = tx.objectStore(QUEUE_STORE).getAll();
      req.onsuccess = () => resolve((req.result as QueuedMutation[]) ?? []);
      req.onerror = () => reject(req.error);
    });
    db.close();
    return items.sort((a, b) => (a.qid ?? 0) - (b.qid ?? 0));
  } catch {
    return [];
  }
}

async function removeQueuedMutation(qid: number): Promise<void> {
  const db = await openOfflineDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(QUEUE_STORE, "readwrite");
    tx.objectStore(QUEUE_STORE).delete(qid);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

export async function getQueueCount(): Promise<number> {
  try {
    const db = await openOfflineDb();
    const count = await new Promise<number>((resolve, reject) => {
      const tx = db.transaction(QUEUE_STORE, "readonly");
      const req = tx.objectStore(QUEUE_STORE).count();
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    db.close();
    return count;
  } catch {
    return 0;
  }
}

let inFlightFlush: Promise<{ flushed: number; remaining: number }> | null = null;

export function flushMutationQueue(): Promise<{ flushed: number; remaining: number }> {
  if (inFlightFlush) return inFlightFlush;

  inFlightFlush = (async () => {
    const queued = await listQueuedMutations();
    if (queued.length === 0) {
      return { flushed: 0, remaining: 0 };
    }

    let flushed = 0;
    for (const item of queued) {
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        break;
      }
      try {
        const res = await fetch(item.path, {
          method: item.method,
          headers: item.body ? { "Content-Type": "application/json" } : undefined,
          body: item.body,
        });
        // Drop entry if applied cleanly or if target is already missing/duplicate
        if (res.ok || res.status === 404 || res.status === 409) {
          if (item.qid !== undefined) {
            await removeQueuedMutation(item.qid);
          }
          flushed += 1;
        } else if (res.status >= 500) {
          break;
        } else {
          // Bad 4xx request shouldn't block the rest of the queue forever
          if (item.qid !== undefined) {
            await removeQueuedMutation(item.qid);
          }
          flushed += 1;
        }
      } catch {
        break;
      }
    }

    const remaining = await getQueueCount();
    return { flushed, remaining };
  })().finally(() => {
    inFlightFlush = null;
  });

  return inFlightFlush;
}

import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { ImportApiError, api } from "../api";
import type { RecipeImportResult } from "../types";

type ImportMode = "url" | "text" | "files";

interface Props {
  isOpen: boolean;
  onClose: () => void;
  onImported: (result: RecipeImportResult) => void;
}

function isVideoLink(rawUrl: string): boolean {
  const lower = rawUrl.toLowerCase();
  return (
    lower.includes("instagram.com") ||
    lower.includes("instagr.am") ||
    lower.includes("tiktok.com") ||
    lower.includes("youtube.com") ||
    lower.includes("youtu.be")
  );
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function ImportRecipeModal({ isOpen, onClose, onImported }: Props) {
  const [mode, setMode] = useState<ImportMode>("url");
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [captionOnly, setCaptionOnly] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [progressPercent, setProgressPercent] = useState(0);
  const [progressStage, setProgressStage] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [allowFallback, setAllowFallback] = useState(false);

  useEffect(() => {
    if (!submitting) return;
    const timer = window.setInterval(() => {
      setProgressPercent((prev) => (prev >= 45 && prev < 94 ? prev + 1 : prev));
    }, 750);
    return () => window.clearInterval(timer);
  }, [submitting]);

  if (!isOpen) return null;

  const videoDetected = isVideoLink(url);

  const canSubmit =
    !submitting &&
    ((mode === "url" && url.trim().length > 0) ||
      (mode === "text" && text.trim().length > 0) ||
      (mode === "files" && files.length > 0));

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(e.target.files ?? []);
    if (picked.length > 0) {
      setFiles((prev) => [...prev, ...picked].slice(0, 10));
    }
    e.target.value = "";
  };

  const switchMode = (next: ImportMode) => {
    setMode(next);
    setErrorMsg(null);
    setAllowFallback(false);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;

    setSubmitting(true);
    setProgressPercent(4);
    setProgressStage("Starting import...");
    setErrorMsg(null);
    setAllowFallback(false);

    try {
      const formData = new FormData();
      formData.append("target_servings", "2");
      if (url.trim()) {
        formData.append("url", url.trim());
      }
      if (mode === "text" || (mode === "files" && text.trim())) {
        formData.append("text", text.trim());
      }
      if (mode === "url") {
        formData.append("caption_only", captionOnly ? "true" : "false");
      }
      if (mode === "files") {
        for (const file of files) {
          formData.append("files", file);
        }
      }

      const result = await api.importRecipeStream(formData, (pct, stage) => {
        setProgressPercent((prev) => Math.max(prev, Math.min(100, pct)));
        if (stage) setProgressStage(stage);
      });
      setProgressPercent(100);
      setProgressStage("Done!");
      await new Promise((resolve) => window.setTimeout(resolve, 220));
      onImported(result);
    } catch (err) {
      if (err instanceof ImportApiError) {
        setErrorMsg(err.message);
        setAllowFallback(err.allowFallback);
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Could not import recipe.");
      }
    } finally {
      setSubmitting(false);
      setProgressPercent(0);
      setProgressStage("");
    }
  };

  return (
    <div
      onClick={() => !submitting && onClose()}
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-3 backdrop-blur-xs sm:items-center"
    >
      <form
        role="dialog"
        aria-modal="true"
        aria-label="Import recipe with AI"
        onSubmit={handleSubmit}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md space-y-4 rounded-2xl bg-white p-4 shadow-xl ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800"
      >
        <div className="flex items-start justify-between gap-2">
          <div>
            <h3 className="text-base font-bold leading-snug">✨ AI Recipe Import</h3>
            <p className="text-xs text-zinc-500 dark:text-zinc-400">
              Extracts the original recipe and scales it to Serves 2 for review.
            </p>
          </div>
          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            aria-label="Close"
            className="rounded-lg px-2 py-1 text-sm text-zinc-400 hover:text-zinc-700 disabled:opacity-40 dark:hover:text-zinc-200"
          >
            ✕
          </button>
        </div>

        <div className="grid grid-cols-3 gap-1.5 rounded-xl bg-zinc-100 p-1 dark:bg-zinc-800">
          {(
            [
              ["url", "🔗 URL / Reel"],
              ["text", "📝 Paste Text"],
              ["files", "📎 Files / PDF"],
            ] as const
          ).map(([tabKey, label]) => (
            <button
              key={tabKey}
              type="button"
              disabled={submitting}
              onClick={() => switchMode(tabKey)}
              className={`rounded-lg px-2 py-1.5 text-xs font-semibold transition ${
                mode === tabKey
                  ? "bg-white text-emerald-700 shadow-xs dark:bg-zinc-700 dark:text-emerald-300"
                  : "text-zinc-600 dark:text-zinc-300"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {mode === "url" && (
          <div className="space-y-3">
            <div className="space-y-1">
              <label className="block text-xs font-medium text-zinc-600 dark:text-zinc-300">
                Instagram Reel or recipe web link
              </label>
              <input
                type="url"
                autoFocus
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://www.instagram.com/reel/... or recipe URL"
                className="w-full rounded-xl bg-zinc-100 px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
              />
            </div>

            {videoDetected && (
              <label className="flex cursor-pointer items-center gap-2 rounded-xl bg-zinc-50 px-3 py-2 text-xs text-zinc-700 ring-1 ring-zinc-200 dark:bg-zinc-800/60 dark:text-zinc-200 dark:ring-zinc-700">
                <input
                  type="checkbox"
                  checked={captionOnly}
                  onChange={(e) => setCaptionOnly(e.target.checked)}
                  className="h-4 w-4 accent-emerald-600"
                />
                <span>Caption only (faster — skip video download)</span>
              </label>
            )}
          </div>
        )}

        {mode === "text" && (
          <div className="space-y-2.5">
            <textarea
              rows={6}
              autoFocus
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Paste recipe text, NYT Cooking copy-paste, or Instagram caption..."
              className="w-full rounded-xl bg-zinc-100 p-3 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
            />
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Source URL (optional — kept as link on recipe)"
              className="w-full rounded-xl bg-zinc-100 px-3 py-2 text-xs outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
            />
          </div>
        )}

        {mode === "files" && (
          <div className="space-y-2.5">
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-zinc-300 bg-zinc-50 px-4 py-4 text-center transition hover:border-emerald-500 dark:border-zinc-700 dark:bg-zinc-800/40">
              <span className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                Tap to choose PDF, screenshots, photos, or video
              </span>
              <span className="mt-0.5 text-[11px] text-zinc-500 dark:text-zinc-400">
                Great for NYT Cooking Print-to-PDF or cookbook pages
              </span>
              <input
                type="file"
                multiple
                accept="image/*,application/pdf,video/mp4,video/quicktime,video/webm"
                onChange={handleFileChange}
                className="sr-only"
              />
            </label>

            {files.length > 0 && (
              <ul className="max-h-32 space-y-1 overflow-y-auto">
                {files.map((file, idx) => (
                  <li
                    key={`${file.name}-${idx}`}
                    className="flex items-center justify-between gap-2 rounded-lg bg-zinc-100 px-2.5 py-1.5 text-xs dark:bg-zinc-800"
                  >
                    <span className="min-w-0 flex-1 truncate font-medium">{file.name}</span>
                    <span className="shrink-0 text-[11px] text-zinc-500">
                      {formatFileSize(file.size)}
                    </span>
                    <button
                      type="button"
                      onClick={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                      aria-label={`Remove ${file.name}`}
                      className="text-zinc-400 hover:text-red-500"
                    >
                      ✕
                    </button>
                  </li>
                ))}
              </ul>
            )}

            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Source URL (optional — kept as link on recipe)"
              className="w-full rounded-xl bg-zinc-100 px-3 py-2 text-xs outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
            />
            <textarea
              rows={2}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Optional notes or caption..."
              className="w-full rounded-xl bg-zinc-100 p-2.5 text-xs outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
            />
          </div>
        )}

        {errorMsg && (
          <div className="space-y-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 ring-1 ring-red-200 dark:bg-red-950/40 dark:text-red-300 dark:ring-red-800">
            <p>{errorMsg}</p>
            {allowFallback && (
              <div className="flex flex-wrap gap-1.5 pt-0.5">
                <button
                  type="button"
                  onClick={() => switchMode("text")}
                  className="rounded-lg bg-white px-2.5 py-1 font-semibold text-zinc-800 ring-1 ring-red-200 active:scale-95 dark:bg-zinc-800 dark:text-zinc-100 dark:ring-red-800"
                >
                  Paste text instead
                </button>
                <button
                  type="button"
                  onClick={() => switchMode("files")}
                  className="rounded-lg bg-white px-2.5 py-1 font-semibold text-zinc-800 ring-1 ring-red-200 active:scale-95 dark:bg-zinc-800 dark:text-zinc-100 dark:ring-red-800"
                >
                  Upload PDF or screenshots
                </button>
              </div>
            )}
          </div>
        )}

        {submitting && (
          <div className="space-y-2 rounded-xl bg-zinc-100 p-3 dark:bg-zinc-800/80">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="truncate font-medium text-zinc-700 dark:text-zinc-200">
                {progressStage || "Extracting recipe..."}
              </span>
              <span className="shrink-0 tabular-nums font-semibold text-emerald-700 dark:text-emerald-300">
                {Math.round(progressPercent)}%
              </span>
            </div>
            <div
              role="progressbar"
              aria-valuenow={Math.round(progressPercent)}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Recipe import progress"
              className="h-2.5 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-700"
            >
              <div
                className="h-full rounded-full bg-emerald-500 transition-all duration-500 ease-out dark:bg-emerald-400"
                style={{ width: `${progressPercent}%` }}
              />
            </div>
          </div>
        )}

        <div className="flex gap-2 pt-1">
          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            className="flex-1 rounded-xl bg-zinc-100 py-2.5 text-sm font-medium text-zinc-700 active:scale-95 disabled:opacity-40 dark:bg-zinc-800 dark:text-zinc-200"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={!canSubmit}
            className="flex-1 rounded-xl bg-emerald-600 py-2.5 text-sm font-semibold text-white active:scale-95 disabled:opacity-40"
          >
            {submitting ? "Importing..." : "Extract Recipe"}
          </button>
        </div>
      </form>
    </div>
  );
}

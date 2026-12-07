"""Gemini AI multimodal recipe importer for RPM-Shoppin'."""

import asyncio
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from google import genai
from google.genai import types
import httpx
from pydantic import BaseModel, Field

from .units import (
    DEFAULT_RECIPE_SERVINGS,
    MASS_TO_GRAMS,
    PACKAGING_UNITS,
    VOLUME_TO_ML,
    normalise_unit,
    scale_recipe_ingredients,
)
from .ytdlp_manager import get_ytdlp_command

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
MAX_HTML_BYTES = 3 * 1024 * 1024
MAX_HTML_TEXT_CHARS = 25000
MAX_IMAGE_OR_PDF_BYTES = 20 * 1024 * 1024
MAX_VIDEO_BYTES = 60 * 1024 * 1024
MAX_UPLOAD_FILES = 10

_VIDEO_HOSTS = (
    "instagram.com",
    "instagr.am",
    "tiktok.com",
    "youtube.com",
    "youtu.be",
)

_ALLOWED_IMAGE_MIMES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/heic",
    "image/heif",
}
_ALLOWED_PDF_MIMES = {"application/pdf"}
_ALLOWED_VIDEO_MIMES = {"video/mp4", "video/quicktime", "video/webm"}
_EXT_TO_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".pdf": "application/pdf",
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
}


class RecipeImportError(Exception):
    """Structured recipe import failure surfaced cleanly to the UI."""

    def __init__(
        self,
        status_code: int,
        code: str,
        detail: str,
        *,
        allow_fallback: bool = False,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.allow_fallback = allow_fallback


class ExtractedIngredient(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    quantity: Optional[float] = None
    unit: Optional[str] = None
    prep_note: Optional[str] = None


class ExtractedRecipe(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    original_servings: int = Field(default=DEFAULT_RECIPE_SERVINGS, ge=1)
    servings_estimated: bool = False
    prep_time: Optional[str] = None
    cook_time: Optional[str] = None
    tags: list[str] = Field(default_factory=list)
    ingredients: list[ExtractedIngredient] = Field(default_factory=list)
    instructions: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


def get_gemini_config() -> dict[str, Any]:
    """Return Gemini configuration status and active model name."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    model = (os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    return {"configured": bool(api_key), "model": model, "api_key": api_key}


def _is_forbidden_ip(ip_str: str) -> bool:
    """Return True if an IP address is private, loopback, link-local, or otherwise unsafe."""
    ip_obj = ipaddress.ip_address(ip_str)
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_external_url(url: str) -> str:
    """Validate an HTTP(S) URL and block localhost/private-network SSRF targets."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise RecipeImportError(
            400,
            "invalid_url",
            "Please enter a valid http:// or https:// URL.",
        )

    host = parsed.hostname.strip().lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise RecipeImportError(
            400,
            "invalid_url",
            "Local or private network URLs are not allowed.",
        )

    try:
        ip_literal = ipaddress.ip_address(host)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_forbidden_ip(str(ip_literal)):
            raise RecipeImportError(
                400,
                "invalid_url",
                "Local or private network URLs are not allowed.",
            )
        return cleaned

    try:
        addr_infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise RecipeImportError(
            400,
            "invalid_url",
            f"Could not resolve hostname '{host}'. Check the URL and try again.",
        ) from exc

    resolved_ips = {info[4][0] for info in addr_infos if info[4]}
    if not resolved_ips or any(_is_forbidden_ip(ip) for ip in resolved_ips):
        raise RecipeImportError(
            400,
            "invalid_url",
            "Local or private network URLs are not allowed.",
        )
    return cleaned


def is_video_url(url: str) -> bool:
    """Return True if the URL points to a supported social/video platform."""
    host = (urlparse(url).hostname or "").lower()
    return any(host == domain or host.endswith(f".{domain}") for domain in _VIDEO_HOSTS)


def _report(
    on_progress: Optional[Callable[[int, str], None]],
    percent: int,
    stage: str,
) -> None:
    """Emit a clamped 0-100 progress event if a callback is registered."""
    if on_progress is None:
        return
    clamped = max(0, min(100, int(percent)))
    on_progress(clamped, stage)


def _parse_ytdlp_download_percent(line: str) -> Optional[float]:
    """Parse yt-dlp `[download]  42.3% ...` progress lines into 0.0-100.0."""
    match = re.search(r"\[download\]\s+(\d+(?:\.\d+)?)%", line)
    if not match:
        return None
    val = float(match.group(1))
    return max(0.0, min(100.0, val))


def _run_subprocess(cmd: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    """Run a subprocess synchronously (intended to be wrapped in asyncio.to_thread)."""
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _run_ytdlp_download_with_progress(
    dl_cmd: list[str],
    timeout: int,
    on_progress: Optional[Callable[[int, str], None]],
) -> int:
    """Run yt-dlp download streaming stdout lines to report real 15%-52% progress."""
    proc = subprocess.Popen(
        dl_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    timed_out = False

    def _on_timeout() -> None:
        nonlocal timed_out
        timed_out = True
        try:
            proc.kill()
        except Exception:
            pass

    timer = threading.Timer(timeout, _on_timeout)
    timer.start()
    last_overall = 15
    merged_emitted = False
    _report(on_progress, 15, "Downloading video (0%)...")
    try:
        if proc.stdout is not None:
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                pct = _parse_ytdlp_download_percent(line)
                if pct is not None:
                    overall = 15 + int(round(pct * 0.35))
                    if overall > last_overall:
                        last_overall = overall
                        _report(on_progress, overall, f"Downloading video ({int(round(pct))}%)...")
                elif not merged_emitted and ("[Merger]" in line or "Merging formats" in line):
                    merged_emitted = True
                    last_overall = max(last_overall, 52)
                    _report(on_progress, 52, "Merging video & audio...")
        proc.wait(timeout=5)
    finally:
        timer.cancel()
        if proc.stdout is not None:
            try:
                proc.stdout.close()
            except Exception:
                pass
        if proc.poll() is None:
            try:
                proc.kill()
                proc.wait(timeout=2)
            except Exception:
                pass
    if timed_out:
        return -1
    return proc.returncode


async def extract_video_source(
    url: str,
    caption_only: bool,
    tmpdir: Path,
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """Inspect caption metadata and optionally download a Reel/video via yt-dlp."""
    cmd, _ = get_ytdlp_command()
    if cmd is None:
        raise RecipeImportError(
            422,
            "fetch_blocked",
            "yt-dlp is not installed on this server. Install or update it in Configure, or paste the caption / upload the saved video below.",
            allow_fallback=True,
        )

    meta_json: dict[str, Any] = {}
    warnings: list[str] = []

    _report(on_progress, 10, "Fetching post metadata & caption...")
    try:
        meta_proc = await asyncio.to_thread(
            _run_subprocess,
            [*cmd, "--dump-single-json", "--no-playlist", "--no-warnings", url],
            35,
        )
        if meta_proc.returncode == 0 and meta_proc.stdout.strip():
            meta_json = json.loads(meta_proc.stdout)
    except Exception:
        meta_json = {}

    title = str(meta_json.get("title") or "").strip()
    uploader = str(meta_json.get("uploader") or meta_json.get("channel") or "").strip()
    caption = str(meta_json.get("description") or "").strip()
    duration = meta_json.get("duration")

    video_path: Optional[Path] = None
    if not caption_only:
        output_tpl = str(tmpdir / "video.%(ext)s")
        dl_cmd = [
            *cmd,
            "--newline",
            "--progress",
            "-f",
            "bv*[height<=720][filesize<45M]+ba/b[height<=720][filesize<45M]/b[height<=720]/b",
            "--merge-output-format",
            "mp4",
            "--max-filesize",
            "50M",
            "--no-playlist",
            "--no-warnings",
            "-o",
            output_tpl,
            url,
        ]
        try:
            rc = await asyncio.to_thread(
                _run_ytdlp_download_with_progress,
                dl_cmd,
                90,
                on_progress,
            )
            if rc == 0:
                candidates = sorted(
                    (
                        p
                        for p in tmpdir.iterdir()
                        if p.is_file() and p.name.startswith("video.") and not p.name.endswith(".part")
                    ),
                    key=lambda p: p.stat().st_size,
                    reverse=True,
                )
                if candidates:
                    video_path = candidates[0]
        except Exception:
            video_path = None

        if video_path is None:
            if len(caption) >= 30:
                warnings.append(
                    "Video download failed or was restricted; extracted from the post caption instead."
                )
            else:
                raise RecipeImportError(
                    422,
                    "fetch_blocked",
                    "Could not fetch this video directly (Instagram/site may require login or yt-dlp needs updating in Configure). You can paste the caption or upload the saved video below.",
                    allow_fallback=True,
                )

    if caption_only and len(caption) < 15 and not title:
        raise RecipeImportError(
            422,
            "fetch_blocked",
            "No caption text was found for this post. Uncheck 'Caption only' to analyse the video, or paste the text below.",
            allow_fallback=True,
        )

    return {
        "source_type": "video_url",
        "title": title,
        "uploader": uploader,
        "caption": caption,
        "duration": duration,
        "video_path": video_path,
        "warnings": warnings,
    }


def _find_recipe_jsonld(node: Any) -> Optional[dict[str, Any]]:
    """Recursively locate a Schema.org Recipe object in parsed JSON-LD data."""
    if isinstance(node, list):
        for item in node:
            found = _find_recipe_jsonld(item)
            if found is not None:
                return found
        return None

    if isinstance(node, dict):
        node_type = node.get("@type")
        type_list = node_type if isinstance(node_type, list) else [node_type]
        if any(isinstance(t, str) and t.lower().endswith("recipe") for t in type_list):
            return node
        if "@graph" in node:
            found = _find_recipe_jsonld(node["@graph"])
            if found is not None:
                return found
        for val in node.values():
            if isinstance(val, (dict, list)):
                found = _find_recipe_jsonld(val)
                if found is not None:
                    return found
    return None


async def extract_web_source(
    url: str,
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """Fetch a recipe web page and extract Recipe JSON-LD or cleaned readable text."""
    _report(on_progress, 15, "Fetching webpage...")
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=20.0,
            headers=_BROWSER_HEADERS,
        ) as client:
            resp = await client.get(url)
    except httpx.HTTPError as exc:
        raise RecipeImportError(
            422,
            "paywall_or_blocked",
            "Could not reach that page directly. Paste the recipe text, upload a Print-to-PDF, or drop screenshots below — your link will still be saved.",
            allow_fallback=True,
        ) from exc

    validate_external_url(str(resp.url))

    if resp.status_code in (401, 403, 429):
        raise RecipeImportError(
            422,
            "paywall_or_blocked",
            "This site blocked direct fetch or is behind a paywall (common for NYT Cooking). Paste the recipe text, upload a Print-to-PDF, or drop screenshots below — your link will still be saved.",
            allow_fallback=True,
        )
    if resp.status_code >= 400:
        raise RecipeImportError(
            422,
            "paywall_or_blocked",
            f"The site returned HTTP {resp.status_code}. Paste the recipe text or upload a PDF/screenshot below — your link will still be saved.",
            allow_fallback=True,
        )

    _report(on_progress, 35, "Parsing recipe content...")
    raw_bytes = resp.content[:MAX_HTML_BYTES]
    html = raw_bytes.decode(resp.encoding or "utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")

    for script in soup.find_all("script", attrs={"type": lambda v: v and "ld+json" in v.lower()}):
        raw_json = (script.string or script.get_text() or "").strip()
        if not raw_json:
            continue
        try:
            parsed = json.loads(raw_json)
        except json.JSONDecodeError:
            continue
        recipe_ld = _find_recipe_jsonld(parsed)
        if recipe_ld is not None:
            return {
                "source_type": "web_jsonld",
                "content": json.dumps(recipe_ld, ensure_ascii=False)[:MAX_HTML_TEXT_CHARS],
            }

    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript", "svg"]):
        tag.decompose()

    page_title = soup.title.get_text(" ", strip=True) if soup.title else ""
    body_text = soup.get_text("\n", strip=True)
    lines = [line.strip() for line in body_text.splitlines() if line.strip()]
    cleaned_text = "\n".join(lines)[:MAX_HTML_TEXT_CHARS]

    final_host = (urlparse(str(resp.url)).hostname or "").lower()
    lower_text = cleaned_text.lower()
    if (
        "cooking.nytimes.com" in final_host
        and ("subscribe" in lower_text or "log in" in lower_text)
        and len(cleaned_text) < 1200
    ) or len(cleaned_text) < 80:
        raise RecipeImportError(
            422,
            "paywall_or_blocked",
            "This site blocked direct fetch or is behind a paywall (common for NYT Cooking). Paste the recipe text, upload a Print-to-PDF, or drop screenshots below — your link will still be saved.",
            allow_fallback=True,
        )

    content = f"Page Title: {page_title}\n\n{cleaned_text}" if page_title else cleaned_text
    return {"source_type": "web_text", "content": content}


def _resolve_upload_mime(filename: str, content_type: Optional[str]) -> str:
    """Normalise an uploaded file's MIME type, falling back to file extension."""
    mime = (content_type or "").split(";")[0].strip().lower()
    if mime in _ALLOWED_IMAGE_MIMES or mime in _ALLOWED_PDF_MIMES or mime in _ALLOWED_VIDEO_MIMES:
        return "image/jpeg" if mime == "image/jpg" else mime
    ext = Path(filename or "").suffix.lower()
    if ext in _EXT_TO_MIME:
        return _EXT_TO_MIME[ext]
    raise RecipeImportError(
        400,
        "unsupported_file",
        f"Unsupported file type '{filename or mime}'. Upload images, PDFs, or MP4/MOV/WebM videos.",
    )


def _build_extraction_prompt(catalog_names: list[str], source_summary: str) -> str:
    """Build the system/instruction prompt for Gemini structured recipe extraction."""
    allowed_units = (
        list(MASS_TO_GRAMS.keys()) + list(VOLUME_TO_ML.keys()) + list(PACKAGING_UNITS)
    )
    catalog_preview = ", ".join(catalog_names[:300])

    return (
        "You are extracting a cooking recipe into structured JSON for a British household shopping & recipe app.\n"
        "Rules:\n"
        "1. Extract the TRUE ORIGINAL recipe and its original `original_servings` count — do NOT scale quantities yourself.\n"
        "   - If servings are not explicitly stated, estimate a sensible integer `original_servings` (default 2) and set `servings_estimated = true`.\n"
        "2. For `ingredients`, output clean ingredient items:\n"
        f"   - Prefer matching existing household catalogue names where equivalent (catalogue: {catalog_preview}).\n"
        "   - Keep preparation notes (e.g. 'finely diced', 'minced', 'peeled', 'beaten') out of `name` and put them in `prep_note` AND clearly inside `instructions`.\n"
        "   - Use decimal numbers for `quantity` (e.g. 0.5 instead of 1/2). If a range is given (e.g. 1-2 tbsp), pick the middle or sensible single number.\n"
        f"   - `unit` MUST be either null (for countable items like 2 eggs, or 'to taste' staples) or one of these exact codes: {', '.join(allowed_units)}.\n"
        "   - Convert common wording to those codes (e.g. can -> tin, grams -> g, teaspoons -> tsp, tablespoons -> tbsp, cloves -> clove).\n"
        "   - Keep pantry staples like Salt, Black pepper, or Water if used, with `quantity: null, unit: null` when 'to taste'.\n"
        "   - If a tin/jar has both count and weight (e.g. '1 (400g) tin chopped tomatoes'), prefer weight (`quantity: 400, unit: 'g'`) unless packaging count is clearer.\n"
        "3. For `instructions`, write clear, concise step-by-step cooking instructions in British English (e.g. coriander/aubergine/courgette where appropriate, or keep recipe clarity).\n"
        "4. Include `prep_time`, `cook_time` (short strings like '15 min' if known), and 1–4 short `tags` (e.g. 'Pasta', 'Quick', 'Vegetarian').\n"
        "5. If watching a video/Reel, read ALL on-screen text overlays and listen to spoken audio as well as the caption.\n\n"
        f"Source context:\n{source_summary}"
    )


def _gemini_generate_sync(
    *,
    api_key: str,
    model: str,
    prompt: str,
    inline_parts: list[tuple[bytes, str]],
    video_paths: list[Path],
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> ExtractedRecipe:
    """Upload any video files to Gemini Files API, run structured extraction, and clean up."""
    client = genai.Client(api_key=api_key)
    uploaded_files: list[Any] = []
    try:
        contents: list[Any] = []
        for raw_bytes, mime in inline_parts:
            contents.append(types.Part.from_bytes(data=raw_bytes, mime_type=mime))

        if video_paths:
            _report(on_progress, 55, "Uploading video to Gemini...")
        for vpath in video_paths:
            uploaded = client.files.upload(file=str(vpath))
            uploaded_files.append(uploaded)
            deadline = time.monotonic() + 90.0
            poll_tick = 0
            while getattr(uploaded.state, "name", None) == "PROCESSING":
                if time.monotonic() > deadline:
                    raise RecipeImportError(
                        504,
                        "ai_error",
                        "Gemini took too long processing the video. Try a shorter clip or caption-only import.",
                    )
                _report(
                    on_progress,
                    min(75, 62 + poll_tick * 2),
                    "Gemini is processing video & audio...",
                )
                poll_tick += 1
                time.sleep(2.0)
                uploaded = client.files.get(name=uploaded.name)
            if getattr(uploaded.state, "name", None) == "FAILED":
                err_msg = getattr(getattr(uploaded, "error", None), "message", None) or "Video processing failed."
                raise RecipeImportError(422, "ai_error", f"Gemini could not process the video: {err_msg}")
            contents.append(uploaded)

        contents.append(prompt)
        if video_paths:
            _report(on_progress, 78, "Extracting ingredients & instructions with Gemini...")
        else:
            _report(on_progress, 50, "Extracting recipe with Gemini...")

        response = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ExtractedRecipe,
                temperature=0.1,
            ),
        )
        if getattr(response, "parsed", None) is not None and isinstance(response.parsed, ExtractedRecipe):
            return response.parsed
        if response.text:
            return ExtractedRecipe.model_validate_json(response.text)
        raise RecipeImportError(
            422,
            "ai_error",
            "Gemini returned an empty response. Try pasting the recipe text or adding clearer screenshots.",
            allow_fallback=True,
        )
    except RecipeImportError:
        raise
    except Exception as exc:
        raise RecipeImportError(
            502,
            "ai_error",
            f"Gemini extraction failed: {exc}",
        ) from exc
    finally:
        for uploaded in uploaded_files:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:
                pass


def build_import_response(
    *,
    extracted: ExtractedRecipe,
    source_url: Optional[str],
    source_type: str,
    model: str,
    target_servings: int,
    alias_map: dict[str, str],
    catalog_map: dict[str, dict[str, Any]],
    warnings: list[str],
) -> dict[str, Any]:
    """Normalise units/names deterministically and scale original recipe to target_servings."""
    original_servings = max(1, int(extracted.original_servings or DEFAULT_RECIPE_SERVINGS))
    clean_target = max(1, int(target_servings or DEFAULT_RECIPE_SERVINGS))
    all_warnings = list(warnings)

    if extracted.servings_estimated:
        all_warnings.append(
            f"Serving count wasn't stated, so Gemini estimated Serves {original_servings}."
        )

    original_ingredients: list[dict[str, Any]] = []
    for ing in extracted.ingredients:
        raw_name = ing.name.strip()
        if not raw_name:
            continue
        mapped = alias_map.get(raw_name.lower())
        display_name = mapped if mapped else raw_name

        clean_unit: Optional[str] = None
        if ing.unit and ing.unit.strip():
            try:
                clean_unit = normalise_unit(ing.unit)
            except ValueError:
                all_warnings.append(
                    f"Converted unsupported unit '{ing.unit}' on {display_name} to count."
                )
                clean_unit = None

        qty: Optional[float] = None
        if ing.quantity is not None and ing.quantity > 0:
            qty = round(float(ing.quantity), 3)

        catalog_entry = catalog_map.get(display_name.lower())
        is_pantry = bool(catalog_entry["is_pantry"]) if catalog_entry else False

        original_ingredients.append(
            {
                "name": display_name,
                "quantity": qty,
                "unit": clean_unit,
                "is_pantry": is_pantry,
            }
        )

    scaled_ingredients = scale_recipe_ingredients(
        original_ingredients,
        source_servings=original_servings,
        target_servings=clean_target,
    )

    instruction_lines = []
    for step in extracted.instructions:
        cleaned_step = step.strip().lstrip("-•* ").strip()
        if cleaned_step:
            instruction_lines.append(f"- {cleaned_step}")
    instructions_text = "\n".join(instruction_lines)

    clean_tags = ", ".join(
        t.strip() for t in extracted.tags if isinstance(t, str) and t.strip()
    ) or None

    for note in extracted.notes:
        if isinstance(note, str) and note.strip():
            all_warnings.append(note.strip())

    base_meta = {
        "title": extracted.title.strip() or "Imported Recipe",
        "prep_time": (extracted.prep_time or "").strip() or None,
        "cook_time": (extracted.cook_time or "").strip() or None,
        "instructions": instructions_text,
        "source_url": (source_url or "").strip() or None,
        "tags": clean_tags,
    }

    return {
        "draft": {
            **base_meta,
            "servings": clean_target,
            "ingredients": scaled_ingredients,
        },
        "original": {
            **base_meta,
            "servings": original_servings,
            "ingredients": original_ingredients,
        },
        "meta": {
            "source_type": source_type,
            "model": model,
            "warnings": all_warnings,
        },
    }


async def run_recipe_import(
    *,
    url: Optional[str],
    text: Optional[str],
    caption_only: bool,
    target_servings: int,
    uploaded_files: list[tuple[str, Optional[str], bytes]],
    catalog_names: list[str],
    alias_map: dict[str, str],
    catalog_map: dict[str, dict[str, Any]],
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """Orchestrate URL/text/file extraction, Gemini parsing, and deterministic scaling."""
    _report(on_progress, 5, "Validating input...")
    cfg = get_gemini_config()
    if not cfg["configured"]:
        raise RecipeImportError(
            503,
            "not_configured",
            "GEMINI_API_KEY is not configured on the server.",
        )

    clean_url = url.strip() if url and url.strip() else None
    clean_text = text.strip() if text and text.strip() else None

    if not clean_url and not clean_text and not uploaded_files:
        raise RecipeImportError(
            400,
            "empty_input",
            "Provide a URL, pasted recipe text, or at least one image/PDF/video file.",
        )

    if len(uploaded_files) > MAX_UPLOAD_FILES:
        raise RecipeImportError(
            400,
            "too_many_files",
            f"Upload at most {MAX_UPLOAD_FILES} files at a time.",
        )

    if clean_url:
        clean_url = validate_external_url(clean_url)

    warnings: list[str] = []
    inline_parts: list[tuple[bytes, str]] = []
    video_paths: list[Path] = []
    context_sections: list[str] = []
    source_type = "text"

    with tempfile.TemporaryDirectory(prefix="rpm_import_") as tmp_str:
        tmpdir = Path(tmp_str)

        if uploaded_files:
            _report(on_progress, 15, "Preparing uploaded files...")
            source_type = "files"
            for idx, (filename, content_type, data) in enumerate(uploaded_files):
                mime = _resolve_upload_mime(filename, content_type)
                if mime in _ALLOWED_VIDEO_MIMES:
                    if len(data) > MAX_VIDEO_BYTES:
                        raise RecipeImportError(
                            400,
                            "file_too_large",
                            f"Video '{filename}' exceeds the 60 MB limit.",
                        )
                    ext = Path(filename).suffix.lower() or ".mp4"
                    vpath = tmpdir / f"upload_{idx}{ext}"
                    vpath.write_bytes(data)
                    video_paths.append(vpath)
                else:
                    if len(data) > MAX_IMAGE_OR_PDF_BYTES:
                        raise RecipeImportError(
                            400,
                            "file_too_large",
                            f"File '{filename}' exceeds the 20 MB limit.",
                        )
                    inline_parts.append((data, mime))
            if clean_text:
                context_sections.append(f"Additional pasted notes/text:\n{clean_text}")
            if clean_url:
                context_sections.append(f"Source URL (reference only): {clean_url}")

        elif clean_text:
            _report(on_progress, 20, "Preparing recipe text...")
            source_type = "text"
            context_sections.append(f"Pasted recipe text:\n{clean_text[:MAX_HTML_TEXT_CHARS]}")
            if clean_url:
                context_sections.append(f"Source URL (reference only): {clean_url}")

        elif clean_url:
            if is_video_url(clean_url):
                vid = await extract_video_source(
                    clean_url,
                    caption_only,
                    tmpdir,
                    on_progress=on_progress,
                )
                source_type = vid["source_type"]
                warnings.extend(vid["warnings"])
                if vid["video_path"] is not None:
                    video_paths.append(vid["video_path"])
                meta_lines = [f"URL: {clean_url}"]
                if vid["title"]:
                    meta_lines.append(f"Post Title: {vid['title']}")
                if vid["uploader"]:
                    meta_lines.append(f"Creator: {vid['uploader']}")
                if vid["caption"]:
                    meta_lines.append(f"Caption / Description:\n{vid['caption']}")
                context_sections.append("\n".join(meta_lines))
            else:
                web = await extract_web_source(clean_url, on_progress=on_progress)
                source_type = web["source_type"]
                context_sections.append(f"URL: {clean_url}\n\n{web['content']}")

        prompt = _build_extraction_prompt(catalog_names, "\n\n".join(context_sections))
        extracted = await asyncio.to_thread(
            _gemini_generate_sync,
            api_key=cfg["api_key"],
            model=cfg["model"],
            prompt=prompt,
            inline_parts=inline_parts,
            video_paths=video_paths,
            on_progress=on_progress,
        )

    _report(on_progress, 96, "Normalising units & scaling to Serves 2...")
    result = build_import_response(
        extracted=extracted,
        source_url=clean_url,
        source_type=source_type,
        model=cfg["model"],
        target_servings=target_servings,
        alias_map=alias_map,
        catalog_map=catalog_map,
        warnings=warnings,
    )
    _report(on_progress, 100, "Done!")
    return result

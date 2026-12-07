"""Managed self-updating yt-dlp binary helper for RPM-Shoppin'."""

import asyncio
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Optional

import httpx

from .db import get_db_path

GITHUB_LATEST_RELEASE_URL = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
MAX_YTDLP_BYTES = 25 * 1024 * 1024
_GITHUB_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "RPM-Shoppin",
}

_update_lock = asyncio.Lock()


def get_managed_ytdlp_path() -> Path:
    """Return the persistent path for the self-updating yt-dlp zipapp binary."""
    override = os.getenv("RPM_SHOP_YTDLP_PATH")
    if override:
        return Path(override)
    return get_db_path().parent / "bin" / "yt-dlp"


def get_ytdlp_command() -> tuple[Optional[list[str]], str]:
    """Return (command_prefix, source) preferring the managed binary over bundled yt-dlp."""
    managed_path = get_managed_ytdlp_path()
    if managed_path.is_file():
        return ([sys.executable, str(managed_path)], "managed")

    which_bin = shutil.which("yt-dlp")
    if which_bin:
        return ([which_bin], "bundled")

    if importlib.util.find_spec("yt_dlp") is not None:
        return ([sys.executable, "-m", "yt_dlp"], "bundled")

    return (None, "missing")


def _probe_version(cmd: list[str]) -> Optional[str]:
    """Run `<cmd> --version` with a short timeout and return the stripped version line."""
    try:
        proc = subprocess.run(
            [*cmd, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    output = proc.stdout.strip()
    return output.splitlines()[0].strip() if output else None


def get_installed_version() -> dict[str, Any]:
    """Inspect the active yt-dlp binary and ffmpeg availability."""
    managed_path = get_managed_ytdlp_path()
    cmd, source = get_ytdlp_command()
    version = _probe_version(cmd) if cmd else None
    return {
        "available": cmd is not None and version is not None,
        "version": version,
        "source": source if version is not None else "missing",
        "managed_path": str(managed_path),
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
    }


def _normalise_tag(tag: Optional[str]) -> Optional[str]:
    """Normalise a release tag for reliable version equality checks."""
    if not tag:
        return None
    return tag.strip().lstrip("vV")


def _parse_sha256_for_asset(sums_text: str, asset_name: str = "yt-dlp") -> Optional[str]:
    """Extract the expected SHA-256 hex digest for `asset_name` from SHA2-256SUMS."""
    for raw_line in sums_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        digest = parts[0].strip().lower()
        filename = parts[-1].lstrip("*./").strip()
        if filename == asset_name and len(digest) == 64:
            return digest
    return None


async def _fetch_latest_release(client: httpx.AsyncClient) -> dict[str, Any]:
    """Fetch the latest yt-dlp GitHub Release metadata."""
    resp = await client.get(GITHUB_LATEST_RELEASE_URL, headers=_GITHUB_HEADERS)
    resp.raise_for_status()
    return resp.json()


async def check_latest_ytdlp() -> dict[str, Any]:
    """Check GitHub Releases to see if a newer yt-dlp version is available."""
    installed = get_installed_version()
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        release = await _fetch_latest_release(client)

    latest_tag = release.get("tag_name")
    current_norm = _normalise_tag(installed["version"])
    latest_norm = _normalise_tag(latest_tag)
    update_available = bool(latest_norm and current_norm != latest_norm)

    return {
        "current_version": installed["version"],
        "latest_version": latest_tag,
        "update_available": update_available,
        "source": installed["source"],
        "release_url": release.get("html_url"),
        "published_at": release.get("published_at"),
    }


async def update_ytdlp_binary() -> dict[str, Any]:
    """Download, SHA-256 verify, smoke-test, and atomically install the latest yt-dlp binary."""
    async with _update_lock:
        previous = get_installed_version()
        managed_path = get_managed_ytdlp_path()
        managed_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = managed_path.parent / "yt-dlp.tmp"

        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            release = await _fetch_latest_release(client)
            latest_tag = release.get("tag_name")
            assets = {
                asset.get("name"): asset
                for asset in release.get("assets", [])
                if asset.get("name")
            }

            binary_asset = assets.get("yt-dlp")
            sums_asset = assets.get("SHA2-256SUMS")
            if not binary_asset or not binary_asset.get("browser_download_url"):
                raise RuntimeError("Release is missing the standalone 'yt-dlp' binary asset.")
            if not sums_asset or not sums_asset.get("browser_download_url"):
                raise RuntimeError("Release is missing the 'SHA2-256SUMS' checksum asset.")

            sums_resp = await client.get(
                sums_asset["browser_download_url"],
                headers={"User-Agent": "RPM-Shoppin"},
            )
            sums_resp.raise_for_status()
            expected_sha = _parse_sha256_for_asset(sums_resp.text, "yt-dlp")
            if not expected_sha:
                raise RuntimeError("Could not find SHA-256 checksum for 'yt-dlp' in SHA2-256SUMS.")

            hasher = hashlib.sha256()
            total_bytes = 0
            try:
                async with client.stream(
                    "GET",
                    binary_asset["browser_download_url"],
                    headers={"User-Agent": "RPM-Shoppin"},
                ) as dl_resp:
                    dl_resp.raise_for_status()
                    with open(tmp_path, "wb") as fh:
                        async for chunk in dl_resp.aiter_bytes():
                            total_bytes += len(chunk)
                            if total_bytes > MAX_YTDLP_BYTES:
                                raise RuntimeError("Downloaded yt-dlp binary exceeds maximum allowed size.")
                            hasher.update(chunk)
                            fh.write(chunk)

                actual_sha = hasher.hexdigest().lower()
                if actual_sha != expected_sha:
                    raise RuntimeError(
                        f"SHA-256 verification failed for yt-dlp (expected {expected_sha[:12]}..., got {actual_sha[:12]}...)."
                    )

                os.chmod(tmp_path, 0o755)
                verified_version = await asyncio.to_thread(
                    _probe_version, [sys.executable, str(tmp_path)]
                )
                if not verified_version:
                    raise RuntimeError("Downloaded yt-dlp binary failed '--version' smoke test.")

                os.replace(tmp_path, managed_path)
            except Exception:
                if tmp_path.exists():
                    tmp_path.unlink()
                raise

        return {
            "previous_version": previous["version"],
            "current_version": verified_version,
            "latest_version": latest_tag or verified_version,
            "source": "managed",
            "managed_path": str(managed_path),
            "updated": True,
        }

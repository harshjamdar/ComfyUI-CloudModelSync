"""Multi-threaded aria2c + async aiohttp download manager with WebSocket telemetry."""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import os
import re
import shutil
import struct
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    import aiofiles  # type: ignore
except ImportError:
    aiofiles = None

import aiohttp

from .model_classifier import ModelClassifier
from .token_vault import TokenVault

ARIA2_PROGRESS_RE = re.compile(
    r"\[#\w+\s+([0-9.]+[KMGTP]?i?B)/([0-9.]+[KMGTP]?i?B)\((\d+)%\).*?DL:([0-9.]+[KMGTP]?i?B)(?:\s+ETA:([^\]]+))?\]",
    re.I,
)

UNIT_MULTIPLIERS: dict[str, int] = {
    "B": 1,
    "KB": 1000,
    "KIB": 1024,
    "MB": 1000**2,
    "MIB": 1024**2,
    "GB": 1000**3,
    "GIB": 1024**3,
    "TB": 1000**4,
    "TIB": 1024**4,
}


def _parse_size_token(token: str) -> int:
    m = re.match(r"^([0-9.]+)\s*([A-Za-z]+)$", token.strip())
    if not m:
        return 0
    val = float(m.group(1))
    unit = m.group(2).upper()
    return int(val * UNIT_MULTIPLIERS.get(unit, 1))


def _parse_eta_seconds(eta_str: str | None) -> int:
    if not eta_str:
        return 0
    total = 0
    for val, unit in re.findall(r"(\d+)([hms])", eta_str.lower()):
        n = int(val)
        if unit == "h":
            total += n * 3600
        elif unit == "m":
            total += n * 60
        elif unit == "s":
            total += n
    return total


def _sanitize_relative_filename(filename: str) -> str:
    """Sanitize filename while preserving safe relative subdirectories."""
    cleaned = filename.strip().replace("\\", "/").lstrip("/")
    parts = [p for p in cleaned.split("/") if p and p not in (".", "..")]
    safe_parts = [re.sub(r'[<>:"|?*\x00-\x1f]', "_", p) for p in parts]
    if not safe_parts:
        return "model.safetensors"
    return "/".join(safe_parts)


@dataclass
class DownloadTask:
    """Represents a single queued, active, or completed model download."""

    task_id: str
    url: str
    filename: str
    model_type: str
    target_dir: str
    destination: str
    status: str = "queued"  # queued | downloading | completed | failed | cancelled
    engine: str = "pending"  # pending | aria2c | aiohttp | hf_transfer
    downloaded_bytes: int = 0
    total_bytes: int = 0
    percent: float = 0.0
    speed_bps: float = 0.0
    eta_seconds: int = 0
    expected_sha256: str | None = None
    actual_sha256: str | None = None
    sha256_verified: bool | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DownloadManager:
    """Manages concurrent cloud model downloads using aria2c with async Python fallback."""

    def __init__(
        self,
        token_vault: TokenVault,
        classifier: ModelClassifier,
        max_concurrent: int = 2,
    ) -> None:
        self.token_vault = token_vault
        self.classifier = classifier
        self.max_concurrent = max(1, max_concurrent)
        self.aria2c_path: str | None = shutil.which("aria2c")
        self.aria2c_connections: int = 16
        self.engine_preference: str = "auto"  # auto | aria2c | aiohttp | hf_transfer
        self.bandwidth_limit: str = ""  # e.g. "50M", "100M", or ""
        self.verify_sha256: bool = True

        self._tasks: dict[str, DownloadTask] = {}
        self._active_handles: dict[str, asyncio.Task[Any]] = {}
        self._active_procs: dict[str, asyncio.subprocess.Process] = {}
        self._semaphore: asyncio.Semaphore | None = None
        self._last_emit: dict[str, float] = {}

    def _get_semaphore(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(self.max_concurrent)
        return self._semaphore

    @staticmethod
    def _emit_ws(event_name: str, payload: dict[str, Any]) -> None:
        try:
            from server import PromptServer  # type: ignore

            inst = getattr(PromptServer, "instance", None)
            if inst is not None:
                inst.send_sync(event_name, payload)
        except Exception:
            pass

    def _emit_task_progress(self, task: DownloadTask, force: bool = False) -> None:
        now = time.monotonic()
        last = self._last_emit.get(task.task_id, 0.0)
        if not force and (now - last) < 0.30:
            return
        self._last_emit[task.task_id] = now
        task.updated_at = time.time()
        self._emit_ws("cloud_model_sync.progress", task.to_dict())

    def _emit_queue_update(self) -> None:
        self._emit_ws("cloud_model_sync.queue_update", {"tasks": self.list_tasks()})

    @staticmethod
    def _invalidate_comfy_cache() -> None:
        try:
            import folder_paths  # type: ignore

            if hasattr(folder_paths, "filename_list_cache") and isinstance(folder_paths.filename_list_cache, dict):
                folder_paths.filename_list_cache.clear()
        except Exception:
            pass

    def get_status(self) -> dict[str, Any]:
        tasks = list(self._tasks.values())
        return {
            "aria2c_available": bool(self.aria2c_path),
            "aria2c_path": self.aria2c_path,
            "hf_transfer_available": importlib.util.find_spec("hf_transfer") is not None,
            "max_concurrent": self.max_concurrent,
            "aria2c_connections": self.aria2c_connections,
            "engine_preference": self.engine_preference,
            "bandwidth_limit": self.bandwidth_limit,
            "verify_sha256": self.verify_sha256,
            "active_count": sum(1 for t in tasks if t.status in ("queued", "downloading")),
            "completed_count": sum(1 for t in tasks if t.status == "completed"),
            "failed_count": sum(1 for t in tasks if t.status == "failed"),
        }

    def get_settings(self) -> dict[str, Any]:
        """Return current downloader engine and concurrency settings."""
        return {
            "max_concurrent": self.max_concurrent,
            "aria2c_connections": self.aria2c_connections,
            "engine_preference": self.engine_preference,
            "bandwidth_limit": self.bandwidth_limit,
            "verify_sha256": self.verify_sha256,
            "aria2c_available": bool(self.aria2c_path),
            "hf_transfer_available": importlib.util.find_spec("hf_transfer") is not None,
        }

    def update_settings(
        self,
        max_concurrent: int | None = None,
        aria2c_connections: int | None = None,
        engine_preference: str | None = None,
        bandwidth_limit: str | None = None,
        verify_sha256: bool | None = None,
    ) -> dict[str, Any]:
        """Update downloader settings safely."""
        if max_concurrent is not None:
            val = max(1, min(8, int(max_concurrent)))
            if val != self.max_concurrent:
                self.max_concurrent = val
                self._semaphore = asyncio.Semaphore(self.max_concurrent)
        if aria2c_connections is not None:
            self.aria2c_connections = max(1, min(16, int(aria2c_connections)))
        if engine_preference is not None:
            pref = str(engine_preference).strip().lower()
            if pref in ("auto", "aria2c", "aiohttp", "hf_transfer"):
                self.engine_preference = pref
        if bandwidth_limit is not None:
            cleaned = str(bandwidth_limit).strip().upper()
            if cleaned == "" or re.match(r"^\d+[KMG]?$", cleaned):
                self.bandwidth_limit = cleaned
        if verify_sha256 is not None:
            self.verify_sha256 = bool(verify_sha256)
        return self.get_settings()

    def list_tasks(self) -> list[dict[str, Any]]:
        ordered = sorted(self._tasks.values(), key=lambda t: t.created_at, reverse=True)
        return [t.to_dict() for t in ordered]

    @staticmethod
    def _normalize_download_url(url: str) -> str:
        """Convert Hugging Face /blob/ web URLs to direct /resolve/ download URLs."""
        cleaned = url.strip()
        m = re.match(r"^(https?://(?:huggingface\.co|hf\.co)/[^/]+/[^/]+)/blob/([^/]+/.+)$", cleaned, re.I)
        if m:
            return f"{m.group(1)}/resolve/{m.group(2)}"
        return cleaned

    @staticmethod
    def _validate_downloaded_file(path: Path) -> str | None:
        """Reject HTML/JSON error pages and malformed .safetensors files."""
        if not path.exists():
            return "Downloaded file does not exist on disk"
        size = path.stat().st_size
        if size == 0:
            return "Downloaded file is empty (0 bytes)"

        with open(path, "rb") as f:
            head = f.read(512)

        stripped = head.lstrip()
        lower_prefix = stripped[:64].lower()
        if (
            lower_prefix.startswith(b"<!doctype html")
            or lower_prefix.startswith(b"<html")
            or lower_prefix.startswith(b"<head")
            or lower_prefix.startswith(b"<?xml")
            or lower_prefix.startswith(b'{"error"')
        ):
            return (
                "Server returned an HTML/error page instead of a model file "
                "(check if the URL is a direct download link or requires an HF_TOKEN / CIVITAI_API_KEY)."
            )

        if path.suffix.lower() == ".safetensors":
            if len(head) < 10:
                return "Invalid .safetensors file: file is too small"
            header_len = struct.unpack("<Q", head[:8])[0]
            if header_len == 0 or header_len > 100 * 1024 * 1024 or not head[8:16].lstrip().startswith(b"{"):
                return (
                    "Downloaded file is not a valid .safetensors binary "
                    "(server likely returned a webpage or login redirect)."
                )
        return None

    def enqueue(
        self,
        url: str,
        filename: str,
        model_type: str,
        target_dir: str | None = None,
        total_bytes: int = 0,
        expected_sha256: str | None = None,
    ) -> DownloadTask:
        """Create and schedule a new download task."""
        safe_rel = _sanitize_relative_filename(filename)
        resolved_dir = target_dir or self.classifier.resolve_target_directory(model_type)
        dest_path = Path(resolved_dir) / safe_rel
        normalized_url = self._normalize_download_url(url)

        task = DownloadTask(
            task_id=uuid.uuid4().hex[:12],
            url=normalized_url,
            filename=safe_rel,
            model_type=model_type,
            target_dir=str(Path(resolved_dir)),
            destination=str(dest_path),
            total_bytes=max(0, int(total_bytes)),
            expected_sha256=expected_sha256.strip().lower() if expected_sha256 else None,
        )
        self._tasks[task.task_id] = task
        self._emit_queue_update()

        loop = asyncio.get_running_loop()
        handle = loop.create_task(self._run_task(task))
        self._active_handles[task.task_id] = handle
        return task

    async def cancel(self, task_id: str) -> bool:
        """Cancel a queued or active download task."""
        task = self._tasks.get(task_id)
        if not task:
            return False
        if task.status in ("completed", "cancelled"):
            return True

        task.status = "cancelled"
        task.error = "Cancelled by user"

        proc = self._active_procs.get(task_id)
        if proc and proc.returncode is None:
            try:
                proc.terminate()
            except ProcessLookupError:
                pass

        handle = self._active_handles.get(task_id)
        if handle and not handle.done():
            handle.cancel()

        self._emit_task_progress(task, force=True)
        self._emit_queue_update()
        return True

    def retry(self, task_id: str) -> DownloadTask | None:
        """Re-queue a failed or cancelled download task."""
        old = self._tasks.get(task_id)
        if not old:
            return None
        return self.enqueue(
            url=old.url,
            filename=old.filename,
            model_type=old.model_type,
            target_dir=old.target_dir,
            total_bytes=old.total_bytes,
            expected_sha256=old.expected_sha256,
        )

    def clear_finished(self) -> int:
        """Remove completed, failed, and cancelled tasks from the queue list."""
        removable = [
            tid for tid, t in self._tasks.items()
            if t.status in ("completed", "failed", "cancelled")
        ]
        for tid in removable:
            self._tasks.pop(tid, None)
            self._last_emit.pop(tid, None)
        self._emit_queue_update()
        return len(removable)

    @staticmethod
    def _compute_sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                buf = f.read(4 * 1024 * 1024)
                if not buf:
                    break
                digest.update(buf)
        return digest.hexdigest().lower()

    async def _run_task(self, task: DownloadTask) -> None:
        sem = self._get_semaphore()
        try:
            async with sem:
                if task.status == "cancelled":
                    return

                dest = Path(task.destination)
                dest.parent.mkdir(parents=True, exist_ok=True)

                # Verify available disk space when total_bytes is known
                if task.total_bytes > 0:
                    usage = shutil.disk_usage(dest.parent)
                    if usage.free < task.total_bytes + (32 * 1024 * 1024):
                        raise RuntimeError(
                            f"Insufficient disk space: need {task.total_bytes / (1024**3):.2f} GB, "
                            f"available {usage.free / (1024**3):.2f} GB"
                        )

                task.status = "downloading"
                self._emit_task_progress(task, force=True)

                auth_url, headers = self.token_vault.get_auth_for_url(task.url)
                pref = self.engine_preference

                used_hf_transfer = False
                if pref == "hf_transfer" and self._is_hf_resolve_url(task.url):
                    used_hf_transfer = await self._download_with_hf_transfer(task)

                if not used_hf_transfer:
                    if pref == "aiohttp":
                        await self._download_with_aiohttp(task, auth_url, headers)
                    elif self.aria2c_path and pref in ("auto", "aria2c", "hf_transfer"):
                        try:
                            await self._download_with_aria2c(task, auth_url, headers)
                        except _Aria2FallbackError:
                            if task.status == "cancelled":
                                return
                            await self._download_with_aiohttp(task, auth_url, headers)
                    else:
                        await self._download_with_aiohttp(task, auth_url, headers)

                if task.status != "cancelled":
                    validation_err = await asyncio.to_thread(self._validate_downloaded_file, dest)
                    if validation_err:
                        dest.unlink(missing_ok=True)
                        raise RuntimeError(validation_err)

                    if self.verify_sha256 and task.expected_sha256 and dest.exists():
                        actual = await asyncio.to_thread(self._compute_sha256, dest)
                        task.actual_sha256 = actual
                        if actual != task.expected_sha256.lower():
                            task.sha256_verified = False
                            raise RuntimeError(
                                f"SHA-256 verification failed: expected {task.expected_sha256[:12]}..., "
                                f"got {actual[:12]}..."
                            )
                        task.sha256_verified = True

                    task.status = "completed"
                    if task.total_bytes > 0:
                        task.downloaded_bytes = task.total_bytes
                    elif dest.exists():
                        task.downloaded_bytes = dest.stat().st_size
                        task.total_bytes = task.downloaded_bytes
                    task.percent = 100.0
                    task.speed_bps = 0.0
                    task.eta_seconds = 0
                    self._invalidate_comfy_cache()
                    self._emit_task_progress(task, force=True)
                    self._emit_queue_update()

        except asyncio.CancelledError:
            if task.status != "cancelled":
                task.status = "cancelled"
                task.error = "Cancelled"
            self._emit_task_progress(task, force=True)
            self._emit_queue_update()
        except Exception as exc:
            if task.status != "cancelled":
                task.status = "failed"
                task.error = str(exc)
                task.speed_bps = 0.0
            self._emit_task_progress(task, force=True)
            self._emit_queue_update()
        finally:
            self._active_handles.pop(task.task_id, None)
            self._active_procs.pop(task.task_id, None)

    async def _download_with_aria2c(
        self,
        task: DownloadTask,
        auth_url: str,
        headers: dict[str, str],
    ) -> None:
        assert self.aria2c_path is not None
        task.engine = "aria2c"
        self._emit_task_progress(task, force=True)

        dest = Path(task.destination)
        conns = str(self.aria2c_connections)
        cmd = [
            self.aria2c_path,
            "-x", conns,
            "-s", conns,
            "-k", "1M",
            "--continue=true",
            "--auto-file-renaming=false",
            "--allow-overwrite=true",
            "--summary-interval=1",
            "--console-log-level=notice",
            "--dir", str(dest.parent),
            "--out", dest.name,
        ]
        if self.bandwidth_limit:
            cmd.append(f"--max-overall-download-limit={self.bandwidth_limit}")
        for k, v in headers.items():
            cmd.extend(["--header", f"{k}: {v}"])
        cmd.append(auth_url)

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        self._active_procs[task.task_id] = proc

        tail_lines: list[str] = []
        assert proc.stdout is not None
        while True:
            raw_line = await proc.stdout.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            tail_lines.append(line)
            if len(tail_lines) > 15:
                tail_lines.pop(0)

            m = ARIA2_PROGRESS_RE.search(line)
            if m:
                dl_bytes = _parse_size_token(m.group(1))
                tot_bytes = _parse_size_token(m.group(2))
                pct = float(m.group(3))
                spd_bps = float(_parse_size_token(m.group(4)))
                eta_sec = _parse_eta_seconds(m.group(5))

                task.downloaded_bytes = dl_bytes
                if tot_bytes > 0:
                    task.total_bytes = tot_bytes
                task.percent = pct
                task.speed_bps = spd_bps
                task.eta_seconds = eta_sec
                self._emit_task_progress(task)

        rc = await proc.wait()
        if task.status == "cancelled":
            return
        if rc == 0 and dest.exists():
            return

        joined_tail = " | ".join(tail_lines[-5:])
        if any(code in joined_tail for code in ("401", "403", "404")):
            raise RuntimeError(f"aria2c HTTP error ({rc}): {joined_tail}")
        raise _Aria2FallbackError(f"aria2c exited with code {rc}: {joined_tail}")

    async def _download_with_aiohttp(
        self,
        task: DownloadTask,
        auth_url: str,
        headers: dict[str, str],
    ) -> None:
        task.engine = "aiohttp"
        self._emit_task_progress(task, force=True)

        dest = Path(task.destination)
        part_path = dest.with_name(dest.name + ".part")
        existing_bytes = part_path.stat().st_size if part_path.exists() else 0

        req_headers = dict(headers)
        if existing_bytes > 0:
            req_headers["Range"] = f"bytes={existing_bytes}-"

        initial_host = (urlparse(auth_url).hostname or "").lower()
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=30, sock_read=120)

        async with aiohttp.ClientSession(timeout=timeout) as session:
            # Handle redirects manually so Authorization headers are stripped on cross-host
            # redirects (e.g. Hugging Face / Civitai -> AWS S3 / Cloudflare R2 pre-signed URLs).
            current_url = auth_url
            current_headers = dict(req_headers)
            resp: aiohttp.ClientResponse | None = None

            for _ in range(8):
                resp = await session.get(current_url, headers=current_headers, allow_redirects=False)
                if resp.status in (301, 302, 303, 307, 308):
                    location = resp.headers.get("Location")
                    await resp.release()
                    if not location:
                        raise RuntimeError(f"Redirect HTTP {resp.status} missing Location header")
                    next_url = str(resp.url.join(aiohttp.client.URL(location)))
                    next_host = (urlparse(next_url).hostname or "").lower()
                    if next_host != initial_host:
                        current_headers.pop("Authorization", None)
                    current_url = next_url
                    continue
                break

            assert resp is not None
            try:
                if resp.status == 416 and dest.exists():
                    return
                if resp.status >= 400:
                    raise RuntimeError(f"HTTP {resp.status} while downloading {task.filename}")

                is_resume = resp.status == 206 and existing_bytes > 0
                mode = "ab" if is_resume else "wb"
                downloaded = existing_bytes if is_resume else 0

                cl_hdr = resp.headers.get("Content-Length")
                if is_resume:
                    cr_hdr = resp.headers.get("Content-Range", "")
                    if "/" in cr_hdr and cr_hdr.split("/")[-1].strip().isdigit():
                        total_bytes = int(cr_hdr.split("/")[-1].strip())
                    elif cl_hdr and cl_hdr.isdigit():
                        total_bytes = downloaded + int(cl_hdr)
                    else:
                        total_bytes = task.total_bytes
                else:
                    total_bytes = int(cl_hdr) if (cl_hdr and cl_hdr.isdigit()) else task.total_bytes

                task.downloaded_bytes = downloaded
                task.total_bytes = total_bytes

                start_time = time.monotonic()
                bytes_since_start = 0
                limit_bps = _parse_size_token(self.bandwidth_limit) if self.bandwidth_limit else 0

                async def _update_progress(chunk_len: int) -> None:
                    nonlocal downloaded, bytes_since_start
                    downloaded += chunk_len
                    bytes_since_start += chunk_len
                    elapsed = max(0.001, time.monotonic() - start_time)
                    if limit_bps > 0:
                        expected_elapsed = bytes_since_start / limit_bps
                        if expected_elapsed > elapsed:
                            await asyncio.sleep(expected_elapsed - elapsed)
                            elapsed = max(0.001, time.monotonic() - start_time)
                    speed_bps = bytes_since_start / elapsed
                    task.downloaded_bytes = downloaded
                    task.speed_bps = speed_bps
                    if total_bytes > 0:
                        task.percent = min(100.0, round((downloaded / total_bytes) * 100.0, 2))
                        remaining = max(0, total_bytes - downloaded)
                        task.eta_seconds = int(remaining / speed_bps) if speed_bps > 0 else 0
                    self._emit_task_progress(task)

                if aiofiles is not None:
                    async with aiofiles.open(part_path, mode) as out_file:
                        async for chunk in resp.content.iter_chunked(1024 * 1024):
                            if task.status == "cancelled":
                                return
                            await out_file.write(chunk)
                            await _update_progress(len(chunk))
                else:
                    with open(part_path, mode) as out_file:
                        async for chunk in resp.content.iter_chunked(1024 * 1024):
                            if task.status == "cancelled":
                                return
                            await asyncio.to_thread(out_file.write, chunk)
                            await _update_progress(len(chunk))
            finally:
                await resp.release()

        os.replace(part_path, dest)

    @staticmethod
    def _is_hf_resolve_url(url: str) -> bool:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return host in ("huggingface.co", "hf.co") and "/resolve/" in parsed.path

    async def _download_with_hf_transfer(self, task: DownloadTask) -> bool:
        """Attempt ultra-fast Hugging Face download via hf_transfer if installed."""
        if importlib.util.find_spec("hf_transfer") is None or importlib.util.find_spec("huggingface_hub") is None:
            return False
        parsed = urlparse(task.url)
        parts = [p for p in parsed.path.split("/") if p]
        # Expected: /<owner>/<repo>/resolve/<revision>/<file_path...>
        if "resolve" not in parts:
            return False
        res_idx = parts.index("resolve")
        if res_idx < 2 or len(parts) <= res_idx + 2:
            return False
        repo_id = f"{parts[0]}/{parts[1]}"
        revision = parts[res_idx + 1]
        repo_filename = "/".join(parts[res_idx + 2 :])

        task.engine = "hf_transfer"
        self._emit_task_progress(task, force=True)

        hf_token, _ = self.token_vault.get_hf_token()
        dest = Path(task.destination)

        def _sync_hf_dl() -> str:
            from huggingface_hub import hf_hub_download  # type: ignore

            prev_val = os.environ.get("HF_HUB_ENABLE_HF_TRANSFER")
            os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
            try:
                downloaded_path = hf_hub_download(
                    repo_id=repo_id,
                    filename=repo_filename,
                    revision=revision,
                    token=hf_token or None,
                    local_dir=str(dest.parent),
                )
                return str(downloaded_path)
            finally:
                if prev_val is None:
                    os.environ.pop("HF_HUB_ENABLE_HF_TRANSFER", None)
                else:
                    os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = prev_val

        try:
            dl_path = Path(await asyncio.to_thread(_sync_hf_dl))
            if dl_path.exists() and dl_path.resolve() != dest.resolve():
                shutil.move(str(dl_path), str(dest))
            return dest.exists()
        except Exception:
            return False


class _Aria2FallbackError(Exception):
    """Signals that aria2c failed with a transient/non-HTTP-auth error and aiohttp should retry."""

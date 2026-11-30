"""Autonomous model URL resolver across workflow metadata, Hugging Face Hub, and Civitai."""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlparse

import aiohttp

from .model_classifier import MODEL_EXTENSIONS, ModelClassifier
from .token_vault import TokenVault

COMFY_MANAGER_MODEL_LIST_URL = "https://raw.githubusercontent.com/ltdrdata/ComfyUI-Manager/main/model-list.json"
COMFY_MANAGER_CACHE_TTL = 86400.0
COMFY_ORG_INDEX_TTL = 21600.0
HF_NOISE_TOKENS = frozenset({
    "bf16", "fp16", "fp8", "fp32", "e4m3fn", "e5m2", "scaled", "gguf",
    "base", "medium", "small", "large", "pruned", "emaonly", "ema",
    "safetensors", "ckpt", "pt", "pth", "bin",
})

PRIORITY_HF_AUTHORS: tuple[str, ...] = (
    "Comfy-Org",
    "Kijai",
    "city96",
    "black-forest-labs",
    "stabilityai",
    "lllyasviel",
    "Lightricks",
    "Wan-AI",
)

HF_BLOB_RE = re.compile(r"^(https?://(?:huggingface\.co|hf\.co)/[^/]+/[^/]+)/blob/([^/]+/.+)$", re.I)
CIVITAI_MODEL_URL_RE = re.compile(r"https?://(?:www\.)?civitai\.com/models/(\d+)(?:[/?#].*)?$", re.I)
CIVITAI_VERSION_QUERY_RE = re.compile(r"[?&]modelVersionId=(\d+)", re.I)


@dataclass
class ResolutionResult:
    """Result of resolving a missing model filename to a direct download URL."""

    filename: str
    resolved_url: str | None
    source: str
    size_bytes: int = 0
    sha256: str | None = None
    repo_id: str | None = None
    model_type_hint: str | None = None
    requires_auth: bool = False
    confidence: float = 0.0
    details: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _strip_ext(name: str) -> str:
    return Path(name).stem.lower()


def _parse_content_disposition(header_val: str | None) -> str | None:
    if not header_val:
        return None
    # RFC 5987 filename*=UTF-8''...
    m_star = re.search(r"filename\*\s*=\s*UTF-8''([^;]+)", header_val, re.I)
    if m_star:
        return Path(unquote(m_star.group(1).strip().strip('"'))).name
    m_plain = re.search(r'filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\s]+)', header_val, re.I)
    if m_plain:
        raw = m_plain.group(1) or m_plain.group(2)
        return Path(unquote(raw.strip())).name
    return None


class ModelResolver:
    """Finds direct download URLs for missing ComfyUI models."""

    def __init__(self, token_vault: TokenVault, classifier: ModelClassifier) -> None:
        self.token_vault = token_vault
        self.classifier = classifier
        self._cm_index_cache: list[dict[str, Any]] | None = None
        self._cm_index_fetched_at: float = 0.0
        self._cm_cache_path = Path.home() / ".config" / "comfyui_cloud_model_sync" / "model_list_cache.json"
        self._comfy_org_index: dict[str, tuple[str, str, dict[str, Any]]] | None = None
        self._comfy_org_fetched_at: float = 0.0

    @staticmethod
    def normalize_hf_url(url: str) -> str:
        """Convert Hugging Face /blob/ web URLs to direct /resolve/ download URLs."""
        cleaned = url.strip()
        m = HF_BLOB_RE.match(cleaned)
        if m:
            return f"{m.group(1)}/resolve/{m.group(2)}"
        return cleaned

    async def _probe_url_metadata(
        self,
        url: str,
        session: aiohttp.ClientSession,
    ) -> dict[str, Any]:
        """Probe URL via authenticated HEAD (with Range GET fallback) for size, filename, and auth status."""
        auth_url, headers = self.token_vault.get_auth_for_url(url)
        info: dict[str, Any] = {
            "status": 0,
            "final_url": url,
            "size_bytes": 0,
            "filename": None,
            "requires_auth": False,
        }
        try:
            async with session.head(auth_url, headers=headers, allow_redirects=True) as resp:
                info["status"] = resp.status
                info["final_url"] = str(resp.url)
                if resp.status in (401, 403):
                    info["requires_auth"] = True
                    return info
                if resp.status < 400:
                    cl = resp.headers.get("Content-Length")
                    if cl and cl.isdigit():
                        info["size_bytes"] = int(cl)
                    cd_name = _parse_content_disposition(resp.headers.get("Content-Disposition"))
                    if cd_name:
                        info["filename"] = cd_name
                    return info
        except Exception:
            pass

        # Fallback: Range GET 0-0 for servers that reject HEAD
        range_headers = dict(headers)
        range_headers["Range"] = "bytes=0-0"
        try:
            async with session.get(auth_url, headers=range_headers, allow_redirects=True) as resp:
                info["status"] = resp.status
                info["final_url"] = str(resp.url)
                if resp.status in (401, 403):
                    info["requires_auth"] = True
                    return info
                if resp.status in (200, 206):
                    cr = resp.headers.get("Content-Range")
                    if cr and "/" in cr:
                        total_part = cr.split("/")[-1].strip()
                        if total_part.isdigit():
                            info["size_bytes"] = int(total_part)
                    elif resp.headers.get("Content-Length", "").isdigit():
                        info["size_bytes"] = int(resp.headers["Content-Length"])
                    cd_name = _parse_content_disposition(resp.headers.get("Content-Disposition"))
                    if cd_name:
                        info["filename"] = cd_name
        except Exception:
            pass
        return info

    async def _search_hf_repos(
        self,
        session: aiohttp.ClientSession,
        params: dict[str, Any],
        headers: dict[str, str],
    ) -> list[dict[str, Any]]:
        try:
            async with session.get(
                "https://huggingface.co/api/models",
                params=params,
                headers=headers,
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                return data if isinstance(data, list) else []
        except Exception:
            return []

    async def _get_hf_repo_details(
        self,
        session: aiohttp.ClientSession,
        repo_id: str,
        headers: dict[str, str],
    ) -> dict[str, Any] | None:
        try:
            async with session.get(
                f"https://huggingface.co/api/models/{repo_id}",
                params={"blobs": "true"},
                headers=headers,
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                return data if isinstance(data, dict) else None
        except Exception:
            return None

    @staticmethod
    def _build_hf_search_queries(stem: str) -> list[str]:
        """Build progressive HF search queries preserving version digits and stripping dtype/variant noise."""
        raw_tokens = [t for t in re.split(r"[_\-]+", stem.strip()) if t]
        meaningful = [t for t in raw_tokens if t.lower() not in HF_NOISE_TOKENS and (len(t) > 1 or t.isdigit())]
        if not meaningful:
            meaningful = [t for t in raw_tokens if len(t) > 1 or t.isdigit()] or [stem]

        queries: list[str] = []
        for n in (3, 2, 1):
            if len(meaningful) >= n:
                q = " ".join(meaningful[:n])
                if q not in queries:
                    queries.append(q)
        return queries

    async def _get_comfy_org_file_index(
        self,
        session: aiohttp.ClientSession,
        headers: dict[str, str],
    ) -> dict[str, tuple[str, str, dict[str, Any]]]:
        """Fetch and cache filename -> (repo_id, rfilename, repo_meta) across Comfy-Org repos."""
        now = time.time()
        if self._comfy_org_index is not None and (now - self._comfy_org_fetched_at) < COMFY_ORG_INDEX_TTL:
            return self._comfy_org_index

        index: dict[str, tuple[str, str, dict[str, Any]]] = {}
        try:
            async with session.get(
                "https://huggingface.co/api/models",
                params={"author": "Comfy-Org", "full": "true", "limit": "250"},
                headers=headers,
            ) as resp:
                if resp.status == 200:
                    repos = await resp.json()
                    if isinstance(repos, list):
                        for repo in repos:
                            rid = str(repo.get("id") or "")
                            if not rid:
                                continue
                            for sib in repo.get("siblings") or []:
                                rname = str(sib.get("rfilename") or "")
                                if any(rname.lower().endswith(ext) for ext in MODEL_EXTENSIONS):
                                    bname = Path(rname).name.lower()
                                    if bname not in index:
                                        index[bname] = (rid, rname, repo)
                        self._comfy_org_index = index
                        self._comfy_org_fetched_at = now
        except Exception:
            pass
        return self._comfy_org_index or index

    async def _resolve_via_huggingface(
        self,
        filename: str,
        session: aiohttp.ClientSession,
    ) -> ResolutionResult | None:
        """Search Hugging Face Hub for an exact filename match across Comfy-Org, priority, and general repos."""
        basename = Path(filename.replace("\\", "/")).name
        stem = _strip_ext(basename)
        hf_token, _ = self.token_vault.get_hf_token()
        headers: dict[str, str] = {}
        if hf_token:
            headers["Authorization"] = f"Bearer {hf_token}"

        target_lower = basename.lower()
        norm_rel_lower = filename.replace("\\", "/").lstrip("/").lower()

        matched_repo_id: str | None = None
        matched_rfilename: str | None = None
        matched_meta: dict[str, Any] = {}

        # Fast path: O(1) lookup in Comfy-Org official repo index
        comfy_index = await self._get_comfy_org_file_index(session, headers)
        if target_lower in comfy_index:
            matched_repo_id, matched_rfilename, matched_meta = comfy_index[target_lower]

        if not matched_repo_id:
            # Build progressive candidate search queries
            queries = self._build_hf_search_queries(stem)
            primary_q = queries[0]

            # Query priority ComfyUI authors + progressive general searches concurrently
            tasks = [
                self._search_hf_repos(
                    session,
                    {"author": author, "search": primary_q, "limit": "8", "full": "true"},
                    headers,
                )
                for author in PRIORITY_HF_AUTHORS[:4]
            ]
            for q in queries:
                tasks.append(
                    self._search_hf_repos(
                        session,
                        {"search": q, "sort": "downloads", "direction": "-1", "limit": "12", "full": "true"},
                        headers,
                    )
                )

            batches = await asyncio.gather(*tasks, return_exceptions=True)
            seen_repos: set[str] = set()
            candidate_repos: list[dict[str, Any]] = []
            for batch in batches:
                if not isinstance(batch, list):
                    continue
                for repo in batch:
                    rid = repo.get("id")
                    if rid and rid not in seen_repos:
                        seen_repos.add(rid)
                        candidate_repos.append(repo)

            # Prioritize trusted ComfyUI authors first
            def _repo_priority(r: dict[str, Any]) -> tuple[int, int]:
                rid = str(r.get("id") or "")
                author = rid.split("/")[0] if "/" in rid else ""
                is_priority = 1 if author in PRIORITY_HF_AUTHORS else 0
                downloads = int(r.get("downloads") or 0)
                return (is_priority, downloads)

            candidate_repos.sort(key=_repo_priority, reverse=True)

            # First pass: inspect siblings already returned by list_models(full=true)
            for repo in candidate_repos[:25]:
                siblings = repo.get("siblings") or []
                for sib in siblings:
                    rname = str(sib.get("rfilename") or "")
                    r_lower = rname.lower()
                    if r_lower == norm_rel_lower or Path(rname).name.lower() == target_lower:
                        matched_repo_id = repo.get("id")
                        matched_rfilename = rname
                        matched_meta = repo
                        break
                if matched_repo_id:
                    break

            # Second pass: fetch full repo details for top 5 priority repos if siblings weren't included
            if not matched_repo_id:
                detail_tasks = [
                    self._get_hf_repo_details(session, str(repo["id"]), headers)
                    for repo in candidate_repos[:5]
                    if repo.get("id")
                ]
                details_list = await asyncio.gather(*detail_tasks, return_exceptions=True)
                for repo in details_list:
                    if not isinstance(repo, dict):
                        continue
                    for sib in repo.get("siblings") or []:
                        rname = str(sib.get("rfilename") or "")
                        if Path(rname).name.lower() == target_lower:
                            matched_repo_id = repo.get("id")
                            matched_rfilename = rname
                            matched_meta = repo
                            break
                    if matched_repo_id:
                        break

        if not matched_repo_id or not matched_rfilename:
            return None

        # Fetch blob size/sha256 if missing
        size_bytes = 0
        sha256 = None
        for sib in matched_meta.get("siblings") or []:
            if sib.get("rfilename") == matched_rfilename:
                lfs = sib.get("lfs") or {}
                size_bytes = int(lfs.get("size") or sib.get("size") or 0)
                sha256 = lfs.get("sha256")
                break

        if size_bytes == 0:
            full_info = await self._get_hf_repo_details(session, matched_repo_id, headers)
            if full_info:
                matched_meta = full_info
                for sib in full_info.get("siblings") or []:
                    if sib.get("rfilename") == matched_rfilename:
                        lfs = sib.get("lfs") or {}
                        size_bytes = int(lfs.get("size") or sib.get("size") or 0)
                        sha256 = lfs.get("sha256")
                        break

        encoded_path = quote(matched_rfilename, safe="/")
        resolve_url = f"https://huggingface.co/{matched_repo_id}/resolve/main/{encoded_path}"
        is_gated = bool(matched_meta.get("gated")) or bool(matched_meta.get("private"))

        cls = self.classifier.classify(
            filename=matched_rfilename,
            url=resolve_url,
            repo_id=matched_repo_id,
        )

        return ResolutionResult(
            filename=filename,
            resolved_url=resolve_url,
            source="huggingface",
            size_bytes=size_bytes,
            sha256=sha256,
            repo_id=matched_repo_id,
            model_type_hint=cls.model_type,
            requires_auth=is_gated,
            confidence=0.95,
            details=f"Matched '{matched_rfilename}' in Hugging Face repo '{matched_repo_id}'",
        )

    async def _resolve_via_civitai(
        self,
        filename: str,
        session: aiohttp.ClientSession,
    ) -> ResolutionResult | None:
        """Search Civitai API by filename stem for matching model file."""
        basename = Path(filename.replace("\\", "/")).name
        stem = _strip_ext(basename)
        clean_query = re.sub(r"[_\-.]+", " ", stem).strip()

        civ_key, _ = self.token_vault.get_civitai_key()
        headers: dict[str, str] = {}
        if civ_key:
            headers["Authorization"] = f"Bearer {civ_key}"

        try:
            async with session.get(
                "https://civitai.com/api/v1/models",
                params={"query": clean_query, "limit": "10"},
                headers=headers,
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
        except Exception:
            return None

        items = data.get("items") or []
        target_lower = basename.lower()
        target_stem = stem.lower()

        best_match: tuple[int, dict[str, Any], dict[str, Any]] | None = None
        for model in items:
            for version in model.get("modelVersions") or []:
                for file_obj in version.get("files") or []:
                    fname = str(file_obj.get("name") or "")
                    fname_lower = fname.lower()
                    score = 0
                    if fname_lower == target_lower:
                        score = 100
                    elif _strip_ext(fname) == target_stem:
                        score = 80
                    if score > 0 and (best_match is None or score > best_match[0]):
                        best_match = (score, model, file_obj)

        if not best_match:
            return None

        score, model, file_obj = best_match
        download_url = file_obj.get("downloadUrl")
        if not download_url:
            return None

        size_kb = float(file_obj.get("sizeKB") or 0)
        size_bytes = int(size_kb * 1024)
        hashes = file_obj.get("hashes") or {}
        sha256 = hashes.get("SHA256")
        civitai_type = str(model.get("type") or "")

        cls = self.classifier.classify(
            filename=basename,
            url=download_url,
            civitai_type=civitai_type,
        )

        return ResolutionResult(
            filename=filename,
            resolved_url=download_url,
            source="civitai",
            size_bytes=size_bytes,
            sha256=sha256,
            repo_id=str(model.get("name") or ""),
            model_type_hint=cls.model_type,
            requires_auth=bool(civ_key),
            confidence=0.92 if score == 100 else 0.80,
            details=f"Matched Civitai model '{model.get('name')}' ({file_obj.get('name')})",
        )

    async def _get_comfy_manager_index(self, session: aiohttp.ClientSession) -> list[dict[str, Any]]:
        now = time.time()
        if self._cm_index_cache is not None and (now - self._cm_index_fetched_at) < COMFY_MANAGER_CACHE_TTL:
            return self._cm_index_cache

        if self._cm_cache_path.exists():
            try:
                mtime = self._cm_cache_path.stat().st_mtime
                if (now - mtime) < COMFY_MANAGER_CACHE_TTL:
                    parsed = json.loads(self._cm_cache_path.read_text(encoding="utf-8"))
                    models = parsed.get("models") if isinstance(parsed, dict) else parsed
                    if isinstance(models, list):
                        self._cm_index_cache = models
                        self._cm_index_fetched_at = mtime
                        return models
            except Exception:
                pass

        try:
            async with session.get(COMFY_MANAGER_MODEL_LIST_URL) as resp:
                if resp.status == 200:
                    raw_text = await resp.text()
                    parsed = json.loads(raw_text)
                    models = parsed.get("models") if isinstance(parsed, dict) else []
                    if isinstance(models, list):
                        self._cm_index_cache = models
                        self._cm_index_fetched_at = now
                        try:
                            self._cm_cache_path.parent.mkdir(parents=True, exist_ok=True)
                            self._cm_cache_path.write_text(raw_text, encoding="utf-8")
                        except Exception:
                            pass
                        return models
        except Exception:
            pass
        return self._cm_index_cache or []

    async def _resolve_via_comfy_manager(
        self,
        filename: str,
        session: aiohttp.ClientSession,
    ) -> ResolutionResult | None:
        """Check ComfyUI-Manager's community model-list.json for an exact filename match."""
        models = await self._get_comfy_manager_index(session)
        if not models:
            return None

        target_lower = Path(filename.replace("\\", "/")).name.lower()
        for entry in models:
            if not isinstance(entry, dict):
                continue
            entry_fn = Path(str(entry.get("filename") or "")).name.lower()
            entry_url = str(entry.get("url") or "").strip()
            if entry_fn == target_lower and entry_url.startswith(("http://", "https://")):
                normalized = self.normalize_hf_url(entry_url)
                save_path = str(entry.get("save_path") or "")
                emb_dir = save_path if save_path and save_path != "default" else None
                cls = self.classifier.classify(
                    filename=filename,
                    url=normalized,
                    embedded_directory=emb_dir,
                )
                return ResolutionResult(
                    filename=filename,
                    resolved_url=normalized,
                    source="comfyui_manager",
                    size_bytes=0,
                    repo_id=str(entry.get("name") or ""),
                    model_type_hint=cls.model_type,
                    requires_auth=False,
                    confidence=0.94,
                    details=f"Matched in ComfyUI-Manager community index ({entry.get('name', entry_fn)})",
                )
        return None

    async def resolve_model(
        self,
        filename: str,
        model_type: str | None = None,
        embedded_url: str | None = None,
        node_type: str | None = None,
    ) -> ResolutionResult:
        """Resolve a missing model filename using workflow URL, ComfyUI-Manager, HF Hub, and Civitai."""
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            # Stage 1: Embedded workflow URL
            if embedded_url and embedded_url.strip().startswith(("http://", "https://")):
                normalized = self.normalize_hf_url(embedded_url.strip())
                probe = await self._probe_url_metadata(normalized, session)
                if probe["status"] in (200, 206, 401, 403):
                    cls = self.classifier.classify(
                        filename=filename,
                        node_type=node_type,
                        url=normalized,
                    )
                    return ResolutionResult(
                        filename=filename,
                        resolved_url=normalized,
                        source="workflow_embedded",
                        size_bytes=probe["size_bytes"],
                        model_type_hint=model_type or cls.model_type,
                        requires_auth=probe["requires_auth"],
                        confidence=0.98,
                        details="Resolved directly from embedded workflow URL",
                    )

            # Stage 1.5: ComfyUI-Manager community model-list.json
            cm_res = await self._resolve_via_comfy_manager(filename, session)
            if cm_res:
                return cm_res

            # Stage 2: Hugging Face Hub API
            hf_res = await self._resolve_via_huggingface(filename, session)
            if hf_res:
                return hf_res

            # Stage 3: Civitai API
            civ_res = await self._resolve_via_civitai(filename, session)
            if civ_res:
                return civ_res

        return ResolutionResult(
            filename=filename,
            resolved_url=None,
            source="unresolved",
            model_type_hint=model_type,
            confidence=0.0,
            details="Could not locate an exact match on ComfyUI-Manager, Hugging Face Hub, or Civitai; paste a direct URL manually.",
        )

    async def resolve_batch(
        self,
        items: list[dict[str, Any]],
        concurrency: int = 4,
    ) -> list[dict[str, Any]]:
        """Resolve multiple missing models concurrently."""
        semaphore = asyncio.Semaphore(max(1, concurrency))

        async def _worker(item: dict[str, Any]) -> dict[str, Any]:
            async with semaphore:
                res = await self.resolve_model(
                    filename=str(item.get("filename") or ""),
                    model_type=item.get("model_type"),
                    embedded_url=item.get("embedded_url"),
                    node_type=item.get("node_type"),
                )
                return res.to_dict()

        return await asyncio.gather(*[_worker(item) for item in items])

    async def inspect_url(
        self,
        url: str,
        filename_override: str | None = None,
        model_type_override: str | None = None,
    ) -> dict[str, Any]:
        """Inspect any URL (HF, Civitai, or direct), resolve filename/size, and classify model type."""
        cleaned = self.normalize_hf_url(url.strip())
        civitai_type: str | None = None
        civitai_filename: str | None = None
        civitai_size: int = 0
        repo_id: str | None = None

        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            # Handle Civitai web page URLs: https://civitai.com/models/12345?modelVersionId=67890
            m_civ = CIVITAI_MODEL_URL_RE.match(cleaned)
            if m_civ:
                model_id = m_civ.group(1)
                m_ver = CIVITAI_VERSION_QUERY_RE.search(cleaned)
                target_ver_id = m_ver.group(1) if m_ver else None
                civ_key, _ = self.token_vault.get_civitai_key()
                civ_headers = {"Authorization": f"Bearer {civ_key}"} if civ_key else {}
                try:
                    async with session.get(
                        f"https://civitai.com/api/v1/models/{model_id}",
                        headers=civ_headers,
                    ) as resp:
                        if resp.status == 200:
                            model_data = await resp.json()
                            civitai_type = str(model_data.get("type") or "")
                            versions = model_data.get("modelVersions") or []
                            chosen_ver = None
                            if target_ver_id:
                                for v in versions:
                                    if str(v.get("id")) == target_ver_id:
                                        chosen_ver = v
                                        break
                            if not chosen_ver and versions:
                                chosen_ver = versions[0]
                            if chosen_ver:
                                files = chosen_ver.get("files") or []
                                primary = next((f for f in files if f.get("primary")), files[0] if files else None)
                                if primary and primary.get("downloadUrl"):
                                    cleaned = primary["downloadUrl"]
                                    civitai_filename = primary.get("name")
                                    civitai_size = int(float(primary.get("sizeKB") or 0) * 1024)
                except Exception:
                    pass

            # Extract HF repo_id if present
            parsed = urlparse(cleaned)
            if parsed.hostname and parsed.hostname.lower() in ("huggingface.co", "hf.co"):
                parts = [p for p in parsed.path.split("/") if p]
                if len(parts) >= 2:
                    repo_id = f"{parts[0]}/{parts[1]}"

            probe = await self._probe_url_metadata(cleaned, session)
            url_basename = Path(unquote(parsed.path)).name or "model.safetensors"
            resolved_filename = (
                (filename_override or "").strip()
                or probe.get("filename")
                or civitai_filename
                or url_basename
            )
            size_bytes = probe["size_bytes"] or civitai_size

            # Inspect .safetensors header remotely if accessible
            st_header = None
            if resolved_filename.lower().endswith(".safetensors") and not probe["requires_auth"]:
                auth_url, auth_headers = self.token_vault.get_auth_for_url(cleaned)
                st_header = await self.classifier.inspect_safetensors_header_remote(
                    auth_url,
                    headers=auth_headers,
                    session=session,
                )

        cls = self.classifier.classify(
            filename=resolved_filename,
            url=cleaned,
            repo_id=repo_id,
            safetensors_header=st_header,
            civitai_type=civitai_type,
        )

        if model_type_override:
            override_dir = self.classifier.resolve_target_directory(model_type_override)
            cls_dict = {
                "model_type": model_type_override,
                "confidence": 1.0,
                "source": "user_override",
                "reason": "Selected manually by user",
                "target_dir": override_dir,
            }
        else:
            cls_dict = cls.to_dict()

        return {
            "original_url": url,
            "resolved_url": cleaned,
            "filename": resolved_filename,
            "size_bytes": size_bytes,
            "requires_auth": probe["requires_auth"],
            "http_status": probe["status"],
            "safetensors_inspected": st_header is not None,
            "classification": cls_dict,
        }

    async def list_hf_repo_files(self, repo: str) -> dict[str, Any]:
        """List and classify all model files in a Hugging Face repository."""
        raw = repo.strip()
        repo_id = raw
        if raw.startswith(("http://", "https://")):
            parsed = urlparse(raw)
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2:
                repo_id = f"{parts[0]}/{parts[1]}"
        repo_id = repo_id.strip("/")
        if "/" not in repo_id:
            raise ValueError("Repository must be in 'owner/repo' format or a Hugging Face URL")

        hf_token, _ = self.token_vault.get_hf_token()
        headers = {"Authorization": f"Bearer {hf_token}"} if hf_token else {}

        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            info = await self._get_hf_repo_details(session, repo_id, headers)
            if not info:
                raise RuntimeError(f"Could not fetch Hugging Face repository '{repo_id}'")

        files: list[dict[str, Any]] = []
        for sib in info.get("siblings") or []:
            rfilename = str(sib.get("rfilename") or "")
            if not any(rfilename.lower().endswith(ext) for ext in MODEL_EXTENSIONS):
                continue
            lfs = sib.get("lfs") or {}
            size_bytes = int(lfs.get("size") or sib.get("size") or 0)
            sha256 = lfs.get("sha256")
            encoded = quote(rfilename, safe="/")
            resolved_url = f"https://huggingface.co/{repo_id}/resolve/main/{encoded}"
            basename = Path(rfilename).name
            cls = self.classifier.classify(filename=rfilename, url=resolved_url, repo_id=repo_id)
            exists, _ = self.classifier.model_exists_locally(basename, cls.model_type)
            files.append(
                {
                    "rfilename": rfilename,
                    "filename": basename,
                    "resolved_url": resolved_url,
                    "size_bytes": size_bytes,
                    "sha256": sha256,
                    "exists_locally": exists,
                    "classification": cls.to_dict(),
                }
            )

        files.sort(key=lambda item: item["rfilename"].lower())
        return {
            "repo_id": repo_id,
            "gated": bool(info.get("gated")),
            "private": bool(info.get("private")),
            "files": files,
        }

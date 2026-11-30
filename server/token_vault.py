"""Persistent token storage and authentication header injector for ComfyUI-CloudModelSync."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import aiohttp


def _mask_secret(secret: str) -> str:
    """Return a masked preview of a secret without leaking its full value."""
    if not secret:
        return ""
    stripped = secret.strip()
    if len(stripped) <= 6:
        return "*" * len(stripped)
    return f"{stripped[:4]}{'*' * min(12, len(stripped) - 6)}{stripped[-2:]}"


def _resolve_default_vault_path() -> Path:
    """Determine a persistent vault path outside the git repository."""
    try:
        import folder_paths  # type: ignore

        user_dir = folder_paths.get_user_directory()
        if user_dir:
            return Path(user_dir) / "default" / "cloud_model_sync_vault.json"
    except Exception:
        pass
    return Path.home() / ".config" / "comfyui_cloud_model_sync" / "vault.json"


class TokenVault:
    """Thread-safe persistent vault for Hugging Face, Civitai, and custom Bearer tokens."""

    HF_HOSTS = ("huggingface.co", "hf.co")
    CIVITAI_HOSTS = ("civitai.com",)

    def __init__(self, vault_path: str | Path | None = None) -> None:
        self._lock = threading.RLock()
        self.vault_path = Path(vault_path) if vault_path else _resolve_default_vault_path()
        self._data: dict[str, Any] = {
            "hf_token": "",
            "civitai_api_key": "",
            "custom_bearers": {},
            "cloud_cache": {
                "provider": "none",
                "hf_repo_id": "",
                "s3_endpoint_url": "",
                "s3_bucket": "",
                "s3_prefix": "comfyui-models/",
                "s3_region": "auto",
                "s3_access_key_id": "",
                "s3_secret_access_key": "",
            },
        }
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.vault_path.exists():
                return
            try:
                raw = self.vault_path.read_text(encoding="utf-8")
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    self._data["hf_token"] = str(parsed.get("hf_token") or "").strip()
                    self._data["civitai_api_key"] = str(parsed.get("civitai_api_key") or "").strip()
                    bearers = parsed.get("custom_bearers")
                    if isinstance(bearers, dict):
                        self._data["custom_bearers"] = {
                            str(k).strip().lower(): str(v).strip()
                            for k, v in bearers.items()
                            if str(k).strip() and str(v).strip()
                        }
                    cc = parsed.get("cloud_cache")
                    if isinstance(cc, dict):
                        cur = self._data["cloud_cache"]
                        for key in cur.keys():
                            if key in cc and cc[key] is not None:
                                cur[key] = str(cc[key]).strip()
            except Exception:
                # Preserve empty defaults if vault file is unreadable or corrupted.
                pass

    def _save(self) -> None:
        with self._lock:
            self.vault_path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self._data, indent=2, sort_keys=True)
            fd, tmp_path = tempfile.mkstemp(
                prefix=".cms_vault_",
                suffix=".tmp",
                dir=str(self.vault_path.parent),
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                os.replace(tmp_path, self.vault_path)
                if os.name != "nt":
                    os.chmod(self.vault_path, 0o600)
            except Exception:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                raise

    def get_hf_token(self) -> tuple[str, str]:
        """Return (token, source) where source is 'vault', 'env', or 'none'."""
        with self._lock:
            vault_val = self._data.get("hf_token", "").strip()
            if vault_val:
                return vault_val, "vault"
        env_val = (os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip()
        if env_val:
            return env_val, "env"
        return "", "none"

    def get_civitai_key(self) -> tuple[str, str]:
        """Return (api_key, source) where source is 'vault', 'env', or 'none'."""
        with self._lock:
            vault_val = self._data.get("civitai_api_key", "").strip()
            if vault_val:
                return vault_val, "vault"
        env_val = (os.environ.get("CIVITAI_API_KEY") or "").strip()
        if env_val:
            return env_val, "env"
        return "", "none"

    def get_custom_bearers(self) -> dict[str, str]:
        """Return a copy of configured domain -> bearer token rules."""
        with self._lock:
            return dict(self._data.get("custom_bearers", {}))

    def get_masked_status(self) -> dict[str, Any]:
        """Return masked token previews and configuration status safe for UI responses."""
        hf_token, hf_source = self.get_hf_token()
        civ_key, civ_source = self.get_civitai_key()
        custom = self.get_custom_bearers()
        return {
            "vault_path": str(self.vault_path),
            "huggingface": {
                "configured": bool(hf_token),
                "source": hf_source,
                "masked": _mask_secret(hf_token),
            },
            "civitai": {
                "configured": bool(civ_key),
                "source": civ_source,
                "masked": _mask_secret(civ_key),
            },
            "custom_bearers": [
                {
                    "domain": domain,
                    "masked": _mask_secret(token),
                }
                for domain, token in sorted(custom.items())
            ],
        }

    def update_tokens(
        self,
        hf_token: str | None = None,
        civitai_api_key: str | None = None,
        custom_bearers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Update vault tokens. Pass None to keep existing, empty string '' to clear."""
        with self._lock:
            if hf_token is not None:
                self._data["hf_token"] = hf_token.strip()
            if civitai_api_key is not None:
                self._data["civitai_api_key"] = civitai_api_key.strip()
            if custom_bearers is not None:
                cleaned: dict[str, str] = {}
                for domain, token in custom_bearers.items():
                    d = str(domain).strip().lower()
                    t = str(token).strip()
                    if d and t:
                        cleaned[d] = t
                self._data["custom_bearers"] = cleaned
            self._save()
        return self.get_masked_status()

    def upsert_custom_bearer(self, domain: str, token: str) -> dict[str, Any]:
        """Add or update a single custom domain Bearer rule."""
        d = domain.strip().lower()
        t = token.strip()
        if d and t:
            with self._lock:
                bearers = dict(self._data.get("custom_bearers", {}))
                bearers[d] = t
                self._data["custom_bearers"] = bearers
                self._save()
        return self.get_masked_status()

    def remove_custom_bearer(self, domain: str) -> dict[str, Any]:
        """Remove a custom domain Bearer rule."""
        d = domain.strip().lower()
        with self._lock:
            bearers = dict(self._data.get("custom_bearers", {}))
            if d in bearers:
                bearers.pop(d)
                self._data["custom_bearers"] = bearers
                self._save()
        return self.get_masked_status()

    def get_cloud_cache_config(self, masked: bool = True) -> dict[str, Any]:
        """Return cloud cache configuration (masking S3 secret key when masked=True)."""
        with self._lock:
            cfg = dict(self._data.get("cloud_cache", {}))
        if masked:
            secret = str(cfg.get("s3_secret_access_key") or "")
            cfg["s3_secret_configured"] = bool(secret)
            cfg["s3_secret_access_key"] = _mask_secret(secret) if secret else ""
        return cfg

    def update_cloud_cache_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        """Persist cloud cache settings (Hugging Face private repo or S3/R2 bucket)."""
        with self._lock:
            cfg = dict(self._data.get("cloud_cache", {}))
            for key in (
                "provider",
                "hf_repo_id",
                "s3_endpoint_url",
                "s3_bucket",
                "s3_prefix",
                "s3_region",
                "s3_access_key_id",
            ):
                if key in updates and updates[key] is not None:
                    cfg[key] = str(updates[key]).strip()
            if "s3_secret_access_key" in updates and updates["s3_secret_access_key"] is not None:
                raw_sec = str(updates["s3_secret_access_key"]).strip()
                # Ignore masked placeholder echoes unless explicitly cleared or changed
                if raw_sec == "" or "*" not in raw_sec:
                    cfg["s3_secret_access_key"] = raw_sec
            if cfg.get("provider") not in ("none", "huggingface", "s3"):
                cfg["provider"] = "none"
            self._data["cloud_cache"] = cfg
            self._save()
        return self.get_cloud_cache_config(masked=True)

    @staticmethod
    def _host_matches(host: str, targets: tuple[str, ...]) -> bool:
        host = host.lower()
        for target in targets:
            if host == target or host.endswith(f".{target}"):
                return True
        return False

    def _match_custom_bearer(self, host: str) -> str:
        host = host.lower()
        bearers = self.get_custom_bearers()
        if host in bearers:
            return bearers[host]
        best_match = ""
        best_len = -1
        for pattern, token in bearers.items():
            if pattern == "*" and best_len < 0:
                best_match = token
                best_len = 0
                continue
            normalized = pattern.lstrip("*.")
            if normalized and (host == normalized or host.endswith(f".{normalized}")):
                if len(normalized) > best_len:
                    best_match = token
                    best_len = len(normalized)
        return best_match

    def get_auth_for_url(self, url: str) -> tuple[str, dict[str, str]]:
        """Return (authenticated_url, headers) for Hugging Face, Civitai, or custom hosts."""
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        headers: dict[str, str] = {}
        final_url = url

        if self._host_matches(host, self.HF_HOSTS):
            hf_token, _ = self.get_hf_token()
            if hf_token:
                headers["Authorization"] = f"Bearer {hf_token}"
            return final_url, headers

        if self._host_matches(host, self.CIVITAI_HOSTS):
            civ_key, _ = self.get_civitai_key()
            if civ_key:
                headers["Authorization"] = f"Bearer {civ_key}"
                query_pairs = dict(parse_qsl(parsed.query, keep_blank_values=True))
                if "token" not in query_pairs:
                    query_pairs["token"] = civ_key
                    final_url = urlunparse(parsed._replace(query=urlencode(query_pairs)))
            return final_url, headers

        custom_token = self._match_custom_bearer(host)
        if custom_token:
            lower = custom_token.lower()
            if lower.startswith("bearer ") or lower.startswith("basic "):
                headers["Authorization"] = custom_token
            else:
                headers["Authorization"] = f"Bearer {custom_token}"

        return final_url, headers

    async def test_token(self, provider: str) -> dict[str, Any]:
        """Validate configured Hugging Face or Civitai credentials against live APIs."""
        provider_key = provider.strip().lower()
        timeout = aiohttp.ClientTimeout(total=12)

        if provider_key in ("hf", "huggingface"):
            token, source = self.get_hf_token()
            if not token:
                return {"ok": False, "provider": "huggingface", "error": "No Hugging Face token configured."}
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(
                    "https://huggingface.co/api/whoami-v2",
                    headers={"Authorization": f"Bearer {token}"},
                ) as resp:
                    if resp.status == 200:
                        info = await resp.json()
                        return {
                            "ok": True,
                            "provider": "huggingface",
                            "source": source,
                            "account": info.get("name") or info.get("fullname") or "authenticated",
                        }
                    return {
                        "ok": False,
                        "provider": "huggingface",
                        "status": resp.status,
                        "error": f"Hugging Face returned HTTP {resp.status}",
                    }

        if provider_key == "civitai":
            key, source = self.get_civitai_key()
            if not key:
                return {"ok": False, "provider": "civitai", "error": "No Civitai API key configured."}
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(
                    "https://civitai.com/api/v1/me",
                    headers={"Authorization": f"Bearer {key}"},
                ) as resp:
                    if resp.status == 200:
                        info = await resp.json()
                        return {
                            "ok": True,
                            "provider": "civitai",
                            "source": source,
                            "account": info.get("username") or "authenticated",
                        }
                    return {
                        "ok": False,
                        "provider": "civitai",
                        "status": resp.status,
                        "error": f"Civitai returned HTTP {resp.status}",
                    }

        return {"ok": False, "provider": provider_key, "error": f"Unsupported provider: {provider}"}

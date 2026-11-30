"""Local storage inventory, safe deletion, manifest export, and cloud cache sync."""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
from typing import Any

from .download_manager import DownloadManager
from .model_classifier import MODEL_CATEGORIES, MODEL_EXTENSIONS, ModelClassifier
from .token_vault import TokenVault


class StorageManager:
    """Manages local model disk usage, manifests, and Hugging Face / S3 cloud cache sync."""

    def __init__(
        self,
        token_vault: TokenVault,
        classifier: ModelClassifier,
        download_manager: DownloadManager,
    ) -> None:
        self.token_vault = token_vault
        self.classifier = classifier
        self.download_manager = download_manager

    @staticmethod
    def _invalidate_comfy_cache() -> None:
        try:
            import folder_paths  # type: ignore

            if hasattr(folder_paths, "filename_list_cache") and isinstance(folder_paths.filename_list_cache, dict):
                folder_paths.filename_list_cache.clear()
        except Exception:
            pass

    def list_local_models(self, category: str | None = None) -> dict[str, Any]:
        """Scan local model directories and return files sorted by size descending."""
        if category and category not in MODEL_CATEGORIES:
            raise ValueError(f"Unsupported model category: {category}")

        categories = [category] if category else list(MODEL_CATEGORIES)
        directories = self.classifier.get_all_directories()
        models: list[dict[str, Any]] = []
        total_bytes = 0

        for cat in categories:
            dir_info = directories.get(cat, {})
            base_dir = Path(dir_info.get("path") or self.classifier.resolve_target_directory(cat))
            if not base_dir.exists():
                continue

            for file_path in base_dir.rglob("*"):
                if not file_path.is_file():
                    continue
                if file_path.name.endswith(".part"):
                    continue
                if not any(file_path.name.lower().endswith(ext) for ext in MODEL_EXTENSIONS):
                    continue
                try:
                    stat = file_path.stat()
                except OSError:
                    continue
                rel_name = file_path.relative_to(base_dir).as_posix()
                total_bytes += stat.st_size
                models.append(
                    {
                        "category": cat,
                        "filename": rel_name,
                        "path": str(file_path),
                        "size_bytes": stat.st_size,
                        "modified_at": stat.st_mtime,
                    }
                )

        models.sort(key=lambda m: (-m["size_bytes"], m["filename"].lower()))
        return {
            "summary": {
                "total_files": len(models),
                "total_bytes": total_bytes,
                "directories": directories,
            },
            "models": models,
        }

    def delete_local_model(self, category: str, filename: str) -> dict[str, Any]:
        """Safely delete a model file inside its resolved ComfyUI category directory."""
        if category not in MODEL_CATEGORIES:
            raise ValueError(f"Invalid model category: {category}")
        cleaned = filename.strip().replace("\\", "/").lstrip("/")
        if not cleaned or ".." in Path(cleaned).parts:
            raise ValueError("Invalid filename")

        base_dir = Path(self.classifier.resolve_target_directory(category)).resolve()
        target_path = (base_dir / cleaned).resolve()

        # Strict path traversal guard
        try:
            target_path.relative_to(base_dir)
        except ValueError as exc:
            raise ValueError("Path traversal outside model directory is forbidden") from exc

        if not target_path.is_file():
            raise FileNotFoundError(f"Model file not found: {category}/{cleaned}")

        freed = target_path.stat().st_size
        target_path.unlink()
        self._invalidate_comfy_cache()
        return {
            "ok": True,
            "category": category,
            "filename": cleaned,
            "freed_bytes": freed,
        }

    def export_manifest(self) -> dict[str, Any]:
        """Export local model inventory as a portable JSON manifest."""
        inventory = self.list_local_models()
        return {
            "version": "1.0",
            "models": [
                {
                    "filename": m["filename"],
                    "model_type": m["category"],
                    "size_bytes": m["size_bytes"],
                }
                for m in inventory["models"]
            ],
        }

    async def sync_cloud_cache(
        self,
        action: str,
        category: str | None = None,
        filename: str | None = None,
    ) -> dict[str, Any]:
        """Push local models to or pull cached models from Hugging Face or S3/R2."""
        act = action.strip().lower()
        if act not in ("push", "pull"):
            raise ValueError("Action must be 'push' or 'pull'")

        cfg = self.token_vault.get_cloud_cache_config(masked=False)
        provider = cfg.get("provider", "none")

        if provider == "huggingface":
            return await self._sync_huggingface(act, cfg, category, filename)
        if provider == "s3":
            return await self._sync_s3(act, cfg, category, filename)
        raise ValueError("Cloud cache provider is not configured (set provider to 'huggingface' or 's3').")

    async def _sync_huggingface(
        self,
        action: str,
        cfg: dict[str, Any],
        category: str | None,
        filename: str | None,
    ) -> dict[str, Any]:
        if importlib.util.find_spec("huggingface_hub") is None:
            raise RuntimeError("huggingface_hub is required for Hugging Face cloud cache sync.")
        repo_id = str(cfg.get("hf_repo_id") or "").strip()
        if not repo_id or "/" not in repo_id:
            raise ValueError("Cloud cache Hugging Face repo_id (owner/repo) is required.")
        hf_token, _ = self.token_vault.get_hf_token()
        if not hf_token:
            raise ValueError("HF_TOKEN must be configured in Token Vault for Hugging Face cloud cache sync.")

        from huggingface_hub import HfApi  # type: ignore

        api = HfApi(token=hf_token)

        if action == "push":
            inventory = self.list_local_models(category=category)["models"]
            if filename:
                inventory = [m for m in inventory if m["filename"] == filename]
            if not inventory:
                return {"ok": True, "action": "push", "provider": "huggingface", "uploaded": 0}

            await asyncio.to_thread(api.create_repo, repo_id=repo_id, private=True, exist_ok=True)
            uploaded = 0
            for item in inventory:
                path_in_repo = f"{item['category']}/{item['filename']}"
                await asyncio.to_thread(
                    api.upload_file,
                    path_or_fileobj=item["path"],
                    path_in_repo=path_in_repo,
                    repo_id=repo_id,
                    repo_type="model",
                )
                uploaded += 1
            return {
                "ok": True,
                "action": "push",
                "provider": "huggingface",
                "repo_id": repo_id,
                "uploaded": uploaded,
            }

        # Pull from private/public HF backup repo
        repo_files = await asyncio.to_thread(api.list_repo_files, repo_id=repo_id, repo_type="model")
        queued = 0
        for rfile in repo_files:
            if not any(rfile.lower().endswith(ext) for ext in MODEL_EXTENSIONS):
                continue
            parts = rfile.split("/", 1)
            cat = parts[0] if len(parts) == 2 and parts[0] in MODEL_CATEGORIES else "checkpoints"
            fname = parts[1] if len(parts) == 2 and parts[0] in MODEL_CATEGORIES else rfile
            if category and cat != category:
                continue
            exists, _ = self.classifier.model_exists_locally(fname, cat)
            if exists:
                continue
            url = f"https://huggingface.co/{repo_id}/resolve/main/{rfile}"
            self.download_manager.enqueue(url=url, filename=fname, model_type=cat)
            queued += 1
        return {
            "ok": True,
            "action": "pull",
            "provider": "huggingface",
            "repo_id": repo_id,
            "queued": queued,
        }

    async def _sync_s3(
        self,
        action: str,
        cfg: dict[str, Any],
        category: str | None,
        filename: str | None,
    ) -> dict[str, Any]:
        if importlib.util.find_spec("boto3") is None:
            raise RuntimeError("boto3 is not installed. Run: pip install boto3")

        bucket = str(cfg.get("s3_bucket") or "").strip()
        if not bucket:
            raise ValueError("S3/R2 bucket name is required.")
        prefix = str(cfg.get("s3_prefix") or "comfyui-models/").lstrip("/")
        if prefix and not prefix.endswith("/"):
            prefix += "/"

        import boto3  # type: ignore

        client_kwargs: dict[str, Any] = {}
        if cfg.get("s3_endpoint_url"):
            client_kwargs["endpoint_url"] = cfg["s3_endpoint_url"]
        if cfg.get("s3_region"):
            client_kwargs["region_name"] = cfg["s3_region"]
        if cfg.get("s3_access_key_id") and cfg.get("s3_secret_access_key"):
            client_kwargs["aws_access_key_id"] = cfg["s3_access_key_id"]
            client_kwargs["aws_secret_access_key"] = cfg["s3_secret_access_key"]

        s3 = boto3.client("s3", **client_kwargs)

        if action == "push":
            inventory = self.list_local_models(category=category)["models"]
            if filename:
                inventory = [m for m in inventory if m["filename"] == filename]
            uploaded = 0
            for item in inventory:
                key = f"{prefix}{item['category']}/{item['filename']}"
                await asyncio.to_thread(s3.upload_file, item["path"], bucket, key)
                uploaded += 1
            return {
                "ok": True,
                "action": "push",
                "provider": "s3",
                "bucket": bucket,
                "uploaded": uploaded,
            }

        # Pull via pre-signed URLs through DownloadManager
        resp = await asyncio.to_thread(s3.list_objects_v2, Bucket=bucket, Prefix=prefix)
        queued = 0
        for obj in resp.get("Contents") or []:
            key = str(obj.get("Key") or "")
            rel = key[len(prefix) :] if key.startswith(prefix) else key
            if not any(rel.lower().endswith(ext) for ext in MODEL_EXTENSIONS):
                continue
            parts = rel.split("/", 1)
            cat = parts[0] if len(parts) == 2 and parts[0] in MODEL_CATEGORIES else "checkpoints"
            fname = parts[1] if len(parts) == 2 and parts[0] in MODEL_CATEGORIES else rel
            if category and cat != category:
                continue
            exists, _ = self.classifier.model_exists_locally(fname, cat)
            if exists:
                continue
            presigned = await asyncio.to_thread(
                s3.generate_presigned_url,
                "get_object",
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=3600,
            )
            self.download_manager.enqueue(
                url=presigned,
                filename=fname,
                model_type=cat,
                total_bytes=int(obj.get("Size") or 0),
            )
            queued += 1
        return {
            "ok": True,
            "action": "pull",
            "provider": "s3",
            "bucket": bucket,
            "queued": queued,
        }

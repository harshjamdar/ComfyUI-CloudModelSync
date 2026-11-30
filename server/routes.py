"""REST API routes for ComfyUI-CloudModelSync."""

from __future__ import annotations

from typing import Any

from aiohttp import web

from .download_manager import DownloadManager
from .model_classifier import MODEL_CATEGORIES, ModelClassifier
from .model_resolver import ModelResolver
from .storage_manager import StorageManager
from .token_vault import TokenVault

_vault = TokenVault()
_classifier = ModelClassifier()
_resolver = ModelResolver(_vault, _classifier)
_download_manager = DownloadManager(_vault, _classifier)
_storage_manager = StorageManager(_vault, _classifier, _download_manager)
_routes_registered = False


def get_services() -> tuple[TokenVault, ModelClassifier, ModelResolver, DownloadManager, StorageManager]:
    """Return singleton service instances."""
    return _vault, _classifier, _resolver, _download_manager, _storage_manager


async def _parse_json(request: web.Request) -> dict[str, Any]:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def register_routes(prompt_server: Any = None) -> bool:
    """Attach CloudModelSync REST endpoints to ComfyUI's PromptServer."""
    global _routes_registered
    if _routes_registered and prompt_server is None:
        return True

    srv = prompt_server
    if srv is None:
        try:
            from server import PromptServer  # type: ignore

            srv = getattr(PromptServer, "instance", None)
        except Exception:
            srv = None

    if srv is None or not hasattr(srv, "routes"):
        return False

    routes = srv.routes

    @routes.get("/api/cloud_model_sync/status")
    async def api_status(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "version": "1.0.0",
                "categories": list(MODEL_CATEGORIES),
                "download_manager": _download_manager.get_status(),
                "tokens": _vault.get_masked_status(),
            }
        )

    @routes.get("/api/cloud_model_sync/directories")
    async def api_directories(_request: web.Request) -> web.Response:
        return web.json_response({"directories": _classifier.get_all_directories()})

    @routes.post("/api/cloud_model_sync/scan_workflow")
    async def api_scan_workflow(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        workflow = body.get("workflow", body)
        if not isinstance(workflow, dict) or not workflow:
            return web.json_response({"error": "Invalid or empty workflow JSON"}, status=400)
        models = _classifier.extract_models_from_workflow(workflow)
        missing_count = sum(1 for m in models if not m.get("exists_locally"))
        return web.json_response(
            {
                "models": models,
                "total_count": len(models),
                "missing_count": missing_count,
                "present_count": len(models) - missing_count,
            }
        )

    @routes.post("/api/cloud_model_sync/resolve")
    async def api_resolve(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        items = body.get("items")
        if not isinstance(items, list):
            return web.json_response({"error": "Request must include 'items' list"}, status=400)
        resolved = await _resolver.resolve_batch(items)
        return web.json_response({"results": resolved})

    @routes.post("/api/cloud_model_sync/inspect_url")
    async def api_inspect_url(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        url = str(body.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            return web.json_response({"error": "A valid http(s) URL is required"}, status=400)
        try:
            result = await _resolver.inspect_url(
                url=url,
                filename_override=body.get("filename"),
                model_type_override=body.get("model_type"),
            )
            return web.json_response(result)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=500)

    @routes.post("/api/cloud_model_sync/download")
    async def api_download(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        items = body.get("items")
        if not isinstance(items, list):
            items = [body]

        enqueued = []
        for item in items:
            if not isinstance(item, dict):
                continue
            url = _resolver.normalize_hf_url(str(item.get("url") or "").strip())
            filename = str(item.get("filename") or "").strip()
            if not url.startswith(("http://", "https://")) or not filename:
                continue
            total_bytes = int(item.get("total_bytes") or item.get("size_bytes") or 0)
            if "civitai.com/models/" in url.lower():
                try:
                    inspected = await _resolver.inspect_url(url, filename_override=filename)
                    url = inspected.get("resolved_url") or url
                    if not total_bytes:
                        total_bytes = int(inspected.get("size_bytes") or 0)
                except Exception:
                    pass
            model_type = str(item.get("model_type") or "").strip()
            if not model_type:
                model_type = _classifier.classify(filename=filename, url=url).model_type
            target_dir = item.get("target_dir")
            expected_sha256 = item.get("sha256") or item.get("expected_sha256")
            task = _download_manager.enqueue(
                url=url,
                filename=filename,
                model_type=model_type,
                target_dir=target_dir,
                total_bytes=total_bytes,
                expected_sha256=expected_sha256,
            )
            enqueued.append(task.to_dict())

        if not enqueued:
            return web.json_response(
                {"error": "At least one valid item with 'url' and 'filename' is required"},
                status=400,
            )
        return web.json_response({"enqueued": enqueued, "count": len(enqueued)})

    @routes.get("/api/cloud_model_sync/queue")
    async def api_queue(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "tasks": _download_manager.list_tasks(),
                "status": _download_manager.get_status(),
            }
        )

    @routes.post("/api/cloud_model_sync/queue/{task_id}/cancel")
    async def api_cancel(request: web.Request) -> web.Response:
        task_id = request.match_info["task_id"]
        ok = await _download_manager.cancel(task_id)
        if not ok:
            return web.json_response({"error": f"Task '{task_id}' not found"}, status=404)
        return web.json_response({"ok": True, "task_id": task_id})

    @routes.post("/api/cloud_model_sync/queue/{task_id}/retry")
    async def api_retry(request: web.Request) -> web.Response:
        task_id = request.match_info["task_id"]
        task = _download_manager.retry(task_id)
        if not task:
            return web.json_response({"error": f"Task '{task_id}' not found"}, status=404)
        return web.json_response({"ok": True, "task": task.to_dict()})

    @routes.delete("/api/cloud_model_sync/queue/completed")
    async def api_clear_completed(_request: web.Request) -> web.Response:
        removed = _download_manager.clear_finished()
        return web.json_response({"removed": removed})

    @routes.get("/api/cloud_model_sync/tokens")
    async def api_get_tokens(_request: web.Request) -> web.Response:
        return web.json_response(_vault.get_masked_status())

    @routes.post("/api/cloud_model_sync/tokens")
    async def api_set_tokens(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        hf_token = body.get("hf_token") if "hf_token" in body else None
        civ_key = body.get("civitai_api_key") if "civitai_api_key" in body else None
        custom = body.get("custom_bearers") if "custom_bearers" in body else None
        status = _vault.update_tokens(
            hf_token=hf_token,
            civitai_api_key=civ_key,
            custom_bearers=custom,
        )
        add_rule = body.get("custom_bearer_add")
        if isinstance(add_rule, dict):
            status = _vault.upsert_custom_bearer(
                str(add_rule.get("domain") or ""),
                str(add_rule.get("token") or ""),
            )
        remove_domain = body.get("custom_bearer_remove")
        if isinstance(remove_domain, str) and remove_domain.strip():
            status = _vault.remove_custom_bearer(remove_domain)
        return web.json_response(status)

    @routes.post("/api/cloud_model_sync/tokens/test")
    async def api_test_token(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        provider = str(body.get("provider") or "").strip()
        if not provider:
            return web.json_response({"error": "Missing 'provider' field"}, status=400)
        result = await _vault.test_token(provider)
        return web.json_response(result)

    @routes.get("/api/cloud_model_sync/settings")
    async def api_get_settings(_request: web.Request) -> web.Response:
        return web.json_response(_download_manager.get_settings())

    @routes.post("/api/cloud_model_sync/settings")
    async def api_set_settings(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        settings = _download_manager.update_settings(
            max_concurrent=body.get("max_concurrent"),
            aria2c_connections=body.get("aria2c_connections"),
            engine_preference=body.get("engine_preference"),
            bandwidth_limit=body.get("bandwidth_limit"),
            verify_sha256=body.get("verify_sha256"),
        )
        return web.json_response(settings)

    @routes.post("/api/cloud_model_sync/inspect_hf_repo")
    async def api_inspect_hf_repo(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        repo = str(body.get("repo") or "").strip()
        if not repo:
            return web.json_response({"error": "Missing 'repo' field"}, status=400)
        try:
            result = await _resolver.list_hf_repo_files(repo)
            return web.json_response(result)
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=500)

    @routes.post("/api/cloud_model_sync/import_bulk")
    async def api_import_bulk(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        urls = body.get("urls")
        manifest = body.get("manifest")
        enqueue_now = bool(body.get("enqueue", False))

        results: list[dict[str, Any]] = []
        if isinstance(urls, list):
            for raw_url in urls:
                u = str(raw_url or "").strip()
                if not u.startswith(("http://", "https://")):
                    continue
                try:
                    inspected = await _resolver.inspect_url(u)
                    results.append(inspected)
                except Exception as exc:
                    results.append({"original_url": u, "error": str(exc)})
        elif isinstance(manifest, dict) and isinstance(manifest.get("models"), list):
            items_to_resolve = [
                {
                    "filename": str(m.get("filename") or ""),
                    "model_type": m.get("model_type"),
                    "embedded_url": m.get("url"),
                }
                for m in manifest["models"]
                if isinstance(m, dict) and m.get("filename")
            ]
            resolved = await _resolver.resolve_batch(items_to_resolve)
            for item in resolved:
                if item.get("resolved_url"):
                    cls_res = _classifier.classify(
                        filename=item["filename"],
                        url=item["resolved_url"],
                    )
                    results.append(
                        {
                            "original_url": item["resolved_url"],
                            "resolved_url": item["resolved_url"],
                            "filename": item["filename"],
                            "size_bytes": item.get("size_bytes", 0),
                            "sha256": item.get("sha256"),
                            "classification": {
                                "model_type": item.get("model_type_hint") or cls_res.model_type,
                                "confidence": item.get("confidence", cls_res.confidence),
                                "source": item.get("source", cls_res.source),
                                "reason": item.get("details", cls_res.reason),
                                "target_dir": _classifier.resolve_target_directory(
                                    item.get("model_type_hint") or cls_res.model_type
                                ),
                            },
                        }
                    )
                else:
                    results.append({"filename": item["filename"], "error": item.get("details", "Unresolved")})
        else:
            return web.json_response({"error": "Provide 'urls' list or 'manifest' object"}, status=400)

        enqueued = []
        if enqueue_now:
            for item in results:
                url_to_dl = item.get("resolved_url")
                fname = item.get("filename")
                if not url_to_dl or not fname:
                    continue
                mtype = (item.get("classification") or {}).get("model_type") or "checkpoints"
                task = _download_manager.enqueue(
                    url=url_to_dl,
                    filename=fname,
                    model_type=mtype,
                    total_bytes=int(item.get("size_bytes") or 0),
                    expected_sha256=item.get("sha256"),
                )
                enqueued.append(task.to_dict())

        return web.json_response({"items": results, "enqueued": enqueued})

    @routes.get("/api/cloud_model_sync/storage")
    async def api_get_storage(request: web.Request) -> web.Response:
        category = request.query.get("category") or None
        try:
            return web.json_response(_storage_manager.list_local_models(category=category))
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)

    @routes.delete("/api/cloud_model_sync/storage")
    async def api_delete_storage(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        category = str(body.get("category") or "").strip()
        filename = str(body.get("filename") or "").strip()
        if not category or not filename:
            return web.json_response({"error": "Both 'category' and 'filename' are required"}, status=400)
        try:
            return web.json_response(_storage_manager.delete_local_model(category, filename))
        except FileNotFoundError as exc:
            return web.json_response({"error": str(exc)}, status=404)
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)

    @routes.get("/api/cloud_model_sync/storage/corrupted")
    async def api_scan_corrupted(request: web.Request) -> web.Response:
        category = request.query.get("category") or None
        try:
            return web.json_response(_storage_manager.scan_corrupted_models(category=category))
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)

    @routes.post("/api/cloud_model_sync/storage/repair")
    async def api_repair_corrupted(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        items = body.get("items")
        if not isinstance(items, list):
            items = [body]

        results: list[dict[str, Any]] = []
        repaired_count = 0
        queued_count = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            category = str(item.get("category") or "").strip()
            filename = str(item.get("filename") or "").strip()
            if not category or not filename:
                continue
            try:
                res = await _storage_manager.repair_corrupted_model(
                    category=category,
                    filename=filename,
                    resolver=_resolver,
                    url_override=item.get("url"),
                )
                results.append(res)
                if res.get("deleted"):
                    repaired_count += 1
                if res.get("resolved"):
                    queued_count += 1
            except Exception as exc:
                results.append({"ok": False, "category": category, "filename": filename, "error": str(exc)})

        if not results:
            return web.json_response({"error": "Provide 'category' and 'filename' or 'items'"}, status=400)
        return web.json_response(
            {
                "results": results,
                "repaired_count": repaired_count,
                "queued_count": queued_count,
            }
        )

    @routes.get("/api/cloud_model_sync/manifest")
    async def api_get_manifest(_request: web.Request) -> web.Response:
        return web.json_response(_storage_manager.export_manifest())

    @routes.get("/api/cloud_model_sync/cloud_cache/config")
    async def api_get_cloud_cache_config(_request: web.Request) -> web.Response:
        return web.json_response(_vault.get_cloud_cache_config(masked=True))

    @routes.post("/api/cloud_model_sync/cloud_cache/config")
    async def api_set_cloud_cache_config(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        return web.json_response(_vault.update_cloud_cache_config(body))

    @routes.post("/api/cloud_model_sync/cloud_cache/sync")
    async def api_sync_cloud_cache(request: web.Request) -> web.Response:
        body = await _parse_json(request)
        action = str(body.get("action") or "").strip()
        if not action:
            return web.json_response({"error": "Missing 'action' ('push' or 'pull')"}, status=400)
        try:
            res = await _storage_manager.sync_cloud_cache(
                action=action,
                category=body.get("category") or None,
                filename=body.get("filename") or None,
            )
            return web.json_response(res)
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=500)

    _routes_registered = True
    return True

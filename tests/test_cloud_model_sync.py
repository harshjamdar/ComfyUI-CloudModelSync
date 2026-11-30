"""Automated unit and integration tests for ComfyUI-CloudModelSync."""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

from aiohttp import web

REPO_PARENT = str(Path(__file__).resolve().parents[2])
if REPO_PARENT not in sys.path:
    sys.path.insert(0, REPO_PARENT)

pkg = importlib.import_module("ComfyUI-CloudModelSync.server")
TokenVault = pkg.TokenVault
ModelClassifier = pkg.ModelClassifier
ModelResolver = pkg.ModelResolver
DownloadManager = pkg.DownloadManager
StorageManager = pkg.StorageManager
register_routes = pkg.register_routes
MODEL_CATEGORIES = pkg.MODEL_CATEGORIES


class CloudModelSyncTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self.vault = TokenVault(vault_path=self.tmp_path / "vault.json")
        self.classifier = ModelClassifier(models_base_dir=self.tmp_path / "models")
        self.resolver = ModelResolver(self.vault, self.classifier)
        self.dm = DownloadManager(self.vault, self.classifier, max_concurrent=2)
        self.dm.aria2c_path = None
        self.storage = StorageManager(self.vault, self.classifier, self.dm)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_token_vault_and_cloud_cache_masking(self) -> None:
        self.vault.update_tokens(hf_token="hf_test1234567890", civitai_api_key="civ_abcdef123456")
        self.vault.upsert_custom_bearer("models.internal.dev", "secret_bearer_xyz")
        status = self.vault.get_masked_status()
        self.assertTrue(status["huggingface"]["configured"])
        self.assertNotIn("test1234567890", status["huggingface"]["masked"])
        self.assertTrue(status["civitai"]["configured"])
        self.assertEqual(len(status["custom_bearers"]), 1)

        _, h_hf = self.vault.get_auth_for_url("https://huggingface.co/foo/bar/resolve/main/a.safetensors")
        self.assertEqual(h_hf.get("Authorization"), "Bearer hf_test1234567890")
        u_civ, h_civ = self.vault.get_auth_for_url("https://civitai.com/api/download/models/12345")
        self.assertIn("token=civ_abcdef123456", u_civ)
        self.assertEqual(h_civ.get("Authorization"), "Bearer civ_abcdef123456")

        cc = self.vault.update_cloud_cache_config(
            {
                "provider": "s3",
                "s3_bucket": "my-models",
                "s3_access_key_id": "AKIA1234",
                "s3_secret_access_key": "super_secret_key_value",
            }
        )
        self.assertTrue(cc["s3_secret_configured"])
        self.assertNotIn("super_secret_key_value", cc["s3_secret_access_key"])

    def test_classifier_categories_safetensors_and_workflow(self) -> None:
        self.assertEqual(len(MODEL_CATEGORIES), 9)
        self.assertEqual(self.classifier.classify("a.safetensors", node_type="LoraLoader").model_type, "loras")
        self.assertEqual(self.classifier.classify("a.safetensors", node_type="UNETLoader").model_type, "diffusion_models")
        self.assertEqual(self.classifier.classify("a.safetensors", node_type="DualCLIPLoader").model_type, "text_encoders")
        self.assertEqual(self.classifier.classify("a.safetensors", node_type="VAELoader").model_type, "vae")
        self.assertEqual(self.classifier.classify("a.safetensors", node_type="ControlNetLoader").model_type, "controlnet")
        self.assertEqual(self.classifier.classify("a.safetensors", node_type="CLIPVisionLoader").model_type, "clip_vision")
        self.assertEqual(self.classifier.classify("a.pth", node_type="UpscaleModelLoader").model_type, "upscale_models")
        self.assertEqual(self.classifier.classify("a.safetensors", node_type="LatentUpscaleModelLoader").model_type, "latent_upscale_models")
        self.assertEqual(self.classifier.classify("a.safetensors", node_type="CheckpointLoaderSimple").model_type, "checkpoints")

        hdr = {"__metadata__": {"ss_network_module": "networks.lora"}, "lora_unet.lora_up.weight": {"dtype": "F16", "shape": [4, 4], "data_offsets": [0, 32]}}
        hdr_bytes = json.dumps(hdr).encode("utf-8")
        raw_st = struct.pack("<Q", len(hdr_bytes)) + hdr_bytes + b"\x00" * 32
        parsed = self.classifier.parse_safetensors_header_bytes(raw_st)
        self.assertIsNotNone(parsed)
        self.assertEqual(self.classifier.classify("mystery.safetensors", safetensors_header=parsed).model_type, "loras")

        ui_wf = {
            "nodes": [
                {"type": "CheckpointLoaderSimple", "widgets_values": ["sd_xl_base_1.0.safetensors"]},
                {
                    "type": "LoraLoader",
                    "widgets_values": ["detail_tweaker.safetensors", 1.0, 1.0],
                    "properties": {
                        "models": [
                            {
                                "name": "detail_tweaker.safetensors",
                                "url": "https://huggingface.co/foo/bar/blob/main/detail_tweaker.safetensors",
                                "directory": "loras",
                            }
                        ]
                    },
                },
            ]
        }
        extracted = self.classifier.extract_models_from_workflow(ui_wf)
        self.assertEqual(len(extracted), 2)

        # Subgraph extraction: inner loader node_type + properties.models overrides outer UUID
        subgraph_wf = {
            "nodes": [
                {
                    "type": "8b66c757-fe2f-4184-91f3-479a19deb565",
                    "widgets_values": ["t5gemma_b_b_ul2.safetensors"],
                }
            ],
            "definitions": {
                "subgraphs": [
                    {
                        "id": "8b66c757-fe2f-4184-91f3-479a19deb565",
                        "nodes": [
                            {
                                "type": "CLIPLoader",
                                "widgets_values": ["t5gemma_b_b_ul2.safetensors"],
                                "properties": {
                                    "models": [
                                        {
                                            "name": "t5gemma_b_b_ul2.safetensors",
                                            "url": "https://huggingface.co/Comfy-Org/stable-audio-3/resolve/main/text_encoders/t5gemma_b_b_ul2.safetensors",
                                            "directory": "text_encoders",
                                        }
                                    ]
                                },
                            }
                        ],
                    }
                ]
            },
        }
        sg_extracted = self.classifier.extract_models_from_workflow(subgraph_wf)
        self.assertEqual(len(sg_extracted), 1)
        self.assertEqual(sg_extracted[0]["node_type"], "CLIPLoader")
        self.assertEqual(sg_extracted[0]["classification"]["model_type"], "text_encoders")
        self.assertIn("huggingface.co/Comfy-Org/stable-audio-3", sg_extracted[0]["embedded_url"])

        # Regex classification for t5gemma & qwen3.5_2b without node context
        self.assertEqual(self.classifier.classify("t5gemma_b_b_ul2.safetensors").model_type, "text_encoders")
        self.assertEqual(self.classifier.classify("qwen3.5_2b_bf16.safetensors").model_type, "text_encoders")

    def test_resolver_url_normalization_and_queries(self) -> None:
        norm = self.resolver.normalize_hf_url("https://huggingface.co/Comfy-Org/flux/blob/main/ae.safetensors")
        self.assertIn("/resolve/main/", norm)

        q_audio = self.resolver._build_hf_search_queries("stable_audio_3_medium_base")
        self.assertEqual(q_audio[0], "stable audio 3")
        q_qwen = self.resolver._build_hf_search_queries("qwen3.5_2b_bf16")
        self.assertEqual(q_qwen[0], "qwen3.5 2b")

    async def test_download_manager_streaming_and_sha256(self) -> None:
        hdr = json.dumps({"__metadata__": {"format": "pt"}}).encode("utf-8")
        payload = struct.pack("<Q", len(hdr)) + hdr + (b"\x00" * 50000)
        good_sha = hashlib.sha256(payload).hexdigest()
        html_payload = b"<!DOCTYPE html><html><head><title>Hugging Face</title></head><body>Webpage</body></html>"

        async def handle_dl(_request: web.Request) -> web.Response:
            return web.Response(body=payload, headers={"Content-Length": str(len(payload))})

        async def handle_html(_request: web.Request) -> web.Response:
            return web.Response(body=html_payload, headers={"Content-Length": str(len(html_payload))})

        app = web.Application()
        app.router.add_get("/model.safetensors", handle_dl)
        app.router.add_get("/html_page", handle_html)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]

        try:
            self.assertEqual(
                self.dm._normalize_download_url("https://huggingface.co/org/repo/blob/main/a.safetensors"),
                "https://huggingface.co/org/repo/resolve/main/a.safetensors",
            )

            task = self.dm.enqueue(
                f"http://127.0.0.1:{port}/model.safetensors",
                "good_model.safetensors",
                "loras",
                total_bytes=len(payload),
                expected_sha256=good_sha,
            )
            for _ in range(50):
                if task.status in ("completed", "failed"):
                    break
                await asyncio.sleep(0.05)

            self.assertEqual(task.status, "completed", task.error)
            self.assertTrue(task.sha256_verified)
            self.assertTrue(Path(task.destination).exists())

            bad_task = self.dm.enqueue(
                f"http://127.0.0.1:{port}/model.safetensors",
                "bad_model.safetensors",
                "loras",
                total_bytes=len(payload),
                expected_sha256="0" * 64,
            )
            for _ in range(50):
                if bad_task.status in ("completed", "failed"):
                    break
                await asyncio.sleep(0.05)

            self.assertEqual(bad_task.status, "failed")
            self.assertFalse(bad_task.sha256_verified)

            html_task = self.dm.enqueue(
                f"http://127.0.0.1:{port}/html_page",
                "fake_html.safetensors",
                "loras",
                total_bytes=len(html_payload),
            )
            for _ in range(50):
                if html_task.status in ("completed", "failed"):
                    break
                await asyncio.sleep(0.05)

            self.assertEqual(html_task.status, "failed")
            self.assertIn("HTML", html_task.error or "")
            self.assertFalse(Path(html_task.destination).exists())
        finally:
            await runner.cleanup()

    def test_download_settings_and_storage_manager(self) -> None:
        settings = self.dm.update_settings(
            max_concurrent=4,
            aria2c_connections=8,
            engine_preference="aiohttp",
            bandwidth_limit="50M",
            verify_sha256=False,
        )
        self.assertEqual(settings["max_concurrent"], 4)
        self.assertEqual(settings["aria2c_connections"], 8)
        self.assertEqual(settings["engine_preference"], "aiohttp")
        self.assertEqual(settings["bandwidth_limit"], "50M")
        self.assertFalse(settings["verify_sha256"])

        loras_dir = Path(self.classifier.resolve_target_directory("loras"))
        loras_dir.mkdir(parents=True, exist_ok=True)
        sample = loras_dir / "sample_lora.safetensors"
        sample.write_bytes(b"12345678")

        inv = self.storage.list_local_models()
        self.assertEqual(inv["summary"]["total_files"], 1)
        manifest = self.storage.export_manifest()
        self.assertEqual(len(manifest["models"]), 1)

        with self.assertRaises(ValueError):
            self.storage.delete_local_model("loras", "../escape.safetensors")

        deleted = self.storage.delete_local_model("loras", "sample_lora.safetensors")
        self.assertTrue(deleted["ok"])
        self.assertFalse(sample.exists())

    async def test_corrupted_scan_and_repair(self) -> None:
        vae_dir = Path(self.classifier.resolve_target_directory("vae"))
        vae_dir.mkdir(parents=True, exist_ok=True)

        # 1. Valid safetensors
        valid_hdr = json.dumps({"w": {"dtype": "F16", "shape": [4], "data_offsets": [0, 8]}}).encode("utf-8")
        valid_payload = struct.pack("<Q", len(valid_hdr)) + valid_hdr + (b"\x00" * 8)
        (vae_dir / "valid_ae.safetensors").write_bytes(valid_payload)

        # 2. HTML webpage saved as safetensors
        (vae_dir / "html_ae.safetensors").write_bytes(b"<!DOCTYPE html><html><body>Login</body></html>")

        # 3. Truncated safetensors (claims 1000 bytes tensor data, only 8 bytes present)
        trunc_hdr = json.dumps({"w": {"dtype": "F16", "shape": [500], "data_offsets": [0, 1000]}}).encode("utf-8")
        (vae_dir / "trunc_ae.safetensors").write_bytes(struct.pack("<Q", len(trunc_hdr)) + trunc_hdr + (b"\x00" * 8))

        scan = self.storage.scan_corrupted_models("vae")
        self.assertEqual(scan["scanned_count"], 3)
        self.assertEqual(scan["corrupted_count"], 2)
        bad_names = {item["filename"] for item in scan["corrupted"]}
        self.assertEqual(bad_names, {"html_ae.safetensors", "trunc_ae.safetensors"})

        async def handle_dl(_request: web.Request) -> web.Response:
            return web.Response(body=valid_payload, headers={"Content-Length": str(len(valid_payload))})

        app = web.Application()
        app.router.add_get("/ae.safetensors", handle_dl)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]

        try:
            rep = await self.storage.repair_corrupted_model(
                category="vae",
                filename="html_ae.safetensors",
                resolver=self.resolver,
                url_override=f"http://127.0.0.1:{port}/ae.safetensors",
            )
            self.assertTrue(rep["ok"])
            self.assertTrue(rep["deleted"])
            self.assertTrue(rep["resolved"])
            tid = rep["task"]["task_id"]
            for _ in range(50):
                t = next((x for x in self.dm.list_tasks() if x["task_id"] == tid), None)
                if t and t["status"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.05)
            self.assertEqual(self.storage.scan_corrupted_models("vae")["corrupted_count"], 1)
        finally:
            await runner.cleanup()

    def test_routes_registration(self) -> None:
        class MockServer:
            routes = web.RouteTableDef()

        self.assertTrue(register_routes(MockServer()))
        self.assertEqual(len(list(MockServer.routes)), 25)


if __name__ == "__main__":
    unittest.main()

"""Smart ComfyUI model classifier using workflow node context, safetensors headers, and heuristics."""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import aiohttp

MODEL_CATEGORIES: tuple[str, ...] = (
    "checkpoints",
    "diffusion_models",
    "loras",
    "text_encoders",
    "vae",
    "latent_upscale_models",
    "controlnet",
    "clip_vision",
    "upscale_models",
)

MODEL_EXTENSIONS: tuple[str, ...] = (
    ".safetensors",
    ".ckpt",
    ".pt",
    ".pth",
    ".bin",
    ".gguf",
    ".onnx",
    ".sft",
)

# Maps ComfyUI node class_type (lowercased) -> default category
NODE_CLASS_TO_CATEGORY: dict[str, str] = {
    "checkpointloadersimple": "checkpoints",
    "checkpointloader": "checkpoints",
    "unclipcheckpointloader": "checkpoints",
    "checkpointloadernf4": "checkpoints",
    "unetloader": "diffusion_models",
    "unetloadergguf": "diffusion_models",
    "diffusionmodelloader": "diffusion_models",
    "loraloader": "loras",
    "loraloadermodelonly": "loras",
    "power lora loader (rgthree)": "loras",
    "cliploader": "text_encoders",
    "dualcliploader": "text_encoders",
    "triplecliploader": "text_encoders",
    "quadruplecliploader": "text_encoders",
    "cliploadergguf": "text_encoders",
    "dualcliploadergguf": "text_encoders",
    "vaeloader": "vae",
    "controlnetloader": "controlnet",
    "diffcontrolnetloader": "controlnet",
    "controlnetloaderadvanced": "controlnet",
    "clipvisionloader": "clip_vision",
    "upscalemodelloader": "upscale_models",
    "latentupscalemodelloader": "latent_upscale_models",
}

# Maps workflow input/widget names -> category
INPUT_NAME_TO_CATEGORY: dict[str, str] = {
    "ckpt_name": "checkpoints",
    "checkpoint": "checkpoints",
    "unet_name": "diffusion_models",
    "diffusion_model": "diffusion_models",
    "lora_name": "loras",
    "lora": "loras",
    "clip_name": "text_encoders",
    "clip_name1": "text_encoders",
    "clip_name2": "text_encoders",
    "clip_name3": "text_encoders",
    "clip_name4": "text_encoders",
    "text_encoder": "text_encoders",
    "vae_name": "vae",
    "control_net_name": "controlnet",
    "clip_vision_name": "clip_vision",
    "model_name": "upscale_models",
    "upscale_model": "upscale_models",
    "latent_upscale_model": "latent_upscale_models",
}

# Maps embedded directory names in ComfyUI workflow properties.models -> canonical category
EMBEDDED_DIR_ALIASES: dict[str, str] = {
    "checkpoints": "checkpoints",
    "checkpoint": "checkpoints",
    "diffusion_models": "diffusion_models",
    "unet": "diffusion_models",
    "loras": "loras",
    "lora": "loras",
    "text_encoders": "text_encoders",
    "clip": "text_encoders",
    "vae": "vae",
    "latent_upscale_models": "latent_upscale_models",
    "controlnet": "controlnet",
    "clip_vision": "clip_vision",
    "upscale_models": "upscale_models",
    "esrgan": "upscale_models",
}

# Regex heuristics ordered by specificity
REGEX_HEURISTICS: list[tuple[re.Pattern[str], str, float, str]] = [
    (re.compile(r"(?:^|[/_\-.])(latent[_\-.]?upscal|ltx[_\-.]?.*upscal|sd[_\-.]?x2[_\-.]?latent)", re.I), "latent_upscale_models", 0.86, "Filename matches latent upscale model pattern"),
    (re.compile(r"(?:^|[/_\-.])(realesrgan|esrgan|ultrasharp|swinir|4x[_\-.]|2x[_\-.]|8x[_\-.]|dat2|hat[_\-.]|nomos|span[_\-.]?x)", re.I), "upscale_models", 0.88, "Filename matches super-resolution upscaler pattern"),
    (re.compile(r"(?:^|[/_\-.])(clip[_\-.]?vision|siglip[_\-.]?vision|eva02[_\-.]?clip|ip[_\-.]?adapter.*image[_\-.]?encoder)", re.I), "clip_vision", 0.88, "Filename matches CLIP Vision encoder pattern"),
    (re.compile(r"(?:^|[/_\-.])(controlnet|control[_\-.]?lora|cn[_\-.]|t2i[_\-.]?adapter|canny|depth|openpose|scribble|lineart|softedge|tile)", re.I), "controlnet", 0.84, "Filename matches ControlNet pattern"),
    (re.compile(r"(?:^|[/_\-.])(lora|lycoris|locon|loha|lokr|dora)(?:[/_\-.]|$)", re.I), "loras", 0.86, "Filename or path matches LoRA/LyCORIS pattern"),
    (re.compile(r"(?:^|[/_\-.])(vae|taesd|taef1|taehl|ae\.safetensors|kl[_\-.]?f8)", re.I), "vae", 0.85, "Filename matches VAE pattern"),
    (re.compile(r"(?:^|[/_\-.])(t5xxl|umt5|t5gemma|pile[_\-.]?t5|clip[_\-.]?l|clip[_\-.]?g|gemma|qwen(?:2|2\.5|3|3\.5)[_\-.]?\d+b|qwen.*text|llama.*text|text[_\-.]?encoder)", re.I), "text_encoders", 0.85, "Filename matches text encoder pattern"),
    (re.compile(r"(?:^|[/_\-.])(flux1[_\-.]?(?:dev|schnell|fill|redux|kontext)|wan2|hunyuan[_\-.]?video|ltxv|ltx[_\-.]?video|cogvideo|sd3[_\-.]?5|auraflow|lumina|qwen[_\-.]?image|cosmos|unet)", re.I), "diffusion_models", 0.78, "Filename matches standalone diffusion model / UNet pattern"),
    (re.compile(r"(?:^|[/_\-.])(sdxl|pony|illustrious|noobai|juggernaut|dreamshaper|epicrealism|realvis|cyberrealistic|ckpt|checkpoint)", re.I), "checkpoints", 0.74, "Filename matches full checkpoint pattern"),
]


@dataclass
class ClassificationResult:
    """Result of classifying a model file into a ComfyUI directory category."""

    model_type: str
    confidence: float
    source: str
    reason: str
    target_dir: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _is_model_filename(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 300 or "\n" in cleaned or "\r" in cleaned:
        return False
    lower = cleaned.lower()
    if lower.startswith("http://") or lower.startswith("https://"):
        return False
    return any(lower.endswith(ext) for ext in MODEL_EXTENSIONS)


def _normalize_category(raw: str | None) -> str | None:
    if not raw:
        return None
    key = raw.strip().lower().replace("-", "_")
    if key in MODEL_CATEGORIES:
        return key
    return EMBEDDED_DIR_ALIASES.get(key)


class ModelClassifier:
    """Classifies model files and resolves ComfyUI target directories."""

    def __init__(self, models_base_dir: str | Path | None = None) -> None:
        self._models_base_dir = Path(models_base_dir) if models_base_dir else None

    def _get_base_models_dir(self) -> Path:
        if self._models_base_dir is not None:
            return self._models_base_dir
        try:
            import folder_paths  # type: ignore

            return Path(folder_paths.models_dir)
        except Exception:
            return Path.cwd() / "models"

    def resolve_target_directory(self, model_type: str) -> str:
        """Resolve the exact filesystem directory for a ComfyUI model category."""
        category = _normalize_category(model_type) or "checkpoints"
        if self._models_base_dir is None:
            try:
                import folder_paths  # type: ignore

                search_keys = [category]
                if category == "diffusion_models":
                    search_keys.append("unet")
                elif category == "text_encoders":
                    search_keys.append("clip")

                for key in search_keys:
                    try:
                        paths = folder_paths.get_folder_paths(key)
                        if paths:
                            return str(Path(paths[0]))
                    except Exception:
                        continue
            except Exception:
                pass
        return str(self._get_base_models_dir() / category)

    def get_all_directories(self) -> dict[str, Any]:
        """Return resolved paths and disk usage for all supported model categories."""
        result: dict[str, Any] = {}
        for category in MODEL_CATEGORIES:
            path_str = self.resolve_target_directory(category)
            path_obj = Path(path_str)
            probe = path_obj if path_obj.exists() else path_obj.parent
            while not probe.exists() and probe != probe.parent:
                probe = probe.parent
            free_bytes = 0
            total_bytes = 0
            try:
                usage = shutil.disk_usage(probe)
                free_bytes = usage.free
                total_bytes = usage.total
            except Exception:
                pass
            result[category] = {
                "path": path_str,
                "exists": path_obj.exists(),
                "free_bytes": free_bytes,
                "total_bytes": total_bytes,
            }
        return result

    def model_exists_locally(self, filename: str, model_type: str | None = None) -> tuple[bool, str | None]:
        """Check whether a model file already exists in ComfyUI's model folders."""
        cleaned = filename.replace("\\", "/").lstrip("/")
        basename = Path(cleaned).name.lower()

        categories = [_normalize_category(model_type)] if _normalize_category(model_type) else list(MODEL_CATEGORIES)

        if self._models_base_dir is None:
            try:
                import folder_paths  # type: ignore

                for cat in categories:
                    if not cat:
                        continue
                    try:
                        files = folder_paths.get_filename_list(cat)
                    except Exception:
                        files = []
                    for existing in files:
                        norm_existing = str(existing).replace("\\", "/")
                        if norm_existing.lower() == cleaned.lower() or Path(norm_existing).name.lower() == basename:
                            return True, cat
            except Exception:
                pass

        for cat in categories:
            if not cat:
                continue
            target_dir = Path(self.resolve_target_directory(cat))
            if not target_dir.exists():
                continue
            direct_candidate = target_dir / cleaned
            if direct_candidate.is_file():
                return True, cat
            basename_candidate = target_dir / Path(cleaned).name
            if basename_candidate.is_file():
                return True, cat

        return False, None

    @staticmethod
    def parse_safetensors_header_bytes(data: bytes) -> dict[str, Any] | None:
        """Parse the JSON header from the first bytes of a .safetensors file."""
        if len(data) < 8:
            return None
        header_len = struct.unpack("<Q", data[:8])[0]
        if header_len == 0 or header_len > 10 * 1024 * 1024:
            return None
        if len(data) < 8 + header_len:
            return None
        try:
            header_json = data[8 : 8 + header_len].decode("utf-8")
            parsed = json.loads(header_json)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    async def inspect_safetensors_header_remote(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        session: aiohttp.ClientSession | None = None,
    ) -> dict[str, Any] | None:
        """Fetch only the .safetensors header via HTTP Range request (max 512 KB)."""
        req_headers = dict(headers or {})
        req_headers["Range"] = "bytes=0-65535"

        own_session = session is None
        if own_session:
            session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))

        try:
            async with session.get(url, headers=req_headers, allow_redirects=True) as resp:
                if resp.status not in (200, 206):
                    return None
                chunk = await resp.content.read(65536)
                if len(chunk) < 8:
                    return None
                header_len = struct.unpack("<Q", chunk[:8])[0]
                if header_len == 0 or header_len > 524288:
                    return None
                needed = 8 + header_len
                if len(chunk) >= needed:
                    return self.parse_safetensors_header_bytes(chunk[:needed])

            # Header larger than 64 KB (up to 512 KB): fetch exact range
            req_headers["Range"] = f"bytes=0-{needed - 1}"
            async with session.get(url, headers=req_headers, allow_redirects=True) as resp2:
                if resp2.status not in (200, 206):
                    return None
                full_chunk = await resp2.content.read(needed)
                return self.parse_safetensors_header_bytes(full_chunk)
        except Exception:
            return None
        finally:
            if own_session:
                await session.close()

    @staticmethod
    def classify_from_safetensors_header(header: dict[str, Any]) -> tuple[str, float, str] | None:
        """Infer model category from safetensors __metadata__ and tensor key structure."""
        if not header:
            return None

        metadata = header.get("__metadata__")
        meta = metadata if isinstance(metadata, dict) else {}
        tensor_keys = [k for k in header.keys() if k != "__metadata__"]
        sample_keys = tensor_keys[:400]
        joined = "\n".join(sample_keys)

        # 1. LoRA / LyCORIS metadata or tensor prefixes
        if any(k in meta for k in ("ss_network_module", "ss_network_dim", "ss_network_alpha")):
            return "loras", 0.98, "Safetensors metadata contains kohya ss_network_* LoRA keys"
        if any(".lora_A." in k or ".lora_B." in k or ".lora_up." in k or ".lora_down." in k or "lora_unet_" in k or "lora_te" in k for k in sample_keys):
            return "loras", 0.96, "Safetensors tensor keys contain LoRA adapter weights"

        # 2. ControlNet
        if any(k.startswith("control_model.") or ".controlnet_" in k or "input_hint_block." in k for k in sample_keys):
            return "controlnet", 0.95, "Safetensors tensor keys match ControlNet architecture"

        # 3. Full Checkpoints (contain both UNet/diffusion + text encoder or VAE)
        has_unet = any(
            k.startswith("model.diffusion_model.") or k.startswith("double_blocks.") or k.startswith("single_blocks.") or k.startswith("transformer_blocks.")
            for k in sample_keys
        )
        has_te = any(
            k.startswith("cond_stage_model.") or k.startswith("conditioner.embedders.") or k.startswith("text_encoders.") or k.startswith("text_model.")
            for k in sample_keys
        )
        has_vae = any(
            k.startswith("first_stage_model.") or (k.startswith("encoder.") and any(d.startswith("decoder.") for d in sample_keys))
            for k in sample_keys
        )

        if has_unet and (has_te or has_vae):
            return "checkpoints", 0.96, "Safetensors contains bundled diffusion backbone + text encoder/VAE"

        # 4. Standalone VAE
        if any(k.startswith("first_stage_model.") for k in sample_keys) and not has_unet:
            return "vae", 0.95, "Safetensors contains standalone first_stage_model VAE weights"
        if any(k.startswith("decoder.up_blocks.") or k.startswith("encoder.down_blocks.") for k in sample_keys) and not has_unet:
            return "vae", 0.93, "Safetensors contains standalone encoder/decoder VAE blocks"

        # 5. CLIP Vision
        if "vision_model." in joined and "text_model." not in joined and not has_unet:
            return "clip_vision", 0.95, "Safetensors contains vision_model CLIP Vision weights"

        # 6. Text Encoders (T5, CLIP-L, CLIP-G, Gemma, Qwen, LLaMA)
        if any(k.startswith("encoder.block.") and ".SelfAttention." in joined for k in sample_keys) and not has_unet:
            return "text_encoders", 0.94, "Safetensors contains T5 encoder blocks"
        if any(k.startswith("text_model.") or k.startswith("transformer.text_model.") for k in sample_keys) and not has_unet:
            return "text_encoders", 0.93, "Safetensors contains CLIP text_model weights"
        if any(k.startswith("model.layers.") for k in sample_keys) and "embed_tokens.weight" in joined and not has_unet:
            return "text_encoders", 0.90, "Safetensors contains LLM text encoder layers"

        # 7. Standalone Diffusion Models (Flux, SD3, Wan, Hunyuan, LTX, UNet)
        if has_unet:
            return "diffusion_models", 0.92, "Safetensors contains standalone diffusion/UNet backbone weights"

        # 8. Super-resolution Upscalers (ESRGAN / RRDB / SwinIR)
        if any("RRDB" in k or "model.0.weight" in k or "conv_first.weight" in k for k in sample_keys) and "latent" not in str(meta).lower():
            return "upscale_models", 0.85, "Safetensors contains image super-resolution network weights"

        return None

    def classify(
        self,
        filename: str,
        node_type: str | None = None,
        input_name: str | None = None,
        url: str | None = None,
        repo_id: str | None = None,
        embedded_directory: str | None = None,
        safetensors_header: dict[str, Any] | None = None,
        civitai_type: str | None = None,
    ) -> ClassificationResult:
        """Classify a model file using multi-signal scoring across all 9 ComfyUI categories."""
        candidates: list[tuple[str, float, str, str]] = []

        # Signal 0: Explicit embedded directory in workflow properties.models
        emb_cat = _normalize_category(embedded_directory)
        if emb_cat:
            candidates.append((emb_cat, 0.93, "workflow_metadata", f"Workflow metadata specifies directory '{embedded_directory}'"))

        # Signal 1: Safetensors header inspection (highest structural accuracy)
        if safetensors_header:
            st_res = self.classify_from_safetensors_header(safetensors_header)
            if st_res:
                candidates.append((st_res[0], st_res[1], "safetensors_header", st_res[2]))

        # Signal 2: Workflow node class_type and input_name context
        if input_name:
            in_key = input_name.strip().lower()
            if in_key in INPUT_NAME_TO_CATEGORY:
                cat = INPUT_NAME_TO_CATEGORY[in_key]
                candidates.append((cat, 0.91, "workflow_input", f"Connected to node input '{input_name}'"))

        if node_type:
            nt_key = node_type.strip().lower()
            if nt_key in NODE_CLASS_TO_CATEGORY:
                cat = NODE_CLASS_TO_CATEGORY[nt_key]
                candidates.append((cat, 0.90, "workflow_node", f"Referenced by node '{node_type}'"))
            else:
                # Substring node-type matching for custom loader nodes
                if "lora" in nt_key:
                    candidates.append(("loras", 0.87, "workflow_node", f"Custom LoRA node '{node_type}'"))
                elif "controlnet" in nt_key:
                    candidates.append(("controlnet", 0.87, "workflow_node", f"Custom ControlNet node '{node_type}'"))
                elif "clipvision" in nt_key or "clip_vision" in nt_key:
                    candidates.append(("clip_vision", 0.87, "workflow_node", f"Custom CLIP Vision node '{node_type}'"))
                elif "latentupscale" in nt_key or "latent_upscale" in nt_key:
                    candidates.append(("latent_upscale_models", 0.87, "workflow_node", f"Latent upscale node '{node_type}'"))
                elif "upscale" in nt_key:
                    candidates.append(("upscale_models", 0.86, "workflow_node", f"Upscale model node '{node_type}'"))
                elif "vae" in nt_key:
                    candidates.append(("vae", 0.86, "workflow_node", f"VAE loader node '{node_type}'"))
                elif "unet" in nt_key or "diffusion" in nt_key:
                    candidates.append(("diffusion_models", 0.86, "workflow_node", f"Diffusion model node '{node_type}'"))
                elif "clip" in nt_key or "textencoder" in nt_key or "text_encoder" in nt_key:
                    candidates.append(("text_encoders", 0.85, "workflow_node", f"Text encoder node '{node_type}'"))
                elif "checkpoint" in nt_key:
                    candidates.append(("checkpoints", 0.85, "workflow_node", f"Checkpoint loader node '{node_type}'"))

        # Signal 3: Civitai model type mapping
        if civitai_type:
            civ_map = {
                "lora": "loras",
                "locon": "loras",
                "dora": "loras",
                "checkpoint": "checkpoints",
                "vae": "vae",
                "controlnet": "controlnet",
                "upscaler": "upscale_models",
                "textualinversion": "loras",
            }
            mapped = civ_map.get(civitai_type.strip().lower())
            if mapped:
                candidates.append((mapped, 0.89, "civitai_metadata", f"Civitai model type '{civitai_type}'"))

        # Signal 4: URL / repo_id / filename regex heuristics
        combined_text = " ".join(p for p in (url or "", repo_id or "", filename) if p)
        for pattern, cat, conf, reason in REGEX_HEURISTICS:
            if pattern.search(combined_text):
                candidates.append((cat, conf, "regex_heuristic", reason))
                break

        # Also check directory segments in URL path (e.g. /loras/, /vae/, /text_encoders/)
        if url:
            lower_url = url.lower()
            for cat in MODEL_CATEGORIES:
                if f"/{cat}/" in lower_url:
                    candidates.append((cat, 0.89, "url_path", f"URL path contains '/{cat}/'"))
                    break

        if not candidates:
            default_cat = "checkpoints"
            return ClassificationResult(
                model_type=default_cat,
                confidence=0.40,
                source="fallback",
                reason="No strong signal found; defaulted to checkpoints",
                target_dir=self.resolve_target_directory(default_cat),
            )

        best_cat, best_conf, best_src, best_reason = max(candidates, key=lambda item: item[1])
        return ClassificationResult(
            model_type=best_cat,
            confidence=round(best_conf, 2),
            source=best_src,
            reason=best_reason,
            target_dir=self.resolve_target_directory(best_cat),
        )

    def extract_models_from_workflow(self, workflow: dict[str, Any]) -> list[dict[str, Any]]:
        """Extract all referenced models from either ComfyUI UI graph JSON or API prompt JSON."""
        found: dict[str, dict[str, Any]] = {}

        def _is_uuid_like(val: str | None) -> bool:
            return bool(val and re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", val.strip(), re.I))

        def _register(
            filename: str,
            node_type: str | None = None,
            input_name: str | None = None,
            embedded_url: str | None = None,
            embedded_directory: str | None = None,
        ) -> None:
            norm_name = filename.strip().replace("\\", "/")
            key = norm_name.lower()
            existing = found.get(key)
            if existing:
                if node_type and (not existing.get("node_type") or (_is_uuid_like(existing.get("node_type")) and not _is_uuid_like(node_type))):
                    existing["node_type"] = node_type
                if not existing.get("embedded_url") and embedded_url:
                    existing["embedded_url"] = embedded_url
                if not existing.get("embedded_directory") and embedded_directory:
                    existing["embedded_directory"] = embedded_directory
                if not existing.get("input_name") and input_name:
                    existing["input_name"] = input_name
                return
            found[key] = {
                "filename": norm_name,
                "basename": Path(norm_name).name,
                "node_type": node_type,
                "input_name": input_name,
                "embedded_url": embedded_url,
                "embedded_directory": embedded_directory,
            }

        def _scan_ui_nodes(node_list: list[Any]) -> None:
            for node in node_list:
                if not isinstance(node, dict):
                    continue
                node_type = str(node.get("type") or node.get("title") or "")
                props = node.get("properties")
                if isinstance(props, dict):
                    prop_models = props.get("models")
                    if isinstance(prop_models, list):
                        for item in prop_models:
                            if isinstance(item, dict) and _is_model_filename(item.get("name")):
                                _register(
                                    filename=str(item["name"]),
                                    node_type=node_type,
                                    embedded_url=item.get("url"),
                                    embedded_directory=item.get("directory"),
                                )

                widgets = node.get("widgets_values")
                if isinstance(widgets, list):
                    for val in widgets:
                        if _is_model_filename(val):
                            _register(filename=str(val), node_type=node_type)
                        elif isinstance(val, dict):
                            # Support rgthree Power Lora Loader dicts: {"on": true, "lora": "foo.safetensors"}
                            for sub_k, sub_v in val.items():
                                if _is_model_filename(sub_v):
                                    _register(filename=str(sub_v), node_type=node_type, input_name=str(sub_k))
                elif isinstance(widgets, dict):
                    for w_key, w_val in widgets.items():
                        if _is_model_filename(w_val):
                            _register(filename=str(w_val), node_type=node_type, input_name=str(w_key))

        # Format A: ComfyUI UI Graph JSON ("definitions.subgraphs[*].nodes" + top-level "nodes")
        defs = workflow.get("definitions")
        if isinstance(defs, dict):
            subgraphs = defs.get("subgraphs")
            if isinstance(subgraphs, list):
                for sg in subgraphs:
                    if isinstance(sg, dict) and isinstance(sg.get("nodes"), list):
                        _scan_ui_nodes(sg["nodes"])

        nodes = workflow.get("nodes")
        if isinstance(nodes, list):
            _scan_ui_nodes(nodes)

        # Format B: ComfyUI API Prompt JSON ({ "1": {"class_type": "...", "inputs": {...}} })
        if not isinstance(nodes, list):
            for _node_id, node_data in workflow.items():
                if not isinstance(node_data, dict):
                    continue
                class_type = str(node_data.get("class_type") or "")
                inputs = node_data.get("inputs")
                if not isinstance(inputs, dict):
                    continue
                for input_key, input_val in inputs.items():
                    if _is_model_filename(input_val):
                        _register(filename=str(input_val), node_type=class_type, input_name=str(input_key))

        results: list[dict[str, Any]] = []
        for entry in found.values():
            cls = self.classify(
                filename=entry["filename"],
                node_type=entry.get("node_type"),
                input_name=entry.get("input_name"),
                url=entry.get("embedded_url"),
                embedded_directory=entry.get("embedded_directory"),
            )
            exists, local_cat = self.model_exists_locally(entry["filename"], cls.model_type)
            if exists and local_cat:
                cls = ClassificationResult(
                    model_type=local_cat,
                    confidence=1.0,
                    source="local_disk",
                    reason=f"Found locally in '{local_cat}'",
                    target_dir=self.resolve_target_directory(local_cat),
                )
            entry["exists_locally"] = exists
            entry["classification"] = cls.to_dict()
            results.append(entry)

        results.sort(key=lambda item: (item["exists_locally"], item["filename"].lower()))
        return results

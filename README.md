# ComfyUI-CloudModelSync

Autonomous cloud model resolver, smart `.safetensors` classifier, multi-threaded downloader, storage manager, and token vault built specifically for **ComfyUI on remote cloud GPUs** (Google Colab, RunPod, Vast.ai, Lambda).

Eliminate manual terminal `wget`/`curl` downloads and local browser transfers when running ComfyUI on ephemeral cloud instances.

---

## Features

- **Auto-Detect on Workflow Load (Including Subgraphs)**: Automatically scans loaded or dropped `.json` / `.png` workflows (including `definitions.subgraphs`) for missing models and surfaces a one-click monochrome banner.
- **Autonomous Model URL Resolver**: Resolves missing model filenames without embedded URLs across:
  1. Embedded workflow `properties.models` URLs
  2. ComfyUI-Manager community index (`model-list.json`, 24h cached)
  3. Official `Comfy-Org` Hugging Face file index (6h cached) + Hugging Face Hub API (prioritizing `Comfy-Org`, `Kijai`, `city96`, `black-forest-labs`, `stabilityai`, `lllyasviel`, `Lightricks`, `Wan-AI`)
  4. Civitai API
- **Smart 9-Category Classifier**: Routes models into the exact ComfyUI directory (`checkpoints`, `diffusion_models`, `loras`, `text_encoders`, `vae`, `latent_upscale_models`, `controlnet`, `clip_vision`, `upscale_models`) using workflow node context, remote `.safetensors` HTTP `Range` header inspection, and regex heuristics.
- **Multi-Engine Downloader + Binary Validation & SHA-256**:
  - `aria2c` (`-x 16 -s 16 -k 1M`) with configurable connections & bandwidth limits
  - `aiohttp` async streaming fallback with `.part` resume and safe cross-host redirect `Authorization` stripping (for S3/R2 pre-signed URLs)
  - Optional `hf_transfer` acceleration for datacenter Hugging Face links
  - Automatic HF `/blob/` → `/resolve/` and Civitai page URL normalization, post-download HTML/header validation, SHA-256 checksum verification, and live `app.refreshComboInNodes()` on completion
- **Corrupted Download Analyzer & Auto-Repair**: Scans local model folders for 0-byte files, HTML error pages saved as models, truncated `.safetensors`, invalid `.gguf` headers, and leftover `.part`/`.aria2` files—with one-click delete & automatic re-download.
- **Smart URL, HF Repo Browser & Bulk Manifest Import**: Analyze any HF/Civitai/direct URL, browse a Hugging Face repository tree with checkboxes, or paste bulk URLs / `models.json` manifests.
- **Storage & Cloud Cache Sync**: Inspect disk usage per category, delete unused weights safely, export `models.json` manifests, and push/pull your model library to a private Hugging Face repo or S3 / Cloudflare R2 bucket.
- **Persistent Token Vault**: Masked server-side storage (`0o600` POSIX) for `HF_TOKEN`, `CIVITAI_API_KEY`, and custom domain `Authorization: Bearer` rules.

---

## Google Colab Installation

### In Colab Terminal (bash)
Run this command in the Colab terminal (after ComfyUI is cloned to `/content/ComfyUI` and before starting ComfyUI via your preferred tunnel such as Cloudflare/ngrok):

```bash
apt-get -qq update && apt-get -qq install -y aria2 && git clone https://github.com/harshjamdar/ComfyUI-CloudModelSync.git /content/ComfyUI/custom_nodes/ComfyUI-CloudModelSync && pip install -q -r /content/ComfyUI/custom_nodes/ComfyUI-CloudModelSync/requirements.txt
```

### In a Colab Notebook Cell
Prefix the command with `!` (or use `%%bash` at the top of the cell):

```python
!apt-get -qq update && apt-get -qq install -y aria2 && git clone https://github.com/harshjamdar/ComfyUI-CloudModelSync.git /content/ComfyUI/custom_nodes/ComfyUI-CloudModelSync && pip install -q -r /content/ComfyUI/custom_nodes/ComfyUI-CloudModelSync/requirements.txt
```

### Optional: Speed Boosters & Environment Tokens
If you want `hf-transfer` / `boto3` (for S3/R2 sync) or want to pre-load tokens via environment variables before starting ComfyUI:

```python
import os

# Optional: pre-configure tokens (or set them later in the UI Token Vault)
# os.environ["HF_TOKEN"] = "hf_..."
# os.environ["CIVITAI_API_KEY"] = "..."

!pip install -q hf-transfer boto3
```

*(Note: If your ComfyUI folder is in Google Drive or another path, replace `/content/ComfyUI` with your ComfyUI root path.)*

---

## RunPod / Vast.ai / Lambda Installation

```bash
# 1. Install aria2 for 16x multi-connection downloads
apt-get update && apt-get install -y aria2

# 2. Clone into ComfyUI custom_nodes
cd /workspace/ComfyUI/custom_nodes
git clone https://github.com/harshjamdar/ComfyUI-CloudModelSync.git

# 3. Install dependencies (+ optional hf-transfer / boto3 for S3/R2 sync)
cd ComfyUI-CloudModelSync
pip install -r requirements.txt
pip install hf-transfer boto3  # optional
```

Restart ComfyUI, then click **CloudModelSync** next to the **Manager** button in the top action bar (or press **`Alt+M`**).

---

## Architecture

```text
ComfyUI-CloudModelSync/
├── __init__.py                  # Entry point exporting WEB_DIRECTORY and registering API routes
├── pyproject.toml               # ComfyUI Registry & ComfyUI-Manager metadata
├── requirements.txt             # Dependencies: aiohttp, aiofiles, huggingface_hub
├── server/
│   ├── __init__.py
│   ├── routes.py                # REST endpoints under /api/cloud_model_sync/*
│   ├── model_resolver.py        # Autonomous URL finder & HF Repo tree inspector
│   ├── model_classifier.py      # 9-category classifier (Node context + Regex + Safetensors Header)
│   ├── token_vault.py           # Persistent token & cloud-cache config vault
│   ├── download_manager.py      # aria2c + aiohttp + hf_transfer queue with SHA-256 & WebSocket telemetry
│   └── storage_manager.py       # Disk inventory, safe deletion, manifest export, HF/S3 cloud cache sync
├── web/
│   └── cloud_model_sync.js      # Monochrome dark-mode UI drawer (Auto-Sync, Smart URL, Queue, Storage, Vault)
└── tests/
    └── test_cloud_model_sync.py # Automated async unit & integration tests
```

---

## REST API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/cloud_model_sync/status` | Extension version, categories, engine status, masked tokens |
| `GET` | `/api/cloud_model_sync/directories` | Resolved paths and disk usage per category |
| `POST` | `/api/cloud_model_sync/scan_workflow` | Extract and classify models from UI or API workflow JSON |
| `POST` | `/api/cloud_model_sync/resolve` | Batch-resolve missing models to direct URLs |
| `POST` | `/api/cloud_model_sync/inspect_url` | Normalize URL, probe size, and inspect `.safetensors` header |
| `POST` | `/api/cloud_model_sync/inspect_hf_repo` | List and classify model files in a Hugging Face repository |
| `POST` | `/api/cloud_model_sync/import_bulk` | Inspect/queue newline-separated URLs or a JSON manifest |
| `POST` | `/api/cloud_model_sync/download` | Enqueue one or more downloads |
| `GET` | `/api/cloud_model_sync/queue` | List queued, active, and finished tasks |
| `POST` | `/api/cloud_model_sync/queue/{task_id}/cancel` | Cancel an active or queued download |
| `POST` | `/api/cloud_model_sync/queue/{task_id}/retry` | Retry a failed or cancelled download |
| `DELETE` | `/api/cloud_model_sync/queue/completed` | Clear finished tasks from queue |
| `GET` | `/api/cloud_model_sync/settings` | Get downloader engine & concurrency settings |
| `POST` | `/api/cloud_model_sync/settings` | Update engine, concurrency, aria2 connections, bandwidth, SHA-256 |
| `GET` | `/api/cloud_model_sync/storage` | List local models and disk usage |
| `DELETE` | `/api/cloud_model_sync/storage` | Safely delete a local model file |
| `GET` | `/api/cloud_model_sync/storage/corrupted` | Scan local model folders for HTML/truncated/partial files |
| `POST` | `/api/cloud_model_sync/storage/repair` | Delete corrupted file(s) and auto-resolve + re-download |
| `GET` | `/api/cloud_model_sync/manifest` | Export local models as a portable `models.json` manifest |
| `GET` | `/api/cloud_model_sync/cloud_cache/config` | Get masked cloud cache config (HF private repo / S3 / R2) |
| `POST` | `/api/cloud_model_sync/cloud_cache/config` | Update cloud cache config |
| `POST` | `/api/cloud_model_sync/cloud_cache/sync` | Push or pull models with configured cloud cache |
| `GET` | `/api/cloud_model_sync/tokens` | Get masked token status |
| `POST` | `/api/cloud_model_sync/tokens` | Save/clear HF, Civitai, or custom Bearer tokens |
| `POST` | `/api/cloud_model_sync/tokens/test` | Verify HF or Civitai credentials against live APIs |

---

## License

MIT License — see [LICENSE](LICENSE).

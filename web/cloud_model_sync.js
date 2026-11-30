import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const CATEGORIES = [
    "checkpoints",
    "diffusion_models",
    "loras",
    "text_encoders",
    "vae",
    "latent_upscale_models",
    "controlnet",
    "clip_vision",
    "upscale_models",
];

const STYLES = `
#cms-root, #cms-root * {
    box-sizing: border-box;
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
.cms-mono {
    font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace !important;
}
#cms-floating-btn {
    position: fixed;
    bottom: 18px;
    right: 18px;
    z-index: 9998;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: #111111;
    color: #fafafa;
    border: 1px solid #27272a;
    border-radius: 999px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.55);
    transition: border-color 0.15s ease, background 0.15s ease;
}
#cms-floating-btn:hover {
    background: #18181b;
    border-color: #52525b;
}
#cms-alert-banner {
    position: fixed;
    top: 54px;
    right: 18px;
    z-index: 9997;
    display: none;
    align-items: center;
    gap: 10px;
    background: #111111;
    color: #fafafa;
    border: 1px solid #3f3f46;
    border-radius: 8px;
    padding: 9px 12px;
    font-size: 12px;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.65);
}
#cms-alert-banner.visible {
    display: inline-flex;
}
.cms-menu-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 30px;
    background: #18181b;
    color: #fafafa;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    padding: 0 11px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    margin: 0 4px;
    white-space: nowrap;
}
.cms-menu-btn:hover {
    background: #27272a;
    border-color: #52525b;
}
.cms-badge {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 18px;
    height: 18px;
    padding: 0 5px;
    border-radius: 999px;
    background: #fafafa;
    color: #09090b;
    font-size: 10px;
    font-weight: 700;
}
.cms-badge.hidden {
    display: none;
}
#cms-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.55);
    z-index: 9999;
    display: none;
}
#cms-backdrop.open {
    display: block;
}
#cms-drawer {
    position: fixed;
    top: 0;
    right: 0;
    height: 100vh;
    width: min(650px, 95vw);
    background: #0a0a0a;
    color: #fafafa;
    border-left: 1px solid #27272a;
    z-index: 10000;
    display: flex;
    flex-direction: column;
    transform: translateX(100%);
    transition: transform 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}
#cms-drawer.open {
    transform: translateX(0);
}
.cms-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 16px 20px;
    border-bottom: 1px solid #27272a;
    background: #0a0a0a;
}
.cms-title-wrap {
    display: flex;
    flex-direction: column;
    gap: 2px;
}
.cms-title {
    font-size: 15px;
    font-weight: 600;
    letter-spacing: -0.01em;
    color: #fafafa;
}
.cms-subtitle {
    font-size: 11px;
    color: #71717a;
}
.cms-close-btn {
    background: transparent;
    border: 1px solid #27272a;
    color: #a1a1aa;
    border-radius: 6px;
    width: 28px;
    height: 28px;
    cursor: pointer;
    font-size: 14px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}
.cms-close-btn:hover {
    color: #fafafa;
    border-color: #52525b;
    background: #18181b;
}
.cms-tabs {
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    border-bottom: 1px solid #27272a;
    background: #111111;
}
.cms-tab {
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    color: #a1a1aa;
    padding: 11px 6px;
    font-size: 11px;
    font-weight: 500;
    cursor: pointer;
    transition: color 0.15s ease, border-color 0.15s ease;
}
.cms-tab:hover {
    color: #fafafa;
}
.cms-tab.active {
    color: #fafafa;
    border-bottom-color: #fafafa;
    background: #0a0a0a;
}
.cms-body {
    flex: 1;
    overflow-y: auto;
    padding: 16px 20px;
    display: flex;
    flex-direction: column;
    gap: 14px;
}
.cms-toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}
.cms-btn-group {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
}
.cms-btn {
    background: #18181b;
    color: #fafafa;
    border: 1px solid #27272a;
    border-radius: 6px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: background 0.15s ease, border-color 0.15s ease;
}
.cms-btn:hover:not(:disabled) {
    background: #27272a;
    border-color: #3f3f46;
}
.cms-btn:disabled {
    opacity: 0.45;
    cursor: not-allowed;
}
.cms-btn-primary {
    background: #fafafa;
    color: #09090b;
    border: 1px solid #fafafa;
    font-weight: 600;
}
.cms-btn-primary:hover:not(:disabled) {
    background: #e4e4e7;
    border-color: #e4e4e7;
}
.cms-btn-sm {
    padding: 4px 9px;
    font-size: 11px;
}
.cms-card {
    background: #111111;
    border: 1px solid #27272a;
    border-radius: 8px;
    padding: 12px 14px;
    display: flex;
    flex-direction: column;
    gap: 8px;
}
.cms-card-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
}
.cms-label {
    font-size: 11px;
    font-weight: 500;
    color: #a1a1aa;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}
.cms-input, .cms-select, .cms-textarea {
    width: 100%;
    background: #0a0a0a;
    color: #fafafa;
    border: 1px solid #27272a;
    border-radius: 6px;
    padding: 7px 10px;
    font-size: 12px;
    outline: none;
}
.cms-textarea {
    min-height: 76px;
    resize: vertical;
}
.cms-input:focus, .cms-select:focus, .cms-textarea:focus {
    border-color: #71717a;
}
.cms-pill {
    display: inline-flex;
    align-items: center;
    padding: 2px 7px;
    border-radius: 4px;
    font-size: 10px;
    font-weight: 600;
    border: 1px solid #27272a;
    background: #18181b;
    color: #d4d4d8;
    text-transform: uppercase;
    letter-spacing: 0.03em;
}
.cms-pill-solid {
    background: #fafafa;
    color: #09090b;
    border-color: #fafafa;
}
.cms-pill-muted {
    background: #0a0a0a;
    color: #71717a;
    border-color: #27272a;
}
.cms-progress-track {
    width: 100%;
    height: 6px;
    background: #18181b;
    border-radius: 999px;
    overflow: hidden;
    border: 1px solid #27272a;
}
.cms-progress-fill {
    height: 100%;
    background: #fafafa;
    width: 0%;
    transition: width 0.2s linear;
}
.cms-empty {
    text-align: center;
    padding: 28px 16px;
    color: #71717a;
    font-size: 12px;
    border: 1px dashed #27272a;
    border-radius: 8px;
}
.cms-status-line {
    font-size: 11px;
    color: #a1a1aa;
}
.cms-footer {
    padding: 10px 20px;
    border-top: 1px solid #27272a;
    background: #111111;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11px;
    color: #71717a;
}
`;

function esc(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function formatBytes(bytes) {
    const n = Number(bytes || 0);
    if (!n || n <= 0) return "—";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let idx = 0;
    let val = n;
    while (val >= 1024 && idx < units.length - 1) {
        val /= 1024;
        idx += 1;
    }
    return `${val.toFixed(idx === 0 ? 0 : 2)} ${units[idx]}`;
}

function formatEta(sec) {
    const s = Math.max(0, Math.floor(Number(sec || 0)));
    if (!s) return "—";
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    if (h > 0) return `${h}h ${m}m`;
    if (m > 0) return `${m}m ${r}s`;
    return `${r}s`;
}

async function apiJson(path, options = {}) {
    const resp = await api.fetchApi(path, {
        headers: { "Content-Type": "application/json" },
        ...options,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
        throw new Error(data.error || `HTTP ${resp.status}`);
    }
    return data;
}

class CloudModelSyncUI {
    constructor() {
        this.isOpen = false;
        this.activeTab = "autosync";
        this.scannedModels = [];
        this.urlPreview = null;
        this.hfRepoData = null;
        this.hfSelected = new Set();
        this.queueTasks = [];
        this.settings = null;
        this.showSettings = false;
        this.storageData = null;
        this.storageFilter = "";
        this.corruptedData = null;
        this.cloudCacheConfig = null;
        this.tokenStatus = null;
        this.serverStatus = null;
        this.busy = {
            scanning: false,
            resolving: false,
            inspecting: false,
            hfRepo: false,
            bulk: false,
            storage: false,
            corruptScan: false,
            repairing: false,
            syncing: false,
        };
        this._mount();
        this._bindWebSocket();
        this._hookWorkflowLoad();
        this.refreshStatus();
        this.refreshQueue();
    }

    _mount() {
        if (!document.getElementById("cms-styles")) {
            const style = document.createElement("style");
            style.id = "cms-styles";
            style.textContent = STYLES;
            document.head.appendChild(style);
        }

        const root = document.createElement("div");
        root.id = "cms-root";
        root.innerHTML = `
            <div id="cms-alert-banner">
                <span id="cms-alert-text" class="cms-mono"></span>
                <button id="cms-alert-open" class="cms-btn cms-btn-sm cms-btn-primary">Open Auto-Sync</button>
                <button id="cms-alert-dismiss" class="cms-btn cms-btn-sm">✕</button>
            </div>
            <div id="cms-backdrop"></div>
            <aside id="cms-drawer" aria-label="CloudModelSync Drawer">
                <div class="cms-header">
                    <div class="cms-title-wrap">
                        <div class="cms-title">CloudModelSync</div>
                        <div class="cms-subtitle">Autonomous cloud model resolver, downloader &amp; storage sync</div>
                    </div>
                    <button class="cms-close-btn" id="cms-close-btn" title="Close">✕</button>
                </div>
                <div class="cms-tabs">
                    <button class="cms-tab active" data-tab="autosync">Auto-Sync</button>
                    <button class="cms-tab" data-tab="urlfetch">Smart URL</button>
                    <button class="cms-tab" data-tab="queue">Queue <span class="cms-mono" id="cms-tab-queue-count">(0)</span></button>
                    <button class="cms-tab" data-tab="storage">Storage</button>
                    <button class="cms-tab" data-tab="vault">Vault</button>
                </div>
                <div class="cms-body" id="cms-body"></div>
                <div class="cms-footer">
                    <span id="cms-footer-engine" class="cms-mono">engine: probing...</span>
                    <span id="cms-footer-toast">Ready</span>
                </div>
            </aside>
        `;
        document.body.appendChild(root);

        this.alertBanner = document.getElementById("cms-alert-banner");
        this.alertText = document.getElementById("cms-alert-text");
        this.backdrop = document.getElementById("cms-backdrop");
        this.drawer = document.getElementById("cms-drawer");
        this.bodyEl = document.getElementById("cms-body");
        this.footerEngine = document.getElementById("cms-footer-engine");
        this.footerToast = document.getElementById("cms-footer-toast");
        this.tabQueueCount = document.getElementById("cms-tab-queue-count");

        document.getElementById("cms-alert-open").addEventListener("click", () => {
            this.alertBanner.classList.remove("visible");
            this.activeTab = "autosync";
            this._syncTabButtons();
            this.open();
        });
        document.getElementById("cms-alert-dismiss").addEventListener("click", () => {
            this.alertBanner.classList.remove("visible");
        });

        this.backdrop.addEventListener("click", () => this.close());
        document.getElementById("cms-close-btn").addEventListener("click", () => this.close());

        root.querySelectorAll(".cms-tab").forEach((btn) => {
            btn.addEventListener("click", () => {
                this.activeTab = btn.dataset.tab;
                this._syncTabButtons();
                if (this.activeTab === "vault") this.refreshTokens();
                else if (this.activeTab === "queue") {
                    this.refreshQueue();
                    this.refreshSettings();
                } else if (this.activeTab === "storage") {
                    this.refreshStorage();
                    this.refreshCloudCacheConfig();
                }
                this.render();
            });
        });

        this._mountToolbarButton();
        this.render();
    }

    _mountToolbarButton() {
        const updateBadges = (count) => {
            document.querySelectorAll(".cms-active-badge").forEach((el) => {
                el.textContent = String(count);
                el.classList.toggle("hidden", count <= 0);
            });
        };
        this._updateBadges = updateBadges;

        const floating = document.createElement("button");
        floating.id = "cms-floating-btn";
        floating.title = "Open CloudModelSync (Alt+M)";
        floating.innerHTML = `<span>CloudModelSync</span><span class="cms-badge cms-active-badge hidden">0</span>`;
        floating.addEventListener("click", () => this.toggle());
        document.body.appendChild(floating);

        const tryAttachNearManager = () => {
            if (document.getElementById("cms-menu-btn")) return true;

            // 1. Prefer inserting directly beside ComfyUI's visible "Manager" button in the top action bar
            const buttons = Array.from(document.querySelectorAll("button"));
            const managerBtn = buttons.find(
                (b) => b.offsetParent !== null && /\bmanager\b/i.test((b.textContent || "").trim())
            );

            let targetContainer = null;
            let insertBeforeNode = null;
            if (managerBtn && managerBtn.parentElement && managerBtn.parentElement.offsetParent !== null) {
                targetContainer = managerBtn.parentElement;
                insertBeforeNode = managerBtn;
            } else {
                // 2. Fallback to visible ComfyUI topbar menu containers
                const fallbackMenu =
                    app.menu?.settingsGroup?.element ||
                    document.querySelector(".comfyui-menu .comfyui-button-group, .comfyui-menu-right");
                if (fallbackMenu && fallbackMenu.offsetParent !== null) {
                    targetContainer = fallbackMenu;
                }
            }

            if (!targetContainer) return false;

            const btn = document.createElement("button");
            btn.id = "cms-menu-btn";
            btn.className = "cms-menu-btn";
            btn.title = "Open CloudModelSync (Alt+M)";
            btn.innerHTML = `<span>CloudModelSync</span><span class="cms-badge cms-active-badge hidden">0</span>`;
            btn.addEventListener("click", () => this.toggle());

            if (insertBeforeNode) {
                targetContainer.insertBefore(btn, insertBeforeNode);
            } else {
                targetContainer.appendChild(btn);
            }

            // Only hide the bottom-right floating fallback if the topbar button is actually visible
            if (btn.offsetParent !== null) {
                floating.remove();
            }
            return true;
        };

        if (!tryAttachNearManager()) {
            const observer = new MutationObserver(() => {
                if (tryAttachNearManager()) {
                    observer.disconnect();
                }
            });
            observer.observe(document.body, { childList: true, subtree: true });
            setTimeout(() => observer.disconnect(), 15000);
        }

        window.addEventListener("keydown", (e) => {
            if (e.altKey && e.key.toLowerCase() === "m") {
                e.preventDefault();
                this.toggle();
            } else if (e.key === "Escape" && this.isOpen) {
                this.close();
            }
        });
    }

    _hookWorkflowLoad() {
        if (typeof app.loadGraphData !== "function") return;
        const origLoadGraphData = app.loadGraphData.bind(app);
        app.loadGraphData = async (...args) => {
            const result = await origLoadGraphData(...args);
            setTimeout(() => this.autoDetectMissingOnLoad(), 350);
            return result;
        };
    }

    async autoDetectMissingOnLoad() {
        try {
            const graph = app.graph?.serialize ? app.graph.serialize() : null;
            if (!graph || !Array.isArray(graph.nodes) || graph.nodes.length === 0) return;
            const data = await apiJson("/cloud_model_sync/scan_workflow", {
                method: "POST",
                body: JSON.stringify({ workflow: graph }),
            });
            this._applyScannedModels(data);
            if (data.missing_count > 0 && !this.isOpen) {
                this.alertText.textContent = `${data.missing_count} missing model(s) detected`;
                this.alertBanner.classList.add("visible");
            } else {
                this.alertBanner.classList.remove("visible");
            }
        } catch (_err) {
            // Silent on background auto-detect
        }
    }

    _bindWebSocket() {
        api.addEventListener("cloud_model_sync.progress", (evt) => {
            const task = evt.detail;
            if (!task || !task.task_id) return;
            const idx = this.queueTasks.findIndex((t) => t.task_id === task.task_id);
            const prevStatus = idx >= 0 ? this.queueTasks[idx].status : null;
            if (idx >= 0) {
                this.queueTasks[idx] = task;
            } else {
                this.queueTasks.unshift(task);
            }
            if (task.status === "completed" && prevStatus !== "completed") {
                try {
                    app.refreshComboInNodes?.();
                } catch (_err) {
                    // Ignore if ComfyUI build lacks refreshComboInNodes
                }
                this.setToast(`Completed ${task.filename} (node dropdowns refreshed)`);
            }
            this._updateQueueCounters();
            if (this.isOpen && this.activeTab === "queue") {
                this.render();
            }
        });

        api.addEventListener("cloud_model_sync.queue_update", (evt) => {
            const tasks = evt.detail?.tasks;
            if (Array.isArray(tasks)) {
                this.queueTasks = tasks;
                this._updateQueueCounters();
                if (this.isOpen && this.activeTab === "queue") {
                    this.render();
                }
            }
        });
    }

    _updateQueueCounters() {
        const active = this.queueTasks.filter((t) => t.status === "queued" || t.status === "downloading").length;
        if (this.tabQueueCount) {
            this.tabQueueCount.textContent = `(${this.queueTasks.length})`;
        }
        if (this._updateBadges) {
            this._updateBadges(active);
        }
    }

    setToast(msg) {
        if (this.footerToast) {
            this.footerToast.textContent = msg;
        }
    }

    open() {
        this.isOpen = true;
        this.backdrop.classList.add("open");
        this.drawer.classList.add("open");
        if (this.activeTab === "autosync" && this.scannedModels.length === 0) {
            this.scanCurrentWorkflow();
        } else {
            this.render();
        }
    }

    close() {
        this.isOpen = false;
        this.backdrop.classList.remove("open");
        this.drawer.classList.remove("open");
    }

    toggle() {
        if (this.isOpen) this.close();
        else this.open();
    }

    _syncTabButtons() {
        document.querySelectorAll("#cms-drawer .cms-tab").forEach((b) => {
            b.classList.toggle("active", b.dataset.tab === this.activeTab);
        });
    }

    async refreshStatus() {
        try {
            this.serverStatus = await apiJson("/cloud_model_sync/status");
            const dm = this.serverStatus.download_manager || {};
            this.footerEngine.textContent = dm.aria2c_available
                ? `engine: aria2c (${dm.aria2c_connections || 16}x) + aiohttp`
                : `engine: aiohttp async`;
        } catch (err) {
            this.footerEngine.textContent = `engine: offline (${err.message})`;
        }
    }

    async refreshQueue() {
        try {
            const data = await apiJson("/cloud_model_sync/queue");
            this.queueTasks = data.tasks || [];
            this._updateQueueCounters();
            if (this.isOpen && this.activeTab === "queue") {
                this.render();
            }
        } catch (_err) {
            // Ignore initial poll errors
        }
    }

    async refreshSettings() {
        try {
            this.settings = await apiJson("/cloud_model_sync/settings");
            if (this.isOpen && this.activeTab === "queue") {
                this.render();
            }
        } catch (_err) {
            // Ignore
        }
    }

    async refreshStorage() {
        this.busy.storage = true;
        if (this.isOpen && this.activeTab === "storage") this.render();
        try {
            const q = this.storageFilter ? `?category=${encodeURIComponent(this.storageFilter)}` : "";
            this.storageData = await apiJson(`/cloud_model_sync/storage${q}`);
        } catch (err) {
            this.setToast(`Storage load failed: ${err.message}`);
        } finally {
            this.busy.storage = false;
            if (this.isOpen && this.activeTab === "storage") this.render();
        }
    }

    async scanCorruptedModels() {
        this.busy.corruptScan = true;
        this.setToast("Scanning local models for corruption...");
        if (this.isOpen && this.activeTab === "storage") this.render();
        try {
            const q = this.storageFilter ? `?category=${encodeURIComponent(this.storageFilter)}` : "";
            this.corruptedData = await apiJson(`/cloud_model_sync/storage/corrupted${q}`);
            const cnt = this.corruptedData.corrupted_count || 0;
            this.setToast(cnt > 0 ? `Found ${cnt} corrupted/incomplete file(s).` : "All scanned model files are healthy.");
        } catch (err) {
            this.setToast(`Corruption scan failed: ${err.message}`);
        } finally {
            this.busy.corruptScan = false;
            if (this.isOpen && this.activeTab === "storage") this.render();
        }
    }

    async repairCorruptedModels(items) {
        if (!Array.isArray(items) || items.length === 0) return;
        this.busy.repairing = true;
        this.setToast(`Repairing ${items.length} corrupted model(s)...`);
        if (this.isOpen && this.activeTab === "storage") this.render();
        try {
            const res = await apiJson("/cloud_model_sync/storage/repair", {
                method: "POST",
                body: JSON.stringify({ items }),
            });
            this.setToast(`Deleted ${res.repaired_count} file(s), queued ${res.queued_count} re-download(s).`);
            await this.scanCorruptedModels();
            await this.refreshStorage();
            if (res.queued_count > 0) {
                await this.refreshQueue();
                this.activeTab = "queue";
                this._syncTabButtons();
            }
        } catch (err) {
            this.setToast(`Repair failed: ${err.message}`);
        } finally {
            this.busy.repairing = false;
            this.render();
        }
    }

    async refreshCloudCacheConfig() {
        try {
            this.cloudCacheConfig = await apiJson("/cloud_model_sync/cloud_cache/config");
            if (this.isOpen && this.activeTab === "storage") this.render();
        } catch (_err) {
            // Ignore
        }
    }

    async refreshTokens() {
        try {
            this.tokenStatus = await apiJson("/cloud_model_sync/tokens");
            if (this.isOpen && this.activeTab === "vault") {
                this.render();
            }
        } catch (err) {
            this.setToast(`Token load failed: ${err.message}`);
        }
    }

    _applyScannedModels(data) {
        this.scannedModels = (data.models || []).map((m) => ({
            ...m,
            selectedCategory: m.classification?.model_type || "checkpoints",
            resolvedUrl: m.embedded_url || "",
            resolutionSource: m.embedded_url ? "workflow_embedded" : "",
            sizeBytes: 0,
            sha256: null,
            requiresAuth: false,
            resolutionDetails: "",
        }));
    }

    async scanCurrentWorkflow() {
        this.busy.scanning = true;
        this.render();
        try {
            const graph = app.graph?.serialize ? app.graph.serialize() : null;
            if (!graph) {
                throw new Error("No active ComfyUI graph found");
            }
            const data = await apiJson("/cloud_model_sync/scan_workflow", {
                method: "POST",
                body: JSON.stringify({ workflow: graph }),
            });
            this._applyScannedModels(data);
            this.setToast(`Scanned ${data.total_count} models (${data.missing_count} missing)`);
        } catch (err) {
            this.setToast(`Scan failed: ${err.message}`);
        } finally {
            this.busy.scanning = false;
            this.render();
        }
    }

    async resolveMissingModels() {
        const missing = this.scannedModels.filter((m) => !m.exists_locally);
        if (missing.length === 0) {
            this.setToast("All workflow models are already present locally.");
            return;
        }
        this.busy.resolving = true;
        this.setToast(`Resolving ${missing.length} missing model(s)...`);
        this.render();
        try {
            const payload = missing.map((m) => ({
                filename: m.filename,
                model_type: m.selectedCategory,
                embedded_url: m.embedded_url || null,
                node_type: m.node_type || null,
            }));
            const data = await apiJson("/cloud_model_sync/resolve", {
                method: "POST",
                body: JSON.stringify({ items: payload }),
            });
            const byName = new Map((data.results || []).map((r) => [r.filename, r]));
            let foundCount = 0;
            this.scannedModels = this.scannedModels.map((m) => {
                const res = byName.get(m.filename);
                if (!res) return m;
                if (res.resolved_url) foundCount += 1;
                return {
                    ...m,
                    resolvedUrl: res.resolved_url || m.resolvedUrl,
                    resolutionSource: res.source || m.resolutionSource,
                    sizeBytes: res.size_bytes || m.sizeBytes,
                    sha256: res.sha256 || m.sha256,
                    requiresAuth: Boolean(res.requires_auth),
                    resolutionDetails: res.details || "",
                    selectedCategory: res.model_type_hint || m.selectedCategory,
                };
            });
            this.setToast(`Resolved ${foundCount}/${missing.length} missing model URL(s).`);
        } catch (err) {
            this.setToast(`Resolve failed: ${err.message}`);
        } finally {
            this.busy.resolving = false;
            this.render();
        }
    }

    async downloadResolvedModels() {
        const ready = this.scannedModels.filter((m) => !m.exists_locally && m.resolvedUrl);
        if (ready.length === 0) {
            this.setToast("No resolved missing models to download.");
            return;
        }
        try {
            const items = ready.map((m) => ({
                url: m.resolvedUrl,
                filename: m.filename,
                model_type: m.selectedCategory,
                total_bytes: m.sizeBytes || 0,
                sha256: m.sha256 || null,
            }));
            const res = await apiJson("/cloud_model_sync/download", {
                method: "POST",
                body: JSON.stringify({ items }),
            });
            this.setToast(`Queued ${res.count} download(s).`);
            await this.refreshQueue();
            this.activeTab = "queue";
            this._syncTabButtons();
            this.render();
        } catch (err) {
            this.setToast(`Queue failed: ${err.message}`);
        }
    }

    render() {
        if (!this.bodyEl) return;
        if (this.activeTab === "autosync") this._renderAutoSync();
        else if (this.activeTab === "urlfetch") this._renderUrlFetch();
        else if (this.activeTab === "queue") this._renderQueue();
        else if (this.activeTab === "storage") this._renderStorage();
        else if (this.activeTab === "vault") this._renderVault();
    }

    _renderAutoSync() {
        const missingCount = this.scannedModels.filter((m) => !m.exists_locally).length;
        const resolvedCount = this.scannedModels.filter((m) => !m.exists_locally && m.resolvedUrl).length;

        const cardsHtml = this.scannedModels.length === 0
            ? `<div class="cms-empty">Click <b>Scan Workflow</b> to detect models in the current ComfyUI graph.</div>`
            : this.scannedModels.map((m, idx) => {
                const statusPill = m.exists_locally
                    ? `<span class="cms-pill cms-pill-muted">Local</span>`
                    : m.resolvedUrl
                        ? `<span class="cms-pill cms-pill-solid">Resolved</span>`
                        : `<span class="cms-pill">Missing</span>`;

                const categoryOptions = CATEGORIES.map(
                    (cat) => `<option value="${cat}" ${m.selectedCategory === cat ? "selected" : ""}>${cat}</option>`
                ).join("");

                return `
                    <div class="cms-card" data-idx="${idx}">
                        <div class="cms-card-row">
                            <span class="cms-mono" style="font-size:12px; font-weight:600; word-break:break-all;">${esc(m.filename)}</span>
                            ${statusPill}
                        </div>
                        <div class="cms-card-row" style="font-size:11px; color:#a1a1aa;">
                            <span>Node: <span class="cms-mono">${esc(m.node_type || "unknown")}</span></span>
                            <span class="cms-mono">${m.sizeBytes ? formatBytes(m.sizeBytes) : ""}</span>
                        </div>
                        ${!m.exists_locally ? `
                            <div style="display:grid; grid-template-columns: 165px 1fr; gap:8px; align-items:center;">
                                <select class="cms-select cms-mono cms-cat-select" data-idx="${idx}">
                                    ${categoryOptions}
                                </select>
                                <input class="cms-input cms-mono cms-url-input" data-idx="${idx}" type="text"
                                    placeholder="Paste direct / HF / Civitai URL..." value="${esc(m.resolvedUrl)}" />
                            </div>
                            <div class="cms-card-row">
                                <span class="cms-status-line">${esc(m.resolutionDetails || m.classification?.reason || "")}</span>
                                <button class="cms-btn cms-btn-sm cms-btn-primary cms-dl-one" data-idx="${idx}" ${m.resolvedUrl ? "" : "disabled"}>
                                    Download
                                </button>
                            </div>
                        ` : `
                            <div class="cms-status-line">${esc(m.classification?.reason || "Present on disk")}</div>
                        `}
                    </div>
                `;
            }).join("");

        this.bodyEl.innerHTML = `
            <div class="cms-toolbar">
                <div class="cms-btn-group">
                    <button class="cms-btn" id="cms-scan-btn" ${this.busy.scanning ? "disabled" : ""}>
                        ${this.busy.scanning ? "Scanning..." : "Scan Workflow"}
                    </button>
                    <button class="cms-btn" id="cms-resolve-btn" ${this.busy.resolving || missingCount === 0 ? "disabled" : ""}>
                        ${this.busy.resolving ? "Resolving..." : `Resolve Missing (${missingCount})`}
                    </button>
                </div>
                <button class="cms-btn cms-btn-primary" id="cms-dl-all-btn" ${resolvedCount === 0 ? "disabled" : ""}>
                    Download Resolved (${resolvedCount})
                </button>
            </div>
            ${cardsHtml}
        `;

        document.getElementById("cms-scan-btn")?.addEventListener("click", () => this.scanCurrentWorkflow());
        document.getElementById("cms-resolve-btn")?.addEventListener("click", () => this.resolveMissingModels());
        document.getElementById("cms-dl-all-btn")?.addEventListener("click", () => this.downloadResolvedModels());

        this.bodyEl.querySelectorAll(".cms-cat-select").forEach((sel) => {
            sel.addEventListener("change", (e) => {
                const i = Number(e.target.dataset.idx);
                this.scannedModels[i].selectedCategory = e.target.value;
            });
        });

        this.bodyEl.querySelectorAll(".cms-url-input").forEach((inp) => {
            inp.addEventListener("input", (e) => {
                const i = Number(e.target.dataset.idx);
                this.scannedModels[i].resolvedUrl = e.target.value.trim();
                const btn = this.bodyEl.querySelector(`.cms-dl-one[data-idx="${i}"]`);
                if (btn) btn.disabled = !this.scannedModels[i].resolvedUrl;
            });
        });

        this.bodyEl.querySelectorAll(".cms-dl-one").forEach((btn) => {
            btn.addEventListener("click", async (e) => {
                const i = Number(e.target.dataset.idx);
                const m = this.scannedModels[i];
                if (!m || !m.resolvedUrl) return;
                try {
                    await apiJson("/cloud_model_sync/download", {
                        method: "POST",
                        body: JSON.stringify({
                            url: m.resolvedUrl,
                            filename: m.filename,
                            model_type: m.selectedCategory,
                            total_bytes: m.sizeBytes || 0,
                            sha256: m.sha256 || null,
                        }),
                    });
                    this.setToast(`Queued ${m.filename}`);
                    await this.refreshQueue();
                } catch (err) {
                    this.setToast(`Download failed: ${err.message}`);
                }
            });
        });
    }

    _renderUrlFetch() {
        const preview = this.urlPreview;
        const catOptions = CATEGORIES.map(
            (c) => `<option value="${c}" ${preview?.classification?.model_type === c ? "selected" : ""}>${c}</option>`
        ).join("");

        const hfFilesHtml = this.hfRepoData
            ? `
                <div style="display:flex; flex-direction:column; gap:6px; max-height:220px; overflow-y:auto; margin-top:6px;">
                    ${(this.hfRepoData.files || []).map((f, idx) => `
                        <label class="cms-card-row" style="padding:6px 8px; border:1px solid #27272a; border-radius:6px; cursor:pointer;">
                            <span style="display:flex; align-items:center; gap:8px; min-width:0;">
                                <input type="checkbox" class="cms-hf-cb" data-idx="${idx}" ${this.hfSelected.has(f.rfilename) ? "checked" : ""} />
                                <span class="cms-mono" style="font-size:11px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(f.rfilename)}</span>
                            </span>
                            <span class="cms-mono" style="font-size:10px; color:#a1a1aa; white-space:nowrap;">
                                ${esc(f.classification?.model_type)} · ${formatBytes(f.size_bytes)}
                            </span>
                        </label>
                    `).join("")}
                </div>
                <div class="cms-card-row" style="margin-top:6px;">
                    <span class="cms-status-line">${this.hfSelected.size} selected</span>
                    <button id="cms-hf-queue-selected" class="cms-btn cms-btn-sm cms-btn-primary" ${this.hfSelected.size === 0 ? "disabled" : ""}>
                        Queue Selected
                    </button>
                </div>
            `
            : "";

        this.bodyEl.innerHTML = `
            <div class="cms-card">
                <div class="cms-label">Single URL Analyzer (HF, Civitai, or Direct)</div>
                <div style="display:flex; gap:8px;">
                    <input id="cms-url-field" class="cms-input cms-mono" type="text"
                        placeholder="https://huggingface.co/... or https://civitai.com/models/..."
                        value="${esc(preview?.original_url || "")}" />
                    <button id="cms-analyze-btn" class="cms-btn cms-btn-primary" ${this.busy.inspecting ? "disabled" : ""}>
                        ${this.busy.inspecting ? "Analyzing..." : "Analyze"}
                    </button>
                </div>
                <div class="cms-status-line">
                    Auto-normalizes HF /blob/ links, resolves Civitai model pages, and inspects .safetensors headers.
                </div>
            </div>
            ${preview ? `
                <div class="cms-card">
                    <div class="cms-card-row">
                        <span class="cms-label">Inspection Result</span>
                        <span class="cms-pill cms-pill-solid">${esc(preview.classification?.source || "classified")}</span>
                    </div>
                    <div style="display:grid; grid-template-columns: 1fr 180px; gap:8px;">
                        <div>
                            <div class="cms-label" style="margin-bottom:4px;">Filename</div>
                            <input id="cms-preview-filename" class="cms-input cms-mono" type="text" value="${esc(preview.filename)}" />
                        </div>
                        <div>
                            <div class="cms-label" style="margin-bottom:4px;">Target Folder</div>
                            <select id="cms-preview-cat" class="cms-select cms-mono">${catOptions}</select>
                        </div>
                    </div>
                    <div class="cms-card-row" style="font-size:11px; color:#a1a1aa;">
                        <span>Size: <span class="cms-mono">${formatBytes(preview.size_bytes)}</span></span>
                        <span>Confidence: <span class="cms-mono">${Math.round((preview.classification?.confidence || 0) * 100)}%</span></span>
                    </div>
                    <div class="cms-status-line">${esc(preview.classification?.reason || "")}</div>
                    <div class="cms-card-row">
                        <span class="cms-status-line cms-mono" style="word-break:break-all;">${esc(preview.classification?.target_dir || "")}</span>
                        <button id="cms-preview-queue-btn" class="cms-btn cms-btn-primary">Queue Download</button>
                    </div>
                </div>
            ` : ""}

            <div class="cms-card">
                <div class="cms-label">Hugging Face Repo Browser</div>
                <div style="display:flex; gap:8px;">
                    <input id="cms-hf-repo-field" class="cms-input cms-mono" type="text"
                        placeholder="owner/repo (e.g. Comfy-Org/flux_dev)"
                        value="${esc(this.hfRepoData?.repo_id || "")}" />
                    <button id="cms-hf-browse-btn" class="cms-btn" ${this.busy.hfRepo ? "disabled" : ""}>
                        ${this.busy.hfRepo ? "Loading..." : "List Files"}
                    </button>
                </div>
                ${hfFilesHtml}
            </div>

            <div class="cms-card">
                <div class="cms-label">Bulk URL or JSON Manifest Import</div>
                <textarea id="cms-bulk-input" class="cms-textarea cms-mono"
                    placeholder="Paste newline-separated URLs or a models.json manifest..."></textarea>
                <div class="cms-card-row">
                    <span class="cms-status-line">Auto-classifies and queues all valid entries.</span>
                    <button id="cms-bulk-import-btn" class="cms-btn cms-btn-primary cms-btn-sm" ${this.busy.bulk ? "disabled" : ""}>
                        ${this.busy.bulk ? "Importing..." : "Import & Queue"}
                    </button>
                </div>
            </div>
        `;

        document.getElementById("cms-analyze-btn")?.addEventListener("click", async () => {
            const url = document.getElementById("cms-url-field").value.trim();
            if (!url) return;
            this.busy.inspecting = true;
            this.setToast("Inspecting URL & safetensors header...");
            this.render();
            try {
                this.urlPreview = await apiJson("/cloud_model_sync/inspect_url", {
                    method: "POST",
                    body: JSON.stringify({ url }),
                });
                this.setToast(`Classified as ${this.urlPreview.classification?.model_type}`);
            } catch (err) {
                this.setToast(`Inspect failed: ${err.message}`);
            } finally {
                this.busy.inspecting = false;
                this.render();
            }
        });

        document.getElementById("cms-preview-queue-btn")?.addEventListener("click", async () => {
            if (!this.urlPreview) return;
            const filename = document.getElementById("cms-preview-filename").value.trim();
            const modelType = document.getElementById("cms-preview-cat").value;
            try {
                await apiJson("/cloud_model_sync/download", {
                    method: "POST",
                    body: JSON.stringify({
                        url: this.urlPreview.resolved_url,
                        filename,
                        model_type: modelType,
                        total_bytes: this.urlPreview.size_bytes || 0,
                    }),
                });
                this.setToast(`Queued ${filename}`);
                await this.refreshQueue();
                this.activeTab = "queue";
                this._syncTabButtons();
                this.render();
            } catch (err) {
                this.setToast(`Queue failed: ${err.message}`);
            }
        });

        document.getElementById("cms-hf-browse-btn")?.addEventListener("click", async () => {
            const repo = document.getElementById("cms-hf-repo-field").value.trim();
            if (!repo) return;
            this.busy.hfRepo = true;
            this.hfSelected.clear();
            this.render();
            try {
                this.hfRepoData = await apiJson("/cloud_model_sync/inspect_hf_repo", {
                    method: "POST",
                    body: JSON.stringify({ repo }),
                });
                this.setToast(`Found ${(this.hfRepoData.files || []).length} model file(s) in ${this.hfRepoData.repo_id}`);
            } catch (err) {
                this.setToast(`Repo lookup failed: ${err.message}`);
            } finally {
                this.busy.hfRepo = false;
                this.render();
            }
        });

        this.bodyEl.querySelectorAll(".cms-hf-cb").forEach((cb) => {
            cb.addEventListener("change", (e) => {
                const fileObj = (this.hfRepoData?.files || [])[Number(e.target.dataset.idx)];
                if (!fileObj) return;
                if (e.target.checked) this.hfSelected.add(fileObj.rfilename);
                else this.hfSelected.delete(fileObj.rfilename);
                this.render();
            });
        });

        document.getElementById("cms-hf-queue-selected")?.addEventListener("click", async () => {
            const chosen = (this.hfRepoData?.files || []).filter((f) => this.hfSelected.has(f.rfilename));
            if (chosen.length === 0) return;
            const items = chosen.map((f) => ({
                url: f.resolved_url,
                filename: f.filename,
                model_type: f.classification?.model_type || "checkpoints",
                total_bytes: f.size_bytes || 0,
                sha256: f.sha256 || null,
            }));
            const res = await apiJson("/cloud_model_sync/download", {
                method: "POST",
                body: JSON.stringify({ items }),
            });
            this.setToast(`Queued ${res.count} file(s) from ${this.hfRepoData.repo_id}`);
            await this.refreshQueue();
            this.activeTab = "queue";
            this._syncTabButtons();
            this.render();
        });

        document.getElementById("cms-bulk-import-btn")?.addEventListener("click", async () => {
            const raw = document.getElementById("cms-bulk-input").value.trim();
            if (!raw) return;
            this.busy.bulk = true;
            this.render();
            try {
                let payload = { enqueue: true };
                if (raw.startsWith("{")) {
                    payload.manifest = JSON.parse(raw);
                } else {
                    payload.urls = raw.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
                }
                const res = await apiJson("/cloud_model_sync/import_bulk", {
                    method: "POST",
                    body: JSON.stringify(payload),
                });
                this.setToast(`Imported & queued ${(res.enqueued || []).length} model(s).`);
                await this.refreshQueue();
                this.activeTab = "queue";
                this._syncTabButtons();
            } catch (err) {
                this.setToast(`Bulk import failed: ${err.message}`);
            } finally {
                this.busy.bulk = false;
                this.render();
            }
        });
    }

    _renderQueue() {
        const s = this.settings || {};
        const settingsHtml = this.showSettings
            ? `
                <div class="cms-card">
                    <div class="cms-label">Downloader Engine Settings</div>
                    <div style="display:grid; grid-template-columns: 1fr 1fr; gap:8px;">
                        <div>
                            <div class="cms-label" style="margin-bottom:4px;">Engine</div>
                            <select id="cms-set-engine" class="cms-select cms-mono">
                                <option value="auto" ${s.engine_preference === "auto" ? "selected" : ""}>auto (aria2c -> aiohttp)</option>
                                <option value="aria2c" ${s.engine_preference === "aria2c" ? "selected" : ""}>aria2c</option>
                                <option value="aiohttp" ${s.engine_preference === "aiohttp" ? "selected" : ""}>aiohttp</option>
                                <option value="hf_transfer" ${s.engine_preference === "hf_transfer" ? "selected" : ""}>hf_transfer (HF fast)</option>
                            </select>
                        </div>
                        <div>
                            <div class="cms-label" style="margin-bottom:4px;">Max Concurrent</div>
                            <input id="cms-set-conc" class="cms-input cms-mono" type="number" min="1" max="8" value="${esc(s.max_concurrent ?? 2)}" />
                        </div>
                        <div>
                            <div class="cms-label" style="margin-bottom:4px;">aria2c Connections (-x)</div>
                            <input id="cms-set-conns" class="cms-input cms-mono" type="number" min="1" max="16" value="${esc(s.aria2c_connections ?? 16)}" />
                        </div>
                        <div>
                            <div class="cms-label" style="margin-bottom:4px;">Bandwidth Limit (e.g. 50M)</div>
                            <input id="cms-set-bw" class="cms-input cms-mono" type="text" placeholder="Unlimited" value="${esc(s.bandwidth_limit ?? "")}" />
                        </div>
                    </div>
                    <div class="cms-card-row">
                        <label style="display:inline-flex; align-items:center; gap:6px; font-size:12px; color:#d4d4d8; cursor:pointer;">
                            <input id="cms-set-sha" type="checkbox" ${s.verify_sha256 !== false ? "checked" : ""} />
                            Verify SHA-256 checksums when available
                        </label>
                        <button id="cms-set-save" class="cms-btn cms-btn-sm cms-btn-primary">Apply</button>
                    </div>
                </div>
            `
            : "";

        const listHtml = this.queueTasks.length === 0
            ? `<div class="cms-empty">No downloads in queue.</div>`
            : this.queueTasks.map((t) => {
                const pct = Number(t.percent || 0).toFixed(1);
                const speed = t.speed_bps > 0 ? `${formatBytes(t.speed_bps)}/s` : "—";
                const canCancel = t.status === "queued" || t.status === "downloading";
                const canRetry = t.status === "failed" || t.status === "cancelled";
                const shaPill = t.sha256_verified === true
                    ? `<span class="cms-pill cms-pill-solid">SHA256 OK</span>`
                    : t.sha256_verified === false
                        ? `<span class="cms-pill">HASH MISMATCH</span>`
                        : "";

                return `
                    <div class="cms-card">
                        <div class="cms-card-row">
                            <span class="cms-mono" style="font-size:12px; font-weight:600; word-break:break-all;">${esc(t.filename)}</span>
                            <div class="cms-btn-group">
                                ${shaPill}
                                <span class="cms-pill ${t.status === "completed" ? "cms-pill-solid" : ""}">${esc(t.status)}</span>
                            </div>
                        </div>
                        <div class="cms-card-row" style="font-size:11px; color:#a1a1aa;">
                            <span class="cms-mono">${esc(t.model_type)} · ${esc(t.engine)}</span>
                            <span class="cms-mono">${formatBytes(t.downloaded_bytes)} / ${formatBytes(t.total_bytes)} (${pct}%)</span>
                        </div>
                        <div class="cms-progress-track">
                            <div class="cms-progress-fill" style="width:${Math.min(100, Math.max(0, Number(t.percent || 0)))}%;"></div>
                        </div>
                        <div class="cms-card-row" style="font-size:11px; color:#a1a1aa;">
                            <span class="cms-mono">Speed: ${speed} · ETA: ${formatEta(t.eta_seconds)}</span>
                            <div class="cms-btn-group">
                                ${canCancel ? `<button class="cms-btn cms-btn-sm cms-cancel-btn" data-id="${esc(t.task_id)}">Cancel</button>` : ""}
                                ${canRetry ? `<button class="cms-btn cms-btn-sm cms-retry-btn" data-id="${esc(t.task_id)}">Retry</button>` : ""}
                            </div>
                        </div>
                        ${t.error ? `<div class="cms-status-line cms-mono" style="color:#d4d4d8;">${esc(t.error)}</div>` : ""}
                    </div>
                `;
            }).join("");

        this.bodyEl.innerHTML = `
            <div class="cms-toolbar">
                <span class="cms-label">Active &amp; Recent Transfers</span>
                <div class="cms-btn-group">
                    <button class="cms-btn cms-btn-sm" id="cms-toggle-settings-btn">${this.showSettings ? "Hide Settings" : "Settings"}</button>
                    <button class="cms-btn cms-btn-sm" id="cms-refresh-queue-btn">Refresh</button>
                    <button class="cms-btn cms-btn-sm" id="cms-clear-queue-btn">Clear Finished</button>
                </div>
            </div>
            ${settingsHtml}
            ${listHtml}
        `;

        document.getElementById("cms-toggle-settings-btn")?.addEventListener("click", () => {
            this.showSettings = !this.showSettings;
            if (this.showSettings && !this.settings) this.refreshSettings();
            else this.render();
        });

        document.getElementById("cms-set-save")?.addEventListener("click", async () => {
            try {
                this.settings = await apiJson("/cloud_model_sync/settings", {
                    method: "POST",
                    body: JSON.stringify({
                        engine_preference: document.getElementById("cms-set-engine").value,
                        max_concurrent: Number(document.getElementById("cms-set-conc").value),
                        aria2c_connections: Number(document.getElementById("cms-set-conns").value),
                        bandwidth_limit: document.getElementById("cms-set-bw").value.trim(),
                        verify_sha256: document.getElementById("cms-set-sha").checked,
                    }),
                });
                this.setToast("Downloader settings updated.");
                this.refreshStatus();
                this.render();
            } catch (err) {
                this.setToast(`Settings error: ${err.message}`);
            }
        });

        document.getElementById("cms-refresh-queue-btn")?.addEventListener("click", () => this.refreshQueue());
        document.getElementById("cms-clear-queue-btn")?.addEventListener("click", async () => {
            await apiJson("/cloud_model_sync/queue/completed", { method: "DELETE" });
            await this.refreshQueue();
        });

        this.bodyEl.querySelectorAll(".cms-cancel-btn").forEach((btn) => {
            btn.addEventListener("click", async (e) => {
                await apiJson(`/cloud_model_sync/queue/${e.target.dataset.id}/cancel`, { method: "POST" });
                await this.refreshQueue();
            });
        });

        this.bodyEl.querySelectorAll(".cms-retry-btn").forEach((btn) => {
            btn.addEventListener("click", async (e) => {
                await apiJson(`/cloud_model_sync/queue/${e.target.dataset.id}/retry`, { method: "POST" });
                await this.refreshQueue();
            });
        });
    }

    _renderStorage() {
        const summary = this.storageData?.summary || {};
        const models = this.storageData?.models || [];
        const cc = this.cloudCacheConfig || { provider: "none" };

        const filterOpts = [`<option value="">All Categories</option>`]
            .concat(CATEGORIES.map((c) => `<option value="${c}" ${this.storageFilter === c ? "selected" : ""}>${c}</option>`))
            .join("");

        const modelsHtml = this.busy.storage
            ? `<div class="cms-empty">Scanning local model directories...</div>`
            : models.length === 0
                ? `<div class="cms-empty">No local models found for this filter.</div>`
                : models.slice(0, 80).map((m) => `
                    <div class="cms-card-row" style="padding:6px 0; border-bottom:1px solid #18181b;">
                        <div style="min-width:0;">
                            <div class="cms-mono" style="font-size:12px; word-break:break-all;">${esc(m.filename)}</div>
                            <div class="cms-mono" style="font-size:10px; color:#71717a;">${esc(m.category)} · ${formatBytes(m.size_bytes)}</div>
                        </div>
                        <button class="cms-btn cms-btn-sm cms-del-model" data-cat="${esc(m.category)}" data-file="${esc(m.filename)}">Delete</button>
                    </div>
                `).join("");

        const corruptedList = this.corruptedData?.corrupted || [];
        const corruptHtml = this.busy.corruptScan
            ? `<div class="cms-status-line">Inspecting safetensors headers &amp; file signatures...</div>`
            : !this.corruptedData
                ? `<div class="cms-status-line">Scan for 132 KB HTML pages, truncated safetensors, or partial downloads.</div>`
                : corruptedList.length === 0
                    ? `<div class="cms-status-line">Checked ${this.corruptedData.scanned_count} file(s): 0 corrupted.</div>`
                    : corruptedList.map((c, idx) => `
                        <div class="cms-card-row" style="padding:6px 0; border-bottom:1px solid #18181b;">
                            <div style="min-width:0;">
                                <div class="cms-mono" style="font-size:12px; word-break:break-all;">${esc(c.filename)}</div>
                                <div class="cms-mono" style="font-size:10px; color:#a1a1aa;">${esc(c.category)} · ${formatBytes(c.size_bytes)} · ${esc(c.reason)}</div>
                            </div>
                            <div class="cms-btn-group">
                                <button class="cms-btn cms-btn-sm cms-del-corrupt" data-idx="${idx}">Delete</button>
                                <button class="cms-btn cms-btn-sm cms-btn-primary cms-repair-one" data-idx="${idx}" ${this.busy.repairing ? "disabled" : ""}>Re-download</button>
                            </div>
                        </div>
                    `).join("");

        this.bodyEl.innerHTML = `
            <div class="cms-toolbar">
                <div class="cms-btn-group" style="align-items:center;">
                    <select id="cms-storage-filter" class="cms-select cms-mono" style="width:180px;">${filterOpts}</select>
                    <button id="cms-storage-refresh" class="cms-btn cms-btn-sm">Refresh</button>
                </div>
                <button id="cms-export-manifest" class="cms-btn cms-btn-sm">Export Manifest</button>
            </div>

            <div class="cms-card">
                <div class="cms-card-row">
                    <span class="cms-label">Corrupted Download Analyzer</span>
                    <div class="cms-btn-group">
                        <button id="cms-scan-corrupt" class="cms-btn cms-btn-sm" ${this.busy.corruptScan ? "disabled" : ""}>
                            ${this.busy.corruptScan ? "Scanning..." : "Scan Corrupt"}
                        </button>
                        ${corruptedList.length > 0 ? `
                            <button id="cms-repair-all" class="cms-btn cms-btn-sm cms-btn-primary" ${this.busy.repairing ? "disabled" : ""}>
                                ${this.busy.repairing ? "Repairing..." : `Repair All (${corruptedList.length})`}
                            </button>
                        ` : ""}
                    </div>
                </div>
                ${corruptHtml}
            </div>

            <div class="cms-card">
                <div class="cms-card-row">
                    <span class="cms-label">Local Model Inventory</span>
                    <span class="cms-mono" style="font-size:11px; color:#a1a1aa;">
                        ${summary.total_files || 0} files · ${formatBytes(summary.total_bytes || 0)}
                    </span>
                </div>
                <div style="max-height:240px; overflow-y:auto;">
                    ${modelsHtml}
                </div>
            </div>

            <div class="cms-card">
                <div class="cms-card-row">
                    <span class="cms-label">Cloud Cache Sync (Pod Restore / Backup)</span>
                    <span class="cms-pill ${cc.provider !== "none" ? "cms-pill-solid" : "cms-pill-muted"}">${esc(cc.provider || "none")}</span>
                </div>
                <select id="cms-cc-provider" class="cms-select cms-mono">
                    <option value="none" ${cc.provider === "none" ? "selected" : ""}>Disabled</option>
                    <option value="huggingface" ${cc.provider === "huggingface" ? "selected" : ""}>Hugging Face Private Repo</option>
                    <option value="s3" ${cc.provider === "s3" ? "selected" : ""}>S3 / Cloudflare R2</option>
                </select>
                <div id="cms-cc-fields" style="display:flex; flex-direction:column; gap:8px;">
                    ${cc.provider === "huggingface" ? `
                        <input id="cms-cc-hf-repo" class="cms-input cms-mono" type="text" placeholder="username/my-comfy-cache" value="${esc(cc.hf_repo_id || "")}" />
                    ` : cc.provider === "s3" ? `
                        <input id="cms-cc-s3-endpoint" class="cms-input cms-mono" type="text" placeholder="Endpoint URL (leave blank for AWS S3)" value="${esc(cc.s3_endpoint_url || "")}" />
                        <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
                            <input id="cms-cc-s3-bucket" class="cms-input cms-mono" type="text" placeholder="Bucket name" value="${esc(cc.s3_bucket || "")}" />
                            <input id="cms-cc-s3-prefix" class="cms-input cms-mono" type="text" placeholder="comfyui-models/" value="${esc(cc.s3_prefix || "")}" />
                        </div>
                        <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
                            <input id="cms-cc-s3-ak" class="cms-input cms-mono" type="text" placeholder="Access Key ID" value="${esc(cc.s3_access_key_id || "")}" />
                            <input id="cms-cc-s3-sk" class="cms-input cms-mono" type="password" placeholder="Secret Access Key" value="${esc(cc.s3_secret_access_key || "")}" />
                        </div>
                    ` : `<div class="cms-status-line">Select a provider to push/pull your model library across cloud GPU pods.</div>`}
                </div>
                <div class="cms-card-row">
                    <button id="cms-cc-save" class="cms-btn cms-btn-sm">Save Cache Config</button>
                    <div class="cms-btn-group">
                        <button id="cms-cc-pull" class="cms-btn cms-btn-sm" ${cc.provider === "none" || this.busy.syncing ? "disabled" : ""}>Pull Missing</button>
                        <button id="cms-cc-push" class="cms-btn cms-btn-sm cms-btn-primary" ${cc.provider === "none" || this.busy.syncing ? "disabled" : ""}>Push Local</button>
                    </div>
                </div>
            </div>
        `;

        document.getElementById("cms-storage-filter")?.addEventListener("change", (e) => {
            this.storageFilter = e.target.value;
            this.refreshStorage();
        });
        document.getElementById("cms-storage-refresh")?.addEventListener("click", () => this.refreshStorage());
        document.getElementById("cms-scan-corrupt")?.addEventListener("click", () => this.scanCorruptedModels());
        document.getElementById("cms-repair-all")?.addEventListener("click", () => {
            const items = (this.corruptedData?.corrupted || []).map((c) => ({
                category: c.category,
                filename: c.filename,
            }));
            this.repairCorruptedModels(items);
        });

        this.bodyEl.querySelectorAll(".cms-del-corrupt").forEach((btn) => {
            btn.addEventListener("click", async (e) => {
                const c = (this.corruptedData?.corrupted || [])[Number(e.target.dataset.idx)];
                if (!c) return;
                await apiJson("/cloud_model_sync/storage", {
                    method: "DELETE",
                    body: JSON.stringify({ category: c.category, filename: c.filename }),
                });
                this.setToast(`Deleted corrupted file ${c.filename}`);
                await this.scanCorruptedModels();
                await this.refreshStorage();
            });
        });

        this.bodyEl.querySelectorAll(".cms-repair-one").forEach((btn) => {
            btn.addEventListener("click", (e) => {
                const c = (this.corruptedData?.corrupted || [])[Number(e.target.dataset.idx)];
                if (!c) return;
                this.repairCorruptedModels([{ category: c.category, filename: c.filename }]);
            });
        });

        document.getElementById("cms-export-manifest")?.addEventListener("click", async () => {
            const manifest = await apiJson("/cloud_model_sync/manifest");
            const blob = new Blob([JSON.stringify(manifest, null, 2)], { type: "application/json" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = "models-manifest.json";
            a.click();
            URL.revokeObjectURL(url);
            this.setToast("Exported models-manifest.json");
        });

        this.bodyEl.querySelectorAll(".cms-del-model").forEach((btn) => {
            btn.addEventListener("click", async (e) => {
                const cat = e.target.dataset.cat;
                const file = e.target.dataset.file;
                if (!cat || !file) return;
                if (!confirm(`Delete ${cat}/${file} from disk?`)) return;
                try {
                    const res = await apiJson("/cloud_model_sync/storage", {
                        method: "DELETE",
                        body: JSON.stringify({ category: cat, filename: file }),
                    });
                    this.setToast(`Deleted ${file} (freed ${formatBytes(res.freed_bytes)})`);
                    await this.refreshStorage();
                } catch (err) {
                    this.setToast(`Delete failed: ${err.message}`);
                }
            });
        });

        document.getElementById("cms-cc-provider")?.addEventListener("change", (e) => {
            this.cloudCacheConfig = { ...(this.cloudCacheConfig || {}), provider: e.target.value };
            this.render();
        });

        document.getElementById("cms-cc-save")?.addEventListener("click", async () => {
            const provider = document.getElementById("cms-cc-provider").value;
            const payload = { provider };
            if (provider === "huggingface") {
                payload.hf_repo_id = document.getElementById("cms-cc-hf-repo")?.value.trim() || "";
            } else if (provider === "s3") {
                payload.s3_endpoint_url = document.getElementById("cms-cc-s3-endpoint")?.value.trim() || "";
                payload.s3_bucket = document.getElementById("cms-cc-s3-bucket")?.value.trim() || "";
                payload.s3_prefix = document.getElementById("cms-cc-s3-prefix")?.value.trim() || "";
                payload.s3_access_key_id = document.getElementById("cms-cc-s3-ak")?.value.trim() || "";
                payload.s3_secret_access_key = document.getElementById("cms-cc-s3-sk")?.value.trim() || "";
            }
            this.cloudCacheConfig = await apiJson("/cloud_model_sync/cloud_cache/config", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            this.setToast("Cloud cache settings saved.");
            this.render();
        });

        const runSync = async (action) => {
            this.busy.syncing = true;
            this.setToast(`Running cloud cache ${action}...`);
            this.render();
            try {
                const res = await apiJson("/cloud_model_sync/cloud_cache/sync", {
                    method: "POST",
                    body: JSON.stringify({ action, category: this.storageFilter || null }),
                });
                this.setToast(action === "push" ? `Pushed ${res.uploaded} model(s).` : `Queued ${res.queued} model(s) from cache.`);
                if (action === "pull") await this.refreshQueue();
            } catch (err) {
                this.setToast(`Sync failed: ${err.message}`);
            } finally {
                this.busy.syncing = false;
                this.render();
            }
        };

        document.getElementById("cms-cc-push")?.addEventListener("click", () => runSync("push"));
        document.getElementById("cms-cc-pull")?.addEventListener("click", () => runSync("pull"));
    }

    _renderVault() {
        const hf = this.tokenStatus?.huggingface || {};
        const civ = this.tokenStatus?.civitai || {};
        const customList = this.tokenStatus?.custom_bearers || [];

        const customRows = customList.length === 0
            ? `<div class="cms-status-line">No custom domain bearer rules configured.</div>`
            : customList.map((rule) => `
                <div class="cms-card-row" style="padding:4px 0; border-bottom:1px solid #18181b;">
                    <span class="cms-mono" style="font-size:12px;">${esc(rule.domain)}</span>
                    <div class="cms-btn-group" style="align-items:center;">
                        <span class="cms-mono" style="font-size:11px; color:#71717a;">${esc(rule.masked)}</span>
                        <button class="cms-btn cms-btn-sm cms-del-bearer" data-domain="${esc(rule.domain)}">Remove</button>
                    </div>
                </div>
            `).join("");

        this.bodyEl.innerHTML = `
            <div class="cms-card">
                <div class="cms-card-row">
                    <span class="cms-label">Hugging Face (HF_TOKEN)</span>
                    <span class="cms-pill ${hf.configured ? "cms-pill-solid" : "cms-pill-muted"}">
                        ${hf.configured ? `${esc(hf.source)} · ${esc(hf.masked)}` : "Not Set"}
                    </span>
                </div>
                <input id="cms-hf-input" class="cms-input cms-mono" type="password" placeholder="hf_..." autocomplete="off" />
                <div class="cms-btn-group">
                    <button class="cms-btn cms-btn-primary cms-btn-sm" id="cms-hf-save">Save Token</button>
                    <button class="cms-btn cms-btn-sm" id="cms-hf-test">Test Connection</button>
                    <button class="cms-btn cms-btn-sm" id="cms-hf-clear">Clear</button>
                </div>
            </div>

            <div class="cms-card">
                <div class="cms-card-row">
                    <span class="cms-label">Civitai (CIVITAI_API_KEY)</span>
                    <span class="cms-pill ${civ.configured ? "cms-pill-solid" : "cms-pill-muted"}">
                        ${civ.configured ? `${esc(civ.source)} · ${esc(civ.masked)}` : "Not Set"}
                    </span>
                </div>
                <input id="cms-civ-input" class="cms-input cms-mono" type="password" placeholder="Civitai API key..." autocomplete="off" />
                <div class="cms-btn-group">
                    <button class="cms-btn cms-btn-primary cms-btn-sm" id="cms-civ-save">Save Key</button>
                    <button class="cms-btn cms-btn-sm" id="cms-civ-test">Test Connection</button>
                    <button class="cms-btn cms-btn-sm" id="cms-civ-clear">Clear</button>
                </div>
            </div>

            <div class="cms-card">
                <div class="cms-label">Custom Domain Bearer Headers</div>
                ${customRows}
                <div style="display:grid; grid-template-columns: 160px 1fr auto; gap:8px; margin-top:4px;">
                    <input id="cms-custom-domain" class="cms-input cms-mono" type="text" placeholder="models.example.com" />
                    <input id="cms-custom-token" class="cms-input cms-mono" type="password" placeholder="Bearer token..." autocomplete="off" />
                    <button id="cms-custom-add" class="cms-btn cms-btn-sm cms-btn-primary">Add</button>
                </div>
            </div>
        `;

        document.getElementById("cms-hf-save")?.addEventListener("click", async () => {
            const val = document.getElementById("cms-hf-input").value.trim();
            if (!val) return;
            this.tokenStatus = await apiJson("/cloud_model_sync/tokens", {
                method: "POST",
                body: JSON.stringify({ hf_token: val }),
            });
            this.setToast("Hugging Face token saved.");
            this.render();
        });

        document.getElementById("cms-hf-clear")?.addEventListener("click", async () => {
            this.tokenStatus = await apiJson("/cloud_model_sync/tokens", {
                method: "POST",
                body: JSON.stringify({ hf_token: "" }),
            });
            this.setToast("Hugging Face token cleared.");
            this.render();
        });

        document.getElementById("cms-hf-test")?.addEventListener("click", async () => {
            this.setToast("Testing Hugging Face token...");
            const res = await apiJson("/cloud_model_sync/tokens/test", {
                method: "POST",
                body: JSON.stringify({ provider: "huggingface" }),
            });
            this.setToast(res.ok ? `HF verified: ${res.account}` : `HF error: ${res.error}`);
        });

        document.getElementById("cms-civ-save")?.addEventListener("click", async () => {
            const val = document.getElementById("cms-civ-input").value.trim();
            if (!val) return;
            this.tokenStatus = await apiJson("/cloud_model_sync/tokens", {
                method: "POST",
                body: JSON.stringify({ civitai_api_key: val }),
            });
            this.setToast("Civitai API key saved.");
            this.render();
        });

        document.getElementById("cms-civ-clear")?.addEventListener("click", async () => {
            this.tokenStatus = await apiJson("/cloud_model_sync/tokens", {
                method: "POST",
                body: JSON.stringify({ civitai_api_key: "" }),
            });
            this.setToast("Civitai API key cleared.");
            this.render();
        });

        document.getElementById("cms-civ-test")?.addEventListener("click", async () => {
            this.setToast("Testing Civitai API key...");
            const res = await apiJson("/cloud_model_sync/tokens/test", {
                method: "POST",
                body: JSON.stringify({ provider: "civitai" }),
            });
            this.setToast(res.ok ? `Civitai verified: ${res.account}` : `Civitai error: ${res.error}`);
        });

        document.getElementById("cms-custom-add")?.addEventListener("click", async () => {
            const domain = document.getElementById("cms-custom-domain").value.trim().toLowerCase();
            const token = document.getElementById("cms-custom-token").value.trim();
            if (!domain || !token) return;
            this.tokenStatus = await apiJson("/cloud_model_sync/tokens", {
                method: "POST",
                body: JSON.stringify({ custom_bearer_add: { domain, token } }),
            });
            this.setToast(`Added bearer rule for ${domain}.`);
            this.render();
        });

        this.bodyEl.querySelectorAll(".cms-del-bearer").forEach((btn) => {
            btn.addEventListener("click", async (e) => {
                const domain = e.target.dataset.domain;
                if (!domain) return;
                this.tokenStatus = await apiJson("/cloud_model_sync/tokens", {
                    method: "POST",
                    body: JSON.stringify({ custom_bearer_remove: domain }),
                });
                this.setToast(`Removed bearer rule for ${domain}.`);
                this.render();
            });
        });
    }
}

app.registerExtension({
    name: "ComfyUI.CloudModelSync",
    async setup() {
        new CloudModelSyncUI();
    },
});

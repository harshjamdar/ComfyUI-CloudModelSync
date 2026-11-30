"""ComfyUI-CloudModelSync: Autonomous cloud model resolver, classifier, downloader, and token vault."""

from __future__ import annotations

from .server.routes import register_routes

NODE_CLASS_MAPPINGS: dict = {}
NODE_DISPLAY_NAME_MAPPINGS: dict = {}
WEB_DIRECTORY = "./web"

register_routes()

__all__ = [
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "WEB_DIRECTORY",
]

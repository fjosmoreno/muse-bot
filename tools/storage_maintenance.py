#!/usr/bin/env python3
"""Report storage and optionally prune old caches. No user content is deleted."""
from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

ROOTS = {
    "owner": Path("/opt/jhow/app/jhow-home"),
    "beta1": Path("/var/lib/jhow-beta1"),
    "beta2": Path("/var/lib/jhow-beta2"),
    "beta3": Path("/var/lib/jhow-beta3"),
}
CACHE_NAMES = (".cache", "companion/mcp", "companion/transcripts")


def usage(root: Path) -> tuple[int, int]:
    content = 0
    cache = 0
    for rel in ("media", "companion/media", "companion/创意", "companion/creations", "companion/projects", "projects", "outputs", "artifacts", "cron/output"):
        p = root / rel
        if p.is_dir():
            for f in p.rglob("*"):
                if f.is_file():
                    try: content += f.stat().st_size
                    except OSError: pass
    for rel in CACHE_NAMES:
        p = root / rel
        if p.is_dir():
            for f in p.rglob("*"):
                if f.is_file():
                    try: cache += f.stat().st_size
                    except OSError: pass
    return content, cache


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply-cache-cleanup", action="store_true", help="remove cache directories only")
    args = ap.parse_args()
    for name, root in ROOTS.items():
        content, cache = usage(root)
        print(f"{name:6} content={content/1024/1024:8.2f} MB cache={cache/1024/1024:8.2f} MB")
        if args.apply_cache_cleanup:
            for rel in CACHE_NAMES:
                p = root / rel
                if p.exists():
                    shutil.rmtree(p, ignore_errors=True)
                    print(f"  removed {p}")


if __name__ == "__main__":
    main()

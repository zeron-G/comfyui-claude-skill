#!/usr/bin/env python
"""Civitai search / info / download helper for ComfyUI.

Run with the ComfyUI venv python (needs `requests`):
  D:\\data\\code\\github\\comfyui\\.venv\\Scripts\\python.exe civitai.py ...

Commands:
  search    --query "..." [--types Checkpoint|LORA|TextualInversion|VAE|Controlnet|Upscaler]
            [--base-model "SDXL 1.0"|"Illustrious"|"NoobAI"|"Flux.1 D"|"Wan Video"|...]
            [--sort "Most Downloaded"|"Highest Rated"|"Newest"] [--limit 10] [--nsfw]
  info      --model-id N | --version-id N
  download  --version-id N [--dir PATH] [--filename NAME]

Auth: set CIVITAI_API_TOKEN env var (free key from civitai.com/user/account).
Many downloads 401 without it. Proxy: set HTTPS_PROXY if civitai.com is unreachable.
Downloads resume automatically from a .part file if interrupted.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

API = "https://civitai.com/api/v1"
MODELS_ROOT = Path(r"D:\data\code\github\comfyui\ComfyUI\models")
TYPE_DIR = {
    "Checkpoint": "checkpoints",
    "LORA": "loras",
    "LoCon": "loras",
    "DoRA": "loras",
    "TextualInversion": "embeddings",
    "VAE": "vae",
    "Controlnet": "controlnet",
    "ControlNet": "controlnet",
    "Upscaler": "upscale_models",
    "MotionModule": "animatediff_models",
}


def headers():
    h = {"User-Agent": "comfyui-skill/1.0"}
    tok = os.environ.get("CIVITAI_API_TOKEN")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def brief_version(v):
    return {
        "versionId": v.get("id"),
        "versionName": v.get("name"),
        "baseModel": v.get("baseModel"),
        "publishedAt": v.get("publishedAt"),
        "trainedWords": v.get("trainedWords") or [],
        "files": [
            {
                "name": f.get("name"),
                "sizeGB": round(f.get("sizeKB", 0) / 1048576, 3),
                "type": f.get("type"),
                "fp": (f.get("metadata") or {}).get("fp"),
                "downloadUrl": f.get("downloadUrl"),
            }
            for f in v.get("files", [])
        ],
    }


def cmd_search(args):
    params = {"limit": args.limit, "sort": args.sort, "nsfw": "true" if args.nsfw else "false"}
    if args.query:
        params["query"] = args.query
    if args.types:
        params["types"] = args.types
    if args.base_model:
        params["baseModels"] = args.base_model
    r = requests.get(f"{API}/models", params=params, headers=headers(), timeout=60)
    r.raise_for_status()
    items = []
    for m in r.json().get("items", []):
        versions = m.get("modelVersions") or []
        latest = brief_version(versions[0]) if versions else None
        items.append({
            "modelId": m.get("id"),
            "name": m.get("name"),
            "type": m.get("type"),
            "nsfw": m.get("nsfw"),
            "downloads": (m.get("stats") or {}).get("downloadCount"),
            "url": f"https://civitai.com/models/{m.get('id')}",
            "latestVersion": latest,
        })
    json.dump(items, sys.stdout, indent=2, ensure_ascii=False)
    print()


def cmd_info(args):
    if args.model_id:
        r = requests.get(f"{API}/models/{args.model_id}", headers=headers(), timeout=60)
        r.raise_for_status()
        m = r.json()
        out = {
            "modelId": m.get("id"),
            "name": m.get("name"),
            "type": m.get("type"),
            "nsfw": m.get("nsfw"),
            "versions": [brief_version(v) for v in m.get("modelVersions") or []],
        }
    else:
        r = requests.get(f"{API}/model-versions/{args.version_id}", headers=headers(), timeout=60)
        r.raise_for_status()
        v = r.json()
        out = brief_version(v)
        out["modelName"] = (v.get("model") or {}).get("name")
        out["modelType"] = (v.get("model") or {}).get("type")
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    print()


def filename_from_response(resp, fallback):
    cd = resp.headers.get("Content-Disposition", "")
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', cd)
    return Path(m.group(1)).name if m else fallback


def cmd_download(args):
    meta = requests.get(f"{API}/model-versions/{args.version_id}", headers=headers(), timeout=60)
    meta.raise_for_status()
    v = meta.json()
    mtype = (v.get("model") or {}).get("type", "Checkpoint")
    subdir = TYPE_DIR.get(mtype)
    if args.dir:
        dest_dir = Path(args.dir)
    elif subdir:
        dest_dir = MODELS_ROOT / subdir
    else:
        sys.exit(f"no directory mapping for model type '{mtype}' — pass --dir explicitly")
    dest_dir.mkdir(parents=True, exist_ok=True)

    files = v.get("files") or []
    primary = next((f for f in files if f.get("primary")), files[0] if files else None)
    if not primary:
        sys.exit("this version has no files")
    url = primary["downloadUrl"]
    fallback_name = args.filename or primary.get("name", f"civitai_{args.version_id}.safetensors")

    part = dest_dir / (fallback_name + ".part")
    resume_from = part.stat().st_size if part.exists() else 0
    h = headers()
    if resume_from:
        h["Range"] = f"bytes={resume_from}-"

    with requests.get(url, headers=h, stream=True, timeout=120, allow_redirects=True) as r:
        if r.status_code in (401, 403):
            sys.exit(f"HTTP {r.status_code}: this file needs a valid CIVITAI_API_TOKEN "
                     "(or is early-access / removed). Set the env var and retry.")
        if r.status_code == 416:
            resume_from = 0  # .part is complete or bogus; finalize below
        else:
            r.raise_for_status()
            if resume_from and r.status_code == 200:
                resume_from = 0  # server ignored Range; restart
            final_name = args.filename or filename_from_response(r, fallback_name)
            part = dest_dir / (final_name + ".part")
            total = int(r.headers.get("Content-Length", 0)) + resume_from
            mode = "ab" if resume_from else "wb"
            done = resume_from
            last = time.time()
            with open(part, mode) as fh:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    fh.write(chunk)
                    done += len(chunk)
                    if time.time() - last > 3:
                        pct = f"{done / total * 100:5.1f}%" if total else f"{done >> 20} MB"
                        print(f"  {pct}  ({done >> 20} MB)", file=sys.stderr)
                        last = time.time()
            fallback_name = final_name

    final = dest_dir / fallback_name
    if final.exists():
        final.unlink()
    part.rename(final)
    print(json.dumps({"saved": str(final),
                      "sizeGB": round(final.stat().st_size / 1024**3, 3),
                      "modelType": mtype,
                      "baseModel": v.get("baseModel"),
                      "trainedWords": v.get("trainedWords") or []},
                     indent=2, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search")
    s.add_argument("--query")
    s.add_argument("--types")
    s.add_argument("--base-model", dest="base_model")
    s.add_argument("--sort", default="Most Downloaded",
                   choices=["Most Downloaded", "Highest Rated", "Newest"])
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--nsfw", action="store_true")
    s.set_defaults(fn=cmd_search)

    i = sub.add_parser("info")
    g = i.add_mutually_exclusive_group(required=True)
    g.add_argument("--model-id", type=int)
    g.add_argument("--version-id", type=int)
    i.set_defaults(fn=cmd_info)

    d = sub.add_parser("download")
    d.add_argument("--version-id", type=int, required=True)
    d.add_argument("--dir")
    d.add_argument("--filename")
    d.set_defaults(fn=cmd_download)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

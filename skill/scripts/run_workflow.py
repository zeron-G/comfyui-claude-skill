#!/usr/bin/env python
"""Submit an API-format workflow to a running ComfyUI server, wait, and report outputs.

Usage:
  python run_workflow.py <workflow.json> [--set NODE.INPUT=VALUE ...] [--server 127.0.0.1:8188]
                         [--timeout 1800] [--copy-to DIR] [--randomize-seed]

--set uses "nodeId.inputName=value" (value auto-parsed as JSON when possible):
  --set 5.text="a cat in a spacesuit" --set 3.seed=42 --set 7.width=1024

Prints a JSON summary to stdout: {"prompt_id", "duration_s", "outputs": [abs paths]}.
Stdlib only; works with any Python 3.9+.
"""
import argparse
import json
import random
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

COMFY_OUTPUT = Path(r"D:\data\code\github\comfyui\ComfyUI\output")
COMFY_TEMP = Path(r"D:\data\code\github\comfyui\ComfyUI\temp")


def http_json(url, payload=None, timeout=60):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def parse_value(raw):
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return raw


def apply_overrides(workflow, overrides):
    for item in overrides:
        if "=" not in item or "." not in item.split("=", 1)[0]:
            sys.exit(f"bad --set (want nodeId.input=value): {item}")
        key, raw = item.split("=", 1)
        node_id, input_name = key.split(".", 1)
        if node_id not in workflow:
            sys.exit(f"--set: node {node_id} not in workflow (nodes: {', '.join(sorted(workflow))})")
        workflow[node_id].setdefault("inputs", {})[input_name] = parse_value(raw)


def randomize_seeds(workflow):
    for node in workflow.values():
        for k in ("seed", "noise_seed"):
            if k in node.get("inputs", {}) and isinstance(node["inputs"][k], (int, float)):
                node["inputs"][k] = random.randint(0, 2**48)


def collect_outputs(history_entry):
    paths = []
    for node_output in history_entry.get("outputs", {}).values():
        for key in ("images", "gifs", "videos", "audio"):
            for item in node_output.get(key, []):
                base = COMFY_TEMP if item.get("type") == "temp" else COMFY_OUTPUT
                p = base / item.get("subfolder", "") / item["filename"]
                paths.append(str(p))
    return paths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workflow")
    ap.add_argument("--set", action="append", default=[], dest="overrides")
    ap.add_argument("--server", default="127.0.0.1:8188")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--copy-to")
    ap.add_argument("--randomize-seed", action="store_true")
    args = ap.parse_args()

    base = f"http://{args.server}"
    workflow = json.loads(Path(args.workflow).read_text(encoding="utf-8"))
    if not all(isinstance(v, dict) and "class_type" in v for v in workflow.values()):
        sys.exit("This is not an API-format workflow (expected {nodeId: {class_type, inputs}}). "
                 "Export with 'Save (API Format)' or use a template from the skill's workflows/ dir.")
    apply_overrides(workflow, args.overrides)
    if args.randomize_seed:
        randomize_seeds(workflow)

    try:
        resp = http_json(f"{base}/prompt", {"prompt": workflow, "client_id": str(uuid.uuid4())})
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            err = json.loads(body)
            print(json.dumps(err.get("error", err), indent=2, ensure_ascii=False), file=sys.stderr)
            for node_id, ne in (err.get("node_errors") or {}).items():
                print(f"node {node_id} ({ne.get('class_type')}):", file=sys.stderr)
                for detail in ne.get("errors", []):
                    print(f"  - {detail.get('message')}: {detail.get('details')}", file=sys.stderr)
        except (json.JSONDecodeError, ValueError):
            print(body, file=sys.stderr)
        sys.exit(f"prompt rejected (HTTP {e.code})")
    except urllib.error.URLError as e:
        sys.exit(f"cannot reach ComfyUI at {base} — is the server running? ({e.reason})")

    prompt_id = resp["prompt_id"]
    start = time.time()
    last_note = 0.0
    while True:
        elapsed = time.time() - start
        if elapsed > args.timeout:
            sys.exit(f"timed out after {args.timeout}s (prompt_id={prompt_id} may still be running)")
        try:
            hist = http_json(f"{base}/history/{prompt_id}")
        except urllib.error.URLError:
            time.sleep(2)
            continue
        entry = hist.get(prompt_id)
        if entry:
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                for msg in status.get("messages", []):
                    if msg[0] == "execution_error":
                        d = msg[1]
                        print(f"error in node {d.get('node_id')} ({d.get('node_type')}): "
                              f"{d.get('exception_message')}", file=sys.stderr)
                        for line in d.get("traceback", [])[-8:]:
                            print(line.rstrip(), file=sys.stderr)
                sys.exit("execution failed")
            if status.get("completed"):
                outputs = collect_outputs(entry)
                if args.copy_to:
                    import shutil
                    dest = Path(args.copy_to)
                    dest.mkdir(parents=True, exist_ok=True)
                    outputs = [str(shutil.copy2(p, dest)) for p in outputs]
                print(json.dumps({"prompt_id": prompt_id,
                                  "duration_s": round(elapsed, 1),
                                  "outputs": outputs}, indent=2, ensure_ascii=False))
                return
        if elapsed - last_note >= 15:
            print(f"... running ({elapsed:.0f}s)", file=sys.stderr)
            last_note = elapsed
        time.sleep(1)


if __name__ == "__main__":
    main()

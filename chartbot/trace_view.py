"""Read local traces: `python -m chartbot.trace_view` lists recent requests, `... <request id>` prints its stage tree.

    python -m chartbot.trace_view                 recent requests
    python -m chartbot.trace_view 3f9a            one request (an id prefix is enough)
    python -m chartbot.trace_view 3f9a --full     ... with every span's payload, and the profile and system prompts
                                                  they refer to (each is printed in full the first time it is met)

The directory is --dir, else $CHARTBOT_TRACE_DIR.
"""
import argparse
import glob
import json
import os
import sys
from collections import defaultdict
from typing import Optional

from chartbot.tracing import ENV_VAR, PROMPT_DIR


UNATTRIBUTED = "unattributed"


def load_spans(directory: str) -> list[dict]:
    spans = []
    for path in sorted(glob.glob(os.path.join(directory, "*.jsonl"))):
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    span = json.loads(line)
                except ValueError:  # a half-written line from a live server
                    continue
                if isinstance(span, dict) and "span_id" in span:
                    span["request_id"] = span.get("request_id") or UNATTRIBUTED  # e.g. a session uploaded before tracing
                    spans.append(span)
    return spans


def group_requests(spans: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for span in spans:
        grouped[span["request_id"]].append(span)
    return grouped


def _first_start(spans: list[dict]) -> str:
    return min(s["start"] for s in spans)


def summarise(request_id: str, spans: list[dict]) -> dict:
    ids = {s["span_id"] for s in spans}
    roots = [s for s in spans if s.get("parent") not in ids]
    prompt = next((s["payload"].get("prompt") for s in sorted(spans, key=lambda s: s["start"]) if s["payload"].get("prompt")), "")
    return {
        "request_id": request_id, "start": _first_start(spans), "spans": len(spans),
        "total_ms": round(sum(s["duration_ms"] for s in roots), 1),
        "errors": sum(1 for s in spans if s.get("outcome") == "error"), "prompt": prompt or "",
    }


def format_list(grouped: dict[str, list[dict]], limit: int, ellipsis: str = "…") -> str:
    rows = sorted((summarise(rid, spans) for rid, spans in grouped.items()), key=lambda r: r["start"], reverse=True)[:limit]
    if not rows:
        return "No traces found."
    lines = [f"{'request':<18}{'started (UTC)':<26}{'spans':>6}{'total ms':>11}{'errors':>8}  first prompt"]
    for r in rows:
        prompt = r["prompt"] if len(r["prompt"]) <= 50 else r["prompt"][:49] + ellipsis
        lines.append(f"{r['request_id']:<18}{r['start'][:23].replace('T', ' '):<26}{r['spans']:>6}{r['total_ms']:>11}{r['errors']:>8}  {prompt}")
    return "\n".join(lines)


UNICODE_TREE = ("└─ ", "├─ ", "│  ", "…")
ASCII_TREE = ("`- ", "|- ", "|  ", "...")


def _tree_glyphs() -> tuple[str, str, str, str]:
    """Box-drawing characters unless the console (e.g. cp1252 on Windows) cannot show them."""
    try:
        "".join(UNICODE_TREE).encode(getattr(sys.stdout, "encoding", None) or "ascii")
        return UNICODE_TREE
    except (UnicodeEncodeError, LookupError):
        return ASCII_TREE


def _references(payload) -> list[tuple[str, str]]:
    """The ("prompt", hash) and ("profile", request id) references anywhere in a payload, in order."""
    found: list[tuple[str, str]] = []
    if isinstance(payload, dict):
        if isinstance(payload.get("sha256"), str):
            found.append(("prompt", payload["sha256"]))
        if isinstance(payload.get("profile_ref"), str):
            found.append(("profile", payload["profile_ref"]))
        for value in payload.values():
            found += _references(value)
    elif isinstance(payload, list):
        for value in payload:
            found += _references(value)
    return found


def _resolve(kind: str, key: str, spans: list[dict], directory: Optional[str]) -> str:
    if kind == "prompt":
        path = os.path.join(directory or "", PROMPT_DIR, os.path.basename(key) + ".txt")
        try:
            with open(path, encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return f"(prompt file {path} not found)"
    holder = next((s for s in spans if s["stage"] == "profile" and "profile" in s.get("payload", {})), None)
    if holder is None:
        return f"(no profile span for request {key} in these traces)"
    return json.dumps(holder["payload"]["profile"], indent=2, ensure_ascii=False)


def format_tree(spans: list[dict], full: bool = False, glyphs: Optional[tuple] = None, directory: Optional[str] = None) -> str:
    """With `full`, payloads are printed and so is whatever they refer to (system prompts by hash from <directory>/prompts/,
    the dataset profile from the request's profile span), once each."""
    corner, tee, bar, _ = glyphs or UNICODE_TREE
    shown: set[tuple[str, str]] = set()
    ids = {s["span_id"] for s in spans}
    children: dict[Optional[str], list[dict]] = defaultdict(list)
    for span in spans:
        children[span["parent"] if span.get("parent") in ids else None].append(span)  # orphans are shown as roots
    for group in children.values():
        group.sort(key=lambda s: s["start"])

    lines: list[str] = []

    def walk(parent: Optional[str], prefix: str) -> None:
        group = children.get(parent, [])
        for index, span in enumerate(group):
            last = index == len(group) - 1
            branch = "" if parent is None else (corner if last else tee)
            flag = "" if span["outcome"] == "ok" else f"  [{span['outcome']}]"
            error = f"  {span['error']}" if span.get("error") else ""
            lines.append(f"{prefix}{branch}{span['stage']}  {span['duration_ms']:.1f} ms{flag}{error}")
            inner = prefix + ("" if parent is None else ("   " if last else bar))
            if full and span.get("payload"):
                pad = inner + (bar if children.get(span["span_id"]) else "   ")
                for text in json.dumps(span["payload"], indent=2, ensure_ascii=False).splitlines():
                    lines.append(f"{pad}{text}")
                for ref in _references(span["payload"]):
                    if ref in shown:
                        continue
                    shown.add(ref)
                    label = f"system prompt {ref[1]}" if ref[0] == "prompt" else f"dataset profile of request {ref[1]}"
                    lines.append(f"{pad}--- {label} ---")
                    lines.extend(f"{pad}{text}" for text in _resolve(*ref, spans, directory).splitlines())
                    lines.append(f"{pad}--- end ---")
            walk(span["span_id"], inner)

    walk(None, "")
    return "\n".join(lines)


def find_request(grouped: dict[str, list[dict]], wanted: str) -> Optional[str]:
    if wanted in grouped:
        return wanted
    matches = [rid for rid in grouped if rid.startswith(wanted)]
    return matches[0] if len(matches) == 1 else None


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m chartbot.trace_view", description="Inspect local chartbot traces.")
    parser.add_argument("request_id", nargs="?", help="request id (or a unique prefix) to print as a tree")
    parser.add_argument("--dir", default=os.environ.get(ENV_VAR), help=f"trace directory (default: ${ENV_VAR})")
    parser.add_argument("--full", action="store_true", help="include each span's payload, with the profile and system prompts it refers to")
    parser.add_argument("--limit", type=int, default=20, help="how many recent requests to list (default 20)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # payloads may hold characters the console cannot encode
        sys.stdout.reconfigure(errors="replace")

    if not args.dir:
        print(f"No trace directory: pass --dir or set {ENV_VAR}.", file=sys.stderr)
        return 2
    if not os.path.isdir(args.dir):
        print(f"Trace directory not found: {args.dir}", file=sys.stderr)
        return 2
    grouped = group_requests(load_spans(args.dir))
    if args.request_id is None:
        print(format_list(grouped, args.limit, _tree_glyphs()[3]))
        return 0
    request_id = find_request(grouped, args.request_id)
    if request_id is None:
        print(f"No single request matches '{args.request_id}'.", file=sys.stderr)
        return 1
    print(f"request {request_id}")
    print(format_tree(grouped[request_id], full=args.full, glyphs=_tree_glyphs(), directory=args.dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())

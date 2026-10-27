"""Compare two saved eval runs and list every prompt whose result changed.

    python -m tests.evals.compare before.json after.json
"""
import json
import sys


def main(before_path: str, after_path: str) -> None:
    before, after = (json.load(open(p, encoding="utf-8")) for p in (before_path, after_path))
    print(f"{'':18} {'before':>30} {'after':>30}")
    for key in ("outcome_accuracy", "reason_accuracy", "chart_type_accuracy", "render_ok", "p50_s", "p95_s", "checks"):
        print(f"{key:18} {str(before['summary'].get(key)):>30} {str(after['summary'].get(key)):>30}")
    for split in ("original", "tuning", "holdout"):
        for key in ("cases", "outcome_accuracy", "reason_accuracy", "chart_type_accuracy", "render_ok"):
            b, a = (run["summary"].get("splits", {}).get(split, {}).get(key) for run in (before, after))
            if b is not None or a is not None:
                print(f"{split + ' ' + key:34} {str(b):>14} {str(a):>14}")
    old = {r["prompt"]: r for r in before["results"]}
    changed = 0
    for new in after["results"]:
        prev = old.get(new["prompt"])
        if prev is None:
            continue
        diffs = [f"{k}: {prev[k]} -> {new[k]}" for k in ("outcome", "reason", "chart_type", "check_ok", "outcome_ok", "reason_ok", "chart_ok", "render_ok")
                 if prev.get(k) != new.get(k)]
        if bool(prev.get("headline")) != bool(new.get("headline")):
            diffs.append(f"headline: {prev.get('headline')!r} -> {new.get('headline')!r}")
        if bool(prev.get("needs_transform")) != bool(new.get("needs_transform")):
            diffs.append(f"needs_transform: {prev.get('needs_transform')} -> {new.get('needs_transform')}")
        if bool(prev.get("adjustments")) != bool(new.get("adjustments")):
            diffs.append(f"adjustments: {len(prev.get('adjustments') or [])} -> {len(new.get('adjustments') or [])}")
        if diffs:
            changed += 1
            print(f"\nCHANGED {new['prompt']}\n    " + "\n    ".join(diffs))
    print(f"\n{changed} of {len(after['results'])} prompts changed")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

"""Guard against duplicates in bench/cases. Exits 1 on a violation. Wired into pytest (bench/tests), pre-commit and CI.

  1. signatures are unique across the whole suite (and so are ids and normalised prompts)
  2. within a chart type, no two prompts have TF-IDF cosine similarity >= --threshold (default 0.85); the legacy prompts of that type
     are included, so a new case cannot restate an old one
  3. no two cases have a near-identical expected spec (same chart, dataset, mappings, aggregation, derived parts, reference code,
     decline reasons and message patterns)
  4. holdout cases differ from the dev cases of their chart type: not the same dataset with the same columns, and prompt similarity
     below --holdout-threshold (default 0.6)

    python -m bench.tools.check_distinct [--threshold 0.85] [--holdout-threshold 0.6]
"""
import argparse
import itertools
import math
import re
import sys
from collections import Counter, defaultdict

from tests.evals import newcases

TOKEN = re.compile(r"[a-z0-9]+")


def words(text: str) -> list[str]:
    toks = TOKEN.findall(text.lower())
    return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]


def vectors(texts: list[str]) -> list[dict[str, float]]:
    docs = [Counter(words(t)) for t in texts]
    df = Counter(w for d in docs for w in d)
    n = len(docs)
    out = []
    for d in docs:
        vec = {w: (1 + math.log(c)) * (math.log((1 + n) / (1 + df[w])) + 1) for w, c in d.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        out.append({w: v / norm for w, v in vec.items()})
    return out


def cosine(a: dict, b: dict) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(w, 0.0) for w, v in a.items())


def spec_key(case) -> tuple:
    e = case.expected
    norm = lambda s: re.sub(r"\s+", " ", str(s or "")).strip()
    return (case.chart_type, case.dataset, norm(e.get("reference")) + norm(e.get("references")), tuple(sorted((k, str(v)) for k, v in (e.get("mappings") or {}).items())),
            str(e.get("aggregation")), str(e.get("derived")), tuple(e.get("reasons") or ()), tuple(e.get("message_regex") or ()),
            str(e.get("cvd")), str(e.get("axis_order")))


def legacy_prompts() -> dict[str, list[str]]:
    """The 276 original prompts by chart type (read straight from the case tables: loading the YAML suite too would be slow)."""
    from chartbot.schema import CHART_TYPES
    from tests.evals.cases import CASES, STRATUM
    out = defaultdict(list)
    for _, prompt, *_ in CASES:
        if STRATUM.get(prompt) in CHART_TYPES:
            out[STRATUM[prompt]].append(prompt)
    return out


def find_violations(cases, threshold=0.85, holdout_threshold=0.6, legacy=None) -> list[str]:
    problems = []
    for label, keyfn in (("id", lambda c: c.id), ("signature", lambda c: c.signature),
                         ("prompt", lambda c: " ".join(TOKEN.findall(c.prompt.lower())))):
        groups = defaultdict(list)
        for c in cases:
            groups[keyfn(c)].append(c.id)
        problems += [f"duplicate {label}: {', '.join(ids)}" for ids in groups.values() if len(ids) > 1]
    by_type = defaultdict(list)
    for c in cases:
        by_type[c.chart_type].append(c)
    for chart_type, members in by_type.items():
        old = (legacy or {}).get(chart_type, [])
        texts = [c.prompt for c in members] + old
        vecs = vectors(texts)
        for i, j in itertools.combinations(range(len(texts)), 2):
            if i >= len(members):
                continue  # two legacy prompts: not ours to judge
            sim = cosine(vecs[i], vecs[j])
            a = members[i]
            b = members[j] if j < len(members) else None
            other = b.id if b else f"legacy prompt {texts[j]!r}"
            if sim >= threshold:
                problems.append(f"similar prompts ({sim:.2f}) in {chart_type}: {a.id} vs {other}")
            elif b is not None and a.split != b.split and sim >= holdout_threshold:
                problems.append(f"holdout phrasing too close to dev ({sim:.2f}): {a.id} vs {b.id}")
        dev = [c for c in members if c.split == "dev"]
        for h in (c for c in members if c.split == "holdout"):
            for d in dev:
                if h.dataset == d.dataset and set(h.columns) == set(d.columns):
                    problems.append(f"holdout {h.id} uses the same dataset and columns as dev {d.id}")
                    break
    specs = defaultdict(list)
    for c in cases:
        specs[spec_key(c)].append(c.id)
    problems += [f"near-identical expected spec: {', '.join(ids)}" for ids in specs.values() if len(ids) > 1]
    return problems


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--threshold", type=float, default=0.85)
    p.add_argument("--holdout-threshold", type=float, default=0.6)
    a = p.parse_args(argv)
    cases = newcases.load_suite()
    problems = find_violations(cases, a.threshold, a.holdout_threshold, legacy_prompts())
    for line in problems:
        print(line)
    print(f"{len(cases)} cases, {len(problems)} distinctness violations")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

"""Local lexical retrieval; no document content becomes executable instructions."""

import re


def retrieve(evidence, query, allowed_ids, limit=5):
    tokens = set(re.findall(r"\w+", query.casefold()))
    candidates = []
    for item in evidence:
        if item.id not in allowed_ids:
            continue
        score = sum(token in item.text.casefold() for token in tokens)
        if score:
            candidates.append((score, item.id, item))
    return [item for _, _, item in sorted(candidates, key=lambda x: (-x[0], x[1]))[:limit]]

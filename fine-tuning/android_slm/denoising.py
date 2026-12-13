"""Text restoration objectives used by the round-two run."""
import random


def span_corruption(tokens, rate, max_span, rng, encode):
    budget = max(1, round(len(tokens) * rate))
    spans = []
    while budget:
        available = [
            (left, right) for left, right in
            zip([0] + [b + 1 for a, b in spans], [a - 1 for a, b in spans] + [len(tokens)])
            if left < right
        ]
        left, right = rng.choice(available)
        width = min(budget, max_span, right - left)
        start = rng.randint(left, right - width)
        spans.append((start, start + width))
        spans.sort()
        budget -= width
    source, target = [], []
    cursor = 0
    for index, (start, end) in enumerate(spans):
        marker = encode(f" [MASK{index}] ")
        source.extend(tokens[cursor:start] + marker)
        target.extend(marker + tokens[start:end])
        cursor = end
    return source + tokens[cursor:], target


def format_sample(mode, tokens, encode, eos, seed):
    rng = random.Random(seed)
    if mode == "clm":
        source, target = [], tokens
    elif mode == "fim":
        size = max(4, round(len(tokens) * .25))
        start = rng.randint(1, len(tokens) - size - 1)
        source = encode("[PREFIX] ") + tokens[:start] + encode(" [SUFFIX] ") + tokens[start + size:]
        target = tokens[start:start + size]
    elif mode == "suffix":
        cut = len(tokens) * 3 // 4
        source, target = tokens[:cut], tokens[cut:]
    else:
        rate, max_span = (.15, 3) if mode == "span" else (.5, 12)
        source, target = span_corruption(tokens, rate, max_span, rng, encode)
    prefix = encode(f"[{mode.upper()}]\n")
    if mode != "clm":
        prefix += source + encode("\n[RESTORE]\n")
    return prefix, target + [eos]

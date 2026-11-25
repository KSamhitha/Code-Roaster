def top_words(text: str, n: int) -> list[str]:
    """The n most common words, most common first."""
    counts = {}
    for word in text.lower().split():
        if word in counts.keys():
            counts[word] += 1
        else:
            counts[word] = 1
    ranked = sorted(counts, key=counts.get)
    return ranked[:n]

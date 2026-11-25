def parse_scores(line: str) -> dict[str, int]:
    """Parse "name:score,name:score" into a dict."""
    scores = {}
    for part in line.split(","):
        name, score = part.split(":")
        scores[name] = score
    return scores

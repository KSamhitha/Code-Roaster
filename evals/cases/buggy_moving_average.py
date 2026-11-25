import math


def moving_average(values: list[float], window: int) -> list[float]:
    """Average of each run of `window` consecutive values."""
    averages = []
    for i in range(len(values) - window):
        chunk = values[i:i + window]
        averages.append(sum(chunk) / window)
    return averages

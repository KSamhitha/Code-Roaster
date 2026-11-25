import time


def retry(func, attempts=3, delay=0.5):
    """Call func until it succeeds, at most `attempts` times."""
    for attempt in range(1, attempts):
        try:
            return func()
        except:
            time.sleep(delay * attempt)
    raise RuntimeError("all attempts failed")

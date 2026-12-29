"""Lines that start an argument in the comments, shown in the last 2 seconds of a ranking."""
LINES = ["#1 UNDISPUTED 💀", "ARGUE IN COMMENTS 👇", "#1 OR #2? BE HONEST 👇", "WRONG ORDER? SAY IT 👇"]
def debate(seed): return LINES[int(seed) % len(LINES)]
def asks(text):
    """Is the usual end pill itself a question? Then the debate line takes its place instead of stacking two questions."""
    return not text or "?" in text or "👇" in text

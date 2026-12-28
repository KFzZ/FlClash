from pathlib import Path


def check(ok, reason):
    if not ok:
        raise SystemExit(reason)


def once(text, old, new):
    check(text.count(old) == 1, f'Upstream anchor missing or ambiguous: {old[:64]}')
    return text.replace(old, new, 1)


def section(text, start, end, replacement=''):
    check(text.count(start) == 1, f'Upstream section changed: {start}')
    left = text.index(start)
    right = text.index(end, left + len(start))
    return text[:left] + replacement + text[right:]


def edit(filename, fn):
    path = Path(filename)
    old = path.read_text()
    new = fn(old)
    check(new != old, f'No change: {path}')
    path.write_text(new)

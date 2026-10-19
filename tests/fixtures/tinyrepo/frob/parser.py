"""Parsing helpers for frobnicator configs."""


def parse_frobnicator(text):
    """Parse a frobnicator spec into a dict."""
    result = {}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        result[key.strip()] = value.strip()
    return result


class FrobParser:
    def parse(self, text):
        return parse_frobnicator(text)

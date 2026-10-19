"""Small utilities."""


def clamp(value, low, high):
    return max(low, min(high, value))


def normalize_name(name):
    return name.strip().lower()

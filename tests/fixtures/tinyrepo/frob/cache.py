"""Result caching."""

_STORE = {}


def memoize(fn):
    def wrapper(*args):
        if args not in _STORE:
            _STORE[args] = fn(*args)
        return _STORE[args]
    return wrapper

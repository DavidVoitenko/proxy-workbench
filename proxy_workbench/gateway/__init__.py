"""The rotating proxy on this computer, group ports, metrics."""


def __getattr__(name):
    if name in ('Background',):  # a published import, see docs/traffic-budget.md
        from . import server
        return getattr(server, name)
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')

"""Parts of the application that are built when somebody needs them.

The desktop host offers its panels at the start. Whoever reads the attribute gets the finished part, and whoever only
looks with `seen` or `built` loads nothing.
"""
from __future__ import annotations

import threading


class Offer:
    """A part of the desktop host that is not built yet."""

    def __init__(self, host, build):
        self.host, self.build, self.closed = host, build, False
        self._lock = threading.RLock()

    def take(self, app, name):
        with self._lock:
            part = app.__dict__.get(name)
            if part is not self:                # Somebody was faster.
                return part
            if self.closed:
                return None
            part = self.build(self.host)
            app.__dict__[name] = part
            return part

    def close(self):
        """The application ends and nobody has asked for this part. There is nothing to stop."""
        with self._lock:
            self.closed = True


class Later:
    """An attribute of the application that may hold an `Offer`. Whoever reads it gets the finished part."""

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, app, owner=None):
        if app is None:
            return self
        try:
            part = app.__dict__[self.name]
        except KeyError:
            raise AttributeError(self.name) from None
        return part.take(app, self.name) if isinstance(part, Offer) else part

    def __set__(self, app, value):
        app.__dict__[self.name] = value

    def __delete__(self, app):
        try:
            del app.__dict__[self.name]
        except KeyError:
            raise AttributeError(self.name) from None


def offer(app, name, host, build):
    """Leave a part for the end of the start. An application that has not asked for that gets it at once."""
    waits = getattr(app, 'start_deferred', False) is True and isinstance(getattr(type(app), name, None), Later)
    setattr(app, name, Offer(host, build) if waits else build(host))


def seen(app, name):
    """The part or its offer, without building anything."""
    if isinstance(getattr(type(app), name, None), Later):
        return app.__dict__.get(name)
    return getattr(app, name, None)


def built(app, name):
    """The part when it is there already, else None."""
    part = seen(app, name)
    return None if isinstance(part, Offer) else part

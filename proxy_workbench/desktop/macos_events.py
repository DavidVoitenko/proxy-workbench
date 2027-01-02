"""What the Dock, the Finder and the logout of macOS tell a running program.

macOS starts one process per application. A second click on the icon starts nothing, it only sends the first
process the Apple event `rapp`. The same is true for Quit in the Dock and for a logout or a restart: they send
`quit` and wait. This program has a page in the browser instead of windows, so no window library receives these
events for it. One thread does that here. The menu bar helper is another process and cannot see them.
"""
from __future__ import annotations

import ctypes as c
import queue
import sys
import threading

_SERVICES = '/System/Library/Frameworks/CoreServices.framework/CoreServices'
_CORE = int.from_bytes(b'aevt', 'big')
_LINK = int.from_bytes(b'GURL', 'big')
_DIRECT, _UTF8 = int.from_bytes(b'----', 'big'), int.from_bytes(b'utf8', 'big')
#: What a person asks for, and the class and the name of its event. `link` is a click on a link of a kind that the bundle names.
EVENTS = {'reopen': (_CORE, int.from_bytes(b'rapp', 'big')), 'quit': (_CORE, int.from_bytes(b'quit', 'big')),
          'link': (_LINK, _LINK), 'open': (_CORE, int.from_bytes(b'oapp', 'big'))}
THREAD = 'desktop-apple-events'
_SIZE = 1 << 16
_LONGEST = 32 * 1024                    # of a link, see `link_handler.MAX_LINK`
#: MACH_RCV_MSG, with the audit trailer that names the sender. The system reads it before it hands an event over.
_RECEIVE = 0x2 | 0x3 << 24
_TOO_LARGE = 0x10004004                 # MACH_RCV_TOO_LARGE: that message is gone, and the next one is as good as ever.
_Handler = c.CFUNCTYPE(c.c_int16, c.c_void_p, c.c_void_p, c.c_void_p)
_kept = []                              # The system holds the address of a handler as long as the process lives.


def _libraries():
    services, system = c.CDLL(_SERVICES), c.CDLL('/usr/lib/libSystem.B.dylib')
    install = services.AEInstallEventHandler
    install.argtypes, install.restype = [c.c_uint32, c.c_uint32, _Handler, c.c_void_p, c.c_ubyte], c.c_int16
    services.AEGetRegisteredMachPort.argtypes, services.AEGetRegisteredMachPort.restype = [], c.c_uint32
    services.AEGetParamPtr.argtypes = [c.c_void_p, c.c_uint32, c.c_uint32, c.c_void_p, c.c_void_p, c.c_long, c.c_void_p]
    services.AEGetParamPtr.restype = c.c_int16
    services.AEProcessMessage.argtypes, services.AEProcessMessage.restype = [c.c_void_p], c.c_int32
    system.mach_msg.argtypes = [c.c_void_p, c.c_int32, *[c.c_uint32] * 5]
    system.mach_msg.restype = c.c_uint32
    return services, system


def _answer(action):
    """The person waits for the reply, so the work goes on in a thread of its own."""
    def handler(_event, _reply, _reference):
        threading.Thread(target=action, name='desktop-apple-event', daemon=True).start()
        return 0
    return _Handler(handler)


def _link(services, action):
    """The text of the event is gone when the handler returns, so it is read here."""
    def handler(event, _reply, _reference):
        buffer, size = c.create_string_buffer(_LONGEST), c.c_long()
        if not services.AEGetParamPtr(event, _DIRECT, _UTF8, None, buffer, _LONGEST, c.byref(size)) and 0 < size.value <= _LONGEST:
            text = buffer.raw[:size.value].decode('utf-8', 'replace')
            threading.Thread(target=action, args=(text,), name='desktop-apple-event', daemon=True).start()
        return 0
    return _Handler(handler)


def launched_with(seconds):
    """The link that has started this copy, or None.

    macOS gives a link to the copy that it has started itself. One from the login item or from an update is unknown to it, so
    a click starts a second copy, and that one learns only from its first event why it runs.
    """
    first = queue.SimpleQueue()
    if listen({'open': lambda: first.put(None), 'reopen': lambda: first.put(None), 'link': first.put}) is None:
        return None
    try:
        return first.get(timeout=seconds)
    except queue.Empty:
        return None


def listen(actions):
    """Call `actions['reopen']` and `actions['quit']` when macOS asks for them, and `actions['link']` with a link that was
    clicked. Returns the thread, or None."""
    if sys.platform != 'darwin':
        return None
    try:
        services, system = _libraries()
        port = services.AEGetRegisteredMachPort()
        if not port:
            return None
        for name, action in actions.items():
            handler = _link(services, action) if name == 'link' else _answer(action)
            _kept.append(handler)
            if services.AEInstallEventHandler(*EVENTS[name], handler, None, 0):
                return None
    except (OSError, AttributeError):       # A system without them. The menu bar still opens the page and quits.
        return None

    def receive():
        message = c.create_string_buffer(_SIZE)
        while (code := system.mach_msg(message, _RECEIVE, 0, _SIZE, port, 0, 0)) in (0, _TOO_LARGE):
            if not code:
                services.AEProcessMessage(message)

    thread = threading.Thread(target=receive, name=THREAD, daemon=True)
    thread.start()
    return thread

"""An error that says why with a fixed word. It loads nothing, so also the parts that run before the page may use it."""


class VpnError(ValueError):
    """Fixed codes only. Do not copy parser or subprocess messages into errors."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)

"""Placeholder kept so old imports fail clearly.

Use the Chrome extension in /extension for DOM control.
"""


class BrowserController:  # pragma: no cover
    def __init__(self) -> None:
        raise RuntimeError(
            "OS/PyAutoGUI browser control is disabled. "
            "Use the Chrome MV3 extension (content-script DOM)."
        )

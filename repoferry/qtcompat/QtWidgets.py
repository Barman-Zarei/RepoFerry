from . import QT_API

if QT_API == "PySide6":
    from PySide6.QtWidgets import *  # noqa: F401,F403
else:  # pragma: no cover
    from PySide2.QtWidgets import *  # noqa: F401,F403

"""Qt binding shim: PySide6 when available (Windows 10+, Linux, macOS), otherwise PySide2 (Windows 7 / Qt 5.15)."""
try:
    import PySide6  # noqa: F401
    QT_API = "PySide6"
except ImportError:  # pragma: no cover - exercised by the legacy build
    import PySide2  # noqa: F401
    QT_API = "PySide2"

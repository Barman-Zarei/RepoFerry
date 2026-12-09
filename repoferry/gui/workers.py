from repoferry.qtcompat.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    ok = Signal(object)
    err = Signal(str)


class _Job(QRunnable):
    def __init__(self, fn, sig):
        super().__init__()
        self.fn, self.sig = fn, sig

    def run(self):
        try:
            result = self.fn()
        except Exception as e:  # report every failure to the UI instead of crashing the pool
            self.sig.err.emit(str(e) or e.__class__.__name__)
        else:
            self.sig.ok.emit(result)


class AsyncCall(QObject):
    """Runs blocking work (API calls) on the thread pool; callbacks run on the GUI thread."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._active = set()

    def run(self, fn, on_ok=None, on_err=None):
        sig = _Signals(self)
        self._active.add(sig)

        def done(res):
            self._active.discard(sig)
            if on_ok: on_ok(res)

        def fail(msg):
            self._active.discard(sig)
            if on_err: on_err(msg)

        sig.ok.connect(done)
        sig.err.connect(fail)
        QThreadPool.globalInstance().start(_Job(fn, sig))


class EngineBridge(QObject):
    """Thread-safe relay: the engine thread calls emit(); slots run on the GUI thread."""
    received = Signal(dict)  # NB: not named "event"/"emit": those clash with QObject methods

    def push(self, e):
        self.received.emit(e)

"""Run the update check and download off the window's thread, saying what is happening."""

from PySide6.QtCore import QObject, Signal

from mutterquill import paths, updates
from mutterquill.ui.first_run import _Job


class Updater(QObject):
    """status carries a sentence to show; found carries an updates.Update; installed means "restart to finish".

    The three callables default to the real ones and can be replaced in tests.
    """

    status = Signal(str)
    found = Signal(object)
    installed = Signal()

    def __init__(self, check=updates.check, download=updates.download, install=updates.install,
                 configured=updates.configured, can_install=updates.can_install, parent=None):
        super().__init__(parent)
        self._check, self._download, self._install = check, download, install
        self._configured, self._can_install = configured, can_install
        self._job = None
        self.busy = False

    def unavailable(self):
        """Why updates cannot work for this copy, or ""."""
        if not self._configured():
            return "Updates are not set up for this version yet."
        if not self._can_install(paths.HOME):
            return "This copy does not update itself. Download new versions from GitHub."
        return ""

    def look(self, quiet=False):
        """Check for a newer version. quiet is for the check at startup, which stays silent if it cannot run."""
        reason = self.unavailable()
        if reason:
            if not quiet:
                self.status.emit(reason)
            return
        if self.busy:
            if not quiet:
                self.status.emit("An update is already being checked or downloaded.")
            return
        if not quiet:
            self.status.emit("Checking for updates…")
        self._run(self._check, self._checked, quiet)

    def fetch(self, update):
        if self.busy:
            self.status.emit("An update is already being checked or downloaded.")
            return
        self.status.emit(f"Downloading version {update.version}…")
        self._run(
            lambda: self._install(self._download(update, paths.HOME / "update-download"), paths.HOME),
            self._fetched)

    def _run(self, task, then, quiet=False):
        self.busy = True
        self._job = _Job()
        self._job.done.connect(lambda result, error: self._finished(then, result, error, quiet))
        self._job.start(task)

    def _finished(self, then, result, error, quiet=False):
        self.busy = False
        if error:
            if not quiet:
                self.status.emit(error)
        else:
            then(result)

    def _checked(self, update):
        if update is None:
            self.status.emit("Mutterquill is up to date.")
        else:
            self.status.emit(f"Version {update.version} is available.")
            self.found.emit(update)

    def _fetched(self, message):
        self.status.emit(message)
        self.installed.emit()

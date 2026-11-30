"""Free Qt widgets as each test ends.

Windows and dialogs that are only closed stay alive until Python shuts down, where PySide frees them in no
particular order and can crash.
"""

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication


def destroy_widgets():
    for widget in QApplication.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)

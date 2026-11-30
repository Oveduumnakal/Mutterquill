"""Attach a picture: shrink it, recompress it and store it under the user data folder."""

import hashlib
import pathlib

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage

from mutterquill.packs import MAX_MEDIA_BYTES

LONGEST_SIDE = 1280
JPEG_QUALITY = 85


def import_image(source, user_data):
    """Return the stored file name. Raises ValueError if the file is not a usable picture."""
    image = QImage(str(source))
    if image.isNull():
        raise ValueError("That file is not a picture Mutterquill can read.")
    if max(image.width(), image.height()) > LONGEST_SIDE:
        image = image.scaled(LONGEST_SIDE, LONGEST_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    kind, suffix = ("PNG", "png") if image.hasAlphaChannel() else ("JPEG", "jpg")
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, kind, -1 if kind == "PNG" else JPEG_QUALITY)
    data = bytes(buffer.data())
    if not data or len(data) > MAX_MEDIA_BYTES:
        raise ValueError("The picture is still too large after shrinking.")
    name = f"img-{hashlib.sha256(data).hexdigest()[:16]}.{suffix}"
    folder = pathlib.Path(user_data) / "media"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return name

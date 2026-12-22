from pathlib import Path
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PyInstaller.__main__ import run

Path("build").mkdir(exist_ok=True)
image = QImage(256, 256, QImage.Format_ARGB32)
image.fill(0)
painter = QPainter(image)
QSvgRenderer("cadview.svg").render(painter)
painter.end()
image.save("build/icon.png")
run(["--onefile", "--windowed", "--noconfirm", "--name", "CADView",
     "--icon", "build/icon.png", "--add-data", "cadview.svg:.",
     "--exclude-module", "matplotlib", "--exclude-module", "PyQt5",
     "--add-binary", ".venv/Lib/site-packages/cadquery_ocp.libs:cadquery_ocp.libs", "main.py"])

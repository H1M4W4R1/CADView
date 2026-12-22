import sys
from pathlib import Path
import numpy as np
from PySide6 import QtSvg
from PySide6.QtCore import Qt, QPointF, QThread, Signal, QTimer, QItemSelectionModel
from PySide6.QtGui import QIcon, QPainter, QPolygonF, QColor, QShortcut
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QTreeWidget,
    QTreeWidgetItem, QPushButton, QHBoxLayout, QVBoxLayout, QFileDialog, QSlider,
    QMessageBox, QSplitter, QHeaderView, QMenu, QStyledItemDelegate, QWidgetAction, QLabel)
import vtkmodules.qt
vtkmodules.qt.PyQtImpl = "PySide6"
import vtkmodules.vtkRenderingOpenGL2
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackballCamera
from vtkmodules.vtkCommonDataModel import vtkPlane, vtkPlaneCollection, vtkIncrementalOctreePointLocator
from vtkmodules.vtkRenderingCore import vtkRenderer, vtkActor, vtkLightKit, vtkPolyDataMapper, vtkPropPicker
from vtkmodules.vtkFiltersCore import vtkPolyDataPlaneCutter, vtkCleanPolyData
from vtkmodules.vtkFiltersGeneral import vtkContourTriangulator
from models import ModelError, load


class VisibilityIcon(QStyledItemDelegate):
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        state = index.data(Qt.UserRole)
        if state is None:
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(option.rect.center())
        color = QColor(("#f4f4f4", "#dedede", "#999999", "#cccccc")[state])
        pen = painter.pen()
        pen.setColor(color)
        pen.setWidth(2)
        painter.setPen(pen)
        painter.setBrush(color if state == 0 else Qt.NoBrush)
        painter.drawEllipse(-9, -9, 18, 18)
        if state in (1, 3):
            painter.setBrush(color)
            painter.drawPie(-9, -9, 18, 18, (90 if state == 1 else 0)*16, 180*16)
        painter.restore()


class PartsTree(QTreeWidget):
    visibilityChanged = Signal()
    menuRequested = Signal(object, object)
    tips = ("Visible", "Ghost · 25% opacity", "Hidden", "Mixed visibility")

    def __init__(self):
        super().__init__()
        self.setColumnCount(2)
        self.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.header().setSectionResizeMode(1, QHeaderView.Fixed)
        self.setColumnWidth(1, 38)
        self.setItemDelegateForColumn(1, VisibilityIcon(self))

    def mark(self, item, state):
        item.setData(1, Qt.UserRole, state)
        item.setToolTip(1, self.tips[state] + " · Click to change visibility")

    def cycle(self, item):
        state = (item.data(1, Qt.UserRole) + 1) % 3
        if item.data(1, Qt.UserRole) == 3:
            state = 0
        self.set_visibility([item], state)

    def set_visibility(self, items, state, isolate=False):
        if isolate or items is None:
            for root in range(self.topLevelItemCount()):
                self.mark_branch(self.topLevelItem(root), 2 if isolate else state)
        for item in items or ():
            self.mark_branch(item, state)
        for item in items or ():
            parent = item.parent()
            while parent:
                states = {parent.child(i).data(1, Qt.UserRole) for i in range(parent.childCount())}
                self.mark(parent, states.pop() if len(states) == 1 else 3)
                parent = parent.parent()
        self.visibilityChanged.emit()

    def mark_branch(self, item, state):
        stack = [item]
        while stack:
            child = stack.pop()
            self.mark(child, state)
            stack.extend(child.child(i) for i in range(child.childCount()))

    def contextMenuEvent(self, e):
        self.menuRequested.emit(self.itemAt(e.pos()), e.globalPos())

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            return
        pos = e.position().toPoint()
        item = self.itemAt(pos)
        if item and self.columnAt(pos.x()) == 1 and e.button() == Qt.LeftButton:
            self.cycle(item)
            return
        super().mousePressEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space and self.currentItem():
            self.cycle(self.currentItem())
            return
        super().keyPressEvent(e)


class RotationLock(QPushButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.setCheckable(True)
        self.setGeometry(106, 0, 28, 28)
        self.setToolTip("Lock mouse rotation · The view cube stays active")

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pen = p.pen()
        pen.setWidth(2)
        pen.setColor(QColor("#222222" if self.isChecked() else "#ededed"))
        p.setPen(pen)
        p.drawRoundedRect(8, 13, 12, 9, 2, 2)
        x = 10 if self.isChecked() else 14
        p.drawArc(x, 6, 8, 9, 0, 180*16)
        p.drawLine(x, 10, x, 13)
        if self.isChecked():
            p.drawLine(18, 10, 18, 13)


class Cube(QWidget):
    chosen = Signal(object)

    def __init__(self, camera, parent):
        super().__init__(parent)
        self.camera = camera
        self.lock = RotationLock(self)
        self.setFixedSize(134, 134)
        self.setMouseTracking(True)
        self.regions = []
        self.hover = None
        self.setToolTip("Click a face, edge, or corner to orient the view")

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#303030"))
        p.setRenderHint(QPainter.Antialiasing)
        d = np.array(self.camera.GetDirectionOfProjection())
        right = np.cross(d, self.camera.GetViewUp())
        right /= np.linalg.norm(right)
        projection = np.array([right, np.cross(d, right)]) * 30
        self.regions.clear()
        for axis in range(3):
            if abs(d[axis]) < 1e-6:
                continue
            sign = 1 if d[axis] < 0 else -1
            u, v = (axis+1)%3, (axis+2)%3
            cuts = [-1, -.62, .62, 1]
            for i in range(3):
                for j in range(3):
                    direction = [0]*3
                    direction[axis], direction[u], direction[v] = sign, i-1, j-1
                    poly = QPolygonF()
                    for x, y in ((i,j),(i+1,j),(i+1,j+1),(i,j+1)):
                        point = direction.copy()
                        point[u], point[v] = cuts[x], cuts[y]
                        poly.append(QPointF(*([61, 73] + projection @ point)))
                    self.regions.append((poly, direction))
                    p.setPen(QColor("#272727"))
                    p.setBrush(QColor("#ffffff" if self.hover == direction else
                                      ["#999999","#bdbdbd","#dedede"][axis]))
                    p.drawPolygon(poly)
                    if i == j == 1:
                        label = ("+" if sign > 0 else "−") + "XYZ"[axis]
                        if abs(d[axis]) > .38:
                            p.drawText(poly.boundingRect(), Qt.AlignCenter, label)

    def hit(self, point):
        return next((d for poly, d in self.regions
                     if poly.containsPoint(point, Qt.OddEvenFill)), None)

    def mouseMoveEvent(self, e):
        self.hover = self.hit(e.position())
        self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mousePressEvent(self, e):
        direction = self.hit(e.position())
        if direction and e.button() == Qt.LeftButton:
            self.chosen.emit(direction)


class Canvas(QVTKRenderWindowInteractor):
    picked = Signal(object, bool)
    menuRequested = Signal(object, object)
    rotation_locked = False

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.RightButton and (e.position()-self.start).manhattanLength() >= 4:
            self.dragged = True
        if self.rotation_locked and e.buttons() & Qt.LeftButton:
            return
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        self.start = e.position()
        self.dragged = False
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if e.button() in (Qt.LeftButton, Qt.RightButton) and not self.dragged and (e.position()-self.start).manhattanLength() < 4:
            picker = vtkPropPicker()
            x, y = self.GetRenderWindow().GetInteractor().GetEventPosition()
            picker.Pick(x, y, 0, self.renderer)
            if e.button() == Qt.RightButton:
                self.menuRequested.emit(picker.GetActor(), e.globalPosition().toPoint())
            else:
                self.picked.emit(picker.GetActor(), bool(e.modifiers() & Qt.ControlModifier))


class Loader(QThread):
    ready = Signal(object)
    failed = Signal(str)

    def run(self):
        try:
            self.ready.emit(load(self.path))
        except ModelError as exc:
            self.failed.emit(str(exc))
        except PermissionError:
            self.failed.emit("Access denied. Check your file permissions.")
        except Exception as exc:
            self.failed.emit(f"Could not load the model ({type(exc).__name__}). Check the file format and try again.")


def button(name, tip, action):
    widget = QPushButton(name)
    widget.setToolTip(tip)
    widget.clicked.connect(action)
    return widget


def section_cap(mesh, plane):
    # STEP faces and sharp STL edges may have separate, coincident vertices.
    cut = vtkPolyDataPlaneCutter()
    cut.SetInputData(mesh)
    cut.SetPlane(plane)
    cut.InterpolateAttributesOff()
    join = vtkCleanPolyData()
    join.SetInputConnection(cut.GetOutputPort())
    # A thin slice can collapse a uniform spatial grid along the cut axis.
    join.SetLocator(vtkIncrementalOctreePointLocator())
    join.SetTolerance(1e-7)
    join.ConvertLinesToPointsOff()
    fill = vtkContourTriangulator()
    fill.SetInputConnection(join.GetOutputPort())
    mapper = vtkPolyDataMapper()
    mapper.SetInputConnection(fill.GetOutputPort())
    mapper.ScalarVisibilityOff()
    cap = vtkActor()
    cap.SetMapper(mapper)
    cap.GetProperty().LightingOff()
    cap.GetProperty().SetColor(.91, .91, .91)
    cap.SetVisibility(False)
    cap.UseBoundsOff()
    return cap


class Sections(QPushButton):
    changed = Signal()
    modes = ("Off", "XY", "XZ", "YZ")

    def __init__(self):
        super().__init__()
        self.planes = vtkPlaneCollection()
        self.plane = vtkPlane()
        self.index = 0
        self.bounds = None
        self.setToolTip("Left-click to cycle through section planes\nRight-click to move or flip the plane")
        self.clicked.connect(self.cycle)
        self.options = QMenu(self)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        self.position = QLabel()
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimumWidth(210)
        self.slider.setRange(0, 1000)
        self.flip = button("⇄  Flip side", "Show the other side of the section plane", self.update_plane)
        self.flip.setCheckable(True)
        for widget in (self.position, self.slider, self.flip):
            layout.addWidget(widget)
        action = QWidgetAction(self.options)
        action.setDefaultWidget(panel)
        self.options.addAction(action)
        self.slider.valueChanged.connect(self.update_plane)
        self.set_bounds(None)

    def contextMenuEvent(self, event):
        self.options.popup(event.globalPos())

    def set_bounds(self, bounds):
        self.bounds = bounds
        self.setEnabled(bounds is not None)
        self.index = 0
        self.settings = [(500, False)] * len(self.modes)
        self.restore()

    def cycle(self):
        self.settings[self.index] = (self.slider.value(), self.flip.isChecked())
        self.index = (self.index + 1) % len(self.modes)
        self.restore()

    def restore(self):
        value, flipped = self.settings[self.index]
        self.slider.blockSignals(True)
        self.slider.setValue(value)
        self.slider.blockSignals(False)
        self.flip.setChecked(flipped)
        self.setText("Section · " + self.modes[self.index])
        self.slider.setEnabled(bool(self.index))
        self.flip.setEnabled(bool(self.index))
        self.update_plane()

    def update_plane(self):
        self.planes.RemoveAllItems()
        if self.index:
            axis = 3 - self.index
            low, high = self.bounds[2*axis:2*axis+2]
            origin = [0.] * 3
            origin[axis] = low + (high - low) * self.slider.value() / self.slider.maximum()
            normal = [0.] * 3
            normal[axis] = 1. if self.flip.isChecked() else -1.
            self.plane.SetOrigin(origin)
            self.plane.SetNormal(normal)
            self.planes.AddItem(self.plane)
            self.position.setText(f"{self.modes[self.index]}    ·    {'XYZ'[axis]} = {origin[axis]:.6g}")
        else:
            self.position.setText("Left-click the switch to select a plane")
        self.changed.emit()


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CADView")
        self.setWindowIcon(QIcon(str(Path(__file__).with_name("cadview.svg"))))
        self.resize(1240, 800)
        self.setMinimumSize(640, 420)
        self.setAcceptDrops(True)
        self.items = {}
        self.worker = Loader(self)
        self.worker.ready.connect(self.display)
        self.worker.failed.connect(lambda msg: QMessageBox.warning(self, "CADView", msg))
        self.worker.finished.connect(self.finished)
        split = QSplitter()
        self.setCentralWidget(split)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        self.open = button("Open…", "Ctrl+O", self.choose)
        layout.addWidget(self.open)
        self.tree = PartsTree()
        self.tree.menuRequested.connect(self.show_menu)
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.visibilityChanged.connect(self.refresh)
        self.tree.itemSelectionChanged.connect(self.refresh)
        layout.addWidget(self.tree)
        self.sections = Sections()
        self.part_bounds = {}
        self.caps = {}
        self.owners = {}
        split.addWidget(panel)
        stage = QWidget()
        split.addWidget(stage)
        split.setSizes([255,985])
        split.setCollapsible(1, False)
        split.setStretchFactor(1, 1)
        self.canvas = Canvas(stage)
        self.sections.changed.connect(self.update_caps)
        self.canvas.menuRequested.connect(lambda actor, pos: self.show_menu(self.items.get(self.owners.get(actor, actor)), pos))
        r = self.renderer = self.canvas.renderer = vtkRenderer()
        r.SetBackground(.085, .085, .085)
        r.SetBackground2(.235, .235, .235)
        r.GradientBackgroundOn()
        self.lights = vtkLightKit()
        self.lights.AddLightsToRenderer(r)
        self.canvas.GetRenderWindow().AddRenderer(r)
        self.canvas.SetInteractorStyle(vtkInteractorStyleTrackballCamera())
        self.canvas.picked.connect(self.select)
        cam = self.cam = r.GetActiveCamera()
        cam.ParallelProjectionOn()
        self.cube = Cube(cam, stage)
        self.cube.lock.toggled.connect(lambda locked: setattr(self.canvas, "rotation_locked", locked))
        self.cube.chosen.connect(self.orient)
        cam.AddObserver("ModifiedEvent", lambda *_: self.cube.update())
        self.proj = button("Ortho", "Switch between orthographic and perspective views", self.toggle)
        fit = button("Fit", "Fit visible parts to the view (F)", self.fit)
        self.mode = button("Solid", "Switch to wireframe highlighting", self.toggle_highlight)
        self.mode.setCheckable(True)
        self.mode.setFixedWidth(110)
        controls = QVBoxLayout(stage)
        controls.setContentsMargins(14, 12, 14, 14)
        controls.addWidget(self.cube, 0, Qt.AlignRight)
        top = QHBoxLayout()
        top.addStretch()
        top.addWidget(fit)
        top.addWidget(self.proj)
        controls.addLayout(top)
        controls.addStretch()
        bottom = QHBoxLayout()
        bottom.addWidget(self.sections)
        bottom.addStretch()
        bottom.addWidget(self.mode)
        controls.addLayout(bottom)
        stage.installEventFilter(self)
        self.stage = stage
        QShortcut("Ctrl+O", self, activated=self.choose)
        QShortcut("F", self, activated=self.fit)
        QShortcut("Esc", self, activated=self.tree.clearSelection)
        self.orient([1,-1,1])

    def eventFilter(self, obj, e):
        if obj is getattr(self, "stage", None) and e.type() == e.Type.Resize:
            self.canvas.setGeometry(obj.rect())
        return super().eventFilter(obj, e)

    def orient(self, direction):
        cam = self.cam
        d = direction / np.linalg.norm(direction)
        cam.SetPosition(np.array(cam.GetFocalPoint()) + d*cam.GetDistance())
        cam.SetViewUp((0,1,0) if abs(d[2]) == 1 else (0,0,1))
        cam.OrthogonalizeViewUp()
        self.renderer.ResetCameraClippingRange()
        self.canvas.update()

    def toggle(self):
        cam = self.cam
        factor = np.tan(np.radians(cam.GetViewAngle()/2))
        if cam.GetParallelProjection():
            cam.SetPosition(np.array(cam.GetFocalPoint()) - np.array(cam.GetDirectionOfProjection()) * cam.GetParallelScale()/factor)
            cam.ParallelProjectionOff()
            self.proj.setText("Perspective")
        else:
            cam.SetParallelScale(cam.GetDistance()*factor)
            cam.ParallelProjectionOn()
            self.proj.setText("Ortho")
        self.renderer.ResetCameraClippingRange()
        self.canvas.update()

    def fit(self):
        self.renderer.ResetCamera()
        self.cam.Dolly(.86)
        self.cam.SetParallelScale(self.cam.GetParallelScale()/.86)
        self.renderer.ResetCameraClippingRange()
        self.canvas.update()

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open CAD file", "", "CAD files (*.step *.stp *.stl)",
            options=QFileDialog.DontUseNativeDialog,
        )
        if path:
            self.read(Path(path))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and not self.worker.isRunning():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.read(Path(e.mimeData().urls()[0].toLocalFile()))

    def read(self, path):
        if self.worker.isRunning():
            return
        if path.suffix.lower() not in (".step",".stp",".stl") or not path.is_file():
            QMessageBox.warning(self, "CADView", "Select an existing STEP, STP, or STL file.")
            return
        self.open.setText("Loading…")
        self.open.setEnabled(False)
        self.worker.path = path
        self.worker.start()

    def finished(self):
        self.open.setEnabled(True)
        self.open.setText("Open…")

    def display(self, parts):
        self.tree.blockSignals(True)
        self.tree.clear()
        self.renderer.RemoveAllViewProps()
        self.items.clear()
        self.part_bounds.clear()
        self.caps.clear()
        self.owners.clear()

        def add(parent, part):
            item = QTreeWidgetItem(parent, [part.name])
            item.setToolTip(0, part.name)
            self.tree.mark(item, 0)
            if part.children:
                for child in part.children:
                    add(item, child)
            else:
                mapper = vtkPolyDataMapper()
                mapper.SetInputData(part.mesh)
                mapper.SetClippingPlanes(self.sections.planes)
                mapper.SetScalarModeToUseCellData()
                mapper.SetColorModeToDirectScalars()
                actor = vtkActor()
                actor.SetMapper(mapper)
                actor.GetProperty().SetSpecular(.22)
                actor.GetProperty().SetSpecularPower(24)
                self.renderer.AddActor(actor)
                self.items[actor] = item
                self.part_bounds[actor] = part.mesh.GetBounds()

        for part in parts:
            add(self.tree, part)
        self.tree.expandToDepth(0)
        self.tree.blockSignals(False)
        self.sections.set_bounds(self.renderer.ComputeVisiblePropBounds())
        self.setWindowTitle(f"{self.worker.path.name} — CADView")
        self.refresh()
        self.fit()

    def update_caps(self):
        axis = 3 - self.sections.index
        active = set()
        if self.sections.index:
            coordinate = self.sections.plane.GetOrigin()[axis]
            for actor, bounds in self.part_bounds.items():
                if not bounds[2*axis] <= coordinate <= bounds[2*axis+1] or not actor.GetVisibility():
                    continue
                if actor not in self.caps:
                    cap = section_cap(actor.GetMapper().GetInput(), self.sections.plane)
                    self.renderer.AddActor(cap)
                    self.caps[actor] = cap
                    self.owners[cap] = actor
                active.add(actor)
                cap = self.caps[actor]
                cap.VisibilityOn()
                cap.GetProperty().SetOpacity(actor.GetProperty().GetOpacity())
        for actor, cap in self.caps.items():
            if actor not in active:
                cap.VisibilityOff()
        self.canvas.update()

    def show_menu(self, item, pos):
        if not self.items or self.worker.isRunning():
            return
        menu = QMenu(self)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        change = self.tree.set_visibility
        if item is not None:
            node = item
            while node is not None and not node.isSelected():
                node = node.parent()
            if node is None:
                self.tree.setCurrentItem(item, 0, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
            targets = self.tree.selectedItems()
            menu.addAction("Hide", lambda: change(targets, 2))
            ghost = all(target.data(1, Qt.UserRole) == 1 for target in targets)
            menu.addAction("Disable ghost mode" if ghost else "Ghost mode",
                           lambda: change(targets, 0 if ghost else 1))
            menu.addAction("Isolate", lambda: change(targets, 0, isolate=True))
            menu.addSeparator()
        menu.addAction("Show all parts", lambda: change(None, 0))
        menu.popup(pos)

    def select(self, actor, toggle=False):
        item = self.items.get(self.owners.get(actor, actor))
        if item is None:
            if not toggle:
                self.tree.clearSelection()
            return
        command = QItemSelectionModel.Toggle if toggle else QItemSelectionModel.ClearAndSelect
        self.tree.setCurrentItem(item, 0, command | QItemSelectionModel.Rows)
        self.tree.scrollToItem(item)

    def toggle_highlight(self, wireframe):
        self.mode.setText("Wireframe" if wireframe else "Solid")
        self.mode.setToolTip("Switch to solid highlighting" if wireframe else "Switch to wireframe highlighting")
        self.refresh()

    def refresh(self):
        for actor, item in self.items.items():
            state = item.data(1, Qt.UserRole)
            actor.SetVisibility(state != 2)
            actor.GetProperty().SetOpacity(.25 if state == 1 else 1.)
            node = item
            while node is not None and not node.isSelected():
                node = node.parent()
            selected = node is not None
            mapper = actor.GetMapper()
            mapper.SetScalarVisibility(not selected and mapper.GetInput().GetCellData().GetScalars() is not None)
            prop = actor.GetProperty()
            prop.SetColor((1., 1., 1.) if selected else (.76, .76, .76))
            prop.SetAmbient(.38 if selected else 0.)
            if selected and self.mode.isChecked():
                prop.SetRepresentationToWireframe()
            else:
                prop.SetRepresentationToSurface()
        self.renderer.ResetCameraClippingRange()
        self.update_caps()

    def closeEvent(self, event):
        self.worker.wait()
        self.canvas.Finalize()
        super().closeEvent(event)


STYLE = """
QWidget { background: #222222; color: #ededed; font: 10pt 'Segoe UI'; }
QTreeWidget { border: none; outline: none; }
QTreeWidget::item { height: 29px; }
QTreeWidget::item:selected { background: #565656; color: #ffffff; }
QMenu { border: 1px solid #555555; padding: 4px; }
QMenu::item { padding: 7px 18px; }
QMenu::item:selected { background: #565656; color: #ffffff; }
QMenu::separator { height: 1px; background: #555555; margin: 4px; }
QSlider::groove:horizontal { height: 4px; background: #555555; }
QSlider::handle:horizontal { width: 14px; margin: -5px 0; border-radius: 7px; background: #eeeeee; }
QSlider::handle:horizontal:disabled { background: #686868; }
QPushButton:disabled { color: #969696; }
QPushButton { background: #363636; border: 1px solid #555555;
              border-radius: 2px; padding: 6px 12px; }
QPushButton:hover { background: #484848; }
QPushButton:checked { background: #eeeeee; color: #171717; }
QSplitter::handle { background: #414141; }
"""

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    window.canvas.Initialize()
    if len(sys.argv) == 3 and sys.argv[2] == "--smoke":
        def smoke():
            try:
                window.worker.path = Path(sys.argv[1])
                window.display(load(window.worker.path))
                window.canvas.GetRenderWindow().Render()
                window.select(next(iter(window.items)))
                window.mode.click()
                window.toggle()
                window.toggle()
                window.close()
                app.exit(0)
            except Exception:
                app.exit(1)
        QTimer.singleShot(200, smoke)
    elif len(sys.argv) > 1:
        window.read(Path(sys.argv[1]))
    sys.exit(app.exec())









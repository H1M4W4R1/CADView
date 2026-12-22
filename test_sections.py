import math
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtWidgets import QApplication
from vtkmodules.vtkCommonDataModel import vtkPlane
from vtkmodules.vtkFiltersCore import vtkMassProperties
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from main import Sections, section_cap
from models import load


def sleeve(path):
    outer = BRepPrimAPI_MakeCylinder(10., 14.).Shape()
    inner = BRepPrimAPI_MakeCylinder(6., 14.).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(BRepAlgoAPI_Cut(outer, inner).Shape(), STEPControl_AsIs)
    writer.Write(str(path))


class SectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_modes(self):
        panel = Sections()
        panel.set_bounds((-3, 5, 10, 14, -21, -1))
        for axis in (2, 1, 0):
            panel.click()
            self.assertEqual(panel.planes.GetNumberOfItems(), 1)
            self.assertEqual(panel.plane.GetOrigin()[axis], (1, 12, -11)[axis])
            panel.slider.setValue(250)
            self.assertEqual(panel.plane.GetOrigin()[axis], (-1, 11, -16)[axis])
            self.assertEqual(panel.plane.GetNormal()[axis], -1)
            panel.flip.click()
            self.assertEqual(panel.plane.GetNormal()[axis], 1)
        panel.click()
        self.assertEqual(panel.planes.GetNumberOfItems(), 0)
        panel.click()
        self.assertEqual(panel.slider.value(), 250)
        self.assertTrue(panel.flip.isChecked())
        panel.set_bounds((0, 1, 0, 2, 0, 3))
        self.assertEqual(panel.index, 0)
        self.assertFalse(panel.flip.isChecked())
        self.assertEqual(panel.slider.value(), 500)

    def test_hollow_section(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"sleeve.step"
            sleeve(path)
            part, = load(path)
        plane = vtkPlane()
        plane.SetOrigin(0, 0, 7)
        cap = section_cap(part.mesh, plane)
        area = vtkMassProperties()
        area.SetInputConnection(cap.GetMapper().GetInputConnection(0, 0))
        for direction in (-1, 1):
            plane.SetNormal(0, 0, direction)
            self.assertAlmostEqual(area.GetSurfaceArea(), math.pi * (100-36), delta=1)
        plane.SetNormal(1, 0, 0)
        self.assertAlmostEqual(area.GetSurfaceArea(), 2 * 4 * 14, delta=1)

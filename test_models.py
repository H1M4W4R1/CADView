import unittest
from unittest.mock import patch
import models
from pathlib import Path
from tempfile import TemporaryDirectory
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.gp import gp_Trsf, gp_Vec
from OCP.TopLoc import TopLoc_Location
from models import load


class ModelTests(unittest.TestCase):
    def test_instances(self):
        doc = TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
        tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
        root = tool.NewShape()
        from OCP.Quantity import Quantity_Color, Quantity_TOC_sRGB
        from OCP.XCAFDoc import XCAFDoc_ColorSurf, XCAFDoc_ColorGen
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_FACE
        box = BRepPrimAPI_MakeBox(1.,2.,3.).Shape()
        part = tool.AddShape(box, False)
        colors = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
        colors.SetColor(part, Quantity_Color(0., .5, 1., Quantity_TOC_sRGB), XCAFDoc_ColorGen)
        face = tool.AddSubShape(part, TopExp_Explorer(box, TopAbs_FACE).Current())
        colors.SetColor(face, Quantity_Color(1., 0., 0., Quantity_TOC_sRGB), XCAFDoc_ColorSurf)
        for x in (0., 5.):
            tr = gp_Trsf()
            tr.SetTranslation(gp_Vec(x, 0., 0.))
            tool.AddComponent(root, part, TopLoc_Location(tr))
        tool.UpdateAssemblies()
        writer = STEPCAFControl_Writer()
        writer.Transfer(doc)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"assembly.step"
            writer.Write(str(path))
            with patch.object(models, "tessellate", wraps=models.tessellate) as build_mesh:
                group, = load(path)
                self.assertEqual(build_mesh.call_count, 1)
            a, b = group.children
            self.assertEqual(a.mesh.GetNumberOfPolys(), 12)
            self.assertAlmostEqual(b.mesh.GetBounds()[0], 5.)
            for instance in (a, b):
                rgb = instance.mesh.GetCellData().GetScalars()
                values = [rgb.GetTuple3(i) for i in range(12)]
                self.assertEqual(values.count((255, 0, 0)), 2)
                self.assertEqual(sum(r == 0 and abs(g-127.5) <= .5 and b == 255
                                     for r, g, b in values), 10)

    def test_stl(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"triangle.stl"
            path.write_text("""solid triangle
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 1 0 0
vertex 0 1 0
endloop
endfacet
endsolid triangle
""")
            part, = load(path)
            self.assertEqual(part.mesh.GetNumberOfPolys(), 1)


if __name__ == "__main__":
    unittest.main()


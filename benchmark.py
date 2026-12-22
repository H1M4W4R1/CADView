"""Run with python benchmark.py. Measures CPU work without drawing frames."""
from pathlib import Path
from statistics import median
from time import perf_counter
from main import QApplication, Window, load


def fixtures(folder):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.gp import gp_Trsf, gp_Vec
    from OCP.TopLoc import TopLoc_Location
    from vtkmodules.vtkFiltersSources import vtkSphereSource
    from vtkmodules.vtkIOGeometry import vtkSTLWriter

    folder.mkdir(exist_ok=True, parents=True)
    step, stl = folder/"array.step", folder/"sphere.stl"
    if not step.exists():
        doc = TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
        tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
        root = tool.NewShape()
        part = tool.AddShape(BRepPrimAPI_MakeSphere(1.).Shape(), False)
        for i in range(80):
            tr = gp_Trsf()
            tr.SetTranslation(gp_Vec(3*(i%8), 0., 3*(i//8)))
            tool.AddComponent(root, part, TopLoc_Location(tr))
        tool.UpdateAssemblies()
        writer = STEPCAFControl_Writer()
        writer.Transfer(doc)
        writer.Write(str(step))
    if not stl.exists():
        sphere = vtkSphereSource()
        sphere.SetThetaResolution(300)
        sphere.SetPhiResolution(302)
        writer = vtkSTLWriter()
        writer.SetInputConnection(sphere.GetOutputPort())
        writer.SetFileTypeToBinary()
        writer.SetFileName(str(stl))
        writer.Write()
    return step, stl


if __name__ == "__main__":
    app = QApplication([])
    w = Window()
    for path in fixtures(Path("build/benchmark")):
        w.worker.path = path
        loads = []
        for i in range(4):
            start = perf_counter()
            parts = load(path)
            loads.append(1000*(perf_counter()-start))
        w.display(parts)
        w.sections.click()
        cuts = []
        for i in range(41):
            start = perf_counter()
            w.sections.slider.setValue(100+i*19)
            for cap in w.caps.values():
                if cap.GetVisibility():
                    cap.GetMapper().Update()
            cuts.append(1000*(perf_counter()-start))
        print(path.name, sum(a.GetMapper().GetInput().GetNumberOfCells() for a in w.items),
              "triangles; load ms", round(median(loads[1:]),2),
              "cut mean ms", round(sum(cuts[1:])/40,3), "max", round(max(cuts[1:]),3))
    w.close()

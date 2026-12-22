from array import array
from dataclasses import dataclass, field
import numpy as np
from vtkmodules.vtkCommonCore import vtkPoints, vtkSMPTools
from vtkmodules.vtkCommonTransforms import vtkTransform
from vtkmodules.vtkFiltersGeneral import vtkTransformPolyDataFilter
from vtkmodules.util.numpy_support import numpy_to_vtk
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkIOGeometry import vtkSTLReader
from vtkmodules.vtkFiltersCore import vtkPolyDataNormals

# The Windows wheel defaults to sequential filters. Limit worker overhead on small parts.
if vtkSMPTools.GetBackend() == "Sequential" and vtkSMPTools.SetBackend("STDThread"):
    vtkSMPTools.Initialize(4)


class ModelError(ValueError):
    pass


@dataclass
class Part:
    name: str
    mesh: vtkPolyData | None = None
    children: list = field(default_factory=list)


def smooth(data):
    normals = vtkPolyDataNormals()
    normals.SetInputData(data)
    normals.SetFeatureAngle(40)
    normals.Update()
    return normals.GetOutput()


def load(path):
    if path.suffix.lower() == ".stl":
        reader = vtkSTLReader()
        reader.SetFileName(str(path))
        reader.Update()
        if not reader.GetOutput().GetNumberOfPolys():
            raise ModelError("The STL file contains no readable triangles.")
        return [Part(path.name, smooth(reader.GetOutput()))]
    return read_step(path)


def surface_color(styles, shape, fallback):
    from OCP.Quantity import Quantity_TOC_sRGB
    if styles.Contains(shape):
        style = styles.FindFromKey(shape)
        if style.IsSetColorSurf():
            rgb = style.GetColorSurf().Values(Quantity_TOC_sRGB)
            return tuple(round(255 * min(1, max(0, c))) for c in rgb)
    return fallback


def colored_faces(shape, styles, inherited):
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopoDS import TopoDS, TopoDS_Iterator

    color = surface_color(styles, shape, inherited)
    if shape.ShapeType() == TopAbs_FACE:
        yield TopoDS.Face(shape), color
    elif shape.ShapeType().value < TopAbs_FACE.value:
        children = TopoDS_Iterator(shape)
        while children.More():
            yield from colored_faces(children.Value(), styles, color)
            children.Next()


def set_colors(data, palette, counts):
    rgb = np.repeat(np.asarray(palette, dtype=np.uint8), counts, axis=0)
    colors = numpy_to_vtk(rgb, deep=True)
    colors.SetName("STEP RGB")
    data.GetCellData().SetScalars(colors)


def tessellate(shape, faces, palette):
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.TopLoc import TopLoc_Location

    BRepMesh_IncrementalMesh(shape, 0.001, True, 0.25, True)
    nodes, triangles, counts = array("d"), array("q"), []
    for face in faces:
        loc = TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, loc)
        counts.append(mesh.NbTriangles() if mesh else 0)
        if not mesh:
            continue
        base = len(nodes) // 3 - 1
        if loc.IsIdentity():
            for i in range(1, mesh.NbNodes()+1):
                nodes.extend(mesh.Node(i).Coord())
        else:
            transform = loc.Transformation()
            for i in range(1, mesh.NbNodes()+1):
                nodes.extend(mesh.Node(i).Transformed(transform).Coord())
        reverse = face.Orientation() == TopAbs_REVERSED
        for i in range(1, mesh.NbTriangles()+1):
            a, b, c = mesh.Triangle(i).Get()
            if reverse:
                b, c = c, b
            triangles.extend((base+a, base+b, base+c))
    if not triangles:
        return None, counts
    points, cells = vtkPoints(), vtkCellArray()
    points.SetData(numpy_to_vtk(np.asarray(nodes).reshape(-1, 3), deep=True))
    cells.SetData(3, numpy_to_vtk(np.asarray(triangles), deep=True))
    data = vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(cells)
    set_colors(data, palette, counts)
    return smooth(data), counts


def instance_mesh(template, location):
    # Transform points and normals in VTK. Connectivity is shared between instances.
    tr = location.Transformation()
    transform = vtkTransform()
    transform.SetMatrix([tr.Value(i, j) for i in range(1, 4) for j in range(1, 5)]
                        + [0., 0., 0., 1.])
    placed = vtkTransformPolyDataFilter()
    placed.SetTransform(transform)
    placed.SetInputData(template)
    placed.Update()
    return placed.GetOutput()


def read_step(path):
    from OCP.collections import Sequence_TDF_Label, IndexedDataMap_TopoDS_Shape_XCAFPrs_Style_TopTools_ShapeMapHasher as StyleMap
    from OCP.XCAFPrs import XCAFPrs
    from OCP.TDF import TDF_Label, TDF_Tool
    from OCP.TCollection import TCollection_AsciiString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.TopLoc import TopLoc_Location
    from OCP.IFSelect import IFSelect_RetDone

    doc = TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
    reader = STEPCAFControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.Transfer(doc):
        raise ModelError("Could not read the STEP file.")
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    roots = Sequence_TDF_Label()
    tool.GetFreeShapes(roots)
    styles = StyleMap()
    templates = {}

    def mesh_for(target, shape, here, inherited):
        entry = TCollection_AsciiString()
        TDF_Tool.Entry_s(target, entry)
        key = entry.ToCString()
        colored = list(colored_faces(shape, styles, inherited))
        palette = [color for _, color in colored]
        if key not in templates:
            data, counts = tessellate(shape, [face for face, _ in colored], palette)
            templates[key] = data, counts, palette, here
            return data
        original, counts, original_palette, first = templates[key]
        if original is None:
            return None
        data = instance_mesh(original, here.Multiplied(first.Inverted()))
        if palette != original_palette:
            set_colors(data, palette, counts)
        return data

    def title(label):
        attr = TDataStd_Name()
        if label.FindAttribute(TDataStd_Name.GetID_s(), attr):
            name = attr.Get().ToExtString().strip()
            if not name.startswith("=>"):
                return name

    def visit(labels, location, inherited=(194, 194, 194)):
        parts = []
        for i in range(1, labels.Length()+1):
            label = labels.Value(i)
            if labels is roots:
                styles.Clear()
                XCAFPrs.CollectStyleSettings_s(label, TopLoc_Location(), styles)
            target = TDF_Label()
            here = location
            if tool.GetReferredShape_s(label, target):
                here = location.Multiplied(tool.GetLocation_s(label))
            else:
                target = label
            name = title(target) or title(label) or f"Part {i}"
            children = Sequence_TDF_Label()
            shape = tool.GetShape_s(target).Moved(here)
            if tool.GetComponents_s(target, children):
                group = visit(children, here, surface_color(styles, shape, inherited))
                if group:
                    parts.append(Part(name, children=group))
            else:
                mesh = mesh_for(target, shape, here, inherited)
                if mesh:
                    parts.append(Part(name, mesh))
        return parts

    result = visit(roots, TopLoc_Location())
    if not result:
        raise ModelError("The model contains no surfaces to display.")
    return result





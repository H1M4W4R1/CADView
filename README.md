# CADView

CADView is a STEP, STP, and STL viewer for Windows x64. Launch `dist\CADView.exe`, then drag a file into the window or press Ctrl+O. You can also pass a file path as the first command-line argument.

![CADView in English showing a wireframe model with an XY cross section](docs/cadview-en.png)

| Control | Action |
| --- | --- |
| Right-click a part in the tree or 3D view | Hide, ghost, or isolate the selected parts, or show all parts |
| Right-click the background | Show all parts at full opacity |
| Drag with the right mouse button | Zoom |
| Left-click | Select a single part in the model or tree |
| Ctrl + left-click | Add a part to the selection or deselect it in either view |
| Drag with the left mouse button | Rotate |
| Drag with the middle mouse button | Pan |
| Scroll wheel | Zoom |
| F | Fit all visible parts in the view |
| Esc | Clear the selection |

Right-click a selected part to open the context menu for the entire selection. Right-clicking an unselected part selects that part alone. Isolating the selection keeps only the selected parts visible. Choose **Show all parts** to restore the full model.

To change visibility, click the icon to the right of a part or group, or press Space on the selected row. The icon cycles through ● visible, ◐ ghost (25% opacity), and ○ hidden. The ◒ icon indicates a group with mixed visibility. Click it to show all parts in the group.

The button in the lower-right corner shows the current selection highlight mode. Click it to switch between solid and wireframe highlighting.

Click a face, edge, or corner of the view cube to set the camera direction. The button below the cube shows the active projection. The padlock in the upper-right corner disables free rotation with the mouse. You can still use the view cube, zoom, pan, and select parts.

## Cross sections

Left-click the switch in the lower-left corner of the 3D view to cycle through Off → XY → XZ → YZ → Off. Right-click the switch to access the plane position slider and the button that flips which side of the plane is visible. Each plane retains its settings until you load another model.

Light gray fill indicates material at the cutting plane. Holes remain empty. For open or damaged meshes, the contour may not accurately represent the material boundary. Sectioning leaves the source file unchanged.

## Running from source and building

You need PowerShell, Python 3.12 x64, and a graphics driver with OpenGL support.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m unittest discover
.\.venv\Scripts\python.exe build.py
```

PyInstaller creates a single executable, `dist\CADView.exe`, with an icon generated from `cadview.svg`. At startup, the executable extracts its libraries to a temporary directory.

## Performance benchmarks

Run `.\.venv\Scripts\python.exe benchmark.py` from the project directory. The script creates two files in `build/benchmark`, a STEP assembly with 80 instances of a sphere and a binary STL with 180,000 triangles.

Load time covers the interval from opening the file to producing the meshes. The script reports the median of three runs after a warm-up. After the initial cut, the benchmark measures the time to update the XY plane and compute the section fill at 40 positions. The measurements exclude frame rendering and executable startup.

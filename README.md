# Roof slope

Roof slope is an experimental PythonPart for ALLPLAN 2027 that designs a flat roof's planar slope toward rectangular drains. It creates a 3D sloped body and slope markers from a roof outline, obstacles, drain positions and elevations. Drain dimensions and elevations can be adjusted individually; all drains share one rotation angle.

## Installation

Download `RoofSlope.allep` from the repository's releases and drag it into ALLPLAN. The package installs into the office standard data folder (**STD**). It requires NumPy and Shapely 2.1 or later; the installer installs them according to [`requirements.in`](requirements.in).

Find the PythonPart in the library under `allplan-cz\roofslope`. Its palette and messages are currently in Czech.

## Usage

1. Open the PythonPart and draw the roof outline, or choose **Převzít desku** (import slab) and select a slab. The slab's outline and openings become the roof outline and obstacles.
2. For a manually defined roof, use **Přidat překážku** (add obstacle) to draw any obstacles. Use **Nový obrys** (new outline) to replace the outline.
3. Set the slope percentage, drain dimensions, rotation and Z elevation in the palette. Choose **Vložit vpust** (insert drain), click each drain position and press Esc to finish placing drains. Drains must not overlap and must lie inside the roof area, outside obstacles.
4. Adjust individual drains using **Aktivní prvek** (active element) and the selected-drain fields. Set **Min. tloušťka u vpusti** (minimum thickness at drain) for the bottom of the sloped body.
5. With **Automaticky počítat spády** (automatically calculate slopes) enabled, the slope is calculated automatically. Otherwise, click **Vypočítat spády** (calculate slopes). Review the 3D geometry and slope markers.
6. Optionally, set a reference surface name and click **Vytvořit podklad pro model rovin** (create a basis for the plane model). Finish the PythonPart with Esc.

## Limitations

- Imported slabs must have a single horizontal bottom face with a supported closed outline and openings. Use **Zrušit vazbu na desku** (unlink slab) to edit the outline and obstacles manually.
- A linked slab is refreshed when the PythonPart is reopened for editing, not continuously.
- Creating a replacement reference surface deletes the previous one and creates a new element with a new UUID. Direct links to the old surface are not transferred.

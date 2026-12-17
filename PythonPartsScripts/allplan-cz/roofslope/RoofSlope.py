""" Script object for the roof slope (slope to square drains)
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import traceback
from typing import TYPE_CHECKING, Any

import NemAll_Python_AllplanSettings as AllplanSettings
import NemAll_Python_BaseElements as AllplanBaseEle
import NemAll_Python_BasisElements as AllplanBasisEle
import NemAll_Python_Geometry as AllplanGeo
import NemAll_Python_IFW_ElementAdapter as AllplanEleAdapter
import NemAll_Python_IFW_Input as AllplanIFW
import NemAll_Python_Utility as AllplanUtil

from BaseScriptObject import BaseScriptObject, BaseScriptObjectData, ExecPaletteUpdateState
from CreateElementResult import CreateElementResult
from HandleDirection import HandleDirection
from HandleParameterData import HandleParameterData
from HandleParameterType import HandleParameterType
from HandleProperties import HandleProperties
from PythonPartUtil import PythonPartUtil
from ParameterUtils.TextPropertiesParameterUtil import TextPropertiesParameterUtil
from ScriptObjectInteractors.OnCancelFunctionResult import OnCancelFunctionResult
from ScriptObjectInteractors.PointInteractor import PointInteractor, PointInteractorResult
from ScriptObjectInteractors.PolygonInteractor import PolygonInteractor, PolygonInteractorResult
from ScriptObjectInteractors.SingleElementSelectInteractor import SingleElementSelectInteractor, SingleElementSelectResult
from ScriptObjectInteractors.StartFunctionResult import StartFunctionResult
from TypeCollections.HandleList import HandleList
from TypeCollections.ModelEleList import ModelEleList

try:
    from shapely.affinity import rotate
    from shapely.geometry import LineString, Point, Polygon
    from shapely.geometry.polygon import orient
    from shapely.ops import polygonize_full, unary_union
    ORIGIN = Point(0, 0)
    from .RoofSlopeSolver import RoofSlopeSolver
    SOLVER_ERROR = ""
except Exception as err:                                            # pylint: disable=broad-except
    SOLVER_ERROR = str(err)

if TYPE_CHECKING:
    from BuildingElement import BuildingElement

print('Load RoofSlope.py')

TYPE_UUID = "4ea31e22-89f2-4c17-a7c2-3942020a8701"

EVENT_ADD_DRAIN    = 1001
EVENT_ADD_OBSTACLE = 1002
EVENT_DEL_OBSTACLE = 1003
EVENT_NEW_OUTLINE  = 1004
EVENT_PUBLISH_PLANE = 1005
EVENT_CALCULATE = 1006
EVENT_IMPORT_SLAB = 1007
EVENT_UNLINK_SLAB = 1008

MIN_MARK_AREA = 1.0e5

NO_OBSTACLE = "-"

Faces = list[list[tuple[float, float, float]]]
_cache: dict[str, tuple[Faces, str]] = {}


def _log(text: str):
    """ debug log next to the script """

    with open(os.path.join(os.path.dirname(__file__), "RoofSlope.log"), "a", encoding="utf-8") as file:
        file.write(text + "\n")


def check_allplan_version(_build_ele: BuildingElement,
                          _version  : float) -> bool:
    """ Check the current Allplan version """

    return True


def create_script_object(build_ele         : BuildingElement,
                         script_object_data: BaseScriptObjectData) -> BaseScriptObject:
    """ Creation of the script object """

    return RoofSlope(build_ele, script_object_data)


class RoofSlope(BaseScriptObject):
    """ Roof slope script object. The whole state is stored as JSON in the parameter DataJson.
    """

    def __init__(self,
                 build_ele         : BuildingElement,
                 script_object_data: BaseScriptObjectData):
        super().__init__(script_object_data)

        self.build_ele  = build_ele
        self.coord_in   = script_object_data.coord_input
        self.ctrl_util  = script_object_data.control_props_util
        self.step       = ""
        self.outline_in = PolygonInteractorResult()
        self.point_in   = PointInteractorResult()
        self.slab_in    = SingleElementSelectResult()

        self.com_prop   = AllplanBaseEleCommon()
        self.sel_prop   = AllplanBaseEleCommon(color=2)
        self.drain_prop = AllplanBaseEleCommon(color=3)
        self.fill_prop  = AllplanBaseEleCommon(color=8)

        self._update_combo()
        self.build_ele.SlabLinked.value = "slab_ref" in self._load()
        self.ctrl_util.set_visible_condition("TextAngle", "False")
        self._refresh_props()

        self._plane_prompt_baseline: str | None = None
        self._plane_input_baseline = None
        self._last_result: CreateElementResult | None = None
        self._handle_changed = False
        self._session_plane_uuid = ""
        self._owner_binding_verified = False
        self._slab_sync_attempted = False
        if self.modification_ele_list.is_modification_element():
            self._plane_input_baseline = self._geometry_inputs(self._load())
            owner = self.modification_ele_list.get_base_element_adapter(self.document)
            if not owner.IsNull() and owner.IsValid():
                self._owner_binding_verified = str(owner.GetModelElementUUID()) == str(self.build_ele.PlaneOwnerUuid.value or "")

    def _text(self, text_id: int, fallback: str) -> str:
        """Get a PythonPart string for the active ALLPLAN language."""
        try:
            local_table, _ = self.build_ele.get_string_tables()
            return local_table.get_string(text_id, fallback)
        except Exception:
            return fallback

    def _outline_text(self) -> str:
        return self._text(2002, "Obrys")

    def _obstacle_text(self, index: int) -> str:
        return f"{self._text(2003, 'Překážka')} {index}"

    def _drain_text(self, index: int) -> str:
        return f"{self._text(2004, 'Vpust')} {index}"


    def _refresh_props(self):
        """ line properties of the preview elements from the "Vzhled náhledu" page """

        be = self.build_ele

        for prop, name in ((self.com_prop, "Outline"), (self.sel_prop, "Selected"), (self.drain_prop, "Drain")):
            prop.Pen    = getattr(be, name + "Pen").value
            prop.Stroke = getattr(be, name + "Stroke").value
            prop.Color  = getattr(be, name + "Color").value

        self.obst_prop = AllplanBaseEleCommon()

        self.obst_prop.Pen    = be.ObstaclePen.value
        self.obst_prop.Stroke = be.ObstacleStroke.value
        self.obst_prop.Color  = be.ObstacleColor.value

    #---------- state -------------------------------------------------------

    def _load(self) -> dict:
        raw = self.build_ele.DataJson.value

        try:
            data = dict(raw) if isinstance(raw, dict) else json.loads(raw)
        except (ValueError, TypeError) as err:
            _log(f"load failed: {err!r} raw={str(raw)[:200]!r}")
            data = {}

        data.setdefault("outline", [])
        data.setdefault("drains", [])
        data.setdefault("obstacles", [])
        data.setdefault("marks", [])

        return data


    def _save(self, data: dict):
        self.build_ele.SlabLinked.value = "slab_ref" in data
        self.build_ele.DataJson.value = json.dumps(data)

        self._update_combo()


    def _update_combo(self):
        data  = self._load()
        names = [NO_OBSTACLE, self._outline_text()] \
              + [self._obstacle_text(i + 1) for i in range(len(data["obstacles"]))] \
              + [self._drain_text(i + 1) for i in range(len(data["drains"]))]

        self.ctrl_util.set_value_list("ActiveObstacle", "|".join(names))

        if self.build_ele.ActiveObstacle.value not in names:
            self.build_ele.ActiveObstacle.value = NO_OBSTACLE


    def _active_drain(self, data: dict) -> int:
        """ index of the selected drain, -1 if none """

        name = self.build_ele.ActiveObstacle.value

        if name.startswith(f"{self._text(2004, 'Vpust')} "):
            idx = int(name.split()[-1]) - 1

            return idx if idx < len(data["drains"]) else -1

        return -1


    def _drain_params(self, drain: list) -> tuple[float, float, float]:
        """ (width, height, z) of a drain, the global values are the defaults """

        be  = self.build_ele
        ext = list(drain[2:5]) + [None] * 3

        return (ext[0] if ext[0] is not None else be.DrainWidth.value,
                ext[1] if ext[1] is not None else be.DrainHeight.value,
                ext[2] if ext[2] is not None else be.DrainZ.value)


    def _sync_selected_drain(self):
        """ show the values of the selected drain in the palette """

        data = self._load()
        idx  = self._active_drain(data)

        if idx >= 0:
            be = self.build_ele

            be.SelDrainWidth.value, be.SelDrainHeight.value, be.SelDrainZ.value = self._drain_params(data["drains"][idx])


    def _active(self, data: dict) -> int:
        """ index of the selected obstacle, -1 outline, -2 nothing """

        name = self.build_ele.ActiveObstacle.value

        if name == self._outline_text():
            return -1

        if name.startswith(f"{self._text(2003, 'Překážka')} "):
            idx = int(name.split()[-1]) - 1

            return idx if idx < len(data["obstacles"]) else -2

        return -2


    #---------- input -------------------------------------------------------

    def start_input(self):
        if (not self._slab_sync_attempted and self.modification_ele_list.is_modification_element()
                and self.execution_event == AllplanSettings.ExecutionEvent.eProperties):
            self._slab_sync_attempted = True
            self._sync_linked_slab()
        if not self._load()["outline"]:
            self._start_outline()


    def _start_outline(self):
        self.step       = "outline"
        self.outline_in = PolygonInteractorResult()

        self.script_object_interactor = PolygonInteractor(self.outline_in, self.com_prop, False, False)


    def _start_obstacle(self):
        self.step       = "obstacle"
        self.outline_in = PolygonInteractorResult()

        self.script_object_interactor = PolygonInteractor(self.outline_in, self.sel_prop, False, False,
                                                          self._polygon_preview)


    def _placement_matrix(self) -> AllplanGeo.Matrix3D:
        if self.modification_ele_list.is_modification_element():
            return self.build_ele.get_insert_matrix()

        return AllplanGeo.Matrix3D()


    @staticmethod
    def _inverse_placement(matrix: AllplanGeo.Matrix3D) -> AllplanGeo.Matrix3D:
        inverse = AllplanGeo.Matrix3D(matrix)
        inverse.Reverse()
        return inverse


    def _context(self, matrix: AllplanGeo.Matrix3D | None = None) -> ModelEleList:
        """ 2D elements of the current state, drawn during the interactor input """

        mdl  = ModelEleList()
        data = self._load()

        self._refresh_props()

        if len(data["outline"]) >= 3:
            self._add_2d(mdl, data, matrix)

        return mdl


    def _polygon_preview(self, polygon: AllplanGeo.Polygon3D) -> ModelEleList:
        mdl = self._context(self._placement_matrix())

        mdl.append_geometry_3d(polygon)

        return mdl


    def _point_preview(self):
        mdl = self._context()
        pt  = self.point_in.input_point
        matrix = self._placement_matrix()

        if pt is not None and self.point_in.is_valid_input_point:
            pt  = AllplanGeo.Transform(pt, self._inverse_placement(matrix))
            ang = math.radians(self.build_ele.DrainAngle.value)
            c   = math.cos(ang)
            s   = math.sin(ang)
            w   = self.build_ele.DrainWidth.value / 2
            h   = self.build_ele.DrainHeight.value / 2
            ln  = 100 / math.sqrt(2)

            def loc(dx: float, dy: float) -> AllplanGeo.Point2D:
                return AllplanGeo.Point2D(pt.X + dx * c - dy * s, pt.Y + dx * s + dy * c)

            ring = [(-w, -h), (w, -h), (w, h), (-w, h)]

            mdl.append_geometry_2d(_polygon2d([[p.X, p.Y] for p in (loc(*q) for q in ring)]),
                                   self.drain_prop)

            for sx, sy in ring:
                ox = 1 if sx > 0 else -1
                oy = 1 if sy > 0 else -1

                mdl.append_geometry_2d(AllplanGeo.Line2D(loc(sx, sy), loc(sx + ox * ln, sy + oy * ln)),
                                       self.drain_prop)

        AllplanBaseEle.DrawElementPreview(self.coord_in.GetInputViewDocument(), matrix,
                                          mdl, True, None)


    def _begin(self):
        if self.script_object_interactor:
            self.script_object_interactor.start_input(self.coord_in)


    def _start_drain(self):
        self.step     = "drain"
        self.point_in = PointInteractorResult()

        self.script_object_interactor = PointInteractor(self.point_in, False, self._text(2005, "Umístěte vpust (ESC = konec)"),
                                                        self._point_preview)

    def _start_slab_selection(self):
        self.step = "slab"
        self.slab_in = SingleElementSelectResult()
        self.script_object_interactor = SingleElementSelectInteractor(
            self.slab_in, [AllplanEleAdapter.Slab_TypeUUID], self._text(2006, "Vyberte desku pro převzetí obrysu"))
        if self.script_object_interactor.start_input(self.coord_in) == StartFunctionResult.PRE_SELECTED_ELEMENTS:
            self.start_next_input()
            self._begin()


    def start_next_input(self):
        data = self._load()

        if self.step in ("slab", "slab_cancelled"):
            imported = False
            if self.step == "slab":
                try:
                    self._import_slab(self.slab_in.sel_element, data)
                    imported = True
                except (ValueError, RuntimeError) as err:
                    _log(traceback.format_exc())
                    AllplanUtil.ShowMessageBox(f"{self._text(2007, 'Desku nelze převzít.')}\n{err}", AllplanUtil.MB_OK)
            self.script_object_interactor = None
            self.step = ""
            if imported:
                try:
                    self._refresh_active_handles()
                except Exception as err:                              # pylint: disable=broad-except
                    _log(traceback.format_exc())
                    AllplanUtil.ShowMessageBox(
                        f"{self._text(2008, 'Deska byla převzata, ale úchyty nelze ihned obnovit.')}\n{err}",
                        AllplanUtil.MB_OK)
                if self.exec_palette_update is not None:
                    try:
                        self.exec_palette_update(ExecPaletteUpdateState.UPDATE)
                    except Exception as err:                          # pylint: disable=broad-except
                        _log(traceback.format_exc())
                        AllplanUtil.ShowMessageBox(
                            f"{self._text(2009, 'Deska byla převzata, ale paletu nelze ihned obnovit.')}\n{err}",
                            AllplanUtil.MB_OK)
            if not self._load()["outline"]:
                self._start_outline()

        elif self.step == "outline":
            pts = self._pts(self.outline_in.input_polygon)

            if len(pts) >= 3:
                data["outline"] = pts
                self._save(data)

            self.script_object_interactor = None
            self.step = ""

        elif self.step == "obstacle":
            pts = self._pts(self.outline_in.input_polygon)

            if len(pts) >= 3:
                data["obstacles"].append(pts)
                self._save(data)

                self.build_ele.ActiveObstacle.value = self._obstacle_text(len(data["obstacles"]))

            self.script_object_interactor = None
            self.step = ""

        elif self.step == "drain":
            p = AllplanGeo.Transform(self.point_in.input_point, self._inverse_placement(self._placement_matrix()))

            data["drains"].append([p.X, p.Y])
            self._save(data)
            self._start_drain()


    def on_cancel_function(self) -> OnCancelFunctionResult:
        if self.step == "slab":
            self.step = "slab_cancelled"
            self.script_object_interactor = None
            return OnCancelFunctionResult.CONTINUE_INPUT

        if self.step in ("obstacle", "drain"):
            if self.step == "obstacle":
                if self.script_object_interactor:
                    self.script_object_interactor.on_cancel_function()

                pts = self._pts(self.outline_in.input_polygon)
                data = self._load()

                if len(pts) >= 3:
                    data["obstacles"].append(pts)
                    self._save(data)

                    self.build_ele.ActiveObstacle.value = self._obstacle_text(len(data["obstacles"]))

            self.step = ""
            self.script_object_interactor = None

            return OnCancelFunctionResult.CONTINUE_INPUT

        if self.step == "outline":
            return self.script_object_interactor.on_cancel_function() if self.script_object_interactor \
                else OnCancelFunctionResult.CREATE_ELEMENTS

        data = self._load()
        if len(data["outline"]) >= 3:
            faces, msg = self._solve(data)
            signature = self._geometry_signature(data, faces)

            if not self.build_ele.AutoCalculate.value and not faces and msg:
                AllplanUtil.ShowMessageBox(msg, AllplanUtil.MB_OK)

            if (signature is not None and signature != self._plane_prompt_baseline
                    and self._geometry_inputs(data) != self._plane_input_baseline):
                answer = AllplanUtil.ShowMessageBox(
                    self._text(2011, "3D geometrie střechy se změnila. Vytvořit novou horní vztažnou plochu jako podklad pro výměnu v modelu rovin? Předchozí přiřazená lokální plocha se smaže."),
                    AllplanUtil.MB_YESNO)
                if answer == AllplanUtil.IDYES:
                    self._publish_reference_plane(data, faces)

        if self._last_result is not None:
            # ALLPLAN commits the last preview result on ESC, without calling execute again.
            last_result = self._last_result
            updated_result = self._execute(True, allow_compute=False)
            last_result.elements = updated_result.elements
            last_result.uuid_parameter_name = updated_result.uuid_parameter_name

        return OnCancelFunctionResult.CREATE_ELEMENTS


    def on_control_event(self, event_id: int) -> bool:
        data = self._load()

        if event_id == EVENT_IMPORT_SLAB:
            self._start_slab_selection()

        elif event_id == EVENT_UNLINK_SLAB:
            if "slab_ref" in data:
                del data["slab_ref"]
                self._save(data)

        elif event_id == EVENT_ADD_DRAIN and data["outline"]:
            self._start_drain()
            self._begin()

        elif event_id == EVENT_ADD_OBSTACLE and data["outline"]:
            self._start_obstacle()
            self._begin()

        elif event_id == EVENT_DEL_OBSTACLE:
            idx = self._active(data)
            drn = self._active_drain(data)

            if idx >= 0:
                del data["obstacles"][idx]
                self.build_ele.ActiveObstacle.value = NO_OBSTACLE
                self._save(data)
            elif drn >= 0:
                del data["drains"][drn]
                self.build_ele.ActiveObstacle.value = NO_OBSTACLE
                self._save(data)

        elif event_id == EVENT_NEW_OUTLINE:
            data["outline"] = []
            self._save(data)
            self._start_outline()
            self._begin()

        elif event_id in (EVENT_CALCULATE, EVENT_PUBLISH_PLANE):
            allow_compute = event_id == EVENT_CALCULATE or self.build_ele.AutoCalculate.value
            faces, msg = self._solve(data, allow_compute) if len(data["outline"]) >= 3 else ([], self._text(2010, "Zadejte obrys střechy."))
            if faces and event_id == EVENT_PUBLISH_PLANE:
                self._publish_reference_plane(data, faces)
            elif not faces:
                action = self._text(2012, "Vztažnou plochu nelze vytvořit.") if event_id == EVENT_PUBLISH_PLANE else self._text(2013, "Spády nelze vypočítat.")
                AllplanUtil.ShowMessageBox(
                    f"{action}\n{msg or 'Nejprve použijte tlačítko Vypočítat spády.'}",
                    AllplanUtil.MB_OK)

        return True


    def modify_element_property(self, name: str, value: Any) -> bool:
        self._update_combo()

        if name == "ActiveObstacle":
            self._sync_selected_drain()
        elif name in ("SelDrainWidth", "SelDrainHeight", "SelDrainZ"):
            data = self._load()
            idx  = self._active_drain(data)

            if idx >= 0:
                d   = data["drains"][idx]
                col = {"SelDrainWidth": 2, "SelDrainHeight": 3, "SelDrainZ": 4}[name]

                data["drains"][idx] = (list(d[:2]) + list(self._drain_params(d)))[:5]
                data["drains"][idx][col] = value
                self._save(data)

        return True


    def _pts(self, polygon: AllplanGeo.Polygon3D) -> list[list[float]]:
        local = AllplanGeo.Transform(polygon, self._inverse_placement(self._placement_matrix()))
        pts = [[local[i].X, local[i].Y] for i in range(local.Count())]

        if len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()

        return pts


    #---------- geometry ----------------------------------------------------

    def _slab_geometry(self, slab: AllplanEleAdapter.BaseElementAdapter):
        if SOLVER_ERROR:
            raise RuntimeError(self._text(2014, "Chybí knihovny: ") + SOLVER_ERROR)
        if slab.IsNull() or not slab.IsValid():
            raise ValueError(self._text(2015, "Vybraná deska není dostupná."))

        body = slab.GetModelGeometry()
        if not isinstance(body, AllplanGeo.Polyhedron3D):
            raise ValueError(self._text(2016, "Geometrii této desky nelze převzít jako přímkové těleso."))
        body = AllplanGeo.Transform(body, self._inverse_placement(self._placement_matrix()))
        vertices = body.GetVertices()
        if not vertices:
            raise ValueError(self._text(2017, "Deska nemá platnou 3D geometrii."))
        z_bottom = min(point.Z for point in vertices)
        tolerance = 1e-5
        bottom_faces = []
        for i in range(body.GetFacesCount()):
            edges = body.GetFace(i).GetEdges()
            segments = []
            on_bottom = bool(edges)
            for edge in edges:
                err, start, end = body.GetEdgeVertices(edge)
                if err != AllplanGeo.eGeometryErrorCode.eOK:
                    raise ValueError(self._text(2018, "Nelze načíst hrany desky."))
                if abs(start.Z - z_bottom) > tolerance or abs(end.Z - z_bottom) > tolerance:
                    on_bottom = False
                    break
                segments.append(LineString([(start.X, start.Y), (end.X, end.Y)]))
            if on_bottom:
                bottom_faces.append(segments)

        if len(bottom_faces) != 1:
            raise ValueError(self._text(2019, "Deska musí mít jednu vodorovnou spodní plochu."))
        polygons, cuts, dangles, invalid = polygonize_full(bottom_faces[0])
        parts = list(polygons.geoms)
        if not parts or not cuts.is_empty or not dangles.is_empty or not invalid.is_empty:
            raise ValueError(self._text(2020, "Obrys nebo otvory desky netvoří uzavřené polygony."))
        roof = max(parts, key=lambda part: Polygon(part.exterior).area)
        if not roof.is_valid or len(parts) != len(roof.interiors) + 1 or \
                any(part.interiors for part in parts if part is not roof):
            raise ValueError(self._text(2021, "Obrys nebo otvory desky obsahují nepodporované vnořené či oddělené části."))

        outline = [list(point) for point in list(roof.exterior.coords)[:-1]]
        obstacles = [[list(point) for point in list(ring.coords)[:-1]] for ring in roof.interiors]
        return outline, obstacles, z_bottom

    @staticmethod
    def _slab_signature(outline: list, obstacles: list, z_bottom: float) -> str:
        def ring_key(points):
            ring = [tuple(round(float(value), 5) for value in point) for point in points]
            i = ring.index(min(ring))
            forward = ring[i:] + ring[:i]
            reverse = [forward[0]] + list(reversed(forward[1:]))
            return min(forward, reverse)

        value = (ring_key(outline), sorted(ring_key(ring) for ring in obstacles), round(z_bottom, 5))
        return hashlib.sha256(repr(value).encode()).hexdigest()

    def _apply_slab_geometry(self, data: dict, outline: list, obstacles: list, shift: float):
        drains = []
        for drain in data["drains"]:
            updated = list(drain)
            if len(updated) > 4 and updated[4] is not None:
                updated[4] += shift
            drains.append(updated)

        data["outline"] = outline
        data["obstacles"] = obstacles
        data["drains"] = drains
        self.build_ele.DrainZ.value += shift
        self._save(data)
        active = self._active_drain(data)
        if active >= 0:
            self.build_ele.SelDrainZ.value = self._drain_params(data["drains"][active])[2]

    def _import_slab(self, slab: AllplanEleAdapter.BaseElementAdapter, data: dict):
        outline, obstacles, z_bottom = self._slab_geometry(slab)
        slab_uuid = str(slab.GetElementUUID())
        if not slab_uuid or slab_uuid == "00000000-0000-0000-0000-000000000000":
            raise ValueError("Deska nemá platné ID; propojení nelze uložit.")

        old_min = min((self._drain_params(drain)[2] for drain in data["drains"]),
                      default=self.build_ele.DrainZ.value)
        shift = z_bottom + self.build_ele.MinThickness.value - old_min
        data["slab_ref"] = {"uuid": slab_uuid, "signature": self._slab_signature(outline, obstacles, z_bottom),
                            "bottom": z_bottom}
        self._apply_slab_geometry(data, outline, obstacles, shift)

    def _sync_linked_slab(self):
        data = self._load()
        if "slab_ref" not in data:
            return
        ref = data["slab_ref"]

        try:
            if not isinstance(ref, dict) or not isinstance(ref.get("uuid"), str) or \
                    not isinstance(ref.get("signature"), str) or not isinstance(ref.get("bottom"), (int, float)):
                raise ValueError("Uložené propojení s deskou je neplatné.")
            slab = AllplanEleAdapter.BaseElementAdapter.FromGUID(
                AllplanEleAdapter.GUID.FromString(ref["uuid"]), self.document)
            if slab.IsNull() or slab.IsDeleted() or not slab.IsValid():
                raise ValueError("Propojená deska není dostupná nebo byla odstraněna.")
            if slab.GetElementAdapterType() != AllplanEleAdapter.Slab_TypeUUID:
                raise ValueError("Uložené ID neoznačuje desku.")
            outline, obstacles, z_bottom = self._slab_geometry(slab)
            signature = self._slab_signature(outline, obstacles, z_bottom)
            if signature == ref["signature"]:
                return
            shift = z_bottom - ref["bottom"]
            data["slab_ref"] = {"uuid": ref["uuid"], "signature": signature, "bottom": z_bottom}
            self._apply_slab_geometry(data, outline, obstacles, shift)
        except (ValueError, RuntimeError) as err:
            _log(traceback.format_exc())
            AllplanUtil.ShowMessageBox(
                f"{self._text(2022, 'Propojenou desku nelze aktualizovat.')}\n{err}\n{self._text(2023, 'Dosavadní obrys a překážky zůstávají zachovány.')}",
                AllplanUtil.MB_OK)

    def _drain_rects(self, data: dict) -> list[list[list[float]]]:
        ang = math.radians(self.build_ele.DrainAngle.value)
        c   = math.cos(ang)
        s   = math.sin(ang)
        out = []

        for d in data["drains"]:
            w, h, _ = self._drain_params(d)

            w /= 2
            h /= 2

            out.append([[d[0] + dx * c - dy * s, d[1] + dx * s + dy * c] for dx, dy in ((-w, -h), (w, -h), (w, h), (-w, h))])

        return out


    def _z_bottom(self, data: dict) -> float:
        zs = [self._drain_params(d)[2] for d in data["drains"]] or [self.build_ele.DrainZ.value]

        return min(zs) - self.build_ele.MinThickness.value


    def _solver_key(self, data: dict) -> str:
        be = self.build_ele
        drains = [(d[:2], self._drain_params(d)) for d in data["drains"]]
        inputs = [data["outline"], data["obstacles"], drains, be.Slope.value, be.DrainAngle.value]
        return hashlib.sha256(json.dumps(inputs).encode()).hexdigest()


    def _geometry_inputs(self, data: dict) -> tuple[str, float]:
        return self._solver_key(data), self._z_bottom(data)


    def _solve(self, data: dict, allow_compute: bool = True) -> tuple[Faces, str]:
        """ solve with cache, returns (faces, message) """

        key = self._solver_key(data)
        if key in _cache:
            return _cache[key]
        if not allow_compute:
            return [], ""
        if SOLVER_ERROR:
            return [], "Chybí knihovny: " + SOLVER_ERROR

        slope = self.build_ele.Slope.value / 100
        zall  = [self._drain_params(d)[2] for d in data["drains"]]
        rects = self._drain_rects(data)

        roof = Polygon(data["outline"]).buffer(0)
        obst = [Polygon(o).buffer(0) for o in data["obstacles"]]
        free = roof.difference(unary_union(obst)) if obst else roof
        keep = [i for i, r in enumerate(rects) if free.contains(Polygon(r))]
        rects = [rects[i] for i in keep]
        zs    = [zall[i] for i in keep]

        if len(rects) < len(data["drains"]):
            msg = self._text(2024, "Některé vpusti jsou mimo plochu nebo v překážce")
        else:
            msg = ""

        if not rects:
            return [], msg or self._text(2025, "Vložte vpust")

        angle = self.build_ele.DrainAngle.value
        bar = AllplanUtil.ProgressBar()
        started = bar.StartProgressbar(100, self._text(2026, "Výpočet spádů střechy"), False, True)
        if not started:
            _log("Výpočet spádů: ukazatel průběhu se nepodařilo otevřít.")

        last_step = 0

        def progress(step: int) -> None:
            nonlocal last_step
            if started and step > last_step:
                bar.MakeStep(step - last_step)
            last_step = step

        try:
            # The solver works in the axis-aligned drain frame.
            rot = math.radians(angle)
            faces = RoofSlopeSolver(rotate(roof, -angle, origin=ORIGIN),
                                    [rotate(o, -angle, origin=ORIGIN) for o in obst],
                                    [rotate(Polygon(r), -angle, origin=ORIGIN) for r in rects],
                                    slope, zs, progress=progress).faces()
            c, s = math.cos(rot), math.sin(rot)
            result = [[(x * c - y * s, x * s + y * c, z) for x, y, z in f] for f in faces]
            progress(100)
        except Exception as err:                                    # pylint: disable=broad-except
            _log(traceback.format_exc())
            return [], str(err)
        finally:
            if started:
                bar.CloseProgressbar()

        _cache.clear()
        _cache[key] = result, msg
        return result, msg


    def _geometry_signature(self, data: dict, faces: list[list[tuple[float, float, float]]]) -> str | None:
        if not faces:
            return None

        rings = []
        for face in faces:
            ring = [tuple(round(value * 1_000_000) for value in point) for point in face]
            i = ring.index(min(ring))
            rings.append(ring[i:] + ring[:i])

        return hashlib.sha256(repr((round(self._z_bottom(data) * 1_000_000), sorted(rings))).encode()).hexdigest()


    def _publish_reference_plane(self, data: dict, faces: list[list[tuple[float, float, float]]]):
        try:
            self._replace_reference_plane(data, faces)
        except Exception as err:                                    # pylint: disable=broad-except
            _log(traceback.format_exc())
            AllplanUtil.ShowMessageBox(f"{self._text(2027, 'Vztažnou plochu nelze vytvořit.')}\n{err}", AllplanUtil.MB_OK)
        else:
            self._plane_prompt_baseline = self._geometry_signature(data, faces)
            self._plane_input_baseline = self._geometry_inputs(data)

    def _replace_reference_plane(self, data: dict, faces: Faces):
        modifying = self.modification_ele_list.is_modification_element()
        owner = None
        owner_uuid = ""
        if modifying:
            owner = self.modification_ele_list.get_base_element_adapter(self.document)
            if owner.IsNull() or not owner.IsValid():
                raise RuntimeError("Nelze ověřit vlastníka PythonPartu; původní plocha zůstává zachována.")
            owner_uuid = str(owner.GetModelElementUUID())

        old_uuid = str(self.build_ele.PlaneUuid.value or "")
        stored_owner = str(self.build_ele.PlaneOwnerUuid.value or "")
        old_plane = None
        warning = ""

        if old_uuid and old_uuid != "00000000-0000-0000-0000-000000000000":
            is_owned = (modifying and owner_uuid == stored_owner) or old_uuid == self._session_plane_uuid
            try:
                old_guid = AllplanEleAdapter.GUID.FromString(old_uuid)
            except RuntimeError as err:
                if is_owned:
                    raise ValueError("Uložené ID plochy je neplatné; původní plocha zůstává zachována.") from err
                warning = "Uložené ID původní plochy nelze ověřit; žádná plocha nebyla smazána."
                _log(f"reference plane invalid ID: owner={owner_uuid} stored_owner={stored_owner} plane={old_uuid}")
            else:
                old_plane = AllplanEleAdapter.BaseElementAdapter.FromGUID(old_guid, self.document)
                if old_plane.IsNull() or old_plane.IsDeleted():
                    old_plane = None
                    _log(f"reference plane missing: owner={owner_uuid} stored_owner={stored_owner} plane={old_uuid}")
                elif not is_owned:
                    old_plane = None
                    warning = "Původní plochu nebylo možné bezpečně přiřadit tomuto PythonPartu, proto nebyla smazána."
                    _log(f"reference plane owner mismatch: modifying={modifying} owner={owner_uuid} "
                         f"stored_owner={stored_owner} plane={old_uuid} session_plane={self._session_plane_uuid}")
                elif not old_plane.IsValid() or not old_plane.IsInActiveDocument() or \
                        old_plane.GetElementAdapterType() != AllplanEleAdapter.ReferenceSurface_TypeUUID:
                    raise ValueError("Uložené ID neoznačuje dostupnou lokální vztažnou plochu; nic nebylo smazáno.")

        body = self._reference_plane_body(data, faces)
        if old_plane is not None:
            AllplanBaseEle.DeleteElements(self.document, AllplanEleAdapter.BaseElementAdapterList([old_plane]))
            remaining = AllplanEleAdapter.BaseElementAdapter.FromGUID(old_guid, self.document)
            if not remaining.IsNull() and not remaining.IsDeleted() and remaining.IsValid():
                raise RuntimeError("Předchozí plochu se nepodařilo smazat; nová plocha nebyla vytvořena.")

        try:
            plane = self._create_reference_plane(body)
        except Exception as err:                                    # pylint: disable=broad-except
            if old_plane is not None:
                raise RuntimeError(f"Předchozí plocha byla smazána, ale novou se nepodařilo vytvořit: {err}") from err
            raise
        new_uuid = str(plane.GetElementUUID())
        if not new_uuid or new_uuid == "00000000-0000-0000-0000-000000000000":
            raise RuntimeError("Nová plocha vznikla, ale její ID není platné; nelze ji sledovat při další editaci.")

        self.build_ele.PlaneUuid.value = new_uuid
        self._session_plane_uuid = new_uuid
        if owner is not None:
            self.build_ele.PlaneOwnerUuid.value = owner_uuid

        created = AllplanEleAdapter.BaseElementAdapter.FromGUID(
            AllplanEleAdapter.GUID.FromString(new_uuid), self.document)
        if created.IsNull() or created.IsDeleted() or not created.IsValid():
            raise RuntimeError("ALLPLAN nepotvrdil existenci nově vytvořené plochy.")

        self._owner_binding_verified = True
        if warning:
            AllplanUtil.ShowMessageBox(warning, AllplanUtil.MB_OK)


    def _reference_plane_body(self, data: dict, faces: Faces):
        z_bottom = self._z_bottom(data)
        solids = AllplanGeo.Polyhedron3DList()

        for face in faces:
            solid = self._facet_solid(face, z_bottom)
            if solid is None:
                raise ValueError("Některou z ploch spádů nelze sestavit.")
            solids.append(solid)

        ok, body = AllplanGeo.MakeUnion(solids)
        if not ok:
            raise ValueError("Plochy spádů nelze spojit.")

        drop = AllplanUtil.VecSizeTList()

        for i in range(body.GetFacesCount()):
            err, nrm = body.GetNormalVectorOfFace(i)
            if err != AllplanGeo.eGeometryErrorCode.eOK:
                raise ValueError(f"Nelze určit normálu plochy {i}: {err}")

            if abs(nrm.Z) <= 1e-8 * nrm.GetLength():
                drop.append(i)
                continue

            edges = body.GetFace(i).GetEdges()
            if not edges:
                raise ValueError(f"Nelze načíst vrcholy plochy {i}.")

            # Union faces can have several boundary loops; read the endpoints of their edges.
            on_bottom = True
            for edge in edges:
                err, start, end = body.GetEdgeVertices(edge)
                if err != AllplanGeo.eGeometryErrorCode.eOK:
                    raise ValueError(f"Nelze načíst hranu plochy {i}: {err}")
                if max(start.Z, end.Z) > z_bottom + 1e-6:
                    on_bottom = False
                    break

            if on_bottom:
                drop.append(i)

        if len(drop) >= body.GetFacesCount() or body.DeleteFaces(drop) != AllplanGeo.eGeometryErrorCode.eOK:
            raise ValueError("Nelze oddělit horní povrch spádů.")

        body.SetType(AllplanGeo.PolyhedronType.tFaces)
        if self.modification_ele_list.is_modification_element():
            body = AllplanGeo.Transform(body, self._placement_matrix())

        return body

    def _create_reference_plane(self, body):
        plane = AllplanBaseEle.PlaneService.CreatePolyhedronSurfacePlane(
            self.document, body, self.build_ele.PlaneName.value, True)
        if plane.IsNull():
            raise RuntimeError("ALLPLAN nepotvrdil vytvoření plochy.")
        return plane


    def execute(self) -> CreateElementResult:
        self._edge_drag = None
        self._obs_drag  = None

        try:
            # Standalone handle edits can commit immediately upon release.
            allow_compute = (self.build_ele.AutoCalculate.value or self.is_only_update
                             or (self.execution_event == AllplanSettings.ExecutionEvent.eHandles
                                 and self._handle_changed))
            self._handle_changed = False
            return self._execute(True, allow_compute=allow_compute)
        except Exception:                                           # pylint: disable=broad-except
            _log(traceback.format_exc())
            raise


    def _execute(self, solve: bool, marks: bool = False, *, allow_compute: bool = False) -> CreateElementResult:
        self._refresh_props()

        data = self._load()
        mdl  = ModelEleList()
        hdl  = HandleList()

        if len(data["outline"]) >= 3:
            self._add_2d(mdl, data)

            faces, msg = self._solve(data, allow_compute) if (solve or marks) else ([], "")
            z_bottom   = self._z_bottom(data)

            if faces and self._plane_prompt_baseline is None and self._geometry_inputs(data) == self._plane_input_baseline:
                self._plane_prompt_baseline = self._geometry_signature(data, faces)

            if msg:
                print(msg)

            if solve:
                for face in faces:
                    ph = self._facet_solid(face, z_bottom)

                    if ph is not None:
                        mdl.append_geometry_3d(ph)

            slope_marks = self._marks(data, faces)

            self._add_marks(mdl, slope_marks)
            self._add_handles(hdl, data)

            if "slab_ref" not in data:
                for i, x, y, *_ in slope_marks:
                    z = self._face_height(faces[i], x, y) if i < len(faces) else self._handle_elevation(data)
                    hdl.append(self._handle(f"MK_{i}", x, y, "HandleDummy",
                                             self._text(2031, "Značka sklonu: tažením přesunout"), False, z=z))

        if not mdl:
            self._last_result = CreateElementResult()
            return self._last_result

        pyp = PythonPartUtil()

        pyp.add_pythonpart_view_2d3d(mdl)

        # On edit the framework already has the object's current placement.
        placement_point = None if self.modification_ele_list.is_modification_element() else AllplanGeo.Point3D()

        self._last_result = CreateElementResult(
            pyp.create_pythonpart(self.build_ele, type_uuid=TYPE_UUID, type_display_name=self._text(1001, "Spádování střechy")),
            handles=hdl, placement_point=placement_point,
            uuid_parameter_name="PlaneOwnerUuid" if not self.modification_ele_list.is_modification_element()
                                or self._owner_binding_verified else "")
        return self._last_result


    @staticmethod
    def _facet_solid(face: list[tuple[float, float, float]], z_bottom: float):
        """ solid between a flat bottom plane and the sloped facet """

        poly = AllplanGeo.Polygon2D()

        for x, y, _ in face:
            poly += AllplanGeo.Point2D(x, y)

        poly += AllplanGeo.Point2D(face[0][0], face[0][1])

        p0     = AllplanGeo.Point3D(*face[0])
        nx = ny = nz = 0.0

        for (x1, y1, z1), (x2, y2, z2) in zip(face, face[1:] + face[:1]):
            nx += (y1 - y2) * (z1 + z2)
            ny += (z1 - z2) * (x1 + x2)
            nz += (x1 - x2) * (y1 + y2)

        normal = AllplanGeo.Vector3D(nx, ny, nz) if nz > 0 else AllplanGeo.Vector3D(-nx, -ny, -nz)

        bottom = AllplanGeo.Plane3D(AllplanGeo.Point3D(0, 0, z_bottom), AllplanGeo.Vector3D(0, 0, 1))
        top    = AllplanGeo.Plane3D(p0, normal)

        err, solid = AllplanGeo.CreatePolyhedron(poly, bottom, top)

        _log(f"solid err={err} pts={len(face)}")

        return solid if not err and solid else None


    def _add_2d(self, mdl: ModelEleList, data: dict, matrix: AllplanGeo.Matrix3D | None = None):
        act = self._active(data)

        def poly2d(points: list[list[float]]) -> AllplanGeo.Polygon2D:
            if matrix is None:
                return _polygon2d(points)

            world_points = (AllplanGeo.Transform(AllplanGeo.Point3D(x, y, 0), matrix) for x, y in points)
            return _polygon2d([[p.X, p.Y] for p in world_points])

        mdl.append_geometry_2d(poly2d(data["outline"]), self.sel_prop if act == -1 else self.com_prop)

        for i, o in enumerate(data["obstacles"]):
            mdl.append_geometry_2d(poly2d(o), self.sel_prop if i == act else self.obst_prop)

        dsel = self._active_drain(data)

        for i, r in enumerate(self._drain_rects(data)):
            mdl.append_geometry_2d(poly2d(r), self.sel_prop if i == dsel else self.drain_prop)


    @staticmethod
    def _marks(data: dict, faces: list) -> list[tuple[int, float, float, float, float, float]]:
        """ slope marks (facet index, x, y, dir x, dir y, slope in %), one per sloped facet """

        out = []

        for i, face in enumerate(faces):
            n = [0.0, 0.0, 0.0]

            for (x1, y1, z1), (x2, y2, z2) in zip(face, face[1:] + face[:1]):
                n[0] += (y1 - y2) * (z1 + z2)
                n[1] += (z1 - z2) * (x1 + x2)
                n[2] += (x1 - x2) * (y1 + y2)

            if n[2] <= 1e-9:
                continue

            gx, gy = n[0] / n[2], n[1] / n[2]
            slope  = math.hypot(gx, gy)
            poly   = Polygon([(x, y) for x, y, _ in face]).buffer(0)

            if slope < 1e-6 or poly.area < MIN_MARK_AREA:
                continue

            pos = poly.centroid if poly.contains(poly.centroid) else poly.representative_point()

            for mx, my in data["marks"]:
                if poly.contains(Point(mx, my)):
                    pos = Point(mx, my)
                    break

            out.append((i, pos.x, pos.y, gx / slope, gy / slope, slope * 100))

        return out


    def _add_marks(self, mdl: ModelEleList, marks: list):
        """ arrow in the downhill direction with the slope in % """

        tprop = TextPropertiesParameterUtil.create_text_properties(self.build_ele, "")
        half_length = self.build_ele.MarkArrowLength.value / 2
        head_length = self.build_ele.MarkArrowHeadLength.value
        half_width = self.build_ele.MarkArrowHeadWidth.value / 2

        for _, x, y, dx, dy, pct in marks:
            a = AllplanGeo.Point2D(x - dx * half_length, y - dy * half_length)
            b = AllplanGeo.Point2D(x + dx * half_length, y + dy * half_length)

            mdl.append_geometry_2d(AllplanGeo.Line2D(a, b), self.com_prop)

            for sign in (-1, 1):
                wing = AllplanGeo.Point2D(b.X - head_length * dx + sign * half_width * dy,
                                          b.Y - head_length * dy - sign * half_width * dx)

                mdl.append_geometry_2d(AllplanGeo.Line2D(b, wing), self.com_prop)

            text = f"{pct:.2f}".rstrip("0").rstrip(".") + "%"
            # Keep the label readable from the same side for opposite arrow directions.
            angle = (math.atan2(dy, dx) + math.pi / 2) % math.pi - math.pi / 2
            tprop.TextAngle = AllplanGeo.Angle(angle)
            offset = half_width + 150
            label_pos = AllplanGeo.Point2D(x - offset * math.sin(angle),
                                          y + offset * math.cos(angle))

            mdl.append(AllplanBasisEle.TextElement(self.com_prop, tprop, text, label_pos))


    def _add_fill(self, mdl: ModelEleList, data: dict, preview: bool = False):
        """ light gray filling of the roof without the obstacles (hatch lines in the interactor preview,
        because the direct preview does not draw filled areas)
        """

        if SOLVER_ERROR:
            return

        area = Polygon(data["outline"]).buffer(0)

        if data["obstacles"]:
            area = area.difference(unary_union([Polygon(o).buffer(0) for o in data["obstacles"]]))

        if preview:
            minx, miny, maxx, maxy = area.bounds
            step = max(maxy - miny, 1.0) / 80
            y    = miny + step / 2

            while y < maxy:
                seg = area.intersection(LineString([(minx - 1, y), (maxx + 1, y)]))

                for line in getattr(seg, "geoms", [seg]):
                    if line.geom_type == "LineString" and not line.is_empty:
                        (x1, y1), (x2, y2) = line.coords[0], line.coords[-1]

                        mdl.append_geometry_2d(AllplanGeo.Line2D(x1, y1, x2, y2), self.fill_prop)

                y += step

            return
        filling = AllplanBasisEle.FillingProperties()

        filling.TranslationType = AllplanBasisEle.TransitionType.eNoTransition
        filling.FirstColor      = AllplanBasisEle.ARGB(230, 230, 230, 255)

        for part in getattr(area, "geoms", [area]):
            if part.is_empty or part.geom_type != "Polygon":
                continue

            part = orient(part, 1.0)
            poly = AllplanGeo.Polygon2D()

            for ring in (part.exterior, *part.interiors):
                for x, y in ring.coords:
                    poly += AllplanGeo.Point2D(x, y)

            mdl.append(AllplanBasisEle.FillingElement(self.com_prop, filling, poly))


    #---------- handles -----------------------------------------------------

    def _handle(self, hid: str, x: float, y: float, name: str, text: str, delete: bool,
                direction: HandleDirection = HandleDirection.XY_DIR, z: float = 0) -> HandleProperties:
        pnt  = AllplanGeo.Point3D(x, y, z)
        prop = HandleProperties(hid, pnt, pnt,
                                [HandleParameterData(name, HandleParameterType.POINT, delete_list_item=delete)],
                                direction)

        prop.info_text = text

        return prop


    def _handle_elevation(self, data: dict) -> float:
        slab_ref = data.get("slab_ref")
        if isinstance(slab_ref, dict) and isinstance(slab_ref.get("bottom"), (int, float)):
            return float(slab_ref["bottom"])
        return 0.0


    def _refresh_active_handles(self):
        previous = self._last_result
        updated = self.execute()
        if previous is None:
            return

        handles = previous.handles
        has_existing_controls = bool(handles)
        handles[:] = updated.handles
        placement = self._placement_matrix()
        assoc_view = None if self.slab_in.assoc_view.IsNull() else self.slab_in.assoc_view

        service = AllplanIFW.HandleService()
        service.RemoveHandles()
        if handles:
            service.AddHandles(self.document, handles, placement, assoc_view)
            service.DrawHandles()
            AllplanIFW.BuildingElementInputControls().CreateControls(
                handles, placement, self.coord_in.GetViewWorldProjection(),
                has_existing_controls, assoc_view)
        else:
            AllplanIFW.BuildingElementInputControls().CloseControls()


    @staticmethod
    def _face_height(face: list[tuple[float, float, float]], x: float, y: float) -> float:
        nx = ny = nz = 0.0
        for (x1, y1, z1), (x2, y2, z2) in zip(face, face[1:] + face[:1]):
            nx += (y1 - y2) * (z1 + z2)
            ny += (z1 - z2) * (x1 + x2)
            nz += (x1 - x2) * (y1 + y2)
        if abs(nz) < 1e-12:
            return face[0][2]
        x0, y0, z0 = face[0]
        return z0 - (nx * (x - x0) + ny * (y - y0)) / nz


    def _add_handles(self, hdl: HandleList, data: dict):
        z = self._handle_elevation(data)
        for i, d in enumerate(data["drains"]):
            hdl.append(self._handle(f"DR_{i}", d[0], d[1], "HandleDummy",
                                    self._text(2032, "Vpust: tažením přesunout, Shift+klik smaže"), True,
                                    z=self._drain_params(d)[2]))

        if "slab_ref" in data:
            return

        if not SOLVER_ERROR:
            for k, o in enumerate(data["obstacles"]):
                poly = Polygon(o).buffer(0)
                pnt  = poly.centroid if poly.contains(poly.centroid) else poly.representative_point()

                hdl.append(self._handle(f"OC_{k}", pnt.x, pnt.y, "HandleDummy",
                                        self._text(2033, "Překážka: tažením přesunout, Shift+klik smaže"), True, z=z))

        rings = [("OUT", data["outline"])] + [(f"O{k}", o) for k, o in enumerate(data["obstacles"])]

        for tag, ring in rings:
            for i, (x, y) in enumerate(ring):
                hdl.append(self._handle(f"{tag}_V_{i}", x, y, "HandleDummy",
                                        self._text(2034, "Vrchol: táhnout, Shift+klik smaže"), True, z=z))

                nx, ny = ring[(i + 1) % len(ring)]

                hdl.append(self._handle(f"{tag}_E_{i}", (x + nx) / 2, (y + ny) / 2, "HandleDummy",
                                        self._text(2035, "Hrana: tažením zalomí hranu"), False, z=z))


    def move_handle(self, handle_prop: HandleProperties, input_pnt: AllplanGeo.Point3D):
        """ drag: only the state is changed and a light 2D preview is returned (no solver),
        the full result is calculated by execute after the handle is released
        """

        data   = self._load()
        parts  = str(handle_prop.handle_id).split("_")
        delete = AllplanUtil.KeyboardState.IsShiftKeyPressed()
        light  = not delete

        if parts[0] == "OC":
            k = int(parts[1])

            if delete:
                del data["obstacles"][k]
                self.build_ele.ActiveObstacle.value = NO_OBSTACLE
                light = False
            else:
                o    = data["obstacles"][k]
                last = getattr(self, "_obs_drag", None)

                if last is None or last[0] != handle_prop.handle_id:
                    c    = Polygon(o).buffer(0).centroid
                    last = (handle_prop.handle_id, c.x, c.y)

                dx, dy = input_pnt.X - last[1], input_pnt.Y - last[2]

                data["obstacles"][k] = [[x + dx, y + dy] for x, y in o]
                self._obs_drag       = (handle_prop.handle_id, input_pnt.X, input_pnt.Y)
        elif parts[0] == "MK":
            faces, _ = self._solve(data, allow_compute=False)
            i        = int(parts[1])
            poly     = Polygon([(x, y) for x, y, _ in faces[i]]).buffer(0) if i < len(faces) else None

            if poly is not None and not delete and poly.contains(Point(input_pnt.X, input_pnt.Y)):
                data["marks"] = [m for m in data["marks"] if not poly.contains(Point(m[0], m[1]))]
                data["marks"].append([input_pnt.X, input_pnt.Y])
                self._save(data)

            return self._execute(False, True)
        elif parts[0] == "DR":
            i = int(parts[1])

            if delete:
                del data["drains"][i]
            else:
                data["drains"][i] = [input_pnt.X, input_pnt.Y] + list(data["drains"][i][2:])
                self.build_ele.ActiveObstacle.value = self._drain_text(i + 1)
                self._sync_selected_drain()
        else:
            ring = data["outline"] if parts[0] == "OUT" else data["obstacles"][int(parts[0][1:])]
            i    = int(parts[2])

            if parts[1] == "V":
                if delete:
                    if len(ring) > 3:
                        del ring[i]
                else:
                    ring[i] = [input_pnt.X, input_pnt.Y]
            elif not delete:
                drag = getattr(self, "_edge_drag", None)

                if drag is None or drag[0] != handle_prop.handle_id:
                    ring.insert(i + 1, [input_pnt.X, input_pnt.Y])
                    self._edge_drag = (handle_prop.handle_id, i + 1)
                else:
                    ring[drag[1]] = [input_pnt.X, input_pnt.Y]

        self._save(data)
        self._handle_changed = True

        return self._execute(False) if light else None


def AllplanBaseEleCommon(color: int = 1) -> AllplanBaseEle.CommonProperties:
    """ common properties with a pen color """

    prop       = AllplanBaseEle.CommonProperties()
    prop.GetGlobalProperties()
    prop.Color = color

    return prop


def _polygon2d(pts: list[list[float]]) -> AllplanGeo.Polygon2D:
    poly = AllplanGeo.Polygon2D()

    for x, y in pts + pts[:1]:
        poly += AllplanGeo.Point2D(x, y)

    return poly


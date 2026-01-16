# svc.py — STEP Geometry Microservice (robust with graceful hull fallback)
#
# Endpoints:
#   GET  /health
#   POST /analyze  -> bbox_mm, part_volume_mm3, convex_hull_volume_mm3, surface_area_mm2, holes[], feature_counts{}, error?

from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import tempfile
import os
import traceback

import numpy as np
import trimesh

# OCC / OpenCascade
from OCC.Core.STEPControl import STEPControl_Reader
from OCC.Core.IFSelect import IFSelect_RetDone
from OCC.Core.Bnd import Bnd_Box
from OCC.Core.BRepBndLib import brepbndlib_Add
from OCC.Core.GProp import GProp_GProps
from OCC.Core.BRepGProp import brepgprop_VolumeProperties, brepgprop_SurfaceProperties
from OCC.Core.TopExp import TopExp_Explorer
from OCC.Core.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCC.Core.BRepAdaptor import BRepAdaptor_Surface
from OCC.Core.GeomAbs import GeomAbs_Cylinder
from OCC.Core.BRepTools import breptools_UVBounds
from OCC.Core.TopLoc import TopLoc_Location
from OCC.Core.BRepMesh import BRepMesh_IncrementalMesh
from OCC.Core.BRep import BRep_Tool
from OCC.Core.Poly import Poly_Triangulation

app = FastAPI(title="STEP Geometry Svc", version="1.2.0")

class GeomOut(BaseModel):
    bbox_mm: List[float]
    part_volume_mm3: float
    convex_hull_volume_mm3: float
    surface_area_mm2: float
    holes: List[Dict[str, float]] = []
    feature_counts: Dict[str, int] = {}
    error: Optional[str] = None


@app.get("/health")
async def health():
    return {"ok": True}


def _triangulate_to_mesh(shape) -> Optional[trimesh.Trimesh]:
    """
    Triangulate all faces of the shape into a trimesh mesh.
    Returns None if no triangles / something goes wrong.
    """
    if shape.IsNull():
        return None

    # generate triangulation on the shape
    BRepMesh_IncrementalMesh(shape, 0.5, False)

    vertices = []
    faces = []
    node_offset = 0

    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = exp.Current()
        loc = TopLoc_Location()
        try:
            tri: Poly_Triangulation = BRep_Tool.Triangulation(face, loc)
        except Exception:
            tri = None

        if tri is not None and tri.NbNodes() > 0:
            trsf = loc.Transformation()
            pts = tri.Nodes()
            vs = []
            for i in range(1, tri.NbNodes() + 1):
                p = pts.Value(i).Transformed(trsf)
                vs.append([p.X(), p.Y(), p.Z()])
            vs = np.array(vs, dtype=float)
            vertices.append(vs)

            tris = tri.Triangles()
            for i in range(1, tri.NbTriangles() + 1):
                t = tris.Value(i)
                faces.append([
                    node_offset + t.Value(1) - 1,
                    node_offset + t.Value(2) - 1,
                    node_offset + t.Value(3) - 1
                ])
            node_offset += vs.shape[0]

        exp.Next()

    if not vertices:
        return None

    V = np.vstack(vertices)
    F = np.array(faces, dtype=np.int64) if faces else None
    try:
        mesh = trimesh.Trimesh(vertices=V, faces=F, process=True)
        if mesh.is_empty:
            return None
        return mesh
    except Exception:
        return None


@app.post("/analyze", response_model=GeomOut)
async def analyze(file: UploadFile = File(...)):
    data = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".step") as tmp:
        tmp.write(data)
        tmp_path = tmp.name

    try:
        reader = STEPControl_Reader()
        if reader.ReadFile(tmp_path) != IFSelect_RetDone:
            # STEP parsing failed at the OCC level
            return GeomOut(
                bbox_mm=[0, 0, 0],
                part_volume_mm3=0.0,
                convex_hull_volume_mm3=0.0,
                surface_area_mm2=0.0,
                holes=[],
                feature_counts={"hole": 0},
                error="STEP_READ_FAILED",
            )

        reader.TransferRoots()
        shape = reader.OneShape()
        if shape.IsNull():
            return GeomOut(
                bbox_mm=[0, 0, 0],
                part_volume_mm3=0.0,
                convex_hull_volume_mm3=0.0,
                surface_area_mm2=0.0,
                holes=[],
                feature_counts={"hole": 0},
                error="NO_SHAPE",
            )

        # ---------- base geometry: bbox, solid volume, surface area ----------
        box = Bnd_Box()
        brepbndlib_Add(shape, box)
        xmin, ymin, zmin, xmax, ymax, zmax = box.Get()
        bbox = [xmax - xmin, ymax - ymin, zmax - zmin]

        vprops = GProp_GProps()
        brepgprop_VolumeProperties(shape, vprops)
        vol = float(vprops.Mass())  # 0.0 for non-solid / open surfaces

        sprops = GProp_GProps()
        brepgprop_SurfaceProperties(shape, sprops)
        area = float(sprops.Mass())

        convex_vol = vol  # start with solid volume
        mesh_error = None

        # ---------- advanced: convex hull via mesh (best-effort) ----------
        try:
            mesh = _triangulate_to_mesh(shape)
            if mesh is not None:
                ch = mesh.convex_hull
                if ch.is_volume:
                    convex_vol = float(ch.volume)
                else:
                    # use mesh volume if available, else fall back to solid volume
                    convex_vol = float(mesh.volume or vol)
        except Exception as e:
            mesh_error = f"CONVEX_HULL_FAILED: {e.__class__.__name__}"

        # ---------- feature extraction: holes (inner cylinders) ----------
        holes: List[Dict[str, float]] = []
        exp2 = TopExp_Explorer(shape, TopAbs_FACE)
        while exp2.More():
            face = exp2.Current()
            try:
                surf = BRepAdaptor_Surface(face, True)
                if surf.GetType() == GeomAbs_Cylinder:
                    cyl = surf.Cylinder()
                    radius = float(cyl.Radius())
                    umin, umax, vmin, vmax = breptools_UVBounds(face)
                    depth = abs(float(vmax - vmin))
                    is_inner = (face.Orientation() == TopAbs_REVERSED)
                    if is_inner and radius > 0 and depth > 0:
                        holes.append({"diameter_mm": 2.0 * radius, "depth_mm": depth})
            except Exception:
                # ignore per-face issues
                pass
            exp2.Next()

        # ---------- error summary ----------
        err = None
        if vol <= 0.0:
            err = "NON_SOLID_OR_OPEN_GEOMETRY"
        if mesh_error and not err:
            err = mesh_error  # only surface hull error if solid volume is OK

        return GeomOut(
            bbox_mm=bbox,
            part_volume_mm3=vol,
            convex_hull_volume_mm3=convex_vol,
            surface_area_mm2=area,
            holes=holes,
            feature_counts={"hole": len(holes)},
            error=err,
        )

    except Exception as e:
        # Only truly catastrophic issues should land here.
        traceback.print_exc()
        return GeomOut(
            bbox_mm=[0, 0, 0],
            part_volume_mm3=0.0,
            convex_hull_volume_mm3=0.0,
            surface_area_mm2=0.0,
            holes=[],
            feature_counts={"hole": 0},
            error=f"UNHANDLED_EXCEPTION: {e.__class__.__name__}",
        )
    finally:
        try:
            os.remove(tmp_path)
        except Exception:
            pass



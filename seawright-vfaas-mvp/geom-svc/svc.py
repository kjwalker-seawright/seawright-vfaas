from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
from OCC.Core.STEPControl import STEPControl_Reader
from OCC.Core.IFSelect import IFSelect_RetDone
from OCC.Core.BRepBndLib import brepbndlib_Add
from OCC.Core.Bnd import Bnd_Box
from OCC.Core.GProp import GProp_GProps
from OCC.Core.BRepGProp import brepgprop_VolumeProperties
from OCC.Core.TopExp import TopExp_Explorer
from OCC.Core.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCC.Core.BRepAdaptor import BRepAdaptor_Surface
from OCC.Core.GeomAbs import GeomAbs_Cylinder
from OCC.Core.BRepTools import breptools_UVBounds
import tempfile, os

app = FastAPI(title="STEP Geometry Svc", version="0.1.0")

@app.get("/health")
async def health():
    # If the server is running, OCC modules imported, we’re OK.
    return {"ok": True}


class GeomOut(BaseModel):
    bbox_mm: list[float]
    part_volume_mm3: float
    convex_hull_volume_mm3: float
    holes: list[dict] = []
    feature_counts: dict = {}

@app.post("/analyze", response_model=GeomOut)
async def analyze(file: UploadFile = File(...)):
    data = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".step") as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        reader = STEPControl_Reader()
        if reader.ReadFile(tmp_path) != IFSelect_RetDone:
            return {
                "bbox_mm":[0,0,0],
                "part_volume_mm3":0.0,
                "convex_hull_volume_mm3":0.0,
                "holes": [],
                "feature_counts": {"hole": 0},
            }
        reader.TransferRoots()
        shape = reader.OneShape()

        # bbox
        box = Bnd_Box()
        brepbndlib_Add(shape, box)
        xmin, ymin, zmin, xmax, ymax, zmax = box.Get()
        bbox = [xmax - xmin, ymax - ymin, zmax - zmin]

        # volume (assumes mm)
        props = GProp_GProps()
        brepgprop_VolumeProperties(shape, props)
        vol = float(props.Mass())

        # --- Hole extraction (v0) -----------------------------------------
        # Heuristic: treat cylindrical faces with REVERSED orientation
        # as inner surfaces (holes). Depth is approximated by V-param span.
        holes = []
        exp = TopExp_Explorer(shape, TopAbs_FACE)
        while exp.More():
            face = exp.Current()
            surf = BRepAdaptor_Surface(face, True)
            if surf.GetType() == GeomAbs_Cylinder:
                cyl = surf.Cylinder()
                radius = float(cyl.Radius())           # mm
                # Parametric bounds (U,V). For cylinders, V corresponds to axis direction.
                umin, umax, vmin, vmax = breptools_UVBounds(face)
                depth = abs(float(vmax - vmin))        # mm (approx)
                # Orientation heuristic: REVERSED tends to be inner (hole) more often
                is_inner = (face.Orientation() == TopAbs_REVERSED)
                if is_inner and radius > 0 and depth > 0:
                    holes.append({
                        "diameter_mm": 2.0 * radius,
                        "depth_mm": depth
                    })
            exp.Next()
        feature_counts = {"hole": len(holes)}

        return {
            "bbox_mm": bbox,
            "part_volume_mm3": vol,
            "convex_hull_volume_mm3": vol,  # (convex hull TBD in future)
            "holes": holes,
            "feature_counts": feature_counts,
        }
    finally:
        try: os.remove(tmp_path)
        except: pass

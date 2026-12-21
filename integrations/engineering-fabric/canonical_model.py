#!/usr/bin/env python3
"""Canonical TSM engineering model validation and lossless adapter packaging.

No coordinate transformation, unit conversion, geometry rewrite, or authority
promotion occurs here. Adapters receive verified copies plus an immutable receipt.
"""
from __future__ import annotations
import argparse, hashlib, json, shutil
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "TSM-CanonicalEngineeringModel-1.0"
TARGETS = {
 "blender":{"formats":{".glb",".gltf",".obj",".fbx",".geojson",".tif",".tiff"},"role":"procedural-terrain-and-geometry","native":"Blender bpy / glTF import"},
 "unity":{"formats":{".glb",".gltf",".fbx",".geojson",".tif",".tiff",".json"},"role":"interactive-visualization","native":"Unity Editor C# / Unity CLI"},
 "unreal":{"formats":{".glb",".gltf",".fbx",".geojson",".tif",".tiff",".json",".usd",".usda",".usdc"},"role":"high-fidelity-simulation","native":"Unreal Editor Python / BuildGraph"},
 "twinmotion":{"formats":{".glb",".gltf",".fbx",".ifc",".udatasmith",".tif",".tiff"},"role":"architectural-visualization","native":"Datasmith / IFC / glTF handoff"},
 "mapbox":{"formats":{".geojson",".json",".pmtiles",".mbtiles",".tif",".tiff"},"role":"geospatial-web-delivery","native":"Mapbox GL JS / GeoJSON / raster or vector tiles"},
 "natron":{"formats":{".exr",".png",".tif",".tiff",".jpg",".jpeg",".mov",".mp4",".json"},"role":"compositing-and-presentation","native":"Natron project / image-sequence handoff"}
}

def canonical_json(value: Any) -> bytes:
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")

def sha256_file(path: Path) -> str:
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""): digest.update(block)
    return digest.hexdigest()

def required(value: dict[str,Any], key: str, parent: str) -> Any:
    if key not in value: raise ValueError(f"{parent}.{key} is required")
    return value[key]

def validate_model(model: dict[str,Any], model_root: Path, verify_assets: bool=True) -> list[dict[str,str]]:
    if not isinstance(model,dict) or model.get("schemaVersion")!=SCHEMA_VERSION:
        raise ValueError(f"schemaVersion must be {SCHEMA_VERSION}")
    identity=required(model,"model","root")
    for key in ("id","version","createdAt","status"): required(identity,key,"model")
    if identity["status"] not in {"screening","engineering-review","accepted","superseded"}: raise ValueError("unsupported model status")
    spatial=required(model,"spatialReference","root")
    for key in ("horizontalCrs","axisOrder","coordinateEpoch"): required(spatial,key,"spatialReference")
    if spatial["coordinateEpoch"] is not None and not isinstance(spatial["coordinateEpoch"],(int,float)): raise ValueError("coordinateEpoch must be numeric or null")
    units=required(model,"units","root")
    for key in ("internalSystem","length","elevation","area","volume","time"): required(units,key,"units")
    assets=required(model,"assets","root")
    if not isinstance(assets,list) or not assets: raise ValueError("assets must be a non-empty array")
    seen=set(); verified=[]
    for index,asset in enumerate(assets):
        if not isinstance(asset,dict): raise ValueError(f"assets[{index}] must be an object")
        for key in ("id","role","path","mediaType","sha256","authorityClass","coordinateSpace","unit"): required(asset,key,f"assets[{index}]")
        if asset["id"] in seen: raise ValueError(f"duplicate asset id: {asset['id']}")
        seen.add(asset["id"])
        relative=Path(asset["path"])
        if relative.is_absolute() or ".." in relative.parts: raise ValueError(f"asset path escapes model root: {asset['path']}")
        path=(model_root/relative).resolve(); root=model_root.resolve()
        if root not in path.parents: raise ValueError(f"asset path escapes model root: {asset['path']}")
        if verify_assets:
            if not path.is_file(): raise FileNotFoundError(f"asset not found: {asset['path']}")
            actual=sha256_file(path)
            if actual!=asset["sha256"]: raise ValueError(f"SHA-256 mismatch for {asset['id']}: expected {asset['sha256']}, got {actual}")
        verified.append({"id":str(asset["id"]),"path":relative.as_posix(),"sha256":str(asset["sha256"])})
    provenance=required(model,"provenance","root")
    for key in ("sources","transformations"):
        if not isinstance(required(provenance,key,"provenance"),list): raise ValueError(f"provenance.{key} must be an array")
    if not isinstance(required(model,"solverEvidence","root"),list): raise ValueError("solverEvidence must be an array")
    return verified

def check_target_asset(target: str, asset: dict[str,Any]) -> None:
    suffix=Path(asset["path"]).suffix.lower()
    if suffix not in TARGETS[target]["formats"]: raise ValueError(f"{target} adapter does not accept {suffix or 'extensionless'} asset {asset['id']}")
    if target=="mapbox" and suffix==".geojson":
        if str(asset["coordinateSpace"]).upper() not in {"OGC:CRS84","EPSG:4326"}:
            raise ValueError("Mapbox GeoJSON export requires explicitly declared WGS84 longitude/latitude coordinates; no implicit reprojection is permitted")
        if asset["unit"] not in {"degree","degrees","angular-degree"}: raise ValueError("Mapbox GeoJSON coordinates must declare angular degree units")

def export_adapter(model_path: Path, target: str, output_dir: Path) -> dict[str,Any]:
    if target not in TARGETS: raise ValueError(f"unsupported adapter target: {target}")
    model_path=model_path.resolve(); model=json.loads(model_path.read_text(encoding="utf-8")); source_root=model_path.parent
    validate_model(model,source_root,True)
    for asset in model["assets"]: check_target_asset(target,asset)
    if target=="mapbox" and any(Path(asset["path"]).suffix.lower()==".geojson" for asset in model["assets"]):
        if str(model["spatialReference"]["horizontalCrs"]).upper() not in {"EPSG:4326","OGC:CRS84"}:
            raise ValueError("Mapbox GeoJSON requires WGS84 geographic coordinates; reproject upstream with recorded transformation evidence")
        if model["spatialReference"]["axisOrder"]!="longitude-latitude":
            raise ValueError("Mapbox GeoJSON requires longitude-latitude axis order (RFC 7946)")
    output_dir=output_dir.resolve()
    if output_dir==source_root or source_root in output_dir.parents: raise ValueError("adapter output must not be inside the canonical model directory")
    output_dir.mkdir(parents=True,exist_ok=True); asset_dir=output_dir/"assets"; asset_dir.mkdir(exist_ok=True)
    copied=[]
    for asset in model["assets"]:
        source=(source_root/asset["path"]).resolve(); destination=asset_dir/Path(asset["path"]).name
        if destination.exists() and sha256_file(destination)!=asset["sha256"]: raise ValueError(f"destination collision for asset {asset['id']}")
        if not destination.exists(): shutil.copy2(source,destination)
        copied.append({**asset,"packagePath":f"assets/{destination.name}"})
    receipt={
      "schemaVersion":"TSM-AdapterReceipt-1.0","target":target,"adapterRole":TARGETS[target]["role"],"nativeInterface":TARGETS[target]["native"],
      "modelId":model["model"]["id"],"modelVersion":model["model"]["version"],"modelStatus":model["model"]["status"],
      "spatialReference":model["spatialReference"],"units":model["units"],"assets":copied,
      "provenance":model["provenance"],"solverEvidence":model["solverEvidence"],
      "authorityPolicy":{"canonicalModelRemainsAuthoritative":True,"adapterMayMutateCanonicalModel":False,"implicitReprojection":False,"implicitUnitConversion":False,"engineeringAcceptanceGranted":False},
      "createdAt":datetime.now().astimezone().isoformat(),"canonicalModelSha256":hashlib.sha256(canonical_json(model)).hexdigest()
    }
    (output_dir/"tsm-adapter-receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return receipt

def main() -> int:
    parser=argparse.ArgumentParser(description="Validate or package a canonical TSM engineering model for an application adapter.")
    sub=parser.add_subparsers(dest="command",required=True)
    validate=sub.add_parser("validate"); validate.add_argument("model",type=Path)
    export=sub.add_parser("export"); export.add_argument("model",type=Path); export.add_argument("--target",choices=sorted(TARGETS),required=True); export.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.command=="validate":
        model=json.loads(args.model.read_text(encoding="utf-8")); checked=validate_model(model,args.model.resolve().parent)
        print(json.dumps({"status":"valid","modelId":model["model"]["id"],"modelVersion":model["model"]["version"],"verifiedAssets":checked},indent=2))
    else:
        receipt=export_adapter(args.model,args.target,args.output)
        print(json.dumps({"status":"exported","target":args.target,"modelId":receipt["modelId"],"modelVersion":receipt["modelVersion"],"receipt":str(args.output.resolve()/"tsm-adapter-receipt.json")},indent=2))
    return 0

if __name__=="__main__": raise SystemExit(main())

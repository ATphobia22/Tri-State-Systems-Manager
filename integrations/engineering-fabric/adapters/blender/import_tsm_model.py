"""Run with Blender background Python and a verified TSM adapter receipt."""
import argparse, hashlib, json, sys
from pathlib import Path
import bpy

def main():
    values=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    parser=argparse.ArgumentParser()
    parser.add_argument("--receipt",required=True)
    args=parser.parse_args(values)
    receipt_path=Path(args.receipt).resolve()
    receipt=json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("schemaVersion")!="TSM-AdapterReceipt-1.0" or receipt.get("target")!="blender":
        raise ValueError("expected a TSM Blender adapter receipt")
    imported=[]
    for asset in receipt["assets"]:
        path=(receipt_path.parent/asset["packagePath"]).resolve()
        if hashlib.sha256(path.read_bytes()).hexdigest()!=asset["sha256"]:
            raise ValueError("asset SHA-256 mismatch: "+asset["id"])
        if path.suffix.lower() in {".glb",".gltf"}:
            bpy.ops.import_scene.gltf(filepath=str(path))
            imported.append(asset["id"])
    scene=bpy.context.scene
    scene["tsm_model_id"]=receipt["modelId"]
    scene["tsm_model_version"]=receipt["modelVersion"]
    scene["tsm_horizontal_crs"]=receipt["spatialReference"]["horizontalCrs"]
    scene["tsm_vertical_datum"]=receipt["spatialReference"].get("verticalDatum") or ""
    scene["tsm_units_json"]=json.dumps(receipt["units"],sort_keys=True)
    scene["tsm_source_receipt"]=str(receipt_path)
    print(json.dumps({"status":"imported","modelId":receipt["modelId"],"version":receipt["modelVersion"],"assets":imported}))
if __name__=="__main__": main()

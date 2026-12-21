"""Unreal Editor Python entry point for a verified TSM adapter receipt."""
import hashlib, json
from pathlib import Path
import unreal

def import_tsm_receipt(receipt_path: str, destination: str = "/Game/TSM/Imported"):
    receipt_file=Path(receipt_path).resolve()
    receipt=json.loads(receipt_file.read_text(encoding="utf-8"))
    if receipt.get("schemaVersion")!="TSM-AdapterReceipt-1.0" or receipt.get("target")!="unreal":
        raise ValueError("expected a TSM Unreal adapter receipt")
    task=unreal.AssetImportTask()
    task.automated=True
    task.save=True
    task.destination_path=destination
    imported=[]
    for asset in receipt["assets"]:
        source=(receipt_file.parent/asset["packagePath"]).resolve()
        if hashlib.sha256(source.read_bytes()).hexdigest()!=asset["sha256"]:
            raise ValueError("asset SHA-256 mismatch: "+asset["id"])
        if source.suffix.lower() not in {".glb",".gltf",".fbx"}: continue
        task.filename=str(source)
        task.destination_name=source.stem
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        imported.extend(task.imported_object_paths)
    unreal.log("TSM model %s version %s imported assets: %s"%(receipt["modelId"],receipt["modelVersion"],imported))
    return imported

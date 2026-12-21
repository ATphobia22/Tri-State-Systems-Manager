using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using UnityEditor;
using UnityEngine;

namespace TSM.EngineeringFabric
{
    [Serializable] public sealed class TSMAdapterAsset
    {
        public string id;
        public string role;
        public string packagePath;
        public string sha256;
        public string coordinateSpace;
        public string unit;
        public string authorityClass;
    }

    [Serializable] public sealed class TSMSpatialReference
    {
        public string horizontalCrs;
        public string verticalDatum;
        public string axisOrder;
    }

    [Serializable] public sealed class TSMAdapterReceipt
    {
        public string schemaVersion;
        public string target;
        public string modelId;
        public string modelVersion;
        public TSMSpatialReference spatialReference;
        public TSMAdapterAsset[] assets;
    }

    public static class TSMCanonicalImport
    {
        [MenuItem("TSM/Engineering Fabric/Import Verified Adapter Receipt")]
        public static void ImportSelectedReceipt()
        {
            string receiptPath=EditorUtility.OpenFilePanel("Select TSM Unity Adapter Receipt","","json");
            if(string.IsNullOrWhiteSpace(receiptPath)) return;
            TSMAdapterReceipt receipt=JsonUtility.FromJson<TSMAdapterReceipt>(File.ReadAllText(receiptPath));
            if(receipt==null||receipt.schemaVersion!="TSM-AdapterReceipt-1.0"||receipt.target!="unity")
                throw new InvalidDataException("Invalid TSM Unity adapter receipt.");
            if(receipt.spatialReference==null||string.IsNullOrWhiteSpace(receipt.spatialReference.horizontalCrs))
                throw new InvalidDataException("Receipt is missing horizontal CRS metadata.");
            string packageRoot=Path.GetDirectoryName(Path.GetFullPath(receiptPath));
            foreach(TSMAdapterAsset asset in receipt.assets??Array.Empty<TSMAdapterAsset>())
            {
                string source=Path.GetFullPath(Path.Combine(packageRoot,asset.packagePath.Replace('/',Path.DirectorySeparatorChar)));
                if(!source.StartsWith(packageRoot+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)||!File.Exists(source))
                    throw new InvalidDataException("Asset path escapes package or file is missing: "+asset.id);
                using(SHA256 sha=SHA256.Create())
                using(FileStream stream=File.OpenRead(source))
                {
                    string actual=BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
                    if(!string.Equals(actual,asset.sha256,StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Asset SHA-256 mismatch: "+asset.id);
                }
                string extension=Path.GetExtension(source).ToLowerInvariant();
                if(!new[]{".glb",".gltf",".fbx",".geojson",".tif",".tiff"}.Contains(extension)) continue;
                string target="Assets/TSM/"+receipt.modelId+"/"+Path.GetFileName(source);
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                File.Copy(source,target,true);
            }
            AssetDatabase.Refresh();
            Debug.Log("Imported TSM model "+receipt.modelId+" version "+receipt.modelVersion+
                " CRS "+receipt.spatialReference.horizontalCrs+". Canonical engineering authority remains in TSM.");
        }
    }
}

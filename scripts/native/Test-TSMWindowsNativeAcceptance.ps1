#requires -Version 5.1
[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$EvidenceDirectory,
  [string]$OutputReceipt = "$PSScriptRoot\..\..\dist\windows-native-acceptance.json",
  [switch]$RequireAllRoundTrips
)
$ErrorActionPreference="Stop"
$repoRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\.."))
$evidenceRoot=[IO.Path]::GetFullPath($EvidenceDirectory)
if(-not (Test-Path -LiteralPath $evidenceRoot -PathType Container)){throw "EvidenceDirectory does not exist: $evidenceRoot"}
$required=@("blender","unity","unreal","twinmotion","mapbox","natron")
$rows=@()
$baseline=$null
foreach($name in $required){
  $receiptPath=Join-Path $evidenceRoot "$name.roundtrip.json"
  if(-not (Test-Path -LiteralPath $receiptPath -PathType Leaf)){
    $rows+=@{adapter=$name;status="MISSING_EVIDENCE";receipt=$null}
    continue
  }
  $r=Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
  foreach($field in @("schemaVersion","adapter","modelId","modelVersion","canonicalModelSha256","sourceAssetPath","sourceAssetSha256","importedAssetPath","importedAssetSha256","exportedAssetPath","exportedAssetSha256","horizontalCrs","verticalDatum","axisOrder","units","provenanceDigest","solverEvidenceDigest","applicationName","applicationVersion","geometryCheckStatus","metadataCheckStatus","coordinateCheckStatus","unitsCheckStatus","provenanceCheckStatus","solverEvidenceCheckStatus","roundTripStatus","operatorOrAutomationIdentity","testedAtUtc")){
    if($null -eq $r.$field -or [string]::IsNullOrWhiteSpace([string]$r.$field)){throw "$name receipt missing required field: $field"}
  }
  if($r.schemaVersion -ne "TSM-NativeRoundTrip-1.0"){throw "$name receipt schema mismatch"}
  if($r.adapter -ne $name){throw "$name receipt adapter mismatch"}
  foreach($hashField in @("canonicalModelSha256","sourceAssetSha256","importedAssetSha256","exportedAssetSha256","provenanceDigest","solverEvidenceDigest")){
    if([string]$r.$hashField -notmatch '^[a-fA-F0-9]{64}$'){throw "$name receipt has invalid $hashField"}
  }
  foreach($check in @("geometryCheckStatus","metadataCheckStatus","coordinateCheckStatus","unitsCheckStatus","provenanceCheckStatus","solverEvidenceCheckStatus")){
    if($r.$check -ne "PASS"){throw "$name failed $check"}
  }
  foreach($assetField in @("sourceAssetPath","importedAssetPath","exportedAssetPath")){
    $relative=[string]$r.$assetField
    if([IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)'){throw "$name has unsafe artifact path: $relative"}
    $absolute=[IO.Path]::GetFullPath((Join-Path $evidenceRoot $relative))
    if(-not $absolute.StartsWith($evidenceRoot+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)){throw "$name artifact path escapes evidence directory"}
    if(-not (Test-Path -LiteralPath $absolute -PathType Leaf)){throw "$name artifact missing: $relative"}
    $hashField=if($assetField -eq "sourceAssetPath"){"sourceAssetSha256"}elseif($assetField -eq "importedAssetPath"){"importedAssetSha256"}else{"exportedAssetSha256"}
    $actual=(Get-FileHash -LiteralPath $absolute -Algorithm SHA256).Hash.ToLowerInvariant()
    if($actual -cne ([string]$r.$hashField).ToLowerInvariant()){throw "$name artifact hash mismatch: $relative"}
  }
  $identity=[ordered]@{
    modelId=[string]$r.modelId
    modelVersion=[string]$r.modelVersion
    canonicalModelSha256=[string]$r.canonicalModelSha256
    horizontalCrs=[string]$r.horizontalCrs
    verticalDatum=[string]$r.verticalDatum
    axisOrder=[string]$r.axisOrder
    units=($r.units | ConvertTo-Json -Depth 20 -Compress)
    provenanceDigest=[string]$r.provenanceDigest
    solverEvidenceDigest=[string]$r.solverEvidenceDigest
  }
  if($null -eq $baseline){$baseline=$identity}
  else {
    foreach($key in $identity.Keys){
      if([string]$identity[$key] -cne [string]$baseline[$key]){throw "$name model identity drift: $key differs from the first adapter receipt"}
    }
  }
  if($r.roundTripStatus -ne "PASS"){throw "$name native round-trip did not pass"}
  $rows+=@{adapter=$name;status="PASS";receipt=(Split-Path -Leaf $receiptPath);modelId=$r.modelId;modelVersion=$r.modelVersion;applicationVersion=$r.applicationVersion}
}
$passed=@($rows|Where-Object status -eq "PASS").Count
$overall=if($passed -eq 6){"PASS"}else{"BLOCKED"}
$receipt=[ordered]@{
 schemaVersion="TSM-WindowsNativeAcceptance-1.0"
 repository="ATphobia22/Tri-State-Systems-Manager"
 gitCommit=(git -C $repoRoot rev-parse HEAD)
 generatedAtUtc=(Get-Date).ToUniversalTime().ToString("o")
 canonicalModelSha256=$baseline.canonicalModelSha256
 canonicalModelId=$baseline.modelId
 canonicalModelVersion=$baseline.modelVersion
 operatingSystem=[Environment]::OSVersion.VersionString
 architecture=[Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
 adapterCount=6
 passed=$passed
 overallStatus=$overall
 canonicalModelPolicy="one canonical engineering model; presentation adapters cannot confer engineering acceptance"
 adapters=$rows
}
$parent=Split-Path -Parent $OutputReceipt
New-Item -ItemType Directory -Force -Path $parent | Out-Null
$receipt | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $OutputReceipt -Encoding utf8
Write-Output ($receipt | ConvertTo-Json -Depth 10)
if($RequireAllRoundTrips -and $overall -ne "PASS"){throw "Native acceptance blocked: $passed/6 adapter round-trip receipts passed."}

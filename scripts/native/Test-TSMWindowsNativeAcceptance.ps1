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
foreach($name in $required){
  $receiptPath=Join-Path $evidenceRoot "$name.roundtrip.json"
  if(-not (Test-Path -LiteralPath $receiptPath -PathType Leaf)){
    $rows+=@{adapter=$name;status="MISSING_EVIDENCE";receipt=$null}
    continue
  }
  $r=Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
  foreach($field in @("schemaVersion","adapter","modelId","modelVersion","sourceAssetSha256","importedAssetSha256","exportedAssetSha256","horizontalCrs","verticalDatum","axisOrder","units","provenanceDigest","solverEvidenceDigest","applicationName","applicationVersion","roundTripStatus","operatorOrAutomationIdentity","testedAtUtc")){
    if($null -eq $r.$field -or [string]::IsNullOrWhiteSpace([string]$r.$field)){throw "$name receipt missing required field: $field"}
  }
  if($r.schemaVersion -ne "TSM-NativeRoundTrip-1.0"){throw "$name receipt schema mismatch"}
  if($r.adapter -ne $name){throw "$name receipt adapter mismatch"}
  foreach($hashField in @("sourceAssetSha256","importedAssetSha256","exportedAssetSha256","provenanceDigest","solverEvidenceDigest")){
    if([string]$r.$hashField -notmatch '^[a-fA-F0-9]{64}$'){throw "$name receipt has invalid $hashField"}
  }
  if($r.roundTripStatus -ne "PASS"){throw "$name native round-trip did not pass"}
  if($r.importedAssetSha256 -ne $r.sourceAssetSha256){throw "$name import evidence does not bind to source hash"}
  $rows+=@{adapter=$name;status="PASS";receipt=(Split-Path -Leaf $receiptPath);modelId=$r.modelId;modelVersion=$r.modelVersion;applicationVersion=$r.applicationVersion}
}
$passed=@($rows|Where-Object status -eq "PASS").Count
$overall=if($passed -eq 6){"PASS"}else{"BLOCKED"}
$receipt=[ordered]@{
 schemaVersion="TSM-WindowsNativeAcceptance-1.0"
 repository="ATphobia22/Tri-State-Systems-Manager"
 gitCommit=(git -C $repoRoot rev-parse HEAD)
 generatedAtUtc=(Get-Date).ToUniversalTime().ToString("o")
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

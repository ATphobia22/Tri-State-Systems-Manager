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
  $testedAt=[DateTimeOffset]::MinValue
  if(-not [DateTimeOffset]::TryParse([string]$r.testedAtUtc,[Globalization.CultureInfo]::InvariantCulture,[Globalization.DateTimeStyles]::RoundtripKind,[ref]$testedAt)){throw "$name receipt testedAtUtc is not a valid ISO-8601 timestamp"}
  if($testedAt.Offset -ne [TimeSpan]::Zero){throw "$name receipt testedAtUtc must be UTC"}
  if($r.units -isnot [System.Management.Automation.PSCustomObject] -and $r.units -isnot [System.Collections.IDictionary]){throw "$name receipt units must be a JSON object"}
  if(@($r.units.PSObject.Properties).Count -eq 0 -and $r.units -isnot [System.Collections.IDictionary]){throw "$name receipt units must not be empty"}
  foreach($hashField in @("canonicalModelSha256","sourceAssetSha256","importedAssetSha256","exportedAssetSha256","provenanceDigest","solverEvidenceDigest")){
    if([string]$r.$hashField -notmatch '^[a-fA-F0-9]{64}$'){throw "$name receipt has invalid $hashField"}
  }
  foreach($check in @("geometryCheckStatus","metadataCheckStatus","coordinateCheckStatus","unitsCheckStatus","provenanceCheckStatus","solverEvidenceCheckStatus")){
    if($r.$check -ne "PASS"){throw "$name failed $check"}
  }
  foreach($assetField in @("sourceAssetPath","importedAssetPath","exportedAssetPath")){
    $relative=[string]$r.$assetField
    if([IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)'){throw "$name has unsafe artifact path: $relative"}
    if([string]::IsNullOrWhiteSpace($relative) -or $relative.Contains(':') -or $relative -match '[\x00-\x1f]'){throw "$name has invalid artifact path"}
    $segments=$relative -split '[\\/]'
    if(@($segments | Where-Object { $_ -eq '' -or $_ -eq '.' -or $_ -eq '..' }).Count -gt 0){throw "$name has unsafe artifact path segment: $relative"}
    $absolute=[IO.Path]::GetFullPath((Join-Path $evidenceRoot $relative))
    $rootPrefix=$evidenceRoot.TrimEnd([IO.Path]::DirectorySeparatorChar,[IO.Path]::AltDirectorySeparatorChar)+[IO.Path]::DirectorySeparatorChar
    if(-not $absolute.StartsWith($rootPrefix,[StringComparison]::OrdinalIgnoreCase)){throw "$name artifact path escapes evidence directory"}
    $probe=$evidenceRoot
    while(-not [string]::IsNullOrWhiteSpace($probe)){
      if(Test-Path -LiteralPath $probe){
        $ancestor=Get-Item -LiteralPath $probe -Force
        if(($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0){throw "Evidence path traverses a reparse point: $probe"}
      }
      $parent=[IO.Directory]::GetParent($probe)
      if($null -eq $parent -or $parent.FullName -eq $probe){break}
      $probe=$parent.FullName
    }
    $cursor=$evidenceRoot
    foreach($segment in $segments){
      $cursor=Join-Path $cursor $segment
      if(-not (Test-Path -LiteralPath $cursor)){throw "$name artifact missing: $relative"}
      $item=Get-Item -LiteralPath $cursor -Force
      if(($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0){throw "$name artifact traverses a reparse point: $cursor"}
    }
    if(-not (Test-Path -LiteralPath $absolute -PathType Leaf)){throw "$name artifact missing or not a file: $relative"}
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
$hasBaseline=($null -ne $baseline)
if(-not $hasBaseline -and $RequireAllRoundTrips){$overall="BLOCKED"}
$receipt=[ordered]@{
 schemaVersion="TSM-WindowsNativeAcceptance-1.0"
 repository="ATphobia22/Tri-State-Systems-Manager"
 gitCommit=(git -C $repoRoot rev-parse HEAD)
 generatedAtUtc=(Get-Date).ToUniversalTime().ToString("o")
 canonicalModelSha256=$(if($hasBaseline){$baseline.canonicalModelSha256}else{$null})
 canonicalModelId=$(if($hasBaseline){$baseline.modelId}else{$null})
 canonicalModelVersion=$(if($hasBaseline){$baseline.modelVersion}else{$null})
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
if(-not $hasBaseline){throw "Native acceptance blocked: no adapter receipt supplied a canonical model baseline; $passed/6 adapter receipts passed."}
if($RequireAllRoundTrips -and $overall -ne "PASS"){throw "Native acceptance blocked: $passed/6 adapter round-trip receipts passed."}

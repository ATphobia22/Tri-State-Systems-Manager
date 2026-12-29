[CmdletBinding()]
param(
  [string]$OutRoot=".\\data\\regional\\boundaries",
  [ValidateSet("community-six","engineering-eight","combined-nine")]
  [string]$Scope="engineering-eight"
)
$ErrorActionPreference = "Stop"

$base = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/1/query"
$service = "State_County"
$layerId = 1
$sourceVintage = "Current"
$boundaryAnnexationSurvey = "2027 BAS"

$counties = @(
  @{state="IN";fips="18129";geoid="18129";name="posey"},
  @{state="IN";fips="18163";geoid="18163";name="vanderburgh"},
  @{state="IN";fips="18051";geoid="18051";name="gibson"},
  @{state="IN";fips="18173";geoid="18173";name="warrick"},
  @{state="IL";fips="17193";geoid="17193";name="white"},
  @{state="IL";fips="17059";geoid="17059";name="gallatin"},
  @{state="KY";fips="21101";geoid="21101";name="henderson"},
  @{state="KY";fips="21225";geoid="21225";name="union"},
  @{state="IL";fips="17185";geoid="17185";name="wabash"}
)
$scopeFips = switch ($Scope) {
  "community-six" { @("18129","21101","21225","17193","17185","17059") }
  "engineering-eight" { @("18129","18163","18051","18173","17193","17059","21101","21225") }
  "combined-nine" { @("18129","21101","21225","17193","17185","17059","18163","18051","18173") }
}
$counties = @($counties | Where-Object { $_.fips -in $scopeFips })
if ($counties.Count -ne $scopeFips.Count) {
  throw "County scope selection is incomplete"
}
Write-Host "TIGERWEB_SOURCE=$service layer=$layerId vintage=$sourceVintage BAS=$boundaryAnnexationSurvey scope=$Scope counties=$($counties.Count)"

New-Item -ItemType Directory -Force -Path $OutRoot | Out-Null
foreach ($county in $counties) {
  $outputPath = Join-Path $OutRoot "$($county.state.ToLowerInvariant())-$($county.fips)-$($county.name).geojson"
  $where = "GEOID='$($county.geoid)'"
  $query = @{
    where = $where
    outFields = "*"
    returnGeometry = "true"
    outSR = "4326"
    resultRecordCount = "1"
    f = "geojson"
  }
  $response = Invoke-RestMethod -Uri $base -Method Get -Body $query
  if ($null -ne $response.error) {
    throw "TIGERweb query failed for $($county.name), $($county.state): $($response.error.message)"
  }
  if ($null -eq $response.features -or @($response.features).Count -ne 1) {
    throw "Boundary validation failed for $($county.name), $($county.state): expected exactly one feature"
  }
  $feature = $response.features[0]
  if ($null -eq $feature.properties -or [string]$feature.properties.GEOID -ne $county.geoid) {
    throw "Boundary GEOID mismatch for $($county.name), $($county.state): expected $($county.geoid)"
  }
  if ($null -eq $feature.geometry -or @("Polygon","MultiPolygon") -notcontains [string]$feature.geometry.type) {
    throw "Boundary geometry invalid for $($county.name), $($county.state): expected Polygon or MultiPolygon"
  }

  $response | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath $outputPath -Encoding utf8
  $fileInfo = Get-Item -LiteralPath $outputPath
  if ($fileInfo.Length -le 0) {
    throw "Zero-byte boundary: $outputPath"
  }
  $sha256 = (Get-FileHash -LiteralPath $outputPath -Algorithm SHA256).Hash.ToLowerInvariant()
  $retrievedUtc = (Get-Date).ToUniversalTime().ToString("o")
  $receipt = [ordered]@{
    schema = "tsm.census.tigerweb-boundary-receipt.v1"
    authority = "U.S. Census Bureau"
    source = "TIGERweb Current State_County MapServer"
    service = $service
    layer_id = $layerId
    layer_name = "Counties"
    source_vintage = $sourceVintage
    boundary_annexation_survey = $boundaryAnnexationSurvey
    source_url = $base
    query = @{ where = $where; outFields = "*"; returnGeometry = $true; outSR = 4326; format = "geojson" }
    retrieved_utc = $retrievedUtc
    state_abbreviation = $county.state
    state_fips = $county.geoid.Substring(0,2)
    county_fips = $county.geoid.Substring(2,3)
    county_geoid = $county.geoid
    output_crs = "EPSG:4326"
    media_type = "application/geo+json"
    feature_count = 1
    sha256 = $sha256
    output_file = [IO.Path]::GetFileName($outputPath)
    status = "SOURCE_POLYGON_ACQUIRED_NOT_A_SURVEY_OR_HYDRAULIC_VALIDATION"
  }
  $receiptPath = "$outputPath.manifest.json"
  $receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath -Encoding utf8
  if ((Get-Item -LiteralPath $receiptPath).Length -le 0) {
    throw "Zero-byte source receipt: $receiptPath"
  }
  Write-Host "Exact TIGERweb Current boundary acquired: $($county.state) $($county.geoid) SHA256 $sha256"
}

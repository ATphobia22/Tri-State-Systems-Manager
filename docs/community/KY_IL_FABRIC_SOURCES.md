# KY / IL Tri-State data fabric (verified)

## Kentucky
- **KyFromAbove** STAC live: Union/Henderson return COPC Phase2 tiles (native EPSG:3089).
  - STAC https://spved5ihrl.execute-api.us-west-2.amazonaws.com/
  - S3 https://kyfromabove.s3.us-west-2.amazonaws.com/
  - Portal https://kyfromabove.ky.gov/
- **USGS EPT**: `USGS_LPC_KY_KYAPED_Area2_2012_LAS_2017` HTTP 200
- **Flood**: KY Flood Hazard Portal + FEMA NFHL layer 28
- **Parcels**: Henderson FeatureServer layer 5; Union PVA public/commercial

## Illinois
- **ILHMP ISGS**: Gallatin LAS 2011/2020 via clearinghouse (no public EPT)
- **USGS EPT**: Wabash District7 HTTP 200; White via Edwards/Wayne candidates
- **Flood**: FEMA NFHL (6/6 county envelopes OK)

## Commands
```bash
bash auto-3d-city-builder/pipeline/refresh_ky_il_fabrics.sh
python3 geodetic_etl/ky_from_above_client.py --fips 21225
python3 geodetic_etl/nfhl_client.py --fips 21101
```

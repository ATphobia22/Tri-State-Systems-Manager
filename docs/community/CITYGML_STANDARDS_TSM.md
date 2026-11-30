# CityGML Standards Binding (TSM)

OGC CityGML 2.0 encoding + 3.0 conceptual model. Public LoD0–2; LoD3 needs MLS/IFC; LoD4 indoor forbidden (publicAllowsIndoor=false).
EPSG:2966 on all engineering envelopes. height_source OBSERVED|DERIVED|UNAVAILABLE.
Pipeline: EPT → DEM/DSM → LoD1/2 → 3DCityDB → 3D Tiles 1.1; optional ifc-to-citygml3.

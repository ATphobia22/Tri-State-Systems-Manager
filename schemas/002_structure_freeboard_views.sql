BEGIN;
CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id
FROM twin.structure;
CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;
COMMIT;

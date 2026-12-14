//! Deterministic Rust/WASM geospatial compute kernel for Tri-State Systems Manager.
//! Licensed under Apache-2.0.

use std::f64::consts::PI;

const WGS84_A: f64 = 6378137.0;
const WGS84_F: f64 = 1.0 / 298.257223563;
const WGS84_E2: f64 = 2.0 * WGS84_F - WGS84_F * WGS84_F;

const GRS80_A: f64 = 6378137.0;
const GRS80_F: f64 = 1.0 / 298.257222101;
const GRS80_E2: f64 = 2.0 * GRS80_F - GRS80_F * GRS80_F;
const GRS80_EP2: f64 = GRS80_E2 / (1.0 - GRS80_E2);

// EPSG:2966 NAD83 / Indiana West (US Survey Feet)
const IN_WEST_LAT0: f64 = 37.5 * PI / 180.0;
const IN_WEST_LON0: f64 = -87.0833333333333 * PI / 180.0;
const IN_WEST_K0: f64 = 0.999966667;
const IN_WEST_FE_M: f64 = 900000.0;
const IN_WEST_FN_M: f64 = 249999.9998984;
const US_SURVEY_FT_PER_M: f64 = 3937.0 / 1200.0;

#[inline]
fn meridional_arc_grs80(phi: f64) -> f64 {
    let m0 = 1.0 - GRS80_E2 / 4.0 - 3.0 * GRS80_E2 * GRS80_E2 / 64.0
        - 5.0 * GRS80_E2 * GRS80_E2 * GRS80_E2 / 256.0;
    let m2 = 3.0 * GRS80_E2 / 8.0
        + 3.0 * GRS80_E2 * GRS80_E2 / 32.0
        + 45.0 * GRS80_E2 * GRS80_E2 * GRS80_E2 / 1024.0;
    let m4 = 15.0 * GRS80_E2 * GRS80_E2 / 256.0
        + 45.0 * GRS80_E2 * GRS80_E2 * GRS80_E2 / 1024.0;
    let m6 = 35.0 * GRS80_E2 * GRS80_E2 * GRS80_E2 / 3072.0;

    GRS80_A
        * (m0 * phi
            - m2 * (2.0 * phi).sin()
            + m4 * (4.0 * phi).sin()
            - m6 * (6.0 * phi).sin())
}

/// Convert WGS84 (lon_deg, lat_deg, height_m) to EPSG:4978 ECEF (x, y, z) meters.
#[no_mangle]
pub extern "C" fn wgs84_to_ecef_x(lon_deg: f64, lat_deg: f64, height_m: f64) -> f64 {
    let lat = lat_deg * PI / 180.0;
    let lon = lon_deg * PI / 180.0;
    let sin_lat = lat.sin();
    let n = WGS84_A / (1.0 - WGS84_E2 * sin_lat * sin_lat).sqrt();
    (n + height_m) * lat.cos() * lon.cos()
}

pub fn wgs84_to_ecef(lon_deg: f64, lat_deg: f64, height_m: f64) -> [f64; 3] {
    let lat = lat_deg * PI / 180.0;
    let lon = lon_deg * PI / 180.0;
    let sin_lat = lat.sin();
    let cos_lat = lat.cos();
    let n = WGS84_A / (1.0 - WGS84_E2 * sin_lat * sin_lat).sqrt();
    [
        (n + height_m) * cos_lat * lon.cos(),
        (n + height_m) * cos_lat * lon.sin(),
        (n * (1.0 - WGS84_E2) + height_m) * sin_lat,
    ]
}

/// Convert EPSG:4978 ECEF (x, y, z) meters to WGS84 (lon_deg, lat_deg, height_m).
pub fn ecef_to_wgs84(x: f64, y: f64, z: f64) -> [f64; 3] {
    let b = WGS84_A * (1.0 - WGS84_F);
    let ep2 = (WGS84_A * WGS84_A - b * b) / (b * b);
    let p = (x * x + y * y).sqrt();
    let theta = (z * WGS84_A).atan2(p * b);
    let sin_t = theta.sin();
    let cos_t = theta.cos();
    let lat = (z + ep2 * b * sin_t * sin_t * sin_t)
        .atan2(p - WGS84_E2 * WGS84_A * cos_t * cos_t * cos_t);
    let lon = y.atan2(x);
    let sin_lat = lat.sin();
    let n = WGS84_A / (1.0 - WGS84_E2 * sin_lat * sin_lat).sqrt();
    let height = p / lat.cos() - n;
    [lon * 180.0 / PI, lat * 180.0 / PI, height]
}

/// Convert WGS84 (lon_deg, lat_deg) to EPSG:2966 Indiana West (easting_ftUS, northing_ftUS).
pub fn wgs84_to_indiana_west_ft(lon_deg: f64, lat_deg: f64) -> [f64; 2] {
    let phi = lat_deg * PI / 180.0;
    let lam = lon_deg * PI / 180.0;
    let sin_phi = phi.sin();
    let cos_phi = phi.cos();
    let tan_phi = phi.tan();
    let n = GRS80_A / (1.0 - GRS80_E2 * sin_phi * sin_phi).sqrt();
    let t = tan_phi * tan_phi;
    let c = GRS80_EP2 * cos_phi * cos_phi;
    let a = (lam - IN_WEST_LON0) * cos_phi;
    let a2 = a * a;
    let a3 = a2 * a;
    let a4 = a2 * a2;
    let a5 = a4 * a;
    let a6 = a4 * a2;

    let x_m = IN_WEST_K0
        * n
        * (a + (1.0 - t + c) * a3 / 6.0
            + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * GRS80_EP2) * a5 / 120.0);
    let m0 = meridional_arc_grs80(IN_WEST_LAT0);
    let m = meridional_arc_grs80(phi);
    let y_m = IN_WEST_K0
        * (m - m0
            + n * tan_phi
                * (a2 / 2.0
                    + (5.0 - t + 9.0 * c + 4.0 * c * c) * a4 / 24.0
                    + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * GRS80_EP2) * a6 / 720.0));

    [
        (IN_WEST_FE_M + x_m) * US_SURVEY_FT_PER_M,
        (IN_WEST_FN_M + y_m) * US_SURVEY_FT_PER_M,
    ]
}

fn perpendicular_distance(pt: [f64; 2], start: [f64; 2], end: [f64; 2]) -> f64 {
    let dx = end[0] - start[0];
    let dy = end[1] - start[1];
    let len_sq = dx * dx + dy * dy;
    if len_sq == 0.0 {
        let px = pt[0] - start[0];
        let py = pt[1] - start[1];
        return (px * px + py * py).sqrt();
    }
    let num = (dy * pt[0] - dx * pt[1] + end[0] * start[1] - end[1] * start[0]).abs();
    num / len_sq.sqrt()
}

/// Ramer-Douglas-Peucker cartographic polyline generalization.
pub fn douglas_peucker_simplify(points: &[[f64; 2]], tolerance: f64) -> Vec<[f64; 2]> {
    if points.len() <= 2 || tolerance <= 0.0 {
        return points.to_vec();
    }
    let mut keep = vec![false; points.len()];
    keep[0] = true;
    keep[points.len() - 1] = true;
    let mut stack = vec![(0usize, points.len() - 1)];

    while let Some((start, end)) = stack.pop() {
        if end <= start + 1 {
            continue;
        }
        let mut max_dist = 0.0;
        let mut max_idx = start;
        for (i, pt) in points.iter().enumerate().take(end).skip(start + 1) {
            let d = perpendicular_distance(*pt, points[start], points[end]);
            if d > max_dist {
                max_dist = d;
                max_idx = i;
            }
        }
        if max_dist > tolerance {
            keep[max_idx] = true;
            stack.push((start, max_idx));
            stack.push((max_idx, end));
        }
    }

    points
        .iter()
        .enumerate()
        .filter_map(|(idx, &pt)| if keep[idx] { Some(pt) } else { None })
        .collect()
}

fn triangle_area(a: [f64; 2], b: [f64; 2], c: [f64; 2]) -> f64 {
    0.5 * ((a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1])).abs())
}

/// Visvalingam-Whyatt effective-area cartographic polyline generalization.
pub fn visvalingam_whyatt_simplify(points: &[[f64; 2]], min_area: f64) -> Vec<[f64; 2]> {
    if points.len() <= 2 || min_area <= 0.0 {
        return points.to_vec();
    }
    let mut pts = points.to_vec();
    loop {
        if pts.len() <= 2 {
            break;
        }
        let mut min_idx = None;
        let mut smallest = f64::INFINITY;
        for i in 1..(pts.len() - 1) {
            let area = triangle_area(pts[i - 1], pts[i], pts[i + 1]);
            if area < smallest {
                smallest = area;
                min_idx = Some(i);
            }
        }
        match min_idx {
            Some(idx) if smallest < min_area => {
                pts.remove(idx);
            }
            _ => break,
        }
    }
    pts
}

/// Compute 3D Morton code (10 bits per axis -> 30-bit octree key) for normalized [0, 1] coordinates.
#[no_mangle]
pub extern "C" fn octree_morton_code(nx: f64, ny: f64, nz: f64) -> u32 {
    let clamp_10 = |v: f64| -> u32 {
        let clamped = v.clamp(0.0, 0.999999);
        (clamped * 1024.0) as u32
    };
    let expand = |mut v: u32| -> u32 {
        v = (v | (v << 16)) & 0x0300_00FF;
        v = (v | (v << 8)) & 0x0300_F00F;
        v = (v | (v << 4)) & 0x030C_30C3;
        v = (v | (v << 2)) & 0x0924_9249;
        v
    };
    let x = expand(clamp_10(nx));
    let y = expand(clamp_10(ny));
    let z = expand(clamp_10(nz));
    x | (y << 1) | (z << 2)
}

/// Deterministic 64-bit FNV-1a semantic hash for 4-Tier Loop indexing.
pub fn fnv1a_64(bytes: &[u8]) -> u64 {
    let mut hash: u64 = 0xcbf29ce484222325;
    for &b in bytes {
        hash ^= b as u64;
        hash = hash.wrapping_mul(0x100000001b3);
    }
    hash
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_ecef_roundtrip() {
        let ecef = wgs84_to_ecef(-87.895, 37.932, 120.0);
        let round = ecef_to_wgs84(ecef[0], ecef[1], ecef[2]);
        assert!((round[0] + 87.895).abs() < 1e-6);
        assert!((round[1] - 37.932).abs() < 1e-6);
        assert!((round[2] - 120.0).abs() < 1e-3);
    }

    #[test]
    fn test_indiana_west_mount_vernon() {
        let ft = wgs84_to_indiana_west_ft(-87.895, 37.932);
        assert!(ft[0] > 2_700_000.0 && ft[0] < 2_800_000.0);
        assert!(ft[1] > 950_000.0 && ft[1] < 1_050_000.0);
    }

    #[test]
    fn test_generalization_algorithms() {
        let line = vec![[0.0, 0.0], [1.0, 0.05], [2.0, 0.0], [3.0, 2.0]];
        let dp = douglas_peucker_simplify(&line, 0.1);
        assert_eq!(dp.len(), 3);
        let vw = visvalingam_whyatt_simplify(&line, 0.2);
        assert_eq!(vw.len(), 3);
    }
}

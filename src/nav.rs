//! Ordered millimetre line buckets, portals and exterior clearance for world_nav.
use std::{
    collections::HashMap,
    ffi::OsString,
    io::{self, Read, Write},
};
type P = [f64; 3];
type Tri = [P; 3];
type Segment = (i64, i64, bool, usize, usize);

fn portal(t: &[Tri], i: usize, k: usize, j: usize, q: usize) -> Result<[P; 4], String> {
    let (a, b, c, d) = (t[i][j], t[i][(j + 1) % 3], t[k][q], t[k][(q + 1) % 3]);
    let x = if (b[0] - a[0]).abs() > (b[2] - a[2]).abs() {
        0
    } else {
        2
    };
    let lo = a[x].min(b[x]).max(c[x].min(d[x]));
    let hi = a[x].max(b[x]).min(c[x].max(d[x]));
    let at = |p: P, r: P, v: f64| {
        let s = ((v - p[x]) / (r[x] - p[x])).clamp(0., 1.);
        std::array::from_fn(|l| p[l] + s * (r[l] - p[l]))
    };
    if (b[x] - a[x]).abs().min((d[x] - c[x]).abs()) <= 1e-10 {
        return Err("NavMesh portal".into());
    }
    Ok([at(a, b, lo), at(a, b, hi), at(c, d, lo), at(c, d, hi)])
}

fn edges(t: &[Tri], step: f64, radius: f64, height: f64) -> Result<Vec<[u32; 4]>, String> {
    let mut ids = HashMap::new();
    let mut groups: Vec<(f64, Vec<Segment>)> = Vec::new();
    for (i, tri) in t.iter().enumerate() {
        let snap = |v: f64| (v as f32 * 1000.).round_ties_even() as i64;
        let points = tri.map(|p| (snap(p[0]), snap(p[2])));
        for j in 0..3 {
            let (x, z) = points[j];
            let (u, v) = points[(j + 1) % 3];
            let (dx, dz) = (u - x, v - z);
            let (mut h, mut l) = (dx.abs(), dz.abs());
            while l != 0 {
                (h, l) = (l, h % l);
            }
            if h == 0 {
                continue;
            }
            let forward = dx > 0 || dx == 0 && dz > 0;
            if !forward {
                h = -h;
            }
            let (a, b) = (dx / h, dz / h);
            let (p, q) = (x * a + z * b, u * a + v * b);
            let index = *ids.entry((a, b, a * z - b * x)).or_insert_with(|| {
                groups.push((2000. * radius * (a as f64).hypot(b as f64), Vec::new()));
                groups.len() - 1
            });
            groups[index].1.push((p.min(q), p.max(q), forward, i, j));
        }
    }
    drop(ids);
    let mut links = Vec::new();
    let mut narrow = Vec::new();
    let mut boundary = Vec::new();
    let mut joined = vec![[false; 3]; t.len()];
    let mut active: Vec<Segment> = Vec::new();
    for (threshold, mut segments) in groups {
        active.clear();
        segments.sort_unstable();
        for &seg in &segments {
            let (lo, hi, forward, i, j) = seg;
            active.retain(|v| v.1 > lo);
            if active.len() >= 512 {
                return Err("NavMesh stacked edges".into());
            }
            for &(_, end, other, k, q) in &active {
                if other == forward || i == k {
                    continue;
                }
                let p = portal(t, i, k, j, q)?;
                if (p[0][1] - p[2][1]).abs().max((p[1][1] - p[3][1]).abs()) > step + 0.0001 {
                    continue;
                }
                if links.len() >= 2_000_000 {
                    return Err("NavMesh links".into());
                }
                joined[i][j] = true;
                joined[k][q] = true;
                if ((hi.min(end) - lo) as f64) < threshold {
                    let center: P =
                        std::array::from_fn(|l| p.iter().map(|u| u[l]).sum::<f64>() / 4.);
                    narrow.push((links.len(), center));
                }
                links.push([i as u32, k as u32, j as u32, q as u32]);
            }
            active.push(seg);
        }
        for (_, _, _, i, j) in segments {
            if joined[i][j] {
                continue;
            }
            let p = t[i][j];
            let d: P = std::array::from_fn(|l| ((t[i][(j + 1) % 3][l] - p[l]) as f32) as f64);
            let x = (p[0] + d[0]) as f32 as f64;
            let norm = (d[0] as f32).powi(2) + (d[2] as f32).powi(2);
            boundary.push((p[0].min(x), p[0].max(x), p, d, norm.max(1e-12) as f64));
        }
    }
    if !narrow.is_empty() && !boundary.is_empty() {
        boundary.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
        let ranges: Vec<_> = boundary
            .chunks(64)
            .map(|g| {
                (
                    g[0].0,
                    g.iter().map(|x| x.1).fold(f64::NEG_INFINITY, f64::max),
                    g,
                )
            })
            .collect();
        let mut keep = vec![true; links.len()];
        for (index, c) in narrow {
            'search: for &(start, end, g) in &ranges {
                if start >= c[0] + radius {
                    break;
                }
                if end < c[0] - radius {
                    continue;
                }
                for &(lo, hi, p, d, n) in g {
                    if lo >= c[0] + radius || hi < c[0] - radius {
                        continue;
                    }
                    let (x, z) = (c[0] - p[0], c[2] - p[2]);
                    let f = ((x * d[0] + z * d[2]) / n).clamp(0., 1.);
                    if (x - f * d[0]).hypot(z - f * d[2]) < radius - 1e-6
                        && (c[1] - p[1] - f * d[1]).abs() <= height
                    {
                        keep[index] = false;
                        break 'search;
                    }
                }
            }
        }
        let mut ok = keep.into_iter();
        links.retain(|_| ok.next().unwrap());
    }
    Ok(links)
}

pub fn run(args: impl Iterator<Item = OsString>) -> Result<(), String> {
    let params: Vec<f64> = args
        .map(|v| v.to_string_lossy().parse().unwrap_or(f64::NAN))
        .collect();
    let &[step, radius, height] = params.as_slice() else {
        return Err("NavMesh arguments".into());
    };
    if !(0.0..=5.).contains(&step)
        || !(0.0..=5.).contains(&radius)
        || !(0.0..=64.).contains(&height)
    {
        return Err("NavMesh settings".into());
    }
    let mut bytes = Vec::new();
    io::stdin()
        .lock()
        .take(18_000_001)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    if bytes.is_empty() || bytes.len() % 36 != 0 {
        return Err("NavMesh length".into());
    }
    let mut triangles = Vec::new();
    for tri in bytes.chunks_exact(36) {
        let mut t = [[0.; 3]; 3];
        for (slot, v) in t.iter_mut().flatten().zip(tri.chunks_exact(4)) {
            let value = f32::from_le_bytes(v.try_into().unwrap());
            if !value.is_finite() || value.abs() >= 1e6 {
                return Err("NavMesh bounds".into());
            }
            *slot = value as f64;
        }
        triangles.push(t);
    }
    let links = edges(&triangles, step, radius, height)?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    for x in links.into_iter().flatten() {
        out.write_all(&x.to_le_bytes()).map_err(|e| e.to_string())?
    }
    out.flush().map_err(|e| e.to_string())
}
#[test]
fn portal_limits() {
    let t = [
        [[0., 0., 0.], [0., 0., 2.], [1., 0., 0.]],
        [[1., 0.25, 0.], [0., 0.25, 2.], [1., 0.25, 2.]],
    ];
    assert_eq!(edges(&t, 0.3, 0.2, 0.5).unwrap().len(), 1);
    assert!(edges(&t, 0.1, 0.2, 0.5).unwrap().is_empty());
    assert!(edges(&t, 0.3, 1.2, 1.5).unwrap().is_empty());
}

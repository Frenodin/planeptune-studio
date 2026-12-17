//! Headroom between a walkable triangle and any overlapping solid surface.
//! Clip the two footprints, then evaluate the separation of the planes at
//! each polygon vertex. Extrema of an affine function occur at vertices.
use std::{
    ffi::OsString,
    io::{self, Read, Write},
};
type P = [f64; 3];
type T = [P; 3];
const EPS: f64 = 1e-7;
fn side(a: P, b: P, c: P) -> f64 {
    (b[0] - a[0]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[0] - a[0])
}
fn blocks(f: T, t: T, h: f64) -> bool {
    let area = side(f[0], f[1], f[2]);
    if area.abs() < EPS || side(t[0], t[1], t[2]).abs() < EPS {
        return false;
    }
    let mut poly = [[0.; 3]; 10];
    poly[..3].copy_from_slice(&t);
    let mut len = 3;
    for i in 0..3 {
        let d = |p| side(f[i], f[(i + 1) % 3], p) * area.signum();
        let old = poly;
        let mut a = old[len - 1];
        let mut n = 0;
        for &b in &old[..len] {
            let (x, y) = (d(a), d(b));
            if (x < 0.) != (y < 0.) {
                poly[n] = std::array::from_fn(|j| a[j] + (b[j] - a[j]) * x / (x - y));
                n += 1;
            }
            if y >= 0. {
                poly[n] = b;
                n += 1;
            }
            a = b;
        }
        if n < 3 {
            return false;
        }
        len = n;
    }
    let mut hi = f64::NEG_INFINITY;
    let mut lo = f64::INFINITY;
    let mut coverage = 0.;
    for i in 0..len {
        let p = poly[i];
        coverage += side(poly[0], p, poly[(i + 1) % len]).abs();
        let u = side(f[1], f[2], p) / area;
        let v = side(f[2], f[0], p) / area;
        let gap = p[1] - (f[0][1] * u + f[1][1] * v + f[2][1] * (1. - u - v));
        lo = lo.min(gap);
        hi = hi.max(gap);
    }
    coverage > EPS && hi > 0.01 && lo < h - 0.0001
}
#[derive(Clone, Copy)]
struct Bounds {
    min: P,
    max: P,
}
impl Bounds {
    fn new(ts: &[T]) -> Self {
        let mut b = Self {
            min: [f64::INFINITY; 3],
            max: [f64::NEG_INFINITY; 3],
        };
        for p in ts.iter().flatten() {
            for (j, &v) in p.iter().enumerate() {
                b.min[j] = b.min[j].min(v);
                b.max[j] = b.max[j].max(v);
            }
        }
        b
    }
    fn touches(self, b: Self, h: f64) -> bool {
        self.max[0] > b.min[0]
            && self.min[0] < b.max[0]
            && self.max[2] > b.min[2]
            && self.min[2] < b.max[2]
            && self.max[1] > b.min[1] + 0.01
            && self.min[1] < b.max[1] + h
    }
}
struct Tree {
    bounds: Bounds,
    children: Option<Box<[Tree; 2]>>,
}
impl Tree {
    fn new(t: &mut [T]) -> Self {
        let b = Bounds::new(t);
        let children = if t.len() > 12 {
            let k = (0..3)
                .max_by(|&a, &c| (b.max[a] - b.min[a]).total_cmp(&(b.max[c] - b.min[c])))
                .unwrap();
            let center = |v: &T| v[0][k] + v[1][k] + v[2][k];
            t.select_nth_unstable_by(t.len() / 2, |x, y| center(x).total_cmp(&center(y)));
            let (l, r) = t.split_at_mut(t.len() / 2);
            Some(Box::new([Self::new(l), Self::new(r)]))
        } else {
            None
        };
        Self {
            bounds: b,
            children,
        }
    }
    fn hit(&self, t: &[T], floor: T, b: Bounds, h: f64) -> bool {
        if !self.bounds.touches(b, h) {
            return false;
        }
        if let Some(ch) = &self.children {
            let (l, r) = t.split_at(t.len() / 2);
            ch[0].hit(l, floor, b, h) || ch[1].hit(r, floor, b, h)
        } else {
            t.iter()
                .any(|v| Bounds::new(std::slice::from_ref(v)).touches(b, h) && blocks(floor, *v, h))
        }
    }
}
pub fn run(mut args: impl Iterator<Item = OsString>) -> Result<(), String> {
    let n: usize = args
        .next()
        .and_then(|v| v.to_string_lossy().parse().ok())
        .ok_or("NavMesh count")?;
    let h: f64 = args
        .next()
        .and_then(|v| v.to_string_lossy().parse().ok())
        .ok_or("NavMesh height")?;
    if !(1..=500000).contains(&n) || !(0.1..=20.).contains(&h) || args.next().is_some() {
        return Err("NavMesh settings".into());
    }
    let mut data = Vec::new();
    io::stdin()
        .lock()
        .take(90000001)
        .read_to_end(&mut data)
        .map_err(|e| e.to_string())?;
    if data.len() % 36 != 0 || data.len() <= 36 * n {
        return Err("NavMesh geometry".into());
    }
    let mut ts = Vec::with_capacity(data.len() / 36);
    for chunk in data.chunks_exact(36) {
        let mut tri = [[0.; 3]; 3];
        for (c, x) in chunk.chunks_exact(4).zip(tri.iter_mut().flatten()) {
            let v = f32::from_le_bytes(c.try_into().unwrap());
            if !v.is_finite() || v.abs() >= 1e6 {
                return Err("NavMesh coordinate".into());
            }
            *x = v as f64;
        }
        ts.push(tri);
    }
    drop(data);
    let (walk, solid) = ts.split_at_mut(n);
    let tree = Tree::new(solid);
    let mask: Vec<_> = walk
        .iter()
        .map(|t| u8::from(!tree.hit(solid, *t, Bounds::new(std::slice::from_ref(t)), h)))
        .collect();
    io::stdout()
        .lock()
        .write_all(&mask)
        .map_err(|e| e.to_string())
}
#[test]
fn ceiling() {
    let f = [[0., 0., 0.], [0., 0., 2.], [2., 0., 0.]];
    let roof = [[0., 1.5, 0.], [0., 1.5, 2.], [2., 1.5, 0.]];
    assert!(blocks(f, roof, 1.8));
    assert!(!blocks(f, roof, 1.5));
    assert!(!blocks(f, f, 1.8));
    assert!(blocks(
        f,
        [[0., 1.99, 0.], [0., 1.99, 2.], [2., 1.79, 0.]],
        1.8
    ));
    assert!(!blocks(f, [[2., 1., 2.], [0., 1., 2.], [2., 1., 0.]], 1.8));
    assert!(blocks(
        f,
        [[0.1, 1., 0.1], [0.2, 1., 0.1], [0.1, 1., 0.2]],
        1.8
    ));
}

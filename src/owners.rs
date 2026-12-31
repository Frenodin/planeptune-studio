use crate::{package::sha256_file, plan};
use serde::{Deserialize, Deserializer, de::MapAccess, de::Visitor};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, fmt, fs, io, path::Path};

const PLUGIN: &str = "bepinex/plugins/svsfix/svsfix.dll";

#[derive(Deserialize)]
#[serde(rename_all = "PascalCase")]
struct Receipt {
    id: String,
    schema: u32,
    files: Vec<InstalledFile>,
    pending_plugin_hash: Option<String>,
}

#[derive(Deserialize)]
#[serde(rename_all = "PascalCase")]
struct InstalledFile {
    path: String,
    hash: String,
}

#[derive(Deserialize)]
struct Bundle {
    original: String,
    patched: Vec<String>,
}

#[derive(Deserialize)]
struct Translation {
    #[serde(deserialize_with = "bundle_entries")]
    bundles: Vec<(String, Bundle)>,
}

// Keep duplicate JSON keys visible to the same check as case-only aliases.
fn bundle_entries<'de, D: Deserializer<'de>>(d: D) -> Result<Vec<(String, Bundle)>, D::Error> {
    struct Entries;
    impl<'de> Visitor<'de> for Entries {
        type Value = Vec<(String, Bundle)>;
        fn expecting(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
            out.write_str("a map of translation paths to hashes")
        }
        fn visit_map<M: MapAccess<'de>>(self, mut map: M) -> Result<Self::Value, M::Error> {
            let mut rows = Vec::new();
            while let Some(entry) = map.next_entry()? {
                rows.push(entry);
            }
            Ok(rows)
        }
    }
    d.deserialize_map(Entries)
}

fn source<T: serde::de::DeserializeOwned>(path: &Path) -> Result<(T, String), String> {
    let absolute = std::path::absolute(path).map_err(|e| e.to_string())?;
    for parent in absolute.ancestors().skip(1) {
        if !plan::metadata(parent)?.is_dir() {
            return Err(format!("invalid manifest parent: {}", parent.display()));
        }
    }
    if !plan::metadata(path)?.is_file() {
        return Err(format!("expected a manifest file: {}", path.display()));
    }
    let bytes = fs::read(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let data = serde_json::from_slice(bytes.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&bytes))
        .map_err(|e| format!("{}: {e}", path.display()))?;
    Ok((data, format!("{:x}", Sha256::digest(&bytes))))
}

fn hash(value: &str, path: &str) -> Result<String, String> {
    if value.len() == 64 && value.bytes().all(|c| c.is_ascii_hexdigit()) {
        Ok(value.to_ascii_lowercase())
    } else {
        Err(format!("invalid SHA-256 for {path}"))
    }
}

fn path_key(path: &str) -> Result<String, String> {
    for part in path.split('/') {
        let stem = part
            .split('.')
            .next()
            .unwrap_or("")
            .trim_end_matches(' ')
            .to_uppercase();
        let device = stem
            .strip_prefix("COM")
            .or_else(|| stem.strip_prefix("LPT"));
        if part.is_empty()
            || part.ends_with(['.', ' '])
            || part.encode_utf16().count() > 255
            || part
                .chars()
                .any(|c| c <= '\u{1f}' || r#"<>:"\|?*"#.contains(c))
            || matches!(
                stem.as_str(),
                "CON" | "NUL" | "PRN" | "AUX" | "CONIN$" | "CONOUT$"
            )
            || device.is_some_and(|s| {
                matches!(
                    s,
                    "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" | "¹" | "²" | "³"
                )
            })
        {
            return Err(format!("invalid manifest path: {path}"));
        }
    }
    Ok(path.to_lowercase())
}

fn svsfix_path(key: &str) -> bool {
    if !key
        .chars()
        .all(|c| c.is_alphanumeric() || "/._- +".contains(c))
    {
        return false;
    }
    matches!(
        key,
        PLUGIN
            | "bepinex/svs-native/svs_floor.dll"
            | "winhttp.dll"
            | "doorstop_config.ini"
            | ".doorstop_version"
            | "bepinex/config/bepinex.cfg"
    ) || key.starts_with("dotnet/")
        || key.starts_with("bepinex/core/")
        || key.starts_with("bepinex/unity-libs/")
        || matches!(
            key.strip_prefix("bepinex/svs-textures/"),
            Some(
                "labfloorhd/lab-floor-grain.dds"
                    | "labfloorhd/textures.json"
                    | "labfloorsurfacehd/lab-floor-grain.dds"
                    | "labfloorsurfacehd/lab-floor-microrelief.dds"
                    | "labfloorsurfacehd/textures.json"
            )
        )
}

fn translation_path(path: &str) -> bool {
    if path.ends_with(".bundle") {
        return true;
    }
    let parts: Vec<_> = path.split('/').collect();
    matches!(&parts[..], ["dlc", id, "aa", "main.json"] if id.bytes().all(|b| b.is_ascii_digit()))
}

struct CheckedReceipt {
    digest: String,
    files: BTreeMap<String, InstalledFile>,
    pending: Option<String>,
}

fn receipt(path: &Path) -> Result<CheckedReceipt, String> {
    let (data, digest): (Receipt, _) = source(path)?;
    if data.id != "local.svsfix" || data.schema != 1 {
        return Err("unsupported SvsFix receipt ID or schema".into());
    }
    let mut files = BTreeMap::new();
    for mut item in data.files {
        let key = path_key(&item.path)?;
        if !svsfix_path(&key) {
            return Err(format!("outside SvsFix receipt scope: {}", item.path));
        }
        item.hash = hash(&item.hash, &item.path)?;
        if files.insert(key.clone(), item).is_some() {
            return Err(format!("duplicate SvsFix path: {key}"));
        }
    }
    if !files.contains_key(PLUGIN) {
        return Err("missing SvsFix plugin in receipt".into());
    }
    let pending = data
        .pending_plugin_hash
        .map(|h| hash(&h, PLUGIN))
        .transpose()?;
    Ok(CheckedReceipt {
        digest,
        files,
        pending,
    })
}

pub(crate) fn svsfix_claims(path: &Path) -> Result<BTreeMap<String, String>, String> {
    Ok(receipt(path)?
        .files
        .into_iter()
        .map(|(key, item)| (key, item.path))
        .collect())
}

fn observed(stand: &Path, relative: &str) -> Result<Option<String>, String> {
    let mut path = stand.to_owned();
    for part in relative.split('/') {
        path.push(part);
        match fs::symlink_metadata(&path) {
            Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(format!("{}: {e}", path.display())),
            Ok(_) => {
                plan::metadata(&path)?;
            }
        }
    }
    sha256_file(&path).map(Some)
}

fn counts(labels: &[&'static str]) -> BTreeMap<&'static str, usize> {
    labels.iter().map(|&name| (name, 0)).collect()
}

pub fn audit(
    stand: &Path,
    receipt_path: &Path,
    translation_pathname: &Path,
) -> Result<Value, String> {
    plan::verify_stand(stand)?;
    let fix = receipt(receipt_path)?;
    let (translation, trans_digest): (Translation, _) = source(translation_pathname)?;
    let mut bundles = BTreeMap::new();
    for (path, mut bundle) in translation.bundles {
        let key = path_key(&path)?;
        if !translation_path(&path) {
            return Err(format!("outside translation patch scope: {path}"));
        }
        if fix.files.contains_key(&key) {
            return Err(format!("overlapping SvsFix and translation claims: {path}"));
        }
        bundle.original = hash(&bundle.original, &path)?;
        for patched in &mut bundle.patched {
            *patched = hash(patched, &path)?;
        }
        if bundles.insert(key.clone(), (path, bundle)).is_some() {
            return Err(format!("duplicate translation path: {key}"));
        }
    }
    let mut fix_counts = counts(&["matched", "pending", "missing", "modified"]);
    let mut fix_rows = Vec::new();
    for (key, item) in fix.files {
        let actual = observed(stand, &item.path)?;
        let pending = (key == PLUGIN).then_some(fix.pending.as_deref()).flatten();
        let status = match actual.as_deref() {
            None => "missing",
            Some(s) if s == item.hash => "matched",
            Some(s) if Some(s) == pending => "pending",
            Some(_) => "modified",
        };
        *fix_counts.entry(status).or_default() += 1;
        fix_rows.push(
            json!({"path":item.path,"status":status,"actual_sha256":actual,
                             "expected_sha256":item.hash,"pending_sha256":pending}),
        );
    }
    let mut trans_counts = counts(&["original", "patched", "missing", "modified"]);
    let mut trans_rows = Vec::new();
    for (path, entry) in bundles.into_values() {
        let actual = observed(stand, &path)?;
        let status = match actual.as_deref() {
            None => "missing",
            Some(s) if s == entry.original => "original",
            Some(s) if entry.patched.iter().any(|h| h == s) => "patched",
            Some(_) => "modified",
        };
        *trans_counts.entry(status).or_default() += 1;
        trans_rows.push(json!({"path":path,"status":status,"actual_sha256":actual,
                               "original_sha256":entry.original,"patched_sha256":entry.patched}));
    }
    Ok(json!({
        "format":1, "game_build":"11797782", "stand":stand,
        "svsfix":{"source":receipt_path,"source_sha256":fix.digest,"counts":fix_counts,"files":fix_rows},
        "translation":{"source":translation_pathname,"source_sha256":trans_digest,"counts":trans_counts,"files":trans_rows}
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn recognizes_installer_and_patcher_targets() {
        assert!(svsfix_path(
            &path_key("BepInEx/plugins/SvsFix/SvsFix.dll").unwrap()
        ));
        assert!(svsfix_path("bepinex/svs-native/svs_floor.dll"));
        assert!(!svsfix_path("bepinex/svs-native/other.dll"));
        assert!(!svsfix_path("bepinex/plugins/svsfix.dll"));
        assert!(translation_path("dlc/2111701/aa/main.json"));
        assert!(!translation_path("dlc/name/aa/main.json"));
        assert!(!translation_path("BepInEx/config/BepInEx.cfg"));
    }

    #[test]
    fn rejects_invalid_windows_paths_and_hashes() {
        for path in [
            "../other.bundle",
            "dotnet/aux.txt",
            "dotnet/COM¹.txt",
            "C:/game/file.bundle",
            "dotnet/a\\b",
            "dotnet/a. /b",
            "a//b",
        ] {
            assert!(path_key(path).is_err(), "{path}");
        }
        assert!(hash(&"G".repeat(64), PLUGIN).is_err());
        assert_eq!(hash(&"F".repeat(64), PLUGIN).unwrap(), "f".repeat(64));
    }
}

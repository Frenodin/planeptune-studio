use super::{Catalog, Result, read, replace};
use crate::{backup, transaction::Location};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{collections::BTreeMap, fs, io, ops::Range, path::PathBuf};

pub(super) const KEY: &str = "FramePacing.LimitFps";
const CONFIG: &str = "BepInEx/config/local.svsfix.cfg";

pub(super) fn value(token: &str) -> Result<u16> {
    token
        .parse::<u16>()
        .ok()
        .filter(|n| *n <= 1000)
        .ok_or_else(|| format!("{KEY} must be an integer from 0 to 1000: {token}"))
}

struct Document {
    bytes: Vec<u8>,
    range: Range<usize>,
    // UTF-16 BOMs are respected. In UTF-8/ASCII, offsets are byte offsets.
    endian: Option<bool>,
    token: String,
    number: u16,
}

impl Document {
    fn parse(bytes: Vec<u8>) -> Result<Self> {
        let (offset, endian) = if bytes.starts_with(&[0xff, 0xfe]) {
            (2, Some(true))
        } else if bytes.starts_with(&[0xfe, 0xff]) {
            (2, Some(false))
        } else {
            (
                if bytes.starts_with(&[0xef, 0xbb, 0xbf]) {
                    3
                } else {
                    0
                },
                None,
            )
        };
        // Inspect only ASCII syntax. Non-ASCII comments and unrelated values stay byte-for-byte intact.
        let raw = &bytes[offset..];
        let syntax: Vec<u8> = if let Some(little) = endian {
            if raw.len() % 2 != 0 {
                return Err("truncated UTF-16 SvsFix config".into());
            }
            raw.chunks_exact(2)
                .map(|p| {
                    let pair = [p[0], p[1]];
                    let unit = if little {
                        u16::from_le_bytes(pair)
                    } else {
                        u16::from_be_bytes(pair)
                    };
                    if unit <= 127 { unit as u8 } else { b'?' }
                })
                .collect()
        } else {
            raw.iter()
                .map(|b| if b.is_ascii() { *b } else { b'?' })
                .collect()
        };
        let text = std::str::from_utf8(&syntax).map_err(|e| e.to_string())?;
        let mut section = false;
        let mut found = None;
        let mut start = 0;
        for line in text.split_inclusive('\n') {
            let trimmed = line.trim();
            if trimmed.starts_with('[') && trimmed.ends_with(']') {
                section = trimmed == "[FramePacing]";
            } else if section
                && let Some((name, rhs)) = line.split_once('=')
                && name.trim() == "LimitFps"
            {
                let token = rhs.trim();
                let number = value(token)?;
                if found.is_some() {
                    return Err(format!("duplicate SvsFix setting: {KEY}"));
                }
                let first = start + name.len() + 1 + rhs.len() - rhs.trim_start().len();
                let width = if endian.is_some() { 2 } else { 1 };
                let begin = offset + first * width;
                found = Some((
                    begin..begin + token.len() * width,
                    token.to_string(),
                    number,
                ));
            }
            start += line.len();
        }
        let (range, token, number) =
            found.ok_or_else(|| format!("missing SvsFix setting: {KEY}"))?;
        Ok(Self {
            bytes,
            range,
            endian,
            token,
            number,
        })
    }

    fn render(mut self, token: &str) -> Vec<u8> {
        let digits = match self.endian {
            None => token.as_bytes().to_vec(),
            Some(little) => token
                .encode_utf16()
                .flat_map(|u| {
                    if little {
                        u.to_le_bytes()
                    } else {
                        u.to_be_bytes()
                    }
                })
                .collect(),
        };
        self.bytes.splice(self.range, digits);
        self.bytes
    }
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Settings {
    format: u32,
    stand: PathBuf,
    key: String,
    base_value: u16,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    base_token: Option<String>,
    profiles: BTreeMap<String, u16>,
}

impl Settings {
    fn load(loc: &Location) -> Result<Option<Self>> {
        let path = loc.profile.join("settings.json");
        match fs::symlink_metadata(&path) {
            Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(e.to_string()),
            Ok(_) => (),
        }
        let data: Self = serde_json::from_slice(&read(&path)?).map_err(|e| e.to_string())?;
        if data.format != 1
            || data.stand != loc.stand
            || data.key != KEY
            || data.base_value > 1000
            || data.profiles.values().any(|v| *v > 1000)
            || data
                .base_token
                .as_deref()
                .is_some_and(|s| value(s) != Ok(data.base_value))
        {
            return Err("invalid profile settings or wrong stand".into());
        }
        Ok(Some(data))
    }

    fn save(&self, loc: &Location) -> Result<()> {
        replace(
            &loc.profile.join("settings.json"),
            &serde_json::to_vec_pretty(self).map_err(|e| e.to_string())?,
        )
    }

    fn desired(&self, name: &str) -> (u16, String) {
        let desired = self.profiles.get(name).copied().unwrap_or(self.base_value);
        let token = if desired == self.base_value {
            self.base_token
                .clone()
                .unwrap_or_else(|| desired.to_string())
        } else {
            desired.to_string()
        };
        (desired, token)
    }

    fn project(&self, loc: &Location, name: &str) -> Result<u16> {
        let path = loc.stand.join(CONFIG);
        let _dir = backup::pin_directories(path.parent().unwrap())?;
        let live = Document::parse(read(&path)?)?;
        let (desired, token) = self.desired(name);
        if live.token != token {
            replace(&path, &live.render(&token))?;
            if Document::parse(read(&path)?)?.number != desired {
                return Err(format!("SvsFix config failed readback for {KEY}"));
            }
        }
        Ok(desired)
    }
}

pub(super) fn synchronize(loc: &Location, name: &str) -> Result<Option<u16>> {
    Settings::load(loc)?
        .map(|s| s.project(loc, name))
        .transpose()
}

pub(super) fn managed(loc: &Location) -> Result<bool> {
    Ok(Settings::load(loc)?.is_some())
}

pub(super) fn preview(loc: &Location, route: &[&str]) -> Result<Option<(String, String, String)>> {
    let Some(settings) = Settings::load(loc)? else {
        return Ok(None);
    };
    let Some(name) = route.last() else {
        return Ok(None);
    };
    // Every projection rewrites only this token, so the final profile determines the net bytes.
    let live = document(loc)?;
    let (_, token) = settings.desired(name);
    if live.token == token {
        return Ok(None);
    }
    let before = super::digest(&live.bytes);
    let after = super::digest(&live.render(&token));
    Ok(Some((CONFIG.into(), before, after)))
}

pub(super) fn prune(loc: &Location, catalog: &Catalog) -> Result<()> {
    if let Some(mut settings) = Settings::load(loc)? {
        let count = settings.profiles.len();
        settings
            .profiles
            .retain(|name, _| catalog.profiles.contains_key(name));
        if settings.profiles.len() != count {
            settings.save(loc)?;
        }
    }
    Ok(())
}

fn document(loc: &Location) -> Result<Document> {
    let path = loc.stand.join(CONFIG);
    let _dir = backup::pin_directories(path.parent().unwrap())?;
    Document::parse(read(&path)?)
}

pub(super) fn get(loc: &Location, name: &str) -> Result<Value> {
    let observed = document(loc)?.number;
    Ok(json!({"profile":name,"key":KEY,"value":observed}))
}

pub(super) fn list(loc: &Location, current: &str, catalog: &Catalog) -> Result<Value> {
    let settings = Settings::load(loc)?;
    let base = match &settings {
        Some(saved) => saved.base_value,
        None => document(loc)?.number,
    };
    let values: BTreeMap<_, _> = catalog
        .profiles
        .keys()
        .map(|name| {
            let value = settings.as_ref().map_or(base, |s| s.desired(name).0);
            (name, value)
        })
        .collect();
    Ok(json!({"profile":current, "key":KEY, "base":base, "values":values}))
}

pub(super) fn set(loc: &Location, current: &str, name: &str, number: u16) -> Result<Value> {
    let live = document(loc)?;
    let mut settings = Settings::load(loc)?.unwrap_or_else(|| Settings {
        format: 1,
        stand: loc.stand.clone(),
        key: KEY.into(),
        base_value: live.number,
        base_token: (live.token != live.number.to_string()).then_some(live.token),
        profiles: BTreeMap::new(),
    });
    if settings.profiles.insert(name.into(), number) != Some(number) {
        settings.save(loc)?;
    }
    // The durable map is written first. A fresh process can re-project it after interruption.
    settings.project(loc, current)?;
    Ok(json!({"profile":name,"key":KEY,"value":number}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_selected_numeric_token_changes() {
        let input =
            "\u{feff}# Лимит\r\n[Other]\r\nLimitFps=44\r\n[FramePacing]\r\n LimitFps\t=  60  \r\n";
        for enc in [None, Some(true), Some(false)] {
            let encode = |s: &str| match enc {
                None => s.as_bytes().to_vec(),
                Some(le) => s
                    .encode_utf16()
                    .flat_map(|u| if le { u.to_le_bytes() } else { u.to_be_bytes() })
                    .collect(),
            };
            let data = Document::parse(encode(input)).unwrap();
            assert_eq!(data.number, 60);
            assert_eq!(data.render("30"), encode(&input.replace("  60 ", "  30 ")));
        }
    }

    #[test]
    fn refuses_ambiguous_missing_or_invalid_values() {
        for s in [
            "[Other]\nLimitFps=60",
            "[FramePacing]\nLimitFps=30\nLimitFps=60",
            "[FramePacing]\nLimitFps=1001",
            "[FramePacing]\nLimitFps=",
        ] {
            assert!(Document::parse(s.as_bytes().to_vec()).is_err());
        }
    }
}

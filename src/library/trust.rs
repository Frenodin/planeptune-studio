//! Profile-local decisions. Never copy authorizations from a package or snapshot.
use super::*;

#[derive(Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Rule {
    signer: Option<String>,
    release: String,
    mode: Mode,
}
#[derive(Clone, Copy, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
enum Mode {
    Default,
    Allow,
    Block,
}
pub(super) type Rules = BTreeMap<String, BTreeMap<String, Rule>>;

fn category(f: &FileEntry) -> &'static str {
    let ext = f.path.rsplit('.').next().unwrap_or("").to_ascii_lowercase();
    if ext == "lua" && f.kind != "plugin" {
        "lua"
    } else if package::is_code(f) {
        if matches!(
            ext.as_str(),
            "dll" | "exe" | "com" | "scr" | "msi" | "sys" | "ocx" | "pyd" | "asi"
        ) || f.kind == "plugin"
        {
            "native"
        } else {
            "script"
        }
    } else {
        "data"
    }
}
fn classes(m: &Manifest) -> BTreeSet<&'static str> {
    m.files.iter().map(category).collect()
}
fn pin(proof: &Value) -> Option<&str> {
    proof["fingerprint"].as_str()
}
fn rule<'a>(i: &'a Index, name: &str, id: &str) -> Option<&'a Rule> {
    i.trust.get(name).and_then(|rules| rules.get(id))
}

// Remember the original signer, including absence of a signature. This is
// NOT a grant. Default mode still requires the regular UI code warning.
// For a legacy profile preserve the incumbent identity before replacing it.
pub(super) fn observe(
    store: &Store,
    old: &Index,
    next: &mut Index,
    name: &str,
    sources: &[Source],
) -> Result<()> {
    let members = [old, next as &Index]
        .into_iter()
        .flat_map(|i| {
            [i.profiles.get(name), i.disabled.get(name)]
                .into_iter()
                .flatten()
                .flat_map(|p| p.iter())
        })
        .map(|(id, sha)| (id.clone(), sha.clone()))
        .collect::<Vec<_>>();
    for (id, sha) in members {
        if rule(next, name, &id).is_some() {
            continue;
        }
        let proof = if let Some(source) = sources.iter().find(|s| s.sha == sha) {
            source.signature.clone()
        } else {
            store.signer(&sha, &next.packages[&sha])?
        };
        next.trust.entry(name.into()).or_default().insert(
            id,
            Rule {
                signer: pin(&proof).map(String::from),
                release: sha,
                mode: Mode::Default,
            },
        );
    }
    Ok(())
}
fn state(rule: Option<&Rule>, sha: &str, proof: &Value) -> &'static str {
    match rule {
        Some(r) if r.mode == Mode::Block => "blocked",
        Some(r) if r.signer.as_deref() != pin(proof) => "signer_changed",
        Some(r) if r.mode == Mode::Allow && r.release != sha => "release_changed",
        Some(r) if r.mode == Mode::Allow => "allowed",
        _ => "default",
    }
}
pub(super) fn summary(index: &Index, name: &str, sha: &str, proof: &Value) -> Value {
    let m = &index.packages[sha].manifest;
    let r = rule(index, name, &m.id);
    json!({"state":state(r,sha,proof),"classes":classes(m),"previous":r.and_then(|r|r.signer.as_deref()),
        "previous_release":r.map(|r|r.release.as_str())})
}
pub(super) fn ensure(index: &Index, name: &str, sha: &str, proof: &Value) -> Result<()> {
    let id = &index.packages[sha].manifest.id;
    let reason = match state(rule(index, name, id), sha, proof) {
        "blocked" => "Blocked in this profile / Запрещено в профиле",
        "signer_changed" => "Signer changed / Изменился подписант",
        "release_changed" => "Release changed / Изменился пакет",
        _ => return Ok(()),
    };
    Err(format!(
        "{id} · {reason} · Library → Trust / Библиотека → Доверие"
    ))
}
pub(super) fn run(
    store: &Store,
    index: &Index,
    name: &str,
    items: &[OsString],
    expect: Option<&str>,
) -> Result<Value> {
    let [digest, verb] = items else {
        return Err(USAGE.into());
    };
    let sha = digest.to_str().ok_or(USAGE)?;
    let rec = index.packages.get(sha).ok_or("Unknown package")?;
    let id = &rec.manifest.id;
    let profile = index.profiles.get(name).ok_or("Unknown profile")?;
    let (_, proof) = store.checked(sha, rec)?;
    let token = format!(
        "{:x}",
        Sha256::digest(serde_json::to_vec(&(index.approval(name)?, sha, &proof)).map_err(message)?)
    );
    let selected = profile
        .get(id)
        .or_else(|| index.disabled.get(name).and_then(|d| d.get(id)))
        .is_none_or(|v| v == sha);
    let verb = verb.to_str().ok_or(USAGE)?;
    if verb == "show" {
        let mut budget = 64 * 1024;
        let mut files = Vec::new();
        for f in &rec.manifest.files {
            let kind = category(f);
            let mut sample = None;
            if kind == "lua" && f.size <= budget {
                let mut data = Vec::new();
                package::plain_file(&store.entry(&format!("objects/{}", f.sha256))?)?
                    .take(f.size + 1)
                    .read_to_end(&mut data)
                    .map_err(message)?;
                if format!("{:x}", Sha256::digest(&data)) != f.sha256 {
                    return Err("Lua digest mismatch".into());
                }
                budget -= f.size;
                sample = String::from_utf8(data).ok().map(|text| {
                    text.chars()
                        .map(|c| {
                            if c.is_control() && !matches!(c, '\n' | '\r' | '\t')
                                || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
                            {
                                '�'
                            } else {
                                c
                            }
                        })
                        .collect::<String>()
                });
            }
            files.push(
                json!({"path":f.path,"kind":kind,"size":f.size,"sha256":f.sha256,"sample":sample}),
            );
        }
        return Ok(
            json!({"profile":name,"id":id,"version":rec.manifest.version,"sha256":sha,"signature":proof,
            "token":token,"selected":selected,"policy":summary(index,name,sha,&proof),"files":files,"dependencies":rec.manifest.dependencies}),
        );
    }
    if expect != Some(token.as_str()) || !selected {
        return Err("Review the selected release again / Проверьте выбранную версию заново".into());
    }
    let mode = match verb {
        "allow" => Mode::Allow,
        "block" => Mode::Block,
        _ => return Err(USAGE.into()),
    };
    let mut next = index.clone();
    next.trust.entry(name.into()).or_default().insert(
        id.clone(),
        Rule {
            signer: pin(&proof).map(String::from),
            release: sha.into(),
            mode,
        },
    );
    store.commit(index, &next, &mut [])?;
    Ok(summary(&next, name, sha, &proof))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn changes_and_blocks() {
        let mut r = Rule {
            release: "1".into(),
            signer: Some("A".into()),
            mode: Mode::Default,
        };
        let same = json!({"fingerprint":"A"});
        assert_eq!(state(Some(&r), "2", &same), "default");
        assert_eq!(state(Some(&r), "2", &Value::Null), "signer_changed");
        assert_eq!(
            state(Some(&r), "2", &json!({"fingerprint":"B"})),
            "signer_changed"
        );
        r.mode = Mode::Allow;
        assert_eq!(state(Some(&r), "2", &same), "release_changed");
        assert_eq!(state(Some(&r), "1", &same), "allowed");
        r.mode = Mode::Block;
        assert_eq!(state(Some(&r), "2", &Value::Null), "blocked");
    }
    #[test]
    fn code_disguised_as_resources() {
        let mut f = FileEntry {
            path: "a.LuA".into(),
            kind: "resource".into(),
            size: 1,
            sha256: String::new(),
        };
        assert_eq!(category(&f), "lua");
        f.path = "b.Dll".into();
        assert_eq!(category(&f), "native");
        f.path = "x.bat".into();
        assert_eq!(category(&f), "script");
        f.path = "x.png".into();
        assert_eq!(category(&f), "data");
        f.kind = "plugin".into();
        assert_eq!(category(&f), "native");
    }
}

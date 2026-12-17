use super::{Catalog, Result, digest, plan, settings, transaction};
use serde::Serialize;
use serde_json::{Value, json};
use std::collections::BTreeMap;

#[derive(Default, Debug)]
struct Versions {
    path: String,
    before: Option<String>,
    after: Option<String>,
}

#[derive(Serialize, Debug)]
struct Change {
    action: &'static str,
    path: String,
    before_sha256: Option<String>,
    after_sha256: Option<String>,
}

impl Versions {
    fn change(self) -> Option<Change> {
        let action = match (&self.before, &self.after) {
            (None, Some(_)) => "add",
            (Some(_), None) => "remove",
            (Some(a), Some(b)) if a != b => "replace",
            _ => return None,
        };
        Some(Change {
            action,
            path: self.path,
            before_sha256: self.before,
            after_sha256: self.after,
        })
    }
}

pub(super) fn report(loc: &transaction::Location, catalog: &Catalog, name: &str) -> Result<Value> {
    let target = catalog
        .profiles
        .get(name)
        .ok_or_else(|| format!("unknown profile: {name}"))?;
    let selected = catalog.selection(loc)?;
    let active = loc.active_profile()?;
    let current = catalog.profile_for_plan(active.as_ref().map(|a| a.plan_sha256.as_str()))?;
    if selected.is_none() && active.is_some() {
        return Err("installed transaction has no profile selection".into());
    }
    let current_profile = &catalog.profiles[current];
    let mut inventory = plan::Inventory::scan(&loc.stand)?;
    plan::installed_on(
        &loc.stand,
        &inventory,
        &current_profile.packages,
        &current_profile.requested,
        &catalog.packages,
    )?;

    let mut space=None;
    let mut files = BTreeMap::<String, Versions>::new();
    let mut route = vec![current];
    if current != name {
        if let Some(active) = &active {
            // Only receipt entries marked "create" are removed by rollback.
            // The verified backup includes files that were already present.
            inventory = plan::Inventory::from_backup(&loc.stand, &active.base)?;
            plan::installed_on(&loc.stand, &inventory, &[], &[], &catalog.packages)?;
            for (path, sha) in active.created.iter().cloned() {
                files.insert(
                    path.to_lowercase(),
                    Versions {
                        path,
                        before: Some(sha),
                        after: None,
                    },
                );
            }
            route.push(&catalog.clean);
        }
        if !target.requested.is_empty() {
            let inspection = plan::inspect(&loc.stand, &inventory, &target.packages, &target.requested)?;
            let blocked = |reason: String, conflicts: &[plan::FileConflict], issues: &[plan::DependencyIssue]| {
                json!({
                    "source": selected.as_ref().map(|_| current),
                    "target": name, "catalog_sha256": catalog.sha256,
                    "applicable": false, "token": null, "changes": [],
                    "conflicts": conflicts, "dependency_issues": issues, "blocked_reason": reason,
                })
            };
            let fresh = match inspection {
                plan::Inspection::Ready(fresh) => fresh,
                plan::Inspection::Conflicts(conflicts) => {
                    return Ok(blocked(conflicts[0].message(), &conflicts, &[]));
                }
                plan::Inspection::DependencyIssues(issues) => {
                    return Ok(blocked(issues[0].message(), &[], &issues));
                }
            };
            let Some((_, data)) = &target.plan else {
                return Ok(blocked(format!("profile {name} has no approved installation plan"), &[], &[]));
            };
            let saved = serde_json::from_slice(data).map_err(|e| e.to_string())?;
            transaction::check_saved_plan(&loc.stand, saved, &fresh)?;
            let current_base;
            let base=if let Some(active)=&active {&active.base} else {
                current_base=crate::backup::current(&loc.stand)?;
                &current_base
            };
            space=Some(crate::space::installation(loc,data,&fresh,None,base)?);
            inventory.project(&fresh.steps);
            plan::installed_on(
                &loc.stand,
                &inventory,
                &target.packages,
                &target.requested,
                &catalog.packages,
            )?;
            for file in fresh
                .steps
                .into_iter()
                .flat_map(|s| s.files)
                .filter(|f| f.action == "create")
            {
                let entry = files.entry(file.path.to_lowercase()).or_default();
                entry.path = file.path;
                entry.after = Some(file.sha256);
            }
        }
        route.push(name);
    }
    if let Some((path, before, after)) = settings::preview(loc, &route)? {
        files.insert(
            path.to_lowercase(),
            Versions {
                path,
                before: Some(before),
                after: Some(after),
            },
        );
    }
    let changes: Vec<_> = files.into_values().filter_map(Versions::change).collect();
    let mut output = json!({
        "source": selected.as_ref().map(|_| current),
        "target": name,
        "changes": changes,
        "catalog_sha256": catalog.sha256,
    });
    let token = digest(&serde_json::to_vec(&output).map_err(|e| e.to_string())?);
    output["token"] = json!(token);
    output["applicable"] = json!(true);
    if let Some(report)=space {
        if let Err(reason)=report.ensure(){
            output["applicable"]=json!(false);
            output["blocked_reason"]=json!(reason);
        }
        output["space"]=json!(report);
    }
    output["conflicts"] = json!([]);
    output["dependency_issues"] = json!([]);
    Ok(output)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn delta_reports_only_final_file_bytes() {
        for (before, after, expected) in [
            (None, Some("v1"), Some("add")),
            (Some("v1"), None, Some("remove")),
            (Some("v1"), Some("v2"), Some("replace")),
            (Some("same"), Some("same"), None),
        ] {
            let change = Versions {
                path: "BepInEx/plugins/example".into(),
                before: before.map(str::to_owned),
                after: after.map(str::to_owned),
            }
            .change();
            assert_eq!(change.as_ref().map(|c| c.action), expected);
            if let Some(change) = change {
                assert_eq!(change.before_sha256.as_deref(), before);
                assert_eq!(change.after_sha256.as_deref(), after);
            }
        }
    }
}

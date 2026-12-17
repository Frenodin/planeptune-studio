mod backup;
mod space;
mod nav;
mod clearance;
mod resource_search;
mod scene_index;
mod dw_pack;
mod gdat;
mod pak4;
mod ps3_cpk;
mod library;
mod owners;
mod package;
mod signature;
mod plan;
mod profiles;
mod transaction;
mod version;

use serde::Serialize;
use std::collections::BTreeSet;
use std::ffi::OsString;
use std::path::PathBuf;
use std::process::ExitCode;

const USAGE: &str = "svs-mod-manager verify PACKAGE...\nsvs-mod-manager plan --stand DIRECTORY [--available PACKAGE]... PACKAGE...\nsvs-mod-manager stage --stand DIRECTORY --output NEW_DIRECTORY [--available PACKAGE]... PACKAGE...\nsvs-mod-manager apply --stand DIRECTORY --profile DIRECTORY --plan PLAN.json PACKAGE...\nsvs-mod-manager rollback --stand DIRECTORY --profile DIRECTORY\nsvs-mod-manager preview --stand DIRECTORY --profiles DIRECTORY --name NAME\nsvs-mod-manager switch --stand DIRECTORY --profiles DIRECTORY --name NAME [--expect-preview TOKEN]\nsvs-mod-manager status --stand DIRECTORY --profiles DIRECTORY\nsvs-mod-manager remove --stand DIRECTORY --profiles DIRECTORY --id ID --version VERSION\nsvs-mod-manager config-set --stand DIRECTORY --profiles DIRECTORY --name NAME --key FramePacing.LimitFps --value 0..1000\nsvs-mod-manager config-get --stand DIRECTORY --profiles DIRECTORY --key FramePacing.LimitFps [--all]\nsvs-mod-manager owners --stand DIRECTORY --svsfix-receipt FILE --translation-state FILE";

fn option_path(
    slot: &mut Option<PathBuf>,
    name: &str,
    args: &mut impl Iterator<Item = OsString>,
) -> Result<(), String> {
    if slot.is_some() {
        return Err(format!("Duplicate {name}"));
    }
    let value = args
        .next()
        .ok_or_else(|| format!("Missing path for {name}"))?;
    if value.is_empty() || value.to_string_lossy().starts_with("--") {
        return Err(format!("Missing path for {name}"));
    }
    *slot = Some(value.into());
    Ok(())
}

fn emit(value: &impl Serialize) -> Result<(), String> {
    let json = serde_json::to_string_pretty(value).map_err(|error| error.to_string())?;
    println!("{json}");
    Ok(())
}

fn text_option(
    slot: &mut Option<String>,
    name: &str,
    args: &mut impl Iterator<Item = OsString>,
) -> Result<(), String> {
    if slot.is_some() {
        return Err(format!("Duplicate {name}"));
    }
    *slot = Some(
        args.next()
            .and_then(|s| s.into_string().ok())
            .filter(|s| !s.is_empty() && !s.starts_with("--"))
            .ok_or_else(|| format!("Missing {name} value"))?,
    );
    Ok(())
}

fn named_profile_command(
    command: &str,
    mut args: impl Iterator<Item = OsString>,
) -> Result<(), String> {
    let mut stand = None;
    let mut catalog = None;
    let mut name = None;
    let mut expected = None;
    let mut id = None;
    let mut version = None;
    let mut key = None;
    let mut value = None;
    let mut all_profiles = false;
    while let Some(arg) = args.next() {
        match arg.to_str() {
            Some("--all") if command == "config-get" && !all_profiles => all_profiles = true,
            Some("--stand") => option_path(&mut stand, "--stand", &mut args)?,
            Some("--profiles") => option_path(&mut catalog, "--profiles", &mut args)?,
            Some("--name") if matches!(command, "preview" | "switch" | "config-set") => {
                text_option(&mut name, "--name", &mut args)?
            }
            Some("--expect-preview") if command == "switch" => {
                text_option(&mut expected, "--expect-preview", &mut args)?
            }
            Some("--key") if matches!(command, "config-set" | "config-get") => {
                text_option(&mut key, "--key", &mut args)?
            }
            Some("--value") if command == "config-set" => {
                text_option(&mut value, "--value", &mut args)?
            }
            Some("--id") if command == "remove" => text_option(&mut id, "--id", &mut args)?,
            Some("--version") if command == "remove" => {
                text_option(&mut version, "--version", &mut args)?
            }
            _ => {
                return Err(format!(
                    "Unexpected argument {}\n{USAGE}",
                    arg.to_string_lossy()
                ));
            }
        }
    }
    let stand = stand.as_deref().ok_or("Missing --stand DIRECTORY")?;
    let catalog = catalog.as_deref().ok_or("Missing --profiles DIRECTORY")?;
    if matches!(command, "preview" | "switch") {
        let name = name.as_deref().ok_or("Missing --name NAME")?;
        let output = match (command, expected.as_deref()) {
            ("preview", _) => profiles::preview(stand, catalog, name),
            (_, Some(token)) => profiles::switch_checked(stand, catalog, name, token),
            _ => profiles::switch(stand, catalog, name),
        };
        emit(&output?)
    } else if matches!(command, "config-set" | "config-get") {
        let change = if command == "config-set" {
            Some((
                name.as_deref().ok_or("Missing --name NAME")?,
                value.as_deref().ok_or("Missing --value INTEGER")?,
            ))
        } else {
            None
        };
        emit(&profiles::config(
            stand,
            catalog,
            key.as_deref().ok_or("Missing --key SETTING")?,
            change,
            all_profiles,
        )?)
    } else if command == "remove" {
        emit(&profiles::remove(
            stand,
            catalog,
            id.as_deref().ok_or("Missing --id ID")?,
            version.as_deref().ok_or("Missing --version VERSION")?,
        )?)
    } else {
        emit(&profiles::status(stand, catalog)?)
    }
}

fn run(mut args: impl Iterator<Item = OsString>) -> Result<(), String> {
    let Some(command) = args.next() else {
        return Err(USAGE.to_owned());
    };
    if command == "--help" || command == "-h" {
        println!("{USAGE}\n{}\n{}\n{}\n{}\n{}", library::USAGE, dw_pack::USAGE, gdat::USAGE, pak4::USAGE, ps3_cpk::USAGE);
        return Ok(());
    }
    if command == "ps3-cpk" {
        return ps3_cpk::run(args);
    }
    if command == "pak4" {
        return pak4::run(args);
    }
    if command == "gdat" {
        return gdat::run(args);
    }
    if command == "resource-search" {return resource_search::run(args);}
    if command == "scene-index" {return scene_index::run();}
    if command == "nav-ceiling" {
        return clearance::run(args);
    }
    if command == "nav-links" {
        return nav::run(args);
    }
    if command == "dw-pack" {
        return dw_pack::run(args);
    }
    if command == "verify-mod" {
        let path=args.next().ok_or("verify-mod FILE.svsmod")?;
        if args.next().is_some(){return Err("verify-mod FILE.svsmod".into())}
        let (p,_,signature)=package::read_layout(&mut package::plain_file(std::path::Path::new(&path))?)?;
        return emit(&serde_json::json!({"manifest":p.manifest,"sha256":p.archive_sha256,"signature":signature}));
    }
    if command == "library" {
        return emit(&library::run(args)?);
    }
    if command == "--version" {
        println!("svs-mod-manager {}", env!("CARGO_PKG_VERSION"));
        return Ok(());
    }
    if let Some(cmd @ ("preview" | "switch" | "status" | "remove" | "config-get" | "config-set")) =
        command.to_str()
    {
        return named_profile_command(cmd, args);
    }
    if command == "owners" {
        let mut stand = None;
        let mut receipt = None;
        let mut translation = None;
        while let Some(arg) = args.next() {
            match arg.to_str() {
                Some("--stand") => option_path(&mut stand, "--stand", &mut args)?,
                Some("--svsfix-receipt") => {
                    option_path(&mut receipt, "--svsfix-receipt", &mut args)?
                }
                Some("--translation-state") => {
                    option_path(&mut translation, "--translation-state", &mut args)?
                }
                _ => {
                    return Err(format!(
                        "Unexpected argument {}\n{USAGE}",
                        arg.to_string_lossy()
                    ));
                }
            }
        }
        return emit(&owners::audit(
            stand.as_deref().ok_or("Missing --stand DIRECTORY")?,
            receipt.as_deref().ok_or("Missing --svsfix-receipt FILE")?,
            translation
                .as_deref()
                .ok_or("Missing --translation-state FILE")?,
        )?);
    }
    let Some(command_name @ ("verify" | "plan" | "stage" | "apply" | "rollback")) = command.to_str() else {
        return Err(format!(
            "Unknown command {}\n{USAGE}",
            command.to_string_lossy()
        ));
    };
    let mut stand = None;
    let mut profile = None;
    let mut saved_plan = None;
    let mut output = None;
    let mut inputs = Vec::new();
    let mut positional = false;
    while let Some(arg) = args.next() {
        if !positional && arg == "--" {
            positional = true;
        } else if !positional && command_name != "verify" && arg == "--stand" {
            option_path(&mut stand, "--stand", &mut args)?;
        } else if !positional && matches!(command_name, "apply" | "rollback") && arg == "--profile"
        {
            option_path(&mut profile, "--profile", &mut args)?;
        } else if !positional && command_name == "apply" && arg == "--plan" {
            option_path(&mut saved_plan, "--plan", &mut args)?;
        } else if !positional && command_name == "stage" && arg == "--output" {
            option_path(&mut output, "--output", &mut args)?;
        } else if !positional && matches!(command_name, "plan" | "stage") && arg == "--available" {
            inputs.push((
                PathBuf::from(args.next().ok_or("Missing archive for --available")?),
                false,
            ));
        } else if !positional && arg.to_string_lossy().starts_with('-') {
            return Err(format!("Unknown option {}\n{USAGE}", arg.to_string_lossy()));
        } else {
            inputs.push((PathBuf::from(arg), true));
        }
    }
    if command_name != "rollback" && !inputs.iter().any(|(_, requested)| *requested) {
        return Err(USAGE.to_owned());
    }
    if command_name != "verify" && stand.is_none() {
        return Err(format!("{command_name} requires --stand DIRECTORY"));
    }
    if command_name == "stage" && output.is_none() {
        return Err("stage requires --output NEW_DIRECTORY".into());
    }
    if matches!(command_name, "apply" | "rollback") {
        let stand = stand.as_deref().ok_or("Missing --stand")?;
        let profile = profile.as_deref().ok_or("Missing --profile DIRECTORY")?;
        if command_name == "rollback" {
            if !inputs.is_empty() {
                return Err("rollback takes no package arguments".into());
            }
            return emit(&transaction::rollback(stand, profile)?);
        }
        let approved = saved_plan.as_deref().ok_or("Missing --plan PLAN.json")?;
        let archives: Vec<_> = inputs.into_iter().map(|(p, _)| p).collect();
        return emit(&transaction::apply(stand, profile, approved, &archives)?);
    }
    let mut packages = Vec::new();
    let mut ids = BTreeSet::new();
    let mut requested_ids = Vec::new();
    let mut archives = Vec::new();
    for (path, requested) in inputs {
        let package =
            package::read_package(&path).map_err(|error| format!("{}: {error}", path.display()))?;
        if !ids.insert(package.manifest.id.clone()) {
            return Err(format!("Duplicate package ID {}", package.manifest.id));
        }
        if requested {
            requested_ids.push(package.manifest.id.clone());
        }
        packages.push(package);
        archives.push(path);
    }
    if let Some(stand) = stand {
        let install = plan::create(&stand, &packages, &requested_ids)?;
        if let Some(output) = output {
            transaction::stage(&stand, &output, &install, &packages, &archives)?;
        }
        emit(&install)
    } else {
        #[derive(Serialize)]
        struct Verified<'a> {
            manifest: &'a package::Manifest,
            archive_sha256: &'a str,
        }
        let verified: Vec<_> = packages
            .iter()
            .map(|p| Verified {
                manifest: &p.manifest,
                archive_sha256: &p.archive_sha256,
            })
            .collect();
        emit(&verified)
    }
}

fn main() -> ExitCode {
    match run(std::env::args_os().skip(1)) {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("{error}");
            ExitCode::FAILURE
        }
    }
}

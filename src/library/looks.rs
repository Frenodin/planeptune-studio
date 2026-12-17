//! Opt-in per-hero skins. The profile stores a stable form key and pins the
//! chosen archive hash. A new archive cannot silently inherit an old approval.
use super::*;

const ROOT: &str = "BepInEx/plugins/StudioLooks/";
const ADAPTER: &str = "local.svs.studio.looks";
const BUILD: &str = "11797782";

#[derive(Serialize)]
pub(super) struct Offer {
    owner: String,
    version: String,
    pub sha: String,
    id: String,
    ru: String,
    en: String,
    path: String,
    #[serde(skip)]
    assets: BTreeSet<String>,
}

#[derive(Serialize)]
pub(super) struct Slot {
    pub token: String,
    pub selected: Option<String>,
    hero: u32,
    pub offers: Vec<Offer>,
}

fn mount(value: &Value) -> bool {
    value.as_str().is_some_and(|s| s.len() == 7 && s.starts_with("LOC_T0")
        && (b'1'..=b'9').contains(&s.as_bytes()[6]))
}

fn vector(value: &Value, min: f64, max: f64) -> bool {
    value.as_array().is_some_and(|v| v.len() == 3 && v.iter()
        .all(|n| n.as_f64().is_some_and(|f| (min..=max).contains(&f))))
}

fn processors() -> &'static Value {
    static TABLE: std::sync::OnceLock<Value> = std::sync::OnceLock::new();
    TABLE.get_or_init(|| serde_json::from_str(include_str!("processors-11797782.json"))
        .expect("stock HDD processors"))
}

fn glow_ok(doc:&Value, part:&Value) -> bool {
    let g=&part["glow"];
    if part["mode"]!="replace" || !g.as_object().is_some_and(|o|o.len()==3)
        || !g["power"].as_f64().is_some_and(|p|(0.0..=8.0).contains(&p))
        || !g["color"].as_str().is_some_and(|s|s.len()==6 && s.bytes().all(|b|b.is_ascii_hexdigit())) {
        return false;
    }
    let Some(address)=part["address"].as_str() else {return false;};
    if address=="studio.prism" {
        return g["mask"]=="lines" || ((g["mask"]=="energy" || g["mask"]=="both")
            && matches!(part["socket"].as_str(),Some("LOC_T08"|"LOC_T09")));
    }
    if g["mask"]!="native" {return false;}
    let Some(key)=part["slot"].as_str() else {return false;};
    if address=="stock" {
        let mount=&processors()[doc["target"]["hero"].to_string()][key];
        return mount["emission"]==true && mount["model"]==doc["bindings"][key]["model"];
    }
    match address.split('/').collect::<Vec<_>>().as_slice() {
        ["svs.processor", donor, key, _, _] => processors()[*donor][*key]["emission"]==true,
        _ => false,
    }
}

#[test]
fn prism_masks_follow_wings() {
    let mut part=serde_json::json!({"address":"studio.prism","mode":"replace","socket":"LOC_T08",
        "glow":{"mask":"energy","color":"FE37ac","power":3.0}});
    assert!(glow_ok(&Value::Null,&part));
    part["socket"]="LOC_T02".into();
    assert!(!glow_ok(&Value::Null,&part));
    part["glow"]["mask"]="lines".into();
    assert!(glow_ok(&Value::Null,&part));
    part["glow"]["power"]=9.into();
    assert!(!glow_ok(&Value::Null,&part));
}

fn compatible_processor(doc: &Value, part: &Value, stock: &Value) -> bool {
    let table = processors();
    let Some(address) = part["address"].as_str() else { return false; };
    let fields = address.split('/').collect::<Vec<_>>();
    let ["svs.processor", donor, key, model, rig] = fields.as_slice() else { return false; };
    let hero = doc["target"]["hero"].to_string();
    let Some(slot) = part["slot"].as_str() else { return false; };
    let from = &table[*donor][*key];
    let to = &table[&hero][slot];
    let binding = &doc["bindings"][slot];
    *donor != hero && stock[*donor]["skeleton"] == *rig && from["model"] == *model
        && mount(&part["slot"]) && part["socket"] == slot && part["mode"] == "replace"
        && part.get("sha").is_none() && from["kind"] == to["kind"]
        && from["side"] == to["side"] && from["parent"] == to["parent"]
        && to["side"] == binding["side"] && to["parent"] == binding["parent"]
        && to["model"] == binding["model"]
}

#[test]
fn processors_match_side_rig_and_mount() {
    let stock: Value = serde_json::from_str(include_str!("looks-11797782.json")).unwrap();
    let doc = serde_json::json!({"target":stock["1"], "bindings":{
        "LOC_T08":{"model":"A1007_001","parent":"Character1_Reference","side":1},
        "LOC_T06":{"model":"A1005_001","parent":"Character1_RightFoot","side":1}}});
    let edit = |donor:&str, key:&str, model:&str, dest:&str| serde_json::json!({
        "slot":dest,"socket":dest,"mode":"replace",
        "address":format!("svs.processor/{donor}/{key}/{model}/{}",stock[donor]["skeleton"].as_str().unwrap())});
    assert!(compatible_processor(&doc,&edit("4","LOC_T09","A1607_001","LOC_T08"),&stock));
    assert!(!compatible_processor(&doc,&edit("4","LOC_T08","A1608_001","LOC_T08"),&stock));
    assert!(!compatible_processor(&doc,&edit("2","LOC_T06","A1205_001","LOC_T06"),&stock));
    assert!(!compatible_processor(&doc,&edit("4","LOC_T09","A1600_001","LOC_T08"),&stock));
}

fn style_ok(part: &Value) -> bool {
    let rgb = |s: &Value| s.as_str().is_some_and(|s| s.len() == 6 && s.bytes().all(|c| c.is_ascii_hexdigit()));
    if !part.as_object().is_some_and(|o| o.len() == 5) || (part["tint"] != "" && !rgb(&part["tint"])) {
        return false;
    }
    match part["slot"].as_str() {
        Some("hair") => part["back"].as_f64().is_some_and(|v| (0.5..=1.3).contains(&v))
            && part["front"].as_f64().is_some_and(|v| (0.75..=1.15).contains(&v)),
        Some("face") => rgb(&part["ink"]) && matches!(part["symbol"].as_str(),
            Some("stock"|"none"|"diamond"|"star"|"ring"|"cross")),
        _ => false,
    }
}

#[test]
fn head_styles_have_independent_limits() {
    let mut p = serde_json::json!({"slot":"face","tint":"","ink":"ffeab0","symbol":"diamond","mode":"style"});
    assert!(style_ok(&p));
    p["symbol"]="unknown".into();
    assert!(!style_ok(&p));
    let mut p = serde_json::json!({"slot":"hair","tint":"112233","front":1,"back":0.55,"mode":"style"});
    assert!(style_ok(&p));
    p["front"]=0.55.into();
    assert!(!style_ok(&p));
}

fn transition_ok(t: &Value) -> bool {
    let bounded = |v: &Value, min, max| v.as_i64().is_some_and(|x| (min..=max).contains(&x));
    if !t.as_object().is_some_and(|o| o.len() == 5)
        || !bounded(&t["ms"],400,3000) || !bounded(&t["count"],4,24)
        || !matches!(t["shape"].as_str(),Some("halo"|"petals"|"nova"|"none"))
        || !t["color"].as_str().is_some_and(|s| s.len()==6 && s.bytes().all(|c| c.is_ascii_hexdigit()))
    { return false; }
    let Some(keys) = t["keys"].as_array() else { return false; };
    if !(1..=12).contains(&keys.len()) { return false; }
    let mut time = 0;
    for k in keys {
        if !k.as_array().is_some_and(|row| row.len()==6) || !bounded(&k[0],time+1,99)
            || !bounded(&k[1],0,65) || !bounded(&k[2],-180,180)
            || !bounded(&k[3],40,180) || !bounded(&k[4],0,230) || !bounded(&k[5],-720,720)
        { return false; }
        time=k[0].as_i64().unwrap();
    }
    true
}

#[test]
fn transition_only_look_checks_keys() {
    let mut doc=serde_json::json!({"parts":[]});
    assert!(parts(&doc,"test").is_none());
    doc["transition"]=serde_json::json!({"ms":900,"shape":"halo","color":"22ffdd","count":10,
        "keys":[[20,0,-45,60,10,-10],[90,30,0,180,180,480]]});
    assert!(parts(&doc,"test").is_some());
    for (column,n) in [(0,20),(1,66),(2,181),(3,39),(4,231),(5,-721)] {
        let mut bad=doc.clone();
        bad["transition"]["keys"][1][column]=serde_json::json!(n);
        assert!(parts(&bad,"test").is_none());
    }
}

fn parts(doc: &Value, owner: &str) -> Option<BTreeSet<String>> {
    if doc.get("transition").is_some_and(|t| !transition_ok(t)) {return None;}
    let mut assets = BTreeSet::new();
    let mut slots = BTreeSet::new();
    for part in doc["parts"].as_array()? {
        let slot=part["slot"].as_str()?;
        if !slots.insert(slot) {return None;}
        if part["mode"]=="style" {
            if !style_ok(part) {return None;}
            continue;
        }
        if part["mode"]=="hide" && (mount(&part["slot"]) || matches!(slot,"face"|"hair")) {continue;}
        let pair_ok=match slot {
            "body" => part["socket"]==slot && part["address"]=="studio.prism",
            "gloveR"|"gloveL" => part["socket"]==slot && part["address"]!="stock",
            _ => mount(&part["slot"]) && mount(&part["socket"]),
        };
        if !pair_ok || part["mode"]!="replace"
            || !vector(&part["offset"],-5.,5.) || !vector(&part["rotation"],-360.,360.)
            || !vector(&part["scale"],0.01,10.) {return None;}
        match part["address"].as_str()? {
            "stock" | "marker.diamond" | "studio.prism" => {},
            s if s.starts_with("svs.processor/") => {}, // resolved against stock in scan
            s if s.starts_with("assets/") && s.ends_with(".prefab") && !s.contains("..") && !s.contains('\\') => {
                let digest=part["sha"].as_str().filter(|s| digest_ok(s))?;
                assets.insert(format!("{ROOT}Assets/{owner}/{digest}.bundle"));
            },
            _ => return None,
        }
    }
    (!slots.is_empty() || doc.get("transition").is_some()).then_some(assets)
}

pub(super) fn scan(store:&Store,index:&Index,name:&str,sources:&mut [Source]) -> Result<Vec<Slot>> {
    let mut groups=BTreeMap::new();
    let mut known=None;
    for (owner,sha) in &index.profiles[name] {
        let r=&index.packages[sha];
        let m=&r.manifest;
        let mut available=BTreeSet::new();
        let mut required=BTreeSet::new();
        let mut heroes=BTreeSet::new();
        for (f,offset) in m.files.iter().zip(&r.offsets) {
            let path=f.path.to_ascii_lowercase();
            if !path.starts_with("bepinex/plugins/studiolooks/looks/") &&
                !path.starts_with("bepinex/plugins/studiolooks/assets/") && !path.ends_with(".svslook.json") {continue;}
            let invalid=|| format!("Invalid HDD look or missing StudioLooks dependency: {}",f.path);
            if f.kind!="resource" || m.game_build!=BUILD || !m.dependencies.iter().any(|d| d.id==ADAPTER) {
                return Err(invalid());
            }
            let adapter=index.profiles[name].get(ADAPTER).ok_or_else(invalid)?;
            if !version_matches(&index.packages[adapter].manifest.version,">=1.1.0 <2.0.0")? {
                return Err("Incompatible StudioLooks adapter. Expected >=1.1.0 <2.0.0".into());
            }
            if f.path==format!("{ROOT}Assets/{owner}/{}.bundle",f.sha256) && f.size<=64*1024*1024 {
                available.insert(f.path.clone());
                continue;
            }
            let doc:Value=serde_json::from_slice(&fields::bytes(store,sources,sha,*offset,f)?).map_err(message)?;
            let target=&doc["target"];
            let hero=target["hero"].as_u64().filter(|n| (1..=8).contains(n)).ok_or_else(invalid)? as u32;
            let stock=known.get_or_insert_with(||serde_json::from_str::<Value>(include_str!("looks-11797782.json")).expect("stock HDD targets"));
            let id=doc["id"].as_str().ok_or_else(invalid)?;
            if doc["format"]!=1 || doc["build"]!=BUILD || target!=&stock[hero.to_string()]
                || id.is_empty() || id.len()>48 || !id.as_bytes()[0].is_ascii_lowercase()
                || !id.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c==b'_' || c==b'-')
                || f.path!=format!("{ROOT}Looks/{owner}/{id}.svslook.json") || !heroes.insert(hero) {
                return Err(invalid());
            }
            let title=|key:&str|doc[key].as_str().filter(|s|!s.trim().is_empty() && s.chars().count()<=80)
                .map(str::to_owned).ok_or_else(invalid);
            let assets=parts(&doc,owner).ok_or_else(invalid)?;
            if doc.get("transition").is_some() &&
                !version_matches(&index.packages[adapter].manifest.version,">=1.6.0 <2.0.0")? {
                return Err(invalid());
            }
            for part in doc["parts"].as_array().ok_or_else(invalid)? {
                if part["mode"]=="style" &&
                    !version_matches(&index.packages[adapter].manifest.version,">=1.5.0 <2.0.0")? {
                    return Err(invalid());
                }
                if part.get("glow").is_some() && (!glow_ok(&doc,part)
                    || !version_matches(&index.packages[adapter].manifest.version,">=1.4.0 <2.0.0")?) {
                    return Err(invalid());
                }
                if part["address"].as_str().is_some_and(|s| s.starts_with("svs.processor/"))
                    && (!compatible_processor(&doc,part,stock)
                        || !version_matches(&index.packages[adapter].manifest.version,">=1.3.0 <2.0.0")?) {
                    return Err(invalid());
                }
                if (part["address"]=="studio.prism" || matches!(part["slot"].as_str(),Some("gloveR"|"gloveL")))
                    && !version_matches(&index.packages[adapter].manifest.version,">=1.2.0 <2.0.0")? {
                    return Err("This look needs StudioLooks 1.2 or newer".into());
                }
                for key in ["slot","socket"] {
                    if let Some(slot)=part[key].as_str() {
                        let binding=&doc["bindings"][slot];
                        if !binding["model"].is_string() || !binding["parent"].is_string()
                            || !binding["node"].is_string() || (mount(&part[key]) && binding["node"]!=slot) {
                            return Err(invalid());
                        }
                    }
                }
            }
            required.extend(assets.iter().cloned());
            let group=groups.entry(hero).or_insert_with(||{
                let token=format!("{:x}",Sha256::digest(format!("look-v1/{BUILD}/{hero}/HDD")));
                let selected=index.choices.get(name).and_then(|c| c.get(&token)).cloned();
                Slot{hero,token,selected,offers:Vec::new()}
            });
            group.offers.push(Offer{owner:owner.clone(),version:m.version.clone(),sha:sha.clone(),
                id:id.to_string(),ru:title("ru")?,en:title("en")?,path:f.path.clone(),assets});
        }
        if required!=available {return Err(format!("HDD look assets do not match {owner}"));}
    }
    for slot in groups.values_mut() {
        slot.selected=slot.selected.take().filter(|s| slot.offers.iter().any(|o| &o.sha==s));
    }
    Ok(groups.into_values().collect())
}

pub(super) fn filter(slots:&[Slot],plan:&mut plan::InstallPlan)->Result<()> {
    let mut wanted=BTreeSet::new();
    for slot in slots {
        for o in &slot.offers {
            if Some(&o.sha)==slot.selected.as_ref() {
                wanted.insert(o.path.as_str());
                wanted.extend(o.assets.iter().map(String::as_str));
            }
        }
    }
    for step in &mut plan.steps {
        step.files.retain(|f| {
            let controlled=f.path.strip_prefix(ROOT).is_some_and(|p|p.starts_with("Looks/") || p.starts_with("Assets/"));
            !controlled || wanted.remove(f.path.as_str())
        });
    }
    if let Some(path)=wanted.first() {return Err(format!("Missing selected HDD look: {path}"));}
    Ok(())
}

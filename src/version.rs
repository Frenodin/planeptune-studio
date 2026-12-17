pub(crate) fn release(text: &str) -> Result<[u64; 3], String> {
    let invalid = || format!("expected major.minor.patch: '{text}'");
    let mut parts = text.split('.');
    let mut number = [0; 3];
    for component in &mut number {
        let token = parts.next().ok_or_else(invalid)?;
        if token.is_empty()
            || !token.bytes().all(|b| b.is_ascii_digit())
            || (token.len() > 1 && token.starts_with('0'))
        {
            return Err(invalid());
        }
        *component = token.parse().map_err(|_| invalid())?;
    }
    if parts.next().is_some() {
        return Err(invalid());
    }
    Ok(number)
}

pub fn version_matches(version: &str, requirement: &str) -> Result<bool, String> {
    let version = release(version)?;
    if requirement.trim().is_empty() {
        return Err("empty version requirement".into());
    }
    let mut matched = true;
    for token in requirement.split_ascii_whitespace() {
        let op = [">=", "<=", ">", "<", "="]
            .into_iter()
            .find(|op| token.starts_with(op))
            .unwrap_or("");
        let bound = release(&token[op.len()..])?;
        matched &= match op {
            ">=" => version >= bound,
            "<=" => version <= bound,
            ">" => version > bound,
            "<" => version < bound,
            _ => version == bound,
        };
    }
    Ok(matched)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn parses_complete_sdk_ranges_numerically() {
        assert!(version_matches("1.11.0", ">=1.2.0 <2.0.0").unwrap());
        assert!(!version_matches("2.0.0", ">=1.0.0 <2.0.0").unwrap());
        assert!(version_matches("1.0.0", "=1.0.0").unwrap());
        assert!(version_matches("1.0.0", "<1.0.0 broken").is_err());
        assert!(version_matches("1.0.0", ">=01.0.0").is_err());
    }
}

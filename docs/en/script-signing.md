# Sign your own package with the SDK

A signature associates a specific `.svsmod` file with an author certificate. The manager displays the certificate fingerprint and file hash separately. This example creates a local test signature for your own practice build. You can leave the game closed.

## Prepare the archive and tools

1. Create project `studio.atlas` version `1.0.0` with the [visit counter](script-state.md). Test two `field.enter` calls and [export](script-packages.md) a fresh archive. Include any [profile settings](profile-schema.md) before signing.
2. Create a folder named `StudioAtlasDemo` under your home directory and place a copy of `studio.atlas-1.0.0.svsmod` there. Use a fresh unsigned ZIP32 package with no archive comment.
3. Open PowerShell 7.4 or newer in the Studio version directory where `SDK` sits next to the executable. You need `New-TestIdentity.ps1`, `Identity.ps1` and `Sign-Mod.ps1` in `SDK/Signing`. In the [repository](https://github.com/Frenodin/planeptune-studio/tree/v0.1-beta.1/signing) their directory is `signing`.

```powershell
$kit = Join-Path (Get-Location).Path 'SDK/Signing'
$demo = Join-Path $HOME 'StudioAtlasDemo'
$archive = Join-Path $demo 'studio.atlas-1.0.0.svsmod'
$public = Join-Path $demo 'AtlasDemo.cer'
Get-Item -LiteralPath $archive
```

Check that `Get-Item` found your practice release. For a different location adjust the initial variables.

## Obtain a test certificate

On first use the next command creates a test code-signing certificate in the current Windows user's personal certificate store. The private key remains there. Only the public certificate is written to `AtlasDemo.cer`. If you already have your own valid code-signing certificate, proceed directly to signing with its fingerprint.

```powershell
$identity = & (Join-Path $kit 'New-TestIdentity.ps1') `
    -PublicFile $public -Author 'Atlas Lab Demo' | ConvertFrom-Json
$identity | Select-Object subject, sha256, expires, challenge, windowsTrusted
```

A successful pair check reports `challenge = OK`. The `windowsTrusted` field reports Windows verification and can be false for a test certificate. Repeating the command with the same file and name looks for the existing certificate in the store. A public file by itself cannot continue signing on a different computer.

The `-Author` parameter sets the certificate name. Use 1–60 letters, digits, spaces, `_`, `.` and `-` with at least one non-space character. The new test certificate has a two-year lifetime.

## Create a signed copy

```powershell
$signed = & (Join-Path $kit 'Sign-Mod.ps1') `
    -Archive $archive -Pin $identity.sha256
Get-Item -LiteralPath $signed
Get-FileHash -LiteralPath $signed -Algorithm SHA256
```

Expect `studio.atlas-1.0.0.signed.svsmod` beside the original copy. The ID and version inside are unchanged. The `-Pin` parameter takes a 64-digit hexadecimal SHA-256 fingerprint of the **certificate**. The different value from `Get-FileHash` describes the **finished archive**.

| Parameter | Effect |
|---|---|
| `-Archive` | One path or an array of paths to your own unsigned `.svsmod` files |
| `-Pin` | Fingerprint matching exactly one valid code-signing certificate with an available key in `Cert:\CurrentUser\My` |
| `-PublicTrust` | Additionally requires successful Windows certificate verification and rejects self-signed certificates. Omitted in this local exercise |
| `-InPlace` | Replaces the original archive with the signed one. Omitted here to keep the original |

## Check the result in Studio

Import the **signed** copy into a test library that does not yet contain this version. Open **Mods → Import and profiles… → Trust…**. Compare the ID, version, author fingerprint and archive hash, then review `main.lua`. A local test can show an unknown key. The user decides whether to run it under the [trust rules](trust.md).

If `.signed.svsmod` already exists, a separate output with that name will not replace it. Use a clean folder for another attempt. Rebuild a previously signed package or one with an archive comment from your own source. For changed content release a new version and sign the new export. Keep the final archive intact.

#requires -Version 7.4
param([Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
[void][IO.Directory]::CreateDirectory($Output)
& cargo test --locked --release --manifest-path "$PSScriptRoot/Cargo.toml"
if ($LASTEXITCODE){throw 'Lua tests failed'}
& cargo build --locked --release --manifest-path "$PSScriptRoot/Cargo.toml" --target-dir "$PSScriptRoot/target"
if ($LASTEXITCODE){throw 'Lua build failed'}
Copy-Item -LiteralPath "$PSScriptRoot/target/release/svs-lua.exe" -Destination $Output -Force

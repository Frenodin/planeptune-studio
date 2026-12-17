#requires -Version 7.4
[CmdletBinding()]
param(
    [string]$RuntimeFrom,
    [string]$PythonPath = 'python.exe',
    [string]$Cxx = 'clang++.exe',
    [switch]$SkipTests,
    [switch]$Release
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$out=Join-Path $root 'build/Studio'
$profile=if($Release){'release'}else{'debug'}
$envKeys=@('CARGO_TARGET_DIR','CC','AR','CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER','RUSTFLAGS')
$original=@{}
foreach ($key in $envKeys){$original[$key]=[Environment]::GetEnvironmentVariable($key)}
Push-Location $root
try {
    $Cxx=(Get-Command $Cxx -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    $PythonPath=(Get-Command $PythonPath -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    & $PythonPath -I -B -c "import sys; sys.exit(sys.version_info < (3, 11))"
    if($LASTEXITCODE){throw 'Use Python 3.11 or newer.'}
    $llvm=Split-Path $Cxx
    $hostLine = (& rustc -vV | Select-String '^host: ').Line
    if($hostLine -eq 'host: x86_64-pc-windows-gnu') {
        $cc=Join-Path $llvm 'x86_64-w64-mingw32-clang.exe'
        if(!$env:CC){$env:CC=$cc}
        if(!$env:AR){$env:AR=Join-Path $llvm 'llvm-ar.exe'}
        if(!$env:CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER){$env:CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER=$cc}
        # LLVM-MinGW does not ship GCC's libgcc_eh. Use Rust's bundled MinGW libraries.
        if (!$env:CARGO_ENCODED_RUSTFLAGS -and $env:RUSTFLAGS -notmatch 'link-self-contained') {
            $env:RUSTFLAGS=("$env:RUSTFLAGS -C link-self-contained=yes").Trim()
        }
    }
    $env:CARGO_TARGET_DIR=Join-Path $root 'target'
    $flags=@('--locked')
    if($Release){$flags+='--release'}
    foreach($manifest in 'Cargo.toml','lua/Cargo.toml'){
        if(!$SkipTests){
            & cargo test @flags --manifest-path $manifest
            if($LASTEXITCODE){throw "Tests failed for $manifest"}
        }
        & cargo build @flags --manifest-path $manifest
        if($LASTEXITCODE){throw "Build failed for $manifest"}
    }
    $dest=New-Item -ItemType Directory -Force -Path $out
    $cli=Join-Path $env:CARGO_TARGET_DIR "$profile/svs-mod-manager.exe"
    & "$root/gui/Build.ps1" -Output $dest.FullName -PythonPath $PythonPath -CliPath $cli -Cxx $Cxx
    Copy-Item -LiteralPath "$env:CARGO_TARGET_DIR/$profile/svs-lua.exe" -Destination $out -Force
    if($RuntimeFrom){
        & $PythonPath -I -B "$root/tools/stage_runtime.py" $RuntimeFrom $out
        if($LASTEXITCODE){throw 'Runtime staging failed.'}
    }else{
        Write-Host 'Compiled desktop binaries. Add -RuntimeFrom to stage the Beta 0.1 dependencies for launch.'
    }
} finally {
    Pop-Location
    foreach($key in $envKeys){[Environment]::SetEnvironmentVariable($key,$original[$key])}
}

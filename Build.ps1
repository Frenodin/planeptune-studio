#requires -Version 7.4
[CmdletBinding()]
param(
    [string]$RuntimeFrom,
    [string]$PythonPath = 'python.exe',
    [string]$Cxx = 'clang++.exe',
    [switch]$SkipTests,
    [switch]$Release,
    [string]$HeroesDll = (Join-Path $PSScriptRoot 'build/Heroes/StudioHeroes.dll'),
    [switch]$Installer
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$out=Join-Path $root 'build/Studio'
if($Installer){
    if(!$RuntimeFrom){throw 'Use -RuntimeFrom with the original 0.1 Beta.1 version directory.'}
    $Release=$true
}
if($RuntimeFrom){
    $RuntimeFrom=(Get-Item -LiteralPath $RuntimeFrom).FullName
    $HeroesDll=[IO.Path]::GetFullPath($HeroesDll,(Get-Location).Path)
}
$profile=if($Release){'release'}else{'debug'}
$envKeys=@('CARGO_TARGET_DIR','CC','AR','CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER','RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS')
$original=@{}
foreach ($key in $envKeys){$original[$key]=[Environment]::GetEnvironmentVariable($key)}
Push-Location $root
try {
    $PythonPath=(Get-Command $PythonPath -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    & $PythonPath -I -B -c "import sys; sys.exit(sys.version_info < (3, 11))"
    if($LASTEXITCODE){throw 'Use Python 3.11 or newer.'}
    if($RuntimeFrom){
        $stager=@("$root/tools/stage_runtime.py",$RuntimeFrom,$out,'--heroes',$HeroesDll)
        if($Installer){
            $stager[0]="$root/tools/package_installer.py"
            $stager+=@('--shell',"$PSHOME/pwsh.exe")
        }
        & $PythonPath -I -S -B -X utf8 @stager --check
        if($LASTEXITCODE){throw 'Check the runtime and Heroes adapter before building.'}
    }
    $Cxx=(Get-Command $Cxx -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    $llvm=Split-Path $Cxx
    $hostLine = (& rustc -vV | Select-String '^host: ').Line
    if($Installer){
        if($hostLine -ne 'host: x86_64-pc-windows-gnu'){throw 'The installer requires Rust x86_64-pc-windows-gnu.'}
        $cargoHome=if($env:CARGO_HOME){$env:CARGO_HOME}else{Join-Path $HOME '.cargo'}
        $env:CARGO_ENCODED_RUSTFLAGS=@('-C','link-self-contained=yes','-C','link-arg=-Wl,--no-insert-timestamp',
            "--remap-path-prefix=$root=/studio/Source","--remap-path-prefix=$cargoHome=/studio/cargo") -join [char]31
    }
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
        # Installer builds use the verified worker paired with the original SDK package.
        if($Installer -and $manifest -eq 'lua/Cargo.toml'){continue}
        & cargo build @flags --manifest-path $manifest
        if($LASTEXITCODE){throw "Build failed for $manifest"}
    }
    $dest=New-Item -ItemType Directory -Force -Path $out
    $cli=Join-Path $env:CARGO_TARGET_DIR "$profile/svs-mod-manager.exe"
    & "$root/gui/Build.ps1" -Output $dest.FullName -PythonPath $PythonPath -CliPath $cli -Cxx $Cxx -Deterministic:$Installer
    if(!$Installer){Copy-Item -LiteralPath "$env:CARGO_TARGET_DIR/$profile/svs-lua.exe" -Destination $out -Force}
    if($RuntimeFrom){
        & $PythonPath -I -S -B -X utf8 @stager
        if($LASTEXITCODE){throw 'Runtime staging failed.'}
    }else{
        Write-Host 'Compiled desktop binaries. Add -RuntimeFrom to stage the Beta 0.1 dependencies for launch.'
    }
} finally {
    Pop-Location
    foreach($key in $envKeys){[Environment]::SetEnvironmentVariable($key,$original[$key])}
}

#requires -Version 7.4
# -Online fetches and verifies the pinned asset. These tests never launch a downloaded executable.
param([string]$Asset,[switch]$Online)
$ErrorActionPreference='Stop'
$case=[IO.Directory]::CreateTempSubdirectory("studio-fix-download-").FullName
try {
@'
using System;
using System.IO;
using System.Threading;
using Studio.Setup;
using Svs.ModManager;
class Test {
    static void Check(bool value,string label) { if (!value) throw new Exception(label); }
    static void Reject(string file) {
        try {
            FixDownload.VerifyAndUse(file, f => { throw new Exception("Untrusted installer accepted"); }, CancellationToken.None);
            throw new Exception("Expected size or hash check");
        } catch (InvalidDataException) {}
    }
    static int Main(string[] args) {
        string game=AppDomain.CurrentDomain.BaseDirectory;
        Check(!FixDownload.Missing(game),"offered for non-game");
        File.WriteAllText(Path.Combine(game,FixRequirement.GameExe),"");
        Check(FixDownload.Missing(game),"not offered for clean game");
        var plugin=Path.Combine(game,@"BepInEx\plugins");
        Directory.CreateDirectory(Path.Combine(plugin,"SvsFix"));
        foreach(var rel in new[]{@"SvsFix.dll",@"SvsFix\SvsFix.dll"}){
            var path=Path.Combine(plugin,rel);
            File.WriteAllText(path,"unknown");
            Check(!FixDownload.Missing(game),"offered overwrite for "+rel);
            File.Delete(path);
        }
        var invalid=Path.Combine(game,"invalid.bin");
        File.WriteAllText(invalid,"not an installer");
        Reject(invalid);
        using (var f=File.OpenWrite(invalid)) f.SetLength(FixDownload.Bytes);
        Reject(invalid);
        try {
            FixDownload.Fetch(p=>{},new CancellationToken(true),f=>{throw new Exception("Cancelled download used");});
            throw new Exception("Ignored cancellation");
        } catch (OperationCanceledException) {}
        Console.WriteLine("Missing, existing, wrong size, wrong SHA-256, cancellation OK");
        bool called=false;
        Action<string> accept=path=>{
            try {
                using (File.OpenWrite(path)) throw new Exception("No verification lock");
            } catch (IOException) {}
            called=true;
        };
        if(args[0]!="-"){
            FixDownload.VerifyAndUse(args[0],accept,CancellationToken.None);
            Check(called,"valid local release rejected");
            Console.WriteLine("Local verification and read lock OK");
        }
        if(args[1]=="True") {
            called=false;
            int last=-1;string download=null;
            FixDownload.Fetch(p=>{Check(p>last && p<=100,"progress");last=p;},CancellationToken.None,
                path=>{accept(path);download=path;});
            Check(called && last==100,"download verification");
            Check(!File.Exists(download),"temporary file left behind");
            Console.WriteLine("GitHub download, SHA-256, progress and cleanup OK");
        }
        return 0;
    }
}
'@ | Set-Content -LiteralPath "$case\Test.cs" -Encoding UTF8
    $framework="$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319"
    & "$framework\csc.exe" /nologo /codepage:65001 /platform:x64 "/out:$case\Test.exe" "$case\Test.cs" "$PSScriptRoot\FixDownload.cs" "$PSScriptRoot\FixRequirement.cs"
    if($LASTEXITCODE){throw 'Compile Fix test'}
    $file=if($Asset){(Get-Item -LiteralPath $Asset).FullName}else{'-'}
    & "$case\Test.exe" $file "$([bool]$Online)"
    if($LASTEXITCODE){throw 'Fix download test failed'}
}finally{
    if([IO.Path]::GetDirectoryName($case) -eq [IO.Path]::GetTempPath().TrimEnd('\') -and (Split-Path $case -Leaf).StartsWith("studio-fix-download-")) {
        Remove-Item -LiteralPath $case -Recurse -Force
    }
}

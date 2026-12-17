param([string]$File,[string]$Case,[string]$GamePath,[string]$Expected)
$ErrorActionPreference='Stop'
$folder=(Get-Item "$Case/Studio").FullName
$sample="$folder/UserData/Projects/example.txt"
if((Get-Content $sample -Raw).Trim() -ne 'test-saved-work'){throw 'Use isolated upgrade fixture'}
$original=(Get-FileHash $sample).Hash
$asm=[Reflection.Assembly]::LoadFile((Get-Item $File).FullName)
$previous=[Studio.Setup.Install]::State($folder)[1]
if(!$previous -or $previous -eq $Expected){throw 'Need older rollback target'}
function Invoke-InstalledVersion([bool]$rollback,[string]$want) {
    $null=[Studio.Setup.Install]::Run($folder,$GamePath,$false,$rollback,[Action[int]]{param($v)},[Func[bool]]{return $false})
    $now=[Studio.Setup.Install]::State($folder)
    if($now[0] -ne $want -or (Get-FileHash $sample).Hash -ne $original){throw 'version or project mismatch'}
    "rollback=$rollback state=$now saved project OK"
}
Invoke-InstalledVersion $true $previous
Invoke-InstalledVersion $false $Expected
Invoke-InstalledVersion $false $Expected
Invoke-InstalledVersion $true $previous
$test=(Get-Item "$folder/$Expected/Planeptune.portable").FullName
$bytes=[IO.File]::ReadAllBytes($test)
try {
    [IO.File]::AppendAllText($test,'bad')
    try {Invoke-InstalledVersion $true $Expected;throw 'Accepted changed file'}catch{
        if($_.Exception.GetBaseException().Message -ne 'Planeptune.portable'){throw}
        if([Studio.Setup.Install]::State($folder)[0] -ne $previous){throw 'Switched on error'}
        'Changed file detected, active version unchanged'
    }
}finally{[IO.File]::WriteAllBytes($test,$bytes)}
Invoke-InstalledVersion $true $Expected
$cancel=Join-Path $Case ('Cancelled-'+$Expected)
if(Test-Path $cancel){throw 'Existing cancel fixture'}
try {
    $null=[Studio.Setup.Install]::Run($cancel,$GamePath,$false,$false,[Action[int]]{param($v)},[Func[bool]]{return $true})
    throw 'Cancellation ignored'
}catch{if($_.Exception.GetBaseException() -isnot [OperationCanceledException]){throw}}
if(Get-ChildItem $cancel -Force|Where-Object Name -ne 'studio-update.lock'){throw 'Incomplete cancellation'}
'Cancelled before activation, staging cleared'

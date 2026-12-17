param([Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
Add-Type -Path "$PSScriptRoot/../gui/ScriptGraph.cs","$PSScriptRoot/../editor/Package/BattleRule.cs"
$graph=[Planeptune.Rules.BattleRule].Assembly.GetType("Svs.ModManager.RuleGraph")
$method=$graph.GetMethod("Lua",[Reflection.BindingFlags]"NonPublic,Static")
$rules=[Planeptune.Rules.BattleRule[]]@(
    [Planeptune.Rules.BattleRule]@{signal=1;amount=10;hp=50;limit=1},
    [Planeptune.Rules.BattleRule]@{after=1;signal=0;hp=100;amount=5;seconds=2;action=1;limit=2},
    [Planeptune.Rules.BattleRule]@{after=2;signal=2;hp=100;amount=90;action=2}
)
$source=$method.Invoke($null,@(110,$rules))
[IO.File]::WriteAllText("$Output/graph.lua",$source)
$state=@{}
$native=[Planeptune.Rules.BattleLogic]::new($rules)
$hp=100
for($second=0;$second -le 10;$second++){
    if($second -eq 1){$hp=50}
    if($second -eq 7){$hp=70}
    $name=if($second -eq 0){'battle.start'}elseif($second -eq 1){'battle.hit'}else{'timer'}
    $snapshot=@{battle=@{current=@{active=$true;seconds=$second}};enemy=@{'110'=@{hp=$hp;maxHp=100}}}
    $line=@{protocol=1;mode='run';source=$source;world=$snapshot;state=$state;event=$name}|ConvertTo-Json -Compress -Depth 10
    $result=$line|& "$Output/svs-lua.exe" | ConvertFrom-Json -AsHashtable
    if(!$result.ok -or !$result.handled){throw ($result|ConvertTo-Json)}
    $state=$result.state
    $expected=$native.Sample($hp,100,$second,$null)
    foreach($command in $result.commands){
        if($command.op -ne 'battle.hp' -or $command.args[0] -ne 110){throw 'command'}
        $hp=$command.args[1]
    }
    "$second $hp $expected"
    if($hp -ne $expected){throw 'graph'}
}

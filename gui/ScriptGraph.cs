using System;
using System.Globalization;
using System.Text;
using Planeptune.Rules;

namespace Svs.ModManager {
    internal sealed partial class RuleGraph {
        internal static string Lua(int target,BattleRule[] rules){
            if(target<=0 || rules.Length>12)throw new ArgumentException("Battle rules");
            var s=new StringBuilder("local target = "+target+"\r\nlocal rules = {\r\n");
            for(int i=0;i<rules.Length;i++){
                var r=rules[i];if(!r.Valid(i))throw new ArgumentException("Battle rule "+(i+1));
                s.AppendFormat(CultureInfo.InvariantCulture,
                    "    {{after={0}, signal={1}, hp={2}, action={3}, amount={4}, seconds={5}, limit={6}}},\r\n",
                    r.after,r.signal,r.hp,r.action,r.amount,r.seconds,r.limit);
            }
            s.Append(@"}
local get, set = svs.state.get, svs.state.set
local function sample()
    local battle = svs.battle.get()
    if not battle or not battle.active then return end
    local enemy = svs.enemy.get(target)
    if not enemy or enemy.hp == 0 or enemy.maxHp <= 0 then return end
    local value, max, now = enemy.hp, enemy.maxHp, battle.seconds
    local last = get('last') or 0
    local lost, gained = value < last, last > 0 and value > last
    for i, rule in ipairs(rules) do
        local count = get('runs' .. i) or 0
        if count < rule.limit and (rule.after == 0 or (get('runs' .. rule.after) or 0) > 0) then
            local ready = get('ready' .. i)
            if not ready then
                ready = now + (rule.signal == 0 and rule.seconds or 0)
                set('ready' .. i, ready)
            end
            local signal = rule.signal == 0 or rule.signal == 1 and lost or rule.signal == 2 and gained
            if now >= ready and signal and value * 100 <= max * rule.hp then
                local amount = math.max(1, (max * rule.amount + 50) // 100)
                local result = rule.action == 0 and value + amount or rule.action == 1 and value - amount or amount
                value = math.max(1, math.min(max, result))
                set('ready' .. i, now + rule.seconds)
                set('runs' .. i, count + 1)
            end
        end
    end
    if value ~= enemy.hp then svs.battle.hp(target, value) end
    set('last', value)
end
svs.on('battle.start', function()
    set('last', nil)
    for i in ipairs(rules) do
        set('runs' .. i, nil)
        set('ready' .. i, nil)
    end
    sample()
end)
svs.on('battle.hit', sample)
svs.on('timer', sample)
");
            return s.ToString().Replace("\r\n","\n").Replace("\n","\r\n");
        }
    }
}

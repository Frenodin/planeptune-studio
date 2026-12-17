"""Portrait slots and per-form voice overrides, build 11797782."""
import hashlib
import io
import re
import wave
from pathlib import Path
from editor_text import tr

PORTRAITS=("normal","hdd","next","card","hdd-card","damage","hdd-damage","dead","hdd-dead")
CATEGORIES="""101 MENU_ITEM_EFFECT_HEAL
102 MENU_ITEM_EFFECT_REVIVE
103 MENU_ITEM_EFFECT_SPECIAL
111 MENU_EQUIP_WEAPOIN
112 MENU_EQUIP_GUARD
113 MENU_EQUIP_COSTUME
114 MENU_EQUIP_ACCESSORY
115 MENU_EQUIP_ACCESSORY_LOCATE
121 MENU_DISC_CREATE_CHECK
122 MENU_DISC_CREATE_DECIDE
123 MENU_DISC_INTERRUPTION_CHECK
124 MENU_DISC_INTERRUPTION_DECIDE
125 MENU_DISC_COMPLETE
126 MENU_DISC_RESULT_NORMAL
127 MENU_DISC_RESULT_SUCCESS
128 MENU_DISC_RESULT_GREAT_SUCCESS
129 MENU_DISC_EVENT_OCCUR
141 MENU_PARTY_IN
142 MENU_PARTY_OUT
143 MENU_PARTY_LEADER
144 MENU_PARTY_LILY
145 MENU_TACTICS_DECIDE
151 MENU_TWEET_OPEN
152 MENU_TWEET_FAVORITE
153 MENU_TWEET_NOTICE_CHECK
154 MENU_TWEET_ORDER_CHECK_ACHIEVE
155 MENU_TWEET_ORDER_CHECK_ACTIVE
156 MENU_TWEET_ORDER_CHECK_COMPLETE
157 MENU_TWEET_BOOKMARK_REWARD
201 WORLD_SELECT_DUNGEON
202 WORLD_SELECT_TOWN
203 WORLD_DUNGEON_DECIDE
204 WORLD_LEAVE_IT
301 DUNGEON_START
302 DUNGEON_JUMP
303 DUNGEON_SYMBOL_ATTACK
304 DUNGEON_MAP_OPEN
305 DUNGEON_AUTO_HEAL
306 DUNGEON_LEAVE_IT
307 DUNGEON_LEAVE_IT_SPECIAL
308 DUNGEON_TOGETHER_DEFALT
309 DUNGEON_TOGETHER_OVER_TAKE
310 DUNGEON_DISCOVERY_COMMON
311 DUNGEON_DISCOVERY_CLOSE_DOOR
312 DUNGEON_DISCOVERY_CLOSE_LADDER
313 DUNGEON_DISCOVERY_TREASURE
314 DUNGEON_DISCOVERY_CAMERA
315 DUNGEON_DISCOVERY_SENSOR
316 DUNGEON_ORDER_ITEM
317 DUNGEON_ORDER_COMPLETE
351 GIMMICK_ACCESS_COMMON
352 GIMMICK_ACCESS_LADDER
353 GIMMICK_LADDER_UPDOWN
354 GIMMICK_LADDER_ARRIVAL
355 GIMMICK_ACCESS_DOOR
356 GIMMICK_ACCESS_SENSOR
357 GIMMICK_ACCESS_PUSH_BLOCK
358 GIMMICK_ACCESS_TREASURE
359 GIMMICK_ACCESS_SAFEAREA
360 GIMMICK_OPEN_DOOR
401 BATTLE_ENCOUNT_NORMAL
402 BATTLE_ENCOUNT_ATTACK
403 BATTLE_ENCOUNT_BOSS
404 BATTLE_ENCOUNT_LASTBOSS
405 BATTLE_STEP
406 BATTLE_GUARD
407 BATTLE_JUST_GUARD
408 BATTLE_GUARD_BREAK
409 BATTLE_COMBO_START_POWER
410 BATTLE_COMBO_START_RAPID
411 BATTLE_COMBO_START_BREAK
412 BATTLE_COMBO_POWER
413 BATTLE_COMBO_RAPID
414 BATTLE_COMBO_BRAEK
415 BATTLE_LAST_COMBO
417 BATTLE_TRANS_A_COMPLETE
418 BATTLE_TACTICAL_SKILL_A
419 BATTLE_TACTICAL_SKILL_B
420 BATTLE_TACTICAL_SKILL_C
421 BATTLE_TACTICAL_SKILL_D
422 BATTLE_TACTICAL_SKILL_E
424 BATTLE_TRANS_A
425 BATTLE_TRANS_RELEASE
426 BATTLE_CHAIN_START
427 BATTLE_CHAIN_ATTACK
428 BATTLE_CONTROL_CHANGE
429 BATTLE_ITEM_USE_OWN
430 BATTLE_ITEM_USE_FRIEND
431 BATTLE_ITEM_USE_ENEMY
432 BATTLE_FRIEND_SKILL_EFFECT
433 BATTLE_TACTICS_CHANGE
434 BATTLE_ENEMY_KILL
435 BATTLE_DAMAGE_NORMAL
436 BATTLE_DAMAGE_DANGER
437 BATTLE_DOWN
438 BATTLE_DEATH
439 BATTLE_REVIVE
440 BATTLE_ESCAPE_START
441 BATTLE_ESCAPE_SUCCESS
442 BATTLE_RESULT_NORMAL
443 BATTLE_RESULT_PAINFUL
444 BATTLE_RESULT_BOSS
445 BATTLE_RESULT_LASTBOSS
446 BATTLE_LEVEL_UP
455 BATTLE_EXEDRIVE_A_START
456 BATTLE_EXEDRIVE_A_ATTACK
457 BATTLE_EXEDRIVE_A_FINISH
481 BATTLE_SHOUT_SHORT
482 BATTLE_SHOUT_MIDDLE
483 BATTLE_SHOUT_LONG
501 BATTLE_ENEMY_ATTACK
502 BATTLE_ENEMY_SPECIAL_ATTACK
505 BATTLE_ENEMY_KNOCKBACK
512 BATTLE_ENEMY_ANGER
601 PHOTO_MODE_LEAVE_IT
631 SHOP_BUY_DESICE
632 SHOP_BUY_NOMONEY
633 SHOP_RETURN_TOP
641 BATTLE_ARENA_SELECT_NORMAL
642 BATTLE_ARENA_SELECT_ADVANCE
643 BATTLE_ARENA_START_NORMAL
644 BATTLE_ARENA_START_ADVANCE
645 BATTLE_ARENA_RESULT_RANKUP
646 BATTLE_ARENA_RESULT_ADVANCE
647 BATTLE_ARENA_RESULT_RETIRE
648 BATTLE_ARENA_RETURN_TOP
649 BATTLE_ARENA_TRAINING_CHECK
650 BATTLE_ARENA_TRAINING_FINISH""".splitlines()
CODES={c.split()[0] for c in CATEGORIES}


def ext(slot):
    if slot in PORTRAITS:return ".png"
    if re.fullmatch("voice-[01]-[0-9]{3}",slot) and slot[8:] in CODES:return ".wav"
    raise ValueError("Unknown UI slot · "+slot)


def pcm(data):
    with wave.open(io.BytesIO(data),"rb") as w:
        chans,rate,count=w.getnchannels(),w.getframerate(),w.getnframes()
        if chans not in (1,2) or not 8000<=rate<=48000 or not 0<count<=30*rate or w.getsampwidth()!=2:
            raise ValueError(tr("Нужен WAV PCM 16 бит, 8–48 кГц, до 30 секунд.","Use 16-bit PCM WAV, 8–48 kHz, up to 30 seconds."))
        samples=w.readframes(count)
        if len(samples)!=2*count*chans:raise ValueError("WAV")
    buf=io.BytesIO()
    with wave.open(buf,"wb") as w:
        w.setparams((chans,2,rate,count,"NONE",""))
        w.writeframes(samples)
    return buf.getvalue(),f"{count/rate:.2f} s · {rate} Hz"


def lip_sync(tracks,media):
    """Validate half-open manual spans on the same 50 Hz time base as VoiceEnvelope."""
    if tracks is None:return {}
    if not isinstance(tracks,dict):raise ValueError("Lip sync")
    result={}
    for slot,track in tracks.items():
        if (not slot.startswith("voice-") or slot not in media or not isinstance(track,dict)
                or set(track)!={"sha","cues"} or track["sha"]!=hashlib.sha256(media[slot]).hexdigest()):
            raise ValueError(tr("Разметка относится к другой реплике.","Lip sync belongs to another voice line."))
        with wave.open(io.BytesIO(media[slot]),"rb") as wav:
            ticks=(wav.getnframes()*50+wav.getframerate()-1)//wav.getframerate()
        cues=track["cues"]
        if not isinstance(cues,list) or not 1<=len(cues)<=ticks:raise ValueError("Lip sync count")
        end=0
        for cue in cues:
            if (not isinstance(cue,dict) or set(cue)!={"start","duration","level"}
                    or not all(type(v) is int for v in cue.values())):raise ValueError("Lip sync cue")
            a,d=cue["start"],cue["duration"]
            if a<end or a%20 or d<20 or d%20 or a+d>ticks*20 or not 0<=cue["level"]<=4:
                raise ValueError(tr("Проверьте границы и пересечение поз рта.","Check mouth pose bounds and overlap."))
            end=a+d
        result[slot]=track
    return result


def picture(data):
    import model_preview
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        if im.format!="PNG" or min(im.size)<32 or max(im.size)>4096:
            raise ValueError(tr("Нужен PNG от 32 до 4096 пикселей.","Choose a PNG from 32 to 4096 pixels."))
        im.load()
        return data,f"{im.width} × {im.height}"


def media_path(store,slot,key):
    if not isinstance(key,str) or not re.fullmatch("[a-f0-9]{64}",key):raise ValueError("SHA-256")
    return store/"Assets"/(key+ext(slot))


def add(store,request):
    from editor import atomic
    source=Path(request["path"])
    slot=request["slot"]
    if not source.is_file() or source.stat().st_size>16*1024**2:raise ValueError(tr("PNG / WAV · 16 МБ","PNG / WAV · 16 MB"))
    data,details=(picture if ext(slot)==".png" else pcm)(source.read_bytes())
    key=hashlib.sha256(data).hexdigest()
    dest=media_path(store,slot,key)
    from resource_pool import publish
    return dict(sha=key,path=str(dest),details=details,added=publish(dest,data))


def read(store,media):
    result={}
    if not isinstance(media,dict):raise ValueError("Media")
    total=0
    for slot,key in sorted(media.items()):
        path=media_path(store,slot,key)
        total+=path.stat().st_size
        if total>128*1024**2:raise ValueError(tr("PNG + WAV · 128 МБ","PNG + WAV · 128 MB"))
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=key:raise ValueError("SHA-256 · "+slot)
        checked,_=(picture if ext(slot)==".png" else pcm)(data)
        if checked!=data:raise ValueError("WAV")
        result[slot]=data
    return result


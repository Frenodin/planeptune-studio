// Static, offline companion for the two Riders articles. All values come from the PC catalog.
;(()=>{
'use strict'
const data=window.ridersData, ru=document.documentElement.lang==='ru'
if(!data)return
const t=(a,b)=>ru?a:b, by=key=>document.querySelector('[data-rd="'+key+'"]')
const base='../wiki/riders/'
const E=(tag,text,cls)=>{
 const e=document.createElement(tag)
 if(text!=null)e.textContent=text
 if(cls)e.className=cls
 return e
}
const btn=(title,fn)=>{const b=E('button',title);b.type='button';b.onclick=fn;return b}
function dropdown(entries,title){
 const s=E('select');s.setAttribute('aria-label',title)
 for(const [key,name] of entries)s.add(new Option(name,key))
 return s
}
const fmt=n=>n.toLocaleString(ru?'ru-RU':'en-US'),list=a=>a.map(v=>'#'+v).join(', ')
function record(title,meta,icon){
 const row=E('details'),head=E('summary'),titleBox=E('div')
 if(icon){const img=E('img');img.src=base+icon+'.png';img.alt='';img.loading='lazy';head.append(img)}
 titleBox.append(E('strong',title),E('small',meta))
 head.append(titleBox);row.append(head)
 return row
}
const line=(row,txt)=>row.append(E('p',txt))
const all=t('Все категории','All categories')
function explorer(id,rows,opts,category,describe,render,hint,size=6){
 const root=by(id),filter=E('div',null,'rd-filters'),input=E('input'),status=E('small'),output=E('div',null,'rd-list'),pager=E('div',null,'rd-pager')
 const kinds=dropdown([['',all],...Object.entries(opts)],t('Категория','Category'))
 input.type='search';input.placeholder=hint;input.setAttribute('aria-label',hint)
 input.addEventListener('keydown',e=>{if(e.key==='/')e.stopPropagation()})
 filter.append(input);if(Object.keys(opts).length)filter.append(kinds)
 const prev=btn(t('Назад','Back'),()=>page(-1)),next=btn(t('Далее','Next'),()=>page(1))
 const clear=btn(t('Сбросить','Reset'),()=>{input.value='';kinds.value='';update();input.focus()})
 filter.append(clear)
 status.setAttribute('role','status')
 pager.append(prev,status,next);root.append(filter,output,pager)
 const index=rows.map(x=>describe(x).toLowerCase())
 let found=[],pos=0
 function page(delta){
  const words=input.value.trim().toLowerCase().replace(/#(?=-?\d)/g,'').split(/\s+/)
  if(!delta){
   found=rows.filter((x,i)=>(!kinds.value||String(category(x))===kinds.value)&&words.every(w=>index[i].includes(w)))
   pos=0
  }else pos+=size*delta
  output.replaceChildren(...found.slice(pos,pos+size).map(render))
  prev.disabled=pos===0;next.disabled=pos+size>=found.length
  status.textContent=found.length?(pos+1)+'–'+Math.min(pos+size,found.length)+' / '+fmt(found.length):t('Совпадений нет','No results')
  if(delta)filter.scrollIntoView({block:'nearest'})
 }
 function update(){page(0)}
 kinds.onchange=input.oninput=update;update()
 return (key,label=key)=>{input.value=key;kinds.value='';update();input.value=label;if(found.length)output.firstChild.open=true}
}
const meshKinds={map:t('Карты','Maps'),chara:t('Персонажи','Characters'),attach:t('Аксессуары','Accessories'),vehicle:t('Транспорт','Vehicles'),other:t('Прочие','Other')}
const fields={items:t('Предмет','Item'),prefabs:t('Префаб','Prefab'),scenes:t('Сцена','Scene'),players:t('Героиня','Player'),scoreUnits:t('Слайну','Dogoo'),enemies:t('Соперник','Rival'),vehicles:t('Байк','Bike')}
const meshKey=(k,n)=>k+':'+n+'.'
const meshIndex=m=>[m.id,m.name,m.kind,m.bundle,m.member,...m.codes,...Object.keys(fields).flatMap(k=>m[k].map(n=>meshKey(k,n)+' #'+n)),
 ...[...m.prefabs,...m.scenes].map(n=>data.paths[n]),m.lod==null?'':'LOD'+m.lod].join(' ')
const meshSearch=explorer('mesh',data.meshes,meshKinds,m=>m.kind,meshIndex,m=>{
 const r=record(m.name+(m.lod==null?'':' · LOD '+m.lod),fmt(m.vertices)+t(' вершин',' vertices')+' · '+fmt(m.triangles)+t(' треуг.',' triangles')+' · '+m.codes.join(' '))
 line(r,t('Подмеши','Submeshes')+' '+m.submeshes+' · Bind poses '+(m.bones??'—')+' · pathID '+m.id)
 for(const k of Object.keys(fields))if(m[k].length)line(r,fields[k]+' '+list(m[k]))
 for(const i of [...m.prefabs,...m.scenes])line(r,'#'+i+' '+data.paths[i]+(m.prefabs.includes(i)?(m.activePrefabs.includes(i)?t(' · активна',' · active'):t(' · отключена',' · inactive')):''))
 line(r,m.bundle+' / '+m.member)
 return r
},t('Имя, ID, пакет или LOD','Name, ID, bundle or LOD'))
function meshLink(row,key,id){
 if(!data.meshes.some(m=>m[key].includes(id)))return
 const b=btn(t('Связанные сетки →','Related meshes →'),()=>{
  meshSearch(meshKey(key,id),'#'+id);location.hash='s9';by('mesh').querySelector('input').focus({preventScroll:true})
  document.getElementById('s9').scrollIntoView()
 })
 row.append(b)
}
const assetTypes={AnimationClip:t('Анимации','Animations'),Material:t('Материалы','Materials'),Texture2D:t('Текстуры','Textures')}
explorer('objects',data.objects,assetTypes,x=>x[0],([kind,name,pack,id,meta])=>[kind,name,data.packs[pack],id,...meta].join(' '),([kind,name,pack,id,meta])=>{
 let info
 if(kind==='AnimationClip'){
  const [rate,seconds,loop]=meta
  info=fmt(seconds)+t(' с',' s')+' · '+rate+' Hz · '+(loop?t('Цикл','Loop'):t('Без повтора','Once'))
 }else if(kind==='Texture2D'){
  const [w,h,mips,format]=meta
  info=w+' × '+h+' · mip '+mips+' · TextureFormat '+format
 }else info=t('Текстурных слотов','Texture slots')+' '+meta.length
 const row=record(name||'pathID '+id,kind+' · '+info)
 if(kind==='Material'&&meta.length)line(row,meta.join(' · '))
 if(kind==='AnimationClip'&&meta[0])line(row,t('Отсчётов с обеими границами','Samples including both endpoints')+' ≈ '+(Math.round(meta[0]*meta[1])+1))
 line(row,data.packs[pack]+' · pathID '+id)
 return row
},t('Имя, пакет, слот или pathID','Name, bundle, slot or pathID'))
const effects={
4001:['Обычный голубой слайну.','The familiar blue variety.'],
4002:['Розовый сладкоежка.','A pink sweet tooth.'],
4003:['Серый с красными глазами.','A grey variant with red eyes.'],
4006:['Начинающий вор, пока без особых умений.','A trainee thief without a special effect.'],
4007:['Включает танцевальную мелодию.','Starts dance music.'],
4008:['При захвате вызывает взрывное размножение.','Triggers a burst of multiplication.'],
4010:['Увеличивает радиус сбора.','Extends your collection radius.'],
4011:['Липкий рис мешает ближним атакам.','Sticky rice blocks melee attacks.'],
4013:['Довезите до финиша ради дополнительных BP.','Keep it until victory for bonus BP.'],
4014:['Убегает от байка. Ускоряет заполнение шкалы Boost.','Flees from bikes but speeds up boost recharge once caught.'],
4016:['Заметно снижает максимальную скорость.','Greatly reduces top speed.'],
4017:['Несколько ведьм увеличивают высоту прыжка.','Collect several to jump higher.'],
4019:['Поднимает тревогу, и соседи разбегаются.','Sounds an alarm that scatters nearby Dogoos.'],
4020:['Усердно учится, но особого умения пока нет.','Studies hard, with no special power to show for it.'],
4021:['Снижает управляемость.','Makes steering harder.'],
4022:['Несколько ангелов позволяют планировать.','Gather several to glide.'],
4023:['Забыл свои силы, покинув мир демонов.','Forgot its powers on leaving the demon world.'],
4024:['Никто ещё не видел его фокусов.','Nobody has seen it perform a trick.'],
4025:['Чем больше горничных, тем шире зона сбора.','Each maid extends pickup range.'],
4026:['Держится у воды, но плавать не умеет.','Lives by water despite being unable to swim.'],
4027:['Базовая запись серии в масках. Эффект не указан.','Base masked variant. No effect specified.'],
4028:['Замедляет восстановление ускорения.','Slows boost recharge.'],
4029:['Грозный вид без особых способностей.','Looks tough but lacks special powers.'],
4030:['Эффектный костюм без бонуса.','A showy outfit without a perk.'],
4031:['Безупречные манеры, особого эффекта нет.','Excellent manners, no special effect.'],
4032:['Превращает пойманных слайну в горничных.','Turns captured Dogoos into maids.'],
4033:['Усиливает ближний удар.','Raises melee power.'],
4034:['Пышная причёска без игрового бонуса.','A spectacular haircut with no gameplay bonus.'],
4037:['Костюм заклинателя, колдовать не умеет.','A summoner costume without the spells.'],
4038:['Повышает максимальную скорость.','Improves top speed.'],
4040:['Сильно притягивает слайну. Соберите несколько для Suction Drift.','A powerful lure. Collect several for Suction Drift.'],
4041:['Малыш без особого эффекта.','A baby with no special effect.'],
4043:['Сужает поле зрения.','Restricts your field of view.'],
4044:['Привлекает других слайну до захвата. Навык к гонщице не переходит.','Attracts others before capture. The rider does not inherit that ability.'],
4045:['Открывает проходы в пещере.','Opens doors in the cave.'],
4052:['Открывает двери фей и даёт Tornado Boost при сборе группы.','Opens fairy gates and enables Tornado Boost in groups.'],
4053:['Связан с переходами между цветами. Отдельное описание отсутствует.','Associated with flower warps. No separate description.'],
4054:['Сначала снимите проклятие святым слайну.','Use a Holy Dogoo to lift the curse first.'],
4055:['Ненадолго разрешает ловить зомби.','Temporarily makes zombies collectible.'],
4058:['Три медали запускают автомат на Pegasus Slot.','Three medals spin the machine at Pegasus Slot.'],
4059:['Увеличивает байк, скорость и высоту прыжка.','Increases size, speed and jump height.'],
4060:['Уменьшает байк для узких проходов.','Shrinks the bike to fit narrow passages.'],
4061:['Вспыльчивый лидер команды.','The hot-headed leader.'],
4062:['Хладнокровный соперник Красного.','Red’s cool-headed rival.'],
4063:['Шутник, поднимает настроение команде.','The team joker.'],
4064:['Добродушный силач и любитель поесть.','A good-natured powerhouse with a big appetite.'],
4065:['Жизнерадостная участница команды.','The team’s cheerful crowd favorite.']
}
for(const i of [4035,4036,4039,4042])effects[i]=['Сладкая приманка притягивает других слайну.','A sweet lure that draws other Dogoos closer.']
const effect=i=>t(...effects[i])
const places=i=>data.stages.filter(s=>s.points.some(p=>p[1]===39&&p[5].some(n=>data.scores[n]===data.scores[i]))).map(s=>s.id)
explorer('dogs',data.dogs,{photo:t('В фоторежиме','In Photo Mode'),other:t('Другие записи','Other entries')},x=>x[8]?'photo':'other',x=>[x[0],x[1],effect(x[0]),...x[7]].join(' '),([i,n,icon,points,speed,cap,shot,versions])=>{
 const row=record(n,'#'+i+' · '+effect(i),icon)
 const stages=places(i)
 line(row,t('Этапы по точкам появления','Stages with matching spawns')+' '+(list(stages)||'—'))
 line(row,'DbScoreUnit · point_ '+points+' · move_speed_ '+speed+' · is_capture_ '+cap+' · is_shot_ '+shot)
 for(const [id,,model,,,score,movement] of data.units.filter(u=>i===u[0]||versions.includes(u[0])))
  line(row,'#'+id+' · '+model+' · '+t('Очки','Points')+' '+score+' · '+t('Скорость','Speed')+' '+fmt(movement))
 meshLink(row,'scoreUnits',i)
 return row
},t('Имя, эффект или ID','Name, effect or ID'),5)
const rival=id=>({312:t('Взрослая Нептун','Older Neptune')}[id]||data.enemies.find(a=>a[0]===id)?.[1]||'#'+id)
function stats(x){return t('Сила / дальность / защита','Power / range / defense')+' · '+x.slice(3,6).join(' / ')}
explorer('enemies',data.enemies,{},null,x=>x.join(' '),x=>{
 const row=record(rival(x[0]),'#'+x[0]+' · '+x[2])
 line(row,stats(x))
 const stages=data.stages.filter(s=>s.starts.some(e=>e[0]===2&&e[1]===x[0]))
 line(row,t('Стартовые позиции','Starting grid')+' '+(list(stages.map(s=>s.id))||'—'))
 meshLink(row,'enemies',x[0]);return row
},t('Имя соперника или ID','Rival name or ID'),4)

const root=by('maps')
const stages=data.stages,stage=dropdown(stages.map(x=>[x.id,(x.id===1?t('Обучение','Tutorial'):Math.floor(x.id/100)+'–'+(x.id%100))+' · '+x.title]),t('Этап','Stage'))
const panel=E('div')
root.append(stage,panel)
stage.onchange=()=>{
 const s=stages.find(x=>x.id===+stage.value)
 const photo=E('img'),wrap=E('a',null,'rd-land'),title=E('strong',s.title)
 photo.src=base+'photomode_stage_thumbnail_'+String(s.thumb).padStart(2,'0')+'.webp'
 photo.alt=s.title;photo.loading='lazy'
 wrap.href=photo.src;wrap.target='_blank';wrap.rel='noopener';wrap.append(photo,title)
 const meta=E('div',null,'rd-metrics')
 const mmss=z=>Math.floor(z/60)+':'+String(z%60).padStart(2,'0')
 for(const [k,v] of [[t('Цель','Target'),s.goal],[t('Норматив','Target time'),mmss(s.time)],[t('Награда, BP','Reward, BP'),s.bp],[t('Первая, BP','First, BP'),s.first]]){
  const cell=E('span');cell.append(E('small',k),E('b',v));meta.append(cell)
 }
 panel.replaceChildren(wrap,meta)
 line(panel,t('На старте','Starting grid')+' · '+s.starts.filter(e=>e[0]===2).map(e=>rival(e[1])+' #'+e[1]).join(' / '))
 const ability={17100000:'Tornado Boost',17100001:'High Jump',17100002:'Suction Drift',17100003:'Glide'}[s.special]
 line(panel,'#'+s.id+' · Map '+s.path+' · Locator #'+s.locator+' · DbDungeon #'+s.field+(ability?t(' · Подсказка «',' · Notice “')+ability+t('»','”'):''))
 const spawns=new Set(s.points.filter(p=>p[1]===39).flatMap(p=>p[5]))
 const opts=[...new Set([...spawns].map(n=>data.scores[n]).filter(Boolean))].sort()
 const filter=dropdown([['',t('Все точки','All markers')],['unit',t('Все группы слайну','All Dogoo groups')],['object',t('Прочие объекты','Other objects')],...opts.map(n=>[n,n])],t('Тип точки','Point type'))
 const graph=E('div',null,'rd-map'),coords=E('p'),legend=E('small',t('Голубой круг — группа слайну · Ромб — объект · Красный квадрат — противник','Blue circle — Dogoo group · Diamond — object · Red square — enemy'))
 const choose=E('div')
 coords.setAttribute('aria-live','polite')
 const pos=s.points.map(p=>[p[2],p[4]])
 const bound=k=>[Math.min(...pos.map(p=>p[k])),Math.max(...pos.map(p=>p[k]))]
 const [[x0,x1],[z0,z1]]=[bound(0),bound(1)]
 const span=Math.max(x1-x0,z1-z0,1)
 filter.onchange=()=>{
  const f=filter.value
  const points=s.points.filter(p=>!f||(f==='object'?p[1]!==39:p[1]===39&&(f==='unit'||p[5].some(i=>data.scores[i]===f))))
  const dropdownPoints=dropdown(points.map((p,i)=>[i,(i+1)+' · '+p[0]]),t('Номер точки','Marker number'))
  graph.replaceChildren();choose.replaceChildren(dropdownPoints)
  const dots=points.map((p,i)=>{
   const dot=btn('',()=>{dropdownPoints.value=i;dropdownPoints.onchange()})
   dot.type='button';dot.tabIndex=-1;dot.title=p[0];dot.setAttribute('aria-label',p[0])
   dot.className=p[1]===39?'dog':p[1]===40?'foe':'device'
   dot.style.left=(50+(p[2]-(x0+x1)/2)*90/span)+'%'
   dot.style.top=(50-(p[4]-(z0+z1)/2)*90/span)+'%'
   graph.append(dot);return dot
  })
  dropdownPoints.onchange=()=>{
   const p=points[dropdownPoints.selectedIndex]
   dots.forEach((b,i)=>b.classList.toggle('picked',i===dropdownPoints.selectedIndex))
   coords.textContent=p?('X '+p[2]+'   Y '+p[3]+'   Z '+p[4]+'  ·  '+points.length+'/'+s.points.length+'  '+p[5].map(n=>((p[1]===39?data.scores[n]:rival(n))||'')+' #'+n).join(', ')):t('Нет точек','No markers')
  };dropdownPoints.onchange()
 }
 panel.append(filter,graph,legend,choose,coords)
 filter.onchange()
 meshLink(panel,'scenes',s.scene)
}
stage.value='101';stage.onchange()
const categories={3:t('Костюмы','Costumes'),4:t('Аксессуары','Accessories'),5:t('Корпуса','Bodies'),6:t('Глушители','Mufflers'),7:t('Шины','Tires')}
const family=[...new Set(data.items.filter(x=>x[1]===4).map(x=>x[2].split(' - ')[0]))]
const russian='Заколка-крестовина|Кожаная лента|Кепка с очками|Изумрудный бант|Мотоочки|Чёрная крестовина|Шапка человечества|Кошачьи ушки|Солнечные очки|Цилиндр|Очки аристократа|Камера вместо головы|Лампа вместо головы|Мозаичная маска|Афро|Маска незнакомца|Заводной ключ|Бант кумира|Крыло демона|Повязка андроида|Тост с клубникой|Ягодный тост|Тост с яйцом|Шоколадный тост|Тост с маслом|Грузовой контейнер|Дубинка ангела|Нимб|Ангельские крылья|Демонические крылья|Снаряжение героя|Меч игрока|Чёрное перо феи|Соломенная шляпа|Клоунский нос|Маска лошади|Гарнитура|Винт|Котик моти|Шапка оммёдзи|Усы|Очки OFF-0|Жизнь героя|Тюрбан|Галстук-бабочка|Золотая мечта|Шляпа исследователя|Рог единорога|Реактивный ранец|Чепец горничной|Кошачий хвост|Рожки демона|Хвост демона|Повязка на глаз|Фуражка полицейского|Очки умника|Круглые очки|Тиара|Корона|Каска|Пустышка|Школьный ранец|Шляпа ведьмы|Киберкрылья|Заячьи уши|Тыква|Бамбуковая флейта|Деревянная переноска|Маска тэнгу|Бант из шнура|Заколка|Шлем виртуальной реальности|Тканевая маска|Росток|Цветок|Уши эльфа|Пучок|Полотенце|Огненные очки|Очки с толстыми линзами|Кошачьи наушники|Бандана|Плюшевый Умио'.split('|')
const familyName=x=>x[2].split(' - ')[0]
const familyLabels=Object.fromEntries(family.map((name,i)=>[name,russian[i]]))
const gearTitle=x=>x[1]===4&&ru?familyLabels[familyName(x)]||categories[4]:categories[x[1]]
const bikeLabels=t(['Скорость','Разгон','Восстановление Boost','Управляемость','Радиус сбора'],['Speed','Acceleration','Boost recharge','Handling','Capture range'])
const techKinds={0:'DbAbility',1:t('Оружие','Weapons'),2:t('Броня','Armor')}
const techNames=t(
 'Оружие Взрослой Нептун|Деревянный меч|Короткий меч|Молот-перо|Железное копьё|Мегафон|Браслет с крестом|Кольцо торнадо|Дистанционное кольцо|Красное кольцо|Без названия',
 'Older Neptune’s default|Wooden sword|Short sword|Feather hammer|Iron lance|Megaphone|Cross bracelet|Tornado ring|Remote ring|Red ring|Unnamed'
).split('|')
const skillNames=t(
 'Быстрая отмена Rapid|Быстрая отмена Power|Быстрая отмена Break|Оптимизация отмены|Поглощение HP|Отмена шагом|Дальность шага|Двойной шаг|Неуязвимость при шаге|Шаг с сохранением комбо|Мастер шага|Восстановление тактической шкалы|Усиление свойств комбо|Шкала при блоке|Точный блок|Отмена блока|Ответ после блока|Мастер блока|Усиление цепочки|Техник|Критический удар|Финальное комбо|Finish Link на двоих|Finish Link на троих|Finish Link на четверых|Бонус опыта|Бонус денег|Бонус за отсутствие урона|Шанс добычи|Длительность превращения|Автоматический Link Drive|Дополнительное комбо|Урон Rapid|Урон Power|Урон Break|Огонь|Вода|Ветер|Земля|Свет|Тьма|Усиление блока|Снижение шкалы ярости|Физическая атака|Магическая атака|Физическая защита|Магическая защита|Уклонение|Точность|Подготовка к превращению|Божество-хранитель|Получение CP|Мастер предметов|Усиление связи|Разрушитель|Срыв защиты|Быстрый побег',
 'Rapid combo cancel speed|Power combo cancel speed|Break combo cancel speed|Cancel optimization|HP drain|Step cancel|Step distance|Double step|Step invulnerability|Combo-preserving step|Step master|Tactical gauge recovery|Combo trait boost|Gauge on guard|Perfect guard|Guard cancel|Guard revenge|Guard master|Chain boost|Technician|Critical bonus|Finish combo|Finish Link for two|Finish Link for three|Finish Link for four|Experience bonus|Money bonus|No damage bonus|Item drop rate|Transformation duration|Automatic Link Drive|Extra combo|Rapid power|Power combo damage|Break power|Fire|Water|Wind|Earth|Light|Darkness|Guard boost|Rage gauge reduction|Physical attack|Magic attack|Physical defense|Magic defense|Evasion|Accuracy|Transformation preparation|Guardian deity|CP gain|Item master|Link boost|Destroyer|Guard breaker|Quick escape'
).split('|')
const technical=data.technical.map(([k,i,label,params],j)=>[k,i,label,params,k?techNames[j]:skillNames[i<200?i-101:i-201+32]])
explorer('technical',technical,techKinds,x=>x[0],x=>x.join(' '),([k,id,label,params,title])=>{
 const row=record(title,techKinds[k]+' · #'+id)
 line(row,(label?label+' · ':'')+params.join(' · '))
 return row
},t('Название, метка или ID','Name, label or ID'),4)
function compareBikes(){
 const host=by('compare'),choices=E('div',null,'rd-builds'),result=E('div',null,'rd-sums')
 const parts=new Map(data.items.filter(x=>x[1]>=5).map(x=>[x[0],x]))
 const standard=data.bikes.find(x=>x[0]===12).slice(1)
 const controls=['A','B'].map((letter,i)=>{
  const box=E('div'),heading=t('Байк ','Bike ')+letter
  box.append(E('strong',heading));choices.append(box)
  return [5,6,7].map((kind,j)=>{
   const label=E('label'),items=[...parts.values()].filter(x=>x[1]===kind)
   const select=dropdown(items.map(([id,,name])=>[id,name+' #'+id]),heading+' · '+categories[kind])
   select.onchange=update
   label.append(E('small',categories[kind]),select);box.append(label)
   return select
  })
 })
 function update(){
  const totals=controls.map(set=>set.map(s=>parts.get(+s.value)).reduce((acc,x)=>acc.map((n,i)=>n+(i===5?x[3]||0:x[4][i])),[0,0,0,0,0,0]))
  result.replaceChildren(E('small',t('Параметр','Stat')),E('strong','A'),E('strong','B'))
  ;[...bikeLabels,t('Цена деталей, BP','Parts price, BP')].forEach((label,i)=>{
   result.append(E('span',label))
   for(const a of totals)result.append(E('b',(i<5&&a[i]>0?'+':'')+fmt(a[i])))
  })
 }
 function reset(){
  controls.forEach((set,i)=>set.forEach((s,j)=>s.value=i===1&&j===0?211:standard[j]))
  update()
 }
 result.setAttribute('aria-live','polite')
 host.append(choices,result,btn(t('Вернуть исходные комплекты','Reset builds'),reset))
 reset()
}
compareBikes()
function shopStage(x){
 const req=data.requirements[x[6][0]]
 if(!req||!req[0])return ''
 const [,id,count]=req
 const stage=stages.find(s=>s.id===id)
 return (stage?Math.floor(id/100)+'–'+id%100+' · '+stage.title:' #'+id)+(count?' · data_ '+count:'')
}
explorer('items',data.items,categories,x=>x[1],x=>[x[0],x[2],gearTitle(x),categories[x[1]],x[5],shopStage(x)].join(' '),x=>{
 const [i,k,n,price,params,shop,req,parts]=x
 const buy=price!=null?fmt(price)+' BP':k===3&&i%100!==1?'Costume Set · DLC':t('Базовый комплект','Base set')
 const row=record(n,'#'+i+' · '+gearTitle(x)+' · '+buy)
 const img=E('img',null,'rd-wide'),link=E('a',null,'rd-plate')
 img.alt=n+t(' · Геометрия с двух сторон',' · Two mesh views')
 img.loading='lazy';img.width=880;img.height=500;img.src=base+'plates/view-'+data.plates[i]+'.webp'
 link.href=img.src;link.target='_blank';link.rel='noopener';link.append(img)
 row.append(link)
 const related=data.meshes.filter(m=>m.items.includes(i))
 if(related.length===1)line(row,related[0].codes.join(' ')+' · '+fmt(related[0].vertices)+t(' вершин',' vertices')+' · '+fmt(related[0].triangles)+t(' треуг.',' triangles'))
 if(k===3)line(row,related.map(m=>m.name+' × '+fmt(m.triangles)).join(' · ')+t(' треуг.',' triangles'))
 if(k===3){
  const player=data.players.find(y=>y[0]===parts[0])
  line(row,(player?.[0]===6?t('Взрослая Нептун','Older Neptune'):player?.[1]||'')+' · C'+String(parts[1]).padStart(4,'0')+'_'+String(parts[2]).padStart(3,'0'))
 }
 if(k===4){
  const variants=data.items.filter(y=>y[1]===4&&familyName(y)===familyName(x)&&x!==y)
  line(row,t('Украшение · Настройка размера и положения в Character','Cosmetic · Adjust size and position in Character'))
  if(variants.length)line(row,t('Другие варианты','Other variants')+' · '+variants.map(z=>z[2].split(' - ').at(-1)+' #'+z[0]).join(', '))
 }
 if(params.length)line(row,params.map((v,i)=>bikeLabels[i]+' '+(v>0?'+':'')+v).join(' · '))
 if(shop){
  line(row,shopStage(x)?t('Связанный этап','Linked stage')+' · '+shopStage(x):t('Без привязки к этапу','No stage requirement'))
  line(row,'DbShop #'+shop+' · start_timing_require_id_ ['+req.join(', ')+']')
 }
 meshLink(row,'items',i);return row
},t('Кепка, Uzume или 300503','Biker Cap, Uzume or 300503'))
const photoKeys={DbPhotoBackground:t('Фоны','Backgrounds'),DbPhotoChara:t('Персонажи','Characters'),DbPhotoEffect:t('Эффекты','Effects'),DbPhotoFrame:t('Рамки','Frames'),DbPhotoStamp:t('Штампы','Stamps'),DbCharaAnimation:t('Команды анимации','Animation commands')}
explorer('photo',[...data.photos].sort((a,b)=>Object.keys(photoKeys).indexOf(a[0])-Object.keys(photoKeys).indexOf(b[0])),photoKeys,x=>x[0],x=>x.join(' '),([kind,id,name,key,ch,start,end])=>{
 const row=record(name||'#'+id,photoKeys[kind]+' · #'+id)
 line(row,kind+' '+(key||'')+(ch!=null?' · chara_id '+ch:'')+(start!=null?' · animation_id '+start+' → '+end:''))
 if(kind==='DbPhotoBackground'){
  const img=E('img');img.alt=name;img.loading='lazy';img.className='rd-wide'
  img.src=base+'photomode_stage_thumbnail_'+String(id-99100).padStart(2,'0')+'.webp';row.append(img)
 }
 return row
},t('Название или ID','Name or ID'),4)
explorer('story',data.quests,{},null,x=>x.join(' '),([id,title,event])=>{
 const row=record(title,'DbQuestMain #'+id+' · Event '+event)
 line(row,t('Ключ события','Event key')+' '+String(event).padStart(8,'0')+' · '+t('Для роликов проверьте MOVIE_000.CPK.','For movie entries check MOVIE_000.CPK.'))
 return row
},t('Сцена или событие','Scene or event'),8)
})()

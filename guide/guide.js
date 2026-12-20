'use strict'
const $=sel=>document.querySelector(sel)
const $$=sel=>[...document.querySelectorAll(sel)]
const lang=document.documentElement.lang
const tr=(a,b)=>lang==='ru'?a:b
const find=$('#find'),zoom=$('#zoom'),input=$('.query input'),results=$('#results'),nav=$('#nav')
const active=nav.querySelector('[aria-current="page"]')
try{localStorage.setItem('ps-lang',lang)}catch{}
const language=$('#locale')
function sameSection(){language.hash=location.hash}
sameSection()
addEventListener('hashchange',sameSection)
const menu=$('.menu'),bar=$('header'),drawer=$('#sections')
function reveal(el,box,ratio=.38){
 if(!el||!el.getClientRects().length)return
 const y=el.getBoundingClientRect().top-box.getBoundingClientRect().top
 if(y+el.offsetHeight>box.clientHeight||y<0)box.scrollTop+=y-box.clientHeight*ratio
}
function dismissDrawer(){
 if(drawer.open)drawer.close()
 menu.setAttribute('aria-expanded','false')
}
menu.onclick=()=>{
 nav.querySelector('.current')?.setAttribute('open','')
 drawer.showModal()
 menu.setAttribute('aria-expanded','true')
 reveal(active,nav)
 active?.focus({preventScroll:true})
}
drawer.addEventListener('close',()=>menu.setAttribute('aria-expanded','false'))
nav.addEventListener('click',e=>{if(e.target.closest('a'))dismissDrawer()})
function syncAppearance(){
 const dark=document.documentElement.classList.contains('dark')
 const label=dark?tr('Светлая тема','Light appearance'):tr('Тёмная тема','Dark appearance')
 $('#theme').setAttribute('aria-label',label);$('#theme').title=label
}
$('#theme').onclick=()=>{
 const dark=document.documentElement.classList.toggle('dark')
 try{localStorage.setItem('ps-guide-theme',dark?'dark':'light')}catch{}
 syncAppearance()
}
syncAppearance()
const apple=/Mac|iPhone|iPad/.test(navigator.platform)
if(apple)$$('.search-trigger kbd').forEach(k=>k.textContent='⌘ K')
const toc=$$('.toc a[href^="#"]')
for(const a of $$('.jump a'))a.addEventListener('click',()=>{a.closest('details').open=false})
const pairs=toc.map(link=>[link,document.getElementById(link.hash.slice(1))]).filter(([,target])=>target)
let high,frame=false
function highlight(){
 frame=false
 if(!pairs.length)return
 const edge=bar.offsetHeight+55
 const last=window.scrollY+innerHeight>=document.documentElement.scrollHeight-4
 const current=(last?pairs.at(-1):pairs.filter(([,h])=>h.getBoundingClientRect().top<=edge).at(-1)||pairs[0])[0]
 if(high===current)return
 high?.removeAttribute('aria-current')
 high=current;high.setAttribute('aria-current','location')
 reveal(current,current.closest('aside'))
}
function watchScroll(){if(!frame){frame=true;requestAnimationFrame(highlight)}}
addEventListener('scroll',watchScroll,{passive:true})
addEventListener('load',highlight);addEventListener('resize',watchScroll);highlight()

// Keep progress local. Both languages have matching section IDs.
const lesson=$('main[data-lesson]')
if(lesson){
 const storageKey='ps-guide-checks-v1:'+lesson.dataset.lesson
 const headings=$$('article h2[id]')
 let completed=[]
 try{
  const saved=JSON.parse(localStorage.getItem(storageKey))
  if(Array.isArray(saved))completed=saved
 }catch{}
 const panel=document.createElement('div'),count=document.createElement('output')
 const resume=document.createElement('a'),clear=document.createElement('button')
 panel.className='task-progress'
 clear.textContent=tr('Снять отметки','Clear checks')
 panel.append(count,resume,clear)
 headings[0].before(panel)
 const checks=headings.map((h,i)=>{
  const label=document.createElement('label'),check=document.createElement('input')
  label.className='task-check'
  check.type='checkbox';check.checked=completed.includes(h.id)
  check.setAttribute('aria-label',tr('Шаг пройден · ','Step complete · ')+h.textContent)
  label.append(check,tr('Шаг пройден','Step complete'))
  if(headings[i+1])headings[i+1].before(label)
  else h.parentNode.append(label)
  return check
 })
 function updateProgress(save){
  const done=headings.filter((h,i)=>checks[i].checked).map(h=>h.id)
  const next=headings.findIndex((h,i)=>!checks[i].checked)
  count.value=tr('Пройдено ','Done ')+done.length+tr(' из ',' of ')+headings.length
  resume.hidden=next<0||!done.length
  if(!resume.hidden){
   resume.href='#'+headings[next].id
   resume.textContent=tr('Продолжить с шага ','Continue at step ')+(next+1)
  }
  clear.hidden=!done.length
  for(const a of [...toc,...$$('.jump a')])a.classList.toggle('completed',done.includes(a.hash.slice(1)))
  if(save)try{localStorage.setItem(storageKey,JSON.stringify(done))}catch{}
 }
 checks.forEach(c=>c.onchange=()=>updateProgress(true))
 clear.onclick=()=>{checks.forEach(c=>c.checked=false);updateProgress(true)}
 updateProgress(false)
}

for(const dlg of [zoom,find,drawer]){
 dlg.querySelector('.close').onclick=()=>dlg.close()
 dlg.addEventListener('click',e=>{if(e.target===dlg)dlg.close()})
}
const scale=$('#zoom .scale'),shot=$('#shot')
function resizeZoom(full){
 zoom.classList.toggle('full',full)
 scale.setAttribute('aria-pressed',String(full))
 const name=full?tr('Вписать в окно','Fit to window'):tr('Увеличить','Enlarge')
 scale.setAttribute('aria-label',name);scale.title=name
}
zoom.onclose=()=>{shot.removeAttribute('src');resizeZoom(false)}
scale.onclick=shot.onclick=()=>resizeZoom(!zoom.classList.contains('full'))
for(const el of $$('.enlarge')){
 el.onclick=()=>{
  const img=el.querySelector('img')
  $('#shot').alt=img.alt
  $('#shot').src=img.src
  $('#caption').textContent=img.alt
  zoom.showModal()
 }
}
function play(btn,on){
 btn.setAttribute('aria-pressed',String(on))
 btn.querySelector('span').textContent=on?tr('Остановить','Stop GIF'):tr('Смотреть GIF','Play GIF')
 btn.closest('figure').querySelector('img').src=on?btn.dataset.gif:btn.dataset.poster
}
for(const btn of $$('.play')){
 btn.onclick=()=>{
  const on=btn.getAttribute('aria-pressed')!=='true'
  $$('.play[aria-pressed=true]').forEach(other=>play(other,false))
  if(on)play(btn,true)
 }
}
for(const btn of $$('.copy')){
 btn.onclick=async()=>{
  const pre=btn.nextElementSibling,text=pre.textContent
  try{
   await navigator.clipboard.writeText(text)
   btn.querySelector('span').textContent=tr('Скопировано','Copied')
  }catch{
   const range=document.createRange(),selection=window.getSelection()
   range.selectNodeContents(pre);selection.removeAllRanges();selection.addRange(range)
   btn.querySelector('span').textContent=tr('Нажмите Ctrl+C','Press Ctrl+C')
  }
  setTimeout(()=>btn.querySelector('span').textContent=tr('Копировать','Copy'),2100)
 }
}
// Keep character positions aligned with the original text so excerpts and marks agree.
const fold=s=>s.toLowerCase().replaceAll('ё','е').replaceAll('№','#').replace(/[\u2010-\u2015]/g,'-')
const norm=s=>fold(s).replace(/re[ ;:-]*birth\s*(?=\d)/g,'rebirth').replace(/re[ ;:-]*birth/g,'rebirth').replace(/(?:\bid\s*[:=]?\s*)?#\s*(?=\d)|\bid\s*[:=]?\s+(?=\d)/g,'#').replace(/\s+/g,' ').trim()
function token(word){
 const id=word.match(/^#?(\d+)$/),rb=word.match(/^rebirth(\d*)$/)
 // Use regular expressions only for known patterns. Other terms, including API names, are literal.
 const re=id?new RegExp('(?:#\\s*|(?<![\\p{L}\\p{N}_]))'+id[1]+'(?![\\p{L}\\p{N}_])','u'):
          rb?new RegExp('re[ ;:-]*birth'+(rb[1]?'\\s*'+rb[1]+'(?!\\d)':'')):null
 return s=>{
  if(re){const m=re.exec(s);return m?[m.index,m.index+m[0].length]:null}
  const i=s.indexOf(word)
  return i>=0?[i,i+word.length]:null
 }
}
function mark(node,source,terms,start=0,end=source.length){
 const s=fold(source)
 const hits=terms.map(get=>get(s)).filter(Boolean).sort(([a],[b])=>a-b)
 let pos=start
 if(start)node.append('…')
 for(const [a,b] of hits){
  if(a<pos||b>end)continue
  node.append(source.slice(pos,a))
  const m=document.createElement('mark')
  m.textContent=source.slice(a,b);node.append(m);pos=b
 }
 node.append(source.slice(pos,end))
 if(end<source.length)node.append('…')
}
const suggestions=['make-mod','install-mod','mod-help','install','world-map','hero-fitting','import-support','script-start'].map(s=>s+'.html')
// Natural-language requests supplement literal matches. Exact record IDs,
// event names and quoted errors still go through the full-text search.
const taskRoutes=[
 ['errors.html#s2',/incomplete loader|loader installation is incomplete|неполная установка загрузчика/],
 ['errors.html#s3',/unknown file version|неизвестная версия (файла|пакета)/],
 ['install.html#s1',/^(?:установка|установка редактора|installation|setup|install studio|svs ?fix|свс ?фикс)$|(?:скачать|где взять|download|установить|install) (?:studio|planeptune|svs ?fix|редактор)/],
 ['mod-help.html#s5',/конфликт.*цен|две цен|двух цен|price conflict|two prices/],
 ['mod-help.html#s4',/два (?:файл|пакет)|two (?:files|packages)|studiofields\.dll/],
 ['mod-help.html#s3',/не собирается|куда (сохранил|экспортир)|где .*сборк|where .*export|cannot build/],
 ['mod-help.html#s2',/(?:верну|откры|продолж|найти).*проект|(?:resume|reopen|open my).*project|(?:сохран|каталог|карточк).*(?:750|стар.*цен)|(?:saved|catalog|card).*(?:750|old price)/],
 ['mod-help.html#s6',/мод.{0,12}не (?:вид|работ|примен|появ)|ничего не (?:поменял|изменил)|где мой мод|игр.*остал.*цен|nothing changed|where (?:is|are) my mods?|mod.{0,8}(?:not (?:work|show)|doesn.t work)/],
 ['transfer.html',/(?:подел|переда|отправ).*(?:мод|профил|сборк)|(?:share|send).*(?:\bmods?\b|profile|collection)/],
 ['make-mod.html#s8',/(?:верн|сброс|отмен).*(?:цен|скидк)|(?:restore|reset|undo).*(?:price|discount)/],
 ['install-mod.html#s5',/^(?:откат|roll ?back)$|(?:отключ|удал|отмен|убра).*мод(?:ы|а)?(?![а-я])|(?:undo|disable|remove|uninstall|roll back).*\bmods?\b/],
 ['install-mod.html#s1',/(?:откры|что такое|open|what is).*svsmod/],
 ['install-mod.html#s2',/(?:постав|кида|кину|устан|подключ|загруз|добав).*(?:мод(?:ы|а)?(?![а-я])|svsmod)|куда.*svsmod|готовый мод|(?:install|put|import|add).*(?:\bmods?\b|svsmod)|downloaded mod/],
 ['make-mod.html#s3',/цен[уаые] (?:покупки|продажи|оруж|предмет|меч)|(?:измен|поменя|сниз|смен|уменьш).*цен|скидк.*меч|(?:buy|sell|weapon|item|saber) price|(?:change|lower|edit).*price/],
 ['hero-wizard.html',/(?:добав|созда|сделат).*персонаж|(?:созда|добав).*геро|(?:add|make|create).*character|new playable hero/],
 ['import-sets.html',/(?:перен|импорт|пример).*?(?:костюм|одежд)|(?:import|transfer|try on).*(?:costume|outfit|clothes)/],
 ['world-encounter.html',/(?:постав|добав|размест|расстав).*(?:враг|противни|моб[ао])|(?:add|place|spawn).*(?:enemy|enemies)/],
 ['story-rewards.html',/наград.*(?:квест|задани)|квест.*наград|quest reward|reward.*quest/],
 ['hero-exe.html#s2',/(?:созда|сдела|нов).*(?:навык|умени)|(?:create|make|new).*skill/],
 ['first-mod.html',/приветств.*lua|приветств.*ластейшн|перв.*скрипт|lua greeting|first script/],
 ['make-mod.html',/^(?:модд?инг|modding|мой первый мод|свой мод)$|начать.*модд?инг|(?:start|new to).*modding|(?:сдела|созда|собра|перв).{0,24}мод(?:ы|а)?(?![а-я])|(?:make|create|build|first).{0,22}\bmod\b/]
]
function taskRoute(text){
 if(!text||text.includes('#')||/^[a-z_]+\.[a-z_]+$/.test(text))return
 return taskRoutes.find(([,pattern])=>pattern.test(text.replace(/[?!.]+$/,'')))?.[0]
}
let selection=0,sections,loading=false,failed=false,submitPending=false
const searchNote=$('#matches'),retry=document.createElement('button')
retry.className='retry'
retry.hidden=true
retry.textContent=tr('Повторить','Try again')
retry.onclick=()=>{failed=false;input.focus();list()}
searchNote.after(retry)
input.setAttribute('role','combobox')
input.setAttribute('aria-autocomplete','list')
input.setAttribute('aria-controls','results')
input.setAttribute('aria-expanded','false')
results.setAttribute('role','listbox')
results.setAttribute('aria-label',tr('Результаты поиска','Search results'))
find.addEventListener('close',()=>{
 submitPending=false
 input.setAttribute('aria-expanded','false')
})
function selectResult(next){
 const old=results.querySelector('.selected')
 if(old){old.classList.remove('selected');old.setAttribute('aria-selected','false')}
 selection=next
 const a=results.querySelectorAll('a')[selection]
 if(!a){input.removeAttribute('aria-activedescendant');return}
 a.classList.add('selected');a.setAttribute('aria-selected','true')
 input.setAttribute('aria-activedescendant',a.id)
 if(find.open)a.scrollIntoView({block:'nearest'})
}
// Keep reading, navigation and media independent of the full text index.
// A local script works on GitHub Pages as well as a downloaded file:// copy.
function showNote(text,offerRetry=false){
 results.replaceChildren()
 input.removeAttribute('aria-activedescendant')
 input.setAttribute('aria-expanded','false')
 searchNote.classList.remove('sr')
 searchNote.textContent=text
 retry.hidden=!offerRetry
}
function loadIndex(){
 if(loading||sections||failed)return
 loading=true
 const script=document.createElement('script')
 script.src=find.dataset.index
 script.onerror=()=>{
  loading=false;failed=true;submitPending=false;script.remove()
  if(find.open)list()
 }
 script.onload=()=>{
  if(typeof chapters==='undefined'||!Array.isArray(chapters)){script.onerror();return}
  sections=chapters.map(([url,heading,page,alt,text,group])=>({
   url,heading,page,text,group,key:url.split('#')[0],label:fold(heading+' '+page),alt:fold(alt),body:fold(text)
  }))
  loading=false
  if(find.open){
   list()
   if(submitPending&&document.activeElement===input)results.querySelector('.selected')?.click()
  }
  submitPending=false
 }
 document.head.append(script)
}
function list(){
 if(!sections){
  if(failed)showNote(tr('Поиск не загрузился.','Search could not load.'),true)
  else{
   showNote(tr('Загрузка поиска…','Loading search…'))
   loadIndex()
  }
  return
 }
 const t=norm(input.value),task=taskRoute(t)
 const common=/^(?:как|где|что|я|в|на|по|мне|у|из|с|и|а|для|how|the|to|do|i|a|an|in|my|where|with|for|on|is|of)$/
 const words=[...new Set(t.split(' '))]
 const content=words.filter(w=>!common.test(w))
 const terms=t?(content.length?content:words).map(token):[]
 const byNumber=/^#?\d+$/.test(t),event=/^[a-z_]+(?:\.[a-z_]+)+$/.test(t)
 const matches=[],mentions=new Map()
 for(const c of sections){
  let score=0,idx=-1
  const head=c.url===c.key
  if(!t&&(!head||!suggestions.includes(c.key)))continue
  if(task===c.url){
   matches.push({c,score:1000,idx:-1})
   continue
  }
  if(t){
   for(const get of terms){
    const j=get(c.body)?.[0]??-1
    if(j>=0&&(idx<0||j<idx))idx=j
    if(get(c.label))score+=20
    else if(get(c.alt))score+=13
    else if(j>=0)score+=4
    else{score=-1;break}
   }
   if(score<0)continue
   const title=norm(c.heading)
   if(title===t||norm(c.page)===t)score+=32
   else if(title.startsWith(t)&&!/\p{L}/u.test(title[t.length]||''))score+=22
   else if(norm(c.label).includes(t))score+=16
   if(idx>=0&&idx<120)score+=2
   if(!byNumber&&c.body.includes(t))score+=terms.length>1?17:3
   if(terms.length>2&&c.key==='errors.html'&&c.body.includes(t))score+=9
   if(head)score+=4
   if(event&&c.key.startsWith('script-'))score+=6
   if(event&&['script-events.html','script-api.html'].includes(c.key))score+=9
   if(c.key==='contents.html'&&c.url!==c.key)score-=22
   mentions.set(c.key,1+(mentions.get(c.key)||0))
  }
  matches.push({c,score,idx})
 }
 // Prefer walkthroughs with multiple sections on a record over passing mentions.
 if(byNumber)for(const m of matches)m.score+=Math.min(3,mentions.get(m.c.key))*5
 matches.sort((a,b)=>t?b.score-a.score:suggestions.indexOf(a.c.key)-suggestions.indexOf(b.c.key))
 if(!matches.length){
  showNote(tr('Совпадений нет. Попробуйте «библиотека», #6043 или Lua.','No results. Try “library”, #6043 or Lua.'))
  return
 }
 retry.hidden=true
 searchNote.classList.add('sr')
 input.setAttribute('aria-expanded','true')
 results.replaceChildren()
 const counts=new Map()
 for(const {c,idx} of matches){
  if(results.childElementCount>=24)break
  const count=counts.get(c.key)||0
  if(count>=3)continue
  counts.set(c.key,count+1)
  const a=document.createElement('a'),title=document.createElement('b'),short=document.createElement('small')
  a.href=c.url;a.id='hit-'+results.childElementCount;a.tabIndex=-1
  a.setAttribute('role','option');a.setAttribute('aria-selected','false')
  mark(title,c.heading,terms);mark(short,c.group+' · '+c.page,terms)
  if(t&&idx>=0){
   const start=Math.max(0,idx-32)
   short.append(' — ')
   mark(short,c.text,terms,start,Math.min(c.text.length,start+115))
  }
  a.append(title,short)
  a.onclick=()=>find.close()
  results.append(a)
 }
 results.scrollTop=0;selectResult(0)
 searchNote.textContent=tr('Показано результатов: ','Results shown: ')+results.childElementCount
}
function search(){
 if(zoom.open)zoom.close()
 dismissDrawer()
 if(!find.open){input.value='';find.showModal();list()}
 input.focus();input.select()
}
input.maxLength=160
input.oninput=()=>{submitPending=false;list()}
for(const button of $$('.search-trigger')){
 button.onfocus=button.onpointerenter=loadIndex
 button.onclick=search
}
document.addEventListener('keydown',e=>{
 if(e.isComposing)return
 if((e.ctrlKey||e.metaKey)&&e.code==='KeyK'||e.key==='/'&&!find.open&&!zoom.open){
  e.preventDefault();search();return
 }
 if(!find.open||document.activeElement!==input)return
 if(e.key==='Escape'){e.preventDefault();find.close();return}
 if(e.key==='Enter'&&loading&&input.value.trim()){e.preventDefault();submitPending=true;return}
 const hits=$$('#results a')
 if(!hits.length)return
 if(e.key==='Enter'){e.preventDefault();hits[selection].click();return}
 if(!['ArrowUp','ArrowDown'].includes(e.key))return
 e.preventDefault()
 selectResult((selection+(e.key==='ArrowDown'?1:-1)+hits.length)%hits.length)
})
const largeSearch=$('.search-trigger.big')
if(largeSearch&&'IntersectionObserver' in window){
 const watch=new IntersectionObserver(entries=>{
  document.body.classList.toggle('scrolled',entries[0].boundingClientRect.bottom<bar.offsetHeight+12)
 },{rootMargin:'-76px 0px 0px 0px'})
 watch.observe(largeSearch)
}

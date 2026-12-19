'use strict'
const $=sel=>document.querySelector(sel)
const $$=sel=>[...document.querySelectorAll(sel)]
const lang=document.documentElement.lang
const tr=(a,b)=>lang==='ru'?a:b
const find=$('#find'),zoom=$('#zoom'),input=$('.query input'),results=$('#results'),nav=$('nav')
const active=nav.querySelector('[aria-current]')
try{localStorage.setItem('ps-lang',lang)}catch{}
const language=$('#locale')
function sameSection(){language.hash=location.hash}
sameSection()
addEventListener('hashchange',sameSection)
function showActive(){
 if(!active)return
 const y=active.getBoundingClientRect().top-nav.getBoundingClientRect().top
 if(y+50>nav.clientHeight||y<0)nav.scrollTop+=y-nav.clientHeight*.38
}
showActive()
function toggle(on){
 document.body.classList.toggle('open',on)
 $('.menu').setAttribute('aria-expanded',String(on))
 if(on){showActive();active?.focus({preventScroll:true})}
}
$('.menu').onclick=()=>toggle(!document.body.classList.contains('open'))
$('.veil').onclick=()=>toggle(false)
$$('nav a').forEach(a=>a.onclick=()=>toggle(false))
matchMedia('(max-width:820px)').onchange=()=>toggle(false)
$('#theme').onclick=()=>{
 const dark=document.documentElement.classList.toggle('dark')
 try{localStorage.setItem('ps-guide-theme',dark?'dark':'light')}catch{}
}
for(const dlg of [zoom,find]){
 dlg.querySelector('.close').onclick=()=>dlg.close()
 dlg.addEventListener('click',e=>{if(e.target===dlg)dlg.close()})
}
zoom.onclose=()=>{$('#shot').removeAttribute('src');zoom.classList.remove('full')}
$('#shot').onclick=()=>zoom.classList.toggle('full')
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
const toc=$$('aside a[href^="#"]')
for(const a of $$('.jump a'))a.addEventListener('click',()=>{a.closest('details').open=false})
function highlight(){
 const active=toc.filter(a=>$(a.hash).getBoundingClientRect().top<=128).pop()||toc[0]
 const nearEnd=window.scrollY+innerHeight>=document.documentElement.scrollHeight-4
 toc.forEach(a=>a.classList.toggle('here',a===(nearEnd?toc.at(-1):active)))
 const mark=$('aside a.here')
 if(mark){
  const aside=$('aside'),a=mark.getBoundingClientRect(),b=aside.getBoundingClientRect()
  if(a.bottom>b.bottom+2||a.top<b.top-2)aside.scrollTop+=a.top-b.top-84
 }
}
let tick=false
addEventListener('scroll',()=>{if(!tick){tick=true;requestAnimationFrame(()=>{highlight();tick=false})}},{passive:true})
addEventListener('load',highlight);addEventListener('resize',highlight);highlight()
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
let selection=0,sections
input.setAttribute('role','combobox')
input.setAttribute('aria-autocomplete','list')
input.setAttribute('aria-controls','results')
input.setAttribute('aria-expanded','false')
results.setAttribute('role','listbox')
results.setAttribute('aria-label',tr('Результаты поиска','Search results'))
find.addEventListener('close',()=>input.setAttribute('aria-expanded','false'))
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
function list(){
 sections??=chapters.map(([url,heading,page,alt,text,group])=>({
  url,heading,page,text,group,key:url.split('#')[0],label:fold(heading+' '+page),alt:fold(alt),body:fold(text)
 }))
 const t=norm(input.value),terms=t?[...new Set(t.split(' '))].map(token):[]
 const byNumber=/^#?\d+$/.test(t),event=/^[a-z_]+(?:\.[a-z_]+)+$/.test(t)
 const matches=[],mentions=new Map()
 for(const c of sections){
  let score=0,idx=-1
  const head=c.url===c.key
  if(!t&&!head)continue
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
 matches.sort((a,b)=>b.score-a.score)
 results.replaceChildren()
 if(!matches.length){
  const msg=document.createElement('p')
  msg.setAttribute('role','status')
  msg.textContent=tr('Совпадений нет. Попробуйте «библиотека», #6043 или Lua.','No results. Try “library”, #6043 or Lua.')
  results.append(msg)
 }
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
}
function search(){
 if(zoom.open)zoom.close()
 toggle(false)
 if(!find.open){input.value='';list();find.showModal()}
 input.setAttribute('aria-expanded','true');input.focus();input.select()
}
input.maxLength=160
input.oninput=list
$('#search').onclick=search
document.addEventListener('keydown',e=>{
 if(e.isComposing)return
 if(e.key==='Escape'&&document.body.classList.contains('open')){toggle(false);$('.menu').focus()}
 if((e.ctrlKey||e.metaKey)&&e.code==='KeyK'||e.key==='/'&&!find.open&&!zoom.open){
  e.preventDefault();search();return
 }
 if(!find.open||document.activeElement!==input)return
 if(e.key==='Escape'){e.preventDefault();find.close();return}
 const hits=$$('#results a')
 if(!hits.length)return
 if(e.key==='Enter'){e.preventDefault();hits[selection].click();return}
 if(!['ArrowUp','ArrowDown'].includes(e.key))return
 e.preventDefault()
 selectResult((selection+(e.key==='ArrowDown'?1:-1)+hits.length)%hits.length)
})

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
const norm=s=>s.toLowerCase().replaceAll('ё','е').replace(/re[ ;:-]?birth/g,'rebirth').replace(/[#№]\s*(?=\d)/g,'#').replace(/[\u2010-\u2015]/g,'-').replace(/\s+/g,' ').trim()
let selection=0,sections
function list(){
 sections??=chapters.map(([url,heading,page,alt,text,group])=>({url,heading,page,text,group,label:norm(heading+' '+page),alt:norm(alt),body:norm(text)}))
 const t=norm(input.value),terms=t.split(' ').map(word=>({word,id:/^#\d+$/.test(word)?new RegExp(word+'(?![0-9])'):null}))
 const matches=[]
 for(const c of sections){
  let score=0,idx=-1
  const head=!c.url.includes('#')
  if(!t&&!head)continue
  if(t){
   for(const {word,id} of terms){
    const at=s=>id?s.search(id):s.indexOf(word)
    const j=at(c.body)
    if(idx<0)idx=j
    if(at(c.label)>=0)score+=20
    else if(at(c.alt)>=0)score+=13
    else if(j>=0)score+=4
    else{score=-1;break}
   }
   if(score<0)continue
   if(c.label.includes(t))score+=20
   if(c.body.includes(t))score+=3
   if(head)score+=4
  }
  matches.push({c,score,idx})
 }
 matches.sort((a,b)=>b.score-a.score)
 results.replaceChildren()
 if(!matches.length){
  const msg=document.createElement('p')
  msg.textContent=tr('Совпадений нет. Попробуйте «библиотека», #6043 или Lua.','No results. Try “library”, #6043 or Lua.')
  results.append(msg)
 }
 const counts=new Map()
 for(const {c,idx} of matches){
  if(results.childElementCount>=24)break
  const key=c.url.split('#')[0],count=counts.get(key)||0
  if(count>=3)continue
  counts.set(key,count+1)
  const a=document.createElement('a'),title=document.createElement('b'),short=document.createElement('small')
  a.href=c.url;title.textContent=c.heading
  const start=Math.max(0,idx-32)
  short.textContent=c.group+' · '+c.page+(t&&idx>=0?' — '+(start?'…':'')+c.text.slice(start,start+105)+(c.text.length>start+105?'…':''):'')
  a.append(title,short)
  a.onclick=()=>find.close()
  results.append(a)
 }
 selection=0
 results.scrollTop=0
 results.querySelector('a')?.classList.add('selected')
}
function search(){
 if(zoom.open)zoom.close()
 toggle(false)
 input.value='';list();find.showModal();input.focus()
}
input.oninput=list
$('#search').onclick=search
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&document.body.classList.contains('open')){toggle(false);$('.menu').focus()}
 if((e.ctrlKey||e.metaKey)&&e.code==='KeyK'||e.key==='/'&&!find.open&&!zoom.open){
  e.preventDefault();search();return
 }
 if(!find.open||document.activeElement!==input)return
 const hits=$$('#results a')
 if(!hits.length)return
 if(e.key==='Enter'){e.preventDefault();hits[selection].click();return}
 if(!['ArrowUp','ArrowDown'].includes(e.key))return
 e.preventDefault()
 hits[selection].classList.remove('selected')
 selection=(selection+(e.key==='ArrowDown'?1:-1)+hits.length)%hits.length
 hits[selection].classList.add('selected');hits[selection].scrollIntoView({block:'nearest'})
})

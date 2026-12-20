'use strict'
const book=require('./cover.cjs')

// Generate the common shell once per language. The directory uses the same
// group order and the same anchors as contents.md.
function prepare({tr,lang,other,nav,t,repo,version,svg,esc,logo}){
 const all=tr('Все статьи','All articles'),practice=tr('Практика','Practice')
 const brand=`<a class="brand" href="index.html" aria-label="Planeptune Studio · ${tr('На главную','Home')}"><img src="../wiki/${logo}" width="32" height="32" alt=""><span>Planeptune Studio</span></a>`
 const git=`<a class="gh" href="${repo}" target="_blank" rel="noopener noreferrer">GitHub ${svg('ArrowUpRight',15)}</a>`
 const release=`<a class="version" href="${repo}/releases/tag/v0.1-beta.1" target="_blank" rel="noopener noreferrer">${version} ${svg('ArrowUpRight',13)}</a>`
 const menu=`<button class="menu" title="${t.toc}" aria-label="${t.toc}" aria-haspopup="dialog" aria-controls="sections" aria-expanded="false">${svg('Menu',21)}<span>${tr('Разделы','Sections')}</span>${svg('ChevronDown',14)}</button>`
 const search=`<button id="search" class="search-trigger" aria-haspopup="dialog" aria-label="${t.search}" title="${t.search}">${svg('Search',19)}</button>`
 const links=`<div class="top-links"><a href="exercises.html">${practice}</a><a href="errors.html">${tr('Помощь','Help')}</a></div>`
 const theme=`<button id="theme" class="mini" aria-label="${t.theme}" title="${t.theme}">${svg('Moon',19)}${svg('Sun',20)}</button>`
 function header(p){
  const locale=`<a id="locale" lang="${other}" hreflang="${other}" href="../${other}/${p.href}" title="${tr('English','Русский')}" aria-label="${tr('Read in English','Читать по-русски')}">${svg('Globe',17)} ${other.toUpperCase()}</a>`
  return `<header><div class="top">${brand}${menu}${links}${search}<div class="tools">${git}${locale}${theme}</div></div></header>
<noscript><a class="browse-all" href="contents.html">${all}</a></noscript>`
 }
 function drawer(p){
  const groups=nav.map(g=>{
   const children=g.kids.map(q=>`<a${p===q?' aria-current="page"':''} href="${q.href}">${esc(q[lang])}</a>`).join('')
   return `<details${p.group===g.key?' open class="current"':''}><summary>${svg(g.icon)}<span>${esc(g[lang])}</span>${svg('ChevronRight',15)}</summary>${children}</details>`
  }).join('\n')
  return `<dialog id="sections" aria-label="${t.toc}"><nav id="nav" class="drawer" aria-label="${t.toc}">
<div class="drawer-head">${t.toc}<button class="mini close" aria-label="${t.close}">${svg('X',20)}</button></div>
<div class="drawer-shortcuts"><a href="contents.html">${all}</a><a href="exercises.html">${practice}</a>${git}</div>
${groups}
<div class="drawer-bottom">Planeptune Studio ${release}</div></nav></dialog>`
 }
 const actions=[
  ['make-mod','PencilLine',tr('Создать мод','Make a mod'),tr('Снизьте цену меча с 750 до 600. Проверьте скидку без кода и запуска игры.','Reduce a sword’s price from 750 to 600. Check it without coding or launching the game.')],
  ['install-mod','PackageOpen',tr('Установить мод','Install a mod'),tr('Добавьте скачанный файл в профиль. Проверьте зависимости и узнайте, как всё вернуть.','Add a download to a profile, check its dependencies and learn how to undo it.')],
  ['mod-help','LifeBuoy',tr('Мод не работает','Fix a problem'),tr('Найдите пропавшую правку или разберитесь, почему в игре осталась старая цена.','Find a missing edit or figure out why the original price still shows up in the game.')]
 ]
 const start=actions.map(([id,icon,label,summary])=>`<a href="${id}.html">${svg(icon,33)}<b>${label} ${svg('ChevronRight',18)}</b><span>${summary}</span></a>`).join('')
 const groupLinks=nav.map((g,i)=>`<a href="contents.html#s${i+1}">${svg(g.icon,20)}<span>${esc(g[lang])}</span>${svg('ChevronRight',17)}</a>`).join('')
 const first=tr('С чего начать','Get started'),topics=tr('Разделы руководства','Browse by topic')
 const cover=`<div class="cover"><div class="bound">
<div class="front"><h1>${tr('Руководство по<br>Planeptune Studio','Planeptune Studio<br>User Guide')}</h1>
<p>${tr('Редактор и менеджер модов для','The editor and mod manager for')} <span>Neptunia: Sisters VS Sisters</span> ${tr('на Windows.','on Windows.')}</p>
<button class="search-trigger big" aria-haspopup="dialog" aria-label="${t.search}">${svg('Search',22)}<span>${tr('Поиск по руководству','Search the user guide')}</span><kbd>Ctrl K</kbd></button></div>
${book(tr('Руководство','User Guide'),'../wiki/'+logo)}
</div></div>
<div class="bound">
<section class="starting"><h2 class="headline" id="start">${first}</h2>
<p class="setup-link">${tr('Впервые здесь?','New here?')} <a href="install.html">${tr('Установите Studio и SVS Fix','Install Studio and SVS Fix')}</a></p>
<div class="first-steps">${start}</div></section>
<section class="library"><h2 class="headline" id="topics">${topics}</h2><div>${groupLinks}</div></section>
</div>`

 function page({p,body,jump,sectionLinks,download,pager}){
  const foot=`<div class="pager">${pager}</div><footer><span>Planeptune Studio ${release}</span>${download}</footer>`
  const shell=header(p)+drawer(p)
  if(p.slug==='index'){
   // Keep the guide examples, media, and all existing fragment identifiers
   // below the task picker. The next table refers to the picture above it.
   const split=body.indexOf('<h2 id="s1">')
   if(split===-1)throw Error('Missing opening section in '+lang+'/index.md')
   const pictures=body.slice(0,split).match(/<figure\b.*?<\/figure>/gs)?.join('')||''
   const content=body.slice(split)
   const steps=content.includes('<h2 id="s2">')?content.replace('<h2 id="s2">',()=>pictures+'<h2 id="s2">'):content+pictures
   const overview=jump.replace('</summary>',`</summary><a href="#start">${first}</a><a href="#topics">${topics}</a>`)
   return `${shell}<main id="content"><article>${cover}<div class="home-text">${overview}${steps}</div></article><div class="read">${foot}</div></main>`
  }
  const groupIndex=nav.findIndex(g=>g.key===p.group)
  const trail=`<div class="crumb"><a href="index.html">${tr('Руководство','Guide')}</a>${svg('ChevronRight',14)}<a class="section" href="contents.html#s${groupIndex+1}">${esc(p.g[lang])}</a></div>`
  const toc=sectionLinks?`<div class="toc"><div class="aside-title">${t.aside}</div>${sectionLinks}</div>`:''
  const outline=`<aside aria-label="${t.aside}">${toc}<div class="extras">${download}<a href="contents.html">${svg('List',16)} ${all}</a></div></aside>`
  const lesson=p.steps?' data-lesson="'+esc(p.slug)+'"':''
  return `${shell}<div class="frame"><main id="content"${lesson}>${trail}<article>${body.replace('</p>',()=>'</p>'+jump)}</article>${foot}</main>${outline}</div>`
 }
 return {page}
}
module.exports={prepare}

'use strict'
const fs=require('node:fs'),path=require('node:path'),icons=require('lucide'),{marked}=require('marked')
const guide=__dirname, root=path.resolve(process.argv[2]||path.join(guide,'../docs'))
const drafts=process.argv[3]?path.resolve(process.argv[3]):root
const partial=process.env.GUIDE_PREVIEW==='1'
const repo='https://github.com/Frenodin/planeptune-studio'
const publicURL='https://frenodin.github.io/planeptune-studio'
const version='0.1 Beta.1'
const langs=['ru','en']
const read=file=>fs.readFileSync(file,'utf8').replace(/^\uFEFF/,'').replace(/\r\n/g,'\n')
const json=name=>JSON.parse(read(path.join(guide,name)))
const write=(file,body)=>{const target=path.join(root,file);fs.mkdirSync(path.dirname(target),{recursive:true});fs.writeFileSync(target,body.trim()+'\n')}
const esc=t=>String(t).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const plain=s=>s.replace(/<[^>]+>/g,' ').replaceAll('&quot;','"').replaceAll('&#39;',"'").replaceAll('&gt;','>').replaceAll('&lt;','<').replaceAll('&amp;','&').replace(/\s+/g,' ').replace(/\s+([,.)])/g,'$1').trim()
function svg(name,size=18){
 const children=icons[name].map(([tag,attr])=>`<${tag} ${Object.entries(attr).map(([k,v])=>`${k}="${v}"`).join(" ")}/>`).join('')
 return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${children}</svg>`
}
// Keep the table in source order. Column labels travel with cells on narrow screens.
function compactTable(html){
 const headers=Array.from(html.matchAll(/<th\b[^>]*>(.*?)<\/th>/gs),m=>plain(m[1]))
 const compact=headers.length>=3,wide=headers.length>=5
 const text=html.replace(/<th\b/g,'<th scope="col"')
 const rows=compact?text.replace(/<tr>(.*?)<\/tr>/gs,(orig,cells)=>{
  let i=0
  const labeled=cells.replace(/<td\b([^>]*)>(.*?)<\/td>/gs,(_,attr,cell)=>{
   const label=esc(headers[i++])
   return '<td'+attr+'><span class="field" aria-hidden="true">'+label+'</span><span class="cell">'+cell+'</span></td>'
  })
  if(i&&i!==headers.length)throw Error('Table row has '+i+' cells for '+headers.length+' headings')
  return '<tr>'+labeled+'</tr>'
 }):text
 const klass='twrap'+(compact?' compact':'')+(wide?' wide':'')
 return '<div class="'+klass+'" tabindex="0">'+rows+'</div>'
}
const groups=json('sections.json').map(([key,ru,en,icon])=>({key,ru,en,icon}))
const indexes=fs.readdirSync(guide).filter(n=>n.endsWith('-index.json')).sort()
const articles=indexes.flatMap(json).filter(a=>!partial||langs.every(lang=>fs.existsSync(path.join(drafts,lang,a.slug+'.md'))))
const pages=groups.flatMap(g=>articles.filter(a=>a.group===g.key).map(a=>({...a,g,href:a.slug+'.html'})))
if(articles.length!==pages.length||pages.length!==new Set(pages.map(p=>p.slug)).size||!pages.every(p=>p.ru&&p.en&&/^[a-z0-9-]+$/.test(p.slug))) throw Error('Check navigation groups, labels and unique slugs.')
const media=json('figures.json')
const allFiles=new Map()
function measure(file){
 if(allFiles.has(file))return allFiles.get(file)
 const bytes=fs.readFileSync(path.join(root,'wiki','media',file))
 const val=file.endsWith('.gif')?[bytes.readUInt16LE(6),bytes.readUInt16LE(8)]:[bytes.readUInt32BE(16),bytes.readUInt32BE(20)]
 allFiles.set(file,val)
 return val
}
const sharedFiles=['guide.js','guide.css','Lucide-LICENSE.txt']
fs.mkdirSync(path.join(root,'wiki'),{recursive:true})
for(const file of sharedFiles)fs.copyFileSync(path.join(guide,file),path.join(root,'wiki',file))
const sampleFiles=['stock.csv','early-hp.svsext.json','scout.lua','scout-runtime.lua','SVS-demo-graphics.csv','radio.json','build_radio.py','HpMargin.cs','uni-polaris.svslook.json','Combat.svsforms.json','rig_demo.py','main.lua','script.json']
fs.mkdirSync(path.join(root,'wiki/examples'),{recursive:true})
if(path.resolve(guide,'examples')!==path.resolve(root,'wiki/examples')){
 for(const file of sampleFiles)fs.copyFileSync(path.join(guide,'examples',file),path.join(root,'wiki/examples',file))
}
fs.copyFileSync(path.join(guide,partial?'Planeptune.png':'../gui/Assets/Planeptune.png'),path.join(root,'wiki/Planeptune.png'))
const theme=`<script>try{if((localStorage.getItem('ps-guide-theme')||(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'))==='dark')document.documentElement.classList.add('dark')}catch{}</script>`
const htmlUrl=(lang,p)=>publicURL+'/'+lang+'/'+(p.slug==='index'?'':p.href)
for(const lang of langs){
 const ru=lang==='ru',tr=(a,b)=>ru?a:b,other=tr('en','ru')
 const t={search:tr('Поиск по Wiki','Search the wiki'),toc:tr('Разделы Wiki','Wiki sections'),searchBox:tr('Например, #6043 или enemy.spawn','Try #6043 or enemy.spawn'),close:tr('Закрыть','Close'),prev:tr('Назад','Previous'),next:tr('Далее','Next'),theme:tr('Сменить тему','Toggle theme'),expand:tr('Увеличить','Enlarge'),demo:tr('Смотреть GIF','Play GIF'),copy:tr('Копировать','Copy'),local:tr('Скачать Markdown','Save Markdown'),aside:tr('На этой странице','On this page')}
 const search=[]
 const nav=groups.map(g=>({...g,kids:pages.filter(q=>q.group===g.key)})).filter(g=>g.kids.length)
 function side(p){
  return nav.map(g=>`<details${p.group===g.key?' open class="current"':''}><summary>${svg(g.icon)}<span>${esc(g[lang])}</span>${svg('ChevronRight',15)}</summary>${g.kids.map(q=>`<a${p===q?' aria-current="page"':''} href="${q.href}">${esc(q[lang])}</a>`).join('')}</details>`).join('\n')
 }
 const catalog=nav.map(g=>`<h2>${esc(g[lang])}</h2><ul class="directory">${g.kids.map(q=>`<li><a href="${q.href}">${esc(q[lang])}</a></li>`).join('')}</ul>`).join('')
 const dialogs=`<dialog id="find" aria-label="${t.search}"><div class="query">${svg('Search',21)}<input type="search" aria-label="${t.search}" autocomplete="off" placeholder="${t.searchBox}"><button class="mini close" aria-label="${t.close}">${svg('X')}</button></div><div id="results"></div><div class="helpkeys"><span>↑ ↓ &nbsp;${tr('Выбрать','Select')}</span><span>Enter &nbsp;${tr('Открыть','Open')}</span><span>Esc &nbsp;${t.close}</span></div></dialog>
<dialog id="zoom" aria-label="${tr('Изображение','Image')}"><div class="viewer"><div><span id="caption"></span><button aria-label="${t.close}" class="mini close">${svg('X',20)}</button></div><img id="shot" alt=""></div></dialog>`
 const header=p=>`<header><div class="top">
<button class="mini menu" title="${t.toc}" aria-label="${t.toc}" aria-controls="nav" aria-expanded="false">${svg('Menu',22)}</button>
<a class="brand" href="index.html"><img src="../wiki/Planeptune.png" width="36" height="36" alt="">Planeptune Studio<span>Wiki</span></a>
<button id="search" aria-label="${t.search}">${svg('Search',17)}<span>${t.search}</span><kbd>Ctrl K</kbd></button>
<div class="tools"><a class="gh" href="${repo}" target="_blank" rel="noopener noreferrer">GitHub ${svg('ArrowUpRight',15)}</a>
<a id="locale" lang="${other}" hreflang="${other}" href="../${other}/${p.href}" title="${tr('English','Русский')}" aria-label="${tr('Read in English','Читать по-русски')}">${svg('Languages',17)} ${other.toUpperCase()}</a>
<button id="theme" class="mini" aria-label="${t.theme}" title="${t.theme}">${svg('Moon',19)}${svg('Sun',19)}</button></div></div></header>`
 function picture(item,first){
  const base=(item.shared?'':lang+'/')+item.src
  const path='../wiki/media/'+base
  const [w,h]=measure(base+'.png')
  if(item.gif)measure(base+'.gif')
  const caption=esc(item[lang])
  const ctrl=item.gif?`<button class="play" data-poster="${path}.png" data-gif="${path}.gif" aria-pressed="false">${svg('Play',15)}${svg('Square',14)}<span>${t.demo}</span></button>`:''
  return `<figure class="screen"><button type="button" class="enlarge" aria-label="${t.expand} · ${caption}"><img width="${w}" height="${h}" loading="${first?'eager':'lazy'}" decoding="async" src="${path}.png" alt="${caption}"><span class="max">${svg('Maximize2',17)}</span></button><figcaption>${ctrl}<span>${caption}</span></figcaption></figure>`
 }
 for(const [i,p] of pages.entries()){
  let source=read(path.join(drafts,lang,p.slug+'.md')).trim()
  if(p.slug==='contents'){
   const list=nav.map(g=>'## '+g[lang]+'\n\n'+g.kids.map(q=>'- ['+q[lang]+']('+q.slug+'.md)').join('\n')).join('\n\n')
   source=source.split('<!-- DIRECTORY -->')[0].trimEnd()+'\n\n<!-- DIRECTORY -->\n\n'+list+'\n\n<!-- /DIRECTORY -->'
  }
  if(drafts!==root||p.slug==='contents')write(lang+'/'+p.slug+'.md',source)
  if(p.slug==='contents')source=source.split('<!-- DIRECTORY -->')[0]+'<!-- DIRECTORY -->'
  const sections=[]
  const raw=marked.parse(source,{gfm:true}).replace(/href="(?:\.\/)?([\w-]+)\.md((?:#[^"]*)?)"/g,'href="$1.html$2"').replace('<!-- DIRECTORY -->',catalog)
  if(!raw.startsWith('<h1>')||!raw.includes('<p>'))throw Error(`Missing title or lead ${lang}/${p.slug}`)
  const title=plain(raw.match(/^<h1>(.*?)<\/h1>/s)[1]),intro=plain(raw.match(/<p>(.*?)<\/p>/s)[1])
  const textBlocks=raw.split(/(?=<h2>)/)
  const figures=media[p.slug]||[]
  let figureIdx=0
  let body=textBlocks.map((part,k)=>{
   const heading=k?plain(part.match(/^<h2>(.*?)<\/h2>/s)[1]):title
   if(k)sections.push(heading)
   const clean=plain(part.replace(/^<h[12]>.*?<\/h[12]>/s,''))
   search.push([p.href+(k?'#s'+k:''),heading,p[lang],p[other],clean,p.g[lang]])
   const illustrations=figures.filter(m=>(m.after||0)===k).map(m=>picture(m,k===0&&figureIdx++===0)).join('')
   if(!k&&illustrations)return part.replace('</p>','</p>'+illustrations)
   return part+illustrations
  }).join('')
  if(figures.some(m=>m.after>sections.length))throw Error(`Figure beyond last section ${lang}/${p.slug}`)
  let h=0
  body=body.replace(/<h2>(.*?)<\/h2>/g,(_,s)=>`<h2 id="s${++h}"><a href="#s${h}">${s}</a></h2>`)
   .replace(/<table>.*?<\/table>/gs,compactTable)
   .replaceAll('<pre>',`<div class="sample"><button class="copy" aria-label="${t.copy}">${svg('Copy',15)}<span>${t.copy}</span></button><pre>`).replaceAll('</pre>','</pre></div>')
   .replace(/<a href="https:/g,'<a target="_blank" rel="noopener noreferrer" href="https:')
   .replaceAll('<a href="../wiki/examples/','<a download href="../wiki/examples/')
   .replace(/<p><em>(.+?)<\/em><\/p>/g,'<p class="note">$1</p>')
  const sectionLinks=sections.map((s,k)=>`<a href="#s${k+1}">${esc(s)}</a>`).join('')
  if(sections.length>1){
   const jump='<details class="jump"><summary>'+svg('List',17)+t.aside+svg('ChevronDown',17)+'</summary>'+sectionLinks+'</details>'
   body=body.replace('</p>','</p>'+jump)
  }
  const pager=(q,back)=>q?`<a href="${q.href}">${back?svg('ArrowLeft',16):''}<div><small>${back?t.prev:t.next}</small>${esc(q[lang])}</div>${back?'':svg('ArrowRight',16)}</a>`:'<span></span>'
  const download=`<a href="${p.slug}.md" download>${svg('FileDown',15)} ${t.local}</a>`
  const trail=p.slug==='index'?`${tr('Документация','Documentation')}`:`<a href="index.html">Wiki</a>${svg('ChevronRight',14)}<a class="section" href="contents.html#s${nav.findIndex(g=>g.key===p.group)+1}">${esc(p.g[lang])}</a>${svg('ChevronRight',14)}<span>${esc(p[lang])}</span>`
  write(lang+'/'+p.href,`<!doctype html>
<html lang="${lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)} · Planeptune Studio Wiki</title>
<meta name="description" content="${esc(intro)}">
<link rel="canonical" href="${htmlUrl(lang,p)}">
${langs.map(l=>`<link rel="alternate" hreflang="${l}" href="${htmlUrl(l,p)}">`).join('\n')}
<meta property="og:type" content="article"><meta property="og:title" content="${esc(title)} · Planeptune Studio"><meta property="og:description" content="${esc(intro)}">
<meta property="og:image" content="${publicURL}/wiki/${figures.length?'media/'+(figures[0].shared?'':lang+'/')+figures[0].src+'.png':'Planeptune.png'}">
<link rel="icon" href="../wiki/Planeptune.png">${theme}<link rel="stylesheet" href="../wiki/guide.css">
<script defer src="search.js"></script><script defer src="../wiki/guide.js"></script></head>
<body><a class="skip" href="#content">${tr('К содержанию','Skip to content')}</a>${header(p)}
<div class="veil"></div>
<div class="frame"><nav id="nav" aria-label="${t.toc}"><a class="version" href="${repo}/releases/tag/v0.1-beta.1">${svg('Tag',15)}<span>${version}</span></a>${side(p)}</nav>
<main id="content"><div class="crumb">${trail}</div>
<article>${body}</article>
<div class="pager">${pager(pages[i-1],true)}${pager(pages[i+1],false)}</div>
<footer>Planeptune Studio · ${version} ${download}</footer></main>
<aside aria-label="${t.aside}"><h3>${t.aside}</h3>${sectionLinks}
<div class="extras">${download}<a href="contents.html">${svg('List',16)} ${tr('Все статьи','All articles')}</a></div></aside></div>
${dialogs}</body></html>`)
 }
 write(lang+'/search.js','const chapters='+JSON.stringify(search)+';\n')
 console.log(lang,pages.length,'articles,',search.length,'sections')
}
write('.nojekyll','')
write('sitemap.xml',`<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${langs.flatMap(l=>pages.map(p=>`<url><loc>${htmlUrl(l,p)}</loc></url>`)).join('\n')}\n</urlset>`)
function entry(error){
 const base=error?publicURL+'/':''
 const title=error?'404 · Planeptune Studio Wiki':'Planeptune Studio Wiki'
 const choose=error?'<p>Page not found. Выберите язык руководства.</p>':`<script>let language=navigator.language.startsWith('ru')?'ru':'en';try{const remembered=localStorage.getItem('ps-lang');if(['ru','en'].includes(remembered))language=remembered}catch{}location.replace(language+'/index.html'+location.search+location.hash)</script>`
 return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${title}</title>${theme}<link rel="stylesheet" href="${base}wiki/guide.css"><link rel="icon" href="${base}wiki/Planeptune.png"></head><body><main class="start"><img src="${base}wiki/Planeptune.png" width="64" alt=""><h1>${title}</h1>${choose}<p><a lang="en" href="${base}en/index.html">English</a> · <a lang="ru" href="${base}ru/index.html">Русский</a></p></main></body></html>`
}
write('index.html',entry(false))
write('404.html',entry(true))
console.log(allFiles.size,'media files')

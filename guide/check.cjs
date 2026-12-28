'use strict'
const fs=require('node:fs'),path=require('node:path')
const root=path.resolve(process.argv[2]||path.join(__dirname,'../docs'))
const read=f=>fs.readFileSync(path.join(root,f),'utf8')
const langs=['ru','en']
const sectionCount=JSON.parse(fs.readFileSync(path.join(__dirname,'sections.json'),'utf8')).length
const slugs=fs.readdirSync(__dirname).filter(s=>s.endsWith('-index.json')).sort().flatMap(s=>JSON.parse(fs.readFileSync(path.join(__dirname,s),'utf8'))).map(q=>q.slug)
const pages=['index.html','404.html',...langs.flatMap(l=>slugs.map(slug=>l+'/'+slug+'.html'))]
const links=new Set(), files=new Map(), samples=new Set(), anchors=new Map(), problems=[]
const check=(ok,message)=>{if(!ok)problems.push(message)}
const list=dir=>fs.readdirSync(path.join(root,dir),{recursive:true,withFileTypes:true}).filter(d=>d.isFile()).map(d=>path.relative(root,path.join(d.parentPath,d.name)).replaceAll('\\','/'))
const expected=new Set([...pages,'sitemap.xml','.nojekyll',...list('wiki'),...langs.flatMap(list)])
const versions=new Map()
const guideScript=read('wiki/guide.js')
const tasks=guideScript.split('const taskRoutes=[')[1]?.split('\n]')[0]||''
const routes=Array.from(tasks.matchAll(/\['([\w-]+\.html(?:#s\d+)?)',\//g),m=>m[1])
check(routes.length>0,'Missing search task routes')
for(const name of ['Planeptune.png','guide.css','guide.js']){
 const source=fs.readFileSync(path.join(__dirname,name))
 check(source.equals(fs.readFileSync(path.join(root,'wiki',name))),'Rebuild the guide to update '+name)
 versions.set(name,'v='+require('node:crypto').createHash('sha256').update(source).digest('hex').slice(0,12))
}
const images=list('wiki/media')
for(const f of images){
 const data=fs.readFileSync(path.join(root,f))
 const ok=f.endsWith('.gif')?data.subarray(0,4).toString()==='GIF8'&&data[data.length-1]===59:f.endsWith('.png')&&data.readUInt32BE(0)===0x89504e47
 check(ok,'Bad image '+f)
 versions.set(f,'v='+require('node:crypto').createHash('sha256').update(data).digest('hex').slice(0,12))
}
function inspect(f){
 const s=read(f)
 check(!/[\uFFFD\u0000]|(?:^|\W)[a-z]:[\\/](?:Users[\\/]|CODEX-WORK|CLAUDE-WORK)|file:\/{2}|localhost:\d+|127\.0\.0\.1:\d+/i.test(s),f+' contains a machine path or bad character')
 return s
}
for(const f of pages){
 const s=inspect(f)
 files.set(f,s)
 const ids=Array.from(s.matchAll(/\sid="([^"]+)"/g),v=>v[1])
 anchors.set(f,new Set(ids))
 check(ids.length===anchors.get(f).size,'Duplicate ids in '+f)
 check((s.match(/<h1>/g)||[]).length===1,'Missing or duplicate title in '+f)
 check(s.includes('wiki/Planeptune.png?'+versions.get('Planeptune.png')+'"'),f+' missing or outdated Wiki logo')
 if(f.includes('/')){
  check(s.includes('<html lang="'+f.split('/')[0]+'"'),f+' language')
  check((s.match(/aria-current="page"/g)||[]).length===1,f+' navigation')
  check(s.includes('<article>')&&!s.includes('<!-- DIRECTORY -->'),f+' incomplete')
  check(s.includes('<dialog id="sections"')&&s.includes('id="locale"')&&s.includes('id="theme"'),f+' missing guide controls')
  check(s.includes('data-index="search.js"')&&!s.includes('src="search.js"'),f+' must load search on demand')
  check((s.match(/<details(?: open class="current")?><summary>/g)||[]).length===sectionCount,f+' missing topic')
  check((s.match(/class="current"/g)||[]).length===1,f+' missing active group')
  if(f.endsWith('/index.html')){
   check(s.includes('class="book"')&&s.includes('class="search-trigger big"'),f+' missing guide cover')
   const topics=Array.from(s.matchAll(/<a href="contents\.html#s(\d+)">/g),m=>Number(m[1]))
   check(topics.length===sectionCount&&topics.every((n,i)=>n===i+1),f+' home directory')
  }
  const md=inspect(f.replace('.html','.md'))
  check((md.match(/^```/gm)||[]).length%2===0,f+' fenced code')
  check((s.match(/<h2 id=/g)||[]).length===(md.match(/^## /gm)||[]).length,f+' heading count')
  const content=s.split('<article>')[1].split('</article>')[0]
  check(!/<(?:iframe|script|form)\b|\son[a-z]+="/i.test(content),f+' unexpected active markup')
  check(!s.includes('<!-- shot:'),f+' unexpanded screenshot')
  if(s.includes('data-lesson='))check(content.includes('<h2 id="s1">'),f+' needs numbered lesson headings')
  if(f.startsWith('en/'))check(anchors.get('ru/'+f.slice(3)).size===anchors.get(f).size,f+' mismatched headings')
 }
}
for(const [file,s] of files){
 for(const [,url] of s.matchAll(/\s(?:href|src|data-(?:gif|poster|index))="([^"]*)"/g)){
  if(/^https:\/\//.test(url))continue
  if(/^mailto:/.test(url))continue
  const [pathQuery,hash]=url.split('#')
  const [name,query]=pathQuery.split('?')
  const dest=name?path.posix.normalize(path.posix.join(path.posix.dirname(file),decodeURIComponent(name))):file
  const version=versions.get(dest)??versions.get(path.posix.basename(name))
  if(version||query!==undefined)check(query===version,file+' unexpected or outdated query '+url)
  const link=dest+'#'+(hash||'')
  if(links.has(link))continue
  links.add(link)
  check(expected.has(dest)&&fs.existsSync(path.join(root,dest)),file+' missing '+url)
  if(hash)check(anchors.get(dest)?.has(hash),file+' invalid anchor '+url)
  if(dest.startsWith('wiki/examples/'))samples.add(dest)
 }
}
for(const lang of langs){
 const index=JSON.parse(inspect(lang+'/search.js').replace(/^const chapters=/,'').replace(/;\s*$/,''))
 const searchable=new Set(index.map(row=>row[0]))
 for(const route of routes)check(searchable.has(route),lang+' missing task search destination '+route)
 const n=slugs.reduce((n,slug)=>n+(files.get(lang+'/'+slug+'.html').match(/<h2 id=/g)||[]).length+1,0)
 check(index.length===n,'search section count '+lang)
 for(const [url] of index){
  const [href,hash]=url.split('#')
  const a=anchors.get(lang+'/'+href)
  check(a&&(!hash||a.has(hash)),'Invalid search target '+url)
 }
 for(const ext of ['.html','.md']){
  const actual=list(lang).filter(f=>f.endsWith(ext))
  check(actual.length===slugs.length,lang+' unexpected '+ext+' page count '+actual.length)
 }
 for(const [sample,slug,code,num] of [
  ['main.lua','script-graph','lua'],['script.json','script-graph','json'],['stock.csv','project-tables','csv'],['early-hp.svsext.json','script-filters','json'],['radio.json','profile-schema','json'],['build_radio.py','profile-schema','python'],['HpMargin.cs','script-extension-api','csharp'],['scout.lua','script-start','lua'],['scout-runtime.lua','script-start','lua',1]
 ]){
  const source=read(lang+'/'+slug+'.md').replaceAll('\r\n','\n').split('```'+code+'\n')[(num||0)+1]?.split('\n```')[0]
  check(source?.trim()===read('wiki/examples/'+sample).replaceAll('\r\n','\n').trim(),'Sample mismatch '+lang+' '+sample)
 }
 console.log(lang,slugs.length,'articles,',n,'indexed sections')
}
const look=JSON.parse(read('wiki/examples/uni-polaris.svslook.json'))
const combat=JSON.parse(read('wiki/examples/Combat.svsforms.json'))
check(look.target.hero===6&&look.id==='uni-polaris'&&look.build==='11797782'&&look.build===combat.build,'Uni example identity')
check(look.parts.length===2&&look.parts.every((p,i)=>p.slot===['LOC_T08','LOC_T09'][i]&&p.offset[1]===0.03&&p.glow.color==='60CED4'&&p.glow.power===2),'Uni wing settings')
check(look.transition.ms===1200&&look.transition.count===10&&JSON.stringify(look.transition.keys)==='[[30,22,-18,70,95,90],[70,10,12,120,155,240]]','Uni keyframes')
const uni=combat.forms['6']
check(uni.entry.level===9&&uni.entry.threshold===70&&uni.entry.fee===15&&uni.hdd.rates[0]===115&&uni.hdd.skills[8]===6043&&uni.hdd.skills[11]===6051,'Uni combat settings')
for(const f of [...images,...list('wiki/examples')])check(links.has(f+'#'),'Unreferenced file '+f)
check((read('sitemap.xml').match(/<url>/g)||[]).length===2*slugs.length,'sitemap count')
console.log(links.size,'distinct local link targets,',images.length,'media files,',samples.size,'downloads')
if(problems.length){console.error(problems.slice(0,70).join('\n'),'\nTotal issues:',problems.length);process.exitCode=1}
else console.log('Wiki checks passed.')

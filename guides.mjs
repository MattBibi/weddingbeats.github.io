import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {guides} from './guide-content.mjs';
import {planner, plannerBody} from './planner-template.mjs';
const base = new URL('./',import.meta.url);
const domain='https://weddingbeats.ca';
const all=[...guides,planner];
const esc = s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const url = file=>'/'+file+'?v='+createHash('sha256').update(readFileSync(new URL(file,base))).digest('hex').slice(0,10);
const tag = '<svg viewBox="0 0 24 24" class="arr" aria-hidden="true"><path d="M3 21 21 3 M5 3H21V19"/></svg>';
const num = n=>String(n).padStart(2,'0');
const nav = active=>all.map(p=>`<a href="/${p.slug}/"${p.slug===active?' aria-current="page"':''}>${esc(p.label)}</a>`).join('\n');
export function homeMenu() {
  return `<details class="guide-menu">
  <summary class="logo" aria-label="Wedding Beats wedding planning guides" title="Open wedding planning guides">Wedding Beats</summary>
  <nav aria-label="Wedding planning"><a href="/music-planner/">Free music planner ↗</a><a href="/requests/">Free guest song requests ↗</a>${nav().split('\n').slice(0,-1).join('\n')}</nav>
</details>`;
}
function article(g) {
  const next=all.find(p=>p.slug===g.next);
  const faq=g.slug==='faq';
  const entries=g.sections.map(([name,body,link,href,tip],i)=>{
    const copy=`<div class="body-copy"><p>${esc(body)}</p>${tip?`<p class="tip">${esc(tip)}</p>`:''}${link?`<a class="textlink" href="${esc(href)}"${href.startsWith('https:')?' rel="noreferrer"':''}>${esc(link)} ${tag}</a>`:''}</div>`;
    return faq ? `<details class="answer"${i===0?' open':''}><summary><span class="ordinal">${num(i+1)}</span>${esc(name)}</summary>${copy}</details>` :
    `<section class="entry"><span aria-hidden="true" class="ordinal">${num(i+1)}</span><h3>${esc(name)}</h3>${copy}</section>`;
  }).join('\n');
  return `<main id="main">
  <section class="cover">
    <div class="letter">
      <p class="eyebrow">${esc(g.kicker)}</p>
      <h1>${esc(g.headline[0])} <em>${esc(g.headline[1])}</em></h1>
      <p class="lead">${esc(g.lead)}</p>
      ${g.slug==='wedding-dj-pricing'?`<a class="action" href="/#enquire">Request a personal quote ${tag}</a>`:`<a class="textlink" href="/music-planner/">Plan your music for free ${tag}</a>`}
    </div>
    <div class="still-life" aria-hidden="true">
      <div class="disc"><span></span></div>
      <div class="print"><div class="photo ${g.art}"></div><div class="caption">Wedding Beats <span>Vancouver, BC</span></div></div>
      <svg class="thread" viewBox="0 0 580 162" fill="none"><path d="M2 104C95 38 199 147 276 85S407 64 356 89S332 17 439 38Q560 67 574 3"/><circle cx="4" cy="103" r="4"/></svg>
    </div>
  </section>
  <section class="contents">
    <h2>${esc(g.intro)}</h2>${g.note?`<p class="credit">${esc(g.note)}</p>`:''}
    ${entries}
  </section>
  ${g.aside?`<aside class="pull"><p class="eyebrow">${esc(g.asideLabel||'Wedding Beats')}</p><p>${esc(g.aside)}</p></aside>`:''}
  <nav class="continue" aria-label="Next steps"><a href="/#enquire">${g.slug==='wedding-dj-pricing'?'Request a quote':'Check your date'} ${tag}</a>
    <a href="/${next.slug}/">${esc(next.label)} ${tag}</a></nav>
</main>`;
}
function schema(g, graph) {
  const root=domain+'/', link=root+g.slug+'/';
  const page={'@type':g===planner?'WebPage':g.slug==='faq'?'FAQPage':'WebPage','@id':link+'#page',url:link,
    name:g.title,description:g.description,inLanguage:'en-CA',isPartOf:{'@id':root+'#website'},
    about:{'@id':root+'#wedding-dj'},breadcrumb:{'@id':link+'#path'}};
  if(g===planner) page.mainEntity={'@type':'WebApplication',name:g.title,url:link,applicationCategory:'LifestyleApplication',operatingSystem:'Web browser',isAccessibleForFree:true};
  if(g.slug==='faq') page.mainEntity=g.sections.map(([name,text])=>({'@type':'Question',name,acceptedAnswer:{'@type':'Answer',text}}));
  const trail={'@type':'BreadcrumbList','@id':link+'#path',itemListElement:[{'@type':'ListItem',position:1,name:'Wedding Beats',item:root},{'@type':'ListItem',position:2,name:g.label,item:link}]};
  return JSON.stringify({'@context':'https://schema.org','@graph':[...graph,page,trail]}).replaceAll('<','\\u003c');
}
export function buildGuides(home) {
  const graph = JSON.parse(home.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1])['@graph'];
  for(const g of all){
    const path='/'+g.slug+'/', title=esc(g.title+' | Wedding Beats'), desc=esc(g.description);
    const dir=new URL(g.slug+'/',base);
    const structured=schema(g,graph);
    const hash=createHash('sha256').update(structured).digest('base64');
    const html=`<!doctype html>
<html lang="en-CA">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'sha256-${hash}'; base-uri 'none'; object-src 'none'; form-action 'none'; connect-src 'none'">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${title}</title>
  <link rel="canonical" href="${domain+path}">
  <meta name="description" content="${desc}">
  <meta name="robots" content="index,follow,max-image-preview:large">
  <meta name="theme-color" content="#0b0a0a">
  <meta name="referrer" content="strict-origin-when-cross-origin">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="Wedding Beats">
  <meta property="og:locale" content="en_CA">
  <meta property="og:title" content="${title}">
  <meta property="og:description" content="${desc}">
  <meta property="og:url" content="${domain+path}">
  <meta property="og:image" content="${domain}/assets/vows.webp">
  <meta property="og:image:alt" content="Newlyweds dancing beneath a mirror ball">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="icon" href="/favicon.svg">
  <link rel="preload" href="/assets/BodoniModa-400Regular_Italic.woff" as="font" type="font/woff" crossorigin>
  <link rel="stylesheet" href="${url('guide.css')}">
  ${g===planner?`<link rel="stylesheet" href="${url('planner.css')}">
  <script defer src="${url('plan-pdf.js')}"></script>
  <script defer src="${url('planner.js')}"></script>`:''}
  <script type="application/ld+json">${structured}</script>
</head>
<body${g===planner?' class="planning"':''}>
<a class="skip" href="#main">Skip to content</a>
<header><a class="wordmark" href="/" aria-label="Wedding Beats home">Wedding Beats</a><a class="where" href="/wedding-dj-vancouver/">Vancouver Wedding DJ</a><a class="check" href="/#enquire">Check your date ${tag}</a></header>
<nav class="guidebar" aria-label="Quick links">
  <details><summary>Wedding guide</summary><div>${nav(g.slug)}</div></details>
  ${g===planner?'<a href="/faq/">Planning FAQ</a>':'<a href="/music-planner/">Free music planner '+tag+'</a>'}
</nav>
${g===planner?plannerBody(tag):article(g)}
<footer><a href="/" class="wordmark">Wedding Beats</a><p>Vancouver, BC, Canada</p><nav aria-label="Wedding planning">${nav(g.slug)}</nav></footer>
</body>
</html>`;
    mkdirSync(dir,{recursive:true});
    writeFileSync(new URL('index.html',dir),html+'\n');
  }
  const paths=['/',...all.map(g=>'/'+g.slug+'/')];
  writeFileSync(new URL('sitemap.xml',base),'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+paths.map(p=>'  <url><loc>'+domain+p+'</loc></url>').join('\n')+'\n</urlset>\n');
}

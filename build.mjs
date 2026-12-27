// After editing the CSS or JS, run "node build.mjs" and commit the updated index.html.
// Inline these small files for the first paint. Keep the CSP limited to the built content.
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {buildGuides,homeMenu} from './guides.mjs';
const read = file => readFileSync(new URL(file, import.meta.url),'utf8').replaceAll('\r\n','\n');
let html = read('index.html');
function embed(element, id, files) {
  const start = '<' + element + ' id="' + id + '">';
  const end = '</' + element + '>';
  const body = '\n' + files.map(f => read(f).trim()).join('\n') + '\n';
  const i = html.indexOf(start), j = html.indexOf(end,i);
  if (i<0 || j<i || body.includes(end)) throw Error('Check ' + id);
  html = html.slice(0,i+start.length) + body + html.slice(j);
  return "'sha256-" + createHash('sha256').update(body).digest('base64') + "'";
}
const css = embed('style','design',['style.css','turntable.css']);
const js = embed('script','interactions',['turntable.js','wedding.js']);
if (!html.includes("default-src 'self';")) throw Error('Missing CSP');
html = html.replace(/default-src 'self';( style-src 'self' 'sha256-[^']+'; script-src 'self' 'sha256-[^']+';)?/,
  "default-src 'self'; style-src 'self' " + css + "; script-src 'self' " + js + ";");
const menu=/<!-- guide-start -->[\s\S]*?<!-- guide-end -->/;
if(!menu.test(html))throw Error('Missing guide menu');
html=html.replace(menu,()=> '<!-- guide-start -->'+homeMenu()+'<!-- guide-end -->');
buildGuides(html);
writeFileSync(new URL('index.html',import.meta.url),html);

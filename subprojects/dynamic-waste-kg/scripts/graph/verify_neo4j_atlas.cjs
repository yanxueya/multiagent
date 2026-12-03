/* Offline DOM and SVG checks. Does not open or automate a Windows browser. */
const fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'../..');
const deps=path.join(root,'artifacts/kg_atlas_qa/node_modules');
const {JSDOM,VirtualConsole}=require(path.join(deps,'jsdom'));
const {Resvg}=require(path.join(deps,'@resvg/resvg-js'));
const out=path.join(root,'visualizations/kg_atlas');
const html=fs.readFileSync(path.join(out,'index.html'),'utf8');
const errors=[];const vc=new VirtualConsole();vc.on('jsdomError',e=>errors.push(e.message));
const dom=new JSDOM(html,{runScripts:'dangerously',url:'http://localhost/kg_atlas/',virtualConsole:vc});
const w=dom.window,d=w.document,stats=[];
function check(name,fn){fn();stats.push(name)}
const data=JSON.parse(d.getElementById('kg-data').textContent);
const business=data.nodes.filter(n=>!n.labels.includes('KGSchemaDefinition'));
const edges=data.edges.filter(e=>!e.relation.startsWith('SCHEMA_'));
function click(view){d.querySelector(`[data-view="${view}"]`).click()}
function saveGraph(name){
 const svg=d.querySelector('#canvas svg').cloneNode(true);
 svg.querySelectorAll('.selected,.muted-node').forEach(n=>n.classList.remove('selected','muted-node'));
 const style=d.createElementNS('http://www.w3.org/2000/svg','style');
 style.textContent=d.querySelector('style').textContent;svg.insertBefore(style,svg.firstChild);
 const src=new w.XMLSerializer().serializeToString(svg);
 fs.writeFileSync(path.join(out,name+'.svg'),src);
 const r=new Resvg(src,{fitTo:{mode:'width',value:1920},font:{loadSystemFonts:true,defaultFontFamily:'Segoe UI'}});
 fs.writeFileSync(path.join(out,name+'.png'),r.render().asPng());
}
check('Overview shows every business node once',()=>assert.equal(d.querySelectorAll('#canvas [data-node]').length,business.length));
check('Overview renders exactly the 10 stored business relationships',()=>assert.deepEqual([...d.querySelectorAll('[data-edge]')].map(n=>n.dataset.edge).sort(),edges.map(e=>e.id).sort()));
check('All 10 category names are visible',()=>data.nodes.filter(n=>n.labels.includes('WasteCategory')).forEach(n=>assert(d.querySelector('#canvas').textContent.includes(n.properties.category_name))));
saveGraph('01_three_layer_graph');
check('Node inspector exposes current state',()=>{const n=business.find(n=>n.labels.includes('ObjectInstance'));d.querySelector(`#canvas [data-node="${n.id}"]`).dispatchEvent(new w.MouseEvent('click',{bubbles:true}));assert(d.getElementById('inspector').textContent.includes('completed'));assert(d.getElementById('inspector').textContent.includes('attempt_count'))});
click('categories');check('Category view has 10 detailed cards',()=>assert.equal(d.querySelectorAll('.category').length,10));
const search=d.getElementById('search');search.value='glass';search.dispatchEvent(new w.Event('input'));
check('Search narrows category cards',()=>assert.equal(d.querySelectorAll('.category').length,1));
search.value='';search.dispatchEvent(new w.Event('input'));
click('events');check('All eight event types and fourteen actions are accessible',()=>{assert.equal(d.querySelectorAll('.events .event-card').length,8);assert.equal(d.querySelectorAll('.action').length,14);assert.equal(d.querySelectorAll('.cards .event-card').length,5)});
check('Action click opens action rather than parent event',()=>{const a=d.querySelector('.action');a.click();assert(d.querySelector('#inspector h3').textContent.includes(a.textContent))});
check('Zero recorded event types remain visibly zero',()=>assert.equal([...d.querySelectorAll('.events .event-card')].filter(n=>n.textContent.includes('0 recorded')).length,6));
click('case');check('Recorded case preserves all business edges',()=>assert.equal(d.querySelectorAll('[data-edge]').length,edges.length));
check('Two case-bound RGB images are embedded',()=>assert.equal(d.querySelectorAll('.evidence-strip img').length,2));
saveGraph('02_recorded_transition');
click('network');check('Event network contains all 8 types and 14 action nodes',()=>assert.equal(d.querySelectorAll('#canvas [data-node]').length,22));
check('Event network edges exactly reproduce SCHEMA_ACTION',()=>assert.deepEqual([...d.querySelectorAll('[data-edge]')].map(n=>n.dataset.edge).sort(),data.edges.filter(e=>e.relation==='SCHEMA_ACTION').map(e=>e.id).sort()));
saveGraph('03_event_action_network');
click('queries');check('Six focused Neo4j query panels',()=>assert.equal(d.querySelectorAll('.copy-query').length,6));
check('No external scripts or stylesheet dependencies',()=>{assert.equal(d.querySelectorAll('script[src],link[rel="stylesheet"]').length,0)});
check('English display text',()=>assert(!/[\u3400-\u9fff]/.test(d.getElementById('canvas').textContent)));
check('No runtime script errors',()=>assert.deepEqual(errors,[]));
fs.writeFileSync(path.join(out,'interaction_check.json'),JSON.stringify({passed:stats.length,checks:stats,dom_engine:'jsdom',svg_renderer:'resvg',browser_visual_qa:false},null,2));
console.log(JSON.stringify({checks_passed:stats.length,errors,svg_previews:3}));
w.close();

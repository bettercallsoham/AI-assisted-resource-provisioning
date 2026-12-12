import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
const require=createRequire(import.meta.url);
const ts=require('typescript'),React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
function compile(name){
 const source=fs.readFileSync(fileURLToPath(new URL('../src/'+name,import.meta.url)),'utf8');
 const js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX,esModuleInterop:true}}).outputText;
 const module={exports:{}};new Function('require','module','exports',js)(require,module,module.exports);return module.exports;
}
const {retainResourceSnapshot:retain}=compile('resourceSnapshot.ts');
const Panel=compile('ResourceDecisions.tsx').default;
const good={resources:{available:true,cpu_utilization:.9,cpu_limit_cores:.75,memory_working_mib:25,memory_limit_mib:256},resource_plan:{actions:[{resource:'cpu',scale:true,label:'CPU',action:'Increase CPU',detail:'Measured throttling',evidence:'measured'}]}};
const initial=retain(null,good,1000),missing=retain(initial,{resources:{available:false},resource_plan:{actions:[]}},2000);
assert.equal(missing.resources,initial.resources);assert.equal(missing.resource_plan,initial.resource_plan);
assert.equal(missing.resource_stale,true);assert.equal(missing.resource_last_confirmed,1000);
const recovered=retain(missing,{...good,resources:{...good.resources,cpu_limit_cores:1.5}},3000);
assert.equal(recovered.resource_stale,false);assert.equal(recovered.resources.cpu_limit_cores,1.5);
for(const snapshot of [retain(null,{resources:{available:false}},0),initial,missing,recovered]){
 const html=renderToStaticMarkup(React.createElement(Panel,{resources:snapshot.resources,plan:snapshot.resource_plan,stale:snapshot.resource_stale,lastConfirmed:snapshot.resource_last_confirmed}));
 assert.equal((html.match(/class="resource-action(?: |")/g)||[]).length,3);
 assert.ok(html.includes('What needs to scale?'));
 if(snapshot===missing){assert.ok(html.includes('temporarily unavailable'));assert.ok(html.includes('Increase CPU'));}
}
console.log('PASS: cold start, available, unavailable and recovery retain three cards; stale readings are labeled and missing numeric fields render safely.');

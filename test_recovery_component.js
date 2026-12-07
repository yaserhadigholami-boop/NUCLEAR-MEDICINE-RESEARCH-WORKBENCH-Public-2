// Component message logic test in Node; simulated DOM and storage, not a browser.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'recovery_frontend/index.html'),'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
function frame(store, fail=false){
 const messages=[], el={textContent:'',className:''};
 const parent={postMessage:x=>messages.push(x)}; let listener;
 const ctx={window:{parent,addEventListener:(type,fn)=>{listener=fn}},document:{getElementById:()=>el,body:{scrollHeight:40}},sessionStorage:{getItem:k=>{if(fail)throw Error('blocked'); return store.get(k)??null},setItem:(k,v)=>{if(fail)throw Error('blocked');store.set(k,v)}},Date,Math,Error};
 vm.runInNewContext(source,ctx);
 const render=(mode,snapshot)=>listener({source:parent,data:{type:'streamlit:render',args:{mode,snapshot}}});
 const value=()=>JSON.parse(JSON.stringify(messages.filter(m=>m.type==='streamlit:setComponentValue').at(-1)?.value));
 return {render,value,el,messages};
}
const store=new Map(), first=frame(store), snapshot=JSON.stringify({settings:{day_n:10}});
assert.equal(first.messages[0].type,'streamlit:componentReady');
first.render('load');assert.deepEqual(first.value(),{kind:'loaded',snapshot:null,disabled:false});
first.render('save',snapshot);assert.match(first.el.textContent,/draft saved/);
const reload=frame(store);reload.render('load');assert.equal(reload.value().snapshot,snapshot);
reload.render('hold');assert.equal(store.get('nucmed-workbench-refresh-v1'),snapshot);
const separate=frame(new Map());separate.render('load');assert.equal(separate.value().snapshot,null);
reload.render('disabled');const cleared=frame(store);cleared.render('load');assert.deepEqual(cleared.value(),{kind:'loaded',snapshot:null,disabled:true});
const blocked=frame(new Map(),true);blocked.render('load');assert.equal(blocked.value().kind,'unavailable');
console.log('Component message tests passed (mock DOM/storage): boot, save, reload, hold, isolated store, disable, blocked storage.');

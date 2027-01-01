'use strict';
// Execute the actual inline prediction page with synthetic DOM and deferred
// HTTP responses. No weather model or network is used.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert(script,'Prediction script missing');
const ids=['cloud','humidity','pressure','wind','direction','dewpoint','Sunshine'];
const tick=()=>new Promise(resolve=>setImmediate(resolve));

function mount(){
 const nodes=new Map(),requests=[],timers=new Map();
 let timerId=0;
 const windowListeners=new Map();
 for (const [i,id] of [...ids,'predict','result','prediction-form'].entries()){
  const listeners=new Map();
  nodes.set(id,{value:String(i+1),textContent:'',disabled:false,
   focus(){this.focused=true;},
   addEventListener(name,fn){listeners.set(name,fn);},
   input(value){this.value=value;listeners.get('input')?.({target:this});},
   dispatch(name,event){return listeners.get(name)?.(event);}
  });
 }
 const context=vm.createContext({
  document:{getElementById:id=>nodes.get(id)},
  window:{addEventListener(name,fn){windowListeners.set(name,fn);}},
  AbortController,
  setTimeout(fn,delay){assert.equal(delay,15000);const id=++timerId;timers.set(id,fn);return id;},
  clearTimeout(id){timers.delete(id);},
  fetch(url,options){
   return new Promise((resolve,reject)=>{
    const signal=options.signal;
    signal?.addEventListener('abort',()=>reject(Error('Synthetic abort')),{once:true});
    requests.push({url,body:JSON.parse(options.body),resolve,reject,signal});
   });
  }
 });
 vm.runInContext(script,context);
 return {nodes,requests,timers,pageshow(){windowListeners.get('pageshow')?.({persisted:true});},expire(){assert.equal(timers.size,1,'Request needs a bounded timeout');const [id,fn]=timers.entries().next().value;timers.delete(id);fn();},predict:()=>vm.runInContext('predict()',context)};
}

async function main(){
 const keyboard=mount();
 assert.match(html,/<form[^>]*id="prediction-form"[^>]*>/);
 assert.match(html,/<button[^>]*id="predict"[^>]*type="submit"/);
 assert.doesNotMatch(html,/<button[^>]*onclick="predict/);
 let prevented=0;
 const submission=()=>keyboard.nodes.get('prediction-form').dispatch('submit',{preventDefault(){prevented++}});
 const firstSubmission=submission();await tick();
 assert.equal(prevented,1,'form submission must prevent default navigation');
 assert.equal(keyboard.requests.length,1);
 await submission();assert.equal(keyboard.requests.length,1,'repeat keyboard submit may not send duplicate request');
 keyboard.requests[0].resolve({ok:true,json:async()=>({prediction:'No Rain'})});
 await firstSubmission;assert.match(keyboard.nodes.get('result').textContent,/No Rain/);
 keyboard.nodes.get('pressure').value='';
 await submission();assert.equal(keyboard.requests.length,1);
 assert.equal(keyboard.nodes.get('pressure').focused,true);
 const m=mount(),node=id=>m.nodes.get(id);
 let p=m.predict();await tick();
 assert.equal(node('predict').disabled,true);assert.equal(m.requests.length,1);
 assert.equal(m.requests[0].url,'/predict');
 assert.equal(m.requests[0].body.humidity,2);
 node('humidity').input('55');
 m.requests[0].resolve({ok:true,json:async()=>({prediction:'Rain Tomorrow'})});
 await p;
 assert.doesNotMatch(node('result').textContent,/Rain Tomorrow/,'Old result must not label edited inputs');
 assert.match(node('result').textContent,/inputs changed|predict again/i);
 assert.equal(node('predict').disabled,false);
 p=m.predict();await tick();
 assert.equal(m.requests[1].body.humidity,55);
 m.requests[1].resolve({ok:true,json:async()=>({prediction:'No Rain'})});
 await p;assert.match(node('result').textContent,/No Rain/);
 node('cloud').input('4');
 assert.doesNotMatch(node('result').textContent,/No Rain/,'Editing after a completed result invalidates that display');
 assert.match(node('result').textContent,/inputs changed|predict again/i);
 p=m.predict();await tick();node('pressure').input('999');
 m.requests[2].resolve({ok:false,json:async()=>({error:'Previous inputs error'})});
 await p;assert.doesNotMatch(node('result').textContent,/Previous inputs error/);
 assert.match(node('result').textContent,/inputs changed|predict again/i);
 p=m.predict();await tick();node('wind').input('12');
 m.requests[3].reject(Error('Synthetic timeout'));
 await p;assert.doesNotMatch(node('result').textContent,/Connection failed/);
 assert.equal(node('predict').disabled,false);
 p=m.predict();await tick();
 m.requests[4].resolve({ok:false,json:async()=>({error:'Current inputs error'})});
 await p;assert.match(node('result').textContent,/Current inputs error/);
 p=m.predict();await tick();m.requests[5].reject(Error('Synthetic timeout'));
 await p;assert.match(node('result').textContent,/Connection failed/);
 assert.equal(node('predict').disabled,false);
 p=m.predict();await tick();
 let finishJson;
 m.requests[6].resolve({ok:true,json:()=>new Promise(resolve=>{finishJson=resolve;})});
 await tick();assert.equal(typeof finishJson,'function');
 node('direction').input('180');
 finishJson({prediction:'Rain Tomorrow'});await p;
 assert.doesNotMatch(node('result').textContent,/Rain Tomorrow/,'Input edits during JSON decoding also invalidate');
 assert.equal(node('predict').disabled,false);
 node('Sunshine').input('');await m.predict();
 assert.match(node('result').textContent,/Please complete/);assert.equal(node('Sunshine').focused,true);
 assert.equal(m.requests.length,7,'Invalid input must not send a request');
 const silent=mount(),silentStatus=silent.nodes.get('result');
 let restored=silent.predict();await tick();
 // Native restoration and some programmatic form updates need not emit input.
 silent.nodes.get('humidity').value='83';
 silent.requests[0].resolve({ok:true,json:async()=>({prediction:'Rain Tomorrow'})});
 await restored;
 assert.match(silentStatus.textContent,/inputs changed/i);
 assert.doesNotMatch(silentStatus.textContent,/Rain Tomorrow/);
 restored=silent.predict();await tick();
 let decode;
 silent.requests[1].resolve({ok:true,json:()=>new Promise(resolve=>{decode=resolve;})});
 await tick();silent.nodes.get('direction').value='180';
 decode({prediction:'No Rain'});await restored;
 assert.match(silentStatus.textContent,/inputs changed/i);
 assert.doesNotMatch(silentStatus.textContent,/No Rain/);
 restored=silent.predict();await tick();
 assert.equal(silent.requests[2].body.humidity,83);
 assert.equal(silent.requests[2].body.direction,180);
 silent.requests[2].resolve({ok:true,json:async()=>({prediction:'No Rain'})});
 await restored;assert.match(silentStatus.textContent,/No Rain/);
 // BFCache restoration may silently restore inputs after a result has completed.
 silent.pageshow();assert.match(silentStatus.textContent,/No Rain/,'same restored values keep a result');
 silent.nodes.get('humidity').value='70';
 silent.pageshow();assert.match(silentStatus.textContent,/inputs changed/i);
 restored=silent.predict();await tick();
 silent.requests[3].resolve({ok:true,json:async()=>({prediction:'Rain Tomorrow'})});
 await restored;assert.match(silentStatus.textContent,/Rain Tomorrow/);
 silent.nodes.get('cloud').value='7';
 silent.pageshow();assert.doesNotMatch(silentStatus.textContent,/Rain Tomorrow/);

 const malformed=mount(),status=malformed.nodes.get('result');
 for(const payload of [{},{prediction:'Unexpected label'},{prediction:1},null]){
  const pending=malformed.predict();await tick();
  malformed.requests.at(-1).resolve({ok:true,json:async()=>payload});
  await pending;
  assert.equal(status.textContent,'Prediction unavailable.');
 }
 let pending=malformed.predict();await tick();
 malformed.requests.at(-1).resolve({ok:false,json:async()=>null});
 await pending;assert.equal(status.textContent,'Prediction unavailable.');
 pending=malformed.predict();await tick();
 malformed.requests.at(-1).resolve({ok:false,json:async()=>({error:{detail:'not a string'}})});
 await pending;assert.equal(status.textContent,'Prediction unavailable.');
 pending=malformed.predict();await tick();
 malformed.requests.at(-1).resolve({ok:true,json:async()=>{throw SyntaxError('invalid JSON');}});
 await pending;assert.equal(status.textContent,'Prediction unavailable.');
 pending=malformed.predict();await tick();
 malformed.requests.at(-1).resolve({ok:true,json:async()=>({prediction:'🌧 Rain Tomorrow'})});
 await pending;assert.match(status.textContent,/Rain Tomorrow/);
 assert.equal(malformed.nodes.get('predict').disabled,false);
 const timeout=mount();
 let waiting=timeout.predict();await tick();
 timeout.expire();await waiting;
 assert.equal(timeout.requests[0].signal.aborted,true);
 assert.match(timeout.nodes.get('result').textContent,/timed out/i);
 assert.equal(timeout.nodes.get('predict').disabled,false);
 waiting=timeout.predict();await tick();
 const bodySignal=timeout.requests[1].signal;
 timeout.requests[1].resolve({ok:true,json:()=>new Promise((resolve,reject)=>{
  bodySignal.addEventListener('abort',()=>reject(Error('Synthetic body abort')),{once:true});
 })});
 await tick();timeout.expire();await waiting;
 assert.match(timeout.nodes.get('result').textContent,/timed out/i);
 assert.equal(timeout.nodes.get('predict').disabled,false);
 waiting=timeout.predict();await tick();timeout.nodes.get('wind').input('10');
 timeout.expire();await waiting;
 assert.match(timeout.nodes.get('result').textContent,/inputs changed/i);
 waiting=timeout.predict();await tick();
 timeout.requests[3].resolve({ok:true,json:async()=>({prediction:'No Rain'})});
 await waiting;
 assert.match(timeout.nodes.get('result').textContent,/No Rain/);
 assert.equal(timeout.timers.size,0);
 console.log('PASS timeout before headers, timeout while reading body, stale timeout, retry, timer cleanup;');
 console.log('PASS malformed response and JSON handling, retry, stale success, completed result edit, stale HTTP error, stale connection error, JSON decode race, invalid input and button recovery');
}
main().catch(e=>{console.error(e);process.exitCode=1;});

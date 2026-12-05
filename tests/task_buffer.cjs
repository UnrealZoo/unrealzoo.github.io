#!/usr/bin/env node
const fs=require('fs'),vm=require('vm'),assert=require('assert');
let base=fs.readFileSync(require('path').join(__dirname, 'media_loader.cjs'),'utf8').split('(async()=>{')[0];
base=base.replace("'data-autoplay':'','data-poster'", "'data-autoplay':'','data-buffered-loop':'','data-poster'")
.replace("ambient.children=[source];", "ambient.children=[source];ambient.duration=10;ambient.buffered={length:0,start:()=>0,end:()=>0};ambient.readyState=0;const taskWrapper=new Element();taskWrapper.button=new Element({'aria-label':'Play navigation demonstration'});taskWrapper.button.hidden=true;ambient.parentElement=taskWrapper;")
.replace("s==='.uz-preview-play'||s==='.uz-embed-play'", "s==='.uz-preview-play'||s==='.uz-embed-play'||s==='.uz-task-toggle'")
.replace('return {ambient,manual', 'return {taskButton:taskWrapper.button,ambient,manual');
const sandbox={require,console,__dirname};vm.runInNewContext(base+';this.setup=setup;',sandbox);const setup=sandbox.setup;
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function observers(s){return {near:s.observers.find(o=>o.opts.rootMargin==='800px 0px'),play:s.observers.find(o=>!o.opts.rootMargin)}}
function show(s,on=true){observers(s).play.cb([{target:s.ambient,isIntersecting:on,intersectionRatio:on?1:0}])}
function full(s,ranges=[[0,10]]){s.ambient.readyState=2;s.ambient.buffered={length:ranges.length,start:i=>ranges[i][0],end:i=>ranges[i][1]};s.ambient.emit('loadedmetadata');s.ambient.emit('progress')}
(async()=>{
 let s=setup();assert.equal(s.ambient.loads,0);let o=observers(s);assert(o.near,'dedicated task near observer');o.near.cb([{target:s.ambient,isIntersecting:true,intersectionRatio:1}]);assert.equal(s.ambient.preload,'auto');assert.equal(s.ambient.loads,1);show(s);assert.equal(s.ambient.plays,0,'no metadata/buffer, no play');s.ambient.emit('canplaythrough');assert.equal(s.ambient.plays,0);full(s,[[0,4],[4.1,10]]);assert.equal(s.ambient.plays,0,'discontinuous ranges are not full');full(s,[[0.1,10]]);assert.equal(s.ambient.plays,0,'missing start');full(s);assert.equal(s.ambient.plays,1);await tick();assert.equal(s.taskButton.getAttribute('data-state'),'playing');assert.equal(s.ambient.controls,false);
 show(s,false);assert(s.ambient.paused);show(s);assert.equal(s.ambient.plays,2);await tick();s.taskButton.emit('click');assert(s.ambient.paused);show(s,false);show(s);s.document.hidden=true;s.docEvents.visibilitychange();s.document.hidden=false;s.docEvents.visibilitychange();assert.equal(s.ambient.plays,2,'explicit pause survives visibility');s.taskButton.emit('click');assert.equal(s.ambient.plays,3);await tick();
 s=setup();show(s);s.taskButton.emit('click');assert.equal(s.ambient.plays,0,'gesture queues until full');full(s);assert.equal(s.ambient.plays,1);await tick();
 s=setup();let calls=0;s.ambient.play=()=>{calls++;const e=new Error('denied');e.name='NotAllowedError';return Promise.reject(e)};show(s);full(s);await tick();assert.equal(calls,1);s.ambient.emit('progress');show(s);assert.equal(calls,1,'no blocked retries');assert.equal(s.taskButton.getAttribute('data-state'),'blocked');assert(!s.taskButton.hidden);s.ambient.play=()=>{calls++;s.ambient.paused=false;s.ambient.emit('playing');return Promise.resolve()};s.taskButton.emit('click');await tick();assert.equal(calls,2);assert.equal(s.taskButton.getAttribute('data-state'),'playing');
 s=setup();let finish;s.ambient.play=()=>new Promise(resolve=>finish=()=>{s.ambient.paused=false;s.ambient.emit('playing');resolve()});show(s);full(s);show(s,false);finish();await tick();assert(s.ambient.paused,'late play cannot escape offscreen pause');
 s=setup();show(s);full(s);await tick();s.ambient.error={code:2};s.ambient.emit('error');const loads=s.ambient.loads;s.taskButton.emit('click');assert.equal(s.ambient.loads,loads+1,'error retries load');
 s=setup();let finishUser;s.ambient.play=()=>new Promise(resolve=>finishUser=()=>{s.ambient.paused=false;s.ambient.emit('playing');resolve()});show(s);full(s);s.taskButton.emit('click');finishUser();await tick();assert(s.ambient.paused,'late play cannot escape explicit user pause');show(s);assert(s.ambient.paused);
 s=setup();show(s);s.ambient.duration=Infinity;full(s);s.ambient.emit('progress');assert.equal(s.ambient.plays,0,'infinite duration cannot pass full gate');
 s=setup(false);assert.equal(s.ambient.plays,0);full(s);assert.equal(s.ambient.plays,1,'no IO gated fallback');await tick();
 console.log('PASS: full continuous buffer gate, progress readiness, custom controls, queued gesture, blocked retry protection, explicit pause, offscreen/tab resume, pending race, error reload, no-IO');
})().catch(e=>{console.error(e);process.exitCode=1});

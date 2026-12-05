const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
class Element {
  constructor(attrs={}) { this.attrs={...attrs}; this.events={}; this.children=[]; this.hidden=false; this.paused=true; this.loads=0; this.plays=0; this.scrollLeft=0; this.rect={left:0,top:0,right:400,bottom:225,width:400,height:225}; this.classList={toggle:()=>true,contains:()=>false}; }
  getAttribute(n){return n in this.attrs ? this.attrs[n] : null} hasAttribute(n){return n in this.attrs} setAttribute(n,v){this.attrs[n]=v} removeAttribute(n){delete this.attrs[n]}
  addEventListener(n,f){(this.events[n]||(this.events[n]=[])).push(f)} emit(n,e={}){for(const f of this.events[n]||[])f(e)}
  querySelectorAll(s){if(s==='source[data-src]')return this.children.filter(x=>x.hasAttribute('data-src'));if(s==='.item')return this.children;return []}
  querySelector(s){return (s==='.uz-preview-play'||s==='.uz-embed-play')?this.button:null} getBoundingClientRect(){return this.rect} replaceChildren(child){this.children=[child]}
  load(){this.loads++} pause(){this.paused=true} play(){this.plays++;this.paused=false;this.emit('playing');return Promise.resolve()}
  scrollTo(o){this.scrollLeft=o.left}
}
function setup(io=true){
 const ambient=new Element({'data-autoplay':'','data-poster':'ambient.webp'}), source=new Element({'data-src':'ambient.mp4'});ambient.children=[source];
 const manual=new Element({'data-poster':'manual.webp'}); manual.children=[new Element({'data-src':'manual.mp4'})]; const wrapper=new Element();wrapper.button=new Element();manual.parentElement=wrapper;
 const image=new Element({'data-src':'unchanged.gif'}), carousel=new Element();carousel.id='gallery';carousel.children=[{},{},{}];const next=new Element({'data-carousel':'gallery','data-step':'1'});
 const facade=new Element({'data-youtube':'https://www.youtube.com/embed/test?si=token'});facade.button=new Element();
 const observers=[], docEvents={};const document={baseURI:'https://example.com/',createElement:()=>new Element(),readyState:'complete',hidden:false,documentElement:{clientWidth:1200,clientHeight:800},addEventListener:(n,f)=>docEvents[n]=f,querySelectorAll(s){if(s==='.uz-video-facade[data-youtube]')return [facade];if(s==='.navbar-burger')return [];if(s==='.uz-feature-carousel')return [carousel];if(s.includes('data-carousel'))return [next];if(s==='video')return [ambient,manual];if(s.includes('video[data-autoplay]'))return [ambient];if(s.includes('img[data-src]'))return [image];return []},getElementById(){return null}};
 const window={innerWidth:1200,innerHeight:800,addEventListener(){},requestAnimationFrame:f=>f(),getComputedStyle:()=>({overflowX:'visible',overflowY:'visible'})};
 function IntersectionObserver(cb,opts){this.cb=cb;this.opts=opts;this.targets=[];this.observe=t=>this.targets.push(t);this.unobserve=()=>{};observers.push(this)}
 if(io)window.IntersectionObserver=IntersectionObserver;
 const ctx={URL:require('url').URL,window,document,IntersectionObserver:io?IntersectionObserver:undefined,Set,Map,WeakSet,WeakMap,console,requestAnimationFrame:window.requestAnimationFrame,getComputedStyle:window.getComputedStyle};vm.runInNewContext(fs.readFileSync(require('path').join(__dirname, '..', 'static', 'js', 'index.js'),'utf8'),ctx);
 return {ambient,manual,image,carousel,next,observers,document,docEvents,window,facade,button:wrapper.button};
}
(async()=>{
 const s=setup();assert.equal(s.ambient.loads,0);assert.equal(s.manual.loads,0);assert.equal(s.image.getAttribute('src'),null);
 const near=s.observers.find(o=>o.opts.rootMargin);assert(near,'near-viewport observer exists');
 near.cb([{target:s.manual,isIntersecting:true,intersectionRatio:1}]);assert.equal(s.manual.getAttribute('poster'),'manual.webp');assert.equal(s.manual.loads,0);assert.equal(s.manual.children[0].getAttribute('src'),null);
 near.cb([{target:s.ambient,isIntersecting:true,intersectionRatio:1}]);assert.equal(s.ambient.loads,1);assert.equal(s.ambient.plays,0);
 near.cb([{target:s.image,isIntersecting:true,intersectionRatio:1}]);assert.equal(s.image.getAttribute('src'),'unchanged.gif');
 const visible=s.observers.find(o=>o!==near);visible.cb([{target:s.ambient,isIntersecting:true,intersectionRatio:0.11}]);assert.equal(s.ambient.plays,0);visible.cb([{target:s.ambient,isIntersecting:true,intersectionRatio:0.9}]);assert.equal(s.ambient.plays,1);await Promise.resolve();
 visible.cb([{target:s.ambient,isIntersecting:false,intersectionRatio:0}]);assert(s.ambient.paused);
 s.button.emit('click',{preventDefault(){}});assert.equal(s.manual.loads,1);assert.equal(s.manual.plays,1);assert(s.button.hidden);
 s.document.hidden=true;s.docEvents.visibilitychange();assert(s.manual.paused);assert(s.ambient.paused);
 s.next.emit('click');assert.equal(s.carousel.scrollLeft,400);s.next.emit('click');s.next.emit('click');assert.equal(s.carousel.scrollLeft,0);
 let prevented=false;s.carousel.emit('keydown',{target:{},key:'ArrowRight',preventDefault(){prevented=true}});assert(!prevented);assert.equal(s.carousel.scrollLeft,0);
 const fallback=setup(false);assert.equal(fallback.image.getAttribute('src'),'unchanged.gif');assert.equal(fallback.manual.loads,0);assert.equal(fallback.ambient.plays,1);
 const extra=setup();assert.equal(extra.facade.children.length,0);extra.facade.button.emit('click');const iframe=extra.facade.children[0];assert.equal(iframe.src,'https://www.youtube.com/embed/test?si=token&autoplay=1');assert.equal(iframe.title,'UnrealZoo paper video');assert(iframe.allowFullscreen);
 extra.manual.play=()=>Promise.reject(new Error('denied'));extra.button.hidden=true;extra.button.emit('click');await Promise.resolve();assert(!extra.button.hidden);extra.button.hidden=true;extra.manual.emit('error');assert(!extra.button.hidden);
 const order=[];const pic=new Element();pic.tagName='PICTURE';const webp=new Element({'data-srcset':'overview.webp 960w'});pic.querySelectorAll=()=>[webp];const orig=webp.setAttribute.bind(webp);webp.setAttribute=(n,v)=>{order.push('source');orig(n,v)};extra.image.parentElement=pic;const imgSet=extra.image.setAttribute.bind(extra.image);extra.image.setAttribute=(n,v)=>{order.push('img');imgSet(n,v)};extra.observers.find(o=>o.opts.rootMargin).cb([{target:extra.image,isIntersecting:true}]);assert.deepEqual(order,['source','img']);
 extra.ambient.parentElement=extra.carousel;extra.window.getComputedStyle=()=>({overflowX:'hidden',overflowY:'hidden'});extra.ambient.rect={left:400,top:0,right:800,bottom:225,width:400,height:225};extra.observers.find(o=>!o.opts.rootMargin).cb([{target:extra.ambient,isIntersecting:true,intersectionRatio:1}]);assert.equal(extra.ambient.plays,0);
 console.log('PASS: deferred requests, poster-only previews, ambient threshold/pause, gesture playback, tab hiding, carousel wrap/focus, no-IO fallback, deferred YouTube, play rejection/error, picture source ordering, overflow clipping');
})().catch(e=>{console.error(e);process.exit(1)});


(function(){
 var t=document.getElementById('nav-toggle'),n=document.getElementById('navlinks');
 if(t&&n){t.addEventListener('click',function(){var o=n.classList.toggle('open');t.setAttribute('aria-expanded',o?'true':'false');});}
 document.querySelectorAll('[data-copy-target]').forEach(function(b){
  b.addEventListener('click',function(){
   var el=document.getElementById(b.getAttribute('data-copy-target'));if(!el)return;
   var txt=el.textContent;
   function done(){b.textContent='Copied';setTimeout(function(){b.textContent='Copy';},1500);}
   if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(txt).then(done,function(){fallback();});}else{fallback();}
   function fallback(){var ta=document.createElement('textarea');ta.value=txt;document.body.appendChild(ta);ta.select();try{document.execCommand('copy');done();}catch(e){b.textContent='Select and copy';}document.body.removeChild(ta);}
  });
 });
 document.querySelectorAll('[data-search-input]').forEach(function(inp){
  var scope=document.querySelector(inp.getAttribute('data-search-scope')||'body');
  var count=document.querySelector(inp.getAttribute('data-search-count')||'');
  inp.addEventListener('input',function(){
   var q=inp.value.trim().toLowerCase(),shown=0;
   scope.querySelectorAll('[data-search-item]').forEach(function(it){
    var hit=!q||it.textContent.toLowerCase().indexOf(q)>=0;
    it.style.display=hit?'':'none';if(hit)shown++;
   });
   if(count)count.textContent=shown+' shown';
  });
 });
 var di=document.getElementById('doc-search'),dr=document.getElementById('doc-results');
 if(di&&dr&&window.NIX_DOC_INDEX){
  function render(q){
   q=(q||'').trim().toLowerCase();var hits=window.NIX_DOC_INDEX.filter(function(x){return !q||(x.title+' '+x.kind+' '+x.keywords).toLowerCase().indexOf(q)>=0;}).slice(0,60);
   dr.innerHTML=hits.map(function(x){return '<div class="mod"><a href="'+x.href+'">'+x.title+'</a><br><span class="muted">'+x.kind+'</span></div>';}).join('')||'<p class="muted">No matches.</p>';
   var c=document.getElementById('doc-count');if(c)c.textContent=hits.length+' shown (first 60 matches)';
  }
  di.addEventListener('input',function(){render(di.value);});render('');
 }
})();

/* ---- richer motion: scroll reveals/parallax/counters/magnetic/tilt,
   holographic sheen, starfield, arcade easter egg. Transform/opacity
   only, passive listeners + rAF, no hover dependency for scroll motion
   (touch scrolling drives reveals/parallax/progress identically),
   fully off under prefers-reduced-motion, content visible without JS. */
(function(){
 var reduce=window.matchMedia('(prefers-reduced-motion: reduce)');
 var fine=window.matchMedia('(hover:hover) and (pointer:fine)');
 var landing=!!document.querySelector('.hero');
 document.documentElement.classList.add(landing?'landing':'docs');
 if(reduce.matches){return;}
 document.documentElement.classList.add('motion');
 var rafQueue=[],rafPending=false;
 function onFrame(fn){rafQueue.push(fn);if(rafPending)return;rafPending=true;
  requestAnimationFrame(function(){rafPending=false;var q=rafQueue;rafQueue=[];
   q.forEach(function(f){f();});});}

 /* scroll progress */
 var bar=document.createElement('div');bar.id='scroll-progress';bar.setAttribute('aria-hidden','true');
 document.body.appendChild(bar);

 /* starfield / pixel particles, lightweight, pauses when hidden */
 var canvas=document.createElement('canvas');canvas.id='starfield';canvas.setAttribute('aria-hidden','true');
 document.body.insertBefore(canvas,document.body.firstChild);
 var ctx=canvas.getContext('2d'),stars=[],sw=0,sh=0;
 function sizeStars(){
  sw=canvas.width=window.innerWidth;sh=canvas.height=window.innerHeight;
  var n=landing?90:44; /* parity: same count mobile + PC */stars=[];
  for(var i=0;i<n;i++)stars.push({x:Math.random()*sw,y:Math.random()*sh,s:Math.random()<.18?3:2,p:Math.random()*6.28,v:.25+Math.random()*.7});
 }
 sizeStars();
 var starT=0;
 function drawStars(t){
  if(document.hidden){requestAnimationFrame(drawStars);return;}
  starT=t||0;ctx.clearRect(0,0,sw,sh);
  for(var i=0;i<stars.length;i++){var s=stars[i];
   var tw=.35+.65*Math.abs(Math.sin(starT*.0006*s.v+s.p));
   ctx.fillStyle='rgba(255,255,255,'+(.5*tw).toFixed(3)+')';
   ctx.fillRect(s.x,(s.y+window.scrollY*.04*s.v)%sh,s.s,s.s);}
  requestAnimationFrame(drawStars);
 }
 requestAnimationFrame(drawStars);
 window.addEventListener('resize',function(){onFrame(sizeStars);},{passive:true});

 /* pixel horizon in hero + CTA (landing only) */
 if(landing){
  document.querySelectorAll('.hero,.ctabox').forEach(function(el){
   var h=document.createElement('div');h.className='pixel-horizon';h.setAttribute('aria-hidden','true');
   el.insertBefore(h,el.firstChild);});
  var fb=document.querySelector('.footbot');
  if(fb){var egg=document.createElement('span');egg.className='arcade-blink mono';
   egg.textContent='INSERT COIN · PRESS START';fb.appendChild(egg);}
  var h1=document.querySelector('.hero h1 .silver');
  if(h1)h1.classList.add('glitch');
 }

 /* holographic sheen targets */
 document.querySelectorAll('.codewin,.ctabox,.circlebox').forEach(function(el){el.classList.add('holo');});
 function trackGlow(el){
  el.addEventListener('pointermove',function(e){
   var r=el.getBoundingClientRect();
   el.style.setProperty('--mx',((e.clientX-r.left)/r.width*100)+'%');
   el.style.setProperty('--my',((e.clientY-r.top)/r.height*100)+'%');
  },{passive:true});
 }
 document.querySelectorAll('.holo').forEach(trackGlow); /* touch drag = pointermove */

 /* scroll reveal, staggered within each section, touch + desktop */
 var revealSel='.sechead,.bento>.card,.tools>.tool,.row,.shots img,.ctabox,.faq details,main .grid>.card,main .grid2>.card,main .warn,main table,.circlebox';
 var targets=[].slice.call(document.querySelectorAll(revealSel));
 targets.forEach(function(el,i){
  el.classList.add('reveal');
  var sibs=el.parentNode?el.parentNode.children:[];
  var idx=[].indexOf.call(sibs,el);
  el.style.setProperty('--d',(Math.min(idx,6)*70)+'ms');
 });
 if('IntersectionObserver' in window){
  var io=new IntersectionObserver(function(entries){
   entries.forEach(function(en){
    if(en.isIntersecting){en.target.classList.add('in');io.unobserve(en.target);}
   });
  },{threshold:.12,rootMargin:'0px 0px -6% 0px'});
  targets.forEach(function(el){io.observe(el);});
 }else{targets.forEach(function(el){el.classList.add('in');});}
 /* scroll fallback: guarantees reveal on fast touch/desktop scroll
    even if an IO batch is skipped between frames */
 function checkReveals(){
  var vh=window.innerHeight;
  targets.forEach(function(el){
   if(el.classList.contains('in'))return;
   var r=el.getBoundingClientRect();
   if(r.top<vh*.94)el.classList.add('in');
  });
 }
 window.addEventListener('scroll',function(){onFrame(checkReveals);},{passive:true});
 window.addEventListener('resize',function(){onFrame(checkReveals);},{passive:true});
 checkReveals();

 /* animated counters, exact final values from data attributes */
 function fmt(v,el){
  var d=parseInt(el.getAttribute('data-decimals')||'0',10);
  var s=v.toFixed(d);
  if(el.getAttribute('data-comma'))s=Number(s).toLocaleString('en-US');
  return s+(el.getAttribute('data-suffix')||'');
 }
 document.querySelectorAll('[data-count]').forEach(function(el){
  var end=parseFloat(el.getAttribute('data-count')),done=false;
  function run(){
   if(done)return;done=true;var t0=null,dur=1300;
   function step(t){
    if(!t0)t0=t;var p=Math.min((t-t0)/dur,1),e=1-Math.pow(1-p,3);
    el.textContent=fmt(end*e,el);
    if(p<1)requestAnimationFrame(step);else el.textContent=fmt(end,el);
   }
   requestAnimationFrame(step);
  }
  if('IntersectionObserver' in window){
   var cio=new IntersectionObserver(function(en){
    if(en[0].isIntersecting){run();cio.disconnect();}
   },{threshold:.4});
   cio.observe(el);
  }else run();
 });

 /* multi-depth parallax: scroll (all devices) + mouse (fine pointer).
    Uses the independent `translate` property so ring rotation and
    reveal transforms are never overridden. */
 var layers=[];
 function addLayer(el,depth){if(el)layers.push({el:el,depth:depth});}
 document.querySelectorAll('.hero .orb').forEach(function(el,i){addLayer(el,.16+i*.1);});
 document.querySelectorAll('.hero .ring').forEach(function(el,i){addLayer(el,.07+i*.04);});
 addLayer(document.querySelector('.hero .codewin'),.045);
 addLayer(document.querySelector('.hero .gridbg'),.03);
 addLayer(document.querySelector('.circlebox .circ'),.06);
 var mx=0,my=0,tx=0,ty=0;
 function applyParallax(){
  var sy=window.scrollY;
  var max=document.documentElement.scrollHeight-window.innerHeight;
  bar.style.transform='scaleX('+(max>0?Math.min(sy/max,1):0)+')';
  tx+=(mx-tx)*.06;ty+=(my-ty)*.06;
  layers.forEach(function(l){
   var x=tx*l.depth*160,y=ty*l.depth*120+Math.min(sy,900)*l.depth*.35;
   l.el.style.translate=x.toFixed(1)+'px '+y.toFixed(1)+'px';
  });
  if(Math.abs(mx-tx)>.001||Math.abs(my-ty)>.001)onFrame(applyParallax);
 }
 window.addEventListener('scroll',function(){onFrame(applyParallax);},{passive:true});
 window.addEventListener('touchmove',function(){onFrame(applyParallax);},{passive:true});
 window.addEventListener('pointermove',function(e){
   mx=e.clientX/window.innerWidth-.5;my=e.clientY/window.innerHeight-.5;
   onFrame(applyParallax);
  },{passive:true}); /* mouse + touch drag, same depths */
 applyParallax();

 /* magnetic primary CTA: mouse hover + touch press/drag, same visual */
 {
  document.querySelectorAll('.magnetic').forEach(function(el){
   el.addEventListener('pointermove',function(e){
    var r=el.getBoundingClientRect();
    var dx=Math.max(-7,Math.min(7,(e.clientX-(r.left+r.width/2))*.22)),dy=Math.max(-5,Math.min(5,(e.clientY-(r.top+r.height/2))*.32));
    el.style.transform='translate('+dx.toFixed(1)+'px,'+dy.toFixed(1)+'px)';
   },{passive:true});
   el.addEventListener('pointerleave',function(){el.style.transform='';});
   el.addEventListener('pointerup',function(){el.style.transform='';});
   el.addEventListener('pointercancel',function(){el.style.transform='';});
  });
  /* subtle card tilt: mouse + touch drag */
  document.querySelectorAll('.bento>.card,.tools>.tool').forEach(function(el){
   el.classList.add('tilt');trackGlow(el);
   el.addEventListener('pointermove',function(e){
    var r=el.getBoundingClientRect();
    var rx=((e.clientY-r.top)/r.height-.5)*-3.2,ry=((e.clientX-r.left)/r.width-.5)*3.2;
    el.style.transform='perspective(900px) rotateX('+rx.toFixed(2)+'deg) rotateY('+ry.toFixed(2)+'deg) translateY(-2px)';
   },{passive:true});
   el.addEventListener('pointerleave',function(){el.style.transform='';});
   el.addEventListener('pointerup',function(){el.style.transform='';});
   el.addEventListener('pointercancel',function(){el.style.transform='';});
  });
 }

 /* holographic sheen scroll equivalent (touch scroll moves sheen
    the same way pointer does on PC) */
 window.addEventListener('scroll',function(){
  onFrame(function(){
   var p=(window.scrollY%900)/900;
   document.querySelectorAll('.holo').forEach(function(el){
    if(!el.matches(':hover')){
     el.style.setProperty('--mx',(18+p*64)+'%');
     el.style.setProperty('--my',(30+p*40)+'%');
    }
   });
  });
 },{passive:true});
 /* glitch: hover on PC, tap + scroll-into-view on mobile, same keyframes */
 var gl=document.querySelector('.glitch');
 if(gl){
  gl.addEventListener('pointerdown',function(){
   gl.classList.remove('glitching');void gl.offsetWidth;gl.classList.add('glitching');
  },{passive:true});
  if('IntersectionObserver' in window){
   var gio=new IntersectionObserver(function(en){
    if(en[0].isIntersecting){gl.classList.add('glitching');gio.disconnect();}
   },{threshold:.6});
   gio.observe(gl);
  }
 }

 /* FAQ height animation, keyboard stays native summary activation */
 document.querySelectorAll('.faq details').forEach(function(d){
  var summary=d.querySelector('summary');if(!summary)return;
  summary.addEventListener('click',function(e){
   e.preventDefault();
   var opening=!d.open;
   if(opening)d.open=true;
   var start=opening?summary.offsetHeight+'px':d.offsetHeight+'px';
   var end=opening?d.scrollHeight+'px':summary.offsetHeight+'px';
   var anim=d.animate([{height:start},{height:end}],{duration:320,easing:'cubic-bezier(.22,1,.36,1)'});
   anim.onfinish=function(){if(!opening)d.open=false;d.style.height='';};
  });
 });

 /* page fade on internal navigation; anchors keep smooth scroll */
 document.querySelectorAll('a[href$=".html"]').forEach(function(a){
  a.addEventListener('click',function(e){
   if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey||a.target)return;
   e.preventDefault();document.body.classList.add('page-leave');
   setTimeout(function(){window.location.href=a.href;},160);
  });
 });
 window.__nixMotion={landing:landing,layers:layers.length,reveals:targets.length};
})();

/* Lightweight perspective renderer: actual 3D mesh, no external runtime. */
(function(root){
 'use strict';
 let dispose=()=>{},manualPaused=false;
 function mount(){
  dispose();
  const canvas=document.querySelector('#strength-scene');if(!canvas)return;
  const ctx=canvas.getContext('2d');if(!ctx)return;
  const pause=document.querySelector('#scene-motion'),reduced=matchMedia('(prefers-reduced-motion: reduce)');
  let stopped=reduced.matches||manualPaused,visible=true,drag=null,yaw=-.45,pitch=.18,frame=0,last=0,phase=0,width=0,height=0;
  const faces=[];
  const ring=(x,r,n=40)=>Array.from({length:n},(_,i)=>[x,Math.cos(i/n*Math.PI*2)*r,Math.sin(i/n*Math.PI*2)*r]);
  function cylinder(profile,color,n=40){
   const rings=profile.map(([x,r])=>ring(x,r,n));
   for(let j=0;j<rings.length-1;j++)for(let i=0;i<n;i++)faces.push({p:[rings[j][i],rings[j][(i+1)%n],rings[j+1][(i+1)%n],rings[j+1][i]],color});
   faces.push({p:[...rings[0]].reverse(),color});faces.push({p:rings.at(-1),color});
  }
  cylinder([[-2.24,.13],[2.24,.13]],[170,182,188]);
  cylinder([[-.85,.17],[.85,.17]],[142,158,166]);
  for(let i=0;i<29;i++){const x=-.81+i*.058;cylinder([[x,.174],[x+.014,.174]],[67,82,90],20)}
  for(const side of [-1,1]){
   const profile=[[.92,.36],[1.01,.4],[1.08,.4]].map(([x,r])=>[side*x,r]).sort((a,b)=>a[0]-b[0]);cylinder(profile,[234,107,65]);
   for(let i=0;i<3;i++){
    const x=1.08+i*.32,r=i===1?1.01:.94;
    cylinder([[x,r-.09],[x+.055,r],[x+.245,r],[x+.3,r-.09]].map(([a,b])=>[a*side,b]).sort((a,b)=>a[0]-b[0]),[43+i*5,53+i*5,61+i*5],12);
   }
   cylinder([[2.04,.62],[2.07,.66],[2.1,.62]].map(([x,r])=>[x*side,r]).sort((a,b)=>a[0]-b[0]),[83,99,109]);
   cylinder([[2.101,.49],[2.115,.49]].map(([x,r])=>[x*side,r]).sort((a,b)=>a[0]-b[0]),[22,30,36]);
   cylinder([[2.12,.17],[2.16,.17]].map(([x,r])=>[x*side,r]).sort((a,b)=>a[0]-b[0]),[228,111,74]);
  }
  function transform(p){
   let [x,y,z]=p;let a=pitch,b=yaw+Math.sin(phase*.55)*.24,c=-.4+Math.sin(phase*.4)*.06;
   const y1=y*Math.cos(a)-z*Math.sin(a),z1=y*Math.sin(a)+z*Math.cos(a);
   const x1=x*Math.cos(b)+z1*Math.sin(b),z2=-x*Math.sin(b)+z1*Math.cos(b);
   return [x1*Math.cos(c)-y1*Math.sin(c),x1*Math.sin(c)+y1*Math.cos(c),z2];
  }
  function project(p){const scale=Math.min(width/5.9,height/3.8)*7/(7-p[2]);return [width/2+p[0]*scale,height*.49-p[1]*scale+Math.sin(phase)*5]}
  function draw(){
   ctx.clearRect(0,0,width,height);
   const shadow=ctx.createRadialGradient(width*.5,height*.83,0,width*.5,height*.83,width*.34);
   shadow.addColorStop(0,'rgba(0,0,0,.45)');shadow.addColorStop(1,'rgba(0,0,0,0)');ctx.save();ctx.translate(0,height*.65);ctx.scale(1,.22);ctx.fillStyle=shadow;ctx.fillRect(0,0,width,height*2);ctx.restore();
   const rendered=faces.map(f=>{const p=f.p.map(transform);return {...f,p,z:p.reduce((a,b)=>a+b[2],0)/p.length}}).sort((a,b)=>a.z-b.z);
   for(const f of rendered){
    const [a,b,c]=f.p,u=b.map((v,i)=>v-a[i]),v=c.map((v,i)=>v-a[i]);
    let n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]],len=Math.hypot(...n)||1;n=n.map(v=>v/len);
    // Two studio lights define the bevels and the brushed metal.
    const diffuse=Math.abs(n[0]*-.3+n[1]*.65+n[2]*.7),rim=Math.pow(Math.abs(n[0]*.7+n[1]*.3+n[2]*.64),12);
    const color=f.color.map(v=>Math.min(255,Math.round(v*(.45+diffuse*.8)+rim*65)));
    ctx.beginPath();f.p.map(project).forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();ctx.fillStyle=`rgb(${color.join(',')})`;ctx.fill();ctx.strokeStyle=ctx.fillStyle;ctx.lineWidth=.45;ctx.stroke();
   }
  }
  function tick(t){frame=0;if(!canvas.isConnected)return;if(!stopped&&visible&&!document.hidden&&!document.querySelector('#modal')?.open){if(t-last>32){phase+=Math.min((t-last)/1000,.05);last=t;draw()}}if(!stopped&&visible&&!document.hidden)frame=requestAnimationFrame(tick)}
  function start(){if(!frame&&!stopped&&visible&&!document.hidden){last=performance.now();frame=requestAnimationFrame(tick)}}
  function updatePause(){pause.textContent=stopped?'Play motion':'Pause motion';pause.setAttribute('aria-pressed',String(!stopped));if(stopped){cancelAnimationFrame(frame);frame=0}else start()}
  function resize(){const box=canvas.getBoundingClientRect();width=box.width;height=box.height;const dpr=Math.min(devicePixelRatio||1,2);canvas.width=width*dpr;canvas.height=height*dpr;ctx.setTransform(dpr,0,0,dpr,0,0);draw()}
  const ro=new ResizeObserver(resize);ro.observe(canvas);
  const io=new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;if(visible)start();else{cancelAnimationFrame(frame);frame=0}});io.observe(canvas);
  const onVisibility=()=>{if(document.hidden){cancelAnimationFrame(frame);frame=0}else start()};document.addEventListener('visibilitychange',onVisibility);
  const onReduced=()=>{stopped=reduced.matches||manualPaused;updatePause();draw()};reduced.addEventListener('change',onReduced);
  pause.onclick=()=>{manualPaused=stopped=!stopped;updatePause()};
  canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};
  canvas.onpointermove=e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.009;pitch=Math.max(-1,Math.min(1,pitch+(e.clientY-drag[1])*.007));drag=[e.clientX,e.clientY];draw()};
  canvas.onpointerup=canvas.onpointercancel=()=>drag=null;
  canvas.onkeydown=e=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();yaw+=e.key==='ArrowLeft'?-.15:e.key==='ArrowRight'?.15:0;pitch+=e.key==='ArrowUp'?-.15:e.key==='ArrowDown'?.15:0;draw()};
  updatePause();resize();start();
  dispose=()=>{cancelAnimationFrame(frame);ro.disconnect();io.disconnect();document.removeEventListener('visibilitychange',onVisibility);reduced.removeEventListener('change',onReduced)};
 }
 root.GymPactScene={mount};
})(window);

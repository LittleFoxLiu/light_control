/* Preview simulator. Native effects follow the APK's LightsView routines.
   Gradient is a spatial blend across the same seven zones as its palette upload.
   This is a requested/applied-settings visualization, not physical LED readback. */
(function(){
  const mod=(n,m)=>((n%m)+m)%m;
  const mix=(a,b,f)=>a.map((v,i)=>v+(b[i]-v)*Math.max(0,Math.min(1,f)));
  function spectrum(turn){
    const h=mod(turn,1)*6,section=Math.floor(h),f=h-section;
    return [[1,f,0],[1-f,1,0],[0,1,f],[0,1-f,1],[f,0,1],[1,0,1-f]][section].map(v=>Math.round(v*255));
  }
  // Non-music settings are simulated; music receives a live transmitted level.
  function frame(s,seconds,musicLevel=0,count=140){
    const a=s.color,b=s.second,period=0.4+(100-s.speed)*0.056;
    const phase=seconds/period,reverse=s.reverse?-1:1;
    const brightness=s.mode==='music'?1:s.brightness/100;
    return Array.from({length:count},(_,i)=>{
      let x=i/count,c=a;
      if(s.mode==='chunks')c=s.zones[Math.min(s.zones.length-1,Math.floor(x*s.zones.length))];
      else if(s.mode==='music'){
        let position=x;
        if(s.music_mode===1)position=Math.abs(x-.5)*2;
        if(s.music_mode===2)position=1-x;
        const level=Math.max(0,Math.min(1,musicLevel/100));
        c=position<level?spectrum(x*.85-seconds*.12+s.music_mode/6):[0,0,0];
      }else if(s.mode==='motion'){
        const p=mod((s.reverse?1-x:x)+phase*reverse,1),cell=Math.floor(p*14);
        switch(s.effect){
          case 0:c=a;break;
          case 1:c=p<.5?a:b;break;
          case 2:{let tick=Math.floor(phase*14)%105,filled=0;while(tick>=14-filled&&filled<13){tick-=14-filled;filled++;}let ix=Math.floor((s.reverse?1-x:x)*14);c=ix<filled||ix===13-tick?a:b;break;}
          case 3:c=cell<7?mix([0,0,0],a,cell/6):b;break;
          case 4:{const q=mod((s.reverse?1-x:x)*21+phase*reverse*21,21);c=q<14?mix([0,0,0],a,Math.max(0,1-Math.abs(q-6.5)/6.5)):b;break;}
          case 5:c=mod(Math.floor((s.reverse?1-x:x)*14+phase*reverse*14),3)===0?a:b;break;
          case 6:c=cell===0?a:b;break;
          case 7:{const blend=Math.min(6,Math.floor(x*7))/6;c=mix(a,b,s.reverse?1-blend:blend).map(Math.round);break;}
          case 8:c=mix(a,b,(1-Math.cos(phase*Math.PI*2))/2);break;
          case 9:c=[a,[0,0,0],b,[0,0,0]][mod(Math.floor(phase*4),4)];break;
        }
      }
      return c.map(v=>Math.max(0,Math.min(255,Math.floor(v*brightness))));
    });
  }
  function start(getState){
    const canvas=document.getElementById('bar-preview'),ctx=canvas.getContext('2d');
    const glow=document.getElementById('light-glow');
    const reduced=matchMedia('(prefers-reduced-motion: reduce)');
    let last=0;
    function draw(now){
      requestAnimationFrame(draw);
      if(now-last<30)return;last=now;
      const {settings,level=0}=getState();
      const seconds=now/1000*(reduced.matches?.2:1);
      // Use a gentle crossfade instead of flashing when reduced motion is requested.
      const shown=reduced.matches&&settings.mode==='motion'&&settings.effect===9?{...settings,effect:8}:settings;
      const pixels=frame(shown,seconds,level);
      document.querySelector('.music-visual').style.setProperty('--audio-level',String(level/100));
      const mean=[0,0,0];
      pixels.forEach((c,i)=>{ctx.fillStyle=`rgb(${c.join(',')})`;ctx.fillRect(i*canvas.width/pixels.length,0,Math.ceil(canvas.width/pixels.length),canvas.height);c.forEach((v,k)=>mean[k]+=v/pixels.length);});
      glow.style.background=`rgb(${mean.map(Math.round).join(',')})`;
      glow.style.opacity=String(Math.max(...mean)/255*.3);
    }
    requestAnimationFrame(draw);
  }
  window.LightPreview={frame,start};
})();

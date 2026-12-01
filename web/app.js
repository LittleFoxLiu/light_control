'use strict';
const MUSIC_BANDS=JSON.parse(document.getElementById('music-band-config').textContent);
const MUSIC_BAND_COUNT=MUSIC_BANDS.count;
document.documentElement.style.setProperty('--music-band-count',String(MUSIC_BAND_COUNT));
const $ = id => document.getElementById(id);
let settings = {power:false,color:[255,168,87],second:[100,95,255],brightness:80,mode:'color',effect:1,speed:50,reverse:false,music_mode:0,gain:5,output:null,eq_weights:[...MUSIC_BANDS.defaultWeights],zones:[[255,168,87],[255,93,108],[183,138,244],[100,137,255],[115,212,186]]};
let selected = 'color', zone = 0, connected = false, sending = false, revision = 0;
let applied = structuredClone(settings), viewApplied = false;
let liveMusic={settings:structuredClone(settings),running:false,level:0,receivedAt:0};
function recordMusic(data){
 liveMusic={settings:structuredClone(data.settings),running:data.music_running===true,level:Number(data.music_level)||0,bands:Array.isArray(data.music_bands)?data.music_bands:Array(MUSIC_BAND_COUNT).fill(0),outputBands:Array.isArray(data.music_output_bands)?data.music_output_bands:Array(MUSIC_BAND_COUNT).fill(0),raw:Number(data.music_raw_level)||0,weighted:Number(data.music_weighted_level)||0,receivedAt:performance.now()};
}
function musicPreviewState(preview=liveMusic.settings){
 const active=connected&&liveMusic.running&&liveMusic.settings.power&&liveMusic.settings.mode==='music'&&performance.now()-liveMusic.receivedAt<1200;
 return {settings:{...preview,mode:'music',music_mode:liveMusic.settings.music_mode},level:active?Math.max(0,Math.min(100,liveMusic.level)):0,active};
}
let currentHue = 28, dragging = false;
function isDirty(){return Object.keys(settings).some(k=>k!=='power'&&JSON.stringify(settings[k])!==JSON.stringify(applied[k]));}
const names = {'#ffad66':'Warm amber','#ff5d6c':'Rose','#b78af4':'Lavender','#6489ff':'Blue','#73d4ba':'Mint','#fff5de':'Warm white','#000000':'Off / black'};
const hex = rgb => '#' + rgb.map(x=>Math.round(x).toString(16).padStart(2,'0')).join('');
const unhex = value => value.match(/[a-f0-9]{2}/gi).map(x=>parseInt(x,16));
function hsv(h,s,v=1){const c=v*s,x=c*(1-Math.abs(h/60%2-1)),m=v-c;const a=h<60?[c,x,0]:h<120?[x,c,0]:h<180?[0,c,x]:h<240?[0,x,c]:h<300?[x,0,c]:[c,0,x];return a.map(y=>Math.round((y+m)*255));}
function rgbHsv(rgb){let [r,g,b]=rgb.map(v=>v/255),max=Math.max(r,g,b),min=Math.min(r,g,b),d=max-min,h=currentHue;if(d){h=max===r?60*((g-b)/d%6):max===g?60*((b-r)/d+2):60*((r-g)/d+4);}return [(h+360)%360,max?d/max:0,max];}
function activeColor(){return settings.mode==='chunks'?settings.zones[zone]:settings[selected];}
function status(message,error=false){$('status').textContent=message;$('status').classList.toggle('error',error);$('status-dot').style.background=error?'#b47862':connected?'#8aa67b':'#adb4a5';}
function connection(value){connected=value;$('connect').classList.toggle('connected',value);$('connection-label').textContent=value?'Connected':'Connect light';}
function render(){
 const shown=viewApplied?applied:settings;
 zone=Math.min(zone,settings.zones.length-1);
 $('apply').disabled=sending||!isDirty();$('apply').textContent=sending?'Changing?':'Change settings';$('revert').disabled=sending||!isDirty();
 $('view-draft').setAttribute('aria-pressed',String(!viewApplied));$('view-applied').setAttribute('aria-pressed',String(viewApplied));
 $('preview-caption').textContent=viewApplied?'APPLIED SETTINGS':'SETTINGS PREVIEW';

 document.documentElement.style.setProperty('--color',hex(settings.color));document.documentElement.style.setProperty('--second',hex(settings.second));
 document.documentElement.style.setProperty('--flow',`${Math.max(.5,6-settings.speed*.05)}s`);
 document.documentElement.style.setProperty('--zone-gradient','linear-gradient(90deg,'+settings.zones.map((c,i)=>`${hex(c)} ${i/settings.zones.length*100}%,${hex(c)} ${(i+1)/settings.zones.length*100}%`).join(',')+')');
 document.body.classList.toggle('motion-active',shown.mode==='motion');document.body.classList.toggle('music-active',shown.mode==='music');document.body.classList.toggle('chunks-active',settings.mode==='chunks');document.body.classList.toggle('reverse',settings.reverse);
 $('power').disabled=sending;$('power').setAttribute('aria-checked',String(applied.power));$('power-label').textContent=applied.power?'Turn off':'Turn on';
 document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.mode===settings.mode)));
 $('color-controls').hidden=settings.mode==='music';$('music-controls').hidden=settings.mode!=='music';$('motion-controls').hidden=settings.mode!=='motion';$('music-pattern').hidden=settings.mode!=='music';$('brightness-group').hidden=settings.mode==='music';$('zones-controls').hidden=settings.mode!=='chunks';$('second-slot').hidden=settings.mode!=='motion';
 $('primary-slot').hidden=settings.mode==='chunks';
 $('primary-slot').classList.toggle('selected',selected==='color');$('primary-slot').setAttribute('aria-pressed',String(selected==='color'));$('second-slot').classList.toggle('selected',selected==='second');$('second-slot').setAttribute('aria-pressed',String(selected==='second'));
 $('preview-mode').textContent=({color:'Solid color',motion:'Motion',chunks:`${shown.zones.length} color zones`,music:'Music sync'})[shown.mode];
 const chosen=activeColor(),value=hex(chosen);
 const shownColor=viewApplied?(shown.mode==='chunks'?shown.zones[Math.min(zone,shown.zones.length-1)]:shown.color):chosen;
 const shownHex=hex(shownColor);
 $('color-name').textContent=names[shownHex]||(shown.mode==='chunks'?`Chunk ${zone+1}`:'Custom color');$('color-hex').textContent=shownHex.toUpperCase();$('native-color').value=value;$('preview-swatch').style.background=shownHex;

 const [h,s]=rgbHsv(chosen);currentHue=h;const rad=h*Math.PI/180;$('wheel-thumb').style.left=`${50+Math.cos(rad)*s*48}%`;$('wheel-thumb').style.top=`${50+Math.sin(rad)*s*48}%`;$('wheel-thumb').style.background=value;$('wheel').setAttribute('aria-valuenow',String(Math.round(h)));$('wheel').setAttribute('aria-valuetext',value);
 for(const [id,number,suffix] of [['brightness',settings.brightness,'%'],['speed',settings.speed,'%'],['gain',settings.gain,'×']]){const el=$(id);el.value=number;el.style.setProperty('--fill',`${(number-Number(el.min))/(Number(el.max)-Number(el.min))*100}%`);$(id+'-value').textContent=number+suffix;}
 $('motion-speed').hidden=settings.effect===7;
 $('reverse-label').textContent=settings.effect===7?'Reverse colors':'Reverse direction';
 $('reverse').setAttribute('aria-label',settings.effect===7?'Reverse colors':'Reverse direction');
 $('effect').value=settings.effect;$('music-mode').value=settings.music_mode;$('reverse').setAttribute('aria-checked',String(settings.reverse));$('audio-output').value=settings.output||'';
 document.querySelectorAll('[data-color]').forEach(b=>b.classList.toggle('active',b.dataset.color.toLowerCase()===value));
 $('zone-label').textContent=`Chunk ${zone+1} of ${settings.zones.length}`;$('remove-zone').disabled=settings.zones.length<=2;$('add-zone').disabled=settings.zones.length>=7;
 $('zone-swatches').replaceChildren(...settings.zones.map((rgb,i)=>{const b=document.createElement('button');b.style.background=hex(rgb);b.classList.toggle('selected',i===zone);b.setAttribute('aria-label',`Edit chunk ${i+1}`);b.setAttribute('aria-pressed',String(i===zone));b.onclick=()=>{zone=i;render();};return b;}));
}
function change(patch){Object.assign(settings,patch);revision++;viewApplied=false;render();status(isDirty()?'Preview only ? click Change settings': 'No unapplied changes');}
async function request(url,method='GET',body){let response=await fetch(url,{method,headers:{'Content-Type':'application/json','X-Light-Control':'1'},...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(125000)});const data=await response.json();if(!response.ok){throw new Error(typeof data.detail==='string'?data.detail:'Please check the selected settings.');}return data;}
async function applySettings(){
 if(sending||!isDirty())return;
 sending=true;const submitted=structuredClone(settings),version=revision;delete submitted.power;render();status('Changing light settings?');
 try{
  const data=await request('/api/settings','PATCH',submitted);
  applied=structuredClone(data.settings);connection(data.connected);recordMusic(data);
  
  if(version===revision)settings=structuredClone(applied);
  status(isDirty()?'Settings changed ? newer edits are preview only':data.feedback);
 }catch(error){status(error.message+' ? changes not confirmed',true);}
 finally{sending=false;render();}
}
$('apply').onclick=applySettings;
$('revert').onclick=()=>{settings=structuredClone(applied);revision++;render();status('Preview reset to applied settings');};
$('view-draft').onclick=()=>{viewApplied=false;render();};$('view-applied').onclick=()=>{viewApplied=true;render();};
function setColor(rgb){if(settings.mode==='chunks'){const zones=settings.zones.map(x=>[...x]);zones[zone]=rgb;change({zones});}else{change({[selected]:rgb});}}
function drawWheel(){const canvas=$('wheel'),ctx=canvas.getContext('2d'),w=canvas.width,r=w/2-3,img=ctx.createImageData(w,w);for(let y=0;y<w;y++){for(let x=0;x<w;x++){const dx=x-w/2,dy=y-w/2,d=Math.hypot(dx,dy),i=(y*w+x)*4;if(d<=r){const rgb=hsv((Math.atan2(dy,dx)*180/Math.PI+360)%360,d/r);img.data[i]=rgb[0];img.data[i+1]=rgb[1];img.data[i+2]=rgb[2];img.data[i+3]=Math.min(255,Math.max(0,(r-d)*255));}}}ctx.putImageData(img,0,0);}
function pick(event){const rect=$('wheel').getBoundingClientRect(),x=(event.clientX-rect.left)/rect.width-.5,y=(event.clientY-rect.top)/rect.height-.5;const h=(Math.atan2(y,x)*180/Math.PI+360)%360;setColor(hsv(h,Math.min(1,Math.hypot(x,y)/.48)));}
$('wheel').addEventListener('pointerdown',e=>{dragging=true;$('wheel').setPointerCapture(e.pointerId);pick(e);});$('wheel').addEventListener('pointermove',e=>{if(dragging)pick(e);});$('wheel').addEventListener('pointerup',()=>{dragging=false;});$('wheel').addEventListener('pointercancel',()=>{dragging=false;});
$('wheel').addEventListener('keydown',e=>{const [h,s]=rgbHsv(activeColor());if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();setColor(hsv((h+(e.key==='ArrowRight'?5:e.key==='ArrowLeft'?-5:0)+360)%360,Math.max(0,Math.min(1,s+(e.key==='ArrowUp'?.05:e.key==='ArrowDown'?-.05:0)))));}});
$('primary-slot').onclick=()=>{selected='color';render();};$('second-slot').onclick=()=>{selected='second';render();};
$('native-color').addEventListener('input',e=>setColor(unhex(e.target.value)));
document.querySelectorAll('[data-color]').forEach(b=>{b.style.setProperty('--preset',b.dataset.color);b.onclick=()=>setColor(unhex(b.dataset.color));});
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{selected='color';change({mode:b.dataset.mode},true);if(b.dataset.mode==='music')loadOutputs();});
async function setPower(){
 if(sending)return;
 const enabled=!applied.power;
 sending=true;render();status(enabled?'Turning on with your last settings?':'Turning off?');
 try{
  const data=await request('/api/power','POST',{power:enabled});
  applied=structuredClone(data.settings);settings.power=applied.power;
  connection(data.connected);recordMusic(data);
  status(isDirty()?data.feedback+' Preview edits are not applied.':data.feedback);
 }catch(error){status(error.message,true);}
 finally{sending=false;render();}
}
$('power').onclick=setPower;
for(const key of ['brightness','speed','gain']){$(key).addEventListener('input',e=>change({[key]:Number(e.target.value)}));}
$('effect').onchange=e=>change({effect:Number(e.target.value)},true);$('music-mode').onchange=e=>change({music_mode:Number(e.target.value)},true);$('reverse').onclick=()=>change({reverse:!settings.reverse},true);$('audio-output').onchange=e=>change({output:e.target.value||null},true);
$('add-zone').onclick=()=>{if(settings.zones.length<7){zone=settings.zones.length;change({zones:[...settings.zones,[255,255,255]]});}};$('remove-zone').onclick=()=>{if(settings.zones.length>2){zone=Math.min(zone,settings.zones.length-2);change({zones:settings.zones.slice(0,-1)});}};
$('connect').onclick=async()=>{if(connected){status('Connected');return;}const button=$('connect');button.disabled=true;$('connection-label').textContent='Connecting…';status('Connecting to your light…');try{const data=await request('/api/connect','POST');connection(data.connected);recordMusic(data);status(data.feedback);}catch(error){connection(false);status(error.message,true);}finally{button.disabled=false;}};
async function loadOutputs(){try{const list=await request('/api/outputs');$('audio-output').replaceChildren(new Option('Default speakers',''),...list.map(x=>new Option(x.name,x.id)));$('audio-output').value=settings.output||'';}catch(error){status(error.message,true);}}
async function refreshState(initial=false){
 const data=await request('/api/state');const dirty=isDirty();
 applied=structuredClone(data.settings);connection(data.connected);recordMusic(data);
 
 if(!dirty){settings=structuredClone(applied);render();}else{settings.power=applied.power;render();}
 if(initial){status(data.feedback==='Ready'?'Edit the preview, then click Change settings.':data.feedback);if(settings.mode==='music')loadOutputs();}
}
async function poll(){
 if(!sending){try{await refreshState();}catch{connection(false);if(!isDirty())status('Local server unavailable.',true);}}
 const musicVisible=($('tuning-page')&&!$('tuning-page').hidden)||!$('eq-page').hidden||settings.mode==='music'||applied.mode==='music'||(!$('commands-page').hidden&&$('command-kind').value==='music');
 setTimeout(poll,document.hidden?1000:musicVisible?80:1200);
}
async function init(){
 drawWheel();render();
 LightPreview.start(()=>{
  const preview=viewApplied?applied:settings;
  if(preview.mode!=='music')return {settings:preview};
  const live=musicPreviewState(preview);
  $('preview-caption').textContent=live.active?'LIVE MUSIC':'MUSIC IDLE';
  return live;
 });
 try{await refreshState(true);}catch{status('Local server unavailable. Start the web launcher.',true);}
 poll();
}
init();

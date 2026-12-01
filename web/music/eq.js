/* Frequency weights affect the light signal only; speaker playback is unchanged. */
'use strict';
(()=>{
 const names=['Sub bass','Bass','Low mids','Mids','Presence','Highs'],ranges=['20-80 Hz','80-250 Hz','250-500 Hz','500 Hz-2 kHz','2-6 kHz','6-24 kHz'];
 const beat=[1.8,1.6,.8,.35,.45,.7],flat=[1,1,1,1,1,1],el=id=>document.getElementById(id),key=value=>JSON.stringify(value);
 let draft=[...beat],observed='',busy=false;
 const base=()=>applied.eq_weights||beat,baseConfig=()=>({weights:base()}),draftConfig=()=>({weights:draft}),dirty=()=>key(draftConfig())!==key(baseConfig());
 let presets=[],presetAttempted=false,presetBusy=false;
 function presetOptions(selected){
  if(selected===undefined)selected=presets.find(p=>key(p.weights)===key(draft))?.id||(key(draft)===key(beat)?'beat':key(draft)===key(flat)?'flat':'');
  el('eq-saved').replaceChildren(new Option('Current settings',''),new Option('Beat','beat'),new Option('Flat','flat'),...presets.map(p=>new Option(p.name,p.id)));
  el('eq-saved').value=selected;el('eq-delete').disabled=!presets.some(p=>p.id===selected)||presetBusy;
 }
 async function loadPresets(){try{const data=await request('/api/music/eq-presets');presets=data.presets;presetOptions();}catch(e){feedback('Saved EQ unavailable.',true);}}
 el('eq-new').onclick=()=>{el('eq-preset-error').textContent='';el('eq-name-row').showModal();};
 el('eq-preset-cancel').onclick=()=>el('eq-name-row').close();
 el('eq-saved').onchange=()=>{const id=el('eq-saved').value,selected=presets.find(p=>p.id===id);if(id==='beat')setDraft(beat,id);else if(id==='flat')setDraft(flat,id);else if(selected)setDraft(selected.weights,id);};
 el('eq-preset-form').onsubmit=async event=>{
  event.preventDefault();
  if(presetBusy)return;presetBusy=true;el('eq-save-new').disabled=true;
  try{const data=await request('/api/music/eq-presets','POST',{name:el('eq-name').value,weights:[...draft]});presets=data.presets;const saved=presets.at(-1);presetOptions(saved.id);el('eq-name-row').close();el('eq-name').value='';feedback('EQ saved.');}
  catch(e){el('eq-preset-error').textContent=e.message;}finally{presetBusy=false;el('eq-save-new').disabled=false;el('eq-delete').disabled=!presets.some(p=>p.id===el('eq-saved').value);}
 };
 el('eq-delete').onclick=async()=>{
  const id=el('eq-saved').value;if(!id||presetBusy)return;presetBusy=true;el('eq-delete').disabled=true;
  try{const data=await request('/api/music/eq-presets/remove','POST',{id});presets=data.presets;presetOptions();feedback('EQ removed.');}
  catch(e){feedback(e.message,true);}finally{presetBusy=false;el('eq-delete').disabled=!presets.some(p=>p.id===el('eq-saved').value);}
 };
 const controls=[],meters=[];
 function feedback(text,error=false){el('eq-status').textContent=text;el('eq-status').classList.toggle('error',error);}
 names.forEach((name,i)=>{
  const row=document.createElement('div');row.className='eq-band';
  const label=document.createElement('label');label.htmlFor=`eq-weight-${i}`;
  const title=document.createElement('span');title.textContent=name;
  const range=document.createElement('small');range.textContent=ranges[i];
  const output=document.createElement('output');output.id=`eq-weight-value-${i}`;output.htmlFor=`eq-weight-${i}`;
  label.append(title,range,output);
  const slider=document.createElement('input');slider.type='range';slider.min='0';slider.max='3';slider.step='.05';slider.id=`eq-weight-${i}`;slider.setAttribute('aria-label',`${name} weight`);
  slider.oninput=()=>{el('eq-saved').value='';el('eq-delete').disabled=true;draft[i]=Number(slider.value);feedback(dirty()?'Preview only.':'');render();};row.append(label,slider);el('eq-bands').append(row);controls.push({slider,output});
  const meter=document.createElement('div');meter.className='eq-meter';meter.title=`${name}: ${ranges[i]}`;
  const bars=document.createElement('div');bars.className='eq-meter-bars';const raw=document.createElement('span'),weighted=document.createElement('span');raw.className='eq-input-bar';weighted.className='eq-weighted-bar';bars.append(raw,weighted);
  const caption=document.createElement('span');caption.className='eq-meter-label';const bandName=document.createElement('strong'),frequency=document.createElement('small');bandName.textContent=['Sub','Bass','Low mid','Mid','Presence','High'][i];frequency.textContent=['20-80','80-250','250-500','500-2k','2-6k','6-24k'][i];caption.append(bandName,frequency);meter.append(bars,caption);el('eq-spectrum').append(meter);meters.push({raw,weighted});
 });
 function render(){
  controls.forEach(({slider,output},i)=>{slider.value=draft[i];slider.style.setProperty('--fill',`${draft[i]/3*100}%`);slider.disabled=busy;output.textContent=`${draft[i].toFixed(2)}x`;});
  el('eq-new').disabled=busy;
  el('eq-apply').disabled=busy||sending||!dirty();el('eq-revert').disabled=busy||!dirty();
 }
 function setDraft(values,selected=''){el('eq-saved').value=selected;el('eq-delete').disabled=!presets.some(p=>p.id===selected);draft=[...values];feedback(dirty()?'Preview only.':'');render();}
 el('eq-revert').onclick=()=>setDraft(base());
 el('eq-apply').onclick=async()=>{
  if(busy||sending||!dirty())return;
  const weights=[...draft],lightDraft=isDirty();busy=true;sending=true;window.render();render();feedback('Saving...');
  try{
   const data=await request('/api/settings','PATCH',{eq_weights:weights});
   applied=structuredClone(data.settings);connection(data.connected);recordMusic(data);
   if(lightDraft){settings.eq_weights=[...data.settings.eq_weights];}else settings=structuredClone(applied);
   observed=key(baseConfig());draft=[...base()];feedback('Saved.');
  }catch(e){feedback(e.message,true);}finally{busy=false;sending=false;window.render();render();}
 };
 const height=value=>value>0?Math.max(0,Math.min(1,(20*Math.log10(value)+60)/60)):0;
 const display=flat.map(()=>({raw:0,weighted:0}));
 function curve(values){
  const y=value=>(180-value*180).toFixed(2);
  let path=`M 0 ${y(values[0])} L 50 ${y(values[0])}`;
  for(let i=1;i<values.length;i++){const x=50+i*100,mid=x-50;path+=` C ${mid} ${y(values[i-1])}, ${mid} ${y(values[i])}, ${x} ${y(values[i])}`;}
  return path+` L 600 ${y(values.at(-1))}`;
 }
 let last=0;
 function draw(now){
  requestAnimationFrame(draw);if(now-last<80)return;last=now;
  const remote=key(baseConfig());if(remote!==observed&&!busy){const edited=observed!==''&&key(draftConfig())!==observed;observed=remote;if(!edited){draft=[...base()];}render();}
  if(el('eq-page').hidden)return;
  if(!presetAttempted){presetAttempted=true;loadPresets();}
  el('eq-apply').disabled=busy||sending||!dirty();
  const live=musicPreviewState(),bands=live.active?(liveMusic.bands||flat.map(()=>0)):flat.map(()=>0);
  meters.forEach(({raw,weighted},i)=>{
   const value=Number.isFinite(bands[i])?bands[i]:0,rawHeight=height(value),weightedHeight=height(value*draft[i]);
   raw.style.transform=`scaleY(${rawHeight})`;weighted.style.transform=`scaleY(${weightedHeight})`;
   const smoothing=live.active?.42:1;display[i].raw+=(rawHeight-display[i].raw)*smoothing;display[i].weighted+=(weightedHeight-display[i].weighted)*smoothing;
   raw.parentElement.parentElement.title=`${names[i]} (${ranges[i]}) / Input ${value>0?(20*Math.log10(value)).toFixed(1):'-inf'} dBFS / Weight ${draft[i].toFixed(2)}x`;
  });
  const weightedPath=curve(display.map(band=>band.weighted));
  el('eq-input-curve').setAttribute('d',curve(display.map(band=>band.raw)));
  el('eq-weighted-curve').setAttribute('d',weightedPath);
  el('eq-weighted-area').setAttribute('d',weightedPath+' L 600 180 L 0 180 Z');
  document.querySelector('.eq-analyzer').classList.toggle('eq-is-live',live.active);
  el('eq-live').textContent=live.active?'Live':'Idle';el('eq-live').title=live.active?'Live speaker-output analysis.':'Enable Music mode with the light connected to view live audio.';el('eq-output-value').textContent=`${live.level}%`;el('eq-output').style.width=`${live.level}%`;
 }
 render();requestAnimationFrame(draw);
})();

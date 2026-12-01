/* Frequency weights affect the light signal only; speaker playback is unchanged. */
'use strict';
(()=>{
 const names=MUSIC_BANDS.names,ranges=MUSIC_BANDS.ranges;
 const beat=[...MUSIC_BANDS.defaultWeights],flat=Array(MUSIC_BAND_COUNT).fill(1),el=id=>document.getElementById(id),key=value=>JSON.stringify(value);
 let draft=[...beat],observed='',busy=false;
 const base=()=>applied.eq_weights||beat,baseConfig=()=>({weights:base()}),draftConfig=()=>({weights:draft}),dirty=()=>key(draftConfig())!==key(baseConfig());
 let presets=[],presetAttempted=false,presetBusy=false;
 let selectedPreset='',pickerItems=[];
 const picker=el('eq-saved'),listbox=el('eq-preset-options');
 function closePicker(focus=false){listbox.hidden=true;picker.setAttribute('aria-expanded','false');if(focus)picker.focus();}
 function selectPreset(id){
  selectedPreset=id;
  const item=pickerItems.find(item=>item.id===id);
  picker.value=id;el('eq-preset-name').textContent=item?.name||'Current settings';
  listbox.querySelectorAll('[role=option]').forEach(option=>option.setAttribute('aria-selected',String(option.dataset.id===id)));
  el('eq-delete').disabled=busy||presetBusy||!presets.some(p=>p.id===id);
 }
 function presetOptions(selected){
  if(selected===undefined)selected=presets.find(p=>key(p.weights)===key(draft))?.id||(key(draft)===key(beat)?'beat':key(draft)===key(flat)?'flat':'');
  pickerItems=[{id:'',name:'Current settings'},{id:'beat',name:'Beat',weights:beat},{id:'flat',name:'Flat',weights:flat},...presets];
  listbox.replaceChildren(...pickerItems.map(item=>{
   const option=document.createElement('button');option.type='button';option.role='option';option.dataset.id=item.id;option.tabIndex=-1;
   option.textContent=item.name;option.onclick=()=>{if(item.weights)setDraft(item.weights,item.id);else selectPreset(item.id);closePicker(true);};
   return option;
  }));
  selectPreset(selected);
 }
 function openPicker(last=false){
  if(busy)return;listbox.hidden=false;picker.setAttribute('aria-expanded','true');
  const options=[...listbox.querySelectorAll('[role=option]')];
  (last?options.at(-1):options.find(option=>option.dataset.id===selectedPreset)||options[0])?.focus();
 }
 picker.onclick=()=>listbox.hidden?openPicker():closePicker();
 picker.onkeydown=event=>{if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)){event.preventDefault();openPicker(event.key==='End');if(event.key==='Home')listbox.firstElementChild?.focus();}else if(event.key==='Escape')closePicker();};
 listbox.onkeydown=event=>{
  const options=[...listbox.querySelectorAll('[role=option]')],index=options.indexOf(document.activeElement);
  if(event.key==='Escape'){event.preventDefault();event.stopPropagation();closePicker(true);}
  else if(event.key==='Tab')closePicker(true);
  else if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)){
   event.preventDefault();const next=event.key==='Home'?0:event.key==='End'?options.length-1:(index+(event.key==='ArrowDown'?1:-1)+options.length)%options.length;
   options[next]?.focus();
  }else if(event.key.length===1&&!event.ctrlKey&&!event.metaKey&&!event.altKey){
   const reordered=[...options.slice(index+1),...options.slice(0,index+1)];
   reordered.find(option=>option.textContent.toLocaleLowerCase().startsWith(event.key.toLocaleLowerCase()))?.focus();
  }
 };
 document.addEventListener('pointerdown',event=>{if(!event.target.closest('.eq-preset-picker'))closePicker();});
 picker.addEventListener('focusout',event=>{if(!event.relatedTarget?.closest('.eq-preset-picker'))closePicker();});
 listbox.addEventListener('focusout',event=>{if(!event.relatedTarget?.closest('.eq-preset-picker'))closePicker();});
 presetOptions();
 async function loadPresets(){try{const data=await request('/api/music/eq-presets');presets=data.presets;presetOptions();}catch(e){feedback('Saved EQ unavailable.',true);}}
 el('eq-new').onclick=()=>{closePicker();el('eq-preset-error').textContent='';el('eq-name-row').showModal();};
 el('eq-preset-cancel').onclick=()=>el('eq-name-row').close();

 el('eq-preset-form').onsubmit=async event=>{
  event.preventDefault();
  if(presetBusy)return;presetBusy=true;el('eq-save-new').disabled=true;
  try{const data=await request('/api/music/eq-presets','POST',{name:el('eq-name').value,weights:[...draft]});presets=data.presets;const saved=presets.at(-1);presetOptions(saved.id);el('eq-name-row').close();el('eq-name').value='';feedback('EQ saved.');}
  catch(e){el('eq-preset-error').textContent=e.message;}finally{presetBusy=false;el('eq-save-new').disabled=false;el('eq-delete').disabled=!presets.some(p=>p.id===selectedPreset);}
 };
 el('eq-delete').onclick=async()=>{
  const id=selectedPreset;if(!id||presetBusy)return;presetBusy=true;el('eq-delete').disabled=true;
  try{const data=await request('/api/music/eq-presets/remove','POST',{id});presets=data.presets;presetOptions();feedback('EQ removed.');}
  catch(e){feedback(e.message,true);}finally{presetBusy=false;el('eq-delete').disabled=!presets.some(p=>p.id===selectedPreset);}
 };
 const controls=[],points=[];
 function feedback(text,error=false){el('eq-status').textContent=text;el('eq-status').classList.toggle('error',error);}
 names.forEach((name,i)=>{
  const row=document.createElement('div');row.className='eq-band';
  const label=document.createElement('label');label.htmlFor=`eq-weight-${i}`;
  const title=document.createElement('span');title.textContent=name;
  const range=document.createElement('small');range.textContent=ranges[i];
  const output=document.createElement('output');output.id=`eq-weight-value-${i}`;output.htmlFor=`eq-weight-${i}`;
  label.append(title,range,output);
  const slider=document.createElement('input');slider.type='range';slider.min='0';slider.max='3';slider.step='.05';slider.id=`eq-weight-${i}`;slider.setAttribute('aria-label',`${name} weight`);
  slider.oninput=()=>{selectPreset('');draft[i]=Number(slider.value);feedback(dirty()?'Preview only.':'');render();};row.append(label,slider);el('eq-bands').append(row);controls.push({slider,output});
  const point=document.createElement('button');point.type='button';point.className='eq-graph-point';point.style.left=`${(i+.5)/MUSIC_BAND_COUNT*100}%`;point.dataset.value='0%';
  el('eq-graph-points').append(point);points.push(point);
  const tick=document.createElement('span'),bandName=document.createElement('strong'),frequency=document.createElement('small');
  bandName.textContent=MUSIC_BANDS.graphNames[i];frequency.textContent=MUSIC_BANDS.shortRanges[i];
  tick.append(bandName,frequency);el('eq-x-axis').append(tick);
 });
 function render(){
  controls.forEach(({slider,output},i)=>{slider.value=draft[i];slider.style.setProperty('--fill',`${draft[i]/3*100}%`);slider.disabled=busy;output.textContent=`${draft[i].toFixed(2)}x`;});
  picker.disabled=busy;el('eq-new').disabled=busy||presetBusy;el('eq-beat').disabled=busy;el('eq-beat').setAttribute('aria-pressed',String(key(draft)===key(beat)));
  el('eq-delete').disabled=busy||presetBusy||!presets.some(p=>p.id===selectedPreset);
  el('eq-apply').disabled=busy||sending||!dirty();el('eq-revert').disabled=busy||!dirty();
 }
 function setDraft(values,selected=''){selectPreset(selected);draft=[...values];feedback(dirty()?'Preview only.':'');render();}
 el('eq-beat').onclick=()=>setDraft(beat,'beat');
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
 const plotWidth=MUSIC_BAND_COUNT*100;
 el('eq-curves').setAttribute('viewBox',`0 0 ${plotWidth} 240`);
 // Categorical frequency bands; connect the measured values without
 // inventing additional FFT detail or smoothing away current output changes.
 function curve(values){
  const y=value=>(240-Math.max(0,Math.min(100,value))*2.4).toFixed(2);
  return `M 0 ${y(values[0])} `+values.map((value,i)=>`L ${50+i*100} ${y(value)}`).join(' ')+` L ${plotWidth} ${y(values.at(-1))}`;
 }
 function previewBands(){
  const weighted=flat.map((_,i)=>Math.max(0,Number(liveMusic.bands?.[i])||0)*draft[i]);
  const magnitude=Math.hypot(...weighted);
  if(magnitude<.0005)return flat.map(()=>0);
  const scale=Math.min((Number(liveMusic.settings.gain)||5)*100,100/magnitude);
  return weighted.map(value=>value*scale);
 }
 let last=0;
 function draw(now){
  requestAnimationFrame(draw);if(now-last<40)return;last=now;
  const remote=key(baseConfig());if(remote!==observed&&!busy){const edited=observed!==''&&key(draftConfig())!==observed;observed=remote;if(!edited){draft=[...base()];presetOptions();}render();}
  if(el('eq-page').hidden){closePicker();return;}
  if(!presetAttempted){presetAttempted=true;loadPresets();}
  el('eq-apply').disabled=busy||sending||!dirty();
  const live=musicPreviewState();
  const values=flat.map((_,i)=>live.active?Math.max(0,Math.min(100,Number(liveMusic.outputBands?.[i])||0)):0);
  const path=curve(values),preview=live.active&&dirty();
  el('eq-output-curve').setAttribute('d',path);
  el('eq-output-area').setAttribute('d',path+` L ${plotWidth} 240 L 0 240 Z`);
  el('eq-preview-curve').setAttribute('d',curve(preview?previewBands():values));
  el('eq-preview-curve').toggleAttribute('hidden',!preview);el('eq-preview-legend').hidden=!preview;
  el('eq-preview-legend').title='Estimated band magnitudes with pending EQ weights, before smoothing.';
  points.forEach((point,i)=>{
   const value=values[i];point.style.top=`${100-value}%`;point.dataset.value=`${value.toFixed(1)}%`;
   point.setAttribute('aria-label',`${names[i]}, ${ranges[i]}: ${value.toFixed(1)}% output magnitude`);
  });
  document.querySelector('.eq-analyzer').classList.toggle('eq-is-live',live.active);
  el('eq-graph-empty').hidden=live.active;
  el('eq-live').textContent=live.active?'Live':'Idle';
  el('eq-live').title='Band contributions after EQ, gain and smoothing, used for the last Bluetooth output. Not a reading from the LEDs.';
  el('eq-output-value').textContent=`${live.level}%`;el('eq-output').style.width=`${live.level}%`;
 }
 render();requestAnimationFrame(draw);
})();

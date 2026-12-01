/* Temporary editor. Persisted tuning is loaded by the background music engine. */
'use strict';
(()=>{
 const el=id=>document.getElementById(id),page=el('tuning-page'),form=el('tuning-form');
 const names=MUSIC_BANDS.names,ranges=MUSIC_BANDS.ranges;
 let saved=null,draft=null,defaults=null,busy=false;
 const dirty=()=>saved&&JSON.stringify(saved)!==JSON.stringify(draft);
 function feedback(text,error=false){el('tuning-status').textContent=text;el('tuning-status').classList.toggle('error',error);}
 names.forEach((name,i)=>{
  const row=document.createElement('tr'),heading=document.createElement('th');heading.scope='row';
  const title=document.createElement('span'),range=document.createElement('small');title.textContent=name;range.textContent=ranges[i];heading.append(title,range);row.append(heading);
  for(const [field,label,max,step] of [['deadbands','dead zone',25,.05],['time_constants_ms','smoothing time',2000,1]]){
   const cell=document.createElement('td'),input=document.createElement('input');input.type='number';input.className='tuning-number';input.id=`tuning-${field}-${i}`;input.min='0';input.max=String(max);input.step=String(step);input.required=true;input.disabled=true;input.setAttribute('aria-label',`${name} ${label}`);
   input.oninput=()=>{if(!draft)return;draft[field][i]=Number(input.value);feedback('Not applied.');buttons();};cell.append(input);row.append(cell);
  }
  el('tuning-band-rows').append(row);
 });
 function buttons(){
  el('tuning-apply').disabled=busy||!dirty();el('tuning-revert').disabled=busy||!dirty();
  el('tuning-defaults').disabled=busy||!saved;
 }
 function render(){
  if(!draft){form.querySelectorAll('input').forEach(input=>input.disabled=true);buttons();return;}
  for(const key of ['deadbands','time_constants_ms'])draft[key].forEach((value,i)=>{el(`tuning-${key}-${i}`).value=value;});
  el('tuning-rise').value=draft.rise_step;el('tuning-fall').value=draft.fall_step;
  el('tuning-rise-value').textContent=`+${draft.rise_step}`;el('tuning-fall-value').textContent=`-${draft.fall_step}`;
  el('tuning-fft').value=Math.log2(draft.fft_size);el('tuning-fft-value').textContent=String(draft.fft_size);
  el('tuning-fft-value').title=`${(draft.fft_size/48).toFixed(1)} ms window / ${(48000/draft.fft_size).toFixed(1)} Hz FFT bin spacing${draft.fft_size===512?'; sub-bass band unavailable':''}`;
  el('tuning-rounding').value=draft.quantization_margin;
  form.querySelectorAll('input').forEach(input=>input.disabled=busy);
  for(const input of form.querySelectorAll('input[type=range]'))input.style.setProperty('--fill',`${(Number(input.value)-Number(input.min))/(Number(input.max)-Number(input.min))*100}%`);
  buttons();
 }
 async function load(){
  if(busy)return;busy=true;buttons();
  try{const data=await request('/api/music/tuning');saved=data.settings;draft=structuredClone(saved);defaults=data.defaults;feedback('');}
  catch(error){feedback(error.message,true);}finally{busy=false;render();}
 }
 for(const [id,key] of [['rise','rise_step'],['fall','fall_step'],['fft','fft_size'],['rounding','quantization_margin']]){
  el('tuning-'+id).oninput=event=>{if(!draft)return;draft[key]=id==='fft'?2**Number(event.target.value):Number(event.target.value);feedback('Not applied.');render();};
 }
 el('tuning-defaults').onclick=()=>{draft=structuredClone(defaults);feedback(dirty()?'Not applied.':'');render();};
 el('tuning-revert').onclick=()=>{draft=structuredClone(saved);feedback('');render();};
 form.onsubmit=async event=>{
  event.preventDefault();if(busy||!dirty()||!form.reportValidity())return;
  busy=true;render();feedback('Saving...');
  try{const data=await request('/api/music/tuning','PATCH',draft);saved=data.settings;draft=structuredClone(saved);feedback('Saved.');}
  catch(error){feedback(error.message,true);}finally{busy=false;render();}
 };
 new MutationObserver(()=>{if(!page.hidden&&(!saved||!dirty()))load();}).observe(page,{attributes:true,attributeFilter:['hidden']});
 setInterval(()=>{if(!page.hidden)el('tuning-level').textContent=`${musicPreviewState().level}%`;},100);
 render();
})();

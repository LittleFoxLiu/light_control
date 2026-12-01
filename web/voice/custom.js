/* Local preset editing; only completed voice commands execute saved settings. */
'use strict';
(()=>{
 const el=id=>document.getElementById(id),tabs=[...document.querySelectorAll('[data-page]')];
 const form=el('custom-command-form'),input=el('command-keyword'),save=el('command-save'),message=el('command-status');
 let commands=[],builtins=[],removed=[],defaultKeys=[],loaded=false,busy=false,editing=null,zones=['#ffad66','#6489ff'];
 const effects=['Solid','Rotate','Fill','Trail','Wave','Chase','Dot','Gradient','Fade','Flash'];
 const rgb=hex=>{if(!/^#[0-9a-f]{6}$/i.test(hex))throw Error('Enter a six-digit hex color, such as #FF6600.');return [1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));};
 const hex=color=>'#'+color.map(v=>v.toString(16).padStart(2,'0')).join('');
 function feedback(text,error=false){message.textContent=text;message.classList.toggle('error',error);}
 function summary(s){
  if(s.mode==='motion')return `Motion / ${effects[s.effect??1]}`;
  if(s.mode==='chunks')return `Chunks${s.zones?' / '+s.zones.length:''}`;
  if(s.mode==='music')return `Music${s.music_mode!==undefined?' / '+(s.music_mode+1):''}`;
  if(s.color)return hex(s.color).toUpperCase();
  if(s.mode==='color')return 'Solid color';
  if(s.brightness!==undefined)return `Brightness ${s.brightness}%`;
  return s.power?'Turn on':'Turn off';
 }
 function applyData(data){commands=data.commands;builtins=data.builtins;removed=data.removed_defaults;defaultKeys=data.actions;loaded=true;}
 function commandRow(row){
  const item=document.createElement('div');item.className='command-row';
  const keyword=document.createElement('span');keyword.className='command-keyword';keyword.textContent=row.keyword;
  const action=document.createElement('span');action.className='command-action';action.textContent=summary(row.settings);action.title=JSON.stringify(row.settings);
  const controls=document.createElement('span');controls.className='command-row-actions';
  for(const [label,handler] of [['Edit',()=>edit(row)],['Remove',()=>remove(row.keyword)]]){
   const b=document.createElement('button');b.type='button';b.textContent=label;b.setAttribute('aria-label',`${label} ${row.keyword}`);b.disabled=busy;b.onclick=handler;controls.append(b);
  }
  item.append(keyword,action,controls);return item;
 }
 function render(){
  const list=el('command-list');list.replaceChildren();
  const rows=[...commands,...builtins].sort((a,b)=>a.keyword.localeCompare(b.keyword));
  el('command-count').textContent=String(rows.length);
  if(!rows.length){const p=document.createElement('p');p.className='command-empty';p.textContent=loaded?'No commands.':'Loading...';list.append(p);}
  rows.forEach(row=>list.append(commandRow(row)));
  el('command-restore').hidden=!removed.length;el('command-restore').disabled=busy;
  el('command-editor-heading').textContent=editing?'Edit command':'New command';
  save.disabled=busy||!loaded;input.disabled=busy;save.textContent=editing?'Save changes':'Save command';el('command-cancel').hidden=!editing;
  form.querySelectorAll('input,select,button').forEach(control=>{if(control!==save)control.disabled=busy;});
  el('command-chunk-remove').disabled=busy||zones.length<=2;el('command-chunk-add').disabled=busy||zones.length>=7;
 }
 function reset(){editing=null;input.value='';el('command-cancel').hidden=true;save.textContent='Save command';}
 async function load(){try{applyData(await request('/api/voice/commands'));feedback('');render();}catch(e){feedback(e.message,true);}}
 async function persist(rows,disabled=removed,clear=true){
  if(busy||!loaded)return;busy=true;render();feedback('Saving...');
  try{applyData(await request('/api/voice/commands','POST',{commands:rows,removed_defaults:disabled}));if(clear)reset();feedback('Saved.');}
  catch(e){feedback(e.message,true);}finally{busy=false;render();}
 }
 function remove(keyword){const disabled=defaultKeys.includes(keyword)?[...new Set([...removed,keyword])]:removed;persist(commands.filter(row=>row.keyword!==keyword),disabled,editing===keyword);}
 function chunkInputs(){
  el('command-chunk-colors').replaceChildren(...zones.map((color,index)=>{const picker=document.createElement('input');picker.type='color';picker.value=color;picker.setAttribute('aria-label',`Preset chunk ${index+1} color`);picker.oninput=()=>{zones[index]=picker.value;feedback('');};return picker;}));
  el('command-chunk-remove').disabled=zones.length<=2;el('command-chunk-add').disabled=zones.length>=7;
 }
 function visibility(){
  const kind=el('command-kind').value;
  el('command-power-field').hidden=['on','off','brightness'].includes(kind);
  el('command-colors').hidden=!['color','motion'].includes(kind);el('command-second-field').hidden=kind!=='motion';
  el('command-speed-field').hidden=el('command-effect').value==='7';
  el('command-motion').hidden=kind!=='motion';el('command-chunks').hidden=kind!=='chunks';el('command-music').hidden=kind!=='music';
  el('command-brightness-field').hidden=['on','off','music'].includes(kind);
  for(const [id,suffix] of [['brightness','%'],['speed','%'],['gain','']])el('command-'+id+'-value').textContent=el('command-'+id).value+suffix;
 }
 function preset(){
  const kind=el('command-kind').value;
  if(kind==='on'||kind==='off')return {power:kind==='on'};
  if(kind==='brightness')return {brightness:Number(el('command-brightness').value)};
  const result={mode:kind};if(el('command-power').checked)result.power=true;
  if(kind!=='music')result.brightness=Number(el('command-brightness').value);
  if(kind==='color'||kind==='motion')result.color=rgb(el('command-color-hex').value);
  if(kind==='motion')Object.assign(result,{second:rgb(el('command-second-hex').value),effect:Number(el('command-effect').value),speed:Number(el('command-speed').value),reverse:el('command-reverse').checked});
  if(kind==='chunks')result.zones=zones.map(rgb);
  if(kind==='music')Object.assign(result,{music_mode:Number(el('command-pattern').value),gain:Number(el('command-gain').value)});
  return result;
 }
 function fill(s){
  el('command-kind').value=s.mode||((Object.keys(s).length===1&&s.power!==undefined)?(s.power?'on':'off'):'brightness');
  el('command-power').checked=s.power===true;
  for(const [key,value] of Object.entries({brightness:s.brightness??80,speed:s.speed??50,effect:s.effect||1,pattern:s.music_mode??0,gain:s.gain??5}))el('command-'+key).value=value;
  el('command-reverse').checked=!!s.reverse;
  for(const [id,color] of [['color',s.color||[255,173,102]],['second',s.second||[100,137,255]]]){el('command-'+id).value=hex(color);el('command-'+id+'-hex').value=hex(color).toUpperCase();}
  zones=(s.zones||[[255,173,102],[100,137,255]]).map(hex);chunkInputs();visibility();
 }
 function edit(row){if(busy)return;editing=row.keyword;input.value=row.keyword;fill(row.settings);feedback('');render();input.focus();}
 form.onsubmit=e=>{
  e.preventDefault();const keyword=input.value.trim().toLowerCase().replace(/\s+/g,' ');
  if([...commands,...builtins].some(row=>row.keyword===keyword&&keyword!==editing)){feedback('Keyword already exists.',true);return;}
  try{const rows=commands.filter(row=>row.keyword!==editing);rows.push({keyword,settings:preset()});const disabled=editing&&editing!==keyword&&defaultKeys.includes(editing)?[...new Set([...removed,editing])]:removed;persist(rows,disabled);}catch(error){feedback(error.message,true);}
 };
 el('command-cancel').onclick=()=>{reset();feedback('');render();};
 el('command-restore').onclick=()=>persist(commands,[],false);
 el('command-use-settings').onclick=()=>{fill({...structuredClone(settings),power:true});feedback('Settings copied.');};
 el('command-chunk-add').onclick=()=>{if(zones.length<7){zones.push('#ffffff');chunkInputs();}};
 el('command-chunk-remove').onclick=()=>{if(zones.length>2){zones.pop();chunkInputs();}};
 for(const id of ['color','second']){
  el('command-'+id).oninput=e=>{el('command-'+id+'-hex').value=e.target.value.toUpperCase();feedback('');};
  el('command-'+id+'-hex').oninput=e=>{if(/^#[0-9a-f]{6}$/i.test(e.target.value))el('command-'+id).value=e.target.value;feedback('');};
 }
 form.addEventListener('input',()=>{feedback('');visibility();});form.addEventListener('change',visibility);
 function activate(tab){for(const button of tabs){const selected=button===tab;button.setAttribute('aria-selected',String(selected));button.tabIndex=selected?0:-1;el(button.dataset.page).hidden=!selected;}if(tab.dataset.page==='commands-page'&&!loaded)load();}
 tabs.forEach((tab,index)=>{tab.onclick=()=>activate(tab);tab.onkeydown=e=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();const next=tabs[e.key==='Home'?0:e.key==='End'?tabs.length-1:(index+(e.key==='ArrowRight'?1:tabs.length-1))%tabs.length];activate(next);next.focus();}};});
 const canvas=el('command-preview'),ctx=canvas.getContext('2d');let last=0;
 function preview(now){requestAnimationFrame(preview);if(el('commands-page').hidden||now-last<40)return;last=now;try{const s={power:true,color:[255,173,102],second:[100,137,255],brightness:80,mode:'color',effect:1,speed:50,reverse:false,music_mode:0,gain:5,zones:[[255,173,102],[100,137,255]],...preset()};const live=s.mode==='music'?musicPreviewState(s):{settings:s,level:0};const pixels=s.power===false?Array.from({length:120},()=>[0,0,0]):LightPreview.frame(live.settings,now/1000,live.level,120);pixels.forEach((color,i)=>{ctx.fillStyle=`rgb(${color.join(',')})`;ctx.fillRect(i*4,0,4,18);});}catch{ctx.clearRect(0,0,canvas.width,canvas.height);}}
 chunkInputs();visibility();activate(tabs[0]);render();requestAnimationFrame(preview);
})();

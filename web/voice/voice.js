'use strict';
(()=>{
 const button=document.getElementById('voice-toggle'),label=document.getElementById('voice-status'),testOnly=document.getElementById('voice-test-only');
 let state=null,busy=false,lastDecision='';
 const output=document.getElementById('voice-test-result');
 function showCommandResult(decision){
  output.hidden=false;
  output.textContent=decision.accepted?`Recognized: ${decision.command}.`:'Unknown command.';
 }
 function show(data){
  const decisionKey=JSON.stringify(data.decision||null);
  if(data.decision&&decisionKey!==lastDecision)showCommandResult(data.decision);
  lastDecision=decisionKey;
  state=data;button.textContent=data.listening?'Pause':'Resume';button.setAttribute('aria-label',data.listening?'Pause listening':'Resume listening');button.setAttribute('aria-pressed',String(data.listening));
  testOnly.checked=data.test_only;
  label.title=data.error||data.message||'';
  label.textContent=data.error?'Microphone unavailable.':!data.listening?'Paused.':!data.ready?'Starting...':data.busy?'Applying command...':data.message?.startsWith('Command failed')?'Command failed.':data.message?.startsWith('Applied:')?'Command applied.':data.decision?.reason==='unsupported'?'Unknown command.':data.decision?.accepted&&data.test_only?'Recognized (test only).':'Listening.';
  document.getElementById('voice-transcript').textContent=data.transcript||'—';
  document.getElementById('voice-phrases').textContent=data.phrases.join(' · ');
 }
 async function refresh(){
  if(!busy){try{show(await request('/api/voice'));}catch{label.textContent='Listener unavailable.';}}
  setTimeout(refresh,document.hidden?2000:250);
 }
 button.onclick=async()=>{if(!state||busy)return;busy=true;button.disabled=true;try{show(await request('/api/voice/listening','POST',{enabled:!state.listening}));}catch(e){label.textContent=e.message;}finally{busy=false;button.disabled=false;}};
 testOnly.onchange=async()=>{busy=true;try{show(await request('/api/voice/test-mode','POST',{enabled:testOnly.checked}));}catch(e){label.textContent=e.message;testOnly.checked=state?.test_only||false;}finally{busy=false;}};
 document.getElementById('voice-test-command').onclick=async()=>{
  try{
   const result=await request('/api/voice/test','POST',{text:document.getElementById('voice-test-input').value});
   showCommandResult(result);
  }catch(e){output.hidden=false;output.textContent='Test unavailable.';output.title=e.message;}
 };
 refresh();
})();

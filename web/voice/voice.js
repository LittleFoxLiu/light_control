'use strict';
(()=>{
 const button=document.getElementById('voice-toggle'),label=document.getElementById('voice-status');
 let stream,context,node,source,socket,active=false,generation=0;
 function stop(message='Microphone off. Audio is processed locally and is not saved.'){
  generation++;active=false;socket?.close();socket=null;node?.disconnect();source?.disconnect();
  stream?.getTracks().forEach(track=>track.stop());stream=null;
  if(context)context.close().catch(()=>{});context=null;
  button.textContent='Start microphone';button.setAttribute('aria-pressed','false');label.textContent=message;
 }
 button.onclick=async()=>{
  if(active){stop();return;}
  active=true;const attempt=++generation;button.textContent='Stop microphone';button.setAttribute('aria-pressed','true');
  label.textContent='Requesting microphone and loading model…';
  try{
   if(!navigator.mediaDevices?.getUserMedia||!window.AudioWorkletNode)throw new Error('Use a current browser on localhost with microphone support.');
   const capture=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true},video:false});
   if(attempt!==generation){capture.getTracks().forEach(t=>t.stop());return;}
   stream=capture;context=new AudioContext({sampleRate:16000});await context.resume();
   await context.audioWorklet.addModule('/static/voice/pcm-worklet.js');
   if(attempt!==generation)return;
   if(context.sampleRate!==16000)throw new Error('This browser cannot provide 16 kHz voice audio.');
   source=context.createMediaStreamSource(stream);node=new AudioWorkletNode(context,'voice-pcm');
   const ws=new WebSocket(`${location.protocol==='https:'?'wss:':'ws:'}//${location.host}/api/voice/stream`);socket=ws;
   ws.onmessage=event=>{
    if(attempt!==generation)return;
    const data=JSON.parse(event.data);
    if(data.type==='ready'){
     label.textContent='Listening. Say a supported phrase, then pause.';
     node.port.onmessage=e=>{if(ws.readyState===WebSocket.OPEN){if(ws.bufferedAmount>64000){stop('Voice connection fell behind. Start microphone to retry.');return;}ws.send(e.data);}};
     source.connect(node);node.connect(context.destination);
    }
    if(data.type==='partial'||data.type==='transcript')document.getElementById('voice-transcript').textContent=data.text||'—';
    if(data.type==='command'){
     label.textContent=data.matched?`Applied “${data.text}” · decode ${data.decode_ms} ms · controller ${data.dispatch_ms} ms`:'Unsupported phrase. No command sent.';
     if(data.state){
      const dirty=isDirty();applied=structuredClone(data.state.settings);if(!dirty)settings=structuredClone(applied);else settings.power=applied.power;
      connection(data.state.connected);musicRunning=data.state.music_running;musicLevel=data.state.music_level;lastMusicLevelAt=performance.now();render();
     }
    }
    if(data.type==='error')stop(data.message);
   };
   ws.onerror=()=>{if(attempt===generation)stop('Voice connection failed. Check voice setup and restart the server.');};
   ws.onclose=()=>{if(attempt===generation)stop('Voice session ended. Start microphone to retry.');};
  }catch(error){if(attempt===generation)stop(error.message);}
 };
 window.addEventListener('pagehide',()=>stop());
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&active)stop('Microphone stopped because this page is hidden.');});
 fetch('/api/voice').then(r=>r.json()).then(data=>{document.getElementById('voice-phrases').textContent=data.phrases.join(' · ');}).catch(()=>{document.getElementById('voice-phrases').textContent='Voice server unavailable.';});
})();

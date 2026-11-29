/* Microphone capture is downsampled by AudioContext to the decoder's 16 kHz. */
class VoicePCM extends AudioWorkletProcessor {
  constructor(){super();this.buffer=new Int16Array(800);this.offset=0;}
  process(inputs, outputs){
    const input=inputs[0]?.[0];
    if(input)for(const value of input){
      this.buffer[this.offset++]=Math.round(Math.max(-1,Math.min(1,value))*32767);
      if(this.offset===800){this.port.postMessage(this.buffer.buffer,[this.buffer.buffer]);this.buffer=new Int16Array(800);this.offset=0;}
    }
    return true;
  }
}
registerProcessor('voice-pcm',VoicePCM);

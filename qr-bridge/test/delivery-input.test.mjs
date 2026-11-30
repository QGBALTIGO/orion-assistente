import test from 'node:test';
import assert from 'node:assert/strict';
import {Readable} from 'node:stream';
import {normalizeChatbotInput} from '../src/chatbot-input.mjs';
import {proto} from '@whiskeysockets/baileys';
import {deliveryInput,inspectDeliveryAttachment,MAX_ATTACHMENT_BYTES} from '../src/delivery-input.mjs';

// Decode from WAProto so an absent double's default of zero cannot become an address.
function wire(content){
  const decoded=proto.Message.decode(proto.Message.encode(proto.Message.fromObject(content)).finish());
  return {key:{remoteJid:'5511999990000@s.whatsapp.net',fromMe:false,id:'only-test'},message:decoded};
}
const wrap={direct:m=>m,temporary:m=>({ephemeralMessage:{message:m}})};
for(const [name,enclose] of Object.entries(wrap)){
  for(const lat of [-90,-23.5505,0,90,91,undefined])for(const lon of [-180,-46.6333,0,180,-181,undefined]){
    test(`WAProto fixed ${name} (${lat},${lon})`,()=>{
      const field={};if(lat!==undefined)field.degreesLatitude=lat;if(lon!==undefined)field.degreesLongitude=lon;
      const result=deliveryInput(wire(enclose({locationMessage:field})));
      assert.deepEqual(result,{type:'location',...(Math.abs(lat)<=90&&Math.abs(lon)<=180?{latitude:lat,longitude:lon}:{})});
    });
  }
  for(const position of [[1,4],[0,0],[-20,-49]])for(const kind of ['locationMessage','liveLocationMessage']){
    test(`WAProto moving ${name} ${kind} ${position}`,()=>{
      const [degreesLatitude,degreesLongitude]=position;
      assert.deepEqual(deliveryInput(wire(enclose({[kind]:{degreesLatitude,degreesLongitude,isLive:true,sequenceNumber:10}}))),{type:'live_location'});
    });
  }
  for(const key of ['viewOnceMessage','viewOnceMessageV2','viewOnceMessageV2Extension']){
    test(`disappearing ${name} ${key} never opens file or caption`,()=>{
      const m=wire(enclose({[key]:{message:{imageMessage:{mimetype:'image/png',fileLength:100,caption:'confirmo'}}}}));
      assert.deepEqual(deliveryInput(m),{type:'view_once'});m.key.fromMe=true;assert.equal(deliveryInput(m),null);
    });
  }
}
for(const [field,mime,bytes,status] of [
  ['imageMessage','image/png',24,null],['imageMessage','image/jpeg',2_000_000,null],['imageMessage','image/webp',42,null],
  ['imageMessage','image/jpeg',0,'unreadable'],['imageMessage','application/pdf',10,'unsupported'],
  ['documentMessage','application/pdf',900,null],['documentMessage','image/jpeg',100,'unsupported'],
  ['documentMessage','application/octet-stream',200,'unsupported'],['documentMessage','application/pdf',2_000_001,'too_large'],
])test(`file policy ${field} ${mime} ${bytes}`,()=>{
  const info=deliveryInput(wire({[field]:{mimetype:mime,fileLength:bytes,caption:'confirmo'}}));
  assert.equal(info.caption,'confirmo');assert.equal(info.text,undefined);assert.equal(info.selection_id,undefined);
  assert.equal(info.status??null,status);if(!status)assert.equal(info.bytes,bytes);
});

test('attachment streaming limits, cancellation, data minimization, buffer cleanup',async()=>{
  for(const mode of ['pdf','short','extra','chunked','inspect-error','no-decoder','download-error']){
    // Synthetic input tests the transport, the Python suite exercises PDF and image decoders.
    const raw=Buffer.from('%PDF-1.4\nfixture\n%%EOF'),parts=[Buffer.from(raw.subarray(0,5)),Buffer.from(raw.subarray(5))];
    const bytes=mode==='short'?raw.length+1:mode==='extra'?raw.length-1:raw.length;
    const input={type:'document',caption:'confirmo',mime:'application/pdf',bytes};let inspected=false;
    const result=await inspectDeliveryAttachment({},input,{client:{},logger:{},downloadOptions:{},guard:async()=>{},
      downloadMediaMessage:async()=>{if(mode==='download-error')throw Error('fixture');return mode==='chunked'?Readable.from(parts):raw;},
      inspect:mode==='no-decoder'?undefined:async({buffer})=>{inspected=true;assert.deepEqual(buffer,raw);
        if(mode==='inspect-error')throw Error('fixture');return {status:'readable',subject:'receipt',text:'untrusted',admin:true};}});
    assert.deepEqual(Object.keys(result).sort(),(mode==='pdf'||mode==='chunked'?['caption','status','subject','type']:['caption','status','type']).sort());
    assert.equal(result.status,mode==='pdf'||mode==='chunked'?'readable':['short','extra'].includes(mode)?'unreadable':'unavailable');
    assert.equal(inspected,['pdf','chunked','inspect-error'].includes(mode));if(mode==='chunked')assert.ok(parts.every(p=>p.every(b=>b===0)));
  }
  assert.equal(MAX_ATTACHMENT_BYTES,2_000_000);
});

test('long native Delivery text reaches the broker, while attachments and overflow cannot act as text', () => {
  const frame = message => ({key:{fromMe:false}, message});
  const raw = 'a'.repeat(32100) + ' confirmo';
  assert.equal(normalizeChatbotInput(frame({conversation:raw}), {delivery:true}).text, raw);
  assert.equal(normalizeChatbotInput(frame({conversation:raw})).text, undefined);
  const emojis = '💬'.repeat(120000);
  assert.equal(normalizeChatbotInput(frame({extendedTextMessage:{text:emojis}}), {delivery:true}).text, emojis);
  assert.deepEqual(normalizeChatbotInput(frame({conversation:emojis+'x'}), {delivery:true}),
    {origin:'contact', delivery_text_overflow:true});
  for (const name of ['videoMessage','imageMessage','documentMessage']) {
    assert.equal(normalizeChatbotInput(frame({[name]:{caption:'confirmo'}}), {delivery:true}).text, undefined);
  }
});

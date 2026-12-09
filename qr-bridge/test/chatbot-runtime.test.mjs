import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {EventEmitter} from 'node:events';
import {randomUUID,createHash} from 'node:crypto';
import * as sdk from '@whiskeysockets/baileys';
import {createBaileysChannelSession} from '../src/channel-session.mjs';
import {normalizeChatbotInput,createOrderedIngress} from '../src/chatbot-input.mjs';
import {createIngressJournal} from '../src/ingress-journal.mjs';

process.env.ORION_RETRY_TEST_MODE='1';
const phone='5567999999901',self='5567999999902',other='5567999999903';
const defaults=JSON.parse(fs.readFileSync(new URL('../../tests/fixtures/subscription_devices_contract.json',import.meta.url),'utf8')).settings_defaults;
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const defer=()=>{let resolve;const promise=new Promise(done=>{resolve=done;});return {promise,resolve};};
async function until(predicate){for(let i=0;i<400;i++){if(predicate())return;await tick();}assert.fail('Expected Chatbot boundary was not reached');}

async function fixture(t,{native=false,presence=false}={}){
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'orion-chatbot-runtime-'));fs.chmodSync(root,0o700);
  const directory=path.join(root,randomUUID()),deviceDirectory=path.join(root,'device');fs.mkdirSync(directory,{mode:0o700});fs.mkdirSync(deviceDirectory,{mode:0o700});
  let state={id:randomUUID(),generation:randomUUID(),settings_revision:1,settings:structuredClone(defaults),chatbot:{revision:1},
    capabilities:{proxy:true,webhook:true,transcription_available:true,transcription_max_bytes:25_000_000,transcription_max_seconds:1800,transcription_max_text_chars:120000}},
    alive=true,clock=1_000_000,serial=0,client,config,session;
  const instances=[],timers=new Map(),events=[],sends=[],finished=[],authorizations=[],audioCalls=[],downloads=[],httpCalls=[],httpResults=[],permits=new Map(),presenceEvents=[];
  const behavior={event:async()=>[],finish:async()=>({effects:[]}),authorize:async()=>true,send:async()=>{},capacity:async()=>{},
    pending:async()=>({effects:[],reconcile:[]}),lookup:async()=>null,onWhatsApp:async pn=>[{exists:true,jid:pn+'@s.whatsapp.net'}],
    audio:async()=>({text:'Voz',truncated:false,effects:[]}),http:async()=>({json:{reply:'resposta secreta'}}),httpResult:async payload=>({recorded:true,operation_id:payload.operation_id,effects:[]}),
    asset:()=>assert.fail('This fixture has no granted media'),prepareImage:()=>assert.fail('This fixture has no granted carousel'),fetchImage:()=>assert.fail('No ungranted image fetch')};
  const context={channelId:randomUUID(),tenantId:randomUUID(),directory,deviceDirectory,secret:'synthetic-chatbot-runtime-key-'.repeat(3),
    deviceSnapshot:()=>state,isCurrent:()=>alive,assertCurrent:async()=>{if(!alive)throw Error('revoked');},
    allowedSender:()=>false,assistantEnabled:()=>false,audioEnabled:()=>false,notifySelf:false,
    onInbound:()=>assert.fail('Chatbot must not reach legacy intake'),onMessage:()=>assert.fail('Chatbot must not activate legacy AI'),
    onReceipt:()=>assert.fail('Chatbot must not use legacy receipts'),transcribe:()=>assert.fail('Chatbot must not use legacy ASR'),onConnected(){},onDisconnected(){},
    deviceEvent:async payload=>{events.push(payload);return {duplicate:false,effects:await behavior.event(payload)};},
    deviceEffectAuthorize:async payload=>{
      authorizations.push(payload);if(await behavior.authorize(payload)!==true)return {authorized:false,retry_after_ms:1000};
      const grant=permits.get(payload.operation_id);if(!grant)return {authorized:false};return {authorized:true,...payload,...grant};
    },
    deviceEffectFinish:async payload=>{const result=await behavior.finish(payload);finished.push(payload);return {operation_id:payload.operation_id,state:payload.state,...result};},
    deviceEffectsPending:async()=>behavior.pending(),
    deviceTranscribe:async payload=>{audioCalls.push(payload);return behavior.audio(payload);},
    deviceChatbotHttpResult:async payload=>{httpResults.push(structuredClone(payload));return behavior.httpResult(payload);},
    deviceChatbotAsset:payload=>behavior.asset(payload),deviceChatbotCarouselImage:payload=>behavior.prepareImage(payload)};
  const schedule=(fn,ms)=>{const id=++serial;timers.set(id,{fn,at:clock+ms,ms});return id;},cancel=id=>timers.delete(id);
  async function open(){
    client={ev:new EventEmitter(),user:{id:self+'@s.whatsapp.net',name:'Synthetic business'},end(){},
      ...(presence?{sendPresenceUpdate:async(type,jid)=>{presenceEvents.push({type,jid,at:clock});}}:{}),
      onWhatsApp:pn=>behavior.onWhatsApp(pn),signalRepository:{lidMapping:{getPNForLID:lid=>behavior.lookup(lid)}},
      sendMessage:()=>assert.fail('No direct or automatic send'),rejectCall:async()=>{},
      waUploadToServer:async()=>({mediaUrl:'https://mmg.whatsapp.net/synthetic',directPath:'/synthetic'}),
      relayMessage:async(jid,proto,options)=>{
        assert.deepEqual(await config.getMessage({id:options.messageId,remoteJid:jid,fromMe:true}),JSON.parse(JSON.stringify(proto,sdk.BufferJSON.replacer),sdk.BufferJSON.reviver));
        const item={jid,proto:sdk.proto.Message.decode(sdk.proto.Message.encode(proto).finish()),id:options.messageId};sends.push(item);await behavior.send(item);
      }};
    const mod={...sdk,fetchLatestWaWebVersion:async()=>({version:sdk.DEFAULT_CONNECTION_CONFIG.version,isLatest:false}),default:options=>{config=options;return client;},downloadMediaMessage:async()=>{const buffer=Buffer.from('OggS synthetic');downloads.push(buffer);return buffer;}};
    session=await createBaileysChannelSession(context,{loadBaileys:async()=>mod,now:()=>clock,presenceNow:()=>clock,schedule,cancel,
      deviceOptions:{...(native?{interactiveMode:'native'}:{}),runtimeOptions:{capacity:{acquire:options=>behavior.capacity(options)},chatbotOptions:{httpRequest:async options=>{httpCalls.push(options);return behavior.http(options);},fetchImage:options=>behavior.fetchImage(options)}}}});
    instances.push(session);const before=events.length;client.ev.emit('connection.update',{connection:'open'});await until(()=>events.slice(before).some(row=>row.kind==='status'));return session;
  }
  function effect(action,{target=phone,delay=0,due=clock,extra={}}={}){
    const operation_id=randomUUID();permits.set(operation_id,{type:'chatbot_action',chatbot_revision:state.chatbot.revision,rule_id:randomUUID(),rule_revision:1,
      payload:{phone:target,delay_seconds:delay,action},...extra});
    return {operation_id,type:'chatbot_action',action_type:action.type,chatbot_revision:state.chatbot.revision,delay_seconds:delay,due_at:new Date(due).toISOString()};
  }
  function deviceEffect(type,payload){const operation_id=randomUUID();permits.set(operation_id,{type,payload});return {operation_id,type};}
  function receive(id,body='Oi',key={}){client.ev.emit('messages.upsert',{type:'notify',messages:[{key:{id,fromMe:false,remoteJid:phone+'@s.whatsapp.net',...key},
    messageTimestamp:clock/1000,pushName:'Synthetic contact',message:typeof body==='string'?{conversation:body}:body}]});}
  function revise(){state={...state,chatbot:{revision:state.chatbot.revision+1}};session.deviceSettingsChanged();}
  function advance(ms){clock+=ms;for(const [id,task]of [...timers])if(task.at<=clock){timers.delete(id);void Promise.resolve().then(task.fn).catch(()=>{});}}
  async function poll(){const task=[...timers.values()].find(row=>row.ms===5000);assert.ok(task);await task.fn();}
  await open();t.after(()=>{instances.forEach(item=>item.close());fs.rmSync(root,{recursive:true,force:true});});
  return {root,context,events,sends,finished,authorizations,audioCalls,downloads,httpCalls,httpResults,permits,behavior,effect,deviceEffect,receive,open,revise,advance,poll,presence:presenceEvents,
    get state(){return state;},get client(){return client;},get session(){return session;},get now(){return clock;}};
}

test('ingress to a native list uses a current effect, exact encrypted proto and only the authorized contact',async t=>{
  const f=await fixture(t,{native:true}),action=f.effect({type:'list',title:'Menu',description:'Escolha',button_text:'Abrir',sections:[{title:'Opções',rows:[{id:'orion:one',title:'Uma',description:''}]}]});
  f.behavior.event=async row=>row.kind==='text'?[action]:[];f.receive('native-list');await until(()=>f.finished.length===1);
  assert.equal(f.sends.length,1);assert.equal(f.sends[0].jid,phone+'@s.whatsapp.net');assert.equal(f.sends[0].proto.listMessage.sections[0].rows[0].rowId,'orion:one');
  assert.equal(f.finished[0].state,'accepted');assert.ok(f.authorizations.length>=4);assert.ok(f.authorizations.slice(1).every(row=>row.recheck===true));
  const incoming=f.events.find(row=>row.message_id==='native-list');assert.equal(incoming.origin,'contact');assert.equal(incoming.chatbot_revision,1);assert.ok(Number.isSafeInteger(incoming.ingress_order));
});

test('a failed recipient lookup reports its boundary without leaking provider details',async t=>{
  const f=await fixture(t),reported=[],original=console.warn;
  console.warn=value=>{if(String(value).includes('orion-chatbot-preparation'))reported.push(JSON.parse(value));else original(value);};
  t.after(()=>{console.warn=original;});
  let lookups=0;
  f.behavior.onWhatsApp=async()=>{lookups++;throw Error('private provider detail '+phone);};
  const item=f.effect({type:'text',text:'Synthetic private content'});
  f.behavior.event=async row=>row.kind==='text'?[item]:[];
  f.receive('failed-lookup');await until(()=>lookups===1);f.advance(300);await until(()=>f.finished.length===1);
  assert.equal(lookups,2);
  assert.equal(f.finished[0].state,'not_sent');assert.equal(f.sends.length,0);
  assert.deepEqual(reported,[{component:'orion-chatbot-preparation',event:'failed_before_relay',stage:'recipient_lookup',
    failure_code:'MESSAGE_PREPARATION_FAILED',observed_gate:'preparation_error',
    channel_id:f.context.channelId,tenant_id:f.context.tenantId,action_type:'text'}]);
});

test('authorization revoked during preparation is reported without retrying or leaking content',async t=>{
  const f=await fixture(t),reported=[],original=console.warn;let allowed=true;
  console.warn=value=>{if(String(value).includes('orion-chatbot-preparation'))reported.push(JSON.parse(value));else original(value);};
  t.after(()=>{console.warn=original;});
  f.behavior.authorize=async()=>allowed;
  f.behavior.onWhatsApp=async pn=>{allowed=false;return [{exists:true,jid:pn+'@s.whatsapp.net'}];};
  const item=f.effect({type:'text',text:'Private synthetic reply'});
  f.behavior.event=async row=>row.kind==='text'?[item]:[];
  f.receive('authorization-change');await until(()=>f.finished.length===1);
  assert.equal(f.finished[0].state,'not_sent');assert.equal(f.finished[0].error_code,'CHATBOT_REVOKED');
  assert.equal(f.sends.length,0);
  assert.deepEqual(reported,[{component:'orion-chatbot-preparation',event:'failed_before_relay',stage:'recipient_lookup',
    failure_code:'CHATBOT_REVOKED',observed_gate:'authorization_changed',
    channel_id:f.context.channelId,tenant_id:f.context.tenantId,action_type:'text'}]);
  assert.equal(JSON.stringify(reported).includes('Private synthetic reply'),false);
});

test('repeated pre-relay failures degrade device reply readiness and a fresh success clears it',async t=>{
  const f=await fixture(t),first=f.effect({type:'text',text:'Synthetic one'}),second=f.effect({type:'text',text:'Synthetic two'}),
    third=f.effect({type:'text',text:'Synthetic three'});
  let lookups=0;
  f.behavior.onWhatsApp=async()=>{lookups++;throw Error('private provider error');};
  f.behavior.event=async row=>row.kind==='text'?[row.message_id==='one'?first:row.message_id==='two'?second:third]:[];
  f.receive('one');await until(()=>lookups===1);f.advance(300);await until(()=>f.finished.length===1);
  assert.equal(f.session.connectionHealth().state,'connected');
  f.receive('two');await until(()=>lookups===3);f.advance(300);await until(()=>f.finished.length===2);
  assert.equal(f.session.connectionHealth().state,'degraded');
  assert.equal(f.session.connectionHealth().reason,'outbound_preparation_failed');
  f.behavior.onWhatsApp=async pn=>[{exists:true,jid:pn+'@s.whatsapp.net'}];
  f.receive('three');await until(()=>f.finished.length===3);
  assert.equal(f.finished[2].state,'accepted');assert.equal(f.session.connectionHealth().state,'connected');
});

for(const type of ['list','url_button','text'])test(`current ${type} effect composes and paces before constructing/caching its exact provider protocol`,async t=>{
  const f=await fixture(t,{native:true,presence:true});
  const action=type==='list'?{type,title:'Menu',description:'Escolha',button_text:'Abrir',sections:[{rows:[{id:'one',title:'Uma'}]}]}:
    type==='url_button'?{type,text:'Sistema',button_text:'Acessar',url:'https://orionagenda.pro/'}:{type,text:'Olá'};
  const item=f.effect(action);f.behavior.event=async row=>row.kind==='text'?[item]:[];
  f.receive('paced-'+type);await until(()=>f.presence.length===1);await tick();
  assert.equal(f.presence[0].type,'composing');assert.equal(f.sends.length,0);
  f.advance(799);await tick();assert.equal(f.sends.length,0);f.advance(1);await until(()=>f.finished.length===1);
  assert.equal(f.sends.length,1);assert.equal(f.finished[0].state,'accepted');
  assert.deepEqual(f.presence.map(value=>value.type),['composing','paused']);
  assert.ok(f.presence.every(value=>value.jid===phone+'@s.whatsapp.net'));
});

test('audio records during actual asset preparation, credits that work and keeps recording off for malformed audio',{timeout:10000},async t=>{
  const f=await fixture(t,{presence:true}),bytes=Buffer.from('synthetic MPEG audio');
  const asset={id:randomUUID(),kind:'audio',mime:'audio/mpeg',size:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex'),
    width:null,height:null,thumbnail:null,duration_ms:2000,file_name:'audio.mp3'};
  const ready=defer(),complete=defer();f.behavior.asset=async()=>{await ready.promise;return Buffer.from(bytes);};
  f.behavior.finish=async()=>{complete.resolve();return {effects:[]};};
  const item=f.effect({type:'audio',asset});f.behavior.event=async row=>row.kind==='text'?[item]:[];
  f.receive('paced-audio');await until(()=>f.presence.length===1);assert.equal(f.presence[0].type,'recording');
  f.advance(2500);ready.resolve();await complete.promise;await tick();
  assert.equal(f.sends.length,1);assert.ok(f.sends[0].proto.audioMessage);assert.equal(f.finished[0].state,'accepted');
  assert.deepEqual(f.presence.map(value=>value.type),['recording','paused']);
  const malformed=f.effect({type:'audio',asset:{...asset,mime:'video/mp4'}});f.behavior.event=async row=>row.kind==='text'?[malformed]:[];
  f.receive('invalid-audio');await until(()=>f.finished.length===2);assert.equal(f.sends.length,1);assert.equal(f.presence.length,2);
});

test('opt-out/policy refusal during visible pacing prevents relay and never repeats the reserved effect',async t=>{
  const f=await fixture(t,{presence:true}),item=f.effect({type:'text',text:'Aguardando autorização'});let allow=true;
  f.behavior.authorize=async()=>allow;f.behavior.event=async row=>row.kind==='text'?[item]:[];
  f.receive('paced-revoked');await until(()=>f.presence.length===1);allow=false;
  f.advance(1000);await until(()=>f.finished.length===1);assert.equal(f.sends.length,0);assert.equal(f.finished[0].state,'not_sent');
  await f.poll();await tick();assert.equal(f.sends.length,0);
});

const recipientLid='100000000000002@lid';
function verifiedRecipient(f){
  const calls=[];f.context.verifiedLid=()=>true;
  f.client.user={id:self+':7@s.whatsapp.net',lid:'100000000000001:7@lid'};
  f.behavior.onWhatsApp=async pn=>{calls.push(['lookup',pn]);return [{exists:true,jid:pn+'@s.whatsapp.net',lid:recipientLid}];};
  f.client.getUSyncDevices=async(...args)=>{calls.push(['usync',...args]);return [];};return calls;
}
test('an explicit URL-button Chatbot action keeps its scoped grant, verified recipient and native protocol with fallback defaults',async t=>{
  const f=await fixture(t);verifiedRecipient(f);
  const action={type:'url_button',text:'Olá, acesse o sistema.',footer:'Orion',button_text:'Acessar meu sistema',url:'https://orionagenda.pro/'};
  const item=f.effect(action);f.behavior.event=async row=>row.message_id==='explicit-url-button'?[item]:[];
  f.receive('explicit-url-button');await until(()=>f.finished.length===1);
  assert.equal(f.finished[0].state,'accepted');assert.equal(f.sends.length,1);assert.equal(f.sends[0].jid,recipientLid);
  const value=f.sends[0].proto.interactiveMessage;
  assert.equal(value.body.text,action.text);assert.equal(value.nativeFlowMessage.buttons[0].name,'cta_url');
  assert.deepEqual(JSON.parse(value.nativeFlowMessage.buttons[0].buttonParamsJson),{display_text:action.button_text,url:action.url});
  assert.equal(f.sends[0].proto.extendedTextMessage,null);assert.equal(f.httpCalls.length,0);assert.ok(f.authorizations.length>=5);
});
for(const kind of ['send_text','chatbot_text','chatbot_list','native_list'])test(`digital ${kind} uses a fresh exact LID proof and the same encrypted recovery proto`,async t=>{
  const f=await fixture(t,{native:kind==='native_list'}),calls=verifiedRecipient(f);
  const item=kind==='send_text'?f.deviceEffect('send_text',{phone,text:'Texto confirmado'}):f.effect(kind==='chatbot_text'?
    {type:'text',text:'Resposta confirmada'}:{type:'list',title:'Menu',description:'Escolha',button_text:'Abrir',sections:[{rows:[{id:'ocb:first',title:'Primeira'}]}]});
  f.behavior.event=async row=>row.kind==='text'?[item]:[];f.receive('lid-'+kind);await until(()=>f.finished.length===1);
  assert.equal(f.finished[0].state,'accepted');assert.equal(f.sends.length,1);assert.equal(f.sends[0].jid,recipientLid);
  assert.deepEqual(calls.filter(row=>row[0]==='usync'),[['usync',[self+':7@s.whatsapp.net',recipientLid],false,true]]);
  assert.ok(calls.filter(row=>row[0]==='lookup').every(row=>row[1]===phone));
  if(kind==='chatbot_list')assert.equal(f.sends[0].proto.listMessage,null);
  if(kind==='native_list')assert.ok(f.sends[0].proto.listMessage);
});

for(const mode of ['missing_lid','normalized_pn','untrusted_devices','malformed_own_lid','revoked_after_usync'])test(`digital verified routing refuses ${mode} without falling back to PN`,async t=>{
  const f=await fixture(t);verifiedRecipient(f);
  if(mode==='missing_lid')f.behavior.onWhatsApp=async()=>[{exists:true,jid:phone+'@s.whatsapp.net'}];
  if(mode==='normalized_pn')f.behavior.onWhatsApp=async()=>[{exists:true,jid:other+'@s.whatsapp.net',lid:recipientLid}];
  if(mode==='untrusted_devices')f.client.getUSyncDevices=async()=>[{user:'199999999999999',device:2}];
  if(mode==='malformed_own_lid')f.client.user.lid='100000000000001@lid.invalid';
  if(mode==='revoked_after_usync')f.client.getUSyncDevices=async()=>{f.session.close();return [];};
  const item=f.effect({type:'text',text:'Não pode usar PN como fallback'});f.behavior.event=async row=>row.kind==='text'?[item]:[];
  f.receive('denied-'+mode);
  if(mode==='revoked_after_usync'){await until(()=>f.authorizations.length>=2);for(let i=0;i<10;i++)await tick();}
  else await until(()=>f.finished.length===1);
  assert.equal(f.sends.length,0);
  if(f.finished.length)assert.notEqual(f.finished[0].state,'accepted');
});

test('scoped native list uses verified LID while its carousel and another device keep text fallback',async t=>{
  const priorScopes=process.env.QR_NATIVE_LIST_SCOPES,priorGlobal=process.env.QR_NATIVE_INTERACTIVE_ENABLED;
  t.after(()=>{for(const [name,value] of [['QR_NATIVE_LIST_SCOPES',priorScopes],['QR_NATIVE_INTERACTIVE_ENABLED',priorGlobal]])
    if(value===undefined)delete process.env[name];else process.env[name]=value;});
  const f=await fixture(t);verifiedRecipient(f);
  process.env.QR_NATIVE_INTERACTIVE_ENABLED='0';process.env.QR_NATIVE_LIST_SCOPES=f.context.tenantId+':'+f.state.id;
  const list=()=>({type:'list',title:'Menu',description:'Escolha',button_text:'Abrir',sections:[{rows:[{id:'ocb:scoped',title:'Primeira'}]}]});
  const item=f.effect(list());f.behavior.event=async row=>row.message_id==='scoped-menu'?[item]:[];
  f.receive('scoped-menu');await until(()=>f.finished.length===1);
  assert.equal(f.finished[0].state,'accepted');assert.equal(f.sends[0].jid,recipientLid);assert.ok(f.sends[0].proto.listMessage);
  const carousel=f.effect({type:'carousel',body:'Informações',cards:Array.from({length:3},(_,i)=>({title:'Card '+i,body:'Detalhes',button_text:'Ver',selection_id:'ocb:card-'+i}))});
  f.behavior.event=async row=>row.message_id==='scoped-carousel'?[carousel]:[];f.receive('scoped-carousel');await until(()=>f.finished.length===2);
  assert.equal(f.finished[1].state,'accepted');assert.equal(f.sends[1].proto.interactiveMessage,null);assert.ok(f.sends[1].proto.extendedTextMessage);
  const other=await fixture(t);verifiedRecipient(other);const otherList=other.effect(list());
  other.behavior.event=async row=>row.kind==='text'?[otherList]:[];other.receive('other-device-menu');await until(()=>other.finished.length===1);
  assert.equal(other.finished[0].state,'accepted');assert.equal(other.sends[0].proto.listMessage,null);assert.ok(other.sends[0].proto.extendedTextMessage);
});
test('default list fallback survives a valid-auth reconnect and quotes resolve only the same contact menu',async t=>{
  const f=await fixture(t),action=f.effect({type:'list',title:'Menu',description:'Escolha',button_text:'Abrir',
    sections:[{rows:[{id:'ocb:first',title:'Primeira'},{id:'ocb:second',title:'Segunda'}]}]});
  f.behavior.event=async row=>row.message_id==='fallback-trigger'?[action]:[];
  f.receive('fallback-trigger');await until(()=>f.finished.length===1);
  assert.equal(f.sends[0].proto.listMessage,null);assert.match(f.sends[0].proto.extendedTextMessage.text,/citando esta mensagem/);
  const quoted=f.sends[0].id;f.session.close();await f.open();
  f.receive('fallback-answer',{extendedTextMessage:{text:'2',contextInfo:{stanzaId:quoted}}});
  await until(()=>f.events.some(row=>row.message_id==='fallback-answer'));
  const answer=f.events.find(row=>row.message_id==='fallback-answer');assert.equal(answer.selection_id,'ocb:second');assert.equal(answer.quoted_message_id,quoted);
  assert.equal(answer.phone,phone);assert.equal(f.sends.length,1,'A selection is passed to the broker, never an automatic local action');
  f.receive('unquoted-answer','2');await until(()=>f.events.some(row=>row.message_id==='unquoted-answer'));
  assert.equal(f.events.find(row=>row.message_id==='unquoted-answer').selection_id,undefined);
});

test('audio, its caption and followup, then location traverse the authorized native runtime in receipt order',{timeout:10_000},async t=>{
 const f=await fixture(t),done=defer(),bytes=Buffer.from('synthetic private audio bytes');
 const asset={id:randomUUID(),kind:'audio',mime:'audio/mpeg',size:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex'),
  width:null,height:null,thumbnail:null,duration_ms:1000,file_name:'audio.mp3'};
 const effects=[f.effect({type:'audio',asset,caption:''}),f.effect({type:'text',text:'Legenda do áudio'}),
  f.effect({type:'text',text:'Mensagem posterior'}),f.effect({type:'location',latitude:-22.9,longitude:-43.2})];
 const receipts=[];
 f.behavior.asset=async payload=>{assert.equal(payload.operation_id,effects[0].operation_id);assert.equal(payload.asset.id,asset.id);assert.equal(payload.variant,'original');return Buffer.from(bytes);};
 f.behavior.finish=async receipt=>{const index=effects.findIndex(effect=>effect.operation_id===receipt.operation_id);assert.equal(index,receipts.length);assert.equal(receipt.state,'accepted');receipts.push(receipt.operation_id);
  if(index===effects.length-1)done.resolve();return {effects:index<effects.length-1?[effects[index+1]]:[]};};
 f.behavior.event=async row=>row.kind==='text'?[effects[0]]:[];f.receive('template-sequence');await done.promise;
 assert.equal(f.sends.length,4);assert.equal(f.sends[0].proto.audioMessage.mimetype,'audio/mpeg');assert.equal(f.sends[0].proto.audioMessage.ptt,false);
 assert.equal(f.sends[1].proto.extendedTextMessage.text,'Legenda do áudio');assert.equal(f.sends[2].proto.extendedTextMessage.text,'Mensagem posterior');
 assert.equal(f.sends[3].proto.locationMessage.degreesLatitude,-22.9);assert.equal(f.sends[3].proto.locationMessage.degreesLongitude,-43.2);
 assert.ok(f.sends.every(send=>send.jid===phone+'@s.whatsapp.net'));assert.deepEqual(receipts,effects.map(effect=>effect.operation_id));
});

test('carousel image decoder envelope is unwrapped and every normalized asset remains scoped to the effect',{timeout:10_000},async t=>{
  const f=await fixture(t,{native:true}),completed=defer(),original=Buffer.from('synthetic normalized image'),thumbnail=Buffer.from('synthetic normalized thumbnail'),prepared=[],loaded=[],raw=[];
  const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
  const descriptors=Array.from({length:3},()=>({id:randomUUID(),kind:'image',mime:'image/jpeg',size:original.length,sha256:hash(original),width:512,height:512,
    thumbnail:{mime:'image/jpeg',size:thumbnail.length,sha256:hash(thumbnail)}}));
  const action=f.effect({type:'carousel',body:'Cards',cards:descriptors.map((_,i)=>({title:'Card '+i,body:i?'':'Primeiro',image_url:'https://images.example.com/'+i,
    button_text:'Selecionar',selection_id:'ocb:card-'+i}))});
  f.behavior.fetchImage=async()=>{const buffer=Buffer.from('untrusted image input');raw.push(buffer);return {buffer};};
  f.behavior.prepareImage=async payload=>{prepared.push(payload.card_index);assert.equal(payload.operation_id,action.operation_id);assert.equal(payload.chatbot_revision,1);
    assert.equal(payload.buffer.toString(),'untrusted image input');return {asset:descriptors[payload.card_index]};};
  f.behavior.asset=async payload=>{loaded.push(payload);assert.ok(descriptors.some(asset=>asset.id===payload.asset.id));assert.equal(payload.operation_id,action.operation_id);
    assert.equal(payload.device_id,f.state.id);return Buffer.from(payload.variant==='thumbnail'?thumbnail:original);};
  // The real SDK encrypts media through asynchronous files. Wait for its
  // explicit effect receipt, not a number of event-loop turns under CI load.
  f.behavior.finish=async receipt=>{completed.resolve(receipt);return {effects:[]};};
  f.behavior.event=async row=>row.kind==='text'?[action]:[];f.receive('carousel-envelope');const receipt=await completed.promise;
  assert.equal(receipt.operation_id,action.operation_id);assert.equal(receipt.state,'accepted');assert.deepEqual(prepared,[0,1,2]);assert.equal(loaded.length,6);assert.equal(f.sends.length,1);
  assert.equal(f.sends[0].proto.interactiveMessage.carouselMessage.cards.length,3);
  assert.ok(raw.every(buffer=>buffer.every(byte=>byte===0)));
});

test('manual carousel resend uses private frozen images without fetching or preparing remote replacements',{timeout:10_000},async t=>{
  const f=await fixture(t,{native:true}),done=defer(),original=Buffer.from('frozen private image'),thumbnail=Buffer.from('frozen private thumbnail'),loaded=[];
  const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
  const assets=Array.from({length:3},()=>({id:randomUUID(),kind:'image',mime:'image/jpeg',size:original.length,sha256:hash(original),width:512,height:512,
    thumbnail:{mime:'image/jpeg',size:thumbnail.length,sha256:hash(thumbnail)}}));
  const action=f.effect({type:'carousel',body:'Conteúdo preservado',cards:assets.map((asset,i)=>({title:'Card '+i,body:i?'':'Primeiro',
    button_text:'Selecionar',selection_id:'ocb:new-resend-token-'+i,asset}))});
  f.behavior.asset=async payload=>{loaded.push(payload);assert.equal(payload.operation_id,action.operation_id);
    assert.ok(assets.some(asset=>asset.id===payload.asset.id));return Buffer.from(payload.variant==='thumbnail'?thumbnail:original);};
  f.behavior.finish=async receipt=>{done.resolve(receipt);return {effects:[]};};
  f.behavior.event=async row=>row.kind==='text'?[action]:[];f.receive('frozen-carousel');
  assert.equal((await done.promise).state,'accepted');assert.equal(loaded.length,6);assert.equal(f.sends.length,1);
  const cards=f.sends[0].proto.interactiveMessage.carouselMessage.cards;
  assert.equal(cards.length,3);assert.deepEqual(cards.map(card=>JSON.parse(card.nativeFlowMessage.buttons[0].buttonParamsJson).id),assets.map((_,i)=>'ocb:new-resend-token-'+i));
});

test('definite recipient refusal retains a sanitized reason across lost acknowledgement and restart',async t=>{
  const f=await fixture(t),action=f.effect({type:'text',text:'Mensagem preservada'});let lose=true,finishes=0,lookups=0;
  f.behavior.onWhatsApp=async pn=>{lookups++;return [{exists:false,jid:pn+'@s.whatsapp.net'}];};
  f.behavior.finish=async receipt=>{finishes++;assert.equal(receipt.error_code,'RECIPIENT_NOT_REGISTERED');if(lose)throw Error('lost response');return {effects:[]};};
  f.behavior.event=async row=>row.kind==='text'?[action]:[];f.receive('definite-refusal');
  await until(()=>finishes===1&&f.session.deviceDiagnostics().pending===0);
  assert.equal(f.sends.length,0);assert.equal(f.finished.length,0);
  f.session.close();await f.open();lose=false;
  f.behavior.pending=async()=>({effects:[],reconcile:[{...action,device_id:f.state.id,generation:f.state.generation,settings_revision:1}]});
  await f.poll();assert.equal(f.finished.length,1);assert.equal(f.finished[0].state,'not_sent');assert.equal(f.finished[0].reconcile,true);
  assert.equal(lookups,1);assert.equal(f.sends.length,0);
});

test('provider text is not exposed and a code named preflight after relay is still uncertain',async t=>{
  const f=await fixture(t),before=f.effect({type:'text',text:'Preparar'});
  let lookups=0;
  f.behavior.onWhatsApp=async()=>{lookups++;throw Error('synthetic-secret-provider-token');};
  f.behavior.event=async row=>row.kind==='text'?[before]:[];f.receive('preparation-error');await until(()=>lookups===1);
  f.advance(300);await until(()=>f.finished.length===1);assert.equal(lookups,2);
  assert.equal(f.finished[0].state,'not_sent');assert.equal(f.finished[0].error_code,'MESSAGE_PREPARATION_FAILED');
  const after=f.effect({type:'text',text:'Tentativa ambígua'});
  f.behavior.onWhatsApp=async pn=>[{exists:true,jid:pn+'@s.whatsapp.net'}];
  f.behavior.send=async()=>{throw Object.assign(Error('synthetic-secret-provider-token'),{code:'recipient_identity_unverified'});};
  f.behavior.event=async row=>row.kind==='text'?[after]:[];f.receive('relay-error');await until(()=>f.finished.length===2);
  assert.equal(f.finished[1].state,'uncertain');assert.equal(f.finished[1].error_code,'MESSAGE_OUTCOME_UNCERTAIN');
  assert.equal(JSON.stringify(f.finished).includes('synthetic-secret-provider-token'),false);assert.equal(f.sends.length,1);
});

test('device text cannot classify a provider-supplied preflight code after relay as not sent',async t=>{
  const f=await fixture(t),action=f.deviceEffect('send_text',{phone,text:'Tentativa do dispositivo'});
  f.behavior.send=async()=>{throw Object.assign(Error('recipient_identity_unverified'),{code:'recipient_identity_unverified'});};
  f.behavior.event=async row=>row.kind==='text'?[action]:[];f.receive('device-relay-error');await until(()=>f.finished.length===1);
  assert.equal(f.finished[0].state,'uncertain');assert.equal(f.finished[0].error_code,'MESSAGE_OUTCOME_UNCERTAIN');assert.equal(f.sends.length,1);
  f.session.close();await f.open();f.receive('same-device-effect');await until(()=>f.session.deviceDiagnostics().pending===0);
  assert.equal(f.sends.length,1);
});

test('human owner !commands are admitted but generated echoes are excluded before acknowledgement and after restart',async t=>{
  const f=await fixture(t),action=f.effect({type:'text',text:'!automated content'});
  f.behavior.event=async row=>row.origin==='owner_command'?[action]:[];
  f.behavior.send=async row=>{f.receive(row.id,'!automated content',{fromMe:true});};
  f.receive('human-command','!menu',{fromMe:true});await until(()=>f.finished.length===1);
  assert.equal(f.events.filter(row=>row.origin==='owner_command').length,1);
  const botId=f.sends[0].id;f.session.close();await f.open();f.receive(botId,'!automated content',{fromMe:true});f.receive('human-chat','normal message',{fromMe:true});await tick();await tick();
  assert.equal(f.events.filter(row=>row.origin==='owner_command').length,1);assert.equal(f.sends.length,1);
});

test('provider selections preserve selected ID and quoted menu reference while malformed selections never fall back to visible text',()=>{
  const key={id:'selection',fromMe:false},cases=[
    {listResponseMessage:{title:'Visible',singleSelectReply:{selectedRowId:'orion:one'},contextInfo:{stanzaId:'MENU1'}}},
    {buttonsResponseMessage:{selectedButtonId:'orion:one',selectedDisplayText:'Visible',contextInfo:{stanzaId:'MENU1'}}},
    {templateButtonReplyMessage:{selectedId:'orion:one',selectedDisplayText:'Visible',contextInfo:{stanzaId:'MENU1'}}},
    {interactiveResponseMessage:{nativeFlowResponseMessage:{name:'quick_reply',paramsJson:'{"id":"orion:one"}'},contextInfo:{stanzaId:'MENU1'}}}];
  for(const message of cases)assert.deepEqual(normalizeChatbotInput({key,message}),{origin:'contact',selection_id:'orion:one',quoted_message_id:'MENU1'});
  assert.equal(normalizeChatbotInput({key,message:{listResponseMessage:{singleSelectReply:{selectedRowId:'orion:one'}}}}),null);
  assert.equal(normalizeChatbotInput({key,message:{interactiveResponseMessage:{nativeFlowResponseMessage:{name:'quick_reply',paramsJson:'{"id":"../bad"}'},contextInfo:{stanzaId:'MENU1'}}}}),null);
  assert.deepEqual(normalizeChatbotInput({key,message:{conversation:'orion:one'}}),{origin:'contact',text:'orion:one'});
});

test('arrival order precedes delayed PN resolution and following controls admit before source ASR',async t=>{
  const f=await fixture(t),lookup=defer(),audio=defer();f.state.settings.transcription.enabled=true;
  const transcribe=f.deviceEffect('transcribe',{phone,message_id:'audio-first',max_seconds:120,max_bytes:25_000_000});
  f.behavior.lookup=()=>lookup.promise;f.behavior.audio=()=>audio.promise;f.behavior.event=async row=>row.kind==='audio'?[transcribe]:[];
  f.receive('audio-first',{audioMessage:{fileLength:100,seconds:12,mimetype:'audio/ogg'}},{remoteJid:'9999999999999999@lid'});
  f.receive('text-second','Depois');f.receive('different-contact','Outro contato',{remoteJid:other+'@s.whatsapp.net'});
  await tick();assert.equal(f.events.some(row=>row.message_id==='text-second'),false);
  lookup.resolve(phone+'@s.whatsapp.net');await until(()=>f.audioCalls.length===1&&f.events.some(row=>row.message_id==='different-contact'));
  assert.equal(f.events.some(row=>row.message_id==='text-second'),true,'Following controls are admitted before ASR, preserving their original order');
  const first=f.events.find(row=>row.message_id==='audio-first');audio.resolve({text:'Reconhecido',truncated:false,effects:[]});
  await until(()=>f.events.some(row=>row.message_id==='text-second'));
  assert.ok(first.ingress_order<f.events.find(row=>row.message_id==='text-second').ingress_order);assert.equal(f.audioCalls.length,1);
});

test('configured delay is based on due_at; revision during the delay prevents even the initial claim',async t=>{
  const f=await fixture(t),action=f.effect({type:'text',text:'Ainda aguardando'},{delay:15,due:f.now+15000});
  f.behavior.event=async row=>row.kind==='text'?[action]:[];f.receive('delayed');await until(()=>f.session.deviceDiagnostics().inflight===1);
  f.revise();f.advance(15000);await until(()=>f.session.deviceDiagnostics().inflight===0);
  assert.equal(f.authorizations.length,0);assert.equal(f.sends.length,0);
});

test('new rule revision aborts only Chatbot; a running Devices transcription still returns its authorized transcript',async t=>{
  const f=await fixture(t),gate=defer();f.state.settings.transcription.enabled=true;
  const audio=f.deviceEffect('transcribe',{phone,message_id:'separate-audio',max_seconds:120,max_bytes:25_000_000}),part=f.deviceEffect('send_text',{phone,text:'Transcrição preservada'});
  f.behavior.event=async row=>row.kind==='audio'?[audio]:[];f.behavior.audio=()=>gate.promise;
  f.receive('separate-audio',{audioMessage:{fileLength:100,seconds:15,mimetype:'audio/ogg'}});await until(()=>f.audioCalls.length===1);
  f.revise();assert.equal(f.audioCalls[0].signal.aborted,false);gate.resolve({text:'Transcrição preservada',truncated:false,effects:[part]});
  await until(()=>f.sends.length===1);assert.equal(f.sends[0].proto.extendedTextMessage.text,'Transcrição preservada');
});

test('capacity and recipient lookup are followed by a fresh rule/hour check before any relay',async t=>{
  const f=await fixture(t),gate=defer(),action=f.effect({type:'text',text:'Não enviar após mudar'});
  let waiting=false;f.behavior.capacity=()=>{waiting=true;return gate.promise;};f.behavior.event=async row=>row.kind==='text'?[action]:[];f.receive('capacity');await until(()=>waiting);
  f.revise();gate.resolve();await until(()=>f.session.deviceDiagnostics().pending===0);assert.equal(f.authorizations.length,0);assert.equal(f.finished.length,0);assert.equal(f.sends.length,0);
  f.behavior.capacity=async()=>{};const next=f.effect({type:'text',text:'Fora de horário'});let open=true;
  f.behavior.event=async row=>row.kind==='text'?[next]:[];f.behavior.authorize=async()=>open;
  f.behavior.onWhatsApp=async pn=>{open=false;return [{exists:true,jid:pn+'@s.whatsapp.net'}];};f.receive('hours');await until(()=>f.finished.length===1);
  assert.equal(f.finished[0].state,'not_sent');assert.equal(f.sends.length,0);
});

test('ambiguous native relay is reserved once and never retried after session restart',async t=>{
  const f=await fixture(t),action=f.effect({type:'text',text:'Uma tentativa'});
  f.behavior.event=async row=>row.kind==='text'?[action]:[];f.behavior.send=async()=>{throw Error('timeout after relay');};f.receive('uncertain');await until(()=>f.finished.length===1);
  assert.equal(f.finished[0].state,'uncertain');const before=f.authorizations.length;
  f.session.close();await f.open();f.receive('uncertain-replayed');await until(()=>f.session.deviceDiagnostics().pending===0);
  assert.equal(f.sends.length,1);assert.equal(f.authorizations.length,before);
});

test('HTTP response is encrypted before persistence and recovery repeats no external request even after rule revision changes',async t=>{
  const f=await fixture(t),action=f.effect({type:'http',url:'https://hooks.example.com/',method:'POST',data:{senderMessage:'synthetic'}});
  f.behavior.event=async row=>row.kind==='text'?[action]:[];let lose=true;
  f.behavior.httpResult=async payload=>{if(lose)throw Error('lost API response');return {recorded:true,operation_id:payload.operation_id,effects:[]};};
  f.receive('http-first');await until(()=>f.httpResults.length===1&&f.session.deviceDiagnostics().pending===0);
  assert.equal(f.httpCalls.length,1);assert.equal(f.sends.length,0);
  const ledgerDir=path.join(f.root,'device','effects','send-ledger');
  for(const file of fs.readdirSync(ledgerDir))assert.ok(!fs.readFileSync(path.join(ledgerDir,file)).includes(Buffer.from('resposta secreta')));
  f.session.close();f.revise();await f.open();lose=false;
  f.behavior.pending=async()=>({effects:[],reconcile:[{...action,device_id:f.state.id,generation:f.state.generation,settings_revision:1}]});
  await f.poll();assert.equal(f.httpCalls.length,1);assert.equal(f.httpResults.length,2);assert.equal(f.httpResults[1].reconcile,true);
  assert.equal(f.httpResults[1].chatbot_revision,1);assert.equal(f.sends.length,0);
});

test('successors wait from predecessor acceptance, and already-due recovered actions do not add the configured delay again',async t=>{
  const f=await fixture(t),first=f.effect({type:'text',text:'Primeira'}),second=f.effect({type:'text',text:'Segunda'},{delay:1,due:f.now+1000});
  f.behavior.event=async row=>row.kind==='text'?[first]:[];
  f.behavior.finish=async row=>({effects:row.operation_id===first.operation_id?[second]:[]});
  f.receive('sequence');await until(()=>f.sends.length===1);assert.equal(f.authorizations.some(row=>row.operation_id===second.operation_id),false);
  await tick();f.advance(1000);await until(()=>f.sends.length===2);assert.deepEqual(f.sends.map(row=>row.proto.extendedTextMessage.text),['Primeira','Segunda']);
  const due=f.effect({type:'text',text:'Já aguardou'},{delay:15,due:f.now-1000});f.behavior.pending=async()=>({effects:[due]});
  await f.poll();assert.equal(f.sends.length,3);
});

test('malformed scope or rule grants are refused before native transport',async t=>{
  const f=await fixture(t),forged=f.effect({type:'text',text:'Do not send'},{extra:{generation:randomUUID()}});
  f.behavior.event=async row=>row.kind==='text'?[forged]:[];f.receive('forged-scope');await until(()=>f.finished.length===1);
  assert.equal(f.finished[0].state,'not_sent');assert.equal(f.sends.length,0);
});

test('bounded ordered ingress drops overflow without calling identity resolution and closes pending work',async()=>{
  const first=defer(),resolved=[],processed=[];
  const ingress=createOrderedIngress({limit:2,resolveIdentity:async input=>{resolved.push(input);if(input===1)await first.promise;return 'same';},run:async input=>processed.push(input)});
  assert.equal(ingress.enqueue(1),true);assert.equal(ingress.enqueue(2),true);assert.equal(ingress.enqueue(3),false);
  await tick();assert.deepEqual(resolved,[1]);ingress.close();first.resolve();await until(()=>ingress.pending()===0);
  assert.deepEqual(processed,[]);assert.deepEqual(resolved,[1]);
});

test('ordered ingress settles failed and timed-out identities without stopping later contacts',async()=>{
  const timers=[],settled=[],processed=[];
  const ingress=createOrderedIngress({schedule:fn=>{timers.push(fn);return fn;},cancel:()=>{},
    resolveIdentity:async value=>{if(value==='timeout')return new Promise(()=>{});if(value==='failed')throw Error('synthetic identity error');return value;},
    run:async value=>processed.push(value),onSettled:value=>settled.push(value)});
  ingress.enqueue('timeout');ingress.enqueue('failed');ingress.enqueue('healthy');await tick();timers[0]();
  await until(()=>ingress.pending()===0);assert.deepEqual(processed,['healthy']);assert.deepEqual(settled,['timeout','failed','healthy']);
  ingress.close();
});
test('Delivery journals and forwards long native and overflow events without interpreting captions', async t => {
  const f=await fixture(t);
  f.context.deviceSnapshot().capabilities.delivery_inbound_media=1;
  const text='texto de teste '.repeat(3200);
  f.receive('long-synthetic',text);
  await until(()=>f.events.some(e=>e.message_id==='long-synthetic'));
  const first=f.events.find(e=>e.message_id==='long-synthetic');
  assert.equal(first.text.length,text.length);
  assert.ok(first.ingress_order>0);
  f.receive('overflow-synthetic','a'.repeat(120001));
  await until(()=>f.events.some(e=>e.message_id==='overflow-synthetic'));
  const over=f.events.find(e=>e.message_id==='overflow-synthetic');
  assert.equal(over.delivery_text_overflow,true);
  assert.equal(over.text,undefined);
  f.receive('media-with-long-caption',{imageMessage:{mimetype:'image/jpeg',caption:text}});
  await until(()=>f.events.some(e=>e.message_id==='media-with-long-caption'));
  const photo=f.events.find(e=>e.message_id==='media-with-long-caption');
  assert.equal(photo.delivery_media.type,'image');
  assert.equal(photo.text,undefined);
});

async function seedRetainedAudio(f,{key={},reason='business_started',text=false,second=false}={}){
  f.session.close();
  const journal=createIngressJournal({directory:path.join(f.context.deviceDirectory,'incoming',path.basename(f.context.directory)),
    secret:f.context.secret,now:()=>f.now,serialize:value=>JSON.stringify(value,sdk.BufferJSON.replacer),
    deserialize:value=>JSON.parse(value,sdk.BufferJSON.reviver)});
  const scope={tenant_id:f.context.tenantId,channel_id:f.context.channelId,device_id:f.state.id,
    generation:f.state.generation,settings_revision:f.state.settings_revision};
  const id='retained-contact-isolation';
  journal.append({id:'message:'+id,scope,at:f.now,order:1,message:{key:{id,fromMe:false,remoteJid:phone+'@s.whatsapp.net',...key},
    messageTimestamp:f.now/1000,message:text?{conversation:'PARAR'}:{audioMessage:{fileLength:100,seconds:10,mimetype:'audio/ogg'}}}});
  journal.block('message:'+id,reason);
  if(second){
    const id2=id+'-second';
    journal.append({id:'message:'+id2,scope,at:f.now,order:2,message:{key:{id:id2,fromMe:false,remoteJid:phone+'@s.whatsapp.net'},
      messageTimestamp:f.now/1000,message:{audioMessage:{fileLength:100,seconds:10,mimetype:'audio/ogg'}}}});
    journal.block('message:'+id2,reason);
  }
  await f.open();
  assert.equal(f.session.deviceDiagnostics().ingress.blocked,second?2:1);
}

test('retained audio isolates only newly admitted chatbot replies to a different verified contact',async t=>{
  const f=await fixture(t);await seedRetainedAudio(f,{second:true});
  const own=f.effect({type:'text',text:'Blocked source'}),next=f.effect({type:'text',text:'New contact reply'},{target:other});
  const stale=f.effect({type:'text',text:'Old polled effect'},{target:other});
  f.behavior.pending=async()=>({effects:[stale],reconcile:[]});
  f.behavior.event=async row=>row.kind!=='text'?[]:row.phone===phone?[own]:[next];
  f.receive('same-retained-peer');await until(()=>f.events.some(e=>e.message_id==='same-retained-peer'));await tick();await tick();
  f.receive('new-independent-peer','Oi',{remoteJid:other+'@s.whatsapp.net'});
  await until(()=>f.finished.some(e=>e.operation_id===next.operation_id));
  await f.poll();
  assert.equal(f.sends.length,1);assert.equal(f.sends[0].jid,other+'@s.whatsapp.net');
  assert.equal(f.finished.find(e=>e.operation_id===next.operation_id).state,'accepted');
  assert.equal(f.authorizations.some(e=>[own.operation_id,stale.operation_id].includes(e.operation_id)),false);
  assert.equal(f.session.deviceDiagnostics().ingress.blocked,2);
  assert.equal(f.audioCalls.length,0);
  f.session.close();await f.open();await f.poll();assert.equal(f.sends.length,1);
});

test('retained audio reply continues its confirmed sequence across configured delays without replaying history',async t=>{
  const f=await fixture(t);await seedRetainedAudio(f,{second:true});
  const first=f.effect({type:'text',text:'Processing'},{target:other});
  const second=f.effect({type:'text',text:'Confirmed'},{target:other,delay:20,due:f.now+20000});
  const third=f.effect({type:'url_button',text:'Support',button_text:'Open',url:'https://orionagenda.pro/'},{target:other,delay:20,due:f.now+40000});
  const stale=f.effect({type:'text',text:'Historical'},{target:other});
  f.behavior.event=async row=>row.kind==='text'?[first]:[];
  f.behavior.pending=async()=>({effects:[stale],reconcile:[]});
  f.behavior.finish=async row=>({effects:row.operation_id===first.operation_id?[second]:row.operation_id===second.operation_id?[third]:[]});
  f.receive('new-sequence','Oi',{remoteJid:other+'@s.whatsapp.net'});
  await until(()=>f.sends.length===1);for(let i=0;i<12;i++)await tick();
  f.advance(20000);await until(()=>f.sends.length===2);for(let i=0;i<12;i++)await tick();
  f.advance(20000);await until(()=>f.finished.some(row=>row.operation_id===third.operation_id));
  assert.equal(f.sends.length,3);assert.ok(f.sends.every(row=>row.jid===other+'@s.whatsapp.net'));
  assert.ok(f.finished.every(row=>row.state==='accepted'));
  await f.poll();assert.equal(f.authorizations.some(row=>row.operation_id===stale.operation_id),false);
  assert.equal(f.session.deviceDiagnostics().ingress.blocked,2);assert.equal(f.audioCalls.length,0);
  f.session.close();await f.open();await f.poll();assert.equal(f.sends.length,3);
});

test('retained audio reply completes the subscription POST and its credential reply exactly once',async t=>{
  const f=await fixture(t);await seedRetainedAudio(f,{second:true});
  const first=f.effect({type:'text',text:'Processing'},{target:other});
  const confirmation=f.effect({type:'text',text:'Confirmed'},{target:other,delay:5,due:f.now+5000});
  const http=f.effect({type:'http',url:'https://hooks.example.com/',method:'POST',data:{senderPhone:other}},
    {target:other,delay:10,due:f.now+15000});
  const credentials=f.effect({type:'text',text:'Synthetic access data'},{target:other,due:f.now+15000});
  const support=f.effect({type:'url_button',text:'Support',button_text:'Open',url:'https://orionagenda.pro/'},
    {target:other,delay:15,due:f.now+30000});
  f.behavior.event=async row=>row.kind==='text'?[first]:[];
  f.behavior.finish=async row=>({effects:row.operation_id===first.operation_id?[confirmation]:
    row.operation_id===confirmation.operation_id?[http]:row.operation_id===credentials.operation_id?[support]:[]});
  f.behavior.httpResult=async payload=>({recorded:true,operation_id:payload.operation_id,effects:[credentials]});
  f.receive('new-subscription','Acabei de assinar',{remoteJid:other+'@s.whatsapp.net'});
  await until(()=>f.sends.length===1);for(let i=0;i<12;i++)await tick();
  f.advance(5000);await until(()=>f.sends.length===2);for(let i=0;i<12;i++)await tick();
  f.advance(10000);await until(()=>f.sends.length===3);for(let i=0;i<12;i++)await tick();
  f.advance(15000);await until(()=>f.finished.some(row=>row.operation_id===support.operation_id));
  assert.equal(f.sends.length,4);assert.ok(f.sends.every(row=>row.jid===other+'@s.whatsapp.net'));
  assert.equal(f.httpCalls.length,1);assert.equal(f.httpCalls[0].method,'POST');assert.equal(f.httpResults.length,1);
  assert.ok(f.finished.every(row=>row.state==='accepted'));assert.equal(f.session.deviceDiagnostics().ingress.blocked,2);
  await f.poll();f.session.close();await f.open();await f.poll();assert.equal(f.httpCalls.length,1);assert.equal(f.sends.length,4);
});

for(const failure of ['wrong_recipient','lost_receipt','uncertain_post'])test('retained audio HTTP step fails closed for '+failure,async t=>{
  const f=await fixture(t);await seedRetainedAudio(f);
  const http=f.effect({type:'http',url:'https://hooks.example.com/',method:'POST',data:{}},{target:failure==='wrong_recipient'?phone:other});
  f.behavior.event=async row=>row.kind==='text'?[http]:[];
  f.behavior.httpResult=async()=>{throw Error('lost broker confirmation');};
  if(failure==='uncertain_post')f.behavior.http=async options=>{options.onRequestAttempt();throw Error('response lost after POST');};
  f.receive('protected-post-'+failure,'Oi',{remoteJid:other+'@s.whatsapp.net'});
  await until(()=>failure==='wrong_recipient'?f.finished.length>0:failure==='lost_receipt'?f.httpResults.length===1:f.finished.length>0);
  for(let i=0;i<20;i++)await tick();await f.poll();f.session.close();await f.open();await f.poll();
  assert.equal(f.httpCalls.length,failure==='wrong_recipient'?0:1);assert.equal(f.sends.length,0);
  if(failure==='uncertain_post')assert.equal(f.finished[0].state,'uncertain');
  assert.equal(f.session.deviceDiagnostics().ingress.blocked,1);
});

for(const failure of ['wrong_receipt','wrong_state','wrong_recipient','revoked','expired','ungranted_media']){
  test('retained audio reply continuation rejects '+failure,async t=>{
    const f=await fixture(t);await seedRetainedAudio(f);
    const first=f.effect({type:'text',text:'First'},{target:other});
    const next=f.effect(failure==='ungranted_media'?{type:'image'}:{type:'text',text:'Next'},
      {target:failure==='wrong_recipient'?phone:other});
    f.behavior.event=async row=>row.kind==='text'?[first]:[];
    f.behavior.finish=async row=>{
      if(row.operation_id!==first.operation_id)return {effects:[]};
      if(failure==='revoked')f.revise();
      if(failure==='expired')f.advance(600001);
      return {effects:[next],...(failure==='wrong_receipt'?{operation_id:randomUUID()}:{}),...(failure==='wrong_state'?{state:'not_sent'}:{})};
    };
    f.receive('continuation-'+failure,'Oi',{remoteJid:other+'@s.whatsapp.net'});
    await until(()=>f.finished.some(row=>row.operation_id===first.operation_id));for(let i=0;i<20;i++)await tick();
    assert.equal(f.sends.length,1);assert.equal(f.httpCalls.length,0);
    if(failure==='wrong_recipient')assert.equal(f.finished.find(row=>row.operation_id===next.operation_id)?.state,'not_sent');
    else assert.equal(f.authorizations.some(row=>row.operation_id===next.operation_id),false);
    assert.equal(f.session.deviceDiagnostics().ingress.blocked,1);
  });
}

for(const boundary of ['capacity','authorization'])test('fresh reply recovery resumes only pre-claim work after transient '+boundary,async t=>{
  const f=await fixture(t);await seedRetainedAudio(f);
  const item=f.effect({type:'text',text:'Fresh private reply'},{target:other});let calls=0;
  if(boundary==='capacity')f.behavior.capacity=async()=>{if(++calls===1)throw Error('temporary capacity failure');};
  else f.behavior.authorize=async()=>{if(++calls===1)throw Error('temporary broker failure');return true;};
  f.behavior.event=async row=>row.kind==='text'?[item]:[];
  f.receive('fresh-recovery-'+boundary,'Oi',{remoteJid:other+'@s.whatsapp.net'});
  await until(()=>calls===1&&f.session.deviceDiagnostics().pending===0);
  assert.equal(f.sends.length,0);await f.poll();await until(()=>f.sends.length===1&&f.finished.length===1);
  await f.poll();assert.equal(f.sends.length,1);assert.equal(f.finished[0].state,'accepted');
  assert.equal(f.session.deviceDiagnostics().ingress.blocked,1);
});

test('fresh reply recovery persists a received POST result without repeating the external request',async t=>{
  const f=await fixture(t);await seedRetainedAudio(f);let unavailable=true;
  const http=f.effect({type:'http',url:'https://hooks.example.com/',method:'POST',data:{}},{target:other});
  const reply=f.effect({type:'text',text:'Saved result'},{target:other});
  f.behavior.event=async row=>row.kind==='text'?[http]:[];
  f.behavior.httpResult=async payload=>{if(unavailable)throw Error('broker response lost');return {recorded:true,operation_id:payload.operation_id,effects:[reply]};};
  f.receive('recover-http-receipt','Oi',{remoteJid:other+'@s.whatsapp.net'});
  await until(()=>f.httpResults.length===1&&f.session.deviceDiagnostics().pending===0);
  unavailable=false;await f.poll();await until(()=>f.finished.some(row=>row.operation_id===reply.operation_id));
  await f.poll();assert.equal(f.httpCalls.length,1);assert.equal(f.httpResults.length,2);assert.equal(f.sends.length,1);
});

test('fresh reply recovery respects a revoked rule before retrying unclaimed work',async t=>{
  const f=await fixture(t);await seedRetainedAudio(f);let calls=0;
  const item=f.effect({type:'text',text:'Revoked reply'},{target:other});
  f.behavior.capacity=async()=>{calls++;throw Error('temporary wait');};f.behavior.event=async row=>row.kind==='text'?[item]:[];
  f.receive('revoked-recovery','Oi',{remoteJid:other+'@s.whatsapp.net'});
  await until(()=>calls===1&&f.session.deviceDiagnostics().pending===0);f.revise();await f.poll();
  assert.equal(calls,1);assert.equal(f.authorizations.length,0);assert.equal(f.sends.length,0);
});

test('fresh reply recovery reports a stalled admission once without exposing contact or content',async t=>{
  const f=await fixture(t);await seedRetainedAudio(f);const records=[],original=console.warn;let unavailable=true;
  console.warn=value=>{if(String(value).includes('orion-chatbot-queue'))records.push(JSON.parse(value));else original(value);};
  t.after(()=>{console.warn=original;});
  const item=f.effect({type:'text',text:'PRIVATE REPLY CONTENT'},{target:other});
  f.behavior.capacity=async()=>{if(unavailable)throw Error('PRIVATE PROVIDER DETAIL');};
  f.behavior.event=async row=>row.kind==='text'?[item]:[];
  f.receive('diagnose-stall','Oi',{remoteJid:other+'@s.whatsapp.net'});
  await until(()=>f.session.deviceDiagnostics().pending===0&&f.events.some(row=>row.message_id==='diagnose-stall'));
  f.advance(61000);await until(()=>records.some(row=>row.event==='admission_stalled'));for(let i=0;i<20;i++)await tick();await f.poll();
  assert.equal(records.filter(row=>row.event==='admission_stalled').length,1);
  assert.equal(records.find(row=>row.event==='admission_stalled').reason,'awaiting_authorization');
  unavailable=false;await f.poll();await until(()=>f.finished.length===1);await f.poll();
  assert.equal(records.filter(row=>row.event==='admission_recovered').length,1);
  const serialized=JSON.stringify(records);for(const secret of [phone,other,'PRIVATE REPLY CONTENT','PRIVATE PROVIDER DETAIL'])assert.equal(serialized.includes(secret),false);
});

test('fresh reply recovery supports the full configured 300-second sequence plus transport waiting',async t=>{
  const f=await fixture(t);await seedRetainedAudio(f);const gate=defer();let waiting=false;
  const items=Array.from({length:11},(_,i)=>f.effect({type:'text',text:'Part '+i},{target:other,delay:i?30:0}));
  f.behavior.capacity=async()=>{if(!waiting){waiting=true;await gate.promise;}};
  f.behavior.event=async row=>row.kind==='text'?[items[0]]:[];
  f.behavior.finish=async row=>{const i=items.findIndex(item=>item.operation_id===row.operation_id),next=items[i+1];
    if(next)next.due_at=new Date(f.now+30000).toISOString();return {effects:next?[next]:[]};};
  f.receive('maximum-delay-sequence','Oi',{remoteJid:other+'@s.whatsapp.net'});await until(()=>waiting);
  f.advance(20000);gate.resolve();await until(()=>f.sends.length===1);
  for(let i=1;i<items.length;i++){for(let k=0;k<12;k++)await tick();f.advance(30000);await until(()=>f.sends.length===i+1);}
  await until(()=>f.finished.some(row=>row.operation_id===items.at(-1).operation_id));
  assert.equal(f.sends.length,11);assert.ok(f.finished.every(row=>row.state==='accepted'));
});

test('retained audio isolation fails closed for a mismatched authorized recipient',async t=>{
  const f=await fixture(t);await seedRetainedAudio(f);
  const wrong=f.effect({type:'text',text:'Wrong recipient'},{target:phone});
  f.behavior.event=async row=>row.kind==='text'?[wrong]:[];
  f.receive('new-wrong-permit','Oi',{remoteJid:other+'@s.whatsapp.net'});
  await until(()=>f.finished.some(e=>e.operation_id===wrong.operation_id));
  assert.equal(f.sends.length,0);assert.equal(f.finished.find(e=>e.operation_id===wrong.operation_id).state,'not_sent');
  assert.equal(f.session.deviceDiagnostics().ingress.blocked,1);
});

for(const [label,options] of [['unknown LID',{key:{remoteJid:'123456789012345@lid'}}],
  ['conflicting provider PNs',{key:{remoteJidAlt:other+'@s.whatsapp.net'}}],
  ['unresolved text control',{reason:'expired',text:true}]]){
  test('retained audio isolation preserves the global fence for '+label,async t=>{
    const f=await fixture(t);await seedRetainedAudio(f,options);
    const next=f.effect({type:'text',text:'Must remain fenced'},{target:other});
    f.behavior.event=async row=>row.kind==='text'?[next]:[];
    f.receive('new-unsafe-peer','Oi',{remoteJid:other+'@s.whatsapp.net'});
    await until(()=>f.events.some(e=>e.message_id==='new-unsafe-peer'));await tick();await tick();await f.poll();
    assert.equal(f.authorizations.length,0);assert.equal(f.sends.length,0);
    assert.equal(f.session.deviceDiagnostics().ingress.blocked,1);
  });
}

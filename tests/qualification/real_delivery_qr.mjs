/* Real WhatsApp Web transport, no linked account, no phone or send, no QR leaked.
 * Same pinned Baileys/device adapter as the production image. */
import {mkdtempSync,mkdirSync,rmSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {randomBytes,randomUUID} from 'node:crypto';
import QRCode from 'qrcode';
import {createBaileysChannelSession} from './src/channel-session.mjs';
import {protectSignalSessionLogs} from './src/signal-log-safety.mjs';
import {installStaleSocketRejectionGuard} from './src/stale-socket-rejection.mjs';
protectSignalSessionLogs();installStaleSocketRejectionGuard();
for(const level of ['log','info','warn','error','debug','trace'])console[level]=()=>{};
const root=mkdtempSync(join(tmpdir(),'orion-real-qr-')),directory=join(root,randomUUID()),deviceDirectory=join(root,'device');
mkdirSync(directory,{mode:0o700});mkdirSync(deviceDirectory,{mode:0o700});
const snapshot={id:randomUUID(),generation:randomUUID(),settings_revision:1,
 settings:JSON.parse(readFileSync('/srv/tests/fixtures/subscription_devices_contract.json','utf8')).settings_defaults,
 capabilities:{proxy:true,webhook:true,delivery_connection_only:true,transcription_available:false},chatbot:null};
let alive=true,session,timeout,closed=null,linked=false,stage='initialize',result={status:'unavailable'};
const allowedErrors=new Set(['channel_auth_unavailable','invalid_bundled_web_version','invalid_ingress_journal_options','invalid_device_auth_epoch','invalid_device_snapshot','invalid_device_proxy','invalid_device_proxy_config','channel_owner_superseded','channel_socket_replaced','invalid_ingress_journal','ingress_journal_corrupt']);
const fail=e=>({status:'error',stage,kind:allowedErrors.has(e?.message)?e.message:e?.name||'Error',
  // Only a short symbolic failure identifier and source line, never payload.
  reason:typeof e?.message==='string'&&/^[a-zA-Z_][a-zA-Z_0-9 -]{0,100}$/.test(e.message)?e.message:null,
  source:String(e?.stack||'').split('\n').slice(1,4).map(line=>line.match(/(?:\/srv\/qr\/|file:\/\/\/srv\/qr\/)([a-zA-Z0-9_./@-]+:\d+:\d+)/)?.[1]||null)});
async function smoke(){
  stage='create_device_socket';
  session=await createBaileysChannelSession({channelId:randomUUID(),tenantId:randomUUID(),owner:randomUUID(),fence:1,
    directory,deviceDirectory,secret:randomBytes(32).toString('hex'),deviceSnapshot:()=>snapshot,
    assertCurrent:async()=>{if(!alive)throw Error('channel_socket_replaced');},isCurrent:()=>alive,
    allowedSender:()=>false,assistantEnabled:()=>false,audioEnabled:()=>false,notifySelf:false,
    onConnected(){linked=true;},onDisconnected(policy){closed=policy||{};},onConnectionHealth(){},
    deviceEvent:async()=>({effects:[],duplicate:false}),deviceEffectsPending:async()=>({effects:[],reconcile:[]}),
    deviceEffectAuthorize:async()=>({authorized:false}),deviceEffectFinish:async()=>({recorded:false})});
  stage='provider_handshake';
  while(alive&&!closed&&!linked){
    const qr=session.qr();
    if(qr?.value&&qr.expires_in_ms>0){
      stage='render_qr';
      const image=await QRCode.toDataURL(qr.value,{errorCorrectionLevel:'M',margin:2,width:370});
      const png=Buffer.from(image.split(',')[1]||'','base64');
      if(!png.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])))throw Error('invalid_png');
      return {status:'generated',stage,bytes:png.length,valid_ms:qr.expires_in_ms,pairing_ready:session.supportsPairing()===true,linked:false};
    }
    await new Promise(resolve=>setTimeout(resolve,200));
  }
  return {status:linked?'unexpected_link':'provider_closed',stage,code:Number.isInteger(closed?.code)?closed.code:null,reason:typeof closed?.reason==='string'&&/^[a-z_]{1,40}$/.test(closed.reason)?closed.reason:null};
}
try{result=await Promise.race([smoke(),new Promise(resolve=>{timeout=setTimeout(()=>resolve({status:'provider_timeout',stage}),35000);})]);}
catch(e){result=fail(e);}
finally{clearTimeout(timeout);try{session?.close();}catch{}alive=false;try{rmSync(root,{recursive:true,force:true});}catch{}}
process.stdout.write('ORION_REAL_QR '+JSON.stringify(result)+'\n');
process.exit(result.status==='generated'&&result.pairing_ready?0:result.status==='unexpected_link'?2:1);

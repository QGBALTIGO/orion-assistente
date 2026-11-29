/* Real provider handshake on the deployed bridge image, isolated and unlinked.
 * No customer, account, credential, QR payload, or message leaves this probe. */
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {randomBytes,randomUUID} from 'node:crypto';
import {createBaileysChannelSession} from './src/channel-session.mjs';
import {protectSignalSessionLogs} from './src/signal-log-safety.mjs';
import QRCode from 'qrcode';
protectSignalSessionLogs();
for(const level of ['log','info','warn','error','debug'])console[level]=()=>{};
const directory=mkdtempSync(join(tmpdir(),'orion-unlinked-probe-'));
let alive=true,session,disconnected=null,unexpectedLink=false,timeout;
let result='unavailable';
try{
  const work=(async()=>{
    session=await createBaileysChannelSession({
      channelId:randomUUID(),tenantId:randomUUID(),owner:randomUUID(),fence:1,
      directory,secret:randomBytes(32).toString('hex'),legacyTransport:false,
      assertCurrent:async()=>{if(!alive)throw Error('probe_closed');},
      isCurrent:()=>alive,allowedSender:()=>false,assistantEnabled:()=>false,
      audioEnabled:()=>false,notifySelf:false,
      onConnectionHealth(){},onDisconnected(policy){disconnected=policy;},
      onConnected(){unexpectedLink=true;},onMessage:async()=>{},onReceipt:async()=>{},
      onRejected(){},onInbound:async()=>{}
    });
    while(alive&&!disconnected&&!unexpectedLink){
      const qr=session.qr();
      if(qr?.value&&qr.expires_in_ms>0){
        const image=await QRCode.toDataURL(qr.value,{errorCorrectionLevel:'M',margin:2,width:370});
        return /^data:image\/png;base64,[A-Za-z0-9+/]+=*$/.test(image)?'generated':'invalid_image';
      }
      await new Promise(resolve=>setTimeout(resolve,200));
    }
    const code=disconnected?.code;
    return unexpectedLink?'unexpected_link':Number.isInteger(code)?'provider_closed_'+code:'transport_closed';
  })();
  result=await Promise.race([work,new Promise(resolve=>{timeout=setTimeout(()=>resolve('provider_timeout'),30000);})]);
}catch{result='transport_error';}
finally{clearTimeout(timeout);alive=false;try{session?.close();}catch{}try{rmSync(directory,{recursive:true,force:true});}catch{}}
process.stdout.write('LIVE_UNLINKED_QR='+result+'\n');
process.exit(result==='generated'?0:result==='unexpected_link'?2:1);

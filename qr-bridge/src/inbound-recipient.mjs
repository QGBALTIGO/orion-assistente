// Only authenticated envelope fields of a newly decrypted direct message
// count here. Never learn routes from message text, quoted keys or history.
import {makeBoundedCache} from './bounded-cache.mjs';
const phoneJid=/^([1-9]\d{7,14})(?::\d{1,5})?@s\.whatsapp\.net$/;
const lidJid=/^(\d{1,30})(?::\d{1,5})?@lid$/;
export function makeInboundRecipientEvidence({now=Date.now}={}){
  const routes=makeBoundedCache({max:2048,ttlMs:300000,now});
  const unique=values=>[...new Set(values.filter(Boolean))];
  return {
    observe(message,account){
      const key=message?.key,at=Number(message?.messageTimestamp)*1000;
      if(!account||key?.fromMe!==false||key.participant||!message.message||message.messageStubType||
        !Number.isFinite(at)||at<now()-90000||at>now()+10000||
        (!phoneJid.test(key.remoteJid)&&!lidJid.test(key.remoteJid)))return;
      const fields=[key.remoteJid,key.remoteJidAlt,key.senderPn,key.senderLid,key.participantPn,key.participantLid];
      const phones=unique(fields.map(jid=>phoneJid.exec(jid)?.[1]));
      const lids=unique(fields.map(jid=>lidJid.exec(jid)?.[1]));
      if(phones.length!==1||lids.length!==1)return;
      const phone=phones[0],lid=lids[0]+'@lid';
      const pk=account+'/p/'+phone,lk=account+'/l/'+lid;
      const priorLid=routes.get(pk),priorPhone=routes.get(lk);
      if((priorLid!==undefined&&priorLid!==lid)||(priorPhone!==undefined&&priorPhone!==phone)){
        routes.set(pk,false);routes.set(lk,false);return;
      }
      routes.set(pk,lid);routes.set(lk,phone);
    },
    get(phone,account){
      const lid=routes.get(account+'/p/'+phone);
      if(lid===undefined)return undefined;
      return lid&&routes.get(account+'/l/'+lid)===phone?lid:false;
    }
  };
}

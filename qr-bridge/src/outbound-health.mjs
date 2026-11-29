import {createHmac} from 'node:crypto';
/** A live socket does not prove that replies can be prepared. This records
 * only bounded, non-sensitive failures before relay; success clears the flag. */
const stages=new Set(['recipient_lookup','recipient_proof','presence','pacing','message_generation']);
const count=value=>Number.isSafeInteger(value)&&value>=0&&value<=2?value:0;
export function replyContactTag(secret,channel,phone){
  return createHmac('sha256',secret).update('reply-health/'+channel+'/'+phone).digest('hex').slice(0,32);
}
export function makeOutboundHealth({now=Date.now,previous,onPersist=()=>{}}={}){
  let lastContact=/^[a-f0-9]{32}$/.test(previous?.last_contact||'')?previous.last_contact:null;
  let failures=count(previous?.outbound_preparation_failures),last=Number.isFinite(previous?.outbound_preparation_at)?previous.outbound_preparation_at:null;
  let persistedAt=last;
  let lastStage=stages.has(previous?.outbound_preparation_stage)?previous.outbound_preparation_stage:null;
  let degraded=previous?.outbound_preparation_degraded===true;
  return {
    failure(stage,contact=null){
      if(!stages.has(stage))return false;
      const at=now();if(!degraded&&last!==null&&at-last>600000)failures=0;
      const changedContact=lastContact!==contact,changedStage=lastStage!==stage;
      lastContact=contact;last=at;lastStage=stage;failures=Math.min(2,failures+1);
      if(failures<2)return false;
      const changed=!degraded;degraded=true;
      if(changed||changedContact||changedStage||persistedAt===null||at-persistedAt>=60000){
        persistedAt=at;onPersist({...this.apply({}),last_contact:lastContact});
      }
      return changed;
    },
    success(contact=null){
      if((!degraded&&!failures)||(lastContact&&contact!==lastContact))return false;
      const changed=degraded;failures=0;last=null;lastStage=null;lastContact=null;degraded=false;
      if(changed)onPersist(this.apply({}));
      return changed;
    },
    apply(value){
      const result={...value,outbound_preparation_failures:failures,outbound_preparation_at:last,outbound_preparation_degraded:degraded,...(lastStage?{outbound_preparation_stage:lastStage}:{})};
      return degraded&&value?.state==='connected'?{...result,state:'degraded',reason:'outbound_preparation_failed',action:'inspect_outbound_preparation'}:result;
    }
  };
}

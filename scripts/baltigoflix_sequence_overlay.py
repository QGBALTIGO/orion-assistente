"""Patch only verified deployed bytes, retaining all earlier bridge overlays."""
import hashlib
from pathlib import Path
import sys


root = Path(sys.argv[1])
expected = {
    "device-runtime.mjs": "5b805bb38681044ec92ef7a4c13fab1b2a57061c9c46981db74274d4ff6c9c8a",
    "chatbot-runtime.mjs": "2370739dac1d702e57514375d62232a96f4509638cea0034c1ddf902e6c9ef06",
}
sources = {}
for name, checksum in expected.items():
    data = (root / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == checksum, f"Unexpected live source: {name}"
    sources[name] = data.decode()


def replace(name, old, new):
    assert sources[name].count(old) == 1, f"Ambiguous anchor: {name}"
    sources[name] = sources[name].replace(old, new, 1)


replace("device-runtime.mjs", "expires:now()+30000}", "expires:now()+300000}")
replace("device-runtime.mjs", "  const guardEffect=async expected=>", """  async function chatbotEffects(items,{expected,predecessor}={}){
    // Only the broker's confirmed accepted receipt can extend a fresh reply.
    // Carry the original contact and deadline; never renew old/polled work.
    if(ingressBlocked()&&isolatedCurrent(expected,predecessor)){
      const proof=freshReplies.get(predecessor.operation_id);
      for(const item of items||[]){
        if(freshReplies.size>=128)break;
        if(isChatbotEffect(item)&&isolatedTypes.has(item.action_type)&&item.chatbot_revision===proof.chatbot_revision)
          freshReplies.set(item.operation_id,{...proof});
      }
    }
    return effects(items,{expected});
  }
  const guardEffect=async expected=>""")
replace("device-runtime.mjs", "onEffects:effects,now,schedule,cancel,onAccepted:", "onEffects:chatbotEffects,now,schedule,cancel,onAccepted:")
replace("device-runtime.mjs", "only fresh, broker-derived conversational text/list replies", "only fresh, broker-derived conversational replies and their HTTP steps")
replace("device-runtime.mjs", "block reasons, campaigns, schedules, HTTP and old effects", "block reasons, campaigns, schedules and old effects")
replace("device-runtime.mjs", "const isolatedTypes=new Set(['text','list','url_button']);", "const isolatedTypes=new Set(['text','list','url_button','http']);")
replace("chatbot-runtime.mjs", """ledger.save(item.operation_id,{...record,state:'accepted',accepted:true,response_json:undefined});
      if(current(expected,item.chatbot_revision,item)&&Array.isArray(result?.effects)&&result.effects.length<=32)await onEffects(result.effects,{expected});""", """ledger.save(item.operation_id,{...record,state:'accepted',accepted:true,response_json:undefined});
      if(current(expected,item.chatbot_revision,item)&&Array.isArray(result?.effects)&&result.effects.length<=32)await onEffects(result.effects,{expected,predecessor:item});""")
replace("chatbot-runtime.mjs", """const result=await context.deviceEffectFinish({...scope(expected,item.chatbot_revision),operation_id:item.operation_id,state,...extra});
      if(current(expected,item.chatbot_revision,item)&&Array.isArray(result?.effects)&&result.effects.length<=32)await onEffects(result.effects,{expected});""", """const result=await context.deviceEffectFinish({...scope(expected,item.chatbot_revision),operation_id:item.operation_id,state,...extra});
      if(current(expected,item.chatbot_revision,item)&&Array.isArray(result?.effects)&&result.effects.length<=32)
        await onEffects(result.effects,{expected,...(state==='accepted'&&result.operation_id===item.operation_id&&result.state==='accepted'?{predecessor:item}:{})});""")
for name, source in sources.items():
    (root / name).write_bytes(source.encode())
    print(name, hashlib.sha256(source.encode()).hexdigest())

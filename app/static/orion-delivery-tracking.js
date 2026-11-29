(() => {
  'use strict';
  function elem(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
  function render(root,p){
    if(!p||!Number.isFinite(p.latitude)||!Number.isFinite(p.longitude)||Math.abs(p.latitude)>85||Math.abs(p.longitude)>180)return;
    const map=elem('div','orion-track-map');map.setAttribute('aria-label','Mapa aproximado da entrega');const z=15,n=2**z,s=256*n,r=p.latitude*Math.PI/180;
    const x=(p.longitude+180)/360*s,y=(1-Math.asinh(Math.tan(r))/Math.PI)/2*s;
    const originX=Math.floor(x/256)-1,originY=Math.floor(y/256)-1;
    const layer=elem('div','orion-track-tile-layer');layer.style.left='calc(50% - '+(x-originX*256)+'px)';layer.style.top='calc(50% - '+(y-originY*256)+'px)';
    for(let i=0;i<3;i++)for(let j=0;j<3;j++){
      if(originY+j<0||originY+j>=n)continue;const img=elem('img');img.alt='';img.referrerPolicy='origin';img.draggable=false;img.style.left=i*256+'px';img.style.top=j*256+'px';img.src='https://tile.openstreetmap.org/'+z+'/'+((originX+i+n)%n)+'/'+(originY+j)+'.png';layer.append(img);
    }
    const marker=elem('span','orion-track-marker','●');marker.setAttribute('aria-label','Posição aproximada do entregador');map.append(layer,marker);
    const credit=elem('a','orion-track-credit','© OpenStreetMap');credit.href='https://www.openstreetmap.org/copyright';credit.target='_blank';credit.rel='noopener noreferrer';map.append(credit);
    root.append(map);
  }
  window.OrionTrackingMap=Object.freeze({render});
  const root=document.getElementById('orion-order-tracking');if(!root)return;
  const by=id=>document.getElementById(id),token=new URLSearchParams(location.hash.slice(1)).get('pedido'),tenant=location.pathname.split('/').filter(Boolean).pop(),api='/api/v1/delivery-tracking/'+encodeURIComponent(tenant)+'/status';
  let timer,busy=false,done=false,epoch=0;
  const stages={awaiting_dispatch:'Pedido recebido',in_transit:'Entregador em rota',arrived:'Entregador no endereço',delivered:'Pedido entregue',cancelled:'Pedido cancelado'};
  async function refresh(){
    if(done||busy||document.hidden)return;busy=true;clearTimeout(timer);const e=++epoch;let delay=8000;by('tracking-refresh').disabled=true;
    try{const response=await fetch(api,{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})});if(!response.ok){if(response.status===404||response.status===422)done=true;if(response.status===429)delay=300000;throw Error(done?'Link inválido ou expirado. Solicite outro à empresa.':'Não foi possível atualizar.');}
      const data=await response.json();if(e!==epoch)return;by('tracking-label').textContent=stages[data.delivery_stage]||'Aguardando atualização';by('tracking-code').textContent='Pedido '+data.order_code;
      const order=['awaiting_dispatch','in_transit','arrived','delivered'];document.querySelectorAll('[data-stage]').forEach(n=>{n.dataset.current=String(n.dataset.stage===data.delivery_stage);n.dataset.complete=String(order.indexOf(n.dataset.stage)<order.indexOf(data.delivery_stage));});
      const live=by('tracking-live');live.replaceChildren();live.hidden=true;const p=data.live_position;
      if(data.delivery_stage==='in_transit'){live.hidden=false;if(p&&Date.now()-Date.parse(p.observed_at)<30000){live.append(elem('p','', 'GPS atualizado às '+new Date(p.observed_at).toLocaleTimeString('pt-BR')));if(p.eta)live.append(elem('p','store-live-eta','Chegada estimada: '+p.eta.min_minutes+'–'+p.eta.max_minutes+' min (aproximada, sem trânsito).'));render(live,p);}else live.append(elem('p','','Aguardando GPS recente da sua entrega.'));}
      by('tracking-feedback').textContent='Atualizado automaticamente';done=['fulfilled','cancelled'].includes(data.status);
    }catch(error){by('tracking-live').replaceChildren();by('tracking-live').hidden=true;by('tracking-feedback').textContent=error.message;}finally{busy=false;by('tracking-refresh').disabled=done;if(!done)timer=setTimeout(refresh,delay);}
  }
  by('tracking-refresh').onclick=refresh;document.addEventListener('visibilitychange',()=>{if(!document.hidden)void refresh();});window.addEventListener('offline',()=>{by('tracking-live').replaceChildren();by('tracking-live').hidden=true;by('tracking-feedback').textContent='Sem internet.';});window.addEventListener('online',refresh);
  if(!token||!/^([0-9a-f]{32})\.[0-9]{10}\.[A-Za-z0-9_-]{43}$/.test(token)){done=true;by('tracking-label').textContent='Link inválido. Solicite o acompanhamento à empresa.';by('tracking-refresh').disabled=true;}else void refresh();
})();
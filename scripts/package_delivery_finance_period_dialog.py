"""Overlay the month-picker removal and period dialog fix on the last live image."""
import json, os, subprocess
from pathlib import Path
base=os.environ["BASE"]
image=os.environ["IMAGE"]
root=Path("finance-period-overlay")
root.mkdir(exist_ok=True)
edits=json.loads("{\"app/static/orion-suite.js\":[[\"      '<div class=\\\"odd-period-form\\\">'+deliveryFinanceSegments([['today','Hoje'],['week','7 dias'],['30','30 dias'],['month','Mês']],active,'finance-range','data-finance-range','Período financeiro',true)+\\n      (active==='month'?'<div class=\\\"os-actions os-section-gap\\\">'+financeMonthPicker()+'</div>':'')+'</div>',\",\"      '<div class=\\\"odd-period-form\\\">'+deliveryFinanceSegments([['today','Hoje'],['week','7 dias'],['30','30 dias'],['month','Mês']],active,'finance-range','data-finance-range','Período financeiro',true)+'</div>',\"],[\"  function periodFilters(){return '<form id=\\\"osPeriodForm\\\" class=\\\"os-filter-row\\\"><div class=\\\"os-field\\\"><label for=\\\"osPeriodStart\\\">De</label><input id=\\\"osPeriodStart\\\" name=\\\"start_date\\\" type=\\\"date\\\" value=\\\"'+esc(state.filters.periodStart)+'\\\" required></div><div class=\\\"os-field\\\"><label for=\\\"osPeriodEnd\\\">Até</label><input id=\\\"osPeriodEnd\\\" name=\\\"end_date\\\" type=\\\"date\\\" value=\\\"'+esc(state.filters.periodEnd)+'\\\" required></div>'+button('Este mês','period-month','os-outline','calendar')+'<button type=\\\"submit\\\" class=\\\"os-button\\\">Aplicar</button></form>';}\",\"  function periodFilters(){\\n    const dates=[['osPeriodStart','start_date','De',state.filters.periodStart],['osPeriodEnd','end_date','Até',state.filters.periodEnd]];\\n    return '<form id=\\\"osPeriodForm\\\" class=\\\"os-form\\\">'+\\n      '<div class=\\\"os-form-grid os-period-dates\\\">'+dates.map(([id,name,label,value])=>'<div class=\\\"os-field\\\"><label for=\\\"'+id+'\\\">'+label+'</label><input id=\\\"'+id+'\\\" name=\\\"'+name+'\\\" type=\\\"date\\\" value=\\\"'+esc(value)+'\\\" required></div>').join('')+'</div>'+\\n      '<div class=\\\"os-form-actions\\\">'+button('Este mês','period-month','os-outline','calendar')+'<button type=\\\"submit\\\" class=\\\"os-button\\\">Aplicar</button></div></form>';\\n  }\"],[\"+(type==='customer'?' os-customer-dialog':'')+(meta.agendaSheet?\",\"+(type==='customer'?' os-customer-dialog':'')+(type==='period'?' os-period-dialog':'')+(meta.agendaSheet?\"],[\"case 'custom-period':showDialog('period','Escolher período',periodFilters()+button('Fechar','close-dialog','os-ghost'));break;\",\"case 'custom-period':showDialog('period','Escolher período',periodFilters());break;\"],[\"case 'period-month':resetPeriod();await open(state.route,{keepScroll:true});break;\",\"case 'period-month':if(state.route==='financeiro'&&deliveryPreview())setDeliveryFinanceRange('month');else resetPeriod();closeDialog();await open(state.route,{keepScroll:true});break;\"]]}")
css="\n/* Shared custom period dialog: native date fields must fit their own tracks,\n   including WebKit's localized dates. Retain Orion's form/button tokens. */\n#osDialog.os-period-dialog{\n  box-sizing:border-box;width:min(480px,calc(100vw - 24px));\n  max-width:calc(100vw - 24px);max-height:calc(100dvh - 24px);\n  margin:auto;padding:20px;border-radius:16px;overscroll-behavior:contain\n}\n#osDialog.os-period-dialog>#osDialogTitle{margin:0 36px 20px 0}\n#osDialog.os-period-dialog>.os-close{top:12px;right:12px;width:36px;height:36px;min-width:36px;min-height:36px}\n#osDialog #osPeriodForm.os-form{display:grid;gap:16px;min-width:0;max-width:100%;margin:0}\n#osDialog #osPeriodForm .os-period-dates{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;min-width:0;max-width:100%}\n#osDialog #osPeriodForm .os-period-dates>.os-field{display:grid;gap:6px;min-width:0;width:100%;margin:0;align-content:start}\n#osDialog #osPeriodForm .os-period-dates label{margin:0}\n#osDialog #osPeriodForm input[type=date]{\n  display:block;box-sizing:border-box;width:100%;max-width:100%;min-width:0;\n  margin:0;height:44px;min-height:44px;padding:9px 12px;\n  font:400 16px/24px var(--os-font);text-align:start;overflow:hidden\n}\n#osDialog #osPeriodForm input[type=date]::-webkit-date-and-time-value{min-width:0;min-height:24px;line-height:24px;text-align:start}\n#osDialog #osPeriodForm input[type=date]::-webkit-datetime-edit{min-width:0;padding:0;line-height:24px}\n#osDialog #osPeriodForm>.os-form-actions{\n  display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;\n  align-items:stretch;min-width:0;margin:0;padding:0\n}\n#osDialog #osPeriodForm>.os-form-actions>.os-button{\n  box-sizing:border-box;width:100%;min-width:0;min-height:44px;\n  margin:0;padding:8px 10px;white-space:normal;justify-content:center\n}\n@media(max-width:500px){\n  #osDialog.os-period-dialog{padding:16px}\n  #osDialog #osPeriodForm .os-period-dates{grid-template-columns:minmax(0,1fr);gap:12px}\n}\n"
def run(*args,**kwargs):
    return subprocess.run(args,check=True,**kwargs)
run("docker","pull",base)
cid=subprocess.check_output(["docker","create",base],text=True).strip()
try:
    for path in ("app/static/orion-suite.js","app/static/orion-suite.css"):
        out=root/"source"/path
        out.parent.mkdir(parents=True,exist_ok=True)
        run("docker","cp",f"{cid}:/srv/app/{path}",str(out))
        source=out.read_text(encoding="utf-8")
        if path.endswith(".js"):
            for before,after in edits[path]:
                if source.count(before)!=1:
                    raise RuntimeError("Production source conflict: "+before[:120])
                source=source.replace(before,after,1)
        else:
            if "Shared custom period dialog:" in source:
                raise RuntimeError("Period dialog CSS already present")
            source+="\n"+css
        out.write_text(source,encoding="utf-8")
finally:
    run("docker","rm",cid)
(root/"Dockerfile").write_text(f'FROM {base}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{os.environ["RELEASE_REVISION"]}"\n')
run("docker","build","--platform","linux/amd64","-t",image,str(root))
cid=subprocess.check_output(["docker","create",image],text=True).strip()
try:
    run("docker","cp",f"{cid}:/srv/app/app/static/.","app/static/")
finally:
    run("docker","rm",cid)

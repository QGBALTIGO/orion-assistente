"""Remove only the redundant Delivery month selector from the active release."""
import json, os, subprocess
from pathlib import Path
base=os.environ["BASE"]
image=os.environ["IMAGE"]
root=Path("finance-month-overlay")
root.mkdir(exist_ok=True)
before,after=json.loads("[\"      '<div class=\\\"odd-period-form\\\">'+deliveryFinanceSegments([['today','Hoje'],['week','7 dias'],['30','30 dias'],['month','Mês']],active,'finance-range','data-finance-range','Período financeiro',true)+\\n      (active==='month'?'<div class=\\\"os-actions os-section-gap\\\">'+financeMonthPicker()+'</div>':'')+'</div>',\",\"      '<div class=\\\"odd-period-form\\\">'+deliveryFinanceSegments([['today','Hoje'],['week','7 dias'],['30','30 dias'],['month','Mês']],active,'finance-range','data-finance-range','Período financeiro',true)+'</div>',\"]")
def run(*args,**kwargs):
    return subprocess.run(args,check=True,**kwargs)
run("docker","pull",base)
cid=subprocess.check_output(["docker","create",base],text=True).strip()
try:
    path="app/static/orion-suite.js"
    out=root/"source"/path
    out.parent.mkdir(parents=True,exist_ok=True)
    run("docker","cp",f"{cid}:/srv/app/{path}",str(out))
    source=out.read_text(encoding="utf-8")
    if source.count(before)!=1:
        raise RuntimeError("Production source conflict: Delivery period")
    out.write_text(source.replace(before,after,1),encoding="utf-8")
finally:
    run("docker","rm",cid)
(root/"Dockerfile").write_text(f'FROM {base}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{os.environ["RELEASE_REVISION"]}"\n')
run("docker","build","--platform","linux/amd64","-t",image,str(root))
cid=subprocess.check_output(["docker","create",image],text=True).strip()
try:
    run("docker","cp",f"{cid}:/srv/app/app/static/.","app/static/")
finally:
    run("docker","rm",cid)

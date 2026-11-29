"""Synthetic receipt reports in real browser engines; never use live finances."""
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from datetime import datetime,timedelta,timezone
import json,mimetypes
import pytest
from playwright.sync_api import sync_playwright,expect
from test_driver_order_discovery import fixture,STATIC,TENANT,API,VEHICLE

ART=Path("artifacts/driver-cash-workspace")
ART.mkdir(parents=True,exist_ok=True)

@pytest.mark.parametrize("engine,width,height,theme",[
    ("webkit",320,740,"dark"),("webkit",390,844,"light"),("chromium",430,932,"dark"),
    ("chromium",768,1024,"light"),("chromium",1440,900,"dark")])
def test_cash_workspace(engine,width,height,theme):
    now=datetime.now(timezone.utc)
    data=fixture();data.update(orders=[],available_orders=[],state="unavailable")
    samples=[[("cash",11500)],[("pix",4800)],[("credit_card",34500)],[("debit_card",2990)],[("cash",2000),("debit_card",2200)],[]]
    rows=[]
    for i,ps in enumerate(samples):
        total=sum(v for _,v in ps)
        rows.append({"id":f"a000000{i}-0000-4000-8000-000000000001","completed_at":(now-timedelta(minutes=i)).isoformat(),"total_cents":total or 1600,"received_cents":total,"payments":[{"method":k,"amount_cents":v} for k,v in ps]})
    for i in range(100):
        rows.append({"id":f"b{i:07d}-0000-4000-8000-000000000001","completed_at":(now-timedelta(days=2,minutes=i)).isoformat(),"total_cents":1250,"received_cents":1250,"payments":[{"method":"cash","amount_cents":1250}]})
    calls=[];errors=[];flags={"fail":False,"empty":False}
    def report(q):
        period=q.get("period",["today"])[0];method=q.get("method",["all"])[0];offset=int(q.get("offset",["0"])[0])
        allrows=[] if flags["empty"] else rows[:6] if period=="today" else rows
        totals={}
        for o in allrows:
            for p in o["payments"]:totals[p["method"]]=totals.get(p["method"],0)+p["amount_cents"]
        filtered=[o for o in allrows if method=="all" or method=="mixed" and len(o["payments"])>1 or method=="unreceived" and not o["payments"] or any(p["method"]==method for p in o["payments"])]
        return {"period":period,"method":method,"offset":offset,"limit":25,"timezone":"America/Campo_Grande","start_date":None if period=="all" else now.date().isoformat(),"end_date":now.date().isoformat(),"total_cents":sum(totals.values()),"order_count":len(allrows),"unreceived_count":sum(not o["payments"] for o in allrows),"filtered_count":len(filtered),"totals":totals,"items":filtered[offset:offset+25],"has_more":offset+25<len(filtered)}
    with sync_playwright() as p:
        browser=getattr(p,engine).launch()
        ctx=browser.new_context(viewport={"width":width,"height":height},color_scheme=theme,service_workers="block")
        page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        def route(r):
            url=urlsplit(r.request.url);path=url.path
            def send(d,status=200):return r.fulfill(status=status,content_type="application/json",body=json.dumps(d))
            if path=="/auth/me":return send({"csrf":"synthetic","account_id":"synthetic"})
            if path==API+"/queue":return send(data)
            if path==API+"/history":return send({"items":[],"totals":{},"has_more":False})
            if path==API+"/cash":
                q=parse_qs(url.query);calls.append(q)
                return send({"detail":"Falha temporária"},503) if flags["fail"] else send(report(q))
            if path.startswith("/entregador/") and not path.endswith(".webmanifest"):return r.fulfill(status=200,content_type="text/html",body=(STATIC/"orion-delivery-driver.html").read_bytes())
            if path.startswith("/panel-assets/delivery-vehicles/"):f=STATIC/"delivery-vehicles"/path.rsplit("/",1)[-1]
            elif path.startswith(("/panel-assets/","/brand/")):f=STATIC/path.rsplit("/",1)[-1]
            else:return r.fulfill(status=404,body="")
            if f.is_file():return r.fulfill(status=200,content_type=mimetypes.guess_type(str(f))[0] or "application/octet-stream",body=f.read_bytes())
            return r.fulfill(status=404,body="")
        page.route("https://orion.test/**",route)
        page.goto("https://orion.test/entregador/"+TENANT+"/")
        page.get_by_role("navigation").get_by_role("button",name="Caixa").click()
        view=page.locator("#view-cash")
        total=view.locator(".driver-cash-total-top>div>strong")
        expect(total).to_have_text("R$ 579,90")
        expect(view.locator(".driver-cash-receipt")).to_have_count(6)
        expect(view.locator(".driver-cash-metric")).to_have_count(4)
        def fits():
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),width
            assert view.locator(".driver-cash-header,.driver-cash-periods,.driver-cash-metric,.driver-cash-total,.driver-cash-receipt,.driver-cash-history").evaluate_all("ns=>ns.every(n=>n.scrollWidth<=n.clientWidth+2)"),width
        def shot(name):page.screenshot(path=str(ART/f"{engine}-{width}-{theme}-{name}.png"),full_page=True,animations="disabled")
        fits();shot("hoje")
        view.locator(".driver-cash-receipt").nth(4).locator("summary").click()
        expect(view.get_by_text("R$ 20,00",exact=True)).to_be_visible()
        expect(view.get_by_text("R$ 22,00",exact=True)).to_be_visible()
        view.locator("[data-cash-method=pix]").click()
        expect(view.locator(".driver-cash-receipt")).to_have_count(1)
        expect(total).to_have_text("R$ 579,90")
        view.locator("#cash-method").select_option("mixed")
        expect(view.locator(".driver-cash-receipt")).to_have_count(1)
        expect(view.locator(".driver-cash-receipt summary")).to_contain_text("Pagamento misto")
        view.get_by_role("button",name="7 dias",exact=True).click()
        expect(total).to_have_text("R$ 1.829,90")
        expect(view.locator(".driver-cash-receipt")).to_have_count(25)
        expect(view.locator(".driver-cash-page")).to_contain_text("1–25 de 106")
        view.get_by_role("button",name="Próxima",exact=True).click()
        expect(view.locator(".driver-cash-page")).to_contain_text("26–50 de 106")
        expect(total).to_have_text("R$ 1.829,90")
        view.get_by_role("button",name="Página anterior").click()
        expect(view.locator(".driver-cash-page")).to_contain_text("1–25 de 106")
        view.get_by_role("button",name="30 dias",exact=True).click()
        expect(total).to_have_text("R$ 1.829,90")
        view.get_by_role("button",name="Sempre",exact=True).click()
        expect(total).to_have_text("R$ 1.829,90")
        view.get_by_role("button",name="Hoje",exact=True).click()
        expect(total).to_have_text("R$ 579,90")
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>false});dispatchEvent(new Event('offline'))")
        expect(view.locator("#cash-sync")).to_have_text("Sem conexão")
        expect(total).to_have_text("R$ 579,90")
        flags["fail"]=True
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>true});dispatchEvent(new Event('online'))")
        expect(view.locator("#cash-sync")).to_have_text("Desatualizado")
        expect(total).to_have_text("R$ 579,90")
        view.get_by_role("button",name="7 dias",exact=True).click()
        expect(view.get_by_text("Recebimentos indisponíveis",exact=True)).to_be_visible()
        flags["fail"]=False;flags["empty"]=True
        view.get_by_role("button",name="Tentar novamente").click()
        expect(total).to_have_text("R$ 0,00")
        expect(view.get_by_text("Nenhum recebimento no período",exact=True)).to_be_visible()
        fits();shot("vazio")
        assert not errors,errors
        assert len(calls)>8
        ctx.close();browser.close()

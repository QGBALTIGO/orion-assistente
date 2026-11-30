from collections import Counter
from uuid import uuid4
import json
import pytest
from pydantic import ValidationError
from app.delivery_fleet import Vehicle,evaluate

def vehicle(**overrides):
    a,b=str(uuid4()),str(uuid4())
    values={"id":str(uuid4()),"kind":"sidecar","plate":"abc-1234",
        "max_weight_g":112000,"confirmed":True,"allow_mixed":True,
        "rules":[{"variant_id":a,"unit_weight_g":28000,"return_weight_g":15000,"max_units":4},
                 {"variant_id":b,"unit_weight_g":21000,"max_units":4}]}
    return Vehicle.model_validate_json(json.dumps({**values,**overrides})).model_dump(mode="json"),a,b

def test_full_load_and_returns_use_exact_space():
    v,a,b=vehicle()
    assert v["plate"]=="ABC1234"
    full=evaluate(v,Counter({a:4}),Counter())
    assert full["allowed"] and full["weight_g"]==112000 and full["remaining_g"]==0
    assert full["used_percent"]==100 and full["space_percent"]==100
    assert not evaluate(v,Counter({a:5}),Counter())["allowed"]
    exchange=evaluate(v,Counter({a:3}),Counter({a:1}))
    assert exchange["allowed"] and exchange["weight_g"]==99000 and exchange["space_percent"]==100
    assert not evaluate(v,Counter({a:4}),Counter({a:1}))["allowed"]

def test_mixed_cargo_conservative_space_and_missing_rules():
    v,a,b=vehicle(max_weight_g=250000)
    assert evaluate(v,Counter({a:2,b:2}),Counter())["allowed"]
    assert not evaluate(v,Counter({a:3,b:2}),Counter())["allowed"]
    assert not evaluate({**v,"allow_mixed":False},Counter({a:1,b:1}),Counter())["allowed"]
    assert not evaluate(v,Counter({str(uuid4()):1}),Counter())["allowed"]
    assert not evaluate(v,Counter(),Counter({str(uuid4()):1}))["allowed"]

def test_tare_missing_uses_full_weight_and_gram_precision():
    v,a,b=vehicle(max_weight_g=250000)
    v["rules"][0].update(unit_weight_g=61500,max_units=4,return_weight_g=None)
    r=evaluate(v,Counter({a:3}),Counter({a:1}))
    assert r["allowed"] and r["weight_g"]==246000 and r["remaining_g"]==4000 and r["used_percent"]==98.4

@pytest.mark.parametrize("changes",[{"confirmed":False},{"plate":"invalid!"},{"max_weight_g":0},{"allow_mixed":"true"},{"rules":[]}])
def test_invalid_configuration(changes):
    v,_,_=vehicle()
    with pytest.raises(ValidationError):Vehicle.model_validate_json(json.dumps({**v,**changes}))

def test_repeated_rule_and_impossible_unit_weight():
    v,_,_=vehicle()
    with pytest.raises(ValidationError):Vehicle.model_validate_json(json.dumps({**v,"rules":[v["rules"][0]]*2}))
    with pytest.raises(ValidationError):Vehicle.model_validate_json(json.dumps({**v,"max_weight_g":1000}))

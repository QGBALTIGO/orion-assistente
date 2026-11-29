from datetime import date

from app.fiscal.rtc import ClassificationQuery, lookup


def test_dated_official_classification_by_document():
    def result(code, day, model="55"):
        return lookup(
            ClassificationQuery(
                code=code, model=model, effective_on=date.fromisoformat(day)
            )
        )

    regular = result("000001", "2026-11-29")
    assert regular["database_version"] == "V0074"
    assert [r["cst"] for r in regular["matches"]] == ["000"]
    assert result("000001", "2025-11-29")["matches"] == []
    assert result("200003", "2026-11-29", "65")["matches"][0]["cst"] == "200"
    assert not result("200028", "2027-01-01")["matches"]
    assert not result("999999", "2026-11-29")["matches"]

"""Extract the regime geral CST/cClassTrib catalogue from a pinned official release."""

import argparse
import gzip
import json
from io import BytesIO
import sqlite3
import subprocess
from pathlib import Path

SOURCE = "0d4b073da96db8d015e50736d1552bbc7623224e"
ROOT = Path(__file__).resolve().parents[1] / "app/fiscal/resources"
QUERY = """
SELECT DISTINCT c.CLTR_CD AS code, s.SITR_CD AS cst, c.CLTR_DESCRICAO AS description, d.TPDF_TIPO AS model,
 CASE WHEN t.TBTO_SIGLA='IS' THEN 'IS' ELSE 'IBS-CBS' END AS tax_group,
 max(c.CLTR_INICIO_VIGENCIA,s.SITR_INICIO_VIGENCIA,d.TPDF_INICIO_VIGENCIA,l.TDCL_INICIO_VIGENCIA,r.TRST_INICIO_VIGENCIA,t.TBTO_INICIO_VIGENCIA) AS start,
 min(coalesce(c.CLTR_FIM_VIGENCIA,'9999-12-31'),coalesce(s.SITR_FIM_VIGENCIA,'9999-12-31'),
     coalesce(d.TPDF_FIM_VIGENCIA,'9999-12-31'),coalesce(l.TDCL_FIM_VIGENCIA,'9999-12-31'),coalesce(t.TBTO_FIM_VIGENCIA,'9999-12-31'),coalesce(r.TRST_FIM_VIGENCIA,'9999-12-31')) AS end
FROM CLASSIFICACAO_TRIBUTARIA c
JOIN SITUACAO_TRIBUTARIA s ON s.SITR_ID=c.CLTR_SITR_ID
JOIN TIPO_DFE_CLASSIFICACAO l ON l.TDCL_CLTR_ID=c.CLTR_ID
JOIN TIPO_DFE d ON d.TPDF_ID=l.TDCL_TPDF_ID
JOIN TRIBUTO_SITUACAO_TRIBUTARIA r ON r.TRST_SITR_ID=s.SITR_ID
JOIN TRIBUTO t ON t.TBTO_ID=r.TRST_TBTO_ID
WHERE d.TPDF_TIPO IN (55,65,57)
ORDER BY c.CLTR_CD,d.TPDF_TIPO,tax_group,start,end,description
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "source",
        type=Path,
        help="Checkout de ReceitaFederal/calculadora-rtc-regime-regular",
    )
    args = ap.parse_args()
    source = args.source.resolve()
    if (
        subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=source, text=True
        ).strip()
        != SOURCE
    ):
        raise ValueError("Revisão da Calculadora RTC divergente.")
    subprocess.run(
        ["git", "diff", "--quiet", SOURCE, "--", "flyway", "LICENSE"],
        cwd=source,
        check=True,
    )
    root = source / "flyway/sql"
    scripts = [
        root / "criacao/beforeMigrate.sql",
        *sorted(root.glob("criacao/B*.sql")),
        *sorted(root.glob("manutencao/V*.sql")),
        root / "criacao/afterMigrate.sql",
    ]
    with sqlite3.connect(":memory:", isolation_level=None) as db:
        db.row_factory = sqlite3.Row
        for path in scripts:
            sql = path.read_text(encoding="utf-8-sig")
            if path.name.startswith("V") and "pragma foreign_keys" not in sql.lower():
                sql = "BEGIN;\n" + sql + "\nCOMMIT;"
            db.executescript(sql)
        if (
            db.execute("pragma integrity_check").fetchone()[0] != "ok"
            or db.execute("pragma foreign_key_check").fetchone()
        ):
            raise ValueError("Integridade do catálogo oficial inválida.")
        version = db.execute(
            "SELECT VRBD_VERSAO_BASE_DADO FROM VERSAO_BASE_DADO ORDER BY VRBD_ID DESC LIMIT 1"
        ).fetchone()[0]
        result = {
            "revision": SOURCE,
            "version": version,
            "entries": [dict(row) for row in db.execute(QUERY)],
        }
    if not result["entries"]:
        raise ValueError("O catálogo oficial está vazio.")
    data = json.dumps(
        result, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    compressed = BytesIO()
    with gzip.GzipFile(
        fileobj=compressed, filename="", mtime=0, compresslevel=9, mode="wb"
    ) as target:
        target.write(data)
    (ROOT / "rtc-catalog.json.gz").write_bytes(compressed.getvalue())
    (ROOT / "rtc-LICENSE.txt").write_bytes((source / "LICENSE").read_bytes())
    print(f"{version} · {len(result['entries'])} enquadramentos por modelo e vigência")


if __name__ == "__main__":
    main()

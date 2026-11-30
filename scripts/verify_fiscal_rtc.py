"""Cross-check Orion against the upstream release's own examples on loopback."""

import argparse
import json
import re
import subprocess
import time
from contextlib import contextmanager
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from app.fiscal.rtc import ClassificationQuery, lookup
from scripts.fiscal_rtc_simular import save


def check(source, port):
    examples = re.findall(
        r"```json\s*(.*?)\s*```", (source / "docs/exemplos.md").read_text(), re.S
    )
    example = json.loads(examples[0])
    with TemporaryDirectory() as folder:
        input_file = Path(folder) / "entrada.json"
        outfile = Path(folder) / "memoria.zip"
        input_file.write_bytes(examples[0].encode())
        save(input_file, outfile, port)
        with ZipFile(outfile) as archive:
            parsed = json.loads(archive.read("memoria.json"))
            version = json.loads(archive.read("versoes-e-hashes.json"))
        statuses = [r["estadoItem"] for r in parsed["objetos"]]
        assert (
            len(statuses) == len(example["itens"])
            and statuses[-1] == "INCONSISTENCIA_ENTRADA"
        ), statuses
        assert parsed["objetos"][-1]["erros"][0]["code"] == "REG-011"
        assert all(x == "CALCULO_SIMULADO" for x in statuses[:3]), statuses
        assert "memoriaCalculo" in json.dumps(parsed) and version["simulation"]
        print("RTC", version["engine_version"], version["database_version"], statuses)
    query = ClassificationQuery(code="200003", model="55", effective_on="2027-01-01")
    uri = f"http://127.0.0.1:{port}/api/calculadora/dados-abertos/classificacoes-tributarias/cbs-ibs/class-trib/{query.code}?data={query.effective_on}"
    with urllib.request.urlopen(uri, timeout=10) as response:
        official = json.load(response)
    matches = lookup(query)["matches"]
    assert (
        matches
        and query.code in json.dumps(official)
        and matches[0]["description"] in json.dumps(official, ensure_ascii=False)
    )
    assert any(
        str(entry["tipo"]) == query.model for entry in official["tiposDfeClassificacao"]
    )
    education = ClassificationQuery(
        code="200028", model="55", effective_on="2027-01-01"
    )
    assert not lookup(education)["matches"]
    print(
        "Classificação, descrição e restrições do modelo conferidas com a API da Receita."
    )


@contextmanager
def local_service(source, java, port):
    jar = source / "target/api-regime-geral.jar"
    options = [
        java,
        "-Xms48m",
        "-Xmx384m",
        "-Dspring.profiles.active=offline",
        "-Dserver.address=127.0.0.1",
        f"-Dserver.port={port}",
        "-Dmanagement.server.port=0",
        "-Dmanagement.server.address=127.0.0.1",
        "-jar",
        str(jar),
    ]
    service = subprocess.Popen(
        options, cwd=source, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        for _ in range(60):
            if service.poll() is not None:
                raise RuntimeError("A calculadora encerrou antes da consulta.")
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/calculadora/dados-abertos/classificacoes-tributarias/cbs-ibs/class-trib/200003?data=2027-01-01",
                    timeout=2,
                ) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError("A calculadora não respondeu.")
        yield
    finally:
        service.terminate()
        try:
            service.wait(timeout=10)
        except subprocess.TimeoutExpired:
            service.kill()
            service.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--porta", default=8080, type=int)
    parser.add_argument(
        "--java", help="Iniciar o JAR oficial qualificado apenas no loopback."
    )
    args = parser.parse_args()
    if args.java:
        with local_service(args.source.resolve(), args.java, args.porta):
            check(args.source, args.porta)
    else:
        check(args.source, args.porta)

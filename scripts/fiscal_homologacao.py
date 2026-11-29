"""Status and controlled NF-e/NFC-e homologation for a credentialed MS issuer."""

import argparse
import asyncio
from getpass import getpass
from pathlib import Path
from uuid import UUID

from app.fiscal.authorizer import consult, tls_context
from app.fiscal.certificates import inspect_a1
from app.fiscal.domain import cnpj


def main():
    parser = argparse.ArgumentParser(description="Consultar e operar a homologação fiscal de MS")
    parser.add_argument("--modelo", choices=("55", "65", "57", "58"), required=True)
    parser.add_argument("--cnpj", required=True)
    parser.add_argument("--a1", type=Path, required=True)
    parser.add_argument("--acao", choices=("status", "preparar", "processar"), default="status")
    parser.add_argument("--empresa", type=UUID)
    parser.add_argument("--rascunho", type=UUID)
    parser.add_argument("--xml-revisado", type=Path)
    args = parser.parse_args()
    if args.acao != "status" and (
        args.modelo not in {"55", "65"} or not args.empresa or not args.rascunho
    ):
        parser.error("Vendas de homologação exigem modelo 55/65, empresa e rascunho.")
    if args.acao == "preparar" and not args.xml_revisado:
        parser.error("Informe o XML de venda revisado.")
    with args.a1.open("rb") as handle:
        raw = handle.read(65537)
    key, cert, chain, _ = inspect_a1(raw, getpass("Senha do A1: "), cnpj(args.cnpj))
    if args.acao != "status":
        from app.fiscal import submissions, xml

        if not submissions.permitted(args.empresa):
            parser.error("Empresa fora da lista interna de homologação.")
        if args.acao == "preparar":
            with args.xml_revisado.open("rb") as source:
                packet = source.read(xml.LIMIT + 1)
            root = xml.parse(packet)
            ns = "{http://www.portalfiscal.inf.br/nfe}"
            if root.findtext(ns + "infNFe/" + ns + "ide/" + ns + "mod") != args.modelo:
                parser.error("O modelo selecionado diverge do XML.")
            asyncio.run(
                submissions.transact(args.empresa, submissions.stage, args.rascunho, packet, cert, key)
            )
            print("XML de homologação validado e numeração reservada.")
        else:
            print(
                asyncio.run(
                    submissions.process(args.empresa, args.rascunho, tls_context(key, cert, chain), cert)
                )
            )
        return
    result = consult(args.modelo, tls_context(key, cert, chain))
    print(f"MS homologação modelo {args.modelo} — {result.code} — {result.reason}")


if __name__ == "__main__":
    main()

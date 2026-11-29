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
    parser = argparse.ArgumentParser(
        description="Consultar e operar a homologação fiscal de MS"
    )
    parser.add_argument("--modelo", choices=("55", "65", "57", "58"), required=True)
    parser.add_argument("--cnpj", required=True)
    parser.add_argument("--a1", type=Path, required=True)
    parser.add_argument(
        "--acao",
        choices=(
            "status",
            "manifestos-abertos",
            "preparar",
            "processar",
            "preparar-evento",
            "processar-evento",
        ),
        default="status",
    )
    parser.add_argument("--empresa", type=UUID)
    parser.add_argument("--rascunho", type=UUID)
    parser.add_argument("--xml-revisado", type=Path)
    parser.add_argument("--evento", choices=("cancel", "correction"))
    parser.add_argument("--sequencia", type=int, default=1)
    parser.add_argument("--texto-evento", type=Path)
    parser.add_argument("--circulacao-nao-ocorreu", action="store_true")
    parser.add_argument("--correcao-permitida", action="store_true")
    args = parser.parse_args()
    if args.acao == "manifestos-abertos" and (args.modelo != "58" or not args.empresa):
        parser.error("A consulta de manifestos exige o modelo 58 e a empresa.")
    if args.acao not in {"status", "manifestos-abertos"} and (
        args.modelo not in {"55", "65"} or not args.empresa or not args.rascunho
    ):
        parser.error("Vendas de homologação exigem modelo 55/65, empresa e rascunho.")
    if args.acao == "preparar" and not args.xml_revisado:
        parser.error("Informe o XML de venda revisado.")
    with args.a1.open("rb") as handle:
        raw = handle.read(65537)
    key, cert, chain, _ = inspect_a1(raw, getpass("Senha do A1: "), cnpj(args.cnpj))
    if args.acao == "manifestos-abertos":
        from app.fiscal.open_manifests import consult as consult_open

        print(asyncio.run(consult_open(args.empresa, cert, tls_context(key, cert, chain))))
        return
    if args.acao != "status":
        from app.fiscal import submissions, xml

        if not submissions.permitted(args.empresa):
            parser.error("Empresa fora da lista interna de homologação.")
        if args.acao.endswith("-evento"):
            from app.fiscal import event_store

            if not args.evento or (args.evento == "correction" and args.modelo != "55"):
                parser.error("Confira o modelo e o tipo de evento.")
            if args.acao == "preparar-evento":
                accepted = (
                    args.circulacao_nao_ocorreu
                    if args.evento == "cancel"
                    else args.correcao_permitida
                )
                if not accepted or not args.texto_evento:
                    parser.error(
                        "Indique o arquivo do texto e confirme a condição legal do evento."
                    )
                with args.texto_evento.open("rb") as file:
                    text = file.read(4001)
                if len(text) > 4000:
                    parser.error("O texto do evento excede o limite.")
                asyncio.run(
                    submissions.transact(
                        args.empresa,
                        event_store.stage,
                        args.rascunho,
                        args.evento,
                        args.sequencia,
                        text.decode("utf-8").strip(),
                        key,
                        cert,
                        accepted,
                    )
                )
                print("Evento assinado e reservado em homologação.")
            else:
                print(
                    asyncio.run(
                        event_store.process(
                            args.empresa,
                            args.rascunho,
                            args.evento,
                            args.sequencia,
                            tls_context(key, cert, chain),
                            cert,
                        )
                    )
                )
            return
        if args.acao == "preparar":
            with args.xml_revisado.open("rb") as source:
                packet = source.read(xml.LIMIT + 1)
            root = xml.parse(packet)
            ns = "{http://www.portalfiscal.inf.br/nfe}"
            if root.findtext(ns + "infNFe/" + ns + "ide/" + ns + "mod") != args.modelo:
                parser.error("O modelo selecionado diverge do XML.")
            asyncio.run(
                submissions.transact(
                    args.empresa, submissions.stage, args.rascunho, packet, cert, key
                )
            )
            print("XML de homologação validado e numeração reservada.")
        else:
            print(
                asyncio.run(
                    submissions.process(
                        args.empresa, args.rascunho, tls_context(key, cert, chain), cert
                    )
                )
            )
        return
    result = consult(args.modelo, tls_context(key, cert, chain))
    print(f"MS homologação modelo {args.modelo} — {result.code} — {result.reason}")


if __name__ == "__main__":
    main()

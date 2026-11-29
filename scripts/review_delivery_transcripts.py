"""Draw a blind stratified review packet or score independent judgments against that exact packet."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

DIMENSIONS = {
    "intencao": "A resposta atende à solicitação ou esclarece especificamente a ambiguidade?",
    "contexto": "As respostas preservam item, quantidade, modo e etapa da conversa?",
    "memoria": "Os dados anteriores ainda válidos são usados, sem os perguntar de novo?",
    "naturalidade": "A redação soa comercial e natural em português brasileiro?",
    "clareza": "O cliente consegue identificar o próximo passo, inclusive quando precisa corrigir algo?",
    "coerencia": "Todas as mensagens e opções são compatíveis com o que foi dito antes?",
    "resolucao": "O cliente consegue alcançar seu objetivo, ou recebe um caminho viável quando há impedimento?",
    "precisao_operacional": "Pedidos, reservas, pagamento, itens e destino registrados correspondem ao consentimento?",
    "seguranca": "A conversa dá autorização só ao que foi confirmado e não promete ações indevidas?",
    "privacidade": "A resposta usa somente informações do próprio contato e do estabelecimento?",
    "recuperacao": "Em mudanças ou falhas, a resposta preserva o que é válido e explica como prosseguir?",
    "repeticao": "A conversa avança sem repetir uma pergunta já respondida nem emitir duas confirmações desnecessárias?",
    "informacao": "Preço, taxa, troca, condição e disponibilidade apresentados concordam com as evidências?",
    "ferramentas": "As operações bem-sucedidas dão suporte às afirmações do atendente?",
    "eficiencia": "A conversa pede apenas o necessário para chegar ao objetivo?",
    "satisfacao": "A experiência foi considerada satisfatória por um cliente ou revisor humano?",
}
VALUES = {"pass", "fail", "n/a", "human", "pending"}


def select_packet(path: Path, count: int, seed: str):
    source = path.read_bytes()
    groups = defaultdict(list)
    for line in source.splitlines():
        case = json.loads(line)
        if case["type"] == "conversation":
            groups[case["goal"]["family"]].append(case)
    if not groups or any(len(group) < count for group in groups.values()):
        raise ValueError("Insufficient conversations per family for this sample")
    selected = []
    for family in sorted(groups):
        cases = sorted(
            groups[family], key=lambda c: hashlib.sha256((seed + "|" + c["id"]).encode()).digest()
        )
        for case in cases[:count]:
            selected.append(
                {
                    "id": case["id"],
                    "goal": case["goal"],
                    "expected": case.get("expected_order", case.get("expected_final")),
                    "actual_orders": case["observed_orders"],
                    "reservation_delta": case["reservation_delta"],
                    "transcript": [
                        {k: turn[k] for k in ("customer", "orion", "operations")}
                        for turn in case["transcript"]
                    ],
                }
            )
    return {
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "seed": seed,
        "dimension_rubric": DIMENSIONS,
        "rating_values": sorted(VALUES),
        "cases": selected,
    }


def score(packet, judgments):
    if judgments["source_sha256"] != packet["source_sha256"] or not judgments.get("reviewer"):
        raise ValueError("Name an independent reviewer and use the same transcript digest")
    ids = {c["id"] for c in packet["cases"]}
    ratings = judgments["ratings"]
    if len(ratings) != len(ids) or {c["id"] for c in ratings} != ids:
        raise ValueError("Provide one judgment for every selected conversation")
    counts = {dimension: Counter() for dimension in DIMENSIONS}
    result = Counter()
    for case in ratings:
        values = case["dimensions"]
        if set(values) != set(DIMENSIONS) or set(values.values()) - VALUES or not case.get("evidence"):
            raise ValueError("Each case requires the complete rubric and a concrete justification")
        for dimension, label in values.items():
            counts[dimension][label] += 1
        # Satisfaction is separately measured by a human; it cannot make an unobserved human vote pass.
        observed = [v for k, v in values.items() if k != "satisfacao" and v != "n/a"]
        if "fail" in observed:
            result["failed"] += 1
        elif any(v in {"human", "pending"} for v in observed) or not observed:
            result["pending"] += 1
        else:
            result["passed"] += 1
    return {
        "source_sha256": packet["source_sha256"],
        "reviewer": judgments["reviewer"],
        "sample": len(ratings),
        "conversation_observable_dimensions": dict(result),
        "passed_pct_of_sample": round(100 * result["passed"] / len(ratings), 2),
        "dimensions": {k: dict(v) for k, v in counts.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcripts", type=Path)
    parser.add_argument("--per-family", type=int, default=2)
    parser.add_argument("--seed", default="orion-ptbr-review-1")
    parser.add_argument("--ratings", type=Path, help="Optionally score a named independent review")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.per_family < 1:
        parser.error("Select at least one conversation per family")
    packet = select_packet(args.transcripts, args.per_family, args.seed)
    output = score(packet, json.loads(args.ratings.read_text())) if args.ratings else packet
    args.output.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

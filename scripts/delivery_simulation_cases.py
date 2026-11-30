"""Independent synthetic buyer goals. The answer engine never imports these fixtures."""

from dataclasses import dataclass
from itertools import product
from random import Random


@dataclass(frozen=True)
class Item:
    name: str
    singular: str
    plural: str
    category: str
    cents: int
    quantity: int = 24


PRODUCTS = {
    "water5": Item("Água mineral 5 L", "água de 5 litros", "águas de 5 litros", "Água", 570),
    "water10": Item("Água mineral 10 L", "água de 10 litros", "águas de 10 litros", "Água", 800),
    "water20": Item("Água mineral 20 L", "água de 20 litros", "águas de 20 litros", "Água", 1350),
    "juice": Item("Suco de uva 1 L", "suco de uva", "sucos de uva", "Bebidas", 925),
    "ice": Item("Gelo em cubos 5 kg", "gelo em cubos", "gelos em cubos", "Gelo", 1200),
    "soda": Item("Refrigerante de guaraná 2 L", "refrigerante", "refrigerantes", "Bebidas", 750),
    "cup": Item(
        "Copo descartável 200 ml",
        "copo descartável",
        "copos descartáveis",
        "Descartáveis",
        490,
    ),
    "empty": Item("Guardanapos de papel", "guardanapo", "guardanapos", "Descartáveis", 300, 0),
    "limited": Item(
        "Carvão vegetal 3 kg",
        "carvão vegetal",
        "sacos de carvão",
        "Acessórios",
        1500,
        1,
    ),
    "sparkling": Item("Água com gás 500 ml", "água com gás", "águas com gás", "Água", 375),
    "still": Item("Água sem gás 500 ml", "água sem gás", "águas sem gás", "Água", 325),
    "pack": Item("Fardo de água 6 x 1,5 L", "fardo de água", "fardos de água", "Água", 1300),
    "p13": Item("Botijão GLP P13", "gás P13", "botijões P13", "GLP", 11000),
    "p20": Item("Botijão GLP P20", "gás P20", "botijões P20", "GLP", 18500),
    "p45": Item("Botijão GLP P45", "gás P45", "botijões P45", "GLP", 41000),
    "regulator": Item("Regulador de gás", "regulador", "reguladores", "Acessórios", 2990),
    "hose": Item("Mangueira para gás", "mangueira", "mangueiras", "Acessórios", 1890),
    "combo": Item("Combo gelo e refrigerante", "combo", "combos", "Kits", 1700),
    "inactive": Item(
        "Suco de laranja desativado",
        "suco de laranja",
        "sucos de laranja",
        "Bebidas",
        805,
    ),
}
PURCHASABLE = ("water5", "water10", "water20", "juice", "ice", "soda", "cup", "p13", "p45")
METHODS = {
    "pix": "Pix",
    "cash": "Dinheiro, sem troco",
    "debit_card": "Cartão de débito",
}
NEIGHBORHOODS = {"Centro": 450, "Vila Nova": 875}


@dataclass(frozen=True)
class TextCase:
    message: str
    intent: str
    key: str
    quantity: int
    company: str


def text_cases():
    """A single store-independent label for each distinct utterance."""
    requests = (
        "Quero {line}",
        "Manda {line}",
        "Queria pedir {line}",
        "Pode separar {line} pra mim",
        "Vou levar {line}",
        "Boa tarde! Preciso de {line}",
        "Por favor, manda {line} aqui",
        "Me vê {line}",
        "Ô moço, manda {line}",
        "Consegue separar {line} pra mim?",
        "Quero comprar {line}",
        "Anota aí {line}",
        "Pode mandar {line} pra cá",
        "Pra hoje eu preciso de {line}",
        "Tô querendo {line}",
        "Manda aí {line} pfv",
    )
    questions = (
        "Quanto custa {item}?",
        "Qual o preço de {item}?",
        "Qto tá {item}?",
        "Quanto tá {item} hoje?",
        "Me diz o valor de {item}",
        "{item} sai por quanto?",
        "Quanto cobram por {item}?",
        "Quanto fica {item}?",
        "Vcs têm {item}?",
        "Tá tendo {item}?",
        "Tem {item} no estoque?",
        "Me passa o preço de {item} por favor",
        "Boa! Queria saber quanto sai {item}",
        "Dá pra consultar o valor de {item}?",
    )
    for index, (template, key, quantity) in enumerate(product(requests, PURCHASABLE, range(1, 5))):
        p = PRODUCTS[key]
        line = f"{quantity} {p.singular if quantity == 1 else p.plural}"
        yield TextCase(
            template.format(line=line),
            "order",
            key,
            quantity,
            ("balcao", "bairros")[index % 2],
        )
    for index, (template, key) in enumerate(product(questions, PURCHASABLE)):
        intent = "availability" if template.startswith(("Vcs têm", "Tá tendo", "Tem ")) else "price"
        yield TextCase(
            template.format(item=PRODUCTS[key].singular),
            intent,
            key,
            1,
            ("balcao", "bairros")[index % 2],
        )


@dataclass(frozen=True)
class Journey:
    family: str
    company: str
    key: str
    qty: int
    mode: str
    payment: str
    returning: bool
    hood: str
    exchange_refusal: str = ""

    @property
    def secondary(self):
        return "juice" if self.key != "juice" else "ice"

    def cart(self):
        lines = {self.key: self.qty}
        if self.family in ("add", "mixed"):
            lines[self.secondary] = 1
        if self.family == "resize":
            lines[self.key] += 1
        return lines

    def opening(self):
        p = PRODUCTS[self.key]
        line = f"{self.qty} {p.singular if self.qty == 1 else p.plural}"
        if self.family == "refuse_pickup" and self.key.startswith("water") and self.qty == 1:
            return "Quero uma água"
        if self.family == "size":
            return f"Quero {self.qty} água" if self.qty == 1 else f"Quero {self.qty} águas"
        if self.family == "stock":
            return f"Quero 87 {p.plural}"
        if self.family in ("mixed", "remove"):
            return f"Quero {line} e 1 {PRODUCTS[self.secondary].singular}."
        return f"Quero {line}."


FAMILIES = (
    "direct",
    "size",
    "stock",
    "mixed",
    "resize",
    "add",
    "remove",
    "cancel_draft",
    "cancel_summary",
    "switch_payment",
    "replay",
    "refuse_pickup",
    "price_changed",
    "stock_changed",
    "closed_after_review",
    "area_changed",
    "no_exchange",
)
PERSONAS = {
    "direct": "objetivo",
    "size": "indeciso entre volumes",
    "stock": "ajusta ao saldo",
    "mixed": "compra para a família",
    "resize": "corrige quantidade",
    "add": "lembra outro item",
    "remove": "muda o carrinho",
    "cancel_draft": "desiste antes de pagar",
    "cancel_summary": "desiste ao revisar",
    "switch_payment": "muda o pagamento no resumo",
    "replay": "confirmação entregue duas vezes",
    "refuse_pickup": "insiste em entrega",
    "no_exchange": "cliente precisa de água, mas está sem o vasilhame",
    "price_changed": "cliente confirma após mudança de preço",
    "stock_changed": "outro canal vendeu o estoque",
    "closed_after_review": "loja encerra antes da confirmação",
    "area_changed": "área suspensa enquanto o cliente revisa",
}


def journeys(per_family=48, seed=409):
    """Stratify by goal; every candidate differs in an operational dimension."""
    rng = Random(seed)
    for family in FAMILIES:
        pool = []
        keys = ("water5", "water10", "water20") if family == "size" else PURCHASABLE
        if family == "no_exchange":
            keys = ("water20", "p13")
        for key, qty, (company, mode), method, returning in product(
            keys,
            (1, 2, 3),
            (("balcao", "pickup"), ("bairros", "pickup"), ("bairros", "delivery")),
            METHODS,
            (False, True),
        ):
            if family == "refuse_pickup" and company != "balcao":
                continue
            if family == "area_changed" and mode != "delivery":
                continue
            neighborhoods = NEIGHBORHOODS if mode == "delivery" else ("Centro",)
            for hood in neighborhoods:
                refusals = (
                    (
                        "Não tenho o vasilhame",
                        "Hoje estou sem o casco",
                        "Não, o galão ficou na casa da minha mãe",
                    )
                    if family == "no_exchange"
                    else ("",)
                )
                for refusal in refusals:
                    pool.append(
                        Journey(family, company, key, qty, mode, method, returning, hood, refusal)
                    )
        if len(pool) < per_family:
            raise ValueError(f"Only {len(pool)} distinct cases for {family}")
        if family == "refuse_pickup":
            incident = Journey(family, "balcao", "water10", 1, "pickup", "cash", True, "Centro")
            pool.remove(incident)
            yield incident
            yield from rng.sample(pool, per_family - 1)
        else:
            yield from rng.sample(pool, per_family)

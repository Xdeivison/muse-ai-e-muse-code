"""Laboratórios locais da edição 0.3. Dados fictícios, sem rede."""
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
import json
from hashlib import sha256

CATEGORIES = frozenset({"comercial", "agenda", "suporte", "financeiro", "indefinido"})


def validate_classification(raw):
    """Valida JSON no limite da aplicação; não comprova verdade semântica."""
    obj = json.loads(raw)
    if not isinstance(obj, dict) or set(obj) != {"categoria", "resumo", "revisao"}:
        raise ValueError("Contrato de classificação inválido")
    if not isinstance(obj["categoria"], str) or obj["categoria"] not in CATEGORIES:
        raise ValueError("Categoria inválida")
    if not isinstance(obj["resumo"], str) or not 1 <= len(obj["resumo"].strip()) <= 500:
        raise ValueError("Resumo inválido")
    if type(obj["revisao"]) is not bool:
        raise ValueError("Revisão deve ser booleana")
    return obj


@dataclass(frozen=True)
class Event:
    event_id: str
    body: str
    state: str = "recebida"


class EventQueue:
    """Modelo local, sem persistência ou concorrência; não é fila de produção."""
    transitions = {
        "recebida": {"processando"},
        "processando": {"revisao", "falha"},
        "revisao": {"concluida", "falha"},
        "falha": {"processando"},
        "concluida": set(),
    }

    def __init__(self):
        self._events = {}

    def receive(self, event_id, body):
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("Identificador inválido")
        if not isinstance(body, str) or not body.strip():
            raise ValueError("Mensagem inválida")
        old = self._events.get(event_id)
        if old:
            if old.body != body:
                raise ValueError("Identificador repetido com conteúdo diferente")
            return old, False
        event = Event(event_id, body)
        self._events[event_id] = event
        return event, True

    def transition(self, event_id, state, role):
        old = self._events[event_id]
        if state not in self.transitions[old.state]:
            raise ValueError("Transição proibida")
        if state == "concluida" and role != "revisor":
            raise PermissionError("Revisor obrigatório")
        updated = replace(old, state=state)
        self._events[event_id] = updated
        return updated


def authorized_read(user, resource, grants, records):
    """Exemplo didático de checagem de acesso, usuário já autenticado externamente."""
    if resource not in grants.get(user, ()):
        raise PermissionError("Acesso negado")
    return records[resource]


def retryable_http(status):
    """Classificação de exemplo; aplicar contrato e Retry-After reais."""
    return status in {408, 429, 500, 502, 503, 504}


def proposal_total(items):
    """Itens de uma proposta fictícia; moeda com até dois decimais."""
    total = Decimal("0.00")
    for quantity, unit_price in items:
        if type(quantity) is not int or not 1 <= quantity <= 10000:
            raise ValueError("Quantidade inválida")
        try:
            price = Decimal(str(unit_price))
        except (InvalidOperation, ValueError):
            raise ValueError("Preço inválido") from None
        if not price.is_finite() or price < 0 or price > Decimal("1000000"):
            raise ValueError("Preço inválido")
        if price != price.quantize(Decimal("0.01")):
            raise ValueError("Preço possui fração de centavo")
        total += quantity * price
    return total.quantize(Decimal("0.01"))


def proposal_digest(payload):
    """Identifica o objeto revisado; hash não substitui assinatura/identidade."""
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(serialized.encode("utf-8")).hexdigest()


def approve_proposal(payload, reviewed_digest, role):
    if role != "revisor":
        raise PermissionError("Aprovação restrita")
    if proposal_digest(payload) != reviewed_digest:
        raise ValueError("Proposta mudou; faça nova revisão")
    return True


def initial_and_final_rates(total, initial, reviewed):
    if any(type(n) is not int for n in (total, initial, reviewed)):
        raise ValueError("Contagens devem ser inteiros")
    if min(total, initial, reviewed) < 0 or initial + reviewed > total:
        raise ValueError("Contagens incompatíveis")
    return {
        "initial": initial / total if total else None,
        "final": (initial + reviewed) / total if total else None,
    }

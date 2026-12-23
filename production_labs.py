"""Laboratórios da edição 0.5 — somente dados sintéticos, sem rede.

Papéis, identidades e repositório em memória são simulados. Este módulo não
implementa autenticação, concorrência, envio, cobrança ou segurança de produção.
"""
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from math import isfinite, ceil
import csv
import json
import re

from advanced_labs import proposal_total


def valid_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value))


def agrupar_materiais(registros):
    """Normaliza apenas espaços; preserva maiúsculas e minúsculas."""
    totais = {}
    for categoria, quantidade in registros:
        if not isinstance(categoria, str) or not categoria.strip():
            raise ValueError("categoria invalida")
        if type(quantidade) is not int or quantidade < 0:
            raise ValueError("quantidade invalida")
        categoria = categoria.strip()
        totais[categoria] = totais.get(categoria, 0) + quantidade
    return dict(sorted(totais.items()))


@dataclass(frozen=True)
class Quote:
    request_id: str
    version: int
    service: str
    quantity: int
    unit_price: Decimal
    total: Decimal
    note: str

    def digest(self):
        # A versão e todo o conteúdo revisado integram o hash.
        payload = [self.request_id, self.version, self.service,
                   self.quantity, str(self.unit_price),
                   str(self.total), self.note]
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        return sha256(raw.encode("utf-8")).hexdigest()


class QuoteDesk:
    """Central de propostas local: rascunho e aprovação, nunca envio.

    Autenticação e papéis são simulados; armazenamento em memória e uso
    sequencial, sem uma garantia de segurança em ambiente concorrente.
    """
    def __init__(self, catalog):
        self.catalog = {}
        for code, price in catalog.items():
            if not valid_id(code):
                raise ValueError("Código de catálogo inválido")
            self.catalog[code] = proposal_total([(1, price)])
        self._records = {}
        self._original = {}
        self._approvals = {}

    def _make(self, request_id, version, service, quantity, note):
        if not valid_id(request_id) or not valid_id(service):
            raise ValueError("Identificador inválido")
        if service not in self.catalog:
            raise KeyError("Serviço desconhecido")
        if not isinstance(note, str) or len(note) > 500:
            raise ValueError("Observação inválida")
        price = self.catalog[service]
        total = proposal_total([(quantity, price)])
        return Quote(request_id, version, service, quantity, price, total, note)

    def receive(self, request_id, service, quantity, note=""):
        draft = self._make(request_id, 1, service, quantity, note)
        if request_id in self._original:
            if self._original[request_id] != draft:
                raise ValueError("Conflito de identificador")
            return self._records[request_id], False
        self._original[request_id] = draft
        self._records[request_id] = draft
        return draft, True

    def revise(self, request_id, expected_version, quantity, note):
        current = self._records[request_id]
        if type(expected_version) is not int or current.version != expected_version:
            raise ValueError("Versão desatualizada")
        draft = self._make(request_id, current.version + 1, current.service, quantity, note)
        self._records[request_id] = draft
        self._approvals.pop(request_id, None)
        return draft

    def approve(self, request_id, expected_digest, role):
        if role != "revisor":
            raise PermissionError("Aprovação exige revisor")
        current = self._records[request_id]
        if current.digest() != expected_digest:
            raise ValueError("Conteúdo divergente")
        self._approvals[request_id] = expected_digest
        return current

    def ready(self, request_id):
        current = self._records[request_id]
        return self._approvals.get(request_id) == current.digest()


@dataclass(frozen=True)
class Policy:
    record_id: str
    topic: str
    tenant: str
    starts: date
    ends: date | None
    published: bool
    text: str


def current_policy(policies, tenant, topic, on):
    """Seleciona uma fonte publicada, vigente e autorizada.

    tenant é o contexto confiável da sessão simulada, não um parâmetro do modelo.
    A vigência inclui starts e exclui ends. Sobreposição é conflito, não prioridade.
    """
    if not valid_id(tenant) or not isinstance(topic, str) or not topic.strip() or type(on) is not date:
        raise ValueError("Consulta inválida")
    candidates = []
    for policy in policies:
        if policy.tenant != tenant or policy.topic != topic:
            continue
        if policy.ends is not None and policy.ends <= policy.starts:
            raise ValueError("Intervalo de vigência inválido")
        if policy.published and policy.starts <= on and (policy.ends is None or on < policy.ends):
            candidates.append(policy)
    if len(candidates) > 1:
        raise ValueError("Conflito de fontes vigentes")
    return candidates[0] if candidates else None


def reconcile_orders(stream):
    """CSV com preço total declarado. Duplicatas idênticas são separadas.

    O primeiro registro válido estabelece o conteúdo de um identificador;
    repetição conflitante é rejeitada. Nenhum dado é reparado por suposição.
    """
    reader = csv.DictReader(stream)
    cols = {"id", "date", "product", "quantity", "total"}
    if len(reader.fieldnames or []) != len(cols) or set(reader.fieldnames or []) != cols:
        raise ValueError("Esquema inválido")
    accepted, rejected, duplicates = [], [], []
    seen = {}
    for row in reader:
        key = row.get("id")
        reasons = []
        if not valid_id(key):
            reasons.append("id_invalido")
        if not valid_id(row.get("product")):
            reasons.append("produto_invalido")
        try:
            raw = row.get("date")
            if not isinstance(raw, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
                raise ValueError
            day = date.fromisoformat(raw)
        except (ValueError, TypeError):
            reasons.append("data_invalida")
        try:
            raw = row.get("quantity")
            if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,5}", raw):
                raise ValueError
            quantity = int(raw)
            if not 1 <= quantity <= 10000:
                raise ValueError
        except (ValueError, TypeError):
            reasons.append("quantidade_invalida")
        try:
            raw = row.get("total")
            if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", raw):
                raise ValueError
            total = Decimal(raw).quantize(Decimal("0.01"))
        except (ValueError, InvalidOperation, TypeError):
            reasons.append("total_invalido")
        if None in row:
            reasons.append("campos_extras")
        if not reasons:
            canonical = (day.isoformat(), row["product"], quantity, total)
            if key in seen:
                if seen[key] == canonical:
                    duplicates.append({"line": reader.line_num, "id": key})
                    continue
                reasons.append("id_conflitante")
        if reasons:
            rejected.append({"line": reader.line_num, "id": key, "reasons": reasons})
            continue
        seen[key] = canonical
        accepted.append({"id": key, "quantity": quantity, "total": total})
    return {
        "received": len(accepted) + len(rejected) + len(duplicates),
        "accepted": accepted,
        "rejected": rejected,
        "duplicates": duplicates,
        "quantity": sum(x["quantity"] for x in accepted),
        "total": sum((x["total"] for x in accepted), Decimal("0.00")),
    }


class MinuteBudget:
    """Orçamento didático de uma janela fixa, sem controle distribuído.

    O chamador fornece o minuto lógico e a reserva de tokens. Uma reserva
    aceita permanece consumida até a janela seguinte (modelo conservador).
    """
    def __init__(self, requests, tokens):
        if type(requests) is not int or type(tokens) is not int or min(requests,tokens) < 1:
            raise ValueError("Limites inválidos")
        self.request_limit, self.token_limit = requests, tokens
        self.window = None
        self.requests_used = self.tokens_used = 0

    def reserve(self, minute, tokens):
        if type(minute) is not int or minute < 0 or type(tokens) is not int or tokens < 1:
            raise ValueError("Reserva inválida")
        if self.window is not None and minute < self.window:
            raise ValueError("Janela retrocedeu")
        if self.window != minute:
            self.window = minute
            self.requests_used = self.tokens_used = 0
        if self.requests_used + 1 > self.request_limit or self.tokens_used + tokens > self.token_limit:
            return False
        self.requests_used += 1
        self.tokens_used += tokens
        return True


def retry_wait(status, attempt, retry_after=0.0, jitter=0.0):
    """Planeja espera em segundos, não dorme nem faz operação de rede.

    attempt=0 é a primeira falha. Máximo de três novas tentativas, e a
    orientação de espera simulada do servidor tem prioridade sobre o teto local.
    """
    if type(status) is not int or type(attempt) is not int or attempt < 0:
        raise ValueError("Tentativa inválida")
    if (type(retry_after) not in (int, float) or not isfinite(retry_after) or retry_after < 0
        or type(jitter) not in (int, float) or not isfinite(jitter) or not 0 <= jitter <= 0.5):
        raise ValueError("Espera inválida")
    if status not in {408, 429, 500, 502, 503, 504} or attempt >= 3:
        return None
    return max(float(retry_after), min(8.0, 2 ** attempt * 0.5) + jitter)


def latency_report(seconds):
    """Percentis de posto mais próximo (nearest rank), dados sintéticos."""
    data = list(seconds)
    if not data:
        raise ValueError("Amostra vazia")
    for x in data:
        if type(x) not in (float, int) or not isfinite(x) or x < 0:
            raise ValueError("Latência inválida")
    data.sort()
    def rank(p):
        return data[ceil(p * len(data)) - 1]
    return {"count": len(data), "mean": sum(data) / len(data),
            "p50": rank(.50), "p95": rank(.95), "max": data[-1]}


def audit_record(event_id, result, duration_ms, model_version, prompt_version):
    """Lista explícita de campos; não recebe texto, chaves nem payloads."""
    if not valid_id(event_id) or not valid_id(model_version) or not valid_id(prompt_version):
        raise ValueError("Identificador inválido")
    if result not in {"sucesso", "revisao", "falha", "cancelado"}:
        raise ValueError("Estado inválido")
    if type(duration_ms) is not int or duration_ms < 0:
        raise ValueError("Duração inválida")
    return {"id": event_id, "state": result, "duration_ms": duration_ms,
            "model_version": model_version, "prompt_version": prompt_version}

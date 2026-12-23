"""Extensões locais da edição 0.4. Laboratório com dados fictícios.
Sem rede, autenticação, trabalhadores distribuídos ou integração de produção.
"""
import csv
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import re

from advanced_labs import authorized_read, proposal_total
from labs_muse import retrieve_text


@dataclass(frozen=True)
class StoredEvent:
    event_id: str
    body: str
    state: str
    version: int


class VersionConflict(ValueError):
    """O objeto foi atualizado desde a última leitura."""


class SQLiteEventStore:
    """Fila persistente didática, com atualização condicional e papéis simulados."""
    transitions = {
        "recebida": {"processando"},
        "processando": {"revisao", "falha"},
        "revisao": {"concluida", "falha"},
        "falha": {"processando"},
        "concluida": set(),
    }

    def __init__(self, path):
        self.path = str(path)
        # Arquivo em disco é requisito deste exercício; não use :memory:.
        if self.path == ":memory:":
            raise ValueError("Use um arquivo temporário em disco")
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS events ("
                "event_id TEXT PRIMARY KEY, body TEXT NOT NULL, "
                "state TEXT NOT NULL, version INTEGER NOT NULL)"
            )

    @staticmethod
    def _read(conn, event_id):
        row = conn.execute(
            "SELECT event_id,body,state,version FROM events WHERE event_id=?",
            (event_id,),
        ).fetchone()
        if row is None:
            raise KeyError(event_id)
        return StoredEvent(*row)

    def get(self, event_id):
        with closing(sqlite3.connect(self.path)) as conn:
            return self._read(conn, event_id)

    def receive(self, event_id, body):
        if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 100:
            raise ValueError("Identificador inválido")
        if not isinstance(body, str) or not body.strip() or len(body) > 5000:
            raise ValueError("Corpo inválido")
        with closing(sqlite3.connect(self.path)) as conn, conn:
            cursor = conn.execute(
                "INSERT INTO events VALUES (?,?,?,?) "
                "ON CONFLICT(event_id) DO NOTHING",
                (event_id, body, "recebida", 1),
            )
            inserted = cursor.rowcount == 1
            record = self._read(conn, event_id)
            if record.body != body:
                raise ValueError("Identificador repetido com conteúdo diferente")
            return record, inserted

    def transition(self, event_id, expected_version, next_state, role):
        if type(expected_version) is not int or expected_version < 1:
            raise ValueError("Versão inválida")
        if role not in {"operador", "revisor"}:
            raise PermissionError("Papel não permitido")
        with closing(sqlite3.connect(self.path)) as conn, conn:
            old = self._read(conn, event_id)
            if old.version != expected_version:
                raise VersionConflict("Releia o evento antes de alterar")
            if next_state not in self.transitions[old.state]:
                raise ValueError("Transição proibida")
            if next_state == "concluida" and role != "revisor":
                raise PermissionError("Revisão necessária")
            cursor = conn.execute(
                "UPDATE events SET state=?,version=version+1 "
                "WHERE event_id=? AND version=? AND state=?",
                (next_state, event_id, expected_version, old.state),
            )
            if cursor.rowcount != 1:
                raise VersionConflict("Evento atualizado simultaneamente")
            return self._read(conn, event_id)


def retrieve_authorized(user, permissions, documents, question, limit=3):
    """Filtro antes da recuperação lexical. Identidade já autenticada externamente."""
    permitted = permissions.get(user, ())
    allowed = [(key, text) for key, text in documents if key in permitted]
    return retrieve_text(allowed, question, limit=limit)


def dispatch_read(name, args, user, permissions, records):
    """Ferramenta didática apenas de leitura, sem executar código arbitrário."""
    if name != "consultar_status":
        raise PermissionError("Ferramenta não permitida")
    if not isinstance(args, dict) or set(args) != {"id"}:
        raise ValueError("Argumentos inválidos")
    item_id = args["id"]
    if not isinstance(item_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", item_id):
        raise ValueError("Identificador inválido")
    value = authorized_read(user, item_id, permissions, records)
    status = value.get("status")
    if status not in {"recebido", "revisao", "concluido"}:
        raise ValueError("Estado inválido")
    return {"id": item_id, "status": status}


def quality_orders(stream):
    """CSV sintético; primeira ocorrência válida aceita, demais rejeitadas."""
    reader = csv.DictReader(stream)
    expected = {"id", "date", "quantity", "unit_price"}
    if set(reader.fieldnames or []) != expected or len(reader.fieldnames or []) != len(expected):
        raise ValueError("Esquema de CSV inválido")
    accepted, rejected, seen = [], [], set()
    total = Decimal("0.00")
    for row in reader:
        key = (row.get("id") or "").strip()
        reasons = []
        if not key:
            reasons.append("id_ausente")
        elif key in seen:
            reasons.append("id_duplicado")
        try:
            raw_date = row["date"]
            if not isinstance(raw_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
                raise ValueError("Data fora do formato")
            date.fromisoformat(raw_date)
        except (ValueError, TypeError):
            reasons.append("data_invalida")
        try:
            quantity = int(row["quantity"])
            if not 1 <= quantity <= 10000:
                raise ValueError("Quantidade inválida")
        except (ValueError, TypeError):
            quantity = None
            reasons.append("quantidade_invalida")
        try:
            price = Decimal(row["unit_price"])
            # Usa o mesmo contrato decimal do laboratório de propostas.
            proposal_total([(1, price)])
        except (ValueError, TypeError, InvalidOperation):
            price = None
            reasons.append("preco_invalido")
        if None in row:
            reasons.append("campos_extras")
        if reasons:
            rejected.append({"line": reader.line_num, "id": key, "reasons": reasons})
            continue
        subtotal = proposal_total([(quantity, price)])
        seen.add(key)
        total += subtotal
        accepted.append({"id": key, "subtotal": str(subtotal)})
    return {"accepted": accepted, "rejected": rejected, "total": str(total)}


def binary_metrics(expected, actual, positive):
    """Avaliação de uma classe contra todas as demais; entradas são rótulos."""
    if len(expected) != len(actual):
        raise ValueError("Amostras de tamanhos diferentes")
    tp = fp = fn = tn = 0
    for exp, obs in zip(expected, actual):
        if exp == positive:
            if obs == positive:
                tp += 1
            else:
                fn += 1
        elif obs == positive:
            fp += 1
        else:
            tn += 1
    total = tp + fp + fn + tn
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "accuracy": (tp + tn) / total if total else None,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
    }

"""Laboratórios locais do livro. Não dependem de Muse, serviços externos ou credenciais."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
import csv
import json
import re

class TaskStore:
    def __init__(self, filename):
        self.path = Path(filename)

    def read(self):
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as handle:
            return json.load(handle)

    def _save(self, rows):
        # Demonstração local. Um sistema concorrente necessita bloqueio/transação.
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2)
        tmp.replace(self.path)

    def add(self, title):
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Título obrigatório")
        rows = self.read()
        task = {"id": max((r["id"] for r in rows), default=0) + 1,
                "title": title.strip(), "done": False}
        rows.append(task)
        self._save(rows)
        return task

    def complete(self, task_id):
        rows = self.read()
        for task in rows:
            if task["id"] == task_id:
                task["done"] = True
                self._save(rows)
                return task
        raise KeyError(task_id)

def _terms(text):
    return set(re.findall(r"\w+", text.casefold()))

def retrieve_text(documents, question, limit=3):
    """Recuperação lexical didática, não embeddings nem geração."""
    query = _terms(question)
    scored = []
    for key, text in documents:
        score = len(_terms(text) & query)
        if score:
            scored.append((score, key, text))
    return sorted(scored, key=lambda row: (-row[0], row[1]))[:max(0, limit)]

def approve_action(action, confirmed=False):
    """Barreira de brinquedo: não é autorização de produção."""
    read_only = {"consult_catalog"}
    sensitive = {"send_message", "purchase"}
    return action in read_only or (action in sensitive and confirmed is True)

def evaluate_labels(expected, actual):
    if len(expected) != len(actual):
        raise ValueError("As amostras devem possuir o mesmo tamanho")
    total = len(expected)
    correct = sum(a == b for a, b in zip(expected, actual))
    return {"correct": correct, "total": total, "accuracy": correct / total if total else None}

def cost_per_success(total_cost, successful):
    if successful <= 0:
        return None
    return Decimal(str(total_cost)) / Decimal(successful)

def process_orders(stream):
    accepted = []
    rejected = []
    seen = set()
    total = Decimal("0")
    reader = csv.DictReader(stream)
    required = {"id", "quantity", "unit_price"}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("Colunas obrigatórias ausentes")
    for line_number, row in enumerate(reader, start=2):
        try:
            key = row["id"].strip()
            quantity = int(row["quantity"])
            price = Decimal(row["unit_price"])
            if (not key or key in seen or quantity <= 0
                    or not price.is_finite() or price < 0):
                raise ValueError("Identificador, quantidade ou preço inválido")
            subtotal = quantity * price
            accepted.append({"id": key, "quantity": quantity,
                             "unit_price": str(price), "subtotal": str(subtotal)})
            seen.add(key)
            total += subtotal
        except (ValueError, InvalidOperation, AttributeError, TypeError):
            rejected.append({"line": line_number, "reason": "Registro inválido ou duplicado"})
    return {"accepted": accepted, "rejected": rejected, "total": str(total)}

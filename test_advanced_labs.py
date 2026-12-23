import json
import unittest
from decimal import Decimal
from advanced_labs import (
    EventQueue, validate_classification, authorized_read, retryable_http,
    proposal_total, proposal_digest, approve_proposal, initial_and_final_rates
)


class TestAdvancedLabs(unittest.TestCase):
    def test_valid_classification(self):
        data = {"categoria": "agenda", "resumo": "Consulta de reunião", "revisao": False}
        self.assertEqual(validate_classification(json.dumps(data)), data)

    def test_malformed_json(self):
        with self.assertRaises(ValueError):
            validate_classification("{")

    def test_bad_category(self):
        with self.assertRaises(ValueError):
            validate_classification('{"categoria":"outra","resumo":"x","revisao":false}')

    def test_boolean_as_string(self):
        with self.assertRaises(ValueError):
            validate_classification('{"categoria":"agenda","resumo":"x","revisao":"false"}')

    def test_missing_field(self):
        with self.assertRaises(ValueError):
            validate_classification('{"categoria":"agenda","resumo":"x"}')

    def test_duplicate_event(self):
        q = EventQueue()
        _, first = q.receive("msg-001", "Olá")
        _, second = q.receive("msg-001", "Olá")
        self.assertTrue(first)
        self.assertFalse(second)

    def test_collision(self):
        q = EventQueue()
        q.receive("msg-001", "Olá")
        with self.assertRaises(ValueError):
            q.receive("msg-001", "Outro conteúdo")

    def test_missing_id(self):
        with self.assertRaises(ValueError):
            EventQueue().receive("", "Olá")

    def test_invalid_transition(self):
        q = EventQueue()
        q.receive("1", "x")
        with self.assertRaises(ValueError):
            q.transition("1", "concluida", "revisor")

    def test_human_review(self):
        q = EventQueue()
        q.receive("1", "x")
        q.transition("1", "processando", "operador")
        q.transition("1", "revisao", "operador")
        with self.assertRaises(PermissionError):
            q.transition("1", "concluida", "operador")
        self.assertEqual(q.transition("1", "concluida", "revisor").state, "concluida")

    def test_authorized_resource(self):
        self.assertEqual(authorized_read("a", "r1", {"a": {"r1"}}, {"r1": "teste"}), "teste")

    def test_denied_resource(self):
        with self.assertRaises(PermissionError):
            authorized_read("a", "r2", {"a": {"r1"}}, {"r2": "dado fictício"})

    def test_retry_policy(self):
        self.assertTrue(retryable_http(429))
        self.assertFalse(retryable_http(401))

    def test_total(self):
        self.assertEqual(proposal_total([(2, "10.25"), (3, "4.50")]), Decimal("34.00"))

    def test_invalid_price(self):
        for price in ["NaN", "-1", "0.001"]:
            with self.assertRaises(ValueError):
                proposal_total([(1, price)])

    def test_binding_approval(self):
        payload = {"total": "34.00", "descricao": "teste"}
        digest = proposal_digest(payload)
        self.assertTrue(approve_proposal(payload, digest, "revisor"))
        with self.assertRaises(ValueError):
            approve_proposal({**payload, "total": "35.00"}, digest, "revisor")
        with self.assertRaises(PermissionError):
            approve_proposal(payload, digest, "operador")

    def test_rates(self):
        self.assertEqual(initial_and_final_rates(20, 16, 2), {"initial": .8, "final": .9})

    def test_rates_empty(self):
        self.assertEqual(initial_and_final_rates(0, 0, 0), {"initial": None, "final": None})

    def test_rates_invalid(self):
        with self.assertRaises(ValueError):
            initial_and_final_rates(20, 19, 2)


if __name__ == "__main__":
    unittest.main()

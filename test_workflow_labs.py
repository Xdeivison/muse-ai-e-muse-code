from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from workflow_labs import (
    SQLiteEventStore, VersionConflict, retrieve_authorized,
    dispatch_read, quality_orders, binary_metrics,
)


class TestPersistence(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "events.sqlite"
        self.store = SQLiteEventStore(self.path)

    def test_survives_reopen(self):
        saved, created = self.store.receive("evt-1", "exemplo")
        self.assertTrue(created)
        self.assertEqual(SQLiteEventStore(self.path).get("evt-1"), saved)

    def test_duplicate_after_reopen(self):
        self.store.receive("evt-1", "exemplo")
        _, new = SQLiteEventStore(self.path).receive("evt-1", "exemplo")
        self.assertFalse(new)

    def test_collision(self):
        self.store.receive("evt-1", "exemplo")
        with self.assertRaises(ValueError):
            self.store.receive("evt-1", "outro")
        self.assertEqual(self.store.get("evt-1").body, "exemplo")

    def test_invalid_id(self):
        with self.assertRaises(ValueError):
            self.store.receive("", "exemplo")

    def test_invalid_body(self):
        with self.assertRaises(ValueError):
            self.store.receive("evt-1", "")

    def test_missing(self):
        with self.assertRaises(KeyError):
            self.store.get("missing")

    def test_illegal_transition(self):
        self.store.receive("evt-1", "exemplo")
        with self.assertRaises(ValueError):
            self.store.transition("evt-1", 1, "concluida", "revisor")

    def test_stale_version(self):
        self.store.receive("evt-1", "exemplo")
        self.store.transition("evt-1", 1, "processando", "operador")
        with self.assertRaises(VersionConflict):
            self.store.transition("evt-1", 1, "processando", "operador")
        self.assertEqual(self.store.get("evt-1").version, 2)

    def test_review(self):
        self.store.receive("evt-1", "exemplo")
        event = self.store.transition("evt-1", 1, "processando", "operador")
        event = self.store.transition("evt-1", event.version, "revisao", "operador")
        with self.assertRaises(PermissionError):
            self.store.transition("evt-1", event.version, "concluida", "operador")
        done = self.store.transition("evt-1", event.version, "concluida", "revisor")
        self.assertEqual(done.state, "concluida")

    def test_retry(self):
        self.store.receive("evt-1", "exemplo")
        event = self.store.transition("evt-1", 1, "processando", "operador")
        event = self.store.transition("evt-1", event.version, "falha", "operador")
        self.assertEqual(self.store.transition("evt-1", event.version, "processando", "operador").state, "processando")


class TestReadBoundaries(unittest.TestCase):
    def test_filter_before_retrieval(self):
        docs = [("D1", "solicitar notebook"), ("D4", "solicitar notebook política restrita")]
        result = retrieve_authorized("u", {"u": {"D1"}}, docs, "solicitar notebook")
        self.assertEqual([r[1] for r in result], ["D1"])

    def test_no_access(self):
        self.assertEqual(retrieve_authorized("u", {}, [("D4", "restrito")], "restrito"), [])

    def test_dispatch(self):
        result = dispatch_read("consultar_status", {"id": "P1"}, "u1",
                               {"u1": {"P1"}}, {"P1": {"status": "recebido", "interno": "x"}})
        self.assertEqual(result, {"id": "P1", "status": "recebido"})

    def test_dispatch_denial(self):
        with self.assertRaises(PermissionError):
            dispatch_read("consultar_status", {"id": "P2"}, "u1", {"u1": {"P1"}}, {"P2": {"status": "recebido"}})

    def test_unknown_tool(self):
        with self.assertRaises(PermissionError):
            dispatch_read("outra", {}, "u1", {}, {})

    def test_invalid_args(self):
        with self.assertRaises(ValueError):
            dispatch_read("consultar_status", {"id": 42}, "u1", {}, {})


class TestQuality(unittest.TestCase):
    def test_five_rows(self):
        csv_data = (
            "id,date,quantity,unit_price\n"
            "A1,2026-12-01,2,10.25\n"
            "A2,2026-12-01,3,4.50\n"
            "A1,2026-12-01,2,10.25\n"
            "A3,2026-02-30,1,10.00\n"
            "A4,2026-12-01,-1,10.00\n"
        )
        data = quality_orders(StringIO(csv_data))
        self.assertEqual(data["total"], "34.00")
        self.assertEqual(len(data["accepted"]), 2)
        self.assertEqual([x["reasons"][0] for x in data["rejected"]],
                         ["id_duplicado", "data_invalida", "quantidade_invalida"])

    def test_invalid_price(self):
        data = quality_orders(StringIO("id,date,quantity,unit_price\nA1,2026-12-01,1,NaN\n"))
        self.assertEqual(data["rejected"][0]["reasons"], ["preco_invalido"])

    def test_invalid_schema(self):
        with self.assertRaises(ValueError):
            quality_orders(StringIO("id,quantity\nA1,2\n"))

    def test_multiple_reasons(self):
        data = quality_orders(StringIO("id,date,quantity,unit_price\n,bad,-1,no\n"))
        self.assertEqual(len(data["rejected"][0]["reasons"]), 4)

    def test_metrics(self):
        expected = ["comercial"] * 10 + ["outra"] * 10
        actual = ["comercial"] * 8 + ["outra"] * 2 + ["comercial"] + ["outra"] * 9
        result = binary_metrics(expected, actual, "comercial")
        self.assertEqual((result["tp"],result["fp"],result["fn"],result["tn"]),(8,1,2,9))
        self.assertAlmostEqual(result["accuracy"], .85)
        self.assertAlmostEqual(result["precision"], 8/9)
        self.assertAlmostEqual(result["recall"], .8)

    def test_empty_metrics(self):
        self.assertIsNone(binary_metrics([], [], "comercial")["accuracy"])

    def test_invalid_lengths(self):
        with self.assertRaises(ValueError):
            binary_metrics(["a"], [], "a")


if __name__ == "__main__":
    unittest.main()

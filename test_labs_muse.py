import io
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from labs_muse import TaskStore, retrieve_text, approve_action, evaluate_labels, cost_per_success, process_orders

class TestMuseLabs(unittest.TestCase):
    def test_task_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            fn = Path(folder) / "tasks.json"
            store = TaskStore(fn)
            task = store.add("Revisar um capítulo")
            store.complete(task["id"])
            self.assertTrue(TaskStore(fn).read()[0]["done"])

    def test_task_invalid_title(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                TaskStore(Path(folder) / "tasks.json").add(" ")

    def test_task_not_found(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(KeyError):
                TaskStore(Path(folder) / "tasks.json").complete(999)

    def test_retrieval(self):
        docs = [("entrega", "Prazo de entrega de cinco dias"), ("troca", "Troca de produtos")]
        self.assertEqual(retrieve_text(docs, "prazo entrega")[0][1], "entrega")
        self.assertEqual(retrieve_text(docs, "astronomia"), [])

    def test_permissions(self):
        self.assertTrue(approve_action("consult_catalog"))
        self.assertFalse(approve_action("purchase"))
        self.assertTrue(approve_action("purchase", True))
        self.assertFalse(approve_action("unexpected", True))

    def test_evaluation(self):
        response = evaluate_labels(["A", "B", "C"], ["A", "B", "B"])
        self.assertEqual(response["correct"], 2)
        self.assertAlmostEqual(response["accuracy"], 2/3)
        self.assertIsNone(evaluate_labels([], [])["accuracy"])
        self.assertEqual(cost_per_success("10", 80), Decimal("0.125"))

    def test_orders(self):
        sample = io.StringIO("id,quantity,unit_price\n1,2,12.50\n2,3,7.25\n2,1,1.00\n3,0,10.0\n4,1,NaN\n")
        result = process_orders(sample)
        self.assertEqual(result["total"], "46.75")
        self.assertEqual(len(result["accepted"]), 2)
        self.assertEqual(len(result["rejected"]), 3)
    def test_bad_header(self):
        with self.assertRaises(ValueError):
            process_orders(io.StringIO("id,value\n1,3\n"))

if __name__ == "__main__":
    unittest.main()

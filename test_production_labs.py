import io
import unittest
from datetime import date
from decimal import Decimal
from production_labs import (
    agrupar_materiais, QuoteDesk, Policy, current_policy, reconcile_orders,
    MinuteBudget, retry_wait, latency_report, audit_record,
)

class MaterialsTests(unittest.TestCase):
    def test_sum_and_sort(self):
        self.assertEqual(list(agrupar_materiais([("papel",2),("fita",1),("papel",3)]).items()),
                         [("fita",1),("papel",5)])
    def test_trim(self):
        self.assertEqual(agrupar_materiais([(" papel ",2),("papel",1)]), {"papel":3})
    def test_preserves_case(self):
        self.assertEqual(agrupar_materiais([("Papel",1),("papel",2)]), {"Papel":1,"papel":2})
    def test_zero(self):
        self.assertEqual(agrupar_materiais([("papel",0)]), {"papel":0})
    def test_bad_categories(self):
        for value in (" ",None,42):
            with self.subTest(value=value), self.assertRaises(ValueError):
                agrupar_materiais([(value,1)])
    def test_invalid_quantity(self):
        for value in (-1,True,"2",1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                agrupar_materiais([("papel",value)])

class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.desk = QuoteDesk({"C-01":"80.00","C-02":"120.00","C-03":"60.00"})
    def test_total(self):
        quote, new = self.desk.receive("R-01","C-01",2)
        self.assertTrue(new)
        self.assertEqual(quote.total, Decimal("160.00"))
    def test_dedup(self):
        a,_ = self.desk.receive("R-01","C-01",2)
        b,new = self.desk.receive("R-01","C-01",2)
        self.assertFalse(new)
        self.assertEqual(a,b)
    def test_conflicting_request(self):
        self.desk.receive("R-01","C-01",2)
        with self.assertRaises(ValueError):
            self.desk.receive("R-01","C-01",5)
    def test_unknown_service(self):
        with self.assertRaises(KeyError):
            self.desk.receive("R-03","C-04",1)
    def test_quantity_required(self):
        with self.assertRaises(ValueError):
            self.desk.receive("R-04","C-02",None)
    def test_approval_role(self):
        a,_ = self.desk.receive("R-01","C-01",2)
        with self.assertRaises(PermissionError):
            self.desk.approve("R-01",a.digest(),"operador")
        self.assertFalse(self.desk.ready("R-01"))
    def test_approval_then_revise(self):
        a,_ = self.desk.receive("R-01","C-01",2)
        self.desk.approve("R-01",a.digest(),"revisor")
        self.assertTrue(self.desk.ready("R-01"))
        b = self.desk.revise("R-01",1,3,"novo rascunho")
        self.assertFalse(self.desk.ready("R-01"))
        self.assertEqual(b.version,2)
        with self.assertRaises(ValueError):
            self.desk.approve("R-01",a.digest(),"revisor")
        self.desk.approve("R-01",b.digest(),"revisor")
        self.assertTrue(self.desk.ready("R-01"))
    def test_stale_revision(self):
        self.desk.receive("R-01","C-01",2)
        self.desk.revise("R-01",1,3,"")
        with self.assertRaises(ValueError):
            self.desk.revise("R-01",1,4,"")
    def test_retry_after_revision(self):
        self.desk.receive("R-01","C-01",2)
        self.desk.revise("R-01",1,3,"")
        current,new = self.desk.receive("R-01","C-01",2)
        self.assertFalse(new)
        self.assertEqual(current.quantity,3)

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.docs = [
            Policy("D-01","pedido","aurora",date(2026,1,1),date(2026,3,1),True,"5"),
            Policy("D-02","pedido","aurora",date(2026,3,1),None,True,"3"),
            Policy("D-03","pedido","aurora",date(2026,4,1),None,False,"4"),
            Policy("D-04","pedido","brisa",date(2026,1,1),None,True,"10"),
        ]
    def test_historical(self):
        self.assertEqual(current_policy(self.docs,"aurora","pedido",date(2026,2,28)).record_id,"D-01")
    def test_boundary(self):
        self.assertEqual(current_policy(self.docs,"aurora","pedido",date(2026,3,1)).record_id,"D-02")
    def test_draft_ignored(self):
        self.assertEqual(current_policy(self.docs,"aurora","pedido",date(2026,5,1)).text,"3")
    def test_no_cross_tenant(self):
        self.assertEqual(current_policy(self.docs,"brisa","pedido",date(2026,5,1)).record_id,"D-04")
        self.assertIsNone(current_policy(self.docs,"other","pedido",date(2026,5,1)))
    def test_conflict(self):
        self.docs.append(Policy("D-05","pedido","aurora",date(2026,4,1),None,True,"8"))
        with self.assertRaises(ValueError):
            current_policy(self.docs,"aurora","pedido",date(2026,5,1))
    def test_bad_interval(self):
        self.docs.append(Policy("D-06","pedido","aurora",date(2026,4,1),date(2026,3,1),True,"8"))
        with self.assertRaises(ValueError):
            current_policy(self.docs,"aurora","pedido",date(2026,5,1))

class ReconciliationTests(unittest.TestCase):
    header = "id,date,product,quantity,total\n"
    def check(self, text):
        return reconcile_orders(io.StringIO(self.header + text))
    def test_complete_case(self):
        result = self.check(
            "P01,2026-12-01,A,2,20\nP02,2026-12-01,A,1,15\n"
            "P03,2026-12-01,B,,10\nP04,2026-12-99,B,2,20\n"
            "P02,2026-12-01,A,1,15.00\nP05,2026-12-02,B,3,30\n")
        self.assertEqual((result["received"],len(result["accepted"]),len(result["rejected"]),len(result["duplicates"])),(6,3,2,1))
        self.assertEqual(result["total"],Decimal("65.00"))
        self.assertEqual(result["quantity"],6)
    def test_conflict(self):
        r = self.check("P01,2026-12-01,A,2,20\nP01,2026-12-01,A,3,30\n")
        self.assertIn("id_conflitante",r["rejected"][0]["reasons"])
        self.assertEqual(r["total"],Decimal("20"))
    def test_bad_money(self):
        r = self.check("P01,2026-12-01,A,2,NaN\n")
        self.assertIn("total_invalido",r["rejected"][0]["reasons"])
    def test_header(self):
        with self.assertRaises(ValueError):
            reconcile_orders(io.StringIO("id,id,product,quantity,total\n"))
    def test_empty(self):
        r = self.check("")
        self.assertEqual((r["received"],r["quantity"],r["total"]),(0,0,Decimal("0.00")))
    def test_extra_cells(self):
        r = self.check("P01,2026-12-01,A,2,20,extra\n")
        self.assertIn("campos_extras",r["rejected"][0]["reasons"])

class BudgetTests(unittest.TestCase):
    def test_request_budget(self):
        b = MinuteBudget(2,100)
        self.assertTrue(b.reserve(1,10))
        self.assertTrue(b.reserve(1,10))
        self.assertFalse(b.reserve(1,10))
    def test_token_budget(self):
        b = MinuteBudget(5,100)
        self.assertTrue(b.reserve(1,80))
        self.assertFalse(b.reserve(1,21))
        self.assertTrue(b.reserve(1,20))
    def test_reset(self):
        b = MinuteBudget(1,10)
        self.assertTrue(b.reserve(5,10))
        self.assertFalse(b.reserve(5,1))
        self.assertTrue(b.reserve(6,10))
    def test_past_window(self):
        b = MinuteBudget(1,10)
        b.reserve(5,10)
        with self.assertRaises(ValueError):
            b.reserve(4,1)
    def test_bad_reservation(self):
        b = MinuteBudget(1,10)
        with self.assertRaises(ValueError):
            b.reserve(1,True)
    def test_retry_after(self):
        self.assertEqual(retry_wait(429,0,12,.1),12)
    def test_backoff(self):
        self.assertEqual(retry_wait(503,2,0,.25),2.25)
    def test_stop(self):
        self.assertIsNone(retry_wait(401,0))
        self.assertIsNone(retry_wait(429,3))
    def test_negative_wait(self):
        with self.assertRaises(ValueError):
            retry_wait(429,0,-1)

class ReportingTests(unittest.TestCase):
    def test_distribution(self):
        r = latency_report([1,1,1,2,2,2,3,4,6,20])
        self.assertAlmostEqual(r["mean"],4.2)
        self.assertEqual(r["p50"],2)
        self.assertEqual(r["p95"],20)
    def test_bad_latency(self):
        for data in ([],[float("nan")],[-1],[True]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                latency_report(data)
    def test_allowed_log(self):
        r = audit_record("EVENT-1","revisao",125,"model-demo","prompt-v1")
        self.assertEqual(set(r),{"id","state","duration_ms","model_version","prompt_version"})
    def test_bad_log(self):
        with self.assertRaises(ValueError):
            audit_record("EVENT-1","chave-sensivel",125,"model-demo","prompt-v1")

if __name__ == "__main__":
    unittest.main()

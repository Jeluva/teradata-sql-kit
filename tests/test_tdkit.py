import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import tdkit

CSV = os.path.join(os.path.dirname(__file__), "..", "examples", "ventas.csv")


class T(unittest.TestCase):
    def test_infer(self):
        s = tdkit.infer(CSV, "ventas")
        self.assertIn("id BYTEINT NOT NULL", s)
        self.assertIn("fecha DATE", s)
        self.assertIn("monto DECIMAL(6,2)", s)
        self.assertIn("UNIQUE PRIMARY INDEX (id)", s)

    def test_lint(self):
        r = tdkit.lint("SELECT * FROM t LIMIT 5;\nCREATE TABLE x (a SERIAL);")
        self.assertGreaterEqual(len(r), 4)
        self.assertEqual(tdkit.lint("SEL a FROM t;"), [])

    def test_ansi(self):
        s = tdkit.to_ansi("SEL TOP 5 a FROM t ORDER BY a DESC;")
        self.assertIn("SELECT a FROM t ORDER BY a DESC LIMIT 5", s)
        self.assertIn("EXCEPT", tdkit.to_ansi("SEL 1 MINUS SEL 2"))

    def test_load(self):
        self.assertIn("INSERT INTO ventas (id, fecha", tdkit.load_script(CSV, "ventas"))


if __name__ == "__main__":
    unittest.main()

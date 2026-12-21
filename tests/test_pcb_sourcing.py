"""Exercise the quote-only bundle against the two native BOMs without KiCad or a network."""

import copy
import csv
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import export_jlcpcb as jlc
from tools import jlcpcb_stock as catalogue
from tools import pcb_sourcing as sourcing


def inventory():
    layout = {r["ref"]: r for r in jlc.rows(jlc.ROOT / "src/tokoguma/onboard/pwr1_layout.csv")}
    boards, packages = {}, {}
    tht = {"U1", "J1", "J2", "C106", "C206", "C306", "C406"}
    for name in jlc.SPECS:
        parts = {}
        entries = jlc.rows(jlc.ROOT / "electronics" / name / "bom.csv")
        for ref, row in jlc.load_bom(name, entries).items():
            if name == "PWR1":
                layer = {"F": "Top", "B": "Bottom"}[layout[ref]["side"]]
                mount, package = row["type"], layout[ref]["package"]
                packages[row["mpn"]] = package
            else:
                layer, mount = "Top", "THT" if ref in tht else "SMD"
                package = packages.get(row["mpn"], row["mpn"])
            parts[ref] = {**row, "layer": layer, "mount": mount, "package": package}
        boards[name] = {"parts": parts}
    return boards


class SourcingTest(unittest.TestCase):
    def setUp(self):
        self.boards = inventory()
        self.stock = sourcing.load_stock()
        self.sources = sourcing.suppliers()
        self.products = sourcing.group(self.boards, self.stock, self.sources)

    def calc(self, pwr=2, pdb=2):
        return sourcing.calculate(self.products, self.stock, self.sources, {"PWR1": pwr, "PDB1": pdb})

    def test_snapshot_and_shared_counts(self):
        rows = self.calc()
        report = sourcing.summary(rows, dict.fromkeys(sourcing.BOARDS, 2))
        self.assertEqual((report["mpns"], report["placements"]), (89, 616))
        self.assertEqual(report["state"], "QUOTE_ONLY")
        self.assertEqual(
            report["by_status"],
            {
                "NO_CODE": {"mpns": 9, "placements": 34},
                "OUT_OF_STOCK": {"mpns": 6, "placements": 30},
                "SHORT": {"mpns": 1, "placements": 16},
                "LISTED": {"mpns": 73, "placements": 536},
            },
        )
        self.assertEqual(report["review"], ["TPSMB64A-L"])
        self.assertEqual((report["vendor_mpns"], report["vendor_placements"]), (15, 78))
        shared = next(r for r in rows if r["MPN"] == "CRCW201010K0FKEFHP")
        self.assertEqual((shared["PWR1 Bottom"], shared["PDB1 Top"], shared["Placements"]), (10, 8, 18))
        self.assertEqual(shared["PDB1 Top refs"], "R112 R212 R312 R412")
        self.assertEqual(shared["PWR1 Bottom refs"], "R11 R12 R13 R14 R84")
        self.assertEqual([sum(r[face] for r in rows) for face in sourcing.FACES], [84, 332, 200, 0])
        load = next(r for r in rows if r["MPN"] == "352230RFT")
        self.assertEqual((load["Stock"], load["Gap"], load["Placements"]), (3, 13, 16))
        self.stock[shared["Code"]]["stock"] = 12
        both = next(r for r in self.calc() if r["Code"] == shared["Code"])
        self.assertEqual((both["Status"], both["Gap"]), ("SHORT", 6))
        for counts in ((2, 0), (0, 2)):
            one = next(r for r in self.calc(*counts) if r["Code"] == shared["Code"])
            self.assertEqual(one["Status"], "LISTED")

    def test_board_scopes_and_new_shortages(self):
        for pwr, pdb, n, qty, review in [(0, 2, 3, 18, 0), (2, 0, 14, 62, 1), (5, 5, 17, 220, 1)]:
            rows = self.calc(pwr, pdb)
            self.assertEqual(sourcing.quantity(rows), pwr * 208 + pdb * 100)
            pending = [r for r in rows if r["Status"] != "LISTED"]
            self.assertEqual((len(pending), sourcing.quantity(pending)), (n, qty))
            self.assertEqual(sum(r["Route"] not in sourcing.QUOTABLE for r in pending), review)
        self.stock["C28233"]["stock"] = 0
        cap = next(r for r in self.calc() if r["Code"] == "C28233")
        self.assertEqual((cap["Route"], cap["DigiKey"], cap["Mouser"]), ("UNKNOWN", "", ""))
        f = next(r for r in self.calc(5, 5) if r["Code"] == "C3162994")
        self.assertEqual((f["Stock"], f["Gap"], f["Placements"], f["DigiKey"]), (10, 10, 20, "F10992CT-ND"))
        for pair in ((0, 0), (2, -1), (False, 2), (2.5, 0)):
            with self.assertRaises(ValueError):
                self.calc(*pair)

    def test_pwr1_procurement_sequence_counts_and_restock(self):
        rows = self.calc(pdb=0)
        steps = {}
        for row in rows:
            steps.setdefault(row["Next step"], []).append(row)
        self.assertEqual(len(steps), 6)
        for label, number, total in (
            ("直接調達", 1, 2), ("チューブ", 1, 2), ("登録", 6, 22),
            ("事前購入", 5, 20), ("不足分", 1, 16), ("掲載在庫", 59, 354),
        ):
            group = next(parts for key, parts in steps.items() if label in key)
            self.assertEqual((len(group), sourcing.quantity(group)), (number, total))
        for stock, term in [(1, "全数"), (2, "掲載在庫")]:
            self.stock["C640923"]["stock"] = stock
            row = next(r for r in self.calc(pdb=0) if r["MPN"] == "MCP6549-I/SL")
            self.assertIn(term, row["Next step"])

    def test_catalogue_changes_cannot_reassign_a_part(self):
        for key, value in [("mpn", "TPSMB64A-VR"), ("brand", "wrong"), ("class", "Extended")]:
            stock = copy.deepcopy(self.stock)
            stock["C1710"][key] = value
            with self.assertRaises(ValueError):
                sourcing.group(self.boards, stock, self.sources)
        with self.assertRaises(ValueError):
            sourcing.group(self.boards, self.stock | {"C1977002": self.stock["C1710"]}, self.sources)
        self.boards["PWR1"]["parts"]["D2"]["jlcpcb"] = "C1977002"
        with self.assertRaises(ValueError):
            sourcing.group(self.boards, self.stock, self.sources)

    def test_unapproved_sku_bad_date_and_missing_data_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "input.csv"
            for original, func, changes in [
                (
                    sourcing.STOCK,
                    sourcing.load_stock,
                    [(str(self.stock["C1710"]["stock"]), "-1"), ("2026-12-20", "2026-02-31"), ("C1710", "")],
                ),
                (
                    sourcing.SUPPLIERS,
                    sourcing.suppliers,
                    [
                        ("CONSIGN", "EXACT"),
                        ("579-MCP6549-I/SL", "579-MCP6549-I/ST"),
                        ("MCP6549-I/SL-ND", "MCP6549T-I/SL-ND"),
                        ("series=MCP6549", "series=MCP6544"),
                        ("TPSMB64A-L,,", "TPSMB64A-VR,,"),
                        ("255-4142-ND", "F10988CT-ND"),
                        ("F10988CT-ND", "=A2"),
                        ("www.mouser.jp", "wrong.example"),
                        ("71-WSLP39212L500FEA", "71-WSLP39214L000FEA"),
                        ("www.digikey.com", "unknown.tld"),
                        ("HEV2AN-P-DC12V", "HEV2AN-P-DC24V"),
                    ],
                ),
            ]:
                text = original.read_text()
                for old, new in changes:
                    self.assertIn(old, text)
                    file.write_text(text.replace(old, new, 1))
                    with self.subTest(old=old), self.assertRaises(ValueError):
                        func(file)
                file.write_text(text + text.splitlines()[1] + "\n")
                with self.assertRaises(ValueError):
                    func(file)
            del self.stock["C1710"]
            with self.assertRaises(ValueError):
                sourcing.group(self.boards, self.stock, self.sources)

    def test_csv_and_drafts_use_identical_counts_without_design_files(self):
        before = copy.deepcopy(self.boards)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "quote"
            report = sourcing.export(self.boards, root)
            self.assertEqual(before, self.boards)
            self.assertEqual(json.loads((root / "summary.json").read_text()), report)
            for part, count, qty, mpns, placements in [
                ("", 16, 80, 15, 78),
                ("PWR1", 14, 62, 13, 60),
                ("PDB1", 3, 18, 3, 18),
            ]:
                folder = root / part
                rfq = jlc.rows(folder / "rfq.csv")
                self.assertEqual((len(rfq), sum(int(r["Placements"]) for r in rfq)), (count, qty))
                self.assertEqual(list(rfq[0]), sourcing.REQUEST)
                plan = jlc.rows(folder / "plan.csv")
                self.assertTrue(all(r["Next step"] for r in plan))
                pending = [r for r in plan if r["Status"] != "LISTED"]
                self.assertEqual([{k: r[k] for k in sourcing.REQUEST} for r in pending], rfq)
                held = {r["MPN"] for r in jlc.rows(folder / "review.csv")}
                self.assertEqual(held, set() if part == "PDB1" else {"TPSMB64A-L"})
                new = jlc.rows(folder / "new-parts.csv")
                self.assertTrue(
                    all(r["Packing to confirm"] and r["Reference"].startswith("https://") for r in new)
                )
                self.assertEqual({r["MPN"] for r in new}, {r["MPN"] for r in plan if not r["Code"]})
                for shop in ("Mouser", "DigiKey"):
                    with (folder / (shop.lower() + ".csv")).open(newline="") as f:
                        header, *lines = list(csv.reader(f))
                    self.assertEqual(header, [shop + " Part Number", "Quantity"])
                    self.assertEqual((len(lines), sum(int(q) for _, q in lines)), (mpns, placements))
                    self.assertEqual(
                        dict(lines), {r[shop]: r["Placements"] for r in pending if r["MPN"] not in held}
                    )
                    sku = "MCP6549-I/SL-ND" if shop == "DigiKey" else "579-MCP6549-I/SL"
                    self.assertEqual(dict(lines).get(sku), None if part == "PDB1" else "2")
                draft = (folder / "jlcpcb-en.txt").read_text()
                for forbidden in ("Tokoguma", "PWR1", "PDB1", "R112", "Gerber", "http", "TPSMB64A-VR"):
                    self.assertNotIn(forbidden, draft)
                self.assertIn("No purchases or substitutions", draft)
                for row in rfq:
                    for b in sourcing.BOARDS:
                        top, bottom = row[b + " Top"], row[b + " Bottom"]
                        if int(top) + int(bottom):
                            self.assertIn(" | ".join([row["MPN"], row["Mount"], top, bottom]), draft)
                if part == "PDB1":
                    self.assertNotIn("MCP6549", draft)
                    self.assertFalse((folder / "D2-ja.txt").exists())
                    self.assertFalse((folder / "pwr1-en.txt").exists())
                else:
                    self.assertIn("MCP6549-I/SL (C640923", draft)
                    self.assertNotIn("MCP6549T", draft)
                    self.assertIn("TPSMB64A-L", (folder / "D2-ja.txt").read_text())
                    self.assertIn("2個", (folder / "D2-ja.txt").read_text())
            html = (root / "index.html").read_text()
            self.assertNotIn("{{", html)
            self.assertIn("15品種 78点", html)
            self.assertEqual(html.count('id="pwr1-parts"'), 1)
            self.assertIn("表面 D2　TPSMB64A-L　2個", html)
            self.assertIn("裏面 U5　MCP6549-I/SL　2個", html)
            self.assertIn("1個0.093 g", html)
            self.assertIn("コアスタッフ", html)
            for href in re.findall('href="([^"]+)"', html):
                if not href.startswith(("https://", "#")):
                    self.assertTrue((root / href).is_file(), href)
            only = Path(d) / "pdb"
            sourcing.export(self.boards, only, {"PWR1": 0, "PDB1": 2})
            self.assertEqual((only / "rfq.csv").read_bytes(), (root / "PDB1/rfq.csv").read_bytes())
            self.assertFalse((only / "D2-ja.txt").exists())
            self.assertFalse((only / "PWR1").exists())
            for term in ("PWR1", "ジェイレップ", "pwr1-en.txt", "D2-ja.txt"):
                self.assertNotIn(term, (only / "index.html").read_text())

    def test_prototype_parts_and_scoped_inquiry(self):
        for ref, key, invalid in (
            ("U5", "jlcpcb", "C626822"), ("U5", "package", "TSSOP-14"),
            ("D2", "layer", "Bottom"), ("D2", "mpn", "TPSMB64A-VR"),
            ("U5", "mount", "THT"), ("D2", "mount", "THT"),
        ):
            with (
                self.subTest(ref=ref, key=key),
                patch.dict(self.boards["PWR1"]["parts"][ref], {key: invalid}),
                self.assertRaises(ValueError),
            ):
                sourcing.group(self.boards, self.stock, self.sources)
        duplicate = self.boards["PWR1"]["parts"]["U5"]
        with patch.dict(self.boards["PWR1"]["parts"], {"U99": duplicate}), self.assertRaises(ValueError):
            sourcing.group(self.boards, self.stock, self.sources)
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "pwr"
            counts = {"PWR1": 5, "PDB1": 0}
            sourcing.export(self.boards, folder, counts)
            focus = (folder / "pwr1-en.txt").read_text()
            jp = (folder / "D2-ja.txt").read_text()
            page = (folder / "index.html").read_text()
            self.assertIn("裏面 U5　MCP6549-I/SL　5個", page)
            self.assertNotIn("PDB1", page.partition("</header>")[0])
            self.assertNotIn("PDB1/", page)
            self.assertNotIn("合算と単独", page)
            for term in ("TPSMB64A-L", "top, 5 placements", "MCP6549-I/SL", "C640923", "bottom, 5 placements",
                         "No purchases or substitutions", "Global Sourcing"):
                self.assertIn(term, focus)
            for term in ("5個", "原産国", "購入証明", "有償", "64AAL"):
                self.assertIn(term, jp)
            for term in ("Tokoguma", "PWR1", "PDB1", "D2,", "C626822", "MCP6549T", "R112", "Gerber", "http"):
                self.assertNotIn(term, focus + jp)
            other = {row["MPN"] for row in jlc.rows(folder / "plan.csv")} - {"TPSMB64A-L", "MCP6549-I/SL"}
            self.assertFalse(any(other_mpn in focus for other_mpn in other))
            self.stock["C640923"]["stock"] = 5
            stocked = Path(d) / "enough"
            sourcing.write_quote(stocked, self.calc(5, 0), counts)
            note = sourcing.pwr1_guide(self.calc(5, 0))
            self.assertIn("掲載数内", note)
            self.assertNotIn("Global Sourcing", note)
            self.assertNotIn("MCP6549", (stocked / "pwr1-en.txt").read_text())
            self.assertNotIn("MCP6549", (stocked / "digikey.csv").read_text())

    def test_stock_update_fails_on_partial_or_unrelated_data(self):
        old = self.stock["C1710"]
        code, mpn, brand = (old[k] for k in ("code", "mpn", "brand"))
        info = {
            "componentCode": code,
            "componentBrandEn": brand,
            "componentModelEn": mpn,
            "componentLibraryType": "base",
            "overseasStockCount": 12,
        }
        product = {
            "@type": "Product",
            "sku": code,
            "mpn": mpn,
            "brand": {"name": brand},
            "offers": {"availability": "https://schema.org/InStock"},
        }

        def page(details, schema=product):
            main = '<script type="application/ld+json">' + json.dumps(schema) + "</script>"
            data = json.dumps([{"componentInfo": item} for item in details], separators=(",", ":"))
            return main + "".join(
                "<script>self.__next_f.push(" + json.dumps([1, chunk], separators=(",", ":")) + ")</script>"
                for chunk in (data[:23], data[23:])
            )

        unrelated = info | {"componentCode": "C9999", "overseasStockCount": 200}
        value = page([unrelated, info, info])
        self.assertEqual(catalogue.extract(value, old), 12)
        zero = info | {"overseasStockCount": 0}
        self.assertEqual(
            catalogue.extract(
                page([zero], product | {"offers": {"availability": "https://schema.org/OutOfStock"}}), old
            ),
            0,
        )
        for broken in (
            page([zero]),
            page([info, zero]),
            page([unrelated]),
            value + value,
            page([info], product | {"mpn": "UNRELATED"}),
            page([info | {"componentLibraryType": "expand"}]),
            page([info | {"overseasStockCount": None}]),
            page([info | {"componentBrandEn": "wrong"}]),
        ):
            with self.assertRaises(ValueError):
                catalogue.extract(broken, old)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "new.csv"
            with (
                patch.object(catalogue, "download", side_effect=[value, ""]),
                patch.object(catalogue.time, "sleep"),
                patch("builtins.print"),
                self.assertRaises(ValueError),
            ):
                catalogue.refresh(out)
            self.assertFalse(out.exists())

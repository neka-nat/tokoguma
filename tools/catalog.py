"""Assemble a read-only parts and assembly catalog from the staged public release."""

import csv
import json
import re
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
from urllib.parse import urlsplit

from tokoguma.onboard import boards, pdb1, placements

SCHEMA = "tokoguma.catalog/1"
CAD = Path("out/main")
DOC = Path("docs/main")
CONFIG = Path("tools/catalog")


def require(value, message):
    if not value:
        raise ValueError(message)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        fields = reader.fieldnames
        require(fields and len(fields) == len(set(fields)), f"{path}: invalid columns")
        result = list(reader)
        require(
            result and all(None not in r and None not in r.values() for r in result), f"{path}: invalid rows"
        )
        return result


def keyed(items, field="id"):
    result = {}
    for r in items:
        key = r[field]
        require(key and key.strip() == key and key not in result, f"duplicate or empty {field}: {key}")
        result[key] = r
    return result


def asset(root, path):
    """Only link to files inside the staged inventory."""
    path = Path(path)
    require(not path.is_absolute() and ".." not in path.parts, path)
    file = root / path
    require(file.is_file() and file.resolve() == file.absolute(), f"missing asset: {path}")
    return path.as_posix()


def https(url):
    parsed = urlsplit(url)
    require(
        url.startswith("https://")
        and parsed.hostname
        and parsed.username is None
        and not re.search(r"[\s\\\x00-\x1f]", url),
        f"invalid reference: {url}",
    )
    return parsed.hostname.removeprefix("www.")


def link(kind, label, url, note):
    https(url)
    require(kind in ("販売候補", "型番選択", "メーカー資料", "実装候補") and label and note, label)
    return {"kind": kind, "label": label, "url": url, "note": note}


def references(root):
    anchors = defaultdict(set)
    for name in ("parts", "assembly", "battery"):
        text = (root / DOC / f"{name}.md").read_text(encoding="utf-8")
        for title, url in re.findall(r"\[([^\[\]]+)\]\((https://[^)]+)\)", text):
            anchors[title].add(url)
    links = defaultdict(list)
    for r in rows(root / CONFIG / "links.csv"):
        code, url = r["id"], r["urlOrHeading"]
        if not url.startswith("https://"):
            require(len(anchors[url]) == 1, f"{code}: missing or ambiguous source link {url}")
            url = next(iter(anchors[url]))
        require(all(x["url"] != url for x in links[code]), f"{code}: duplicate link")
        links[code].append(link(r["kind"], r["label"], url, r["note"]))
    return links


def leg_stock(root):
    """Purchase units per BOM unit for a loose leg. Trial and jig extras stay separate."""
    stock = keyed(rows(root / CONFIG / "leg-stock.csv"))
    for key, r in stock.items():
        factors = {}
        for pair in r["source"].split():
            code, count = pair.split(":")
            require(code and code not in factors and int(count) > 0, f"{key}: invalid source factor")
            factors[code] = int(count)
        r["source"] = factors
        r["pack"], r["extra"] = int(r["pack"]), int(r["extra"])
        require(r["pack"] >= 0 and r["extra"] >= 0 and (factors or r["extra"]), key)
        require(r["route"] in ("販売候補", "要照合", "寸法指定", "メーカー資料"), key)
        for field in ("name", "unit", "supplier", "code", "note", "usage", "group"):
            require(r[field].strip(), f"{key}: empty {field}")
        https(r["url"])
        for field in ("reference", "contact"):
            if r[field]:
                https(r[field])
            else:
                del r[field]
        if r["supplier"] == "モノタロウ":
            code = r["code"]
            require(
                re.fullmatch(r"[0-9]{8}", code)
                and (
                    r["url"] == f"https://www.monotaro.com/p/{code[:4]}/{code[4:]}/"
                    or (
                        r["route"] == "要照合"
                        and re.fullmatch(r"https://www\.monotaro\.com/g/[0-9]+/", r["url"])
                    )
                ),
                f"{key}: supplier code",
            )
    return list(stock.values())


def section(text, heading):
    sections = re.split(r"^#{2,3} +([^\n]+)\n", text, flags=re.MULTILINE)
    matches = [s for title, s in zip(sections[1::2], sections[2::2], strict=True) if title == heading]
    require(len(matches) == 1 and matches[0].strip(), f"missing or duplicate heading: {heading}")
    return matches[0].strip()


def points(text):
    def plain(line):
        return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line).replace("**", "").replace("`", "")

    items = []
    for line in text.splitlines():
        if re.match(r"^\d+\. ", line):
            items.append(plain(re.sub(r"^\d+\. ", "", line)))
        elif line.startswith("   ") and items and line.strip():
            items[-1] += "\n" + plain(line.strip())
    if not items:
        items = [plain(s) for s in text.splitlines() if s.strip() and not s.startswith(("<", "!", "[", "|"))]
    require(items and all("![" not in s for s in items), "empty or invalid assembly step")
    return items


def steps(root, inspection, pages):
    result = keyed(rows(root / CONFIG / "steps.csv"))
    for n, (key, r) in enumerate(result.items(), 1):
        doc = r.pop("document")
        require(re.fullmatch(r"[a-z-]+", doc) and r["title"].strip(), key)
        source = asset(root, DOC / f"{doc}.md")
        text = (root / source).read_text(encoding="utf-8")
        heading = r.pop("heading")
        content = section(text, heading)
        picture = r["diagram"]
        if picture:
            require(re.fullmatch(r"[\w-]+\.png", picture) and f"img/{picture}" in text, f"{key}: diagram")
            picture = asset(root, DOC / "img" / picture)
        pdf = re.fullmatch(r"([\w-]+)\.pdf(?:#page=([1-9]\d*))?", r["pdf"])
        require(pdf and 0 < int(pdf[2] or 1) <= pages.get(pdf[1], 0), f"{key}: PDF page")
        if pdf[1] == "leg-assembly":
            require(f"img/{r['diagram']})]({r['pdf']})" in content, f"{key}: wrong illustration")
        r["pdf"] = asset(root, DOC / (pdf[1] + ".pdf")) + (f"#page={pdf[2]}" if pdf[2] else "")
        checks = r.pop("inspection").split()
        require(
            checks and set(checks) <= inspection and len(set(checks)) == len(checks), f"{key}: inspection"
        )
        r.update(
            number=n if key != "wire" else None,
            source=source,
            sourceAnchor=heading,
            diagram=picture or None,
            points=points(content),
            inspectionIds=checks,
            focusIds=[],
        )
    return result


def parts(root, inspection, stock):
    annotations = keyed(rows(root / CONFIG / "parts.csv"))
    made = keyed(rows(root / DOC / "parts.csv"), "name")
    buy = keyed(rows(root / DOC / "purchases.csv"))
    plates = keyed(rows(root / DOC / "a1-mini.csv"), "name")
    require(not made.keys() & buy.keys() and made.keys() | buy.keys() == annotations.keys(), "part names")
    links = references(root)
    linked = set(links) | {code for item in stock for code in item["source"]}
    require(linked <= buy.keys(), "link without a purchase line")
    for key, a in annotations.items():
        require(a["name"].strip() and a["unit"].strip(), f"{key}: empty name or unit")
        require(not a["inspection"] or a["inspection"] in inspection, f"{key}: inspection")
        require(bool(a["bomOnlyStep"]) == (key in placements.BOM_ONLY), f"{key}: BOM-only step")
        if key in linked or a["linkedSpec"]:
            require(a["linkedSpec"] and a["linkedSpec"] == buy[key]["spec"], f"{key}: review sourcing links")
        files = []
        item = {
            "id": key,
            "name": a["name"],
            "unit": a["unit"],
            "check": a["inspection"] or None,
            "links": links.get(key, []),
        }
        if key in made:
            row = made[key]
            files.append(CAD / f"step/parts/{key}.step")
            if row["process"] == "print":
                files.append(CAD / f"stl/{key}.stl")
                require(plates[key]["qty"] == row["qty"], f"{key}: plate count")
            elif key in ("M01", "M02", "M03"):
                files.append(DOC / "machining.csv")
            else:
                require(row["process"] == "cut", key)
                files.append(CAD / f"dxf/{key}.dxf")
            item.update(
                kind=row["process"],
                spec=row["material"],
                note=row["note"],
                plate=plates.get(key),
                dims=[float(row[axis + "_mm"]) for axis in "xyz"],
            )
        else:
            row = buy[key]
            if stock_ids := [entry["id"] for entry in stock if key in entry["source"]]:
                item["stockIds"] = stock_ids
            if key == "hfs":
                files.append(CAD / f"step/purchased/{row['spec'].split()[-1]}.step")
            if key == "tie_rod":
                files.extend([CAD / "tooling/step/parts/J02.step", CAD / "tooling/dxf/J02.dxf"])
            if a["bomOnlyStep"]:
                item["guide"] = a["bomOnlyStep"]
            if key in boards.REVISIONS:
                files.extend(
                    [
                        CAD / f"{key}/{key}-assembly.html",
                        Path(f"electronics/{key}/bom.csv"),
                        Path(f"electronics/{key}/{key}.pdf"),
                    ]
                )
            item.update(
                kind="board" if key in boards.REVISIONS else "buy", spec=row["spec"], note=row["review"]
            )
        if key in ("hfs", "slot5", "join_fix", "body_half"):
            files.append(DOC / "frame_slots.csv")
        item.update(qty=int(row["qty"]), files=[asset(root, p) for p in files])
        require(item["qty"] > 0, key)
        yield item


def board_links(row):
    urls = []
    code = row["jlcpcb"]
    status = row["jlc_class"]
    require(
        (status == "Check" and not code) or (status in ("Basic", "Extended") and re.fullmatch(r"C\d+", code)),
        f"JLCPCB: {status} {code}",
    )
    src = row.get("source", row.get("reference"))
    if src:
        host = https(src)
        kind = "メーカー資料"
        if host == "jlcpcb.com":
            require(code and urlsplit(src).path == f"/partdetail/{code}", f"JLCPCB: wrong link for {code}")
            kind = "実装候補"
        elif host in ("digikey.jp", "digikey.com", "lcsc.com"):
            kind = "販売候補"
        urls.append(link(kind, host, src, "BOM 記載の参照先"))
    if code and not any(r["kind"] == "実装候補" for r in urls):
        urls.append(
            link(
                "実装候補",
                "JLCPCB",
                f"https://jlcpcb.com/partdetail/{code}",
                code + " ・ 実装可否は見積時に照合",
            )
        )
    return urls


def components(root, part):
    """Board BOM quantities are per board. Each reference has one fitted occurrence."""
    name = part["id"]
    folder = root / "electronics" / name
    revision = boards.revision(folder, name)
    require(part["spec"].startswith(f"{name} Rev {revision} "), f"{name} BOM revision")
    drawing = (root / CAD / name / f"{name}-assembly.html").read_text(encoding="utf-8")
    drawn = keyed(boards.drawing_parts(drawing, name, revision), "ref")
    fitted = set()
    for r in rows(folder / "bom.csv"):
        if r.get("scope", "fit") != "fit" or r.get("type", "SMD") not in ("SMD", "THT"):
            continue
        refs = r.get("ref", r.get("refs")).split()
        require(len(refs) == int(r["qty"]) > 0 and r["mpn"], f"{name}: {refs}")
        for ref in refs:
            code = name + "/" + ref
            require(ref not in fitted and ref in drawn, f"{code}: duplicate or missing reference")
            fitted.add(ref)
            view = drawn[ref]
            require(all(view[k] == r[k] for k in ("mpn", "manufacturer")), f"{code}: drawing vs BOM")
            if name == "PWR1":
                require(view["value"] == r["value"], f"{code}: drawing vs BOM value")
                require(view["package"] == r["footprint"].split(":")[-1], f"{code}: drawing vs BOM footprint")
            require(type(view.get("through")) is bool, f"{code}: missing mounting type")
            mount = "THT" if view["through"] else "SMD"
            require(r.get("type", mount) == mount, f"{code}: mounting type")
            side = view.get("side")
            require(side in ("F", "B"), code)
            yield {
                "id": code,
                "kind": "component",
                "name": ref,
                "board": name,
                "mpn": r["mpn"],
                "value": view["value"],
                "package": view["package"],
                "spec": r["manufacturer"],
                "qty": 1,
                "unit": "個",
                "groupQty": len(refs),
                "refs": refs,
                "mount": mount,
                "side": "Top" if side == "F" else "Bottom",
                "note": r.get("notes", r.get("note")),
                "status": r["jlc_class"],
                "jlc": r["jlcpcb"],
                "links": board_links(r),
                "files": part["files"],
            }
    require(fitted == {ref for ref, item in drawn.items() if item["mpn"]}, f"{name}: fitted parts vs drawing")


def routes(root):
    ends = defaultdict(list)
    for r in rows(root / DOC / "terminations.csv"):
        require(int(r["wire"]) == len(ends[r["route"]]) + 1, f"terminal order: {r['route']}")
        ends[r["route"]].append([r["signal"], r["source"], r["dest"], r["awg"]])
    wires = keyed(rows(root / DOC / "wire_stock.csv"), "route")
    require(
        wires.keys() == ends.keys() == {r["route"] for r in rows(root / CAD / "bom/routes.csv")},
        "route definitions",
    )
    for k, w in wires.items():
        require(w["awg_per_wire"].split() == [e[3] for e in ends[k]], f"{k}: wire gauges")
        longest, extra = float(w["max_mm"]), int(w["extra_mm"])
        expected = pdb1.W13_LEAD_MM if k == "W13" else 5 * ceil((longest + extra) / 5)
        require(
            0 < float(w["min_mm"]) <= longest and extra >= 0 and int(w["stock_mm"]) == expected
            and (k != "W13" or longest + extra <= expected - pdb1.W13_TOL_MM),
            f"{k}: stock length",
        )
        note = "導体1本あたりの見積もりです。中心線に仮の予長を含みます。曲げと引留めを現物で照合します。"
        if k == "W10_pack":
            note = "メーカーで端末処理した完成品を使います。電池側は切断しません。表示長は仮予長を含む材料見積もりです。"
        if k == "W13":
            note = "赤・黒各150±5 mmで仮切りし、曲げと引留めを確認してから両端を仕上げます。"
        if k == "W14_USB":
            note = "両端のプラグを除いた完成ケーブルの参考長です。曲げと端子への負担を現物で照合します。"
        yield {
            "id": "wire/" + k,
            "name": k,
            "kind": "route",
            "qty": 1,
            "unit": "経路",
            "spec": w["from"] + " → " + w["to"],
            "start": w["from"],
            "end": w["to"],
            "ends": ends[k],
            "mm": w["stock_mm"],
            "maxMm": longest,
            "extraMm": extra,
            "note": note,
            "awg": w["awg_per_wire"],
            "files": [asset(root, DOC / name) for name in ("wire_stock.csv", "terminations.csv")],
            "check": "M14",
            "links": [],
        }


def read_index(root, audited):
    path = root / CAD / placements.INDEX
    require(placements.digest(path) == audited, "placement index changed since audit")
    data = json.loads(path.read_text(encoding="utf-8"))
    require(data["schema"] == placements.SCHEMA and data["hardware"] == "UNTESTED", "placement schema")
    require(data["revisions"] == boards.REVISIONS, "CAD board revisions")
    require(data["bomOnly"] == sorted(placements.BOM_ONLY), "BOM-only inventory")
    require(
        data["sha256"] == {p: placements.digest(root / CAD / p) for p in placements.INPUTS},
        "CAD or BOM changed since audit",
    )
    return data


def check_legs(items):
    # Independent of LEG_CFG. The rear bulkhead is turned, while both left shanks are L.
    reference = None
    for name, yoke, shank, hip in (
        ("FL", "L", "L", "front_1"),
        ("FR", "R", "R", "front_-1"),
        ("RL", "R", "L", "rear_-1"),
        ("RR", "L", "R", "rear_1"),
    ):
        for key, side in (("yoke_in", yoke), ("shank", shank)):
            require(items[f"{name}/{key}"]["partIds"] == [f"{key}_{side}"], f"{name}: wrong {key} hand")
        layout = {}
        for key in ("shoe", "M3", "M4"):
            mount = items[f"frame/{hip}_HAA_{key}"]
            require(mount["leg"] == name, f"{name}: wrong hip")
            layout["HAA_" + key] = mount["quantities"]
        for row in items.values():
            if row["scope"] == name:
                require(row["leg"] == name, f"{name}: wrong leg")
                key = row["id"].split("/", 1)[1]
                layout[key] = {
                    key if key in ("yoke_in", "shank") else part: qty
                    for part, qty in row["quantities"].items()
                }
        if reference is None:
            reference = layout
        require(layout == reference, f"{name}: asymmetric leg quantities")


def leg_focus(target, candidates):
    """Find the equivalent placement even when the hip is on a rotated bulkhead."""
    if target["scope"] == "frame":
        matches = (r for r in candidates if r["scope"] == "frame" and r["partIds"] == target["partIds"])
    else:
        key = target["id"].split("/", 1)[1]
        matches = (r for r in candidates if r.get("leg") and r["id"] == f"{r['leg']}/{key}")
    by_leg = keyed(matches, "leg")
    require(by_leg.keys() == {"FL", "FR", "RL", "RR"}, f"{target['id']}: missing leg focus")
    return {leg: item["id"] for leg, item in by_leg.items()}


def connect(index, catalog, scopes, guides, stock):
    items = keyed(index["occurrences"])
    require(scopes.keys() == {r["scope"] for r in items.values()}, "scope inventory")
    check_legs(items)
    for n in range(1, 5):
        plug = f"electronics/XT{n}_M"
        require(items[plug].get("pairedWith") == f"power/XT{n}_F", f"{plug}: wrong feed pair")
    for key in ("start", "reset"):
        switch = items[f"cover/{key}"]
        require(switch["partIds"] == [key, "button", "ring"], f"{key}: wrong cap or switch hardware")
    placements.quantities(
        items.values(), Counter({k: p["qty"] for k, p in catalog.items() if k not in placements.BOM_ONLY})
    )
    for ident, row in items.items():
        codes = row["partIds"]
        require(ident.startswith(row["scope"] + "/") and row["geometry"], f"{ident}: invalid geometry")
        require(set(codes) <= catalog.keys(), f"{ident}: unknown part")
        if row["kind"] == "component":
            part = catalog[codes[0]]
            require(codes == [ident.split("/", 1)[1]] and part["kind"] == "component", ident)
            require(row["side"] == {"Top": "F", "Bottom": "B"}[part["side"]], f"{ident}: wrong side")
        if row["kind"] == "part":
            row["kind"] = "set" if len(codes) > 1 else catalog[codes[0]]["kind"]
        require(row["stepIds"] and set(row["stepIds"]) <= guides.keys(), f"{ident}: unknown step")
        for step in row["stepIds"]:
            guides[step]["focusIds"].append(ident)
    for key, step in guides.items():
        focus = step["defaultFocusId"]
        require(focus in step["focusIds"] and items[focus]["stepIds"][0] == key, f"{key}: default focus")
        target = items[focus]
        step["scope"] = target["scope"]
        if target.get("leg"):
            step["focusByLeg"] = leg_focus(target, (items[k] for k in step["focusIds"]))
    for code in placements.BOM_ONLY:
        require(catalog[code]["guide"] in guides, f"{code}: unknown step")
    sources = {code for r in stock for code in r["source"]}
    for leg in ("FL", "FR", "RL", "RR"):
        needs = Counter()
        for row in items.values():
            if row["scope"] == leg:
                needs.update(row["quantities"])
        require({k for k in needs if catalog[k]["kind"] == "buy"} == sources, f"{leg}: stock inventory")
        for r in stock:
            qty = sum(needs[k] * count for k, count in r["source"].items())
            r.setdefault("perLeg", {})[leg] = qty


def build(root, audited, pages):
    """Read the staged files only. All relative paths start at the archive root."""
    from tools import wiring

    index = read_index(root, audited)
    inspection = set(keyed(rows(root / DOC / "inspection.csv"), "番号"))
    scopes = {k: v["name"] for k, v in keyed(rows(root / CONFIG / "scopes.csv")).items()}
    require(all(scopes.values()), "empty scope label")
    guides = steps(root, inspection, pages)
    stock = leg_stock(root)
    lines = list(parts(root, inspection, stock))
    for part in lines.copy():
        if part["kind"] == "board":
            lines.extend(components(root, part))
    lines.extend(routes(root))
    catalog = keyed(lines)
    connect(index, catalog, scopes, guides, stock)
    supply = catalog["wire/W13"]
    supply["pinEstimatesMm"] = wiring.w13_estimates(supply, rows(root / CAD / "analysis/W13_pins.csv"))
    return {
        "schema": SCHEMA,
        "hardware": "UNTESTED",
        "cplChecked": False,
        "revisions": boards.REVISIONS,
        "model": asset(root, CAD / "glb/robot.glb"),
        "modelSha256": index["sha256"]["glb/robot.glb"],
        "placementsSha256": audited,
        "inspections": asset(root, DOC / "inspection.csv"),
        "scopes": scopes,
        "occurrences": index["occurrences"],
        "bomOnly": index["bomOnly"],
        "parts": lines,
        "steps": list(guides.values()),
        "legStock": stock,
        "wiring": wiring.build(root, catalog, {o["id"] for o in index["occurrences"]}),
    }

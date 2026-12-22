"""Link the left-front workbench, worksheets and measurement fields to the staged CAD."""

import csv
import hashlib
import json
from io import StringIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from tools.catalog import CAD, DOC, asset, keyed, require, rows

from .fl_mesh import LEGFILE, expand, jig_mesh, meshes, print_mesh
from .fl_steps import FAB, PRINT, operations, records
from .fl_stock import stock

SHEET = "output/pdf/tokoguma-FL-workbook.pdf"
PROJECT = CAD / "tooling/tokoguma-FL-A1-mini.3mf"
ESTIMATES = CAD / "tooling/bom/FL-print.csv"


def table(rows):
    s = StringIO(newline="")
    csv.writer(s, lineterminator="\r\n").writerows(rows)
    return s.getvalue().encode("utf-8-sig")


def plates(root):
    """Check the six-plate project against both its slice report and the public 13-plate project."""
    estimates = rows(root / ESTIMATES)
    full = rows(root / DOC / "a1-mini.csv")
    digest = hashlib.sha256((root / PROJECT).read_bytes()).hexdigest()
    require([r["name"] for r in estimates] == list(PRINT), "FL plate order")
    with ZipFile(root / PROJECT) as leg, ZipFile(root / CAD / "tokoguma-a1-mini.3mf") as main:
        scene = ET.fromstring(leg.read("3D/3dmodel.model"))
        studio = scene.find("{*}metadata[@name='Application']").text
        config = ET.fromstring(leg.read("Metadata/model_settings.config"))
        boards = config.findall("plate")
        require(
            len(boards) == len(scene.findall(".//{*}item")) == len(config.findall("object")) == len(PRINT),
            "FL plate count",
        )
        settings = "Metadata/project_settings.config"
        require(leg.read(settings) == main.read(settings), "FL print settings")
        output = {}
        for n, (record, plate) in enumerate(zip(estimates, boards, strict=True), 1):
            key = record["name"]
            folder = CAD / "tooling" if key.startswith("J") else CAD
            original = (root / folder / "stl" / f"{key}.stl").read_bytes()
            require(record.pop("project_sha256", None) == digest, f"{key}: stale FL project")
            require(
                record.pop("stl_sha256", None) == hashlib.sha256(original).hexdigest(), f"{key}: stale STL"
            )
            for field in ("name", "plate", "support_on_bed", "walls"):
                require(full[n - 1][field] == record[field], f"{key} {field}")
            job = {
                k: v if k == "name" else (float(v) if k in ("first_layer_edge_mm", "g_each") else int(v))
                for k, v in record.items()
            }
            require(
                job["plate"] == n
                and job["qty"] == 1
                and job["g_each"] > 0
                and job["minutes_each"] > 0
                and job["first_layer_edge_mm"] >= 1,
                f"{key} estimates",
            )
            values = {el.get("key"): el.get("value") for el in plate.findall("metadata")}
            require(values["plater_id"] == str(n) and values["plater_name"] == key + " x1", key)
            (instance,) = plate.findall("model_instance")
            oid = instance.find("metadata[@key='object_id']").get("value")
            obj = config.find(f"object[@id='{oid}']")
            require(obj.find("metadata[@key='name']").get("value") == key + ".stl", key + " part")
            (item,) = scene.findall(f".//{{*}}item[@objectid='{oid}']")
            require(item.get("printable") == "1" and not values.get("gcode_file"), key + " project")
            transform = [float(v) for v in item.get("transform").split()]
            require(
                transform
                == [1, 0, 0, 0, 1, 0, 0, 0, 1, 90 + 216 * ((n - 1) % 3), 90 - 216 * ((n - 1) // 3), 0],
                key + " position",
            )
            mesh = f"3D/Objects/object_{n}.model"
            (component,) = scene.findall(f".//{{*}}object[@id='{oid}']/{{*}}components/{{*}}component")
            require(
                component.get("{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}path")
                == "/" + mesh
                and leg.read(mesh) == main.read(mesh),
                key + " print mesh",
            )
            output[key] = job, leg.read(f"Metadata/plate_{n}.png")
    return studio, output, digest


def bench(root, public, meta, font):
    from .workbook import workbook

    files = {}
    links = {}

    def register(path, name=None, raw=None):
        if raw is None:
            dest = asset(root, path)
        else:
            dest = "FL/" + path
            require(dest not in files, "duplicate FL file " + dest)
            files[dest] = raw
        if name:
            require(name not in links, "duplicate resource " + name)
            links[name] = dest
        return dest

    for p in ["LICENSE", "LICENSES/CC-BY-4.0.txt", "LICENSES/CERN-OHL-P-2.0.txt", "LICENSES/MIT.txt"]:
        register(p, p)
    for key in ("leg-assembly", "fit", "inspection"):
        register("docs/main/" + key + ".pdf", key)
    for p in range(1, 7):
        register(f"docs/main/img/leg-{p:02d}.png", f"diagram{p}")
    register("docs/main/img/stack.svg", "stack")
    register("docs/main/machining.csv", "holes")
    register(LEGFILE, "leg-glb")
    register("out/main/step/leg_module_left.step", "leg-step")
    for code, path in [
        ("part-bom", "docs/main/parts.csv"),
        ("buy-bom", "docs/main/purchases.csv"),
        ("original-inspection", "docs/main/inspection.csv"),
        ("tool-bom", "out/main/tooling/bom/parts.csv"),
    ]:
        register(path, code)
    ordinary, objects, packed = meshes(root, meta, public)
    shopping, needs, lines, frame = stock(public, ordinary)
    steps = operations(meta["guides"], shopping, ordinary)
    for g in steps:
        g["parts"] = expand(g["parts"])
        for op in g["tasks"]:
            op["group"] = expand(op["group"])
            op["pick"] = expand([op["pick"]])[0]
            require(op["pick"] in op["group"], "instruction target " + op["id"])
    for item in shopping:
        item["picks"] = [
            k
            for k in expand(item["picks"])
            if next((o.get("stock", item["id"]) for o in objects if o["id"] == k), item["id"]) == item["id"]
        ]
        if item["id"] in ("pin", "hfe", "kfe", "m4w"):
            item["picks"] = [k for k in item["picks"] if ("_pin" in k) == (item["id"] == "pin")]
        require(item["picks"], item["id"] + " picks")
    for o in objects:
        o["stockIds"] = [v["id"] for v in shopping if o["id"] in v["picks"]]
    tools = keyed(rows(root / "out/main/tooling/bom/parts.csv"), "name")
    models = keyed(rows(root / "docs/main/parts.csv"), "name")
    hardware = keyed(rows(root / "docs/main/purchases.csv"), "id")
    for k in needs:
        c = meta["catalog"][k]
        record = hardware[k] if k in hardware else models[k]
        require(
            c["qty"] == int(record["qty"]) and c["spec"] == record.get("spec", record.get("material")),
            k + " item",
        )
    made = models | tools
    assembly = keyed(rows(root / "docs/main/inspection.csv"), "番号")
    insp = records(assembly)
    studio, jobs, project_hash = plates(root)
    register(PROJECT, "project")
    register(ESTIMATES, "print-list")
    print_cards = []
    fab_cards = []
    files_by_part = {}
    for k in [*PRINT, *FAB]:
        info = made[k]
        dims = [float(info[a + "_mm"]) for a in "xyz"]
        require(int(info["qty"]) >= 1 and (needs.get(k) == 1 or k in ("J02", "J03", "J04")), k)
        stem = "out/main/" + ("tooling/" if k.startswith("J") else "")
        files_by_part[k] = [k + ".step"]
        register(stem + "step/parts/" + k + ".step", k + ".step")
        if k in ["J02", "M04"]:
            register(stem + "dxf/" + k + ".dxf", k + ".dxf")
            files_by_part[k].append(k + ".dxf")
        pick = k if k.startswith("J") else lines[k][0]
        fields = {
            "id": k,
            "dims": [round(d, 2) for d in dims],
            "pick": pick,
            "material": info["material"],
            "files": files_by_part[k],
        }
        if k in PRINT:
            t, details = PRINT[k]
            stl = stem + "stl/" + k + ".stl"
            register(stl, k + ".stl")
            files_by_part[k].append(k + ".stl")
            ob = print_mesh(k, t, (root / stl).read_bytes(), packed, dims)
            ob["stockIds"] = []
            objects.append(ob)
            plate, image = jobs[k]
            print_cards.append(
                dict(
                    **fields,
                    title=t,
                    notes=details,
                    bed=ob["id"],
                    job=plate,
                    thumb=register(f"plate-{plate['plate']:02d}.png", None, image),
                )
            )
        else:
            t, details, fit = FAB[k]
            if k == "J02":
                objects.append(jig_mesh((root / CAD / "tooling/glb/J02.glb").read_bytes(), packed, dims))
            if k in ("M01", "M02", "M03"):
                files_by_part[k].append("holes")
            fab_cards.append(dict(**fields, title=t, notes=details, fit=fit))
    machine = rows(root / "docs/main/machining.csv")
    require(len(machine) == 32 and {row["part"] for row in machine} == {"M01", "M02", "M03"}, "machining")
    require(len({o["id"] for o in objects}) == len(objects) == 52, "leg and standalone models")
    require(len([o for o in objects if "pin" in o]) == 6, "pin groups")
    leg = [o for o in objects if o["id"].startswith("FL/")]
    require(all(bool(o["stockIds"]) or o["kind"] in ("print", "cut") for o in leg), "stock")
    require(
        {k for g in steps for t in g["tasks"] for k in t["group"]} == {o["id"] for o in leg},
        "operations",
    )
    require(all(i["pick"] in {o["id"] for o in objects} for i in insp), "inspection target")
    record_cols = list(assembly["M01"])
    register(
        "FL-inspection.csv",
        "blank",
        table([record_cols] + [list(assembly[i["code"]].values()) for i in insp]),
    )
    buy_head = [
        "用途",
        "ID",
        "品名・仕様",
        "左前脚",
        "試験・治具",
        "必要合計",
        "単位",
        "販売単位の例",
        "区分",
        "参照先",
        "品番・注文コード",
        "リンク",
        "確認点",
        "対応する購入表ID",
        "メーカー資料・窓口",
    ]

    def order(r):
        return [
            r["usage"],
            r["id"],
            r["name"],
            r["qty"],
            r["extra"],
            r["qty"] + r["extra"],
            r["unit"],
            str(r["pack"]) + r["unit"] if r["pack"] else "要確認",
            r["route"],
            r["supplier"],
            r["code"],
            r["url"],
            r["note"],
            " / ".join(r["source"]) or "治具 J02",
            r.get("reference", r.get("contact", "")),
        ]

    register("FL-stock.csv", "list", table([buy_head] + [order(r) for r in shopping]))
    register(
        "FL-metal.csv",
        "metal-list",
        table(
            [["品番", "用途", "数量", "単位", "設計材質", "照合点"]]
            + [
                [i["id"], i["title"], 1, "枚" if i["id"] == "M04" else "個", i["material"], i["notes"]]
                for i in fab_cards
            ]
        ),
    )
    register(
        "FL-bom.csv",
        "bill",
        table(
            [
                [
                    "区分",
                    "ID",
                    "名称",
                    "仕様・材質",
                    "脚単体",
                    "胴体取付時の追加",
                    "機体全体",
                    "設計の確認点",
                ]
            ]
            + [
                [
                    meta["catalog"][k]["kind"],
                    k,
                    meta["catalog"][k]["name"],
                    meta["catalog"][k]["spec"],
                    needs.get(k, 0),
                    frame.get(k, 0),
                    meta["catalog"][k]["qty"],
                    meta["catalog"][k]["note"],
                ]
                for k in [*needs, "HAA_lock"]
            ]
        ),
    )
    links["paper"] = SHEET
    compact = {k: {j: meta["catalog"][k][j] for j in ("name", "kind", "qty", "spec", "note")} for k in needs}
    data = {
        "version": "fl-1",
        "studio": studio,
        "stock": shopping,
        "needs": needs,
        "frame": frame,
        "catalog": compact,
        "objects": objects,
        "steps": steps,
        "tests": insp,
        "headers": record_cols,
        "orderHeader": buy_head,
        "orderRows": [order(i) for i in shopping],
        "print": print_cards,
        "metal": fab_cards,
        "holes": machine,
        "links": links,
        "plateHash": project_hash,
    }
    # Records belong to the exact leg geometry, instructions, construction stock
    # and print job. Changes to unrelated boards or site paths must not reset work.
    signature = {k: v for k, v in data.items() if k != "links"}
    h = hashlib.sha256(
        json.dumps(signature, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    )
    h.update(packed)
    data["edition"] = h.hexdigest()
    files[SHEET] = workbook(files, data, font)
    return data, packed, files

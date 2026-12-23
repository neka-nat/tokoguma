# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "beautifulsoup4==4.15.0", "markdown-it-py==4.3.0", "pypdf==7.3.1", "reportlab==5.1.3",
#   "numpy==2.5.4; python_version >= '3.12'", "numpy==2.4.4; python_version < '3.12'",
# ]
# ///
"""Build a static site, offline CAD kit and source ZIP. No network upload."""

import argparse
import base64
import csv
import gzip
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zlib
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DOC = Path("docs/main")
CAD = Path("out/main")
CATALOG = Path("catalog.json")
SHELL = DOC / "shell.html"
FONT = Path("/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf")
SUMS = Path("SHA256SUMS")
GUIDE = Path("guide.html")
INDEX = Path("index.html")
WEB = "web"
PAGES_URL = "https://neka-nat.github.io/tokoguma/"
GUIDES = {
    Path("README.md"): ("about", "概要"),
    DOC / "safety.md": ("safety", "安全"),
    DOC / "parts.md": ("parts", "調達"),
    DOC / "printing.md": ("printing", "造形"),
    DOC / "frame.md": ("body", "胴体"),
    DOC / "assembly.md": ("assembly", "全体の組立"),
    DOC / "power.md": ("power", "電源と回生"),
    DOC / "simulation.md": ("simulation", "回路シミュレーション"),
    DOC / "battery.md": ("battery", "電池"),
    Path("electronics/PWR1/README.md"): ("pwr1", "PWR1"),
    Path("electronics/PDB1/README.md"): ("pdb1", "PDB1"),
    Path("docs/development.md"): ("development", "設計と再生成"),
}
MODELS = {
    "機体 STEP": "step/tokoguma_assembly.step",
    "機体 GLB": "glb/robot.glb",
    "胴体 STEP": "step/body.step",
    "胴体 GLB": "glb/body.glb",
    "胴体分解 GLB": "glb/chassis_exploded.glb",
    "主骨格 STEP": "step/skeleton.step",
    "主骨格 GLB": "glb/skeleton.glb",
    "左前脚 STEP": "step/leg_module_left.step",
    "トレーと電池 STEP": "step/cassette.step",
    "PWR1 STEP": "step/pwr1_module.step",
    "PDB1 STEP": "step/pdb1_module.step",
}
BOARD_VIEWS = {
    "PWR1 実装照合図": "PWR1/PWR1-assembly.html",
    "PWR1 各層図": "PWR1/layers.pdf",
    "PDB1 実装照合図": "PDB1/PDB1-assembly.html",
}
PAGES = {"fit": 14, "inspection": 6, "wiring": 9, "leg-assembly": 7}
LOCAL_PATH = re.compile(rb"(?:/(?:home|Users|tmp)/|[A-Za-z]:[\\/]Users[\\/]|\.internal[/\\])")
LOCAL_SUFFIXES = (".zip", ".log", ".pyc", ".kicad_prl", ".gcode", ".bak", "-bak", "~")


def require(ok, label):
    if not ok:
        raise ValueError(f"Missing or inconsistent public data: {label}")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def schematic_pages(path):
    """KiCad can change PDF creation metadata without changing the drawing."""
    from pypdf import PdfReader

    return [
        (tuple(page.mediabox), page.rotation, hashlib.sha256(page.get_contents().get_data()).digest())
        for page in PdfReader(path).pages
    ]


def public_path(name):
    """Reject private directories and local editing files, even if listed explicitly."""
    path = Path(name)
    return (
        bool(path.parts)
        and not path.is_absolute()
        and path.as_posix() == name
        and "\\" not in name
        and ":" not in name
        and (path.parts[0].casefold() != "out" or path.is_relative_to(CAD))
        and all(
            not p.startswith((".", "~")) and not p.casefold().endswith("-backups") and p != "__pycache__"
            for p in path.parts[:-1]
        )
        and (not path.name.startswith((".", "~")) or path.name in {".gitignore", ".gitattributes", ".python-version"})
        and not name.casefold().endswith(LOCAL_SUFFIXES)
    )


def inventory(*, source_only=False):
    """Only explicitly named files are redistributable. Do not follow links."""
    seen = set()
    for line in (ROOT / "tools/public-files.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        require(public_path(line) and line.casefold() not in seen, line)
        seen.add(line.casefold())
        path = Path(line)
        if source_only and path.is_relative_to(CAD):
            continue
        source = ROOT / path
        require(source.is_file() and source.resolve() == source and source.is_relative_to(ROOT), line)
        yield path


def validate():
    """Check the current outputs, including reports that are never copied to the ZIP."""
    from pypdf import PdfReader

    cad = ROOT / CAD
    docs = ROOT / DOC
    audit = json.loads((cad / "audit.json").read_text())
    check = json.loads((cad / "check/geometry.json").read_text())
    require(audit["status"] == "FILES_CHECKED" and audit["hardware"] == "UNTESTED", "run tokoguma audit")
    require(
        check["cad"] == "SAMPLES_ONLY"
        and check["hardware"] == "UNTESTED"
        and check["cad_cases"] > 0
        and check["distances"] > 0
        and check["failures"] == [],
        "run tokoguma check",
    )
    require(audit["frame"] == {"profile": "HFS5-2020-236-TPW", "quantity": 4, "slot_nuts": 4}, "frame")
    for directory, names in [
        (
            "bom",
            [
                "parts.csv",
                "purchases.csv",
                "wire_stock.csv",
                "terminations.csv",
                "frame_slots.csv",
                "machining.csv",
                "a1-mini.csv",
            ],
        ),
        ("", ["tokoguma-a1-mini.3mf"]),
        ("tooling", ["tokoguma-J05-J06.3mf"]),
        ("tooling/bom", ["frame-trial.csv"]),
    ]:
        for name in names:
            require(sha(docs / name) == sha(cad / directory / name), name)
    require(sha(cad / "tooling/glb/J02.glb") == audit.get("jig_sha256"), "run tokoguma audit (J02)")
    model = (docs / "body.js").read_text().split("window.tokogumaBody=")[1].strip().removesuffix(";")
    require(json.loads(model)["source"] == sha(cad / "glb/body.glb"), "run tools/update_docs.py")
    for name, digest in audit["analysis_sha256"].items():
        require(sha(cad / "analysis" / name) == digest, f"analysis/{name} changed since audit")
    with (cad / "analysis/regen.csv").open(encoding="utf-8-sig") as stream:
        pulse = next(r for r in csv.DictReader(stream) if r["case"] == "PDB1_concentrated")
    peak = float(pulse["peak_v"])
    require(
        abs(float(pulse["return_j"]) - 0.981 * audit["estimated_kg"]) < 1e-5
        and float(pulse["pulse_ms"]) == 20
        and audit["regen_100mm_one_branch"]["peak_v"] == peak,
        "installed mass and regeneration",
    )
    require(f"{peak:.2f} V" in (docs / "power.md").read_text(), "power.md")
    require(f"{audit['estimated_kg']:.2f} kg" in (ROOT / "README.md").read_text(), "README.md")
    for board in ("PDB1", "PWR1"):
        dest = cad / board
        source = ROOT / "electronics" / board
        report = json.loads((dest / "review.json").read_text())
        require(report["hardware"] == "UNTESTED", board)
        for name, sig in report["sha256"].items():
            folder = ROOT / "src/tokoguma/onboard" if name == "pwr1_layout.csv" else source
            require(sha(folder / name) == sig, name)
        for name, sig in report["outputs"].items():
            require(sha(dest / name) == sig, name)
        drawing = f"{board}.pdf"
        pages = schematic_pages(dest / drawing)
        require(pages and schematic_pages(source / drawing) == pages, f"review electronics/{board}/{drawing}")
        if board == "PDB1":
            require(report["status"] == "CAD_CHECKS_ONLY" and not any(report["issues"].values()), board)
        else:
            require(
                report["status"] == "DESIGN_REVIEW"
                and report["release"] is False
                and report["erc"] == report["drc"] == 0
                and report["schematic_parity"],
                board,
            )
    for pdf, pages in PAGES.items():
        require(len(PdfReader(docs / f"{pdf}.pdf").pages) == pages, pdf)
    print(f"{check['cad_cases']} CAD samples, {audit['routes']} routes, {sum(PAGES.values())} manual pages")
    return audit


def check_cad_files(files, audit):
    require(
        {CAD / "analysis" / name for name in audit["analysis_sha256"]} <= files,
        "include all audited calculations in the public inventory",
    )
    for key, pattern in [
        ("stl", "stl/*.stl"),
        ("single_parts", "step/parts/*.step"),
        ("glb", "glb/*.glb"),
        ("dxf", "dxf/*.dxf"),
    ]:
        require(sum(p.match(str(CAD / pattern)) for p in files) == audit[key], pattern)
    require(
        sum(p.match(str(CAD / "step/*.step")) for p in files) == len(audit["assembly_solids"]),
        "assembly STEP files",
    )


def check_inventory(files):
    from pypdf import PdfReader

    require(set(GUIDES) == {p for p in files if p.suffix == ".md"}, "guide inventory")
    for name in ["LICENSE", "LICENSES/CERN-OHL-P-2.0.txt", "LICENSES/MIT.txt", "LICENSES/CC-BY-4.0.txt"]:
        require(Path(name) in files, name)
    for path in files:
        if path.suffix == ".3mf":
            with ZipFile(ROOT / path) as archive:
                for item in archive.infolist():
                    name = item.filename.removesuffix("/")
                    # The Open Packaging Conventions root relationships file is part of 3MF.
                    require(name == "_rels/.rels" or public_path(name), name)
                    if name.lower().endswith((".config", ".xml", ".model", ".rels")):
                        require(not LOCAL_PATH.search(archive.read(item)), name)
        elif path.suffix == ".pdf":
            pdf = PdfReader(ROOT / path)
            require(not pdf.attachments, path)
            require(not LOCAL_PATH.search(str(pdf.metadata).encode()), path)
        elif path.name not in {".gitignore", ".gitattributes"} and path.suffix not in {
            ".glb", ".png", ".stl", ".step", ".dxf"
        }:
            require(not LOCAL_PATH.search((ROOT / path).read_bytes()), path)


MIME = {
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
    ".csv": "text/csv",
    ".html": "text/html;charset=utf-8",
    ".3mf": "application/octet-stream",
    ".glb": "model/gltf-binary",
    ".step": "application/octet-stream",
}
TEXT = "text/plain;charset=utf-8"

EXTRA = """
.document{background:white;padding:clamp(15px,3vw,35px);border-top:2px solid var(--teal);
  margin:10px 0 32px;overflow-wrap:anywhere}
.document pre{max-width:100%;overflow:auto}
.document h1{font-size:23px}.document h2{margin-top:32px;font-size:21px}
.document p,.document nav,.document li{margin:13px 0}
.document img{max-width:100%;height:auto;display:block;margin:10px auto;max-height:650px;object-fit:contain}
.document .scroll{overflow:auto}
.document table{border-collapse:collapse;width:100%;font-size:14px}
.document td,.document th{border:1px solid #cedad9;padding:8px 11px;min-width:84px;vertical-align:top}
.document th{background:#e6f2ee;color:#11463f}
.document ol,.document ul{padding-left:22px}
.document nav{font-size:13px}
"""
EXTRA += """
#manual{padding:20px 0 36px;scroll-margin:12px}
#manual nav,#manual .models{gap:6px 16px;padding:12px 0}
#manual nav>a{margin:0;font-size:14px}
#manual nav>a[aria-current]{color:var(--ink);text-decoration-thickness:3px;text-decoration-color:var(--orange)}
#manual h1{margin-top:0}#manual h3{margin-top:24px}
#manual .models{display:flex;flex-wrap:wrap;border-top:1px solid var(--line);font-size:14px}
#manual .document{border-radius:6px;scroll-margin:6px}
.document .scroll{max-width:100%}
.document pre{padding:12px;background:#eff4f2;font-size:14px}
.document code{white-space:pre-wrap}
.document a[id]{scroll-margin-top:12px}
@media(max-width:580px){.document{font-size:15px}.document h1{font-size:21px}}
@media print{#manual>nav,#manual>.models{display:none}}
"""
ROUTER = """
(() => {
  const pages = [...document.querySelectorAll('#manual .document')];
  const manual = document.getElementById('manual');
  function showPage() {
    const target = document.getElementById(location.hash.slice(1));
    const current = target?.closest('.document') || pages[0];
    for (const section of pages) section.hidden = section !== current;
    for (const link of document.querySelectorAll('#manual>nav a')) {
      if (link.hash === '#' + current.id) link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    }
    if (target && current.contains(target)) {
      (target === current ? manual : target).scrollIntoView();
    }
  }
  addEventListener('hashchange', showPage);
  showPage();
})();
"""
# Standalone mode uses object URLs, avoiding local fetches and data URL navigation.
BOOT = """
const files = {};
for(const [key,[mime,b64]] of Object.entries(ASSETS)){
  const bytes=atob(b64), data=new Uint8Array(bytes.length);
  for(let i=0;i<bytes.length;i++)data[i]=bytes.charCodeAt(i);
  files[key]=URL.createObjectURL(new Blob([data],{type:mime}));
}
document.documentElement.style.setProperty("--atlas",'url("'+files["docs/main/img/a1-mini.png"]+'")');
document.querySelectorAll("[data-img]").forEach(n=>n.src=files[n.dataset.img]);
document.querySelectorAll("[data-file]").forEach(a=>{
  const [key,f]=a.dataset.file.split("#");
  a.href=files[key]+(f?"#"+f:"");
});
"""


def resolve(origin, url):
    if not url.path:
        return origin
    return Path(os.path.normpath(origin.parent / unquote(url.path)))


def guide_anchor(path, fragment):
    return fragment or ("shell" if path == SHELL else "guide-" + GUIDES[path][0])


def web_source(text, origin, files, anchors):
    """Keep the Markdown cited by the catalog readable without a source checkout."""
    guide = Path(os.path.relpath(GUIDE, origin.parent)).as_posix()

    def destination(match):
        url = urlsplit(match[0])
        if url.scheme in ("https", "http"):
            return match[0]
        require(not url.scheme and not url.netloc, (origin, match[0]))
        path = resolve(origin, url)
        if path in GUIDES or path == SHELL:
            target = guide_anchor(path, unquote(url.fragment))
            require(target in anchors, (origin, target))
            return guide + "#" + target
        require(path in files, (origin, path))
        return match[0]

    # The step documents use inline destinations for all relative links.
    return re.sub(r"(?<=\]\()[^\s()]+(?=\))", destination, text)


def manual(root, files, *, standalone, steps=(), web=False):
    """Compose the guide without rewriting a single source file in the distribution."""
    from bs4 import BeautifulSoup
    from markdown_it import MarkdownIt
    from pypdf import PdfReader

    source = (root / SHELL).read_text(encoding="utf-8")
    soup = BeautifulSoup(source, "html.parser")
    assets = {}
    pages = {}
    render = MarkdownIt("commonmark", {"html": True}).enable("table").render

    def asset(path):
        require(path in files, path)
        key = path.as_posix()
        if standalone and key not in assets:
            content = (root / path).read_bytes()
            mime = MIME.get(path.suffix, TEXT)
            assets[key] = [mime, base64.b64encode(content).decode("ascii")]
        return key

    def link(node, path, fragment=""):
        require(path in files, path)
        require(not fragment or path.suffix == ".pdf", (path, fragment))
        if fragment and path not in pages:
            pages[path] = len(PdfReader(root / path).pages)
        if fragment:
            require(fragment.startswith("page=") and 1 <= int(fragment[5:]) <= pages[path], (path, fragment))
        if (standalone and path.suffix == ".kicad_pro") or (web and not site_file(path)):
            # The full KiCad and software trees are distributed in the source and CAD kits.
            node.unwrap()
            return
        url = asset(path) + ("#" + fragment if fragment else "")
        if standalone:
            node["data-file"], node["href"] = url, "#"
        else:
            node["href"] = url
            if path.name.endswith("-assembly.html"):
                node["href"] += "#navi=1"
        if path.suffix in {".csv", ".3mf", ".glb", ".step", ".json"}:
            node["download"] = path.parent.name + "-bom.csv" if path.name == "bom.csv" else path.name
        elif standalone or path.suffix in {".html", ".pdf"}:
            node["target"], node["rel"] = "_blank", "noopener"

    def rewrite(block, origin):
        for image in block.select("img[src]"):
            key = asset(resolve(origin, urlsplit(image["src"])))
            if standalone:
                image["data-img"] = key
                del image["src"]
            else:
                image["src"] = key
        for a in block.select("a[href]"):
            url = urlsplit(a["href"])
            if not standalone and a["href"].startswith(PAGES_URL):
                # Even links from the repository README must work inside an extracted kit or a mirror.
                dest = url.path.removeprefix(urlsplit(PAGES_URL).path) or INDEX.name
                require(dest in (INDEX.name, "fl.html", GUIDE.name) and not url.query, a)
                a["href"] = ("" if dest == GUIDE.name and url.fragment else dest) + (
                    "#" + url.fragment if url.fragment else ""
                )
                continue
            if url.scheme in ("https", "http"):
                continue
            require(not url.scheme and not url.netloc, (origin, a["href"]))
            target = resolve(origin, url)
            fragment = unquote(url.fragment)
            if target in GUIDES or target == SHELL:
                a["href"] = "#" + guide_anchor(target, fragment)
            else:
                link(a, target, fragment)

    for view in re.findall(r'^  \["[^"]+","([A-Za-z0-9_]+)",', source, re.M):
        asset(DOC / "img" / (view + ".png"))
    asset(DOC / "img/a1-mini.png")
    soup.main["id"] = "shell"
    soup.figure.img["data-view"] = "robot_shell"
    rewrite(soup, SHELL)
    for script in soup.select("script[src]"):
        path = DOC / script["src"]
        require(path in files and path.suffix == ".js", path)
        if standalone:
            code = (root / path).read_text(encoding="utf-8")
            require("</script" not in code.lower(), path)
            del script["src"]
            script.string = code
        else:
            script["src"] = path.as_posix()

    section = soup.new_tag("section", id="manual")
    soup.main.append(section)
    title = soup.new_tag("h2")
    title.string = "製作ガイド"
    section.append(title)
    nav = soup.new_tag("nav", attrs={"aria-label": "ガイドの目次"})
    section.append(nav)
    box = soup.new_tag("div", attrs={"class": "models", "id": "models"})
    section.append(box)
    downloads = {
        label: CAD / name
        for label, name in {**MODELS, **BOARD_VIEWS}.items()
        if not standalone or label not in MODELS or label.startswith("主骨格")
    }
    if not standalone:
        downloads["部品・組立カタログ JSON"] = CATALOG
        downloads["3D配置表 JSON"] = CAD / "bom/placements.json"
    for label, path in downloads.items():
        a = soup.new_tag("a")
        a.string = label
        link(a, path)
        box.append(a)
    for path, (key, label) in GUIDES.items():
        slug = "guide-" + key
        a = soup.new_tag("a", href="#" + slug)
        a.string = label
        nav.append(a)
        block = soup.new_tag("article", id=slug, attrs={"class": "document"})
        block.append(BeautifulSoup(render((root / path).read_text(encoding="utf-8")), "html.parser"))
        for table in block.select("table"):
            table.wrap(soup.new_tag("div", attrs={"class": "scroll"}))
        rewrite(block, path)
        for step in steps:
            if step["source"] != path.as_posix():
                continue
            (target,) = [h for h in block.select("h2,h3") if h.get_text(strip=True) == step["sourceAnchor"]]
            require(not target.has_attr("id"), step["sourceAnchor"])
            target["id"] = "task-" + step["id"]
            anchor = soup.new_tag("a", href="index.html#step=" + step["id"])
            anchor.string = "この工程を3Dで見る"
            target.insert_after(anchor)
        if not standalone:
            a = soup.new_tag("a", href="index.html")
            a.string = "製作ナビに戻る"
            block.append(a)
            block.append("　")
        for ref, text in [("#manual", "目次に戻る"), ("#shell", "機体に戻る")]:
            a = soup.new_tag("a", href=ref)
            a.string = text
            block.append(a)
            block.append("　")
        section.append(block)
    for ref, text in [("#manual", "製作ガイド"), ("#models", "基板・骨格" if standalone else "CAD・基板")]:
        a = soup.new_tag("a", href=ref)
        a.string = text
        soup.header.nav.insert(0, a)
    if not standalone:
        home = soup.new_tag("a", href="index.html")
        home.string = "製作ナビ"
        soup.header.nav.insert(0, home)
        if web:
            hint = soup.new_tag("p")
            hint.string = "機体の購入表と図面はこのページの版を参照してください。KiCadプロジェクトは"
            repo = soup.new_tag("a", href="https://github.com/neka-nat/tokoguma/tree/main/electronics")
            repo.string = "GitHubの基板設計"
            hint.extend([repo, "で公開しています。"])
            box.insert_after(hint)
    ids = [tag["id"] for tag in soup.select("[id]")]
    require({"task-" + s["id"] for s in steps} <= set(ids), "missing assembly step anchors")
    require(len(ids) == len(set(ids)), "duplicate document anchors")
    for a in soup.select('a[href^="#"]'):
        require(a.has_attr("data-file") or a["href"][1:] in ids, a)
    style = soup.new_tag("style")
    style.string = EXTRA
    soup.head.append(style)
    router = soup.new_tag("script")
    router.string = ROUTER if standalone else ROUTER + "\n/* FILES */"
    soup.body.append(router)

    data = str(soup)
    dynamic = '$("figure a").href=$("figure img").src="img/"+file+".png";'
    picture = 'files["docs/main/img/"+file+".png"]' if standalone else '"docs/main/img/"+file+".png"'
    for before, after in [
        ('figure img[src$="robot_shell.png"]', 'figure img[data-view="robot_shell"]'),
        ('url("img/a1-mini.png")', "var(--atlas)" if standalone else 'url("docs/main/img/a1-mini.png")'),
        (
            dynamic,
            '$("figure img").dataset.view=file;$("figure a").href=$("figure img").src=' + picture + ";",
        ),
    ]:
        require(data.count(before) == 1, before)
        data = data.replace(before, after)
    if standalone:
        require(data.count('"use strict";') == 1, "script entry point")
        data = data.replace('"use strict";', '"use strict";' + BOOT.replace("ASSETS", json.dumps(assets)))
        print(f"{len(assets)} embedded assets in standalone manual")
    return data, ids


def write_archive(archive, root, checksums, *, prefix="tokoguma"):
    """Round-trip every member before making the ZIP available."""
    from zipfile import ZipInfo

    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        for path in sorted(checksums):
            # Keep packages identical across successive runs on the same inputs.
            member = ZipInfo((Path(prefix) / path).as_posix())
            member.create_system = 3
            member.external_attr = (0o100755 if path.suffix == ".sh" else 0o100644) << 16
            z.writestr(member, (root / path).read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(archive) as z:
        require(len(z.namelist()) == len(checksums), "ZIP inventory")
        for path, digest in checksums.items():
            with z.open((Path(prefix) / path).as_posix()) as item:
                require(hashlib.file_digest(item, "sha256").hexdigest() == digest, path)
    print(f"{len(checksums)} files verified in out/{archive.name}")


def site_file(path):
    """Narrow the public source and CAD inventory to the files used by the static site."""
    if not public_path(path.as_posix()):
        return False
    return (
        path in {Path("LICENSE"), INDEX, GUIDE, CATALOG, Path("fl.html"), Path("output/pdf/tokoguma-FL-workbook.pdf")}
        or (path.parent == Path("LICENSES") and path.suffix == ".txt")
        or (path.is_relative_to(CAD) and path.suffix in {
            ".3mf", ".csv", ".dxf", ".glb", ".html", ".json", ".pdf", ".step", ".stl",
        })
        or (path.is_relative_to(DOC) and path.suffix in {".3mf", ".csv", ".js", ".pdf", ".png", ".svg"})
        # Preserve the literal source locations referenced by catalog.steps.
        or (path.parent == DOC and path.name in {"assembly.md", "frame.md", "parts.md"})
        or (path.parent == Path("FL") and path.suffix in {".csv", ".png"})
        or (path.parent in {Path("electronics/PWR1"), Path("electronics/PDB1")}
            and path.name in {"bom.csv", path.parent.name + ".pdf"})
    )


def offline_payload(path, content):
    """Inspect the original download. Base64 can contain path-like text by chance."""
    match = re.fullmatch(rb'tokogumaFile\("([0-9a-f]{64})","([A-Za-z0-9+/=]+)"\);\n', content)
    require(match and match[1].decode("ascii") == path.stem, path)
    try:
        raw = gzip.decompress(base64.b64decode(match[2], validate=True))
    except (ValueError, OSError, EOFError, zlib.error) as exc:
        raise ValueError(f"Invalid offline asset {path}") from exc
    require(hashlib.sha256(raw).hexdigest() == path.stem, path)
    return raw


def add_file(root, path, content, hashes):
    """Generated files may only extend the inventory in the clean staging directory."""
    require(public_path(path.as_posix()) and path not in hashes, path)
    target = root / path
    require(target.resolve() == target and not target.exists(), path)
    if path.parent == Path("offline") and path.suffix == ".js":
        require(not LOCAL_PATH.search(offline_payload(path, content)), path)
    elif path.suffix in {".html", ".csv", ".json", ".js"}:
        require(not LOCAL_PATH.search(content), path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    hashes[path] = sha(target)


def seal(root, hashes):
    contents = "".join(f"{hashes[p]}  {p.as_posix()}\n" for p in sorted(hashes))
    add_file(root, SUMS, contents.encode(), hashes)


def check_previous_site(root):
    """Only replace our own unchanged output. Never merge a site with other files."""
    require(not root.is_symlink(), root)
    if not root.exists():
        return
    require(root.is_dir(), root)
    paths = list(root.rglob("*"))
    if not paths:
        return
    manifest = root / SUMS
    require(all(not p.is_symlink() for p in paths) and manifest.is_file(), root)
    require(all(p.is_file() or p.is_dir() for p in paths), root)
    records = [line.split("  ", 1) for line in manifest.read_text(encoding="utf-8").splitlines()]
    expected = {Path(name): digest for digest, name in records}
    actual = {p.relative_to(root) for p in paths if p.is_file()}
    directories = {p.relative_to(root) for p in paths if p.is_dir()}
    require(directories == {d for p in actual for d in p.parents if d.parts}, f"unexpected directories in {root}")
    require(len(expected) == len(records) and INDEX in expected and SUMS not in expected
            and actual == expected.keys() | {SUMS}, f"unexpected files in {root}")
    for path in actual - {SUMS}:
        require(site_file(path) and sha(root / path) == expected[path], f"modified site: {path}")


def install(stage, names):
    """Publish local artifacts only after every archive has passed its read-back."""
    out = ROOT / "out"
    if WEB in names:
        check_previous_site(out / WEB)
    previous = stage / "previous"
    previous.mkdir()
    moved, installed = [], []
    try:
        for name in names:
            dest = out / name
            require(not dest.is_symlink() and (not dest.exists() or dest.is_file() or name == WEB), dest)
            if dest.exists():
                dest.replace(previous / name)
                moved.append(name)
            (stage / name).replace(dest)
            installed.append(name)
    except BaseException:
        for name in reversed(installed):
            (out / name).replace(stage / name)
        for name in moved:
            (previous / name).replace(out / name)
        raise


def package(stage, *, source_only=False, font=FONT):
    files = set(inventory(source_only=source_only))
    check_inventory(files)
    if not source_only:
        audit = validate()
        check_cad_files(files, audit)
    root = stage / "tokoguma"
    for path in sorted(files):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, root / path)

    hashes = {path: sha(root / path) for path in sorted(files)}
    sources = {k: v for k, v in hashes.items() if not k.is_relative_to(CAD)}
    outputs = ["tokoguma-source.zip"]
    write_archive(stage / outputs[0], root, sources)

    if not source_only:
        sys.path[:0] = [str(ROOT), str(ROOT / "src")]
        from tools import catalog, navi

        data = catalog.build(root, audit.get("placements_sha256"), PAGES)
        (root / CATALOG).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        require(not LOCAL_PATH.search((root / CATALOG).read_bytes()), CATALOG)
        hashes[CATALOG] = sha(root / CATALOG)
        shutil.copyfile(root / CATALOG, stage / CATALOG)
        print(f"{len(data['occurrences'])} placements, {len(data['parts'])} part and route entries")
        guide, anchors = manual(root, files | {CATALOG}, standalone=False, steps=data["steps"])
        web_guide, web_anchors = manual(root, files | {CATALOG}, standalone=False, steps=data["steps"], web=True)
        require(anchors == web_anchors, "guide anchors")
        generated, loader, downloads = navi.build(root, data, hashes, anchors, font)
        for path, content in generated.items():
            add_file(root, path, content, hashes)
        require(all(site_file(Path(p)) for p in downloads), "non-Web download")
        site = stage / WEB
        website = {p: h for p, h in hashes.items() if site_file(p)}
        require({Path(s["source"]) for s in data["steps"]} <= website.keys(), "missing step sources")
        for path in website:
            (site / path).parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == ".md":
                text = web_source((root / path).read_text(encoding="utf-8"), path, website, web_anchors)
                (site / path).write_bytes(text.encode("utf-8"))
                website[path] = sha(site / path)
            else:
                shutil.copyfile(root / path, site / path)
        for dest, html, sums in ((root, guide, hashes), (site, web_guide, website)):
            require(html.count("/* FILES */") == 1, "guide file loader")
            add_file(dest, GUIDE, html.replace("/* FILES */", loader).encode(), sums)

        standalone, _ = manual(root, files, standalone=True)
        (stage / "shell.html").write_text(standalone, encoding="utf-8")
        shutil.copyfile(root / DOC / "img/robot_shell.png", stage / "shell.png")
        for path, content in navi.offline(root, downloads):
            add_file(root, path, content, hashes)
        seal(site, website)
        seal(root, hashes)
        write_archive(stage / "tokoguma-web.zip", site, website, prefix="")
        write_archive(stage / "tokoguma.zip", root, hashes)
        outputs.extend(["shell.html", "shell.png", CATALOG.name, "tokoguma.zip", "tokoguma-web.zip", WEB])
    install(stage, outputs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font", type=Path, default=FONT, help="Japanese TrueType font for the FL workbook")
    parser.add_argument(
        "--source-only", action="store_true", help="Package a clean source tree without CAD builds"
    )
    args = parser.parse_args()
    (ROOT / "out").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "out", prefix=".package-") as temp:
        package(Path(temp), source_only=args.source_only, font=args.font)

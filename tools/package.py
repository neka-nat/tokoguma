# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4==4.15.0", "markdown-it-py==4.3.0", "pypdf==7.3.1"]
# ///
"""Build the offline manual and the public source + CAD ZIP. No network upload."""

import argparse
import base64
import csv
import gzip
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DOC = Path("docs/main")
CAD = Path("out/main")
SHELL = DOC / "shell.html"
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
PAGES = {"fit": 14, "inspection": 6, "wiring": 8, "leg-assembly": 7}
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
# Some browsers display a local STEP as plain text and ignore its download attribute.
# Decompress only the requested assembly. Keep the original links as a fallback.
STEP_DOWNLOADS = """
(() => {
  if (location.protocol !== "file:" || !("DecompressionStream" in window)) return;
  const models = document.getElementById("models");
  models.addEventListener("click", async (event) => {
    const link = event.target.closest("a[data-step]");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    if (link.hasAttribute("aria-busy")) return;
    const name = link.download;
    const original = link.textContent;
    link.setAttribute("aria-busy", "true");
    link.textContent = "展開中…";
    try {
      const encoded = document.getElementById(link.dataset.step).textContent;
      const stream = new Blob([Uint8Array.from(atob(encoded), v => v.charCodeAt(0))]).stream();
      const bytes = await new Response(stream.pipeThrough(new DecompressionStream("gzip"))).blob();
      const out = document.createElement("a");
      out.download = name;
      out.href = URL.createObjectURL(new Blob([bytes], {type:"application/octet-stream"}));
      out.click();
      setTimeout(() => URL.revokeObjectURL(out.href), 30000);
      link.textContent = original;
    } catch {
      link.textContent = "CADで開くファイル　" + link.getAttribute("href");
    } finally {
      link.removeAttribute("aria-busy");
    }
  });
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


def manual(root, files, *, standalone):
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
        if standalone and path.suffix == ".kicad_pro":
            # A single KiCad project file is of no use without its board and libraries.
            node.unwrap()
            return
        url = asset(path) + ("#" + fragment if fragment else "")
        if standalone:
            node["data-file"], node["href"] = url, "#"
        else:
            node["href"] = url
        if path.suffix in {".csv", ".3mf", ".glb", ".step"}:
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
            if url.scheme in ("https", "http"):
                continue
            require(not url.scheme and not url.netloc, (origin, a["href"]))
            target = resolve(origin, url)
            fragment = unquote(url.fragment)
            if target in GUIDES or target == SHELL:
                a["href"] = "#" + (fragment or ("shell" if target == SHELL else "guide-" + GUIDES[target][0]))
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
    for label, name in {**MODELS, **BOARD_VIEWS}.items():
        if standalone and label in MODELS and not label.startswith("主骨格"):
            continue
        a = soup.new_tag("a")
        a.string = label
        link(a, CAD / name)
        if not standalone and name.endswith(".step"):
            path = root / CAD / name
            a["data-step"] = "step-" + path.stem
            a["title"] = (CAD / name).as_posix()
            payload = soup.new_tag("script", id=a["data-step"], type="application/octet-stream")
            packed = gzip.compress(path.read_bytes(), compresslevel=5, mtime=0)
            payload.string = base64.b64encode(packed).decode("ascii")
            soup.body.append(payload)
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
    ids = [tag["id"] for tag in soup.select("[id]")]
    require(len(ids) == len(set(ids)), "duplicate document anchors")
    for a in soup.select('a[href^="#"]'):
        require(a.has_attr("data-file") or a["href"][1:] in ids, a)
    style = soup.new_tag("style")
    style.string = EXTRA
    soup.head.append(style)
    router = soup.new_tag("script")
    router.string = ROUTER if standalone else ROUTER + STEP_DOWNLOADS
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
    return data


def write_archive(archive, root, checksums):
    """Round-trip every member before making the ZIP available."""
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
        for path in checksums:
            z.write(root / path, Path(root.name) / path)
    with ZipFile(archive) as z:
        require(len(z.namelist()) == len(checksums), "ZIP inventory")
        for path, digest in checksums.items():
            with z.open((Path(root.name) / path).as_posix()) as item:
                require(hashlib.file_digest(item, "sha256").hexdigest() == digest, path)
    print(f"{len(checksums)} files verified in out/{archive.name}")


def package(stage, *, source_only=False):
    files = set(inventory(source_only=source_only))
    check_inventory(files)
    if not source_only:
        check_cad_files(files, validate())
    root = stage / "tokoguma"
    for path in sorted(files):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, root / path)

    hashes = {path: sha(root / path) for path in sorted(files)}
    sources = {k: v for k, v in hashes.items() if not k.is_relative_to(CAD)}
    outputs = ["tokoguma-source.zip"]
    write_archive(stage / outputs[0], root, sources)

    if not source_only:
        index = Path("index.html")
        (root / index).write_text(manual(root, files, standalone=False), encoding="utf-8")
        (stage / "shell.html").write_text(manual(root, files, standalone=True), encoding="utf-8")
        shutil.copyfile(root / DOC / "img/robot_shell.png", stage / "shell.png")
        hashes[index] = sha(root / index)
        sums = Path("SHA256SUMS")
        (root / sums).write_text(
            "".join(f"{digest}  {p.as_posix()}\n" for p, digest in hashes.items()), encoding="utf-8"
        )
        hashes[sums] = sha(root / sums)
        write_archive(stage / "tokoguma.zip", root, hashes)
        outputs.extend(["shell.html", "shell.png", "tokoguma.zip"])
    for filename in outputs:
        (stage / filename).replace(ROOT / "out" / filename)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-only", action="store_true", help="Package a clean source tree without CAD builds"
    )
    args = parser.parse_args()
    (ROOT / "out").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "out", prefix=".package-") as temp:
        package(Path(temp), source_only=args.source_only)

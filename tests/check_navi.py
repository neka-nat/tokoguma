# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.62.0"]
# ///
"""Smoke-test both distribution archives, using only their contents and a local browser."""

import argparse
import csv
import os
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

OUT = Path(__file__).resolve().parents[1] / "out"


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def serve(root):
    # A subdirectory catches links that work only at the domain root.
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=root)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/kit/"
        finally:
            server.shutdown()
            thread.join()


def check_wiring(page, url):
    info = page.locator("#info")
    panel = page.locator("#wiring")
    page.goto(url + "index.html#panel=wiring")
    expect(panel).to_be_visible()
    expect(panel.locator(".wireCard")).to_have_count(48)
    page.locator("#wireSearch").fill("FL CAN5")
    expect(panel.locator(".wireCard")).to_have_count(1)
    with page.expect_download() as selected:
        page.locator("#wireCSV").tap()
    with selected.value.path().open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert len(rows) == 3 and all(r[0] == "W1C_FL" and r[5] == "325" for r in rows[1:])
    assert {r[7] for r in rows[1:]} == {"CAN_H", "CAN_L"}
    assert "file:" not in str(rows) and ".split." not in str(rows)
    panel.locator('[data-line="wire/W1C_FL"]').tap()
    expect(panel).not_to_be_visible()
    expect(info.locator(".wireBox")).to_contain_text("325 mm")
    expect(info).to_contain_text("220 ＋ 105 mm")
    if not page.locator("#same").is_disabled():
        page.locator("#same").tap()
        expect(page.locator("#view")).to_have_value("all")
        page.locator("#same").tap()
        expect(page.locator("#view")).to_have_value("routes")
    info.locator("[data-wiring]").tap()
    expect(page.locator("#wireSearch")).to_have_value("FL CAN5")
    page.locator("#wireClear").tap()
    page.locator("#wireSearch").fill("UL1007 PD_RTN")
    expect(panel.locator(".wireCard")).to_have_count(1)
    expect(panel.locator('[data-harness="W13"]')).to_contain_text("150±5 mm")
    page.locator("#wireClear").tap()
    page.locator("#wireHow").select_option(label="完成品候補")
    expect(panel.locator(".wireCard")).to_have_count(1)
    usb = panel.locator('[data-harness="W14_USB"]')
    for label in ("150 mm", "IC-TOP1", "ICONSHOP"):
        expect(usb).to_contain_text(label)
    expect(usb.locator('a[href^="https://"]')).to_have_count(1)
    page.locator("#wireTotal").tap()
    expect(panel.locator(".wireAmount")).to_have_count(8)
    expect(panel).to_contain_text("2.190 m")
    expect(panel).to_contain_text("2.090 m")
    expect(panel.locator(".wireAmount").filter(has_text="PD1入力")).to_contain_text("0.300 m")
    expect(panel).to_contain_text("計8個")
    with page.expect_download() as all_wires:
        page.locator("#wireCSV").tap()
    with all_wires.value.path().open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert len(rows) == 119 and len({r[0] for r in rows[1:]}) == 48
    assert all(len(r) == len(rows[0]) and r[-1].startswith("https://") for r in rows[1:])
    assert sum(int(r[-2]) for r in rows[1:] if r[4] == "CAN") == 2090
    assert sum(int(r[-2]) for r in rows[1:] if r[4] == "耐熱") == 2190
    assert all(not r[-3] and r[-2] == "0" for r in rows[1:] if "集計外" in r[4])
    pd = [r for r in rows[1:] if r[0] == "W13"]
    assert all(r[3:7] == ["切出し・端末処理", "PD1入力", "150", "20"] and r[-2] == "150" for r in pd)
    assert [r[15] for r in pd] == ["138.6", "138.6"]
    assert all("5 A常用は未検証" in r[16] and "UL1007" in r[17] and r[7] == r[14] for r in pd)
    assert all(not r[15] for r in rows[1:] if r[0] != "W13")
    assert [(r[14], r[8], r[9]) for r in pd] == [
        ("PD_12V", "PDB1.J2.1", "PD1.+"), ("PD_RTN", "PDB1.J2.2", "PD1.-"),
    ]
    page.locator("#wireList").tap()
    page.locator("#wireClear").tap()
    panel.locator('[data-line="wire/W13"]').tap()
    for label in ("切出し・端末処理", "UL1007", "150±5 mm", "2060-452/998-404", "KF301-2P",
                  "PD_12V", "PD_RTN", "5 A常用は未検証", "138.6 mm", "W13の電圧降下"):
        expect(info).to_contain_text(label)
    expect(info).not_to_contain_text("5 mm単位")
    expect(info).to_contain_text("電装図 9")
    expect(info.locator('a[href*="ul1007-20"]').first).to_be_visible()
    for label, count in (
        ("ピン別の経路長", 2), ("電圧降下", 972), ("遮断判定と起動", 3),
        ("ブリッジとPi端", 72), ("保護ICの温度", 42), ("制御電源の入力とF5", 16),
    ):
        info.locator("[data-calc]").filter(has_text=label).tap()
        expect(page.locator("#sheetTitle")).to_contain_text(label)
        expect(page.locator("#sheetCount")).to_contain_text(f"/ {count} 行")
        expect(page.locator("#sheetRows tbody tr")).to_have_count(min(60, count))
        page.locator("#closeSheet").tap()
    info.locator('[data-place="frame/PD1"]').tap()
    expect(info).to_contain_text("Yahboom")
    expect(info.locator('[data-line="wire/W13"]')).to_be_visible()
    info.locator('[data-line="wire/W13"]').tap()
    info.locator('[data-place="electronics/PDB1/J2"]').tap()
    expect(info.locator('[data-line="wire/W13"]')).to_be_visible()
    page.locator("#openWiring").tap()
    page.locator("#wireSearch").fill("件数ゼロの検索")
    expect(page.locator("#wireCSV")).to_be_disabled()
    page.locator("#wireSearch").fill("J7 VHR-2N")
    page.locator("#wireSearch").press("Enter")
    expect(info.locator(".wireBox")).to_contain_text("300 mm")
    expect(panel).not_to_be_visible()
    page.locator("#openWiring").tap()
    page.locator("#closeWiring").tap()
    expect(panel).not_to_be_visible()
    page.goto(url + "index.html#step=wire")
    for label in ("W1P", "W10_pack", "UL1007", "20 AWG", "TS_A"):
        expect(info).to_contain_text(label)
    info.locator("[data-wiring]").tap()
    expect(panel).to_be_visible()
    page.locator("#closeWiring").tap()


def check(browser, root, url):
    offline = url.startswith("file:")
    errors = []
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)

    def allow_local(route):
        if not offline and route.request.url.startswith(url):
            route.continue_()
        else:
            errors.append(route.request.url)
            route.abort()

    ctx.route("http://**/*", allow_local)
    ctx.route("https://**/*", allow_local)
    ctx.on("page", lambda p: p.on("pageerror", lambda e: errors.append(str(e))))
    ctx.set_offline(offline)
    page = ctx.new_page()
    page.goto(url + "index.html" + ("" if offline else "?preview=1") + "#view=FL&part=FL/rod/stud")
    scene = page.locator("body[data-scene]")
    scene.wait_for(state="attached")
    print("offline" if offline else "HTTP", scene.get_attribute("data-scene"), flush=True)
    expect(page.locator("#info")).to_contain_text("ナット")
    page.locator("#openList").tap()
    page.locator("#search").fill("PWR1 U5")
    page.locator('#navigator [data-line="PWR1/U5"]').tap()
    expect(page.locator("#info")).to_contain_text("裏面")
    page.locator("#permalink").tap()
    link = "index.html#view=PWR1&part=power/PWR1/U5"
    expect(page.locator("#shareUrl")).to_have_value(link if offline else url + link)
    page.reload()
    expect(page.locator("#info")).to_contain_text("MCP6549-I/SL")
    with page.expect_popup() as popup:
        page.locator('#info a[href$="&ref=U5"]').tap()
    board = popup.value
    expect(board.locator("#ref")).to_have_text("U5")
    expect(board.locator('[data-layer="bottom"]')).to_have_attribute("aria-pressed", "true")
    board.goto(board.url.split("#")[0] + "#navi=1&ref=missing")
    board.reload()
    expect(board.locator("#unknown")).to_be_visible()
    expect(board.locator("#ref")).to_be_empty()
    expect(board.locator("#jump3d")).to_be_hidden()
    board.locator("#query").fill("TPSMB64A-L")
    expect(board.locator("#ref")).to_have_text("D2")
    board.locator("#jump3d").tap()
    expect(board.locator("#info")).to_contain_text("TPSMB64A-L")
    board.close()

    page.locator("#openList").tap()
    page.locator("#search").fill("MBN15SS4G01")
    page.locator('#navigator [data-line="button"]').tap()
    info = page.locator("#info")
    expect(info).to_contain_text("AT507M")
    expect(info.locator(".kit").first).to_contain_text("MBN15SS4G01")
    expect(info.locator("[data-place]")).to_have_count(2)
    if scene.get_attribute("data-scene") == "3d":
        page.locator("#same").tap()
        expect(page.locator("#same")).to_have_attribute("aria-pressed", "true")
    info.locator('[data-place="cover/start"]').tap()
    expect(info).to_contain_text("AT407F")
    expect(info.locator(".kit").first).to_contain_text("MBN15SS4G01")
    info.locator('[data-place="cover/reset"]').tap()
    expect(info).to_contain_text("AT407A")
    expect(info.locator(".kit").first).to_contain_text("MBN15SS4G01")
    for key, cap, signal, other in (("start", "AT407F", "SM3.3 START_N", "AT407A"),
                                    ("reset", "AT407A", "SM3.2 ARM_N", "AT407F")):
        page.goto(url + "index.html#view=cover&part=cover/" + key)
        expect(info).to_contain_text("実機未確認")
        expect(info).to_contain_text("MBN15SS4G01")
        expect(info).to_contain_text(cap)
        expect(info).not_to_contain_text(other)
        expect(info).to_contain_text(signal)
        expect(info.locator('a[href="guide.html#panel-switches"]')).to_have_count(1)
        expect(info.locator('a[href="docs/main/fit.pdf#page=5"]')).to_have_count(1)
        expect(info.locator('a[href="docs/main/wiring.pdf#page=4"]')).to_have_count(1)
        info.locator(f'[data-line="wire/W18_{key}"]').tap()
        expect(info).to_contain_text(key.upper() + ".NO")
    page.goto(url + "guide.html#panel-switches")
    page.locator('#guide-parts a[href="index.html#view=cover&part=cover/start"]').tap()
    expect(info).to_contain_text("AT407F")
    info.locator('[data-line="PWR1/J9"]').tap()
    info.locator('[data-line="reset"]').tap()
    expect(info).to_contain_text("AT407A")
    check_wiring(page, url)

    # A BOM-only item has no geometry. Reload must preserve this view and selection.
    page.goto(url + "index.html#view=PWR1&part=line%3AXH")
    page.reload()
    expect(page.locator("#info")).to_contain_text("XHP-4")
    expect(page.locator("#view")).to_have_value("PWR1")
    page.locator("#library").tap()
    page.locator('[data-lib="部品表"]').tap()
    page.locator('[aria-label="purchases.csv の表を見る"]').tap()
    expect(page.locator("#sheetRows tbody tr").first).to_be_visible()
    page.locator("#closeSheet").tap()
    with page.expect_download() as download:
        page.locator('[aria-label="purchases.csv を保存"]').tap()
    assert download.value.path().read_bytes() == (root / "docs/main/purchases.csv").read_bytes()

    page.goto(url + "fl.html#page=inspect&sub=M05")
    measurement = page.locator('#paper [data-field="after"]')
    measurement.fill("180.25")
    measurement.blur()
    page.reload()
    expect(measurement).to_have_value("180.25")
    ctx.close()
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", default=os.getenv("TOKOGUMA_CHROMIUM"), help="Chrome or Chromium executable")
    args = parser.parse_args()
    if not args.browser:
        parser.error("set TOKOGUMA_CHROMIUM or specify --browser")
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        root = Path(temp)
        offline, web = root / "tokoguma", root / "web/kit"
        with ZipFile(OUT / "tokoguma.zip") as archive:
            archive.extractall(root)
        with ZipFile(OUT / "tokoguma-web.zip") as archive:
            archive.extractall(web)
        for name in ("index.html", "fl.html", "catalog.json", "output/pdf/tokoguma-FL-workbook.pdf"):
            assert (offline / name).read_bytes() == (web / name).read_bytes(), name
        browser = pw.chromium.launch(executable_path=args.browser)
        check(browser, offline, offline.as_uri() + "/")
        with serve(web.parent) as url:
            check(browser, web, url)
        browser.close()
    print("Both archives passed.")


if __name__ == "__main__":
    main()

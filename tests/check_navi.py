# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.62.0"]
# ///
"""Smoke-test both distribution archives, using only their contents and a local browser."""

import argparse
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

"""Optional Playwright acceptance test for a disposable studio server."""
import argparse

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--chrome")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chrome)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(args.url)
        page.wait_for_selector("#shots button")
        page.click("#demo")
        page.wait_for_selector("#compare:enabled")
        page.click("#compare")
        page.wait_for_selector("#screens figure:nth-child(3) canvas[width]")
        page.get_by_text("Use tense").click()
        page.click("#undo")
        page.click("#redo")
        page.click("#duplicate")
        page.click("#undo")
        page.fill("#text", "50mm, warm")
        page.click("#command button")
        page.get_by_text("Apply to draft").click()
        page.click("#repair")
        box = page.locator("canvas").bounding_box()
        page.mouse.move(box["x"] + box["width"] * .3, box["y"] + box["height"] * .3)
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] * .6, box["y"] + box["height"] * .6)
        page.mouse.up()
        page.get_by_text("Track text patch").click()
        page.get_by_text("Remove edit").last.click()
        page.click("#advanced")
        assert "schema_version" in page.locator("textarea").input_value()
        page.click("#close")
        page.click("#export")
        page.get_by_text("Build production pack").wait_for()
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()

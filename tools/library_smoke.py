"""Exercise a disposable installed library in Chrome. Creates new films, never edits existing ones."""

import argparse
from pathlib import Path
import tempfile
import subprocess
import json

from PIL import Image
from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--chrome")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as scratch, sync_playwright() as pw:
        root = Path(scratch)
        browser = (
            pw.chromium.launch(executable_path=args.chrome)
            if args.chrome
            else pw.chromium.launch()
        )
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(30000)

        def start():
            page.goto(args.url)
            page.wait_for_load_state("networkidle")

        def review():
            page.wait_for_selector("#review h1, #notice:not([hidden])", timeout=120000)
            assert not page.is_visible("#notice"), page.locator("#notice").inner_text()
            page.wait_for_load_state("networkidle")

        def click(text):
            page.get_by_text(text, exact=True).first.click()

        def film():
            return page.request.get(
                args.url + "api/films/" + page.url.split("film=")[1]
            ).json()

        start()
        page.fill("#idea", "海上的鯨魚在尋找星星")
        page.select_option('[aria-label="影片長度"]', "5")
        page.select_option('[aria-label="製作引擎"]', "rules")
        page.select_option('[aria-label="創作方式"]', "direct")
        page.click("#submit")
        review()
        row = film()
        assert not row["ready"] and row["engine"] == "rules"
        page.locator("#review textarea").first.fill("鯨魚聽到了嗎？")
        page.wait_for_timeout(650)
        page.reload()
        review()
        assert page.locator("#review textarea").first.input_value() == "鯨魚聽到了嗎？"
        click("輸出影片")
        page.wait_for_selector("#review video", timeout=60000)
        assert film()["shots"][0]["caption"] == "鯨魚聽到了嗎？"
        with page.expect_download() as result:
            click("下載影片 ↓")
        video = root / "first.mp4"
        result.value.save_as(video)
        assert video.read_bytes()[4:8] == b"ftyp"
        start()
        click("讓圖片動起來")
        art = root / "plate.png"
        image = Image.new("RGB", (640, 480), "#DF3413")
        image.paste("#14ADAA", (160, 80, 340, 300))
        image.save(art)
        music = root / "cue.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=f=910:d=5",
                str(music),
            ],
            check=True,
        )
        page.set_input_files('[accept="image/*"]', art)
        page.set_input_files('[accept="audio/*"]', music)
        page.select_option('[aria-label="影片長度"]', "5")
        page.select_option('[aria-label="製作引擎"]', "rules")
        page.click("#submit")
        review()
        photo = film()
        assert photo["ready"] and photo["id"] != row["id"]
        media = page.request.get(args.url.rstrip("/") + photo["movie"]).body()
        photo_path = root / "photo.mp4"
        photo_path.write_bytes(media)
        import cv2
        import numpy as np

        capture = cv2.VideoCapture(str(photo_path))

        def sample(n):
            capture.set(cv2.CAP_PROP_POS_FRAMES, n)
            return capture.read()[1][:350]

        a, b = sample(9), sample(52)
        assert a[140, 500, 2] > 150 and cv2.absdiff(a, b).mean() > 1
        capture.release()
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(photo_path),
                "-ar",
                "24000",
                "-ac",
                "1",
                "-f",
                "s16le",
                "-",
            ]
        )
        bins = np.abs(np.fft.rfft(np.frombuffer(raw, dtype="<i2")[:24000]))
        assert bins[910] > bins[900] * 10
        start()
        click("修改影片")
        page.set_input_files('[accept="video/*"]', video)
        page.click("#submit")
        review()
        take = film()
        assert take["kind"] == "video"
        click("進入專業工作室修補 ↗")
        page.wait_for_selector("#screens canvas[width]")
        assert page.locator("#repair").get_attribute("class") == "active"
        page.click("#export")
        click("執行後製")
        page.wait_for_selector("#content video", timeout=60000)
        page.click("#close")
        page.set_viewport_size({"width": 390, "height": 844})
        start()
        assert page.locator("body").evaluate("e=>e.scrollWidth<=innerWidth")
        assert not errors, errors
        print(
            json.dumps(
                dict(
                    story=row["id"], photo=photo["id"], take=take["id"], checks="passed"
                )
            )
        )
        browser.close()


if __name__ == "__main__":
    main()

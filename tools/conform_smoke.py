"""Use Chrome against a disposable library. The red take is a local sync fixture."""

import subprocess, sys, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page()
    page.set_default_timeout(60000)
    page.on("pageerror", lambda err: print(err, flush=True))
    page.goto(sys.argv[1])
    page.click("#array")
    page.wait_for_selector(".cf-scrub")
    print(page.url, flush=True)
    page.get_by_text("建立乾淨製作包").click()
    link = page.get_by_text("下載製作包 ↓")
    assert page.request.get(link.get_attribute("href")).body().startswith(b"PK")
    take = Path(tmp) / "test.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=red:s=640x360:r=24:d=15",
            "-c:v",
            "libx264",
            str(take),
        ],
        check=True,
    )
    page.set_input_files(".conform input[type=file]", take)
    page.wait_for_selector(".cf-drag")
    page.wait_for_function("document.querySelector('.cf-scrub').max>200")
    page.fill(".cf-drag", "36")
    page.fill(".cf-scrub", "192")
    page.get_by_text("+1 格", exact=True).click()
    page.wait_for_function(
        """[...document.querySelectorAll('.conform video')].every(v=>!v.seeking && v.readyState>=2 && Math.abs(v.currentTime-193/24)<0.01)"""
    )
    pixels = page.eval_on_selector_all(
        ".conform video",
        """vs=>vs.map(v=>{
      const c=document.createElement('canvas').getContext('2d');
      c.drawImage(v,0,0,1,1);
      return [...c.getImageData(0,0,1,1).data];
    })""",
    )
    assert pixels[0] != pixels[1] and pixels[1][0] > 230 and pixels[1][1] < 10, pixels
    print("Verified ZIP and frame 193", pixels)
    browser.close()

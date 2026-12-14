"""Screenshots of "Describe your house" for the README, desktop (1440 px) and phone (390 px).

  python3 scripts/screens_design.py REAL_URL SENTENCE_URL OUT_DIR

REAL_URL is SheetZero with no access key (the standard room list, real solver). SENTENCE_URL is a server where the
sentence box is on; tests/fixtures/design/replay_server.py serves recorded answers and makes no model call. Only the
entry box is taken from it. Needs Playwright and Chrome. Writes describe-*.png into OUT_DIR.
"""
import os
import subprocess
import sys

from playwright.sync_api import sync_playwright

TEXT = "30 by 40 feet plot facing east, ground plus one, 3 bedrooms, parking for one car, a pooja room"
SIZES = [("desktop", 1440, 900), ("phone", 390, 844)]


def fill(pg, w, d, beds, floors, rooms):
    if pg.locator(".dzbriefbox:not([open]) summary").count():
        pg.click(".dzbriefbox summary")
    pg.click(".dzbriefbox .dzhead .seg button:has-text('Feet')")
    pg.fill("[name=plot_w]", w)
    pg.fill("[name=plot_d]", d)
    pg.select_option("[name=facing]", "S")
    pg.select_option("[name=floors]", str(floors))
    pg.fill("[name=bedrooms]", str(beds))
    pg.fill("[name=toilets]", str(beds))
    pg.select_option("[name=pack]", "telangana")
    for box in pg.locator("input[name=room]").all():
        if box.is_checked() != (box.get_attribute("value") in rooms):
            box.click()


def main(real, sentence, out):
    os.makedirs(out, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        # the browser yields to the server, so the solver gets the same time as without screenshots
        subprocess.run("for p in $(pgrep -f 'chrom'); do renice -n 15 -p $p >/dev/null 2>&1; done", shell=True)
        os.nice(10)
        for name, w, h in SIZES:
            shot = lambda pg, what: pg.screenshot(path=os.path.join(out, "describe-%s-%s.png" % (what, name)))
            # 1. the entry box, with the sentence typed
            pg = b.new_page(viewport={"width": w, "height": h}, reduced_motion="reduce")
            pg.goto(sentence)
            pg.wait_for_selector("#dzText")
            pg.fill("#dzText", TEXT)
            pg.wait_for_timeout(300)
            shot(pg, "entry")
            pg.close()
            # 2. the live stages, 3. the plan cards, 4. the designed house in the live 3D model
            pg = b.new_page(viewport={"width": w, "height": h}, reduced_motion="reduce")
            pg.goto(real)
            pg.wait_for_selector("#dzBrief")
            fill(pg, "30'", "40'", 3, 2, {"parking", "pooja"})
            pg.select_option("[name=facing]", "E")
            pg.select_option("[name=pack]", "none")
            pg.click("#dzBrief button.primary")
            pg.wait_for_selector(".dzst.run[data-id=placing]", timeout=60000)
            pg.wait_for_timeout(5200)
            shot(pg, "stages")
            pg.wait_for_selector("#dzResH", timeout=300000)
            pg.wait_for_timeout(800)
            pg.evaluate("document.querySelector('.dzplans').scrollIntoView()")
            pg.wait_for_timeout(300)
            shot(pg, "plans")
            pg.locator("#dzPlan0 .dzzoom").click()
            pg.wait_for_timeout(700)
            shot(pg, "large")
            pg.keyboard.press("Escape")
            pg.wait_for_timeout(300)
            pg.locator("#dzPlan0 .dzinfo button.primary").click()
            pg.wait_for_selector("#viewer.live canvas", timeout=60000)
            pg.wait_for_timeout(3000)
            pg.mouse.move(1, 1)
            if w < 900:
                pg.evaluate("document.querySelector('#edBanner').scrollIntoView()")
                pg.wait_for_timeout(500)
            shot(pg, "model")
            pg.close()
            # 5. a brief that cannot fit, with the ways out
            pg = b.new_page(viewport={"width": w, "height": h}, reduced_motion="reduce")
            pg.goto(real)
            pg.wait_for_selector("#dzBrief")
            fill(pg, "20'", "30'", 3, 1, {"parking", "pooja", "sitout"})
            pg.click("#dzBrief button.primary")
            pg.wait_for_selector("#dzResH", timeout=120000)
            pg.wait_for_timeout(800)
            pg.mouse.move(1, 1)
            pg.evaluate("document.querySelector('.dzno').scrollIntoView({block: 'center'})")
            pg.wait_for_timeout(300)
            shot(pg, "refused")
            pg.close()
        b.close()


if __name__ == "__main__":
    main(*sys.argv[1:4])

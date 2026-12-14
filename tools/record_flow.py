"""Record "Describe your house" from start to finish as a silent clip for the README: the sentence, the brief, the live
stages, the three plans, "Use this plan", the house in 3D with its starting look, and a palette change.

  python3 tools/record_flow.py http://127.0.0.1:8811/ OUT_DIR

Run it against tests/fixtures/design/replay_server.py: the real server and solver, with the sentence read from a recorded
answer, so no model call is made; the standard room list is chosen. Frames come from the browser as JPEG (Chrome's
screencast) and are encoded once by ffmpeg into flow.mp4 (1280 x 720, silent) and flow.gif. The placing stage plays at four times
its real speed, to keep the clip short; the times on screen are the real ones. Needs Playwright, Chrome and ffmpeg.
Recording takes CPU from the solver on a small machine, so the browser and this script run at a low priority.
"""
import base64
import os
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

TEXT = "30 by 40 feet plot facing east, ground plus one, 3 bedrooms, parking for one car, a pooja room"
STAGES_SPEED = 4.0


def main(url, out):
    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    frames, fast = [], []  # (time, path); [(start, end)] stretches played at STAGES_SPEED
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        # the browser yields to the server: recording must not take the solver's time on a small machine
        subprocess.run("for p in $(pgrep -f 'chrom'); do renice -n 15 -p $p >/dev/null 2>&1; done", shell=True)
        os.nice(10)
        ctx = b.new_context(viewport={"width": 1280, "height": 720})
        ctx.add_init_script("localStorage.setItem('dw.units', 'ft');")
        pg = ctx.new_page()
        pg.goto(url)
        pg.wait_for_selector("#dzText")
        pg.wait_for_timeout(600)
        cdp = ctx.new_cdp_session(pg)

        def on_frame(ev):
            path = os.path.join(out, "frames", "%05d.jpg" % len(frames))
            with open(path, "wb") as f:
                f.write(base64.b64decode(ev["data"]))
            frames.append((time.time(), path))
            try:
                cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
            except Exception:  # the page closed while a frame was on its way
                pass

        cdp.on("Page.screencastFrame", on_frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85, "maxWidth": 1280, "maxHeight": 720, "everyNthFrame": 2})
        pg.wait_for_timeout(800)
        pg.click("#dzText")
        pg.keyboard.type(TEXT, delay=10)
        pg.wait_for_timeout(500)
        pg.click("form.dzform button.primary")
        pg.wait_for_selector(".dzst.run[data-id=placing]", timeout=30000)
        t0 = time.time()
        pg.wait_for_selector("#dzResH", timeout=120000)
        fast.append((t0, time.time()))
        pg.wait_for_timeout(1200)
        pg.mouse.move(640, 400)
        for _ in range(6):
            pg.mouse.wheel(0, 120)
            pg.wait_for_timeout(120)
        pg.wait_for_timeout(1500)
        pg.locator("#dzPlan0 .dzzoom").click()
        pg.wait_for_timeout(1500)
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(400)
        pg.locator("#dzPlan0 .dzinfo button.primary").click()
        pg.wait_for_selector("#viewer.live canvas", timeout=60000)
        pg.wait_for_timeout(900)
        pg.evaluate("document.querySelector('#pane').scrollTo({top: document.querySelector('#edBanner').offsetTop - 8})")
        pg.wait_for_timeout(2600)
        pg.locator(".ebpal", has_text="Sea blue and white").click()
        pg.wait_for_timeout(1300)
        if pg.locator("#edmsg .x").is_visible():
            pg.locator("#edmsg .x").click()
        pg.wait_for_timeout(1700)
        cdp.send("Page.stopScreencast")
        b.close()
    # each frame lasts until the next one, in clip time
    def clip(t):
        out_t, last = 0.0, frames[0][0]
        for a, e in fast:
            if t <= a:
                break
            out_t += max(0, a - last) + (min(t, e) - a) / STAGES_SPEED
            last = min(t, e)
        return out_t + max(0, t - last)
    lst = os.path.join(out, "frames.txt")
    with open(lst, "w") as f:
        for i, (t, path) in enumerate(frames):
            nxt = frames[i + 1][0] if i + 1 < len(frames) else t + 0.5
            f.write("file '%s'\nduration %.4f\n" % (os.path.abspath(path), max(clip(nxt) - clip(t), 0.001)))
        f.write("file '%s'\n" % os.path.abspath(frames[-1][1]))
    graph = ("[0]fps=30,scale=1280:720:flags=lanczos,split[v][g];"
             "[g]fps=10,scale=720:-1:flags=lanczos,split[g1][g2];[g1]palettegen=max_colors=96[p];[g2][p]paletteuse=dither=bayer:bayer_scale=4[gif]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-filter_complex", graph,
                    "-map", "[v]", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", os.path.join(out, "flow.mp4"),
                    "-map", "[gif]", os.path.join(out, "flow.gif")], check=True)
    print("%d frames, clip %.1f s" % (len(frames), clip(frames[-1][0]) + 0.5))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

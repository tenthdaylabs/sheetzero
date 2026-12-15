"""Record a short silent clip of seeing a house in the live 3D view, for the README: one spin round the house, a step
inside the living room, a look round, through a door to the kitchen, back outside, and a cutaway of each storey.

  python3 tools/record_inside.py http://127.0.0.1:8777/ OUT_DIR ["Design name"]

Run it against a running SheetZero with the design open in the rail (the first design, or the one named). No Blender
build is needed: everything shown is the live view. Frames come from the browser as JPEG (Chrome's screencast) and are
encoded once by ffmpeg into inside.mp4 (1280 x 720, silent) and inside.gif. The spin plays at twice its real speed to
keep the clip short. Needs Playwright, Chrome and ffmpeg. The browser runs at a low priority, so a Blender render on
the same computer keeps its time.
"""
import base64
import os
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

SPIN_SPEED = 2.0


def main(url, out, name=None):
    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    frames, fast = [], []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        subprocess.run("for p in $(pgrep -f 'chrom'); do renice -n 15 -p $p >/dev/null 2>&1; done", shell=True)
        os.nice(10)
        ctx = b.new_context(viewport={"width": 1280, "height": 720})
        ctx.add_init_script("localStorage.setItem('dw.units', 'm');")
        pg = ctx.new_page()
        pg.goto(url)
        pg.wait_for_selector(".proj")
        (pg.locator(".proj", has_text=name).first if name else pg.locator(".proj").first).click()
        pg.click("text=3D model")
        pg.wait_for_selector("#edRoom option[value]:not([value=''])", state="attached", timeout=60000)
        # the view as large as the window allows: the bar of controls at the top, the side panel out of the way
        pg.add_style_tag(content=".edpanel{display:none}.editor{grid-template-columns:1fr!important}.head,.tabs,.progress,.jobmsg{display:none}"
                                 "#viewer.live{height:calc(100vh - 140px)!important}#rail{display:none}body{grid-template-columns:1fr}")
        pg.wait_for_timeout(1500)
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
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85, "maxWidth": 1280, "maxHeight": 720, "everyNthFrame": 1})
        pg.wait_for_timeout(1000)
        pg.click("#edSpin")
        pg.wait_for_timeout(900)
        t0 = time.time()
        pg.wait_for_function("document.querySelector('#edSpin').textContent === 'Spin round'", timeout=60000)
        fast.append((t0, time.time()))
        pg.wait_for_timeout(600)
        living = pg.evaluate("[...document.querySelectorAll('#edRoom option')].find(o => /living/i.test(o.textContent))?.value || "
                             "document.querySelector('#edRoom option[value]:not([value=\"\"])').value")
        pg.select_option("#edRoom", living)
        pg.wait_for_timeout(2600)
        box = pg.locator("#viewer canvas").bounding_box()
        x, y = box["x"] + box["width"] * 0.7, box["y"] + box["height"] * 0.35
        pg.mouse.move(x, y)
        pg.mouse.down()
        for i in range(1, 13):
            pg.mouse.move(x - i * 30, y)
        pg.mouse.up()
        pg.wait_for_timeout(800)
        # through a door to a room with something in it (a kitchen, a dining room or a bedroom before a toilet)
        pg.evaluate("""(() => { const ms = [...document.querySelectorAll('#viewer .waymark.door')];
          const m = ms.find(b => /kitchen|dining|bed/i.test(b.textContent)) || ms.find(b => !/toilet|bath|pooja/i.test(b.textContent)) || ms[0];
          if (m) m.click(); })()""")
        pg.wait_for_timeout(2400)
        pg.click("#edOut")
        pg.wait_for_timeout(2300)
        for b_ in pg.locator("#edCut button").all()[:-1][::-1]:   # top storey first, then down
            b_.click()
            pg.wait_for_timeout(2600)
        pg.locator("#edCut button").last.click()
        pg.wait_for_timeout(1000)
        cdp.send("Page.stopScreencast")
        b.close()

    def clip(t):
        out_t, last = 0.0, frames[0][0]
        for a, e in fast:
            if t <= a:
                break
            out_t += max(0, a - last) + (min(t, e) - a) / SPIN_SPEED
            last = min(t, e)
        return out_t + max(0, t - last)
    lst = os.path.join(out, "frames.txt")
    with open(lst, "w") as f:
        for i, (t, path) in enumerate(frames):
            nxt = frames[i + 1][0] if i + 1 < len(frames) else t + 0.5
            f.write("file '%s'\nduration %.4f\n" % (os.path.abspath(path), max(clip(nxt) - clip(t), 0.001)))
        f.write("file '%s'\n" % os.path.abspath(frames[-1][1]))
    graph = ("[0]fps=30,scale=1280:720:flags=lanczos,split[v][g];"
             "[g]fps=10,scale=720:-1:flags=lanczos,split[g1][g2];[g1]palettegen=max_colors=128[p];[g2][p]paletteuse=dither=bayer:bayer_scale=4[gif]")
    subprocess.run(["nice", "-n", "15", "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-filter_complex", graph,
                    "-map", "[v]", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", os.path.join(out, "inside.mp4"),
                    "-map", "[gif]", os.path.join(out, "inside.gif")], check=True)
    print("%d frames, clip %.1f s" % (len(frames), clip(frames[-1][0]) + 0.5))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)

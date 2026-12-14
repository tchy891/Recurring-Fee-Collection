# -*- coding: utf-8 -*-
"""Font colour, and the console blue, on the Appearance screen.

The browser part needs the app on 8780 and Playwright; it is skipped if
either is missing. It puts the account back to the defaults when it is done.
"""
import json
import sys
import urllib.error
import urllib.request

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
from rfc import appearance as A                                  # noqa: E402
import web                                                       # noqa: E402

web.app.config["TESTING"] = True
fails = []
SHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")


def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)


def contrast(a, b):
    la, lb = A.luminance(a), A.luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def prop(css, name, block=0):
    """What a custom property ends up as in the light (0) or dark (1) block.

    A property can be written more than once in a block - a chosen ground
    writes the text colour, and a chosen ink writes it again afterwards. The
    browser takes the last one, so this does too.
    """
    part = css.split(':root')[1 + block]
    return part.split(name + ":")[-1].split(";")[0]


print()
print("== 1. The colour from the console banner is one of the choices")
names = {value: name for value, name, _ in A.ACCENT_PRESETS}
check("KONA Sky is offered, at the blue the banner is drawn in",
      names.get("#26A7FF"), "KONA Sky")
check("and the console's own ground is offered as a background",
      [n for v, n, _ in A.BACKGROUND_PRESETS if v == "#0A1620"], ["Console night"])

sky = A.css(A.clean({"accent": "#26A7FF"}))
check("a button keeps exactly that blue", prop(sky, "--accent-fill"), "#26A7FF")
check("with a dark label on it, which is what reads on a bright fill",
      (prop(sky, "--on-accent"), contrast(prop(sky, "--on-accent"), "#26A7FF") > 4.5),
      ("#14101F", True))
check("and as text it is taken down until it can be read on a white page",
      (prop(sky, "--accent") != "#26A7FF",
       contrast(prop(sky, "--accent"), "#FFFFFF") > 4.5), (True, True))
check("the darker presets are left exactly as they are",
      [prop(A.css(A.clean({"accent": v})), "--accent") for v, _, _ in A.ACCENT_PRESETS
       if v != "#26A7FF"],
      [v for v, _, _ in A.ACCENT_PRESETS if v != "#26A7FF"])

print()
print("== 2. The font colour")
check("it starts off following the theme", A.DEFAULTS["font_color"], "")
check("and the screen offers a handful of inks",
      (len(A.FONT_COLOUR_PRESETS) >= 5, A.FONT_COLOUR_PRESETS[0][0]), (True, ""))

plain = A.css(A.clean({}))
check("nothing is written over the theme's own ink while it is off",
      ("--text:" in plain), False)

navy = A.css(A.clean({"font_color": "#243447"}))
check("a chosen ink is the body text, in both themes",
      (prop(navy, "--text"), prop(navy, "--text", 1) != ""), ("#243447", True))
check("the quieter inks are the same colour, further away",
      (prop(navy, "--text-soft") != prop(navy, "--text"),
       prop(navy, "--muted") != prop(navy, "--text-soft")), (True, True))

for value, name, _ in A.FONT_COLOUR_PRESETS:
    if not value:
        continue
    css = A.css(A.clean({"font_color": value}))
    light, dark = prop(css, "--text"), prop(css, "--text", 1)
    check("%s reads on a light page and on a dark one" % name,
          (contrast(light, "#FFFFFF") > 4.5, contrast(dark, "#14101F") > 4.5),
          (True, True))

pale = A.css(A.clean({"font_color": "#E8F3F9"}))
check("a near-white ink is darkened for the light theme and kept for the dark",
      (prop(pale, "--text") != "#E8F3F9", prop(pale, "--text", 1)),
      (True, "#E8F3F9"))
black = A.css(A.clean({"font_color": "#000000"}))
check("and a black one is kept for the light theme and lifted for the dark",
      (prop(black, "--text"), prop(black, "--text", 1) != "#000000"),
      ("#000000", True))

check("a colour that is not a colour is ignored",
      A.clean({"font_color": "rgb(1,2,3)"})["font_color"], "")
on_night = A.css(A.clean({"background": "#0A1620", "font_color": "#243447"}))
check("an ink on a near-black page of their own choosing is lifted to be read",
      (prop(on_night, "--text") != "#243447",
       contrast(prop(on_night, "--text"), "#0A1620") > 4.5), (True, True))
check("and the same ink on a pale page is left where it is",
      prop(A.css(A.clean({"background": "#F1F6FB", "font_color": "#243447"})), "--text"),
      "#243447")

print()
print("== 3. The screen itself")
with web.app.test_client() as cl:
    cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"})
    page = cl.get("/appearance.html").get_data(as_text=True)
    check("there is a font colour panel", "Font colour" in page, True)
    check("with the inks on it",
          all(n in page for _, n, _ in A.FONT_COLOUR_PRESETS if n != "Theme default"),
          True)
    check("a box to pick any other", 'id="font_color"' in page, True)
    check("and the KONA Sky swatch on the same screen", "KONA Sky" in page, True)
    inks = len([v for v, _, _ in A.FONT_COLOUR_PRESETS if v])
    grounds = len([v for v, _, _ in A.BACKGROUND_PRESETS if v])
    check("the swatches and the colour boxes do not share a name",
          (page.count('name="font_color"'), page.count('name="font_color_pick"'),
           page.count('name="background"'), page.count('name="background_pick"')),
          (1, inks, 1, grounds))

    cl.post("/appearance.html", data={"accent": "#26A7FF", "font_color": "#243447",
                                      "font": "segoe", "shape": "pill",
                                      "background_default": "on"})
    saved = A.get("admin")
    check("saving keeps both", (saved["accent"], saved["font_color"]),
          ("#26A7FF", "#243447"))
    page = cl.get("/appearance.html").get_data(as_text=True)
    check("and the screen says what is in use", "#243447" in page, True)

    cl.post("/appearance.html", data={"accent": "#5B3F94", "font": "segoe",
                                      "shape": "pill", "background_default": "on",
                                      "font_color_default": "on"})
    check("switching it back to the theme's ink empties it",
          A.get("admin")["font_color"], "")

print()
print("== 4. The sign-in page writes in the button's colour")
cyan = A.css(A.clean({"accent": "#03000A", "button_color": "#66DBEA"}))
check("the dark theme writes in exactly the colour the button is filled with",
      (prop(cyan, "--fill-ink", 1), prop(cyan, "--accent-fill", 1)),
      ("#66DBEA", "#66DBEA"))
check("and the light theme takes it down until it can be read on a pale page",
      (prop(cyan, "--fill-ink") != "#66DBEA",
       contrast(prop(cyan, "--fill-ink"), A.GROUND_LIGHT) > 3.9,
       prop(cyan, "--accent-fill")), (True, True, "#66DBEA"))
check("a near-black accent is lifted for the dark theme, so it is not lost in it",
      contrast(prop(cyan, "--accent", 1), A.GROUND_DARK) > 3.9, True)
for value, name, _ in A.ACCENT_PRESETS:
    css = A.css(A.clean({"accent": value}))
    check("%s can be read as writing in both themes" % name,
          (contrast(prop(css, "--fill-ink"), A.GROUND_LIGHT) > 3.9,
           contrast(prop(css, "--fill-ink", 1), A.GROUND_DARK) > 3.9), (True, True))

print()
print("   and RECO is glazed in the same colour")
glazed = A.css(A.clean({"accent": "#03000A", "button_color": "#66DBEA"}))
check("the glaze is the button colour, lightened, in both themes",
      (prop(glazed, "--reco-gloss"), prop(glazed, "--reco-gloss", 1)),
      (A.shade("#66DBEA", 1.22), A.shade("#66DBEA", 1.34)))
check("and the halo around it comes from the button too",
      ("102,219,234" in prop(glazed, "--reco-glow"),
       "102,219,234" in prop(glazed, "--reco-glow", 1)), (True, True))
check("while the body keeps a colour of its own, off the accent",
      prop(glazed, "--reco-skin") in (prop(glazed, "--reco-gloss"), "#66DBEA"), False)
other = A.css(A.clean({"accent": "#03000A", "button_color": "#B45309"}))
check("a different button colour glazes it differently, body unchanged",
      (prop(other, "--reco-gloss") != prop(glazed, "--reco-gloss"),
       prop(other, "--reco-skin") == prop(glazed, "--reco-skin")), (True, True))

print()
print("== 5. In a real browser")
try:
    urllib.request.urlopen("http://127.0.0.1:8780/login.html", timeout=3).read()
    from playwright.sync_api import sync_playwright
except (urllib.error.URLError, OSError, ImportError) as exc:
    print("   [skip]  %r" % (exc,))
else:
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 1440, "height": 900},
                             reduced_motion="reduce")
        pg = ctx.new_page()
        pg.goto("http://127.0.0.1:8780/login.html")
        pg.fill('input[name="username"]', "admin")
        pg.fill('input[name="password"]', "rfc@2025")
        pg.click(".gate__go")
        pg.wait_for_url("**/schedule.html", timeout=8000)

        def ink():
            return pg.evaluate("getComputedStyle(document.querySelector('.page-sub')"
                               " || document.body).color")

        pg.goto("http://127.0.0.1:8780/appearance.html")
        pg.wait_for_timeout(500)
        was = ink()
        pg.screenshot(path=SHOT + r"\appearance-ink.png", full_page=True)

        pg.evaluate("""() => {
            const pick = [...document.querySelectorAll('input[name=font_color_pick]')]
                .find(i => i.value.toUpperCase() === '#3A2B26');
            pick.click();
            const sky = [...document.querySelectorAll('input[name=accent]')]
                .find(i => i.value.toUpperCase() === '#26A7FF');
            sky.checked = true;
        }""")
        with pg.expect_navigation():
            pg.click('button[type="submit"].btn--primary')
        pg.wait_for_timeout(600)
        check("picking an ink changes what the page is written in",
              ink() != was, True)
        check("the swatch filled the colour box in",
              pg.input_value("#font_color").upper(), "#3A2B26")
        check("and the box is no longer switched off",
              pg.is_disabled("#font_color"), False)
        check("the blue arrived with it",
              pg.evaluate("getComputedStyle(document.documentElement)"
                          ".getPropertyValue('--accent-fill').trim().toUpperCase()"),
              "#26A7FF")
        check("a filled button carries that blue, with a dark label",
              pg.evaluate("""() => {
                  const b = document.querySelector('.btn--primary');
                  const s = getComputedStyle(b);
                  return [s.backgroundColor, s.color];
              }"""), ["rgb(38, 167, 255)", "rgb(20, 16, 31)"])
        pg.screenshot(path=SHOT + r"\appearance-sky.png", full_page=True)

        # and the sign-in page wears it too
        pg.goto("http://127.0.0.1:8780/schedule.html")
        pg.wait_for_timeout(300)
        check("every screen wears the ink, not just this one",
              pg.evaluate("getComputedStyle(document.documentElement)"
                          ".getPropertyValue('--text').trim().toUpperCase()"), "#3A2B26")

        # The whole way round, through the server rather than a handed-in
        # stylesheet: save a look, sign out, and see the sign-in page wearing
        # it. A property the running server does not write yet shows up here.
        pg.goto("http://127.0.0.1:8780/appearance.html")
        pg.evaluate("try{localStorage.setItem('rfcTheme','dark')}catch(e){}")
        pg.reload()
        pg.wait_for_timeout(400)
        pg.evaluate("""() => {
            document.getElementById('accent_custom').value = '#66E7F0';
            const other = document.getElementById('accent_other');
            other.value = '#66E7F0'; other.checked = true;
            document.getElementById('button_follows').checked = false;
            const b = document.getElementById('button_color');
            b.disabled = false; b.value = '#72E2E4';
        }""")
        with pg.expect_navigation():
            pg.click('button[type="submit"].btn--primary')
        pg.wait_for_timeout(500)
        served = pg.evaluate("localStorage.getItem('rfcAppearance')")
        check("the look the server writes carries every colour the page needs",
              (served.count("--fill-ink"), served.count("--reco-skin"),
               served.count("--accent-fill")), (2, 2, 4))
        inside_ink = pg.evaluate("getComputedStyle(document.documentElement)"
                                 ".getPropertyValue('--fill-ink').trim().toUpperCase()")
        pg.goto("http://127.0.0.1:8780/logout")
        pg.wait_for_timeout(400)
        pg.goto("http://127.0.0.1:8780/login.html")
        pg.wait_for_timeout(900)
        gate = pg.evaluate("""() => {
            const cs = getComputedStyle(document.documentElement);
            const g = s => getComputedStyle(document.querySelector(s)).color;
            return {ink: cs.getPropertyValue('--fill-ink').trim().toUpperCase(),
                    em: g('.gate__head em'), icon: g('.gate__points svg'),
                    mascot: getComputedStyle(
                        document.querySelector('#botDock .mascot__body')).fill,
                    button: getComputedStyle(
                        document.querySelector('.gate__go')).backgroundColor};
        }""")
        check("the sign-in page is wearing the same look as the application",
              (gate["ink"], gate["ink"] == inside_ink), ("#72E2E4", True))
        check("so the headline and the icons are the button's colour, not the "
              "stylesheet's own",
              (gate["em"], gate["icon"], gate["button"]),
              ("rgb(114, 226, 228)",) * 3)
        check("and the mascot is the one the application draws, not a default",
              gate["mascot"], "rgb(117, 90, 206)")
        pg.screenshot(path=SHOT + r"\gate-saved-look.png")

        pg.goto("http://127.0.0.1:8780/login.html")
        pg.fill('input[name="username"]', "admin")
        pg.fill('input[name="password"]', "rfc@2025")
        pg.click(".gate__go")
        pg.wait_for_url("**/schedule.html", timeout=8000)

        # the sign-in page, in somebody's own colours
        look = A.css(A.clean({"accent": "#03000A", "button_color": "#66DBEA"}))
        for theme in ("dark", "light"):
            seen = ctx.new_page()
            seen.add_init_script(
                "try{localStorage.setItem('rfcTheme',%s);"
                "localStorage.setItem('rfcAppearance',%s)}catch(e){}"
                % (json.dumps(theme), json.dumps(look)))
            seen.goto("http://127.0.0.1:8780/login.html")
            seen.wait_for_timeout(900)
            spots = seen.evaluate("""() => {
                const g = s => getComputedStyle(document.querySelector(s)).color;
                return {head: g('.gate__head em'), icon: g('.gate__points svg'),
                        line1: g('.gate__head'), line: g('.gate__points li'),
                        bold: g('.gate__points li b'), caption: g('.gate__demo-cap b'),
                        text: getComputedStyle(document.documentElement)
                               .getPropertyValue('--text').trim(),
                        soft: getComputedStyle(document.documentElement)
                               .getPropertyValue('--text-soft').trim(),
                        ink: getComputedStyle(document.documentElement)
                               .getPropertyValue('--fill-ink').trim(),
                        button: getComputedStyle(document.querySelector('.gate__go'))
                               .backgroundColor};
            }""")
            check("%s: the second line of the headline and the point icons take "
                  "the colour" % theme,
                  (spots["head"] == spots["icon"], spots["head"] != spots["line1"]),
                  (True, True))
            check("%s: and in the dark theme that is the button's own colour" % theme,
                  (spots["ink"].upper() == "#66DBEA",
                   spots["head"] == spots["button"]),
                  (theme == "dark", theme == "dark"))
            glaze = seen.evaluate("""() => {
                const cs = getComputedStyle(document.documentElement);
                const of = (s, p) => getComputedStyle(document.querySelector(s))[p];
                return {gloss: cs.getPropertyValue('--reco-gloss').trim(),
                        edge: of('.mascot__edge', 'stroke'),
                        rim: of('.mascot__rim-a', 'stopColor'),
                        sheen: of('.mascot__gloss-a', 'stopColor'),
                        body: of('.mascot__body', 'fill')};
            }""")
            check("%s: the glass edge and the reflection are the glaze colour"
                  % theme, (glaze["edge"] == glaze["rim"],
                            glaze["edge"] != glaze["body"]), (True, True))
            check("%s: and the sheen on top is plain light" % theme,
                  glaze["sheen"], "rgb(255, 255, 255)")
            check("%s: the writing itself stays the theme's ink, as on the console"
                  % theme,
                  (spots["bold"] == spots["line1"], spots["line"] != spots["head"],
                   spots["caption"] != spots["head"]), (True, True, True))
            if theme == "light":
                check("light: the button itself still wears the colour chosen",
                      spots["button"], "rgb(102, 219, 234)")
            seen.screenshot(path=SHOT + r"\gate-fill-%s.png" % theme)
            seen.close()

        # put the account back the way it was
        pg.goto("http://127.0.0.1:8780/appearance.html")
        pg.wait_for_timeout(400)
        with pg.expect_navigation():
            pg.click('button[value="reset"]')
        pg.wait_for_timeout(500)
        check("reset puts the whole lot back",
              (A.get("admin")["font_color"], A.get("admin")["accent"]),
              ("", "#5B3F94"))
        br.close()

print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")

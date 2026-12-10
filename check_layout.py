"""
Opens a built report in a real browser at 800x480 and checks that no text is cut off,
off the screen, hidden under the title box or overlapping other text.

  python3 check_layout.py index.html [more.html ...]

Prints one line per problem (as GitHub warnings when run in Actions) and always
exits 0, so a layout problem is flagged but never stops the screen updating.

Needs:  python3 -m pip install playwright   (uses the Chrome already on GitHub's runners)
"""
import os
import pathlib
import shutil
import sys

from playwright.sync_api import sync_playwright

MEASURE = r"""
() => {
  const box = e => { const r = e.getBoundingClientRect(); return {x0: r.left, y0: r.top, x1: r.right, y1: r.bottom}; };
  const texts = [];
  document.querySelectorAll('svg text').forEach(t => {
    const b = box(t);
    if (b.x1 - b.x0 > 0 && t.textContent.trim()) texts.push({s: t.textContent.trim(), ...b});
  });
  const clipped = [];
  document.querySelectorAll('div span').forEach(s => {
    if (s.scrollWidth > s.clientWidth + 1 || s.textContent.endsWith('…')) clipped.push(s.textContent.trim());
  });
  const title = [...document.querySelectorAll('div')].find(d => d.style.position === 'absolute' && d.textContent.trim().startsWith('Dawn chorus'));
  return {texts, clipped, title: title ? box(title) : null};
}"""


def tight(t):
    """Text boxes include room above and below the letters; trim it so stacked lines don't count as touching."""
    h = t["y1"] - t["y0"]
    return {**t, "y0": t["y0"] + h * 0.25, "y1": t["y1"] - h * 0.2}


def overlap(a, b, pad=1):
    return not (a["x1"] <= b["x0"] + pad or a["x0"] >= b["x1"] - pad or
                a["y1"] <= b["y0"] + pad or a["y0"] >= b["y1"] - pad)


def problems(page):
    d = page.evaluate(MEASURE)
    found = []
    words = [t for t in d["texts"] if not t["s"].isdigit()]      # badge numbers sit on purpose on circles
    for t in d["texts"]:
        if t["x0"] < 3 or t["x1"] > 797 or t["y0"] < 3 or t["y1"] > 477:
            found.append(f'off the screen: "{t["s"]}"')
        if t["s"].endswith("…") or "… " in t["s"]:
            found.append(f'shortened to fit: "{t["s"]}"')
        if d["title"] and overlap(t, d["title"]):
            found.append(f'under the title box: "{t["s"]}"')
    for i, a in enumerate(words):
        for b in words[i + 1:]:
            if overlap(tight(a), tight(b)):
                found.append(f'overlapping: "{a["s"]}" and "{b["s"]}"')
    for s in d["clipped"]:
        found.append(f'cut off: "{s}"')
    return found


def main(paths):
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    in_actions = os.environ.get("GITHUB_ACTIONS") == "true"
    total = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome) if chrome else p.chromium.launch()
        page = browser.new_page(viewport={"width": 800, "height": 480})
        for path in paths:
            page.goto(pathlib.Path(path).resolve().as_uri())
            page.wait_for_load_state("networkidle")
            for msg in problems(page):
                total += 1
                print(f"::warning title=Layout ({path})::{msg}" if in_actions else f"{path}: {msg}")
        browser.close()
    print(f"Layout check: {total} problem{'s' if total != 1 else ''} in {len(paths)} page{'s' if len(paths) != 1 else ''}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["index.html"])

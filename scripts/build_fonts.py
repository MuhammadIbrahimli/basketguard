"""Write dashboard/fonts/fonts.css: the bundled woff2 files as @font-face data URIs.

    python3 scripts/build_fonts.py
"""
import base64, os

FONTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dashboard", "fonts")
FACES = [("Source Serif 4", "source-serif-4", (400, 600)),
         ("IBM Plex Sans", "ibm-plex-sans", (400, 600)),
         ("IBM Plex Mono", "ibm-plex-mono", (400, 500))]


def main():
    rules = []
    for family, stem, weights in FACES:
        for w in weights:
            with open(os.path.join(FONTS, f"{stem}-latin-{w}-normal.woff2"), "rb") as f:
                data = base64.b64encode(f.read()).decode()
            rules.append(f'@font-face{{font-family:"{family}";font-style:normal;font-weight:{w};font-display:swap;'
                         f'src:url(data:font/woff2;base64,{data}) format("woff2")}}')
    with open(os.path.join(FONTS, "fonts.css"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(rules) + "\n")
    print(f"wrote fonts.css with {len(rules)} faces")


if __name__ == "__main__":
    main()

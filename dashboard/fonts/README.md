# Fonts

The dashboard and the API explorer use three open fonts, embedded in the pages so they work offline and need no font service.

| File | Made from | License |
| --- | --- | --- |
| BasketGuardSerif-SemiBold.woff2 | Source Serif 4, SemiBold (Adobe) | [OFL-Source-Serif-4.txt](OFL-Source-Serif-4.txt) |
| BasketGuardSans-Regular.woff2, BasketGuardSans-SemiBold.woff2 | IBM Plex Sans (IBM) | [OFL-IBM-Plex.txt](OFL-IBM-Plex.txt) |
| BasketGuardMono-Regular.woff2, BasketGuardMono-Medium.woff2 | IBM Plex Mono (IBM) | [OFL-IBM-Plex.txt](OFL-IBM-Plex.txt) |

They are cut down to Latin letters, digits and punctuation to keep the page small. Because they are modified, they are renamed "BasketGuard Serif / Sans / Mono", as the SIL Open Font License asks for fonts with a Reserved Font Name ("Source", "Plex"). The license files stay with them.

After changing a font file, run `python3 scripts/inline_fonts.py` to embed it again in `dashboard/index.html` and `dashboard/docs.html`.

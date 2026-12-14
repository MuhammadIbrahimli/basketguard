# Dashboard fonts

Source Serif 4, IBM Plex Sans and IBM Plex Mono, latin subsets, all under the SIL Open Font
License 1.1 (see the `LICENSE-*.txt` files). The files come from the
`@fontsource/source-serif-4` 5.3.2, `@fontsource/ibm-plex-sans` 5.3.1 and
`@fontsource/ibm-plex-mono` 5.3.2 packages.

`fonts.css` holds the same files as data URIs. The app puts it into each page as it serves it,
so nothing is loaded from outside and the dashboard works offline. After changing a font, run
`python3 scripts/build_fonts.py`.

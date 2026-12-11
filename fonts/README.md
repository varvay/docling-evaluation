# Fonts

The generator renders every PDF and image with these bundled fonts, so the test set generates the same way on any machine. All of them allow redistribution and embedding in documents.

| Role | Font | Version | Licence | Source |
|---|---|---|---|---|
| serif (baseline) | Liberation Serif (regular, bold, italic, bold italic) | 2.1.5 | SIL OFL 1.1 ([LICENSE-Liberation.txt](LICENSE-Liberation.txt)) | github.com/liberationfonts/liberation-fonts |
| sans | Liberation Sans | 2.1.5 | SIL OFL 1.1 | same |
| mono (code) | Liberation Mono | 2.1.5 | SIL OFL 1.1 | same |
| decorative | Great Vibes | Google Fonts | SIL OFL 1.1 ([OFL-GreatVibes.txt](OFL-GreatVibes.txt)) | github.com/google/fonts (ofl/greatvibes) |
| CJK | Noto Sans SC, subset | Google Fonts | SIL OFL 1.1 ([OFL-NotoSansSC.txt](OFL-NotoSansSC.txt)) | github.com/google/fonts (ofl/notosanssc) |
| symbols and checkbox glyphs | DejaVu Sans | 2.37 | Bitstream Vera / DejaVu licence ([LICENSE-DejaVu.txt](LICENSE-DejaVu.txt)) | github.com/dejavu-fonts/dejavu-fonts |

Liberation fonts are metric-compatible with Times New Roman, Arial and Courier New, so layouts match documents set in those fonts.

`NotoSansSC-Subset.ttf` holds only the characters the test set uses. It keeps the name Noto Sans SC; the font's only Reserved Font Name is "Source", which it does not use. After changing the CJK text in `generator/crosscut.py`, rebuild it from the full font:

```sh
uv run tools/subset_cjk_font.py path/to/NotoSansSC[wght].ttf
```

`tests/test_fonts.py` checks that every character a PDF or image case renders exists in the font that renders it.

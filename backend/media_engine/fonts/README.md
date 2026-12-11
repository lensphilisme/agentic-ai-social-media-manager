# Bundled fonts for the template bank.
#
# Every font here is SIL Open Font License 1.1 (OFL) and bundled locally —
# the renderers NEVER fetch a font at render time (no network on the render
# path). Sources (exact files, fetched 2026-11-29 from the google/fonts
# GitHub repo, main branch — see docs/TEMPLATE-BANK.md for versions):
#
# - PlayfairDisplay.ttf — google/fonts ofl/playfairdisplay (variable, wght)
# - Montserrat.ttf — google/fonts ofl/montserrat (variable, wght)
# - Oswald.ttf — google/fonts ofl/oswald (variable, wght)
# - Caveat.ttf — google/fonts ofl/caveat (variable, wght)
# - Archivo[wdth,wght].ttf — google/fonts ofl/archivo (variable, wght+wdth)
# - ArchivoBlack-Regular.ttf — google/fonts ofl/archivoblack (static)
# - Inter[opsz,wght].ttf — google/fonts ofl/inter (variable, opsz+wght)
# - IBMPlexMono-Regular.ttf / IBMPlexMono-Bold.ttf — google/fonts
#   ofl/ibmplexmono (static)
# - SourceSerif4[opsz,wght].ttf / SourceSerif4-Italic[opsz,wght].ttf —
#   google/fonts ofl/sourceserif4 (variable, wght+opsz)
#
# Two locations are searched: the original providers/fonts/ dir (the four
# Phase 2 fonts) and this dir, backend/media_engine/fonts/ (the full bank).
# The frontend Satori route uses its own copy in frontend/web/public/fonts/.
# Keep the three copies in sync when a font is added or replaced.

- Playfair Display — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/playfairdisplay — `PlayfairDisplay.ttf` (variable wght; the file vendored in Phase 2)
- Montserrat — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/montserrat — `Montserrat.ttf` (variable wght; vendored in Phase 2)
- Oswald — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/oswald — `Oswald.ttf` (variable wght; vendored in Phase 2)
- Caveat — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/caveat — `Caveat.ttf` (variable wght; vendored in Phase 2)
- Archivo — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/archivo — `Archivo[wdth,wght].ttf` (variable wght 100–900, wdth 62–125; fetched 2026-11-29)
- Archivo Black — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/archivoblack — `ArchivoBlack-Regular.ttf` (static; fetched 2026-11-29)
- Inter — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/inter — `Inter[opsz,wght].ttf` (variable opsz 14–32, wght 100–900; fetched 2026-11-29)
- IBM Plex Mono — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/ibmplexmono — `IBMPlexMono-Regular.ttf`, `IBMPlexMono-Bold.ttf` (static; fetched 2026-11-29)
- Source Serif 4 — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/sourceserif4 — `SourceSerif4[opsz,wght].ttf`, `SourceSerif4-Italic[opsz,wght].ttf` (variable wght 200–900, opsz 8–60; fetched 2026-11-29)
- Anton — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/anton — `Anton-Regular.ttf` (static; copied 2026-11-29 from vendor/autoclip assets, which vendors the same OFL file, for the ASS caption templates)

All files are also copied to `frontend/web/public/fonts/` for the Satori
renderer. No font is hotlinked at render time.
- Bebas Neue — OFL-1.1 — https://github.com/google/fonts/tree/main/ofl/bebasneue — `BebasNeue-Regular.ttf` (added via the caption style editor)

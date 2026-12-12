# Kartela brand (owner's decision, 2026-12-12)

The **program** is Kartela. A clinic's own brand (e.g. DREAM's pink logo) stays on *its* documents and is never mixed
with Kartela's.

## The mark

A **K monogram** from the owner's sketch: the stem and the lower leg in one piece, the **upper arm separate**, in dusty
rose. The gap between the arm and the stem is part of the mark: it must stay visible.

| Colour | Hex | Used for |
|---|---|---|
| Navy | `#0F1D2E` | stem and leg, the wordmark, the app icon's square |
| Dusty rose | `#C4A3A3` | the upper arm only |
| White | `#FFFFFF` | stem and leg on navy |

- **Wordmark:** "Kartela" in **Inter SemiBold (600)**, letter-spacing **−3 %** (`letter-spacing: -0.03em`). Inter is
  stored with the program (`static/fonts`, OFL licence).
- **App icon:** white K with the rose arm on a navy rounded square.

## Files

| File | What | When |
|---|---|---|
| `static/brand/kartela-mark.svg` | Navy K, rose arm | On white or light backgrounds (the main version) |
| `static/brand/kartela-mark-white.svg` | White K, rose arm | On navy or dark backgrounds |
| `static/brand/kartela-mark-navy.svg` | All navy, one colour | One-colour printing, stamps, fax, light backgrounds where rose cannot print |
| `static/brand/kartela-mark-all-white.svg` | All white, one colour | One colour on dark photos or navy |
| `templates/partials/kartela_mark.html` | Inline mark; the K takes the text colour, the arm stays rose | Inside the program's pages |
| `static/icons/icon-512.png`, `icon-192.png`, `apple-touch-icon.png` | Phone app icons (full navy square: phones cut their own shape) | Home screen, installed app |
| `static/icons/icon-32.png` | Browser-tab icon: rounded square, mark drawn larger with a wider gap | Favicon |
| `docs/brand/logo-wide.png`, `logo-stacked.png` | The owner's logo sheets | Reference |

The PNG icons are drawn from `kartela-mark.svg` by `python manage.py make_app_icons`: change the SVG, run the command,
never edit the PNGs by hand.

## Rules

1. **The arm is always rose** (`#C4A3A3`) in the coloured versions, or the same single colour as the K in the one-colour
   versions. **Never DREAM's pink**, never another colour.
2. **Minimum size:** the mark 16 px tall on screens (below 32 px use `icon-32.png`, the version with the wider gap),
   8 mm tall in print. The wordmark next to it: at least 12 px.
3. **Clear space** around the mark: at least the width of the stem on every side.
4. Do not stretch, rotate, outline, shadow or recolour the mark; do not close the gap between arm and stem.
5. On DREAM's (or any clinic's) documents — preventivi, receipts, invoices, visit PDFs — only **the clinic's** logo
   appears. Kartela appears in the program: login, menu, page titles, support card.

## Still open (owner's checklist, not blocking)

- A designer's final redraw of the mark (the SVG here is a clean trace of the owner's sketch).
- The trademark check for "Kartela" in Albania.
- The other seat's reference sheet (lockup, symbol alone, white on navy, one colour, sizes 16–48 px, app icon
  16–440 px) can go into `docs/brand/` when shared.

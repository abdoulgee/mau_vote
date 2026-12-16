# MAU VOTE logo

The mark is an **M** for Modibbo Adama University whose last stroke rises into a **tick**, the vote. The gold dot is the ballot being cast. Both colours come from mau.edu.ng.

## Files

| File | Use it for |
|---|---|
| `mau-vote-logo.svg` | Main logo on light backgrounds: letters, documents, slides |
| `mau-vote-logo-white.svg` | Main logo on dark or photo backgrounds |
| `mau-vote-logo-stacked.svg`, `-white.svg` | Square spaces: posters, banners, profile headers |
| `mau-vote-mark.svg` | The mark alone: favicons, avatars, small spaces |
| `mau-vote-app-icon.svg` | Full-bleed square for phone home screens and social profile pictures (the platform rounds the corners) |
| `mau-vote-mark-mono-ink.svg`, `-white.svg` | One-colour printing, stamps, embossing |
| `favicon.ico` | Browser tab icon (16, 32 and 48 px) |
| `png/` | PNG exports of all of the above: marks from 16 to 1024 px, logos at 2x and 4x, transparent backgrounds |

The SVGs are the masters. The lettering is converted to outlines, so they look the same everywhere without installing a font.

## Colours

| Name | Hex | Role |
|---|---|---|
| MAU terracotta | `#d07348` | The tile; the brand colour (mau.edu.ng header) |
| MAU gold | `#f5d060` | The dot only |
| Ink | `#0B0B0C` | Lettering on light backgrounds |
| White | `#FFFFFF` | The M-tick; lettering on dark backgrounds |

## Type

The name is set in **Unbounded SemiBold**, the display face of the app (free on Google Fonts). Body text in the app is Plus Jakarta Sans.

## Rules

- Keep clear space around the logo equal to the height of the dot ×2 on every side.
- Smallest sizes: the mark at 16 px, the horizontal logo at 96 px wide.
- Do not recolour the tile, stretch the logo, add shadows or outlines, or put the colour logo on a busy photo. Use the white version on a dark area of the photo instead.
- The gold dot is always gold, except in the one-colour versions.

## Rebuilding

The app uses the same mark in `frontend/src/components/illustrations.tsx` (`LogoMark`) and `frontend/src/app/icon.svg`. If the mark changes, update those too.

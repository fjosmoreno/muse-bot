# JHOW BOT — motion notes

The landing mascot is a small 2.5D rig built from one render, moved by a web engine in
`web/public/home.js`.

## Layers

| File | What it is |
|---|---|
| `jhow-body.png` | torso, chest badge, shoulder joints (head and arms removed) |
| `jhow-arm-left.png` | left arm with its shoulder cap, pivots at the joint |
| `jhow-arm-right.png` | right arm with its shoulder cap |
| `jhow-head.png` | helmet, ears, face, eye sockets (eyes erased and filled) |
| `jhow-eyes.png` | both irises with pupils and highlights, transparent background |
| `jhow-lids.png` | mechanical shutters with a green seam, transparent background |

All four share the source canvas (1074 × 1464) and stack in that order. Recomposition
against `jhow-mascot.png` differs by a mean of 0.16/255 (head/eyes sockets only).

## Tokens (home.js → `M` and `BLINK`)

| Token | Value | Meaning |
|---|---|---|
| `arrive` | 950 ms | Rise-in and settle on load |
| `breath` | 4200 ms | Breath, 7 px |
| `sway` | 6400 ms | Body sway ±1.2°; head adds the gaze lean |
| `shift` | 8200 ms | Weight shift ±4 px |
| gaze | lag 0.12 | Eyes travel up to 8px, head follows with a small offset; maps the whole viewport |
| arm sway | 3.4–6.4 s | Arms rotate ±3° around the shoulder joint, out of phase |
| arm stretch | 11 s cycle | Both arms open to ~6° for a beat |
| `BLINK.close` | 110 ms | Mechanical shutter closes (ease-in-out); eyes never scale |
| `BLINK.hold` | 40 ms | Closed hold |
| `BLINK.open` | 190 ms | Reopen, slower than closing |
| interval | 3.0–4.8 s | Blink cadence, randomized |

## Rules followed (rossark-motion-skill)

- One clock for the character; one-shot arrival, then idle loops.
- Never frozen: breath, sway, weight, gaze and blinks run out of phase.
- Nothing teleports: gaze and pointer lean are interpolated; pause/resume keeps phase.
- Head rotates around the neck pivot (53% height); eyes sit inside the head layer.
- Arms rotate around shoulder joints (27.9% / 72.1% width, 56.7% height).
- Blink covers the eyes with a shutter; the eyes stay still, so no shadow or drifting.
- Paused off screen and on `document.hidden`; `prefers-reduced-motion` keeps frame 0 still.
- Floating cards breathe out of phase (different durations and delays).
- Motion lives inside the drawing; layout never moves.

## Limits

Ears are part of the head layer (no separate follow-through). The art is a single render,
so head turns are a 2.5D offset, not new views. Arms move up to ~6° before the shoulder
seam becomes visible. Splitting ears and drawing a second head angle would be the next
fidelity step.

## Chat agent rig

The in-app agent avatar (`web/src/companion/JhowRig.tsx`) uses the full-body chat layers
(`jhow-*-chat.webp`: body, both arms, head, eyes, lids) so the character appears in the chat,
not just the face.
It blinks with the mechanical shutters, follows the pointer and tilts the head; the busy
state looks down. It renders only when the companion wears the built-in `pet:orange-cat`
look; custom avatars keep the normal `PetView`. Each visible instance runs one RAF capped at
30 fps, paused off screen/hidden. Under reduced motion the lids stay open (CSS `scaleY(0)`).

## Assets

Served layers are WebP: `<layer>-hd.webp` (720 px wide) for the landing page and
`<layer>-chat.webp` (360 px wide) for the in-app rig; the chat rig uses the full body,
both arms, head, eyes and lids. Original PNGs are kept in `web/art/` and are not served.

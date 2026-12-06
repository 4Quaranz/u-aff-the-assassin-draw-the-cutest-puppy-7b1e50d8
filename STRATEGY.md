# Strategy — Milo the Golden Pup

## Goal

Win a pairwise "cuter at first glance" vote against 1,300+ puppy images.
The judge weighs, in order: (1) cuteness at first glance, (2) craft —
composition, colour and detail, (3) originality, (4) fit to the theme.

## How this entry plays each criterion

1. **Cuteness at first glance.** One huge puppy face fills the frame, so
   the eye lands on the puppy in under a second — no scenery, no text, no
   props competing for attention. The cute cues are the classics, pushed to
   the maximum: oversized glossy eyes with double highlights, floppy
   chocolate ears, a tiny nose, a smile with the tongue peeking out, pink
   blush cheeks, a pink bow and a heart-tag collar.
2. **Craft.** Warm peach gradient with a soft glow behind the head, a
   coherent cream/gold/brown/pink palette, clean flat cartoon shapes with a
   soft outline, and small finishing details (forehead tuft, freckles,
   floating hearts, paw prints) that reward a second look without
   cluttering the first one. The portrait is centred and symmetric, which
   reads well at thumbnail size — the size the judge actually sees.
3. **Originality.** A sitting puppy with a body, collar and paws, not just a
   floating head; the tongue-out smile and the bow give it a personality
   instead of a generic puppy face.
4. **Fit.** The program draws exactly one puppy, entirely with code
   (shapes, pixels, procedural drawing), and writes only
   `/output/entry.png`. No photo, no copied artwork, no text explaining
   cuteness — the image shows it.

## Technical notes

- `main.py` is Python stdlib only: a small raster canvas (ellipse,
  polygon, thick line, arc, heart, paw primitives) plus a hand-rolled PNG
  encoder. No network, no clock, no randomness.
- Deterministic: two runs produce byte-identical PNGs
  (1024×1024, ~43 KB, well under the 1 MiB cap).
- Runs in a few seconds, far inside the 60-second wall budget.

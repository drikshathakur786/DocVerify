"""Generate docs/assets/docverify_concept.gif: human-problem-to-solution story in editorial theme."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1120, 620

# Warm editorial palette matching DocVerify UI
BG = (246, 244, 238)         # #F6F4EE warm alabaster
CARD = (255, 255, 255)       # crisp paper card
CARD_ALT = (239, 235, 226)   # #EFEBE2 muted parchment
BORDER = (214, 211, 205)     # warm hairline
INK = (24, 24, 27)           # #18181B primary ink
MUTED = (100, 100, 110)      # secondary ink
PINE = (20, 83, 45)          # #14532D botanical emerald
PINE_DARK = (11, 46, 26)
PINE_BG = (232, 244, 236)
AMBER = (217, 119, 6)        # #D97706 amber gold
AMBER_BG = (254, 243, 199)
CRIMSON = (153, 27, 27)      # #991B1B crimson
CRIMSON_BG = (254, 226, 226)
SKIN = (242, 194, 158)
SKIN_SHADE = (224, 169, 129)
HAIR = (39, 39, 42)
SHIRT_STRESS = (71, 85, 105)
SHIRT_CALM = (20, 83, 45)


def _font(size: int, *, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        path = "/System/Library/Fonts/SFNSMono.ttf"
    elif bold:
        path = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
    else:
        path = "/System/Library/Fonts/SFNS.ttf"
    return ImageFont.truetype(path, size=size)


F_TITLE = _font(26, bold=True)
F_SUB = _font(15)
F_H2 = _font(18, bold=True)
F_BODY = _font(15)
F_BODY_B = _font(15, bold=True)
F_MONO = _font(13, mono=True)
F_SMALL = _font(13, bold=True)


def _round_rect(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    fill: tuple[int, int, int],
    outline: tuple[int, int, int] | None = None,
    radius: int = 14,
    width: int = 2,
) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _pill(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    fg: tuple[int, int, int],
    bg: tuple[int, int, int],
) -> None:
    x, y = xy
    bbox = draw.textbbox((0, 0), text, font=F_SMALL)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    px, py = 10, 5
    _round_rect(draw, (x, y, x + tw + 2 * px, y + th + 2 * py), fill=bg, outline=fg, radius=9, width=1)
    draw.text((x + px, y + py - 1), text, font=F_SMALL, fill=fg)


def _draw_logo(draw: ImageDraw.ImageDraw, x: int, y: int, size: int = 38) -> None:
    _round_rect(draw, (x, y, x + size, y + size), fill=PINE, outline=PINE_DARK, radius=9, width=1)
    dl, dt, dr, db = x + 10, y + 7, x + size - 11, y + size - 8
    draw.polygon([(dl, dt), (dr - 6, dt), (dr, dt + 6), (dr, db), (dl, db)], fill=BG)
    draw.line([(x + 14, y + 16), (x + 23, y + 16)], fill=INK, width=2)
    draw.line([(x + 14, y + 21), (x + 21, y + 21)], fill=MUTED, width=2)
    cx, cy = x + size - 10, y + size - 10
    draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=PINE_DARK)
    draw.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=AMBER)
    draw.line([(cx - 3, cy), (cx - 1, cy + 2), (cx + 3, cy - 2)], fill=CARD, width=2)


def _draw_header(draw: ImageDraw.ImageDraw, step_idx: int, subtitle: str) -> None:
    _draw_logo(draw, 36, 20, 40)
    draw.text((88, 22), "DocVerify", font=F_TITLE, fill=PINE)
    draw.text(
        (232, 29),
        "From contract anxiety to verified clarity",
        font=F_SUB,
        fill=MUTED,
    )

    steps = ["1. The Panic", "2. Upload to DocVerify", "3. Verify & Catch Errors", "4. Solved with Proof"]
    sx = 36
    for i, lbl in enumerate(steps):
        active = i == step_idx
        fg = CARD if active else MUTED
        bg = PINE if active else CARD_ALT
        outline = PINE if active else BORDER
        bbox = draw.textbbox((0, 0), lbl, font=F_SMALL)
        w = (bbox[2] - bbox[0]) + 22
        _round_rect(draw, (sx, 72, sx + w, 99), fill=bg, outline=outline, radius=9, width=1)
        draw.text((sx + 11, 78), lbl, font=F_SMALL, fill=fg)
        sx += w + 10

    draw.text((740, 77), subtitle, font=F_BODY_B, fill=PINE)


def _draw_person_tensed(draw: ImageDraw.ImageDraw, cx: int, cy: int, frame_tick: int) -> None:
    """Illustrate a stressed person at a desk surrounded by messy contract pages."""
    # Desk
    _round_rect(draw, (cx - 165, cy + 75, cx + 165, cy + 100), fill=CARD_ALT, outline=BORDER, radius=6, width=2)

    # Messy paper stacks on desk
    for ox, oy, col in [(-140, 45, CRIMSON), (95, 48, AMBER), (-125, 60, BORDER)]:
        _round_rect(draw, (cx + ox, cy + oy, cx + ox + 52, cy + oy + 30), fill=CARD, outline=col, radius=4, width=2)
        draw.line([(cx + ox + 8, cy + oy + 10), (cx + ox + 40, cy + oy + 10)], fill=MUTED, width=2)
        draw.line([(cx + ox + 8, cy + oy + 18), (cx + ox + 32, cy + oy + 18)], fill=MUTED, width=2)

    # Shoulders / Torso
    draw.rounded_rectangle((cx - 56, cy + 12, cx + 56, cy + 78), radius=26, fill=SHIRT_STRESS)
    # Neck
    draw.rectangle((cx - 12, cy - 6, cx + 12, cy + 16), fill=SKIN_SHADE)
    # Head
    draw.ellipse((cx - 34, cy - 66, cx + 34, cy + 4), fill=SKIN, outline=INK, width=2)
    # Hair
    draw.chord((cx - 35, cy - 72, cx + 35, cy - 22), start=180, end=360, fill=HAIR)

    # Tensed eyebrows (angled inward) & wide worried eyes
    draw.line([(cx - 20, cy - 42), (cx - 7, cy - 36)], fill=INK, width=3)
    draw.line([(cx + 20, cy - 42), (cx + 7, cy - 36)], fill=INK, width=3)
    draw.ellipse((cx - 17, cy - 34, cx - 9, cy - 26), fill=INK)
    draw.ellipse((cx + 9, cy - 34, cx + 17, cy - 26), fill=INK)
    # Wavy stressed mouth
    draw.arc((cx - 14, cy - 18, cx + 14, cy - 6), start=190, end=350, fill=CRIMSON, width=3)

    # Hands gripping sides of head
    draw.ellipse((cx - 48, cy - 44, cx - 28, cy - 14), fill=SKIN, outline=INK, width=2)
    draw.ellipse((cx + 28, cy - 44, cx + 48, cy - 14), fill=SKIN, outline=INK, width=2)
    draw.line([(cx - 46, cy + 18), (cx - 40, cy - 16)], fill=SHIRT_STRESS, width=14)
    draw.line([(cx + 46, cy + 18), (cx + 40, cy - 16)], fill=SHIRT_STRESS, width=14)

    # Animated sweat drop + stress squiggle
    drop_y = cy - 52 + (frame_tick % 2) * 5
    draw.polygon([(cx + 42, drop_y), (cx + 37, drop_y + 11), (cx + 47, drop_y + 11)], fill=(59, 130, 246))
    draw.ellipse((cx + 37, drop_y + 7, cx + 47, drop_y + 16), fill=(59, 130, 246))


def _draw_person_relieved(draw: ImageDraw.ImageDraw, cx: int, cy: int) -> None:
    """Illustrate a calm, smiling person with verified clean results."""
    # Desk
    _round_rect(draw, (cx - 165, cy + 75, cx + 165, cy + 100), fill=CARD_ALT, outline=BORDER, radius=6, width=2)

    # Coffee mug on desk
    _round_rect(draw, (cx + 98, cy + 42, cx + 132, cy + 75), fill=AMBER, outline=INK, radius=5, width=2)
    draw.arc((cx + 126, cy + 48, cx + 142, cy + 68), start=270, end=90, fill=INK, width=2)
    # Warm steam curl
    draw.arc((cx + 104, cy + 20, cx + 114, cy + 38), start=90, end=270, fill=MUTED, width=2)
    draw.arc((cx + 116, cy + 20, cx + 126, cy + 38), start=270, end=90, fill=MUTED, width=2)

    # Shoulders / Torso
    draw.rounded_rectangle((cx - 56, cy + 12, cx + 56, cy + 78), radius=26, fill=SHIRT_CALM)
    # Neck
    draw.rectangle((cx - 12, cy - 6, cx + 12, cy + 16), fill=SKIN_SHADE)
    # Head
    draw.ellipse((cx - 34, cy - 66, cx + 34, cy + 4), fill=SKIN, outline=INK, width=2)
    draw.chord((cx - 35, cy - 72, cx + 35, cy - 22), start=180, end=360, fill=HAIR)

    # Relaxed arched brows + smiling eyes + smile
    draw.arc((cx - 21, cy - 42, cx - 7, cy - 33), start=190, end=350, fill=INK, width=2)
    draw.arc((cx + 7, cy - 42, cx + 21, cy - 33), start=190, end=350, fill=INK, width=2)
    draw.ellipse((cx - 17, cy - 33, cx - 9, cy - 25), fill=INK)
    draw.ellipse((cx + 9, cy - 33, cx + 17, cy - 25), fill=INK)
    draw.arc((cx - 14, cy - 22, cx + 14, cy - 6), start=15, end=165, fill=PINE_DARK, width=3)

    # Clean green verified check badge beside person
    draw.ellipse((cx - 130, cy + 28, cx - 86, cy + 72), fill=PINE, outline=PINE_DARK, width=2)
    draw.line([(cx - 117, cy + 50), (cx - 110, cy + 57), (cx - 98, cy + 43)], fill=CARD, width=4)


def _scene_1_tensed(tick: int) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    _draw_header(draw, 0, "Confusing Fine Print + AI Guesswork")

    # Left card: Stressed person
    _round_rect(draw, (36, 118, 520, 580), fill=CARD, outline=CRIMSON, radius=18, width=2)
    draw.text((58, 138), "BEFORE DOCVERIFY", font=F_H2, fill=CRIMSON)
    _round_rect(draw, (58, 174, 498, 272), fill=CRIMSON_BG, outline=CRIMSON, radius=12, width=1)
    draw.text((76, 188), "\"18 pages of clauses... Draft says Rs. 21,000,", font=F_BODY_B, fill=INK)
    draw.text((76, 212), "final page says Rs. 28,000. Did they hide a", font=F_BODY_B, fill=INK)
    draw.text((76, 236), "lock-in penalty? I can't afford a wrong guess!\"", font=F_BODY_B, fill=CRIMSON)
    _draw_person_tensed(draw, 278, 425, tick)

    # Right card: Naive AI hallucinating
    _round_rect(draw, (544, 118, 1084, 580), fill=CARD, outline=BORDER, radius=18, width=2)
    draw.text((568, 138), "STANDARD LLM CHATBOT", font=F_H2, fill=INK)
    draw.line([(568, 168), (1060, 168)], fill=BORDER, width=1)

    _round_rect(draw, (568, 190, 1060, 290), fill=CRIMSON_BG, outline=CRIMSON, radius=12, width=1)
    draw.text((588, 204), "monthly_rent_inr:  Rs. 21,000", font=F_BODY_B, fill=INK)
    draw.text((588, 230), "Grabbed superseded draft number — WRONG!", font=F_BODY, fill=CRIMSON)
    _pill(draw, (588, 255), "SILENT CONTRACT ERROR", CRIMSON, CARD)

    if tick >= 1:
        _round_rect(draw, (568, 310, 1060, 410), fill=CRIMSON_BG, outline=CRIMSON, radius=12, width=1)
        draw.text((588, 324), "lock_in_months:  6 months", font=F_BODY_B, fill=INK)
        draw.text((588, 350), "Invented typical default — NOT IN DOCUMENT!", font=F_BODY, fill=CRIMSON)
        _pill(draw, (588, 375), "HALLUCINATED VALUE", CRIMSON, CARD)

    _round_rect(draw, (568, 434, 1060, 556), fill=CARD_ALT, outline=BORDER, radius=12, width=1)
    draw.text((588, 452), "Why this hurts:", font=F_BODY_B, fill=INK)
    draw.text((588, 480), "A confident wrong number in a contract is far", font=F_BODY, fill=MUTED)
    draw.text((588, 504), "more dangerous than saying \"not found\".", font=F_BODY, fill=MUTED)
    draw.text((588, 530), "He needs proof — not guesswork.", font=F_BODY_B, fill=PINE)
    return img


def _scene_2_upload(tick: int) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    _draw_header(draw, 1, "He Drops the Contract into DocVerify")

    # Center-left workflow card
    _round_rect(draw, (36, 118, 540, 580), fill=CARD, outline=PINE, radius=18, width=2)
    draw.text((58, 138), "STEP 1 · INGEST & HYBRID RETRIEVAL", font=F_H2, fill=PINE)
    draw.line([(58, 168), (518, 168)], fill=BORDER, width=1)

    _round_rect(draw, (58, 188, 518, 260), fill=PINE_BG, outline=PINE, radius=12, width=1)
    draw.text((76, 202), "Uploaded: Bengaluru_Rental_Agreement.pdf", font=F_BODY_B, fill=PINE)
    draw.text((76, 228), "SHA-256 ID assigned · Clause-aware chunking complete", font=F_BODY, fill=INK)

    clauses = [
        ("Clause 1: Draft mentioned Rs. 21,000 (superseded)", tick == 0),
        ("Clause 2: Agreed monthly rent is Rs. 28,000/-", tick >= 1),
        ("Clause 3: Refundable security deposit Rs. 84,000/-", tick >= 1),
        ("Clause 4: Notice period 60 days written notice", tick >= 2),
    ]
    y = 282
    for txt, active in clauses:
        bg = AMBER_BG if active else CARD_ALT
        bd = AMBER if active else BORDER
        _round_rect(draw, (58, y, 518, y + 52), fill=bg, outline=bd, radius=10, width=1)
        draw.text((74, y + 16), txt, font=F_MONO, fill=INK)
        y += 66

    # Right explanation card
    _round_rect(draw, (564, 118, 1084, 580), fill=CARD, outline=BORDER, radius=18, width=2)
    draw.text((588, 138), "HOW DOCVERIFY FINDS TRUTH", font=F_H2, fill=INK)
    draw.line([(588, 168), (1060, 168)], fill=BORDER, width=1)

    items = [
        ("Clause-Aware Chunker", "Splits by numbered legal clauses & preserves exact char offsets.", PINE),
        ("Qdrant + BM25 + RRF", "Combines semantic meaning with exact INR & date matching.", PINE),
        ("Recall@5: 99.5%", "Finds the right clause cleanly without cross-doc leakage.", AMBER),
    ]
    iy = 192
    for title, desc, col in items:
        _round_rect(draw, (588, iy, 1060, iy + 102), fill=CARD_ALT, outline=col, radius=12, width=1)
        draw.text((608, iy + 18), title, font=F_BODY_B, fill=col)
        draw.text((608, iy + 48), desc, font=F_BODY, fill=INK)
        iy += 122

    return img


def _scene_3_verify(tick: int) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    _draw_header(draw, 2, "3-Gate Verification + Self-Repair")

    _round_rect(draw, (36, 118, 1084, 580), fill=CARD, outline=AMBER, radius=18, width=2)
    draw.text((60, 140), "LANGGRAPH LOOP:  RETRIEVE  ->  EXTRACT  ->  VERIFY  ->  REPAIR  ->  FINALIZE", font=F_H2, fill=PINE)
    draw.line([(60, 172), (1060, 172)], fill=BORDER, width=1)

    gates = [
        (
            "Gate 1 · Verbatim Quote Grounding (Rapidfuzz >= 90)",
            "Checks every extracted value against an actual substring in the PDF.",
            "Blocked invented lock_in_months ('6 months') — zero quote found in source.",
            AMBER_BG,
            AMBER,
        ),
        (
            "Gate 2 & 3 · Domain Rules + LLM Entailment Judge",
            "Validates rent > 0, date ordering, and asks judge if quote entails value.",
            "Caught superseded Rs. 21,000 draft figure and triggered 1 targeted Repair pass.",
            CRIMSON_BG,
            CRIMSON,
        ),
        (
            "Self-Repair Node · Recovered & Proven",
            "Retries once with failure reason + fresh clause context.",
            "Re-extracted Clause 2: Rs. 28,000/- passed all 3 gates with Page 1 char_span.",
            PINE_BG,
            PINE,
        ),
    ]

    gy = 194
    for i, (t, sub, res, bg, col) in enumerate(gates):
        if tick >= i:
            _round_rect(draw, (60, gy, 1060, gy + 110), fill=bg, outline=col, radius=14, width=2)
            draw.text((82, gy + 14), t, font=F_BODY_B, fill=col)
            draw.text((82, gy + 42), sub, font=F_BODY, fill=INK)
            draw.text((82, gy + 70), res, font=F_BODY_B, fill=INK)
        gy += 124

    return img


def _scene_4_solved(tick: int) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    _draw_header(draw, 3, "Verified Clarity in Seconds")

    # Left card: Relieved, relaxed user
    _round_rect(draw, (36, 118, 510, 580), fill=CARD, outline=PINE, radius=18, width=2)
    draw.text((58, 138), "AFTER DOCVERIFY", font=F_H2, fill=PINE)
    _round_rect(draw, (58, 174, 488, 272), fill=PINE_BG, outline=PINE, radius=12, width=1)
    draw.text((76, 188), "\"Every single number has an exact page", font=F_BODY_B, fill=PINE_DARK)
    draw.text((76, 212), "quote highlighted, and missing clauses say", font=F_BODY_B, fill=PINE_DARK)
    draw.text((76, 236), "Not Found instead of guessing!\"", font=F_BODY_B, fill=PINE)
    _draw_person_relieved(draw, 273, 425)

    # Right card: Clean verified output
    _round_rect(draw, (534, 118, 1084, 580), fill=CARD, outline=PINE, radius=18, width=2)
    draw.text((558, 138), "VERIFIED CONTRACT SUMMARY", font=F_H2, fill=PINE)
    draw.line([(558, 168), (1060, 168)], fill=BORDER, width=1)

    _round_rect(draw, (558, 186, 1060, 260), fill=PINE_BG, outline=PINE, radius=12, width=1)
    draw.text((576, 198), "Monthly Rent:  Rs. 28,000", font=F_BODY_B, fill=INK)
    _pill(draw, (915, 194), "GROUNDED", PINE, CARD)
    draw.text((576, 228), "Page 1 · \"Agreed monthly rent: Rs. 28,000/-\"", font=F_MONO, fill=MUTED)

    _round_rect(draw, (558, 274, 1060, 348), fill=PINE_BG, outline=PINE, radius=12, width=1)
    draw.text((576, 286), "Security Deposit:  Rs. 84,000", font=F_BODY_B, fill=INK)
    _pill(draw, (915, 282), "GROUNDED", PINE, CARD)
    draw.text((576, 316), "Page 1 · \"Refundable security deposit Rs. 84,000/-\"", font=F_MONO, fill=MUTED)

    _round_rect(draw, (558, 362, 1060, 434), fill=AMBER_BG, outline=AMBER, radius=12, width=1)
    draw.text((576, 374), "Lock-in Period:  not_found", font=F_BODY_B, fill=AMBER)
    _pill(draw, (908, 370), "ABSTAINED", AMBER, CARD)
    draw.text((576, 404), "No clause in source -> never hallucinated", font=F_BODY, fill=INK)

    if tick >= 1:
        _round_rect(draw, (558, 448, 1060, 506), fill=CARD_ALT, outline=BORDER, radius=12, width=1)
        draw.text((576, 458), "Ask Mode: \"Is there a pet fee?\" -> REFUSED", font=F_BODY_B, fill=INK)
        draw.text((576, 480), "No retrieval support -> honest refusal.", font=F_BODY, fill=MUTED)

    _round_rect(draw, (558, 520, 1060, 562), fill=PINE, outline=PINE_DARK, radius=10, width=1)
    draw.text(
        (576, 533),
        "CI Gate Verified:  F1 0.928  |  Grounding 100%  |  Hallucination 0%",
        font=F_SMALL,
        fill=CARD,
    )
    return img


def generate_gif(out_gif: Path, preview_dir: Path | None = None) -> None:
    sequence = [
        (_scene_1_tensed(0), 1200),
        (_scene_1_tensed(1), 1800),
        (_scene_2_upload(0), 1000),
        (_scene_2_upload(1), 1000),
        (_scene_2_upload(2), 1400),
        (_scene_3_verify(0), 1000),
        (_scene_3_verify(1), 1100),
        (_scene_3_verify(2), 1600),
        (_scene_4_solved(0), 1100),
        (_scene_4_solved(1), 2800),
    ]

    frames: list[Image.Image] = []
    durations: list[int] = []
    for idx, (frame, ms) in enumerate(sequence):
        frames.append(frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))
        durations.append(ms)
        if preview_dir is not None and idx in (1, 4, 7, 9):
            preview_dir.mkdir(parents=True, exist_ok=True)
            frame.save(preview_dir / f"story_{idx}.png")

    out_gif.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        out_gif,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )


if __name__ == "__main__":
    preview = Path(
        "/Users/drikshathakur/.gemini/antigravity/brain/402efd23-7bc8-448f-80b7-13b7bf73d02d/scratch/gif_story"
    )
    out = Path("docs/assets/docverify_concept.gif")
    generate_gif(out, preview_dir=preview)
    print(f"Generated {out} ({out.stat().st_size} bytes)")

"""Generate docs/assets/docverify_concept.gif illustrating DocVerify's core idea and purpose."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1100, 620
BG = (15, 23, 42)          # #0f172a slate-900
CARD = (30, 41, 59)        # #1e293b slate-800
CARD_ALT = (23, 33, 49)
BORDER = (51, 65, 85)      # #334155 slate-700
TEXT = (241, 245, 249)     # #f1f5f9
MUTED = (148, 163, 184)    # #94a3b8
ACCENT = (56, 189, 248)    # #38bdf8 sky-400
RED = (248, 113, 113)      # #f87171
RED_BG = (69, 26, 32)
GREEN = (74, 222, 128)     # #4ade80
GREEN_BG = (20, 56, 39)
AMBER = (251, 191, 36)     # #fbbf24
AMBER_BG = (66, 46, 18)
BLUE_BG = (23, 48, 79)


def _font(size: int, *, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        path = "/System/Library/Fonts/SFNSMono.ttf"
    elif bold:
        path = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
    else:
        path = "/System/Library/Fonts/SFNS.ttf"
    return ImageFont.truetype(path, size=size)


F_TITLE = _font(28, bold=True)
F_SUB = _font(16)
F_H2 = _font(18, bold=True)
F_BODY = _font(15)
F_BODY_B = _font(15, bold=True)
F_MONO = _font(14, mono=True)
F_SMALL = _font(13, bold=True)


def _round_rect(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    fill: tuple[int, int, int],
    outline: tuple[int, int, int] | None = None,
    radius: int = 12,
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
    pad_x, pad_y = 10, 5
    _round_rect(draw, (x, y, x + tw + 2 * pad_x, y + th + 2 * pad_y), fill=bg, outline=fg, radius=8, width=1)
    draw.text((x + pad_x, y + pad_y - 1), text, font=F_SMALL, fill=fg)


def _draw_base(step_idx: int, step_title: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)

    # Header
    draw.text((36, 22), "DocVerify", font=F_TITLE, fill=ACCENT)
    draw.text(
        (195, 30),
        "—  In contracts, a wrong number is worse than \"not found\".",
        font=F_SUB,
        fill=TEXT,
    )

    # Step indicators
    steps = ["1. Problem", "2. Retrieve", "3. Verify & Repair", "4. Proven Output"]
    sx = 36
    for i, label in enumerate(steps):
        active = i == step_idx
        fg = BG if active else MUTED
        bg = ACCENT if active else CARD
        outline = ACCENT if active else BORDER
        bbox = draw.textbbox((0, 0), label, font=F_SMALL)
        w = (bbox[2] - bbox[0]) + 22
        _round_rect(draw, (sx, 68, sx + w, 96), fill=bg, outline=outline, radius=8, width=1)
        draw.text((sx + 11, 74), label, font=F_SMALL, fill=fg)
        sx += w + 10

    draw.text((620, 73), step_title, font=F_BODY_B, fill=ACCENT)

    # Left Card: Source Contract
    _round_rect(draw, (36, 114, 530, 560), fill=CARD, outline=BORDER, radius=14)
    draw.text((56, 132), "SOURCE CONTRACT  (Page 1)", font=F_H2, fill=TEXT)
    draw.line((56, 162, 510, 162), fill=BORDER, width=1)

    return img, draw


def _draw_contract_lines(
    draw: ImageDraw.ImageDraw,
    *,
    highlight_lines: dict[int, tuple[tuple[int, int, int], tuple[int, int, int]]],
) -> None:
    lines = [
        ("LEAVE & LICENSE AGREEMENT", MUTED),
        ("1. Draft note: earlier rent was Rs. 21,000/-", TEXT),
        ("   (superseded by final terms below).", MUTED),
        ("2. Agreed monthly rent: Rs. 28,000/- / mo.", TEXT),
        ("3. Security deposit: Rs. 84,000/- refundable.", TEXT),
        ("4. Notice period: 60 days written notice.", TEXT),
        ("5. Maintenance: borne by Tenant.", TEXT),
        ("", MUTED),
        ("[ No lock-in period clause in document ]", AMBER),
        ("[ No pet fee clause in document ]", AMBER),
    ]
    y = 182
    for idx, (txt, color) in enumerate(lines):
        if idx in highlight_lines:
            bg, border = highlight_lines[idx]
            _round_rect(draw, (52, y - 4, 514, y + 26), fill=bg, outline=border, radius=6, width=1)
        draw.text((60, y), txt, font=F_MONO, fill=color)
        y += 34


def _frame_scene_1(reveal: int) -> Image.Image:
    img, draw = _draw_base(0, "Why Standard LLM Extractors Fail")
    hl = {1: (RED_BG, RED)} if reveal >= 1 else {}
    _draw_contract_lines(draw, highlight_lines=hl)

    _round_rect(draw, (554, 114, 1064, 560), fill=CARD, outline=RED, radius=14)
    draw.text((576, 132), "STANDARD LLM  (Single Pass, Unverified)", font=F_H2, fill=RED)
    draw.line((576, 162, 1044, 162), fill=BORDER, width=1)

    if reveal >= 1:
        _round_rect(draw, (576, 184, 1044, 276), fill=RED_BG, outline=RED, radius=10, width=1)
        draw.text((594, 196), "monthly_rent_inr:  Rs. 21,000", font=F_BODY_B, fill=TEXT)
        draw.text((594, 224), "Picked superseded draft number — WRONG!", font=F_BODY, fill=RED)
        _pill(draw, (594, 248), "SILENT ERROR", RED, BG)

    if reveal >= 2:
        _round_rect(draw, (576, 294, 1044, 386), fill=RED_BG, outline=RED, radius=10, width=1)
        draw.text((594, 306), "lock_in_months:  6 months", font=F_BODY_B, fill=TEXT)
        draw.text((594, 334), "Invented typical value — NOT IN SOURCE!", font=F_BODY, fill=RED)
        _pill(draw, (594, 358), "HALLUCINATION", RED, BG)

    if reveal >= 3:
        _round_rect(draw, (576, 408, 1044, 536), fill=CARD_ALT, outline=BORDER, radius=10, width=1)
        draw.text((594, 424), "The Core Problem:", font=F_BODY_B, fill=ACCENT)
        draw.text(
            (594, 454),
            "LLMs return wrong or fabricated contract terms",
            font=F_BODY,
            fill=TEXT,
        )
        draw.text(
            (594, 478),
            "with high confidence and zero proof.",
            font=F_BODY,
            fill=TEXT,
        )
        draw.text((594, 506), "DocVerify enforces: Prove it, or abstain.", font=F_BODY_B, fill=AMBER)

    return img


def _frame_scene_2(reveal: int) -> Image.Image:
    img, draw = _draw_base(1, "Clause-Aware Chunking + Hybrid Search")
    hl = {3: (BLUE_BG, ACCENT), 4: (BLUE_BG, ACCENT), 5: (BLUE_BG, ACCENT)}
    _draw_contract_lines(draw, highlight_lines=hl)

    _round_rect(draw, (554, 114, 1064, 560), fill=CARD, outline=ACCENT, radius=14)
    draw.text((576, 132), "DOCVERIFY RETRIEVAL  (Qdrant + BM25 + RRF)", font=F_H2, fill=ACCENT)
    draw.line((576, 162, 1044, 162), fill=BORDER, width=1)

    cards = [
        ("1. Clause-Aware Splitting", "Keeps numbered clauses & exact char offsets intact.", ACCENT),
        ("2. Hybrid Search + RRF", "Fuses BGE semantic vectors with BM25 exact numbers.", ACCENT),
        ("3. Filtered by doc_id", "Recall@5: 99.5%  |  Zero cross-document leakage.", GREEN),
    ]
    y = 186
    for i, (title, desc, col) in enumerate(cards):
        if reveal > i:
            _round_rect(draw, (576, y, 1044, y + 96), fill=BLUE_BG, outline=col, radius=10, width=1)
            draw.text((594, y + 14), title, font=F_BODY_B, fill=col)
            draw.text((594, y + 44), desc, font=F_BODY, fill=TEXT)
        y += 116

    return img


def _frame_scene_3(reveal: int) -> Image.Image:
    img, draw = _draw_base(2, "3-Gate Verification + LangGraph Repair")
    hl = {1: (RED_BG, RED), 3: (GREEN_BG, GREEN), 8: (AMBER_BG, AMBER)}
    _draw_contract_lines(draw, highlight_lines=hl)

    _round_rect(draw, (554, 114, 1064, 560), fill=CARD, outline=AMBER, radius=14)
    draw.text((576, 132), "VERIFY  ->  REPAIR  ->  FINALIZE", font=F_H2, fill=AMBER)
    draw.line((576, 162, 1044, 162), fill=BORDER, width=1)

    if reveal >= 1:
        _round_rect(draw, (576, 184, 1044, 276), fill=CARD_ALT, outline=ACCENT, radius=10, width=1)
        draw.text((594, 198), "Gate 1: Quote Grounding (Rapidfuzz >= 90)", font=F_BODY_B, fill=ACCENT)
        draw.text((594, 226), "Lock-in quote missing -> BLOCKED from final output.", font=F_BODY, fill=AMBER)

    if reveal >= 2:
        _round_rect(draw, (576, 294, 1044, 386), fill=CARD_ALT, outline=ACCENT, radius=10, width=1)
        draw.text((594, 308), "Gate 2 & 3: Rules + LLM Entailment Judge", font=F_BODY_B, fill=ACCENT)
        draw.text((594, 336), "Judge flags Rs. 21,000 as 'superseded draft' -> FAILS.", font=F_BODY, fill=RED)

    if reveal >= 3:
        _round_rect(draw, (576, 404, 1044, 526), fill=GREEN_BG, outline=GREEN, radius=10, width=1)
        draw.text((594, 418), "Self-Repair Node (1 Retry w/ Error Reason)", font=F_BODY_B, fill=GREEN)
        draw.text((594, 446), "Re-extracts Clause 2 -> Rs. 28,000/- PASSES all 3 gates!", font=F_BODY, fill=TEXT)
        _pill(draw, (594, 476), "REPAIRED & VERIFIED", GREEN, BG)

    return img


def _frame_scene_4(reveal: int) -> Image.Image:
    img, draw = _draw_base(3, "Grounded Output + Honest Abstention")
    hl = {3: (GREEN_BG, GREEN), 4: (GREEN_BG, GREEN), 8: (AMBER_BG, AMBER), 9: (AMBER_BG, AMBER)}
    _draw_contract_lines(draw, highlight_lines=hl)

    _round_rect(draw, (554, 114, 1064, 560), fill=CARD, outline=GREEN, radius=14)
    draw.text((576, 132), "FINAL VERIFIED CONTRACT OUTPUT", font=F_H2, fill=GREEN)
    draw.line((576, 162, 1044, 162), fill=BORDER, width=1)

    _round_rect(draw, (576, 180, 1044, 246), fill=GREEN_BG, outline=GREEN, radius=10, width=1)
    draw.text((594, 190), "monthly_rent_inr:  Rs. 28,000", font=F_BODY_B, fill=TEXT)
    _pill(draw, (886, 188), "GROUNDED 100%", GREEN, BG)
    draw.text((594, 218), "Page 1 | \"Agreed monthly rent: Rs. 28,000/-\"", font=F_MONO, fill=MUTED)

    _round_rect(draw, (576, 260, 1044, 326), fill=GREEN_BG, outline=GREEN, radius=10, width=1)
    draw.text((594, 270), "security_deposit_inr:  Rs. 84,000", font=F_BODY_B, fill=TEXT)
    _pill(draw, (886, 268), "GROUNDED 100%", GREEN, BG)
    draw.text((594, 298), "Page 1 | \"Security deposit: Rs. 84,000/-\"", font=F_MONO, fill=MUTED)

    if reveal >= 1:
        _round_rect(draw, (576, 340, 1044, 404), fill=AMBER_BG, outline=AMBER, radius=10, width=1)
        draw.text((594, 350), "lock_in_months:  status = \"not_found\"", font=F_BODY_B, fill=AMBER)
        _pill(draw, (892, 348), "ABSTAINED", AMBER, BG)
        draw.text((594, 376), "Zero source support -> never fabricated.", font=F_BODY, fill=TEXT)

    if reveal >= 2:
        _round_rect(draw, (576, 418, 1044, 480), fill=CARD_ALT, outline=BORDER, radius=10, width=1)
        draw.text((594, 428), "Ask Mode: \"What is the pet fee?\" -> REFUSED", font=F_BODY_B, fill=ACCENT)
        draw.text((594, 454), "No retrieval support -> honest refusal with 0 guesses.", font=F_BODY, fill=TEXT)

    _round_rect(draw, (576, 496, 1044, 542), fill=BG, outline=ACCENT, radius=8, width=1)
    draw.text(
        (594, 510),
        "Eval (50 docs):  F1 0.903  |  Grounding 100%  |  Hallucination 0%",
        font=F_SMALL,
        fill=ACCENT,
    )

    return img


def generate_gif(out_gif: Path, preview_dir: Path | None = None) -> None:
    frames: list[Image.Image] = []
    durations: list[int] = []

    sequence = [
        (_frame_scene_1(1), 1100),
        (_frame_scene_1(2), 1100),
        (_frame_scene_1(3), 1800),
        (_frame_scene_2(1), 900),
        (_frame_scene_2(2), 900),
        (_frame_scene_2(3), 1500),
        (_frame_scene_3(1), 1000),
        (_frame_scene_3(2), 1100),
        (_frame_scene_3(3), 1700),
        (_frame_scene_4(0), 900),
        (_frame_scene_4(1), 1100),
        (_frame_scene_4(2), 2600),
    ]

    for idx, (frame, ms) in enumerate(sequence):
        frames.append(frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))
        durations.append(ms)
        if preview_dir is not None and idx in (2, 5, 8, 11):
            preview_dir.mkdir(parents=True, exist_ok=True)
            frame.save(preview_dir / f"scene_{idx}.png")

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
    preview = Path("/Users/drikshathakur/.gemini/antigravity/brain/402efd23-7bc8-448f-80b7-13b7bf73d02d/scratch/gif_previews")
    out = Path("docs/assets/docverify_concept.gif")
    generate_gif(out, preview_dir=preview)
    print(f"Generated {out} ({out.stat().st_size} bytes)")

"""Generate VoxForge demo frames + narrated MP4 walkthrough (no live app required)."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
FRAMES = ROOT / "frames"
AUDIO = ROOT / "audio"
OUT_MP4 = ROOT / "voxforge-demo.mp4"
OUT_AUDIO = ROOT / "narration.wav"
W, H = 1280, 720
FFMPEG = (
    r"C:\Users\hp\AppData\Local\Microsoft\WinGet\Packages"
    r"\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
    r"\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe"
)
# Natural English voice for product narration
TTS_VOICE = "en-US-JennyNeural"
PAD_AFTER_SPEECH = 0.55  # silence after each line before next slide
MIN_SLIDE_SECONDS = 4.0

BG = (243, 246, 244)
PANEL = (255, 255, 255)
PANEL2 = (238, 243, 240)
INK = (20, 32, 27)
MUTED = (91, 107, 99)
LINE = (213, 224, 218)
ACCENT = (15, 118, 110)
ACCENT_SOFT = (215, 243, 238)
WHITE = (255, 255, 255)
ROSE = (190, 50, 70)


def fonts():
    candidates = [
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
    ]
    bold_candidates = [
        "C:/Windows/Fonts/seguisb.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    regular = next((p for p in candidates if Path(p).exists()), None)
    bold = next((p for p in bold_candidates if Path(p).exists()), regular)

    def load(path, size):
        if path:
            return ImageFont.truetype(path, size)
        return ImageFont.load_default()

    return {
        "display_xl": load(bold, 54),
        "display_lg": load(bold, 40),
        "display_md": load(bold, 28),
        "display_sm": load(bold, 22),
        "body": load(regular, 18),
        "small": load(regular, 15),
        "tiny": load(regular, 13),
        "brand": load(bold, 26),
    }


F = fonts()


def atmosphere(img: Image.Image) -> None:
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for i in range(90):
        alpha = int(40 * (1 - i / 90))
        r = 420 + i * 6
        d.ellipse((-120 - i, -180 - i, r, r), fill=(15, 118, 110, alpha // 3))
    for i in range(70):
        alpha = int(28 * (1 - i / 70))
        r = 320 + i * 5
        d.ellipse((W - 280 - i, -100 - i, W + r - 280, r), fill=(20, 32, 27, alpha // 4))
    img.alpha_composite(overlay)


def rounded(draw: ImageDraw.ImageDraw, xy, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def text(draw, xy, s, font, fill=INK):
    draw.text(xy, s, font=font, fill=fill)


def caption_bar(img: Image.Image, caption: str, step: str):
    bar = Image.new("RGBA", (W, 56), (20, 32, 27, 210))
    d = ImageDraw.Draw(bar)
    text(d, (24, 16), step, F["small"], WHITE)
    text(d, (110, 16), caption, F["small"], (210, 230, 224))
    img.alpha_composite(bar, (0, H - 56))


def shell_chrome(draw, active="Overview"):
    rounded(draw, (0, 0, W, 64), 0, PANEL)
    draw.line((0, 64, W, 64), fill=LINE, width=1)
    text(draw, (36, 18), "VoxForge", F["brand"], ACCENT)
    nav = ["Overview", "Agents", "Analytics", "Settings"]
    x = 220
    for item in nav:
        if item == active:
            rounded(draw, (x - 8, 16, x + 8 + 11 * len(item), 48), 8, ACCENT_SOFT)
            text(draw, (x, 22), item, F["small"], ACCENT)
        else:
            text(draw, (x, 22), item, F["small"], MUTED)
        x += 100
    text(draw, (W - 230, 22), "you@voxforge.dev", F["tiny"], MUTED)
    rounded(draw, (W - 120, 16, W - 36, 48), 8, PANEL2, LINE)
    text(draw, (W - 108, 22), "Log out", F["tiny"], INK)


def new_canvas() -> Image.Image:
    img = Image.new("RGBA", (W, H), (*BG, 255))
    atmosphere(img)
    return img


def frame_title():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    text(d, (80, 180), "VoxForge", F["display_xl"], ACCENT)
    text(d, (80, 260), "AI Voice Agent Platform", F["display_lg"], INK)
    text(
        d,
        (80, 330),
        "Create · Configure · Test · Deploy · Manage",
        F["body"],
        MUTED,
    )
    rounded(d, (80, 400, 280, 448), 10, ACCENT)
    text(d, (110, 412), "Product demo", F["body"], WHITE)
    text(d, (80, 520), "Browser STT · LLM + RAG · Tools · TTS · Analytics", F["small"], MUTED)
    caption_bar(img, "Welcome to VoxForge — end-to-end voice agent studio", "01 / 11")
    return img.convert("RGB")


def frame_landing():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    text(d, (48, 36), "VoxForge", F["brand"], ACCENT)
    text(d, (W - 220, 40), "Log in", F["small"], MUTED)
    rounded(d, (W - 150, 30, W - 48, 62), 8, ACCENT)
    text(d, (W - 132, 38), "Get started", F["tiny"], WHITE)
    text(d, (80, 160), "Build voice agents that", F["display_lg"], INK)
    text(d, (80, 210), "listen, think, and speak.", F["display_lg"], INK)
    text(
        d,
        (80, 280),
        "Create, configure, test, and deploy browser-based AI voice agents",
        F["body"],
        MUTED,
    )
    text(d, (80, 308), "with knowledge bases, tools, and real-time conversation.", F["body"], MUTED)
    rounded(d, (80, 360, 250, 410), 10, INK)
    text(d, (108, 374), "Launch studio", F["body"], WHITE)
    rounded(d, (270, 360, 450, 410), 10, PANEL, LINE)
    text(d, (300, 374), "See capabilities", F["body"], INK)

    cards = [
        ("Real-time voice", "STT, TTS, VAD, and barge-in in the browser."),
        ("RAG + tools", "Upload knowledge and wire function calling."),
        ("Ship publicly", "Publish agents and track sessions & latency."),
    ]
    x = 80
    for title, body in cards:
        rounded(d, (x, 480, x + 340, 600), 14, (*PANEL, 220) if False else PANEL, LINE)
        # redraw with solid
        rounded(d, (x, 480, x + 340, 600), 14, PANEL, LINE)
        text(d, (x + 20, 500), title, F["display_sm"], INK)
        text(d, (x + 20, 545), body[:42], F["small"], MUTED)
        text(d, (x + 20, 568), body[42:] if len(body) > 42 else "", F["small"], MUTED)
        x += 360
    caption_bar(img, "Landing — brand-first hero and platform capabilities", "02 / 11")
    return img.convert("RGB")


def frame_auth():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    text(d, (W // 2 - 60, 80), "VoxForge", F["brand"], ACCENT)
    rounded(d, (390, 140, 890, 560), 16, PANEL, LINE)
    text(d, (430, 180), "Create your account", F["display_md"], INK)
    text(d, (430, 220), "Start building voice agents in minutes.", F["small"], MUTED)
    for i, (label, value) in enumerate(
        [("Email", "founder@studio.lite"), ("Password", "••••••••••••")]
    ):
        y = 280 + i * 90
        text(d, (430, y), label, F["tiny"], MUTED)
        rounded(d, (430, y + 24, 850, y + 64), 10, PANEL2, LINE)
        text(d, (450, y + 34), value, F["body"], INK)
    rounded(d, (430, 470, 850, 520), 10, ACCENT)
    text(d, (560, 484), "Register", F["body"], WHITE)
    caption_bar(img, "Auth — JWT registration and secure login", "03 / 11")
    return img.convert("RGB")


def frame_dashboard():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    shell_chrome(d, "Overview")
    text(d, (48, 96), "Overview", F["display_md"], INK)
    text(d, (48, 136), "Manage agents, test voice, and track performance.", F["small"], MUTED)
    stats = [("Agents", "2"), ("Sessions", "48"), ("Messages", "312"), ("Avg latency", "842 ms")]
    x = 48
    for label, value in stats:
        rounded(d, (x, 180, x + 280, 280), 14, PANEL, LINE)
        text(d, (x + 20, 198), label, F["small"], MUTED)
        text(d, (x + 20, 230), value, F["display_md"], INK)
        x += 300
    text(d, (48, 320), "Your agents", F["display_sm"], INK)
    rounded(d, (W - 180, 312, W - 48, 352), 8, ACCENT)
    text(d, (W - 158, 322), "New agent", F["small"], WHITE)
    agents = [
        ("Support Concierge", "Published · alloy · gpt-4o-mini", True),
        ("Onboarding Coach", "Draft · nova · gpt-4o-mini", False),
    ]
    y = 370
    for name, meta, pub in agents:
        rounded(d, (48, y, W - 48, y + 90), 14, PANEL, LINE)
        text(d, (72, y + 22), name, F["display_sm"], INK)
        text(d, (72, y + 54), meta, F["small"], MUTED)
        badge = "Live" if pub else "Draft"
        color = ACCENT if pub else MUTED
        rounded(d, (W - 160, y + 28, W - 80, y + 58), 8, ACCENT_SOFT if pub else PANEL2)
        text(d, (W - 145, y + 34), badge, F["tiny"], color)
        y += 105
    caption_bar(img, "Dashboard — agents overview with session metrics", "04 / 11")
    return img.convert("RGB")


def frame_create_agent():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    shell_chrome(d, "Agents")
    text(d, (48, 96), "New agent", F["display_md"], INK)
    rounded(d, (48, 150, 760, 640), 16, PANEL, LINE)
    fields = [
        ("Name", "Support Concierge"),
        ("Personality", "Warm, concise, solution-focused"),
        ("System prompt", "You are a helpful voice assistant for product support."),
        ("LLM model", "gpt-4o-mini"),
        ("TTS voice", "alloy"),
    ]
    y = 175
    for label, value in fields:
        text(d, (72, y), label, F["tiny"], MUTED)
        h = 70 if "prompt" in label.lower() else 44
        rounded(d, (72, y + 20, 720, y + 20 + h), 10, PANEL2, LINE)
        text(d, (88, y + 30), value[:58], F["small"], INK)
        y += 28 + h
    rounded(d, (72, y + 8, 240, y + 52), 10, ACCENT)
    text(d, (100, y + 20), "Create agent", F["small"], WHITE)

    rounded(d, (800, 150, W - 48, 420), 16, PANEL, LINE)
    text(d, (830, 180), "Voice settings", F["display_sm"], INK)
    for i, line in enumerate(
        ["Provider: OpenAI", "Temperature: 0.7", "Turn-taking: VAD + PTT", "Barge-in: enabled"]
    ):
        text(d, (830, 240 + i * 36), "•  " + line, F["body"], MUTED)
    caption_bar(img, "Create agent — prompt, personality, model & voice", "05 / 11")
    return img.convert("RGB")


def frame_knowledge_tools():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    shell_chrome(d, "Agents")
    text(d, (48, 96), "Support Concierge", F["display_md"], INK)
    text(d, (48, 136), "Configure knowledge, tools, and publish settings.", F["small"], MUTED)

    rounded(d, (48, 180, 620, 640), 16, PANEL, LINE)
    text(d, (72, 205), "Knowledge base", F["display_sm"], INK)
    docs = [
        ("product-faq.pdf", "ready · 24 chunks"),
        ("refund-policy.docx", "ready · 11 chunks"),
        ("onboarding-notes.txt", "ready · 6 chunks"),
    ]
    y = 255
    for name, status in docs:
        rounded(d, (72, y, 590, y + 70), 12, PANEL2, LINE)
        text(d, (92, y + 16), name, F["body"], INK)
        text(d, (92, y + 42), status, F["tiny"], ACCENT)
        y += 84
    rounded(d, (72, y + 10, 250, y + 52), 10, ACCENT)
    text(d, (100, y + 22), "Upload document", F["small"], WHITE)

    rounded(d, (660, 180, W - 48, 640), 16, PANEL, LINE)
    text(d, (690, 205), "Tools", F["display_sm"], INK)
    tools = [
        ("calculator", "Builtin · no confirmation"),
        ("create_ticket", "Sensitive · requires confirm"),
        ("lookup_order", "Builtin · RAG-aware"),
    ]
    y = 255
    for name, meta in tools:
        rounded(d, (690, y, W - 80, y + 88), 12, PANEL2, LINE)
        text(d, (715, y + 20), name, F["body"], INK)
        text(d, (715, y + 50), meta, F["tiny"], MUTED)
        y += 100
    caption_bar(img, "Attach RAG documents and tools with confirmation gates", "06 / 11")
    return img.convert("RGB")


def frame_playground():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    shell_chrome(d, "Agents")
    text(d, (48, 96), "Playground", F["display_md"], INK)
    text(d, (48, 136), "Live voice turn · VAD · barge-in · latency debug", F["small"], MUTED)

    rounded(d, (48, 180, 820, 560), 16, PANEL, LINE)
    bubbles = [
        ("user", "What's your refund window for annual plans?"),
        ("assistant", "Annual plans can be refunded within 14 days of purchase if usage is under the fair-use threshold.", 780),
        ("user", "Can you open a support ticket for order #4821?"),
        ("assistant", "I can create that ticket. Please confirm to continue.", 640),
    ]
    y = 210
    for item in bubbles:
        role = item[0]
        content = item[1]
        if role == "user":
            rounded(d, (80, y, 700, y + 58), 12, ACCENT_SOFT)
            text(d, (100, y + 18), content[:70], F["small"], INK)
        else:
            rounded(d, (120, y, 780, y + 78), 12, PANEL2, LINE)
            text(d, (140, y + 14), content[:62], F["small"], INK)
            if len(content) > 62:
                text(d, (140, y + 36), content[62:120], F["small"], INK)
            if len(item) > 2:
                text(d, (680, y + 52), f"{item[2]} ms", F["tiny"], ACCENT)
        y += 95

    rounded(d, (48, 580, 820, 650), 14, PANEL, LINE)
    rounded(d, (68, 598, 520, 632), 8, PANEL2, LINE)
    text(d, (84, 606), "Type a message or use the mic…", F["small"], MUTED)
    rounded(d, (540, 596, 640, 634), 8, ACCENT)
    text(d, (568, 606), "Send", F["small"], WHITE)
    # mic pulse
    cx, cy = 700, 615
    d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=ACCENT)
    d.ellipse((cx - 8, cy - 12, cx + 8, cy + 8), outline=WHITE, width=2)
    text(d, (735, 604), "Listening", F["tiny"], ACCENT)

    rounded(d, (860, 180, W - 48, 650), 16, PANEL, LINE)
    text(d, (890, 210), "Session debug", F["display_sm"], INK)
    for i, row in enumerate(
        [
            ("Status", "Listening (VAD)"),
            ("STT", "Whisper"),
            ("LLM", "gpt-4o-mini"),
            ("TTS", "alloy"),
            ("Last latency", "780 ms"),
            ("Barge-in", "Armed"),
        ]
    ):
        text(d, (890, 270 + i * 42), row[0], F["small"], MUTED)
        text(d, (1040, 270 + i * 42), row[1], F["small"], INK)
    caption_bar(img, "Playground — speak or type with live transcript & latency", "07 / 11")
    return img.convert("RGB")


def frame_confirmation():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    shell_chrome(d, "Agents")
    text(d, (48, 96), "Tool confirmation", F["display_md"], INK)
    text(d, (48, 136), "Sensitive actions pause until the user explicitly approves.", F["small"], MUTED)

    rounded(d, (280, 200, 1000, 560), 18, PANEL, LINE)
    text(d, (330, 240), "Confirm tool call", F["display_sm"], INK)
    text(d, (330, 290), "create_ticket", F["body"], ACCENT)
    text(d, (330, 330), "Arguments", F["tiny"], MUTED)
    rounded(d, (330, 355, 950, 440), 10, PANEL2, LINE)
    text(d, (350, 375), '{ "order_id": "4821", "priority": "normal",', F["small"], INK)
    text(d, (350, 400), '  "topic": "refund inquiry" }', F["small"], INK)
    rounded(d, (330, 475, 520, 525), 10, ACCENT)
    text(d, (380, 490), "Approve", F["body"], WHITE)
    rounded(d, (545, 475, 720, 525), 10, PANEL2, LINE)
    text(d, (600, 490), "Deny", F["body"], ROSE)
    caption_bar(img, "Sensitive tools require explicit confirmation", "08 / 11")
    return img.convert("RGB")


def frame_publish():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    text(d, (48, 36), "VoxForge", F["brand"], ACCENT)
    text(d, (48, 100), "Support Concierge", F["display_lg"], INK)
    text(
        d,
        (48, 160),
        "Talk with this published voice agent — no login required.",
        F["body"],
        MUTED,
    )
    text(d, (48, 195), "Public URL  /a/support-concierge", F["small"], ACCENT)

    rounded(d, (48, 250, 900, 620), 16, PANEL, LINE)
    rounded(d, (80, 290, 620, 350), 12, ACCENT_SOFT)
    text(d, (100, 310), "Hi! How can I help with your account today?", F["small"], INK)
    rounded(d, (200, 380, 820, 440), 12, PANEL2, LINE)
    text(d, (220, 400), "I'd like to understand the refund policy.", F["small"], INK)
    rounded(d, (80, 470, 700, 540), 12, ACCENT_SOFT)
    text(d, (100, 490), "Sure — annual plans have a 14-day refund window.", F["small"], INK)

    rounded(d, (80, 560, 520, 600), 8, PANEL2, LINE)
    text(d, (96, 570), "Ask anything…", F["small"], MUTED)
    d.ellipse((560, 555, 610, 605), fill=ACCENT)

    rounded(d, (940, 250, W - 48, 420), 16, PANEL, LINE)
    text(d, (970, 280), "Published", F["display_sm"], ACCENT)
    text(d, (970, 330), "Anonymous visitors", F["small"], MUTED)
    text(d, (970, 360), "can talk in-browser", F["small"], MUTED)
    text(d, (970, 390), "with rate limits on.", F["small"], MUTED)
    caption_bar(img, "Publish — public page at /a/{slug} for anonymous callers", "09 / 11")
    return img.convert("RGB")


def frame_analytics():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    shell_chrome(d, "Analytics")
    text(d, (48, 96), "Analytics", F["display_md"], INK)
    text(d, (48, 136), "Sessions, latency, errors, and conversation history.", F["small"], MUTED)

    stats = [("Total sessions", "48"), ("Total messages", "312"), ("Avg latency", "842 ms"), ("Errors", "1")]
    x = 48
    for label, value in stats:
        rounded(d, (x, 180, x + 280, 275), 14, PANEL, LINE)
        text(d, (x + 20, 198), label, F["small"], MUTED)
        text(d, (x + 20, 228), value, F["display_md"], INK)
        x += 300

    rounded(d, (48, 310, 620, 640), 16, PANEL, LINE)
    text(d, (72, 335), "Sessions by day", F["display_sm"], INK)
    days = [("Nov 22", 6), ("Nov 23", 9), ("Nov 24", 7), ("Nov 25", 11), ("Nov 26", 8), ("Nov 27", 7)]
    max_c = max(c for _, c in days)
    base_y = 560
    bx = 100
    for day, count in days:
        h = int(160 * (count / max_c))
        rounded(d, (bx, base_y - h, bx + 60, base_y), 8, ACCENT)
        text(d, (bx + 4, base_y + 12), day[-2:], F["tiny"], MUTED)
        text(d, (bx + 18, base_y - h - 24), str(count), F["tiny"], INK)
        bx += 85

    rounded(d, (660, 310, W - 48, 640), 16, PANEL, LINE)
    text(d, (690, 335), "Recent conversations", F["display_sm"], INK)
    rows = [
        ("Support Concierge", "playground · 6 turns · 760 ms"),
        ("Support Concierge", "public · 4 turns · 910 ms"),
        ("Onboarding Coach", "playground · 3 turns · 680 ms"),
        ("Support Concierge", "public · 8 turns · 1.1 s"),
    ]
    y = 390
    for title, meta in rows:
        rounded(d, (690, y, W - 80, y + 54), 10, PANEL2, LINE)
        text(d, (710, y + 10), title, F["small"], INK)
        text(d, (710, y + 30), meta, F["tiny"], MUTED)
        y += 62
    caption_bar(img, "Analytics — sessions, latency, and conversation history", "10 / 11")
    return img.convert("RGB")


def frame_architecture():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    text(d, (80, 100), "Architecture", F["display_lg"], INK)
    text(d, (80, 160), "Orchestrated STT → LLM + RAG + tools → TTS — not a thin wrapper.", F["body"], MUTED)

    boxes = [
        (80, 240, "Browser", "Mic · VAD · barge-in\nNext.js 15 UI"),
        (360, 240, "API", "FastAPI · JWT\nvoice turns"),
        (640, 240, "Intelligence", "Whisper · GPT\nembeddings · TTS"),
        (920, 240, "Data", "Postgres · Redis\nencrypted keys"),
    ]
    for x, y, title, body in boxes:
        rounded(d, (x, y, x + 240, y + 180), 16, PANEL, LINE)
        text(d, (x + 24, y + 28), title, F["display_sm"], ACCENT)
        for i, line in enumerate(body.split("\n")):
            text(d, (x + 24, y + 80 + i * 28), line, F["small"], MUTED)
        if x < 920:
            d.polygon(
                [(x + 248, y + 90), (x + 268, y + 100), (x + 248, y + 110)],
                fill=ACCENT,
            )

    text(d, (80, 480), "Docker Compose · PostgreSQL · Redis · OpenAI · Alembic migrations", F["body"], MUTED)
    text(d, (80, 520), "Security: Fernet credential encryption · rate limits · confirmation gates", F["body"], MUTED)
    caption_bar(img, "Stack — Next.js, FastAPI, Postgres, Redis, OpenAI", "11 / 11")
    return img.convert("RGB")


def frame_outro():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    text(d, (80, 220), "VoxForge", F["display_xl"], ACCENT)
    text(d, (80, 300), "Ship voice agents with confidence.", F["display_md"], INK)
    text(d, (80, 360), "Register → Create → Knowledge + Tools → Playground → Publish → Analytics", F["body"], MUTED)
    rounded(d, (80, 430, 320, 480), 10, ACCENT)
    text(d, (118, 444), "Thanks for watching", F["body"], WHITE)
    caption_bar(img, "End of demo — see README for quick start", "Done")
    return img.convert("RGB")


SCENE_ORDER = [
    ("01-title", frame_title),
    ("02-landing", frame_landing),
    ("03-auth", frame_auth),
    ("04-dashboard", frame_dashboard),
    ("05-create-agent", frame_create_agent),
    ("06-knowledge-tools", frame_knowledge_tools),
    ("07-playground", frame_playground),
    ("08-confirmation", frame_confirmation),
    ("09-publish", frame_publish),
    ("10-analytics", frame_analytics),
    ("11-architecture", frame_architecture),
    ("12-outro", frame_outro),
]

# Spoken explanation for each slide (timed to that frame)
NARRATION: dict[str, str] = {
    "01-title": (
        "Welcome to VoxForge — an end-to-end platform to create, configure, "
        "test, deploy, and manage browser-based A.I. voice agents."
    ),
    "02-landing": (
        "The landing experience leads with the VoxForge brand. From here you can "
        "launch the studio and explore real-time voice, RAG with tools, and public shipping."
    ),
    "03-auth": (
        "Users register and sign in with secure J.W.T. authentication. "
        "Credentials and A.P.I. keys stay encrypted at rest."
    ),
    "04-dashboard": (
        "The dashboard shows your agents plus session counts, messages, and average latency — "
        "so you can manage the fleet at a glance."
    ),
    "05-create-agent": (
        "Creating an agent is straightforward: set the name, personality, system prompt, "
        "language model, temperature, and text-to-speech voice."
    ),
    "06-knowledge-tools": (
        "Attach a knowledge base by uploading PDF, DOCX, or text files for RAG retrieval. "
        "Wire builtin tools, and mark sensitive actions so they require confirmation."
    ),
    "07-playground": (
        "In the playground you speak or type. The browser handles VAD and barge-in, "
        "while Whisper, the L.L.M., and T.T.S. complete each turn with latency visible in the transcript."
    ),
    "08-confirmation": (
        "When a sensitive tool like create ticket is requested, VoxForge pauses and asks "
        "the user to approve or deny before anything executes."
    ),
    "09-publish": (
        "Publish the agent to a public page at slash A slash slug. Anonymous visitors can talk "
        "in the browser with rate limits protecting the backend."
    ),
    "10-analytics": (
        "Analytics tracks sessions by day, average latency, errors, and recent conversation history "
        "across playground and public traffic."
    ),
    "11-architecture": (
        "Under the hood: Next.js in the browser, FastAPI for voice turns, OpenAI for speech and language, "
        "plus Postgres and Redis — orchestrated STT, RAG, tools, and TTS, not a thin wrapper."
    ),
    "12-outro": (
        "That is VoxForge. Register, create an agent, add knowledge and tools, test in the playground, "
        "publish, then review analytics. Thanks for watching."
    ),
}


def write_frames() -> list[Path]:
    FRAMES.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, fn in SCENE_ORDER:
        path = FRAMES / f"{name}.png"
        fn().save(path, "PNG")
        paths.append(path)
        print(f"wrote {path.name}")
    return paths


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def ffmpeg_probe_duration(path: Path) -> float:
    ffprobe = str(Path(FFMPEG).with_name("ffprobe.exe"))
    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    out = subprocess.check_output(cmd, text=True)
    return float(json.loads(out)["format"]["duration"])


async def synthesize_scene(name: str, text: str, out_mp3: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text, TTS_VOICE, rate="-5%")
    await communicate.save(str(out_mp3))


def mp3_to_wav(mp3: Path, wav: Path) -> None:
    subprocess.run(
        [FFMPEG, "-y", "-i", str(mp3), "-acodec", "pcm_s16le", "-ar", "24000", "-ac", "1", str(wav)],
        check=True,
        capture_output=True,
    )


async def generate_narration_clips(names: list[str]) -> list[tuple[Path, float]]:
    AUDIO.mkdir(parents=True, exist_ok=True)
    clips: list[tuple[Path, float]] = []
    for name in names:
        text = NARRATION[name]
        mp3 = AUDIO / f"{name}.mp3"
        wav = AUDIO / f"{name}.wav"
        print(f"narrating {name}…")
        await synthesize_scene(name, text, mp3)
        mp3_to_wav(mp3, wav)
        dur = wav_duration(wav)
        clips.append((wav, dur))
        print(f"  {dur:.2f}s — {text[:60]}…")
    return clips


def build_timeline_audio(clips: list[tuple[Path, float]], slide_durations: list[float]) -> Path:
    """Pad each clip with silence so audio length matches its slide duration, then concat."""
    AUDIO.mkdir(parents=True, exist_ok=True)
    padded: list[Path] = []
    for i, ((wav, speech_dur), slide_dur) in enumerate(zip(clips, slide_durations)):
        pad = max(0.0, slide_dur - speech_dur)
        out = AUDIO / f"pad_{i:02d}.wav"
        # apad / adelay via ffmpeg: speech then silence
        filt = f"apad=pad_dur={pad:.3f}"
        subprocess.run(
            [FFMPEG, "-y", "-i", str(wav), "-af", filt, str(out)],
            check=True,
            capture_output=True,
        )
        padded.append(out)

    list_file = AUDIO / "concat.txt"
    list_file.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in padded),
        encoding="utf-8",
    )
    subprocess.run(
        [
            FFMPEG,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c",
            "copy",
            str(OUT_AUDIO),
        ],
        check=True,
        capture_output=True,
    )
    return OUT_AUDIO


def make_video(paths: list[Path], slide_durations: list[float], narration: Path) -> None:
    list_file = ROOT / "frames.txt"
    lines: list[str] = []
    for p, dur in zip(paths, slide_durations):
        lines.append(f"file '{p.as_posix()}'")
        lines.append(f"duration {dur:.3f}")
    lines.append(f"file '{paths[-1].as_posix()}'")
    list_file.write_text("\n".join(lines), encoding="utf-8")

    silent_mp4 = ROOT / "voxforge-demo-silent.mp4"
    subprocess.run(
        [
            FFMPEG,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-vf",
            "fps=30,format=yuv420p",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(silent_mp4),
        ],
        check=True,
    )

    # Mux narration; shortest avoids trailing silent video mismatch
    subprocess.run(
        [
            FFMPEG,
            "-y",
            "-i",
            str(silent_mp4),
            "-i",
            str(narration),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(OUT_MP4),
        ],
        check=True,
    )
    silent_mp4.unlink(missing_ok=True)
    print(f"created {OUT_MP4} ({OUT_MP4.stat().st_size // 1024} KB)")


def main():
    paths = write_frames()
    names = [name for name, _ in SCENE_ORDER]
    clips = asyncio.run(generate_narration_clips(names))
    slide_durations = [
        max(MIN_SLIDE_SECONDS, speech + PAD_AFTER_SPEECH) for _, speech in clips
    ]
    narration = build_timeline_audio(clips, slide_durations)
    total = sum(slide_durations)
    print(f"timeline {total:.1f}s across {len(paths)} slides")
    make_video(paths, slide_durations, narration)
    return 0


if __name__ == "__main__":
    sys.exit(main())

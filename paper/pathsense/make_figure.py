"""Figure 1 for the PathSense paper: where the memory sits in the pipeline."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "fig1_pipeline.png"
W, H = 2200, 820
S = 2  # supersample factor is baked into the sizes below

F = Path("C:/Windows/Fonts")
def font(n, bold=False):
    return ImageFont.truetype(str(F / ("segoeuib.ttf" if bold else "segoeui.ttf")), n)

TITLE = font(34, True)
SUB = font(27)
SMALL = font(24)
TINY = font(23)

BLACK = (0, 0, 0)
GREY = (110, 110, 110)
RED = (176, 32, 38)
GREEN = (24, 116, 62)
BLUE = (30, 78, 150)


def box(d, x, y, w, h, title, sub, colour=BLACK, width=3, fill=None):
    d.rounded_rectangle([x, y, x + w, y + h], radius=12, outline=colour,
                        width=width, fill=fill)
    tw = d.textlength(title, font=TITLE)
    d.text((x + (w - tw) / 2, y + 20), title, font=TITLE, fill=colour)
    if sub:
        for i, line in enumerate(sub):
            lw = d.textlength(line, font=TINY)
            d.text((x + (w - lw) / 2, y + 64 + i * 30), line, font=TINY, fill=GREY)


def arrow(d, x1, y, x2, colour=BLACK):
    d.line([x1, y, x2 - 14, y], fill=colour, width=3)
    d.polygon([(x2, y), (x2 - 16, y - 8), (x2 - 16, y + 8)], fill=colour)


def main():
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)

    y = 250
    h = 150

    # --- the live path across the top
    box(d, 40, y, 250, h, "Camera", ["phone, chest height"])
    arrow(d, 296, y + h / 2, 340)
    box(d, 340, y, 280, h, "Detector", ["YOLOv8n, conf 0.35", "29 hazard classes"], BLUE)
    arrow(d, 626, y + h / 2, 670)
    box(d, 670, y, 260, h, "Tracker", ["min track 4 frames"], BLUE)
    arrow(d, 936, y + h / 2, 980)

    # --- the memory block
    d.rounded_rectangle([980, 90, 1560, 720], radius=16, outline=GREEN, width=4)
    d.text((1010, 110), "Route-aware persistent hazard memory", font=TITLE, fill=GREEN)

    box(d, 1010, 175, 520, 105, "Association", ["Mahalanobis gate, Hungarian assignment"])
    box(d, 1010, 300, 520, 105, "Bayesian evidence", ["log-odds, decay toward unknown"])
    box(d, 1010, 425, 520, 130, "Visit gate", ["observations < 600 s apart = one visit",
                                               "promote after 2 independent visits"], RED, 4)
    box(d, 1010, 585, 520, 110, "SQLite store", ["hazard, belief, visits, source"])

    arrow(d, 1566, y + h / 2, 1610, GREEN)

    # --- retrieval, arbitration, audio
    box(d, 1610, 175, 540, 175, "Retrieval", ["corridor + heading, time to encounter",
                                              "announce only if the utterance",
                                              "can finish: TTE - tau - margin > 0"])
    box(d, 1610, 395, 540, 175, "Arbitration", ["live detection outranks memory;",
                                                "memory speaks only into an",
                                                "idle audio channel"], RED, 4)
    box(d, 1610, 610, 540, 110, "Spoken guidance", ["'known pothole ahead'"])

    d.line([1880, 355, 1880, 391], fill=BLACK, width=3)
    d.polygon([(1880, 395), (1872, 379), (1888, 379)], fill=BLACK)
    d.line([1880, 575, 1880, 606], fill=BLACK, width=3)
    d.polygon([(1880, 610), (1872, 594), (1888, 594)], fill=BLACK)

    # --- annotations
    d.text((340, y + h + 30), "reacts to the current frame", font=SMALL, fill=BLUE)
    d.text((1010, 740), "a hazard seen once cannot speak", font=SMALL, fill=RED)
    d.text((1610, 740), "and it may not interrupt the camera", font=SMALL, fill=RED)

    im = im.resize((W // 2, H // 2), Image.LANCZOS)
    im.save(OUT)
    print("wrote %s (%dx%d)" % (OUT, im.width, im.height))


if __name__ == "__main__":
    main()

"""Render the report's figures from the simulation summary."""
import argparse
from pathlib import Path
import csv
from PIL import Image, ImageDraw, ImageFont

NAVY, MUTED, GRID, ORANGE, TEAL = "#172F38", "#455F67", "#D7E2E3", "#A7472A", "#176D66"


def font(size, bold=False):
    arial = "Arial Bold.ttf" if bold else "Arial.ttf"
    alternatives = [Path("/System/Library/Fonts/Supplemental") / arial,
                    "arialbd.ttf" if bold else "arial.ttf",
                    "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
    for filename in alternatives:
        try:
            return ImageFont.truetype(str(filename), size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def baseline(rows, output):
    im = Image.new("RGB", (1350, 520), "white")
    d = ImageDraw.Draw(im)
    for x0, title, metric, ticks in (
        (54, "Arrival to collection", "collection_min", range(0, 21, 5)),
        (742, "Wait before ordering", "order_wait_min", [0, .3, .6, .9, 1.2]),
    ):
        d.text((x0, 22), title, font=font(37, True), fill=NAVY)
        d.text((x0, 69), "Minutes", font=font(32), fill=MUTED)
        left, right, top, bottom = x0 + 68, x0 + 523, 116, 380
        limit = max(ticks)
        for tick in ticks:
            y = bottom - (bottom - top) * tick / limit
            d.line((left, y, right, y), fill=GRID, width=2)
            d.text((left - 12, y), f"{tick:g}", font=font(32), fill=MUTED, anchor="rm")
        for i, rate in enumerate((15, 24, 36)):
            x = left + 79 + i * 151
            row = rows[("baseline", rate, metric)]
            for shift, key, color in ((-45, "fixed_mean", ORANGE), (5, "flexible_mean", TEAL)):
                y = bottom - (bottom - top) * float(row[key]) / limit
                d.rectangle((x + shift, y, x + shift + 39, bottom), fill=color)
            d.text((x, bottom + 19), str(rate), font=font(32), fill=NAVY, anchor="mt")
        d.text(((left + right) / 2, bottom + 57), "Arrivals per hour", font=font(32), fill=MUTED, anchor="mt")
    for x, color, title in ((431, ORANGE, "Fixed roles"), (703, TEAL, "Flexible help")):
        d.rectangle((x, 478, x + 24, 502), fill=color)
        d.text((x + 37, 472), title, font=font(33), fill=NAVY)
    im.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, default=Path("results/summary.csv"))
    parser.add_argument("--output", type=Path, default=Path("baseline.png"))
    args = parser.parse_args()
    with args.summary.open(encoding="utf-8") as file:
        rows = {(row["scenario"], int(row["arrivals_per_hour"]), row["metric"]): row
                for row in csv.DictReader(file)}
    baseline(rows, args.output)

import json
import urllib.request
import html
from datetime import datetime, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

# Configuration
USERNAME = "pernio"

START_DATE = date(2026, 12, 27)
STARTING_ELO = 650
TARGET_ELO = 1000
DAILY_TARGET = 5

HISTORY_PATH = Path("data/chess/rapid-history.json")
PROGRESS_PATH = Path("assets/chess-progress.svg")
GRAPH_PATH = Path("assets/chess-road-to-1k.svg")

BELGIUM = ZoneInfo("Europe/Brussels")


def fetch_stats():
    url = f"https://api.chess.com/pub/player/{USERNAME}/stats"

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Pernio-Chess-Elo-Tracker"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def load_history():
    if not HISTORY_PATH.exists():
        return {
            "metadata": {
                "username": USERNAME,
                "start_date": START_DATE.isoformat(),
                "starting_elo": STARTING_ELO,
                "target_elo": TARGET_ELO,
                "daily_target": DAILY_TARGET
            },
            "snapshots": []
        }

    with HISTORY_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_history(history):
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)

    with HISTORY_PATH.open("w", encoding="utf-8") as file:
        json.dump(history, file, indent=2)
        file.write("\n")


def update_history(history, stats):
    rapid = stats["chess_rapid"]
    last = rapid["last"]
    best = rapid["best"]
    record = rapid["record"]

    today = datetime.now(BELGIUM).date()
    now = datetime.now(BELGIUM)

    rating = last["rating"]
    day_number = (today - START_DATE).days

    previous = history["snapshots"][-1] if history["snapshots"] else None

    snapshot = {
        "date": today.isoformat(),
        "day": day_number,
        "rating": rating,
        "target_rating": STARTING_ELO + DAILY_TARGET * day_number,
        "delta": rating - previous["rating"] if previous and previous["date"] != today.isoformat() else None,
        "best_rating": best["rating"],
        "best_date": datetime.fromtimestamp(best["date"], BELGIUM).date().isoformat(),
        "last_game": last["date"],
        "wins": record["win"],
        "losses": record["loss"],
        "draws": record["draw"],
        "fetched_at": now.isoformat()
    }

    snapshots = history["snapshots"]

    # Replace today's snapshot if the workflow runs more than once.
    snapshots[:] = [
        item for item in snapshots
        if item["date"] != today.isoformat()
    ]

    snapshots.append(snapshot)
    snapshots.sort(key=lambda item: item["date"])

    history["metadata"].update({
        "username": USERNAME,
        "start_date": START_DATE.isoformat(),
        "starting_elo": STARTING_ELO,
        "target_elo": TARGET_ELO,
        "daily_target": DAILY_TARGET
    })

    return snapshot


def svg_text(value):
    return html.escape(str(value))


def generate_progress(current_rating):
    progress = max(
        0,
        min(100, (current_rating - STARTING_ELO) /
            (TARGET_ELO - STARTING_ELO) * 100)
    )

    width = 240
    filled = width * progress / 100

    svg = f"""
<svg xmlns="http://www.w3.org/2000/svg" width="270" height="38" viewBox="0 0 270 38">
  <rect x="1" y="7" width="{width}" height="12" rx="6" fill="#30363d"/>
  <rect x="1" y="7" width="{filled:.2f}" height="12" rx="6" fill="#2ea043"/>
  <text x="1" y="33" font-family="Arial, sans-serif" font-size="12"
        fill="#8b949e">{progress:.1f}% complete</text>
</svg>
"""

    PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS_PATH.write_text(svg.strip() + "\n", encoding="utf-8")


def generate_graph(history, current):
    snapshots = history["snapshots"]

    today = datetime.now(BELGIUM).date()
    end_date = START_DATE + timedelta(
        days=(TARGET_ELO - STARTING_ELO) // DAILY_TARGET
    )

    current_rating = current["rating"]
    personal_best = current["best_rating"]

    current_day = max(0, (today - START_DATE).days)
    max_day = max(70, current_day, 1)

    ratings = [item["rating"] for item in snapshots]

    y_min = min(600, min(ratings + [STARTING_ELO]) - 20)
    y_max = max(TARGET_ELO + 30, max(ratings + [personal_best]) + 20)

    width = 1000
    height = 560

    left = 75
    right = 960
    top = 35
    bottom = 350

    def x_position(day):
        return left + (day / max_day) * (right - left)

    def y_position(rating):
        return bottom - ((rating - y_min) / (y_max - y_min)) * (bottom - top)

    actual_points = " ".join(
        f"{x_position(item['day']):.1f},{y_position(item['rating']):.1f}"
        for item in snapshots
    )

    target_points = " ".join(
        f"{x_position(day):.1f},{y_position(STARTING_ELO + DAILY_TARGET * day):.1f}"
        for day in range(max_day + 1)
    )

    best_y = y_position(personal_best)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#0d1117" rx="12"/>',
        '<g font-family="Arial, sans-serif">',
    ]

    # Y-axis grid and labels
    tick_step = 50
    first_tick = (y_min // tick_step) * tick_step

    for value in range(first_tick, y_max + tick_step, tick_step):
        y = y_position(value)
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" '
            'stroke="#30363d" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 12}" y="{y + 4:.1f}" text-anchor="end" '
            f'font-size="13" fill="#8b949e">{value}</text>'
        )

    # X-axis labels
    for day in range(0, max_day + 1, 10):
        x = x_position(day)
        parts.append(
            f'<text x="{x:.1f}" y="{bottom + 25}" text-anchor="middle" '
            f'font-size="12" fill="#8b949e">Day {day}</text>'
        )

    # Target trajectory
    parts.append(
        f'<polyline points="{target_points}" fill="none" '
        'stroke="#58a6ff" stroke-width="2.5" stroke-dasharray="8 6"/>'
    )

    # Personal best reference
    parts.append(
        f'<line x1="{left}" y1="{best_y:.1f}" x2="{right}" y2="{best_y:.1f}" '
        'stroke="#d2a8ff" stroke-width="2" stroke-dasharray="4 5"/>'
    )

    parts.append(
        f'<text x="{right}" y="{best_y - 9:.1f}" text-anchor="end" '
        f'font-size="13" fill="#d2a8ff">Personal best: {personal_best}</text>'
    )

    # Actual rating
    if actual_points:
        parts.append(
            f'<polyline points="{actual_points}" fill="none" '
            'stroke="#3fb950" stroke-width="3" stroke-linecap="round" '
            'stroke-linejoin="round"/>'
        )

        latest = snapshots[-1]
        parts.append(
            f'<circle cx="{x_position(latest["day"]):.1f}" '
            f'cy="{y_position(latest["rating"]):.1f}" r="5" fill="#3fb950"/>'
        )

    # Legend
    legend_y = 395
    legend_items = [
        ("#3fb950", "Actual Rapid Elo", False),
        ("#58a6ff", "Target (+5/day)", True),
        ("#d2a8ff", "Personal best", True)
    ]

    legend_x = 190
    for color, label, dashed in legend_items:
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        parts.append(
            f'<line x1="{legend_x}" y1="{legend_y}" '
            f'x2="{legend_x + 30}" y2="{legend_y}" '
            f'stroke="{color}" stroke-width="3"{dash}/>'
        )
        parts.append(
            f'<text x="{legend_x + 38}" y="{legend_y + 5}" '
            f'font-size="14" fill="#c9d1d9">{label}</text>'
        )
        legend_x += 220

    # Information below graph
    parts.append(
        '<line x1="40" y1="425" x2="960" y2="425" stroke="#30363d"/>'
    )

    remaining = max(0, TARGET_ELO - current_rating)
    days_remaining = max(0, (end_date - today).days)

    details = [
        ("START DATE", START_DATE.strftime("%d %b %Y")),
        ("ESTIMATED FINISH", end_date.strftime("%d %b %Y")),
        ("STARTING ELO", str(STARTING_ELO)),
        ("PERSONAL BEST", str(personal_best)),
        ("CURRENT ELO", str(current_rating)),
        ("ELO TO GOAL", str(remaining))
    ]

    positions = [100, 400, 700]
    for index, (label, value) in enumerate(details):
        col = index % 3
        row = index // 3
        x = positions[col]
        y = 465 + row * 48

        parts.append(
            f'<text x="{x}" y="{y}" font-size="11" '
            f'fill="#8b949e">{label}</text>'
        )
        parts.append(
            f'<text x="{x}" y="{y + 21}" font-size="16" '
            f'font-weight="bold" fill="#c9d1d9">{value}</text>'
        )

    updated = datetime.fromisoformat(current["fetched_at"])
    updated_text = updated.strftime("%d %b %Y, %H:%M %Z")

    parts.append(
        f'<text x="960" y="545" text-anchor="end" '
        f'font-size="11" fill="#8b949e">Last updated: {svg_text(updated_text)}</text>'
    )

    parts.extend(["</g>", "</svg>"])

    GRAPH_PATH.parent.mkdir(parents=True, exist_ok=True)
    GRAPH_PATH.write_text("\n".join(parts) + "\n", encoding="utf-8")


def main():
    stats = fetch_stats()
    history = load_history()

    current = update_history(history, stats)

    save_history(history)
    generate_progress(current["rating"])
    generate_graph(history, current)

    print(f"Updated {USERNAME}: {current['rating']} Rapid Elo")
    print(f"Personal best: {current['best_rating']}")


if __name__ == "__main__":
    main()
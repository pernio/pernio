
import json
import math
import urllib.request
from datetime import datetime, date
from pathlib import Path
from zoneinfo import ZoneInfo
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]

USERNAME = "pernio"
TIMEZONE = ZoneInfo("Europe/Brussels")

START_DATE = date(2026, 12, 27)
START_RATING = 650
TARGET_RATING = 1000
DAILY_GAIN = 5

HISTORY_PATH = ROOT / "data/chess/rapid-history.json"
GRAPH_PATH = ROOT / "assets/chess-road-to-1k.svg"
README_PATH = ROOT / "README.md"

README_START = "<!-- CHESS-ROAD-TO-1K:START -->"
README_END = "<!-- CHESS-ROAD-TO-1K:END -->"


def load_history():
    if not HISTORY_PATH.exists():
        return {
            "metadata": {
                "username": USERNAME,
                "time_control": "rapid",
                "start_date": START_DATE.isoformat(),
                "start_rating": START_RATING,
                "target_rating": TARGET_RATING,
                "daily_target": DAILY_GAIN,
            },
            "history": [],
        }

    with HISTORY_PATH.open(encoding="utf-8") as file:
        return json.load(file)


def fetch_stats():
    url = f"https://api.chess.com/pub/player/{USERNAME}/stats"

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "PernioChessTracker/1.0 (github-actions)",
            "Accept": "application/json",
        },
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def get_day_number(today):
    return (today - START_DATE).days


def create_snapshot(stats, history, today):
    rapid = stats.get("chess_rapid")

    if not rapid or not rapid.get("last"):
        raise RuntimeError("Chess.com did not return Rapid rating data.")

    last = rapid["last"]
    record = rapid.get("record", {})

    rating = int(last["rating"])
    wins = int(record.get("win", 0))
    losses = int(record.get("loss", 0))
    draws = int(record.get("draw", 0))

    day = get_day_number(today)
    target = min(START_RATING + day * DAILY_GAIN, TARGET_RATING)

    previous = history[-1] if history else None

    snapshot = {
        "date": today.isoformat(),
        "day": day,
        "rating": rating,
        "target_rating": target,
        "delta": (
            rating - previous["rating"]
            if previous and previous["date"] != today.isoformat()
            else None
        ),
        "rapid_games_played": wins + losses + draws,
        "rapid_wins": wins,
        "rapid_losses": losses,
        "rapid_draws": draws,
        "rapid_last_game_at": last.get("date"),
        "rapid_best_rating": rapid.get("best", {}).get("rating"),
        "rapid_best_date": rapid.get("best", {}).get("date"),
        "fetched_at": datetime.now(TIMEZONE).isoformat(),
    }

    return snapshot


def update_history(data, snapshot):
    history = data["history"]

    # Replace today's snapshot if the workflow runs more than once.
    history = [
        item for item in history
        if item["date"] != snapshot["date"]
    ]

    history.append(snapshot)
    history.sort(key=lambda item: item["date"])

    data["history"] = history
    return data


def write_json(data):
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)

    HISTORY_PATH.write_text(
        json.dumps(data, indent=2) + "\n",
        encoding="utf-8",
    )


def generate_graph(history):
    width = 1100
    height = 480

    left = 75
    right = 55
    top = 65
    bottom = 75

    plot_width = width - left - right
    plot_height = height - top - bottom

    latest = history[-1]
    max_day = max(70, latest["day"])

    values = [
        item["rating"] for item in history
    ] + [
        min(START_RATING + day * DAILY_GAIN, TARGET_RATING)
        for day in range(max_day + 1)
    ]

    minimum = max(0, min(values) - 30)
    maximum = max(values) + 30

    def x(day):
        return left + (day / max_day) * plot_width

    def y(rating):
        return top + (
            (maximum - rating) / (maximum - minimum)
        ) * plot_height

    actual_points = " ".join(
        f"{x(item['day']):.1f},{y(item['rating']):.1f}"
        for item in history
    )

    target_points = " ".join(
        f"{x(day):.1f},{y(min(START_RATING + day * DAILY_GAIN, TARGET_RATING)):.1f}"
        for day in range(max_day + 1)
    )

    elements = []

    elements.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {width} {height}" '
        f'width="100%" role="img" '
        f'aria-label="Chess.com Rapid rating road to 1000">'
    )

    elements.append("""
      <style>
        text { font-family: Arial, sans-serif; fill: #8b949e; }
        .title { fill: #e6edf3; font-size: 23px; font-weight: bold; }
        .actual { fill: none; stroke: #58a6ff; stroke-width: 3; }
        .target { fill: none; stroke: #3fb950; stroke-width: 2.5;
                  stroke-dasharray: 9 7; }
        .grid { stroke: #30363d; stroke-width: 1; }
        .actual-label { fill: #58a6ff; font-size: 17px; font-weight: bold; }
        .target-label { fill: #3fb950; font-size: 17px; font-weight: bold; }
      </style>
    """)

    elements.append(
        '<rect width="100%" height="100%" rx="14" fill="#0d1117"/>'
    )

    elements.append(
        '<text x="35" y="38" class="title">Road to 1,000 Rapid Elo</text>'
    )

    # Horizontal grid lines and Y-axis labels.
    for i in range(5):
        value = minimum + (maximum - minimum) * i / 4
        yy = y(value)

        elements.append(
            f'<line x1="{left}" y1="{yy:.1f}" '
            f'x2="{width-right}" y2="{yy:.1f}" class="grid"/>'
        )

        elements.append(
            f'<text x="{left-12}" y="{yy+5:.1f}" '
            f'text-anchor="end">{round(value)}</text>'
        )

    # Target and actual rating lines.
    elements.append(
        f'<polyline points="{target_points}" class="target"/>'
    )

    if actual_points:
        elements.append(
            f'<polyline points="{actual_points}" class="actual"/>'
        )

    # Actual rating data points.
    for item in history:
        elements.append(
            f'<circle cx="{x(item["day"]):.1f}" '
            f'cy="{y(item["rating"]):.1f}" r="4" fill="#58a6ff"/>'
        )

    # Latest values.
    actual_x = x(latest["day"])
    actual_y = y(latest["rating"])
    target_y = y(latest["target_rating"])

    elements.append(
        f'<circle cx="{actual_x:.1f}" cy="{actual_y:.1f}" '
        f'r="7" fill="#58a6ff" stroke="#0d1117" stroke-width="3"/>'
    )

    elements.append(
        f'<text x="{width-right}" y="{actual_y-14:.1f}" '
        f'text-anchor="end" class="actual-label">'
        f'Actual: {latest["rating"]}</text>'
    )

    elements.append(
        f'<text x="{width-right}" y="{target_y+25:.1f}" '
        f'text-anchor="end" class="target-label">'
        f'Target: {latest["target_rating"]}</text>'
    )

    # X-axis labels.
    for day in [0, 10, 20, 30, 40, 50, 60, 70]:
        if day <= max_day:
            elements.append(
                f'<text x="{x(day):.1f}" y="{height-35}" '
                f'text-anchor="middle">Day {day}</text>'
            )

    # Legend.
    elements.append(
        f'<line x1="{left}" y1="{height-15}" '
        f'x2="{left+30}" y2="{height-15}" class="actual"/>'
    )
    elements.append(
        f'<text x="{left+38}" y="{height-10}">Actual Rapid</text>'
    )

    elements.append(
        f'<line x1="{left+190}" y1="{height-15}" '
        f'x2="{left+220}" y2="{height-15}" class="target"/>'
    )
    elements.append(
        f'<text x="{left+228}" y="{height-10}">Daily target (+5)</text>'
    )

    elements.append("</svg>")

    GRAPH_PATH.parent.mkdir(parents=True, exist_ok=True)
    GRAPH_PATH.write_text("\n".join(elements), encoding="utf-8")


def update_readme(history):
    latest = history[-1]

    remaining = max(0, TARGET_RATING - latest["rating"])
    days_remaining = max(
        0,
        math.ceil((TARGET_RATING - START_RATING) / DAILY_GAIN)
        - latest["day"],
    )

    progress = min(
        100,
        max(
            0,
            (latest["rating"] - START_RATING)
            / (TARGET_RATING - START_RATING) * 100,
        ),
    )

    wins = latest["rapid_wins"]
    losses = latest["rapid_losses"]
    draws = latest["rapid_draws"]

    section = f"""\
{README_START}
## ♟️ Road to 1,000 Rapid Elo

Tracking my daily Chess.com Rapid rating.

<p align="center">
  <img src="assets/chess-road-to-1k.svg" width="100%" alt="Road to 1000 Rapid Elo graph"/>
</p>

| Statistic | Value |
|---|---:|
| Current Rapid Elo | **{latest["rating"]}** |
| Daily target | **{latest["target_rating"]}** |
| Starting Elo | {START_RATING} |
| Goal | **{TARGET_RATING}** |
| Remaining Elo | {remaining} |
| Daily improvement target | +{DAILY_GAIN} |
| Projected days remaining | {days_remaining} |
| Progress | {progress:.1f}% |
| Rapid games recorded | {latest["rapid_games_played"]} |
| Wins / Losses / Draws | {wins} / {losses} / {draws} |
| Personal best | {latest["rapid_best_rating"] or "N/A"} |

_Last updated: {latest["fetched_at"]}_

{README_END}"""

    readme = README_PATH.read_text(encoding="utf-8")

    if README_START in readme and README_END in readme:
        start = readme.index(README_START)
        end = readme.index(README_END) + len(README_END)
        readme = readme[:start] + section + readme[end:]
    else:
        readme = readme.rstrip() + "\n\n" + section + "\n"

    README_PATH.write_text(readme, encoding="utf-8")


def main():
    today = datetime.now(TIMEZONE).date()

    if today < START_DATE:
        raise RuntimeError("Current date is before the tracker start date.")

    print(f"Fetching Chess.com stats for {USERNAME}...")

    stats = fetch_stats()
    data = load_history()

    snapshot = create_snapshot(stats, data["history"], today)

    data = update_history(data, snapshot)

    write_json(data)
    generate_graph(data["history"])
    update_readme(data["history"])

    print(json.dumps(snapshot, indent=2))
    print("Chess tracker successfully updated.")


if __name__ == "__main__":
    main()

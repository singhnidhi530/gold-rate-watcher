
import json
import os
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

SOURCE = "https://www.ibjarates.com/"
STATE_FILE = Path("state.json")
TOPIC = os.environ["NTFY_TOPIC"]

class RateParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

def number(value):
    digits = re.sub(r"[^\d]", "", value)
    return int(digits) if digits else None

def fetch_rates():
    req = urllib.request.Request(
        SOURCE,
        headers={"User-Agent": "GoldRateWatcher/1.0"}
    )

    with urllib.request.urlopen(req, timeout=30) as response:
        html = response.read().decode("utf-8", errors="replace")

    parser = RateParser()
    parser.feed(html)

    rates = {}

    for row in parser.rows:
        if len(row) < 3:
            continue

        label = re.sub(r"\s+", " ", row[0]).strip().lower()

        if label not in ("gold 999", "gold 916"):
            continue

        am = number(row[1])
        pm = number(row[2])

        # Prefer PM closing rate; fall back to AM.
        price_per_10g = pm if pm else am

        if price_per_10g:
            purity = "24K" if label == "gold 999" else "22K"
            rates[purity] = round(price_per_10g / 10, 2)

    if set(rates) != {"24K", "22K"}:
        raise RuntimeError(
            "Could not find both published gold rates. "
            "The source layout may have changed."
        )

    return rates

def test_notification():
    send_notification(
        "Gold Watcher Test",
        "Your iPhone notification connection is working!"
    )
    
def send_notification(title, message):
    url = f"https://ntfy.sh/{TOPIC}"

    req = urllib.request.Request(
        url,
        data=message.encode("utf-8"),
        headers={
            "Title": title,
            "Priority": "high",
            "Content-Type": "text/plain; charset=utf-8"
        },
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError("Notification delivery failed")

def main():
    rates = fetch_rates()

    old = {}
    if STATE_FILE.exists():
        old = json.loads(STATE_FILE.read_text())

    changes = []

    for purity, current in rates.items():
        previous = old.get(purity)

        if previous is not None and current != previous:
            difference = current - previous
            direction = "UP" if difference > 0 else "DOWN"

            changes.append(
                f"{purity}: ₹{previous:.2f} → ₹{current:.2f}/g "
                f"({direction} ₹{abs(difference):.2f}/g)"
            )

    if not old:
        message = (
            "Gold monitoring started\n"
            f"24K: ₹{rates['24K']:.2f}/gram\n"
            f"22K: ₹{rates['22K']:.2f}/gram"
        )
        send_notification("Gold Watcher Started", message)

    elif changes:
        message = "\n".join(changes)
        send_notification("Gold Rate Changed!", message)

    STATE_FILE.write_text(
        json.dumps(rates, indent=2) + "\n"
    )

    print("Current gold rates:")
    print(json.dumps(rates, indent=2))
    print("Changes:", changes or "No changes")

# if __name__ == "__main__":
#     main()

if __name__ == "__main__":
    send_notification(
        "Gold Watcher Test",
        "Test successful! Your iPhone notification connection works."
    )
    main()

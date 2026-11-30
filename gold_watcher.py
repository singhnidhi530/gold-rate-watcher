
import json
import os
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

# ==========================================
# GOLD RATE WATCHER - INDIA
# 24K (999) and 22K (916)
# INR per gram
# ==========================================

SOURCE = "https://www.ibjarates.com/"
STATE_FILE = Path("state.json")
TOPIC = os.environ.get("NTFY_TOPIC", "").strip()

# ==========================================
# HTML PRICE EXTRACTOR
# ==========================================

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
            self.row.append(
                " ".join(self.cell).strip()
            )
            self.cell = None

        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


# ==========================================
# FETCH AND PARSE GOLD RATES
# ==========================================

def number(value):

    digits = re.sub(r"[^\d]", "", value)

    return int(digits) if digits else None


def fetch_rates():

    request = urllib.request.Request(
        SOURCE,
        headers={
            "User-Agent": "Mozilla/5.0 GoldRateWatcher/1.0"
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:

        html = response.read().decode(
            "utf-8",
            errors="replace"
        )

    parser = RateParser()
    parser.feed(html)

    rates = {}

    for row in parser.rows:

        if len(row) < 3:
            continue

        label = re.sub(
            r"\s+",
            " ",
            row[0]
        ).strip().lower()

        if label not in ("gold 999", "gold 916"):
            continue

        am = number(row[1])
        pm = number(row[2])

        # Prefer PM rate, otherwise AM rate.
        price_per_10g = pm if pm else am

        if price_per_10g:

            purity = (
                "24K" if label == "gold 999"
                else "22K"
            )

            # Convert per 10 grams to per gram.
            rates[purity] = round(
                price_per_10g / 10,
                2
            )

    if set(rates.keys()) != {"24K", "22K"}:

        raise RuntimeError(
            "Could not identify both 24K and 22K rates. "
            "Website format may have changed."
        )

    return rates


# ==========================================
# IPHONE PUSH NOTIFICATION
# ==========================================

def send_notification(title, message):

    if not TOPIC:
        raise RuntimeError(
            "NTFY_TOPIC GitHub secret is missing."
        )

    url = f"https://ntfy.sh/{TOPIC}"

    request = urllib.request.Request(
        url,
        data=message.encode("utf-8"),
        headers={
            "Title": title,
            "Priority": "high",
            "Content-Type": "text/plain; charset=utf-8"
        },
        method="POST"
    )

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:

        if response.status != 200:
            raise RuntimeError(
                f"ntfy returned HTTP {response.status}"
            )

        print("Notification accepted by ntfy.")


# ==========================================
# LOAD PREVIOUS RATES
# ==========================================

def load_previous_rates():

    if not STATE_FILE.exists():
        return {}

    try:

        return json.loads(
            STATE_FILE.read_text()
        )

    except (json.JSONDecodeError, OSError):

        print("Could not read saved state.")
        return {}


# ==========================================
# SAVE CURRENT RATES
# ==========================================

def save_rates(rates):

    STATE_FILE.write_text(
        json.dumps(
            rates,
            indent=2
        ) + "\n"
    )


# ==========================================
# MAIN MONITORING FUNCTION
# ==========================================

def main():

    print("Starting Gold Rate Watcher...")

    # Fetch latest published rates.
    rates = fetch_rates()

    print("\nCurrent gold rates:")

    for purity, price in rates.items():

        print(
            f"{purity}: ₹{price:.2f} per gram"
        )

    previous = load_previous_rates()

    # First successful run: establish baseline.
    if not previous:

        message = (
            "Gold Rate Watcher started!\n\n"
            f"24K Gold: ₹{rates['24K']:.2f}/gram\n"
            f"22K Gold: ₹{rates['22K']:.2f}/gram\n\n"
            "Monitoring every 15 minutes."
        )

        send_notification(
            "Gold Watcher Started",
            message
        )

        save_rates(rates)

        print("\nInitial baseline saved.")

        return

    # Compare prices.
    changes = []

    for purity in ("24K", "22K"):

        current = rates[purity]
        old = previous.get(purity)

        if old is None:
            continue

        difference = round(
            current - float(old),
            2
        )

        if difference != 0:

            direction = (
                "INCREASED"
                if difference > 0
                else "DECREASED"
            )

            changes.append(
                f"{purity} {direction}\n"
                f"Previous: ₹{float(old):.2f}/g\n"
                f"Current: ₹{current:.2f}/g\n"
                f"Change: ₹{abs(difference):.2f}/g"
            )

    # Send only when at least one rate changes.
    if changes:

        message = (
            "Indian Gold Rate Update\n\n"
            + "\n\n".join(changes)
        )

        send_notification(
            "Gold Price Changed!",
            message
        )

        print("\nPrice change notification sent.")

    else:

        print("\nNo price changes. No notification sent.")

    # Save only after successful notification, if needed.
    # This prevents losing an alert if ntfy is unavailable.
    save_rates(rates)

    print("\nLatest rates saved successfully.")


def send_preview():

    send_notification(
        "Gold Watcher - Preview",
        (
            "This is a test notification from your Gold Rate Watcher.\n\n"
            "24K Gold: ₹12,529.20/g\n"
            "22K Gold: ₹11,476.70/g\n\n"
            "These are example prices, not live rates.\n\n"
            "Your notification connection is working!"
        )
    )

    print("Preview notification sent successfully.")

# ==========================================
# ENTRY POINT
# ==========================================

if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(
            f"\nERROR: {type(error).__name__}: {error}"
        )

        raise

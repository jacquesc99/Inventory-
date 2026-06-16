from flask import Flask, render_template, request, jsonify
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
import os

app = Flask(__name__)

# ── Inventory data from PB_wine_inventory.xlsx ──────────────────────────────
INVENTORY = {
    "Red Wine": [
        "Montepulciano", "Valpolicella Classico", "Pinot Noir Johann", "Dos Bel",
        "Vignamorello", "Chianti", "Nero d'Avola", "Barbera", "Cannonau Arudaria",
        "Vanitoso", "Bacchus", "Barbaresco", "Valpolicella Ripasso", "Iroso",
        "Gotico", "Brunello Vigna Piaggia", "Barolo White", "Taurasi", "Amarone",
        "Luna Sevatica", "Nuracada", "Seimura Rosso", "Prezioso", "Brunello Riserva",
        "Taurasi Riserva", "Barolo La Serra", "Barolo Riserva", "Segrantino Colleadolle",
        "Seipu", "Amarone Classico", "Amarone Destinee", "Chianti 1987", "Chianti 1998",
        "Schidione", "Barolo 1982", "Bondi Santi 2004", "Barolo Sera Lunga",
        "Bondi Santi 1995", "Bondi Santi 2015",
    ],
    "White Wine": [
        "Rosato di Negramaro", "Rosato di Cannonau", "Pinot Grigio Romato",
        "Falenghina Gines", "Chardonnay Leiti", "Riodeltordo", "Pinot Grigio Collio",
        "Sauv Blanc Collio", "Verdicchio Arsicci", "Sauv Blanc La Tosa",
        "Sorriso di Cieolo", "Pecorino", "Felice Riesling", "Seimura Bianco",
        "Ca'Viscvo", "Etna Bianco",
    ],
    "Sparkling Wine": [
        "Prosecco", "Prosecco Rosé", "Grand Noir", "H. Billiot Fils", "Marc Herbrat",
        "Henri Goutorbe", "Dom Perignon", "Zucchetto", "Bisai",
        "Malvasia Sweet Sparkling", "Recioto",
    ],
    "Beverages & Mixers": [
        "Bright", "Botanical", "Fresh", "Cola", "Cedrata", "Ginger", "Mela Ze",
        "Agrumata", "Coke Bottle", "Diet Can", "Sprite Can", "Coke Can", "Lemonade",
        "Milk", "Big Iced Tea", "Hot Tea", "Aqua Panna", "San Pellegrino",
        "Nazionale", "Isaac", "L'Ipa", "Nora", "Super", "Menabrea Blonde", "Sidro",
        "NA Beer", "NA Baldine", "Jammy", "Pink", "Lo-fi", "Cappelletti",
        "Angostura Bitters", "Peach Puree", "Elderflower Syrup", "Grenadine",
        "Club Soda", "Elderflower Tonic", "Ginger Ale",
        "Coffee Single", "Coffee Double", "Coffee Decaf",
    ],
    "Supplies": [
        "Paper Plates", "Small Boxes", "Pizza Boxes", "Plastic Silverware",
        "Kids Cups", "Kids Cup Straws", "Straws", "Parmigian Packets",
        "Chili Packets", "Three Fold Paper Towels", "Bar Glass Detergent",
        "Bar Glass Sanitizer", "Black Napkins", "Table Linens", "Polishing Rags",
        "White Rags", "4x6 Mats", "Ambrogio Mat", "Mop Heads", "Alsco",
    ],
}

# ── Email config — set these via environment variables ───────────────────────
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", 587))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASS = os.environ.get("SMTP_PASS", "")
MANAGER_EMAILS = os.environ.get(
    "MANAGER_EMAILS", "manager@ambrogio.com"
).split(",")


@app.route("/")
def index():
    return render_template("index.html", inventory=INVENTORY)


@app.route("/send-report", methods=["POST"])
def send_report():
    data = request.get_json()
    staff_name = data.get("staff_name", "Staff")
    counts = data.get("counts", {})
    section_notes = data.get("section_notes", {})
    global_note = data.get("global_note", "")
    extra_emails = [e.strip() for e in data.get("extra_emails", "").split(",") if e.strip()]

    now = datetime.now().strftime("%A, %B %d %Y at %I:%M %p")
    report_text = build_report(staff_name, counts, section_notes, global_note, now)

    recipients = MANAGER_EMAILS + extra_emails
    recipients = list(dict.fromkeys(recipients))  # deduplicate

    try:
        send_email(recipients, f"Ambrogio PB — Inventory Report ({datetime.now().strftime('%b %d')})", report_text)
        return jsonify({"ok": True, "message": f"Report sent to {', '.join(recipients)}"})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500


def build_report(staff_name, counts, section_notes, global_note, now):
    lines = [
        "AMBROGIO PACIFIC BEACH — INVENTORY REPORT",
        f"Date: {now}",
        f"Submitted by: {staff_name}",
        "",
    ]

    low_out = [(name, info) for name, info in counts.items()
               if info.get("status") in ("low", "out")]
    reorder = [(name, info) for name, info in counts.items()
               if info.get("status") == "reorder"]

    if low_out:
        lines.append("⚠  LOW / OUT OF STOCK")
        for name, info in low_out:
            tag = "OUT" if info["status"] == "out" else "Low"
            lines.append(f"  • {name} — {tag}")
        lines.append("")

    if reorder:
        lines.append("↻  ITEMS TO REORDER")
        for name, _ in reorder:
            lines.append(f"  • {name}")
        lines.append("")

    lines.append("─" * 40)
    lines.append("FULL COUNT")
    lines.append("")

    for category, items in INVENTORY.items():
        relevant = [i for i in items if i in counts and
                    (counts[i].get("qty", "") != "" or counts[i].get("status", "ok") != "ok")]
        if not relevant:
            continue
        lines.append(f"[ {category} ]")
        for name in relevant:
            info = counts[name]
            qty_str = f"qty: {info['qty']}" if info.get("qty", "") != "" else "qty: —"
            status_str = f"  ({info['status'].upper()})" if info.get("status", "ok") != "ok" else ""
            item_note = f"  → {info['note']}" if info.get("note") else ""
            lines.append(f"  {name}  {qty_str}{status_str}{item_note}")
        sec_note = section_notes.get(category, "")
        if sec_note:
            lines.append(f"  Note: {sec_note}")
        lines.append("")

    if global_note:
        lines += ["─" * 40, "ADDITIONAL NOTES", global_note, ""]

    return "\n".join(lines)


def send_email(recipients, subject, body):
    msg = MIMEMultipart()
    msg["From"] = SMTP_USER
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(SMTP_USER, SMTP_PASS)
        server.sendmail(SMTP_USER, recipients, msg.as_string())


if __name__ == "__main__":
    app.run(debug=True)
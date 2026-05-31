"""
scanner_camera.py — Automatic Visual Plate Scanner
=====================================================
Hardware : Windows PC
Camera   : Phone via DroidCam (WiFi) or USB webcam
Plates   : Tanzania format  e.g.  T 123 ABC  /  T123ABC  /  T.123.ABC

Setup:
  1. Install DroidCam on your phone  (Android/iOS — free)
  2. Install DroidCam PC client from  https://www.dev47apps.com/
  3. Connect phone & PC to the same WiFi
  4. Open DroidCam on phone → note the IP address shown (e.g. 192.168.1.5)
  5. Set PHONE_IP below to that address, then run this script.

Install Python deps:
  pip install opencv-python easyocr imutils numpy
"""

import cv2
import easyocr
import numpy as np
import re
import time
import sqlite3
import csv
import os
from datetime import datetime

# ─── CONFIGURATION — edit these ──────────────────────────────────────────────

PHONE_IP       = "192.168.0.18"    # ← Change to your phone's DroidCam IP
DROIDCAM_PORT  = 4747             # Default DroidCam port (don't change)
USE_USB_CAM    = False            # Set True if using a USB webcam instead
USB_CAM_INDEX  = 0                # USB camera index (0 = first webcam)

SCAN_EVERY_N_SECONDS = 2          # How often to attempt a plate read
MIN_CONFIDENCE       = 0.45       # OCR confidence threshold (0.0 – 1.0)
GATE_OPEN_SECONDS    = 5          # How long to show "gate open" signal

DB_FILE  = "plates.db"
LOG_FILE = "access_log.csv"

# Tanzania plate pattern:
#   T followed by 1–3 digits, then 2–3 letters
#   e.g. T123ABC, T45AB, T999XYZ
TZ_PLATE_PATTERN = re.compile(r"T\d{1,3}[A-Z]{2,3}", re.IGNORECASE)

# ─── Colours (BGR for OpenCV) ─────────────────────────────────────────────────
GREEN  = (0, 220, 80)
RED    = (0, 50, 220)
BLUE   = (220, 120, 0)
WHITE  = (255, 255, 255)
BLACK  = (0, 0, 0)
YELLOW = (0, 200, 220)

# ─── Database ─────────────────────────────────────────────────────────────────

def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS authorized_plates (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            plate      TEXT    NOT NULL UNIQUE,
            name       TEXT    NOT NULL,
            role       TEXT    NOT NULL,
            badge_id   TEXT    DEFAULT '',
            active     INTEGER DEFAULT 1,
            added_on   TEXT    NOT NULL
        )
    """)
    conn.commit()
    return conn

def lookup_plate(conn, plate: str):
    """Returns owner dict if plate is authorized, else None."""
    clean = normalise(plate)
    if not clean:
        return None
    row = conn.execute(
        "SELECT * FROM authorized_plates WHERE plate=? AND active=1",
        (clean,)
    ).fetchone()
    if row:
        cols = [d[0] for d in conn.execute("SELECT * FROM authorized_plates LIMIT 0").description]
        # re-fetch with row_factory
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM authorized_plates WHERE plate=? AND active=1", (clean,)
        ).fetchone()
        conn.row_factory = None
        return dict(row)
    return None

def seed_demo(conn):
    """Add sample Tanzania plates for testing."""
    samples = [
        ("T123ABC", "Dr. Juma Mwangi",    "teacher", "T-001"),
        ("T456DEF", "Amina Hassan",        "student", "S-042"),
        ("T789GHI", "Omar Salim",          "student", "S-087"),
        ("T321XYZ", "Prof. Fatuma Ally",   "teacher", "T-003"),
        ("T654MNO", "Campus Security",     "staff",   "ST-01"),
    ]
    added = 0
    for plate, name, role, bid in samples:
        try:
            conn.execute(
                "INSERT INTO authorized_plates (plate,name,role,badge_id,added_on) VALUES (?,?,?,?,?)",
                (plate, name, role, bid, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            )
            added += 1
        except sqlite3.IntegrityError:
            pass
    conn.commit()
    if added:
        print(f"[DB] Seeded {added} demo plates.")

# ─── Logging ──────────────────────────────────────────────────────────────────

def init_log():
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, "w", newline="") as f:
            csv.writer(f).writerow(["timestamp","plate","status","name","role","badge_id"])

def write_log(plate, status, name="—", role="—", badge_id="—"):
    with open(LOG_FILE, "a", newline="") as f:
        csv.writer(f).writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            plate, status, name, role, badge_id
        ])

# ─── Plate normalisation ──────────────────────────────────────────────────────

def normalise(text: str) -> str:
    """
    Strip spaces, dots, dashes → uppercase.
    Accept only if it matches Tanzania pattern.
    """
    cleaned = re.sub(r"[\s.\-_]", "", text).upper()
    if TZ_PLATE_PATTERN.fullmatch(cleaned):
        return cleaned
    return ""

def extract_plate_from_text(text: str) -> str:
    """
    Search inside a larger OCR string for a TZ plate substring.
    Handles cases where OCR picks up surrounding text.
    """
    text_clean = re.sub(r"[\s.\-_]", "", text).upper()
    match = TZ_PLATE_PATTERN.search(text_clean)
    return match.group(0) if match else ""

# ─── Image pre-processing ─────────────────────────────────────────────────────

def preprocess_frame(frame):
    """
    Returns a list of image variants for OCR to try.
    More variants = better chance of reading difficult plates.
    """
    gray      = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blurred   = cv2.GaussianBlur(gray, (3, 3), 0)
    sharpened = cv2.filter2D(blurred, -1,
                    np.array([[-1,-1,-1],[-1,9,-1],[-1,-1,-1]]))
    clahe     = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8,8))
    enhanced  = clahe.apply(gray)
    thresh    = cv2.adaptiveThreshold(
                    enhanced, 255,
                    cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                    cv2.THRESH_BINARY, 11, 2)
    return [frame, sharpened, enhanced, thresh]

# ─── On-screen HUD drawing ────────────────────────────────────────────────────

def draw_hud(frame, result, fps, plate_raw, db_count):
    h, w = frame.shape[:2]

    # Top bar
    cv2.rectangle(frame, (0,0), (w, 50), (15,15,15), -1)
    cv2.putText(frame, "InstituteGuard  |  TZ Plate Scanner",
                (10, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,200,255), 2)
    cv2.putText(frame, f"FPS:{fps:.0f}  DB:{db_count}",
                (w-160, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (120,120,120), 1)

    # Scanning crosshair guide box
    cx, cy = w//2, h//2
    bw, bh = int(w*0.55), int(h*0.28)
    x1,y1 = cx-bw//2, cy-bh//2
    x2,y2 = cx+bw//2, cy+bh//2
    color = GREEN if (result and result["granted"]) else (RED if result else YELLOW)
    # Corner brackets instead of full rectangle
    L = 30
    for px,py,dx,dy in [(x1,y1,1,1),(x2,y1,-1,1),(x1,y2,1,-1),(x2,y2,-1,-1)]:
        cv2.line(frame,(px,py),(px+dx*L,py),color,3)
        cv2.line(frame,(px,py),(px,py+dy*L),color,3)

    cv2.putText(frame, "AIM PLATE HERE",
                (cx-70, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, YELLOW, 1)

    # Live OCR text
    if plate_raw:
        cv2.putText(frame, f"Reading: {plate_raw}",
                    (10, h-60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (180,180,180), 1)

    # Result banner
    if result:
        banner_color = (20, 120, 20) if result["granted"] else (20, 20, 140)
        cv2.rectangle(frame, (0, h-50), (w, h), banner_color, -1)
        if result["granted"]:
            msg = f"✓ GRANTED  |  {result['plate']}  |  {result['name']}  ({result['role'].upper()})"
        else:
            msg = f"✗ DENIED  |  {result['plate']}  |  Not in registry"
        cv2.putText(frame, msg, (10, h-18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, WHITE, 2)

    return frame

# ─── Main scanner loop ────────────────────────────────────────────────────────

def run_scanner():
    # Connect to DB & log
    conn = init_db()
    seed_demo(conn)
    init_log()

    # Camera source
    if USE_USB_CAM:
        cam_source = USB_CAM_INDEX
        print(f"[CAM] Opening USB camera index {USB_CAM_INDEX}…")
    else:
        cam_source = f"http://{PHONE_IP}:{DROIDCAM_PORT}/video"
        print(f"[CAM] Connecting to DroidCam at {cam_source}…")
        print(f"      Make sure phone & PC are on the same WiFi!\n")

    cap = cv2.VideoCapture(cam_source)
    if not cap.isOpened():
        print("\n[ERROR] Could not open camera.")
        if not USE_USB_CAM:
            print("  • Check that DroidCam is running on your phone")
            print(f"  • Confirm the IP is correct: {PHONE_IP}")
            print("  • Or set USE_USB_CAM = True to use a webcam instead")
        return

    print("[OCR] Loading EasyOCR — please wait (first run downloads model ~100 MB)…")
    reader = easyocr.Reader(["en"], gpu=False, verbose=False)
    print("[OCR] Ready!\n")
    print("Controls:  Q = quit  |  S = force scan now  |  L = show today's log\n")

    last_scan_time = 0
    last_result    = None
    result_expiry  = 0
    last_raw       = ""
    fps_timer      = time.time()
    fps            = 0
    frame_count    = 0
    db_count       = conn.execute(
        "SELECT COUNT(*) FROM authorized_plates WHERE active=1").fetchone()[0]

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[WARN] Frame read failed — retrying…")
            time.sleep(0.3)
            continue

        # FPS counter
        frame_count += 1
        elapsed = time.time() - fps_timer
        if elapsed >= 1.0:
            fps = frame_count / elapsed
            frame_count = 0
            fps_timer = time.time()

        now = time.time()

        # Auto-scan on interval
        do_scan = (now - last_scan_time) >= SCAN_EVERY_N_SECONDS

        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('s'):
            do_scan = True           # manual force scan
        elif key == ord('l'):
            print_today_log()

        if do_scan:
            last_scan_time = now
            variants = preprocess_frame(frame)
            best_plate, best_conf = "", 0.0

            for img in variants:
                try:
                    detections = reader.readtext(img, detail=1)
                except Exception:
                    continue
                for (_, text, conf) in detections:
                    candidate = extract_plate_from_text(text)
                    if candidate and conf > best_conf:
                        best_plate = candidate
                        best_conf  = conf

            last_raw = best_plate

            if best_plate and best_conf >= MIN_CONFIDENCE:
                record  = lookup_plate(conn, best_plate)
                granted = record is not None

                result = {
                    "plate":   best_plate,
                    "granted": granted,
                    "name":    record["name"]     if record else "—",
                    "role":    record["role"]     if record else "—",
                    "badge":   record["badge_id"] if record else "—",
                }

                # Only log & announce if different from last result
                if last_result is None or last_result["plate"] != best_plate:
                    last_result   = result
                    result_expiry = now + 4   # show result for 4 s

                    write_log(best_plate,
                              "GRANTED" if granted else "DENIED",
                              result["name"], result["role"], result["badge"])

                    # Terminal output
                    ts = datetime.now().strftime("%H:%M:%S")
                    if granted:
                        print(f"  [{ts}] ✅ GRANTED  {best_plate:<12} "
                              f"{result['name']} ({result['role'].upper()})")
                    else:
                        print(f"  [{ts}] 🚫 DENIED   {best_plate}")

                    db_count = conn.execute(
                        "SELECT COUNT(*) FROM authorized_plates WHERE active=1"
                    ).fetchone()[0]

        # Expire result display
        if last_result and time.time() > result_expiry:
            last_result = None
            last_raw    = ""

        # Draw HUD and show
        display = draw_hud(frame.copy(), last_result, fps, last_raw, db_count)
        cv2.imshow("InstituteGuard — Plate Scanner  [Q=quit]", display)

    cap.release()
    cv2.destroyAllWindows()
    conn.close()
    print("\n[INFO] Scanner stopped.\n")

# ─── Today's log printer ──────────────────────────────────────────────────────

def print_today_log():
    today = datetime.now().strftime("%Y-%m-%d")
    print(f"\n  ── Access Log for {today} ──")
    if not os.path.exists(LOG_FILE):
        print("  No log file yet.\n"); return
    granted = denied = 0
    with open(LOG_FILE, newline="") as f:
        for row in csv.DictReader(f):
            if row["timestamp"].startswith(today):
                sym = "✅" if row["status"]=="GRANTED" else "🚫"
                print(f"  {sym} {row['timestamp'][11:]}  {row['plate']:<12} "
                      f"{row['name']:<22} {row['status']}")
                if row["status"] == "GRANTED": granted += 1
                else: denied += 1
    print(f"\n  Granted: {granted}  |  Denied: {denied}\n")

# ─── Entry point ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "═"*55)
    print("  🛡️  InstituteGuard — Tanzania Plate Scanner")
    print("═"*55)
    print(f"  Camera : {'USB Webcam' if USE_USB_CAM else 'Phone via DroidCam'}")
    print(f"  Plates : Tanzania format  (T###XXX)")
    print(f"  DB     : {DB_FILE}")
    print(f"  Log    : {LOG_FILE}")
    print("═"*55 + "\n")
    run_scanner()

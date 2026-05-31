# license-plate-recognition
===============================================================================
 InstituteGuard — Automatic Visual Plate Scanner (Tanzania Format)
===============================================================================

 📌 OVERVIEW
InstituteGuard is a real‑time automatic number‑plate recognition (ANPR) system 
designed for Tanzanian vehicle plates (e.g. T 123 ABC or T123ABC). It uses 
a live camera feed (phone via DroidCam or a USB webcam) and Optical Character 
Recognition (OCR) to read plates, then checks them against a local database of 
authorised vehicles. An on‑screen display immediately shows whether access is 
GRANTED ✅ or DENIED 🚫, while every event is logged to a CSV file.

The system is intended as a lightweight campus‑gate or parking‑entry solution 
that runs on any Windows PC without requiring dedicated ANPR hardware.

===============================================================================
 🚀 QUICK START
===============================================================================

 1. PREREQUISITES
    • Windows PC (tested on Windows 10/11)
    • Python 3.8 or newer

 2. INSTALL PYTHON DEPENDENCIES
    Open a terminal (Command Prompt / PowerShell) and run:
      pip install opencv-python easyocr imutils numpy

    Note: EasyOCR will download a ~100 MB model on the first run – 
          an active internet connection is required at that moment.

 3. CHOOSE YOUR CAMERA
    Option A: Phone via DroidCam (recommended – flexible placement)
    ------------------------------------------------------------------
      • Install DroidCam on your phone (Android or iOS, free version works).
      • Install DroidCam PC Client from https://www.dev47apps.com/
      • Connect both your phone and PC to the **same WiFi network**.
      • Open DroidCam on your phone – note the IP address shown
        (e.g. 192.168.1.5).
      • Open the Python script (scanner_camera.py) and set:
          PHONE_IP  = "192.168.1.5"   # ← your phone's IP here
          USE_USB_CAM = False

    Option B: USB Webcam
    ------------------------------------------------------------------
      • Plug in a standard USB webcam.
      • In the script, set:
          USE_USB_CAM   = True
          USB_CAM_INDEX = 0           # 0 is usually the built‑in or first webcam

 4. RUN THE SCANNER
      python scanner_camera.py

 5. INSIDE THE SCANNER WINDOW
      • Aim the vehicle’s licence plate inside the on‑screen guide brackets.
      • The system scans automatically every few seconds.
      • Controls (while the video window is active):
          Q – quit the application
          S – force a scan immediately (useful when a car just arrives)
          L – print today’s full access log to the terminal

===============================================================================
 📄 PLATE FORMAT & RECOGNITION
===============================================================================
 The scanner looks specifically for the modern Tanzanian civil‑vehicle pattern:
   T  followed by 1‑3 digits  followed by 2‑3 uppercase letters
   Examples:  T123ABC,  T45AB,  T999XYZ

 Spaces, dots, and dashes are automatically removed, so
 "T.123.ABC", "T-123 ABC", and "T123ABC" are all read identically.

===============================================================================
 📊 DATABASE & AUTHORISATION
===============================================================================
 • On first run, the script creates a local SQLite database (plates.db) and
   inserts five sample Tanzanian plates for demonstration.
 • You can view, add, or edit authorised plates with any SQLite browser
   (e.g. DB Browser for SQLite) or by writing small Python scripts that
   connect to plates.db.
 • The table structure is:
     id         – auto‑increment primary key
     plate      – normalised plate (e.g. T123ABC) – UNIQUE
     name       – owner's full name
     role       – e.g. student, teacher, staff, visitor
     badge_id   – optional institutional ID
     active     – 1 = allowed, 0 = temporarily suspended
     added_on   – timestamp when the record was created

 • To disable a vehicle without deleting it, set active = 0.

===============================================================================
 📜 LOG FILE
===============================================================================
 All access attempts are appended to access_log.csv with these columns:
     timestamp  – date & time of scan  (YYYY‑MM‑DD HH:MM:SS)
     plate      – normalised plate string
     status     – "GRANTED" or "DENIED"
     name       – from database (or "—" if not found)
     role       – from database (or "—")
     badge_id   – from database (or "—")

 You can open this file in Excel, Google Sheets, or any text editor.

===============================================================================
 ⚙️ CONFIGURATION (inside the script)
===============================================================================
 SCAN_EVERY_N_SECONDS  = 2    → How often the system attempts an OCR read
 MIN_CONFIDENCE        = 0.45 → Lower = more reads but more false positives
 GATE_OPEN_SECONDS     = 5    → Purely cosmetic (on‑screen display duration)

===============================================================================
 🖼️ ON‑SCREEN DISPLAY (HUD)
===============================================================================
 The video window shows:
   • Live camera feed with corner‑bracket guide (green/yellow/red)
   • Current FPS (frames per second) and number of active database entries
   • The raw OCR reading of the plate being detected
   • A green banner for GRANTED access (with name & role)
   • A red banner   for DENIED access

===============================================================================
 🧪 TROUBLESHOOTING
===============================================================================
 "Could not open camera"
   → DroidCam: Verify the IP address, firewall, and that both devices are on
     the same WiFi. Try opening the DroidCam PC client manually first.
   → USB: Check that no other application is using the webcam.

 "EasyOCR loads slowly" or "out of memory"
   → The first run downloads the model – be patient. On low‑RAM machines
     you can add gpu=False (already set) and ensure no heavy apps run.

 Plate is not recognised
   → Make sure the plate is well‑lit, not too angled, and occupies most of
     the guide box.
   → Lower MIN_CONFIDENCE slightly (e.g. to 0.4) – but watch for false reads.
   → If the plate has unusual fonts or dirt, clean it for best results.

===============================================================================
 📂 FILES IN THIS PROJECT
===============================================================================
 scanner_camera.py   – Main application script
 plates.db           – SQLite database (created automatically)
 access_log.csv      – CSV event log (created automatically)
 README.txt          – This file

===============================================================================
 🔒 SECURITY & LIMITATIONS
===============================================================================
 This tool is a proof‑of‑concept educational / demonstration system. It is not
 a replacement for enterprise‑grade access control. Consider:
  • The database is unencrypted – keep plates.db on a secured PC.
  • OCR may occasionally misread a plate or be tricked by a printed photo.
  • There is no hardware gate relay integration in this version – the visual
    feedback is purely informational.

===============================================================================
 🤝 CREDITS
===============================================================================
 Built with OpenCV, EasyOCR, imutils, and SQLite.
 DroidCam is a product of Dev47Apps – used in accordance with their free tier.

For questions or customisation, refer to the comments inside scanner_camera.py.

===============================================================================

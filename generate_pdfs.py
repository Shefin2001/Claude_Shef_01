"""
generate_pdfs.py  –  Job application PDF generator (2-page, photo-safe)
Font  : Calibri (Windows)
Photo : shef.png  –  embedded in EN and DE resume, no lines cross it
"""

import os, re, sys, warnings, platform
warnings.filterwarnings("ignore", category=DeprecationWarning)
sys.stdout.reconfigure(encoding="utf-8")
from fpdf import FPDF

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PHOTO_PATH = os.path.join(SCRIPT_DIR, "shef.png")
OUTPUT_FOLDER = os.path.join(SCRIPT_DIR, "generated")

# ── Cross-platform font discovery ─────────────────────────────────────────────
def _find_font_file(filename: str) -> str:
    """Search common OS font directories for a given .ttf filename."""
    _sys = platform.system()
    if _sys == "Windows":
        search = [r"C:\Windows\Fonts"]
    elif _sys == "Darwin":
        search = [
            "/Library/Fonts",
            "/System/Library/Fonts",
            os.path.expanduser("~/Library/Fonts"),
        ]
    else:  # Linux / other
        search = [
            "/usr/share/fonts/truetype/msttcorefonts",
            "/usr/share/fonts/truetype",
            "/usr/share/fonts",
            "/usr/local/share/fonts",
            os.path.expanduser("~/.fonts"),
        ]
    for base in search:
        direct = os.path.join(base, filename)
        if os.path.isfile(direct):
            return direct
        # one level of subdirectories (Linux font trees)
        if os.path.isdir(base):
            for sub in os.listdir(base):
                candidate = os.path.join(base, sub, filename)
                if os.path.isfile(candidate):
                    return candidate
    return ""

# Calibri → DejaVuSans fallback map
_FONT_MAP = {
    "":   ("calibri.ttf",   "DejaVuSans.ttf"),
    "B":  ("calibrib.ttf",  "DejaVuSans-Bold.ttf"),
    "I":  ("calibrii.ttf",  "DejaVuSans-Oblique.ttf"),
    "BI": ("calibriz.ttf",  "DejaVuSans-BoldOblique.ttf"),
}

FONT = "Calibri"

BLACK = (0,   0,   0)
DGRN  = (40,  40,  40)
MGRN  = (110, 110, 110)
LGRY  = (200, 200, 200)
NAVY  = (30,  60, 120)

# ── Page geometry ─────────────────────────────────────────────────────────────
ML, MR, MT, MB = 15, 15, 14, 12
PW, PH         = 210, 297
TW             = PW - ML - MR    # 180 mm

LH  = 4.8    # standard line height
LHS = 4.3    # bullet line height


class PDFBase(FPDF):
    def __init__(self):
        super().__init__("P", "mm", "A4")
        self.set_margins(ML, MT, MR)
        self.set_auto_page_break(True, MB)
        for style, (primary, fallback) in _FONT_MAP.items():
            path = _find_font_file(primary) or _find_font_file(fallback)
            if not path:
                raise RuntimeError(
                    f"Font not found: {primary} (or fallback {fallback}). "
                    "Install Calibri or DejaVu fonts."
                )
            self.add_font(FONT, style, path)

    def f(self, style="", size=10, color=BLACK):
        self.set_font(FONT, style, size)
        self.set_text_color(*color)

    def rule(self, y=None, lw=0.3, color=LGRY, x1=None, x2=None):
        """Draw a horizontal rule at y (default: current y)."""
        self.set_draw_color(*color)
        self.set_line_width(lw)
        cy = y if y is not None else self.get_y()
        self.line(ML if x1 is None else x1,
                  cy,
                  (ML + TW) if x2 is None else x2,
                  cy)
        self.set_draw_color(0, 0, 0)

    def _tokens(self, text):
        out = []
        for seg in re.split(r'(\*\*[^*]+\*\*)', text.strip()):
            bold = seg.startswith("**") and seg.endswith("**")
            for w in (seg[2:-2] if bold else seg).split():
                out.append((w, bold))
        return out

    def _sw(self, size):
        self.set_font(FONT, "", size)
        return self.get_string_width(" ")

    def _ww(self, w, bold, size):
        self.set_font(FONT, "B" if bold else "", size)
        return self.get_string_width(w)

    def _pack(self, tokens, max_w, size):
        lines, cur, cw = [], [], 0.0
        sp = self._sw(size)
        for w, b in tokens:
            ww   = self._ww(w, b, size)
            need = (sp if cur else 0) + ww
            if cur and cw + need > max_w + 0.01:
                lines.append(cur); cur = [(w, b)]; cw = ww
            else:
                cur.append((w, b)); cw += need
        if cur:
            lines.append(cur)
        return lines

    def _draw_line(self, toks, x, y, size, lh):
        sp = self._sw(size)
        self.set_xy(x, y)
        for i, (w, b) in enumerate(toks):
            if i:
                self.f("", size, BLACK)
                self.cell(sp, lh, " ", ln=0)
            self.f("B" if b else "", size, BLACK)
            self.cell(self._ww(w, b, size), lh, w, ln=0)

    def inline_text(self, text, max_w=None, size=10, lh=LH,
                    x=None, gap_after=1.5):
        if max_w is None: max_w = TW
        if x     is None: x     = ML
        tokens = self._tokens(text)
        if not tokens:
            return
        lines = self._pack(tokens, max_w, size)
        y = self.get_y()
        for ln in lines:
            self._draw_line(ln, x, y, size, lh)
            y += lh
        self.set_xy(ML, y + gap_after)


class ResumePDF(PDFBase):

    # ── Header ────────────────────────────────────────────────────────────────
    def name_header(self, name, contact, photo_path=""):
        PHOTO_W = 25
        PHOTO_H = 32
        has_photo = photo_path and os.path.isfile(photo_path)

        if has_photo:
            # 1. Draw photo at absolute position – nothing else touches that zone
            photo_x = PW - MR - PHOTO_W          # right-aligned, inside margin
            photo_y = MT
            self.image(photo_path, x=photo_x, y=photo_y,
                       w=PHOTO_W, h=PHOTO_H)

            # 2. Text column width = space left of photo, with a gap
            col_w   = TW - PHOTO_W - 5           # 5 mm gap

            # 3. Name – only in text column
            self.f("B", 22, BLACK)
            self.set_xy(ML, MT)
            self.cell(col_w, 11, name)
            self.set_xy(ML, MT + 12)

            # 4. Contact – only in text column
            self.f("", 9, MGRN)
            self.set_xy(ML, self.get_y())
            # Truncate contact to fit col_w
            contact_str = contact
            while (self.get_string_width(contact_str) > col_w and "  |  " in contact_str):
                contact_str = contact_str[:contact_str.rfind("  |  ")]
            self.cell(col_w, 4.5, contact_str)

            # 5. Wait until cursor is BELOW the photo, then draw ONE full rule
            safe_y = photo_y + PHOTO_H + 2       # guaranteed below photo
            self.set_xy(ML, safe_y)
            self.rule(lw=0.35, color=(170, 170, 200))
            self.set_xy(ML, safe_y + 3)

        else:
            # No photo: simple centered layout
            self.f("B", 22, BLACK)
            self.set_xy(ML, MT)
            self.cell(TW, 11, name, align="C")
            self.ln(12)
            self.rule(lw=0.35, color=(170, 170, 200))
            self.ln(2)
            self.f("", 9, MGRN)
            self.cell(TW, 4.5, contact, align="C")
            self.ln(6)

    # ── Section heading ───────────────────────────────────────────────────────
    def sec(self, title, gap_before=3, gap_after=1.5):
        if gap_before:
            self.ln(gap_before)
        # Coloured section bar
        y = self.get_y()
        self.set_fill_color(235, 237, 250)
        self.rect(ML, y, TW, 5.5, style="F")
        self.f("B", 10, NAVY)
        self.set_xy(ML + 1, y)
        self.cell(TW, 5.5, title.upper())
        self.ln(5.5 + gap_after)

    # ── Job / project headers ─────────────────────────────────────────────────
    def job(self, company, dates, role):
        dw = self.get_string_width(dates)
        y  = self.get_y()
        self.f("B", 10, BLACK)
        self.set_xy(ML, y)
        self.cell(TW - dw, 5, company)
        self.f("", 9, MGRN)
        self.cell(dw, 5, dates, align="R")
        self.ln(5)
        self.f("BI", 9.5, DGRN)
        self.cell(TW, 4.5, role)
        self.ln(5)

    def proj(self, name, dates):
        dw = self.get_string_width(dates)
        y  = self.get_y()
        self.f("B", 10, BLACK)
        self.set_xy(ML, y)
        self.cell(TW - dw, 5, name)
        self.f("", 9, MGRN)
        self.cell(dw, 5, dates, align="R")
        self.ln(5.5)

    # ── Bullet ────────────────────────────────────────────────────────────────
    def bullet(self, text, size=9.5, lh=LHS):
        BX = ML + 3
        TX = ML + 6.5
        tokens = self._tokens(text)
        lines  = self._pack(tokens, TW - 6.5, size)
        y = self.get_y()
        if y + len(lines) * lh + 2 > PH - MB:
            self.add_page()
            y = self.get_y()
        for li, ltoks in enumerate(lines):
            if li == 0:
                self.f("", size, MGRN)
                self.set_xy(BX, y)
                self.cell(TX - BX, lh, "•")
            else:
                self.set_xy(TX, y)
            sp = self._sw(size)
            for i, (w, b) in enumerate(ltoks):
                if i:
                    self.f("", size, BLACK)
                    self.cell(sp, lh, " ")
                self.f("B" if b else "", size, BLACK)
                self.cell(self._ww(w, b, size), lh, w)
            y += lh
        self.set_xy(ML, y + 0.6)

    # ── Skills ────────────────────────────────────────────────────────────────
    def skill_row(self, category, value, size=9.5, lh=LH):
        self.set_xy(ML, self.get_y())
        self.f("B", size, BLACK)
        cw = self.get_string_width(category + ": ")
        self.cell(cw, lh, category + ":")
        self.inline_text(value, max_w=TW - cw, size=size, lh=lh,
                         x=ML + cw, gap_after=0.3)

    # ── Education ─────────────────────────────────────────────────────────────
    def edu(self, institution, dates, degree, detail):
        dw = self.get_string_width(dates)
        y  = self.get_y()
        self.f("B", 10, BLACK)
        self.set_xy(ML, y)
        self.cell(TW - dw, 5, institution)
        self.f("", 9, MGRN)
        self.cell(dw, 5, dates, align="R")
        self.ln(5)
        self.f("I", 9.5, DGRN)
        self.cell(TW, 4.5, degree)
        self.ln(4.5)
        self.f("", 9, MGRN)
        self.cell(TW, 4, detail)
        self.ln(5)

    # ── Languages ─────────────────────────────────────────────────────────────
    def lang_row(self, items):
        col_w = TW / len(items)
        y = self.get_y()
        for i, (lang, level) in enumerate(items):
            self.f("B", 9.5, BLACK)
            self.set_xy(ML + i * col_w, y)
            self.cell(col_w * 0.42, LH, lang)
            self.f("", 9.5, MGRN)
            self.cell(col_w * 0.58, LH, level)
        self.ln(LH + 1.5)


class CoverLetterPDF(PDFBase):

    def sender_block(self, name, lines):
        self.f("B", 17, BLACK)
        self.cell(TW, 9, name, align="C")
        self.ln(10)
        self.rule(lw=0.3, color=LGRY)
        self.ln(2)
        for line in lines:
            self.f("", 9.5, MGRN)
            self.cell(TW, 4.5, line, align="C")
            self.ln(4.5)
        self.ln(5)

    def date_addressee(self, date, addressee):
        self.f("B", 10, BLACK)
        self.cell(TW, LH, addressee)
        self.f("", 10, MGRN)
        dw = self.get_string_width(date)
        self.set_x(ML + TW - dw)
        self.cell(dw, LH, date, align="R")
        self.ln(LH + 5)

    def subject(self, text):
        self.f("B", 11, BLACK)
        self.inline_text(text, max_w=TW, size=11, lh=LH, gap_after=5)

    def paragraph(self, text, size=10.5, lh=5.5, gap_after=4):
        self.f("", size, BLACK)
        self.multi_cell(TW, lh, text, align="J")
        self.ln(gap_after)

    def closing(self, valediction, name):
        self.f("", 10.5, BLACK)
        self.cell(TW, LH, valediction)
        self.ln(3)
        self.f("B", 10.5, BLACK)
        self.cell(TW, LH, name)


# ═══════════════════════════════════════════════════════════════════════════════
# Content – English
# Bold markers on: tools (**Python**), numbers (**15%**), key skill terms
# ═══════════════════════════════════════════════════════════════════════════════

EN = {
    "name":    "SHEFIN FRANCIS JUSTINE",
    "contact": "f.shefin01@gmail.com  |  +49 15510703983  |  linkedin.com/in/shefin01  |  Erlangen, Germany",

    "summary": (
        "Computational Engineering student at FAU with **1.5 years** of industry experience "
        "in **Python** and **MATLAB** for sensor systems and data processing. At Xyma Analytics "
        "I built the full measurement chain from hardware control to real-time output using "
        "ultrasonic sensors. Hands-on simulation work in **OpenFOAM**, **Simulink**, and "
        "**Abaqus** from coursework and personal projects."
    ),

    "experience": [
        {
            "company": "Xyma Analytics Private Limited — IIT Madras Research Park, India",
            "dates":   "Jul 2022 – Sep 2023",
            "role":    "Python Developer – Ultrasonic Sensor Systems",
            "bullets": [
                "No live output existed — engineers waited hours per test cycle. "
                "Built a **Python** streaming pipeline (**pandas, matplotlib**) that "
                "read raw sensor data and rendered results in real time, cutting "
                "feedback from hours to **seconds**.",

                "Manual hardware setup made test runs inconsistent. Scripted full "
                "transducer control via the **PicoSDK API** (**asyncio, struct**), "
                "making tests reproducible and removing manual setup entirely.",

                "Noisy, high-temperature environments degraded signal quality. "
                "Wrote custom filters and feature extraction in **Python (SciPy, PeakUtils)** "
                "and **MATLAB** — detection accuracy improved by **15%**. "
                "Moved processing to GPU with **CUDA / CuPy**, raising throughput by **200%**.",
            ],
        },
        {
            "company": "Renault Nissan Technology & Business Centre India",
            "dates":   "Mar 2021 – Dec 2022",
            "role":    "Intern – Research and Development Lab",
            "bullets": [
                "No systematic tool existed for comparing fuel combustion across types. "
                "Built a **Simulink** digital twin modelling air-fuel ratio vs. flame "
                "temperature for **6 hydrocarbons**, enabling direct side-by-side comparison.",

                "Rebuilt a numerically unstable methane model with **213 reactions** in "
                "**MATLAB** using **4th-order Runge-Kutta** — instability resolved, "
                "results matched published data. Reproduced calculations in "
                "**Excel/VBA** cutting manual work by **50%**.",
            ],
        },
    ],

    "projects": [
        {
            "name": "Particle Simulation — C++, CUDA, MPI", "dates": "Apr–Jun 2025",
            "bullets": [
                "Built a 3D particle physics sim in **C++** and **CUDA**: spring-damper "
                "contacts, wall collisions, explicit time stepping — all GPU kernels "
                "written from scratch.",
                "Extended to multi-GPU with **MPI** domain decomposition; kept "
                "scaling efficiency above **80%** on 4 GPUs by minimising boundary communication.",
            ],
        },
        {
            "name": "Numerical PDE Solvers — Python", "dates": "Nov 2024–Feb 2025",
            "bullets": [
                "Wrote solvers from scratch in **NumPy** for unsteady heat equation, "
                "boundary layer flow, and steady **Navier-Stokes (FVM)** — no solver library.",
                "Validated against analytical solutions: heat solver error **< 0.1%**; "
                "FVM matched lid-driven cavity benchmark within tolerance.",
            ],
        },
        {
            "name": "Dam Break Simulation — OpenFOAM", "dates": "Apr–Jun 2025",
            "bullets": [
                "Set up two-phase dam break in **OpenFOAM**, ran grid convergence checks, "
                "compared **RANS / URANS / LES** turbulence models.",
                "**LES** matched Martin & Moyce peak height within **8%**; "
                "**RANS** over-predicted by ~**20%**, consistent with literature.",
            ],
        },
        {
            "name": "CNN Handwriting Recognition — C++", "dates": "Nov 2024–Jan 2025",
            "bullets": [
                "Implemented full CNN in **C++** with no ML library: layers, activations, "
                "backprop all hand-coded. Structured with **Git** and **CMake**.",
                "Reached **97.2%** test accuracy on **MNIST**; full 60-epoch training "
                "completed in under **3 minutes** on CPU.",
            ],
        },
        {
            "name": "SAE BAJA Powertrain Simulation", "dates": "Sep 2021–Mar 2023",
            "bullets": [
                "Built torque mapping and gear optimisation tools in "
                "**Python (NumPy, SciPy, Pandas)**; automated sweeps improved "
                "efficiency by **12%** and halved iteration time.",
                "Results fed into competition vehicle drivetrain spec; "
                "vehicle completed all dynamic events at regional SAE BAJA.",
            ],
        },
    ],

    "skills": [
        ("Programming",   "**Python**, **MATLAB**, **C++**, **CUDA**"),
        ("HPC",           "Multi-threading, GPU programming (**CUDA**, **CuPy**), **MPI**"),
        ("Simulation",    "**OpenFOAM**, Star-CCM+, **Simulink**, Abaqus"),
        ("Hardware",      "**PicoSDK API**, embedded hardware interfaces, asyncio"),
        ("Methodology",   "**Git**, **CMake**, Agile, CI/CD, LaTeX"),
        ("Soft Skills",   "Independent work, analytical thinking, technical communication"),
    ],
    "education": [
        {"institution": "Friedrich-Alexander-Universität (FAU), Erlangen-Nürnberg",
         "dates": "Nov 2024 – Present",
         "degree": "M.Sc. Computational Engineering", "detail": "GPA 2.8"},
        {"institution": "Anna University, Chennai, India",
         "dates": "Jun 2018 – May 2022",
         "degree": "B.E. Mechanical Engineering", "detail": "GPA 2.5"},
    ],
    "languages": [("Tamil", "Native"), ("German", "B1"), ("English", "C1")],
}


# ═══════════════════════════════════════════════════════════════════════════════
# Content – German (Lebenslauf)
# ═══════════════════════════════════════════════════════════════════════════════

DE = {
    "name":    "SHEFIN FRANCIS JUSTINE",
    "contact": "f.shefin01@gmail.com  |  +49 15510703983  |  linkedin.com/in/shefin01",
    "address": "Westlichestadtmauer str. 54m, 91054 Erlangen",
    "birth":   "Geburtsdatum: [bitte eintragen]",

    "summary": (
        "Computational-Engineering-Student an der FAU mit **1,5 Jahren** Berufserfahrung "
        "in **Python** und **MATLAB** für Sensorsysteme und Signalverarbeitung. "
        "Bei Xyma Analytics habe ich die komplette Messkette von der Hardware-Steuerung "
        "bis zur Echtzeit-Auswertung aufgebaut. Simulationserfahrung mit "
        "**OpenFOAM**, **Simulink** und **Abaqus**."
    ),

    "experience": [
        {
            "company": "Xyma Analytics Private Limited — IIT Madras Research Park, Indien",
            "dates":   "Jul 2022 – Sep 2023",
            "role":    "Python Developer – Ultraschall-Sensorsysteme",
            "bullets": [
                "Keine Echtzeit-Ausgabe vorhanden — Ingenieure warteten Stunden je Testzyklus. "
                "**Python**-Streaming-Pipeline (**pandas, matplotlib**) entwickelt, "
                "Feedback von Stunden auf **Sekunden** reduziert.",

                "Manuelles Hardware-Setup machte Tests unreproduzierbar. "
                "Gesamte Wandler-Steuerung per **PicoSDK API** (**asyncio, struct**) "
                "geskriptet — vollständig automatisiert, kein manueller Eingriff mehr nötig.",

                "Signalqualität in heißen, lauten Umgebungen stark beeinträchtigt. "
                "Eigene Filter in **Python (SciPy, PeakUtils)** und **MATLAB** geschrieben: "
                "Erkennungsgenauigkeit **+15%**. Pipeline auf GPU mit **CUDA/CuPy** "
                "portiert: Durchsatz **+200%**.",
            ],
        },
        {
            "company": "Renault Nissan Technology & Business Centre India",
            "dates":   "Mär 2021 – Dez 2022",
            "role":    "Praktikant – Forschungs- und Entwicklungslabor",
            "bullets": [
                "Kein systematisches Werkzeug zum Kraftstoffvergleich vorhanden. "
                "**Simulink**-Digitalen-Zwilling gebaut: Luft-Kraftstoff-Verhältnis vs. "
                "Flammentemperatur für **6 Kraftstofftypen**.",

                "Instabiles Methanmodell mit **213 Reaktionen** in **MATLAB** "
                "(**Runge-Kutta 4. Ordnung**) neu implementiert — Instabilität behoben. "
                "In **Excel/VBA** nachgebaut, manuelle Berechnungszeit um **50%** reduziert.",
            ],
        },
    ],

    "projects": [
        {
            "name": "Partikelsimulation — C++, CUDA, MPI", "dates": "Apr–Jun 2025",
            "bullets": [
                "3D-Partikelsimulation in **C++** und **CUDA**: Feder-Dämpfer-Kontaktkräfte, "
                "Wandkollisionen, explizite Zeitintegration — alle GPU-Kernel selbst geschrieben.",
                "Multi-GPU-Erweiterung mit **MPI** und Domain Decomposition; "
                "Skalierungseffizienz auf 4 GPUs über **80%** gehalten.",
            ],
        },
        {
            "name": "Numerische PDE-Löser — Python", "dates": "Nov 2024–Feb 2025",
            "bullets": [
                "Löser für Wärmegleichung, Grenzschicht und **Navier-Stokes (FVM)** "
                "von Grund auf in **NumPy** implementiert — keine Solver-Bibliothek.",
                "Wärmelöser: Fehler **< 0,1%**; FVM traf Deckel-Kavität-Benchmark.",
            ],
        },
        {
            "name": "Dambruch-Simulation — OpenFOAM", "dates": "Apr–Jun 2025",
            "bullets": [
                "Zweiphasen-Dambruch in **OpenFOAM** aufgesetzt, "
                "Gitterkonvergenz geprüft, **RANS/URANS/LES** verglichen.",
                "**LES** traf Maximalwellenhöhe auf **8%** genau; "
                "**RANS** überschätzte um ~**20%**.",
            ],
        },
        {
            "name": "CNN Handschrifterkennung — C++", "dates": "Nov 2024–Jan 2025",
            "bullets": [
                "Vollständiges CNN in **C++** ohne ML-Bibliothek implementiert; "
                "mit **Git** und **CMake** strukturiert.",
                "**97,2%** Testgenauigkeit auf **MNIST**; "
                "60 Epochen Training in unter **3 Minuten** auf CPU.",
            ],
        },
        {
            "name": "SAE BAJA Antriebsstrang-Simulation", "dates": "Sep 2021–Mär 2023",
            "bullets": [
                "Drehmomentkartierung und Getriebeoptimierung in "
                "**Python (NumPy, SciPy, Pandas)**; Wirkungsgrad **+12%**, "
                "Iterationszeit halbiert.",
                "Ergebnisse direkt in Fahrzeugprototypen eingeflossen; "
                "Fahrzeug absolvierte alle Wertungsprüfungen beim SAE BAJA.",
            ],
        },
    ],

    "skills": [
        ("Programmierung",  "**Python**, **MATLAB**, **C++**, **CUDA**"),
        ("HPC",             "Multi-Threading, GPU-Programmierung (**CUDA**, **CuPy**), **MPI**"),
        ("Simulation",      "**OpenFOAM**, Star-CCM+, **Simulink**, Abaqus"),
        ("Hardware",        "**PicoSDK API**, eingebettete Hardware-Schnittstellen, asyncio"),
        ("Methodik",        "**Git**, **CMake**, Agile, CI/CD, LaTeX"),
        ("Soziales",        "Eigenständige Arbeitsweise, analytisches Denken, Teamarbeit"),
    ],
    "education": [
        {"institution": "Friedrich-Alexander-Universität (FAU), Erlangen-Nürnberg",
         "dates": "Nov. 2024 – heute",
         "degree": "M.Sc. Computational Engineering", "detail": "Note: 2,8"},
        {"institution": "Anna University, Chennai, Indien",
         "dates": "Jun. 2018 – Mai 2022",
         "degree": "B.E. Maschinenbau", "detail": "Note: 2,5"},
    ],
    "languages": [("Tamil", "Muttersprache"), ("Deutsch", "B1"), ("Englisch", "C1")],
}


# ═══════════════════════════════════════════════════════════════════════════════
# Cover letters
# ═══════════════════════════════════════════════════════════════════════════════

CL_EN = {
    "sender_name":  "Shefin Francis Justine",
    "sender_lines": [
        "Westlichestadtmauer str. 54m, 91054 Erlangen",
        "+49 15510703983  |  f.shefin01@gmail.com  |  linkedin.com/in/shefin01",
    ],
    "date":      "01 April 2026",
    "addressee": "Wölfel Engineering, Höchberg",
    "subject":   "Application: Working Student – Mechatronic Product Development / Vibroacoustic Test Benches",
    "paragraphs": [
        ("I came across your job posting and it describes almost exactly the kind of work "
         "I have been doing for the past year and a half. At Xyma Analytics I built the "
         "measurement software for an ultrasonic sensor system from scratch: hardware control "
         "code, data pipeline in Python, and signal processing algorithms for noise handling. "
         "That setup was essentially a software-driven test bench, which is why the role "
         "caught my attention."),
        ("On the three areas you describe: test bench setup was my day-to-day at Xyma, "
         "including automating sensor hardware and scripting tests to run without manual "
         "input. Running experiments and evaluating results was regular work, mostly to "
         "improve algorithm performance. I use MATLAB and Python daily — MATLAB for signal "
         "processing and modelling (including at Renault Nissan), Python for everything "
         "data-heavy. My M.Sc. coursework adds a solid foundation in fluid mechanics, "
         "structural mechanics, and FEM."),
        ("I would be glad to join Wölfel and contribute to the team. I am available "
         "immediately and happy to work on-site in Höchberg."),
    ],
    "valediction": "Kind regards,",
    "name": "Shefin Francis Justine",
}

CL_DE = {
    "sender_name":  "Shefin Francis Justine",
    "sender_lines": [
        "Westlichestadtmauer str. 54m, 91054 Erlangen",
        "+49 15510703983  |  f.shefin01@gmail.com  |  linkedin.com/in/shefin01",
    ],
    "date":      "01. April 2026",
    "addressee": "Wölfel Engineering, Höchberg",
    "subject":   "Bewerbung: Werkstudent – Mechatronische Produktentwicklung / Vibroakustische Prüfstände",
    "paragraphs": [
        ("Ihre Stellenanzeige hat mich direkt angesprochen, weil sie genau die Arbeit "
         "beschreibt, mit der ich in den letzten eineinhalb Jahren beschäftigt war. "
         "Bei Xyma Analytics habe ich die Messsoftware für ein Ultraschall-Sensorsystem "
         "von Grund auf aufgebaut: Hardware-Steuerung, Datenpipeline in Python, eigene "
         "Signalverarbeitungsalgorithmen. Das war im Wesentlichen ein softwaregesteuerter "
         "Prüfstand."),
        ("Zu Ihren drei Aufgabenbereichen: Prüfstandsentwicklung war mein Alltag bei Xyma, "
         "inklusive Automatisierung der Sensorhardware. Versuche auswerten habe ich "
         "regelmäßig zur iterativen Algorithmenverbesserung gemacht. MATLAB und Python "
         "nutze ich täglich — MATLAB für Signalverarbeitung und Modellierung, Python für "
         "alles Datenintensive. Mein Studium gibt mir dazu eine solide Grundlage in "
         "Strömungsmechanik, Strukturmechanik und FEM."),
        ("Ich würde mich sehr freuen, das Wölfel-Team zu verstärken. "
         "Ich bin ab sofort verfügbar und gerne vor Ort in Höchberg tätig."),
    ],
    "valediction": "Mit freundlichen Grüßen,",
    "name": "Shefin Francis Justine",
}


# ═══════════════════════════════════════════════════════════════════════════════
# Render
# ═══════════════════════════════════════════════════════════════════════════════

def build_resume(data, photo_path=""):
    pdf = ResumePDF()
    pdf.add_page()
    pdf.name_header(data["name"], data["contact"], photo_path)

    # DE-only address / birth block
    if "address" in data:
        pdf.f("", 9, MGRN)
        pdf.set_xy(ML, pdf.get_y())
        pdf.cell(TW, 4, data["address"], align="C")
        pdf.ln(4)
        pdf.cell(TW, 4, data["birth"], align="C")
        pdf.ln(5)

    pdf.sec("Summary", gap_before=0)
    pdf.inline_text(data["summary"], size=9.5, lh=LH, gap_after=0)

    pdf.sec("Work Experience")
    for j in data["experience"]:
        pdf.job(j["company"], j["dates"], j["role"])
        for b in j["bullets"]:
            pdf.bullet(b)
        pdf.ln(1)

    pdf.sec("Skills")
    for cat, val in data["skills"]:
        pdf.skill_row(cat, val)
    pdf.ln(0.5)

    pdf.sec("Languages")
    pdf.lang_row(data["languages"])

    pdf.sec("Education")
    for e in data["education"]:
        pdf.edu(e["institution"], e["dates"], e["degree"], e["detail"])

    pdf.sec("Projects")
    for p in data["projects"]:
        pdf.proj(p["name"], p["dates"])
        for b in p["bullets"]:
            pdf.bullet(b)
        pdf.ln(0.8)

    return pdf


def build_cover_letter(data):
    pdf = CoverLetterPDF()
    pdf.add_page()
    pdf.sender_block(data["sender_name"], data["sender_lines"])
    pdf.date_addressee(data["date"], data["addressee"])
    pdf.subject(data["subject"])
    for para in data["paragraphs"]:
        pdf.paragraph(para)
    pdf.closing(data["valediction"], data["name"])
    return pdf


def build_all(output_folder, photo_path=PHOTO_PATH):
    os.makedirs(output_folder, exist_ok=True)
    photo = photo_path if photo_path and os.path.isfile(photo_path) else ""
    docs = [
        (build_resume(EN, photo),    "resume_EN.pdf"),
        (build_resume(DE, photo),    "resume_DE.pdf"),
        (build_cover_letter(CL_EN),  "cover_letter_EN.pdf"),
        (build_cover_letter(CL_DE),  "cover_letter_DE.pdf"),
    ]
    written = []
    for pdf_obj, fname in docs:
        out = os.path.join(output_folder, fname)
        pdf_obj.output(out)
        written.append(out)
    return written


def main():
    written = build_all(OUTPUT_FOLDER)
    print(f"Output: {OUTPUT_FOLDER}\n")
    for path in written:
        size = os.path.getsize(path) // 1024
        print(f"  OK  {os.path.basename(path):30s}  {size} KB")
    print("\nDone.")


if __name__ == "__main__":
    main()

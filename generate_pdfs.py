"""
generate_pdfs.py  –  Job application PDF generator
Place : C:\\Users\\Shefin\\Claude_Job_tailor\\
Font  : Calibri (Windows)
Photo : shef.png (same folder – embedded in both EN and DE CV)

Run:
    python generate_pdfs.py
"""

import os, re, sys, warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
sys.stdout.reconfigure(encoding="utf-8")
from fpdf import FPDF

# ── Config ────────────────────────────────────────────────────────────────────
SCRIPT_DIR    = os.path.dirname(os.path.abspath(__file__))
FONTS         = r"C:\Windows\Fonts"
FONT          = "Calibri"
PHOTO_PATH    = os.path.join(SCRIPT_DIR, "shef.png")
OUTPUT_FOLDER = r"C:\Users\Shefin\JobApplications\Wölfel_WorkingStudent-Vibroacoustics_2026-04-01"

# ── Colours ───────────────────────────────────────────────────────────────────
BLACK = (0,   0,   0)
DGRN  = (50,  50,  50)
MGRN  = (100, 100, 100)
LGRN  = (190, 190, 190)

# ── Page geometry (mm, A4) ────────────────────────────────────────────────────
ML, MR, MT, MB = 16, 16, 16, 13
PW, PH         = 210, 297
TW             = PW - ML - MR

LH  = 5.4   # standard line height (was 5.0)
LHS = 4.9   # bullet line height  (was 4.5)

# ═══════════════════════════════════════════════════════════════════════════════
# Layout engine
# ═══════════════════════════════════════════════════════════════════════════════

class PDFBase(FPDF):
    def __init__(self):
        super().__init__("P", "mm", "A4")
        self.set_margins(ML, MT, MR)
        self.set_auto_page_break(True, MB)
        for style, fname in [("",   "calibri.ttf"),
                              ("B",  "calibrib.ttf"),
                              ("I",  "calibrii.ttf"),
                              ("BI", "calibriz.ttf")]:
            self.add_font(FONT, style, os.path.join(FONTS, fname))

    def f(self, style="", size=10, color=BLACK):
        self.set_font(FONT, style, size)
        self.set_text_color(*color)

    def hrule(self, lw=0.35, color=MGRN):
        self.set_draw_color(*color)
        self.set_line_width(lw)
        y = self.get_y()
        self.line(ML, y, ML + TW, y)
        self.set_draw_color(0, 0, 0)

    def _tokens(self, text):
        out = []
        for seg in re.split(r'(\*\*[^*]+\*\*)', text.strip()):
            bold = seg.startswith("**") and seg.endswith("**")
            for w in (seg[2:-2] if bold else seg).split():
                out.append((w, bold))
        return out

    def _sw(self, size):
        self.set_font(FONT, "", size); return self.get_string_width(" ")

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
        if cur: lines.append(cur)
        return lines

    def _draw_line(self, toks, x, y, size, lh):
        sp = self._sw(size)
        self.set_xy(x, y)
        for i, (w, b) in enumerate(toks):
            if i:
                self.f("", size, BLACK); self.cell(sp, lh, " ", ln=0)
            self.f("B" if b else "", size, BLACK)
            self.cell(self._ww(w, b, size), lh, w, ln=0)

    def inline_text(self, text, max_w=None, size=10, lh=LH, x=None, gap_after=2.0):
        if max_w is None: max_w = TW
        if x     is None: x     = ML
        tokens = self._tokens(text)
        if not tokens: return
        lines = self._pack(tokens, max_w, size)
        y = self.get_y()
        for line in lines:
            self._draw_line(line, x, y, size, lh)
            y += lh
        self.set_xy(ML, y + gap_after)


class ResumePDF(PDFBase):

    def name_header(self, name, contact, photo_path=""):
        PHOTO_W, PHOTO_H = 26, 33
        if photo_path and os.path.isfile(photo_path):
            self.f("B", 24, BLACK)          # font size: 22 → 24
            self.set_xy(ML, MT)
            self.cell(TW - PHOTO_W - 4, 12, name, ln=0)
            self.image(photo_path, x=ML + TW - PHOTO_W, y=MT, w=PHOTO_W, h=PHOTO_H)
            self.set_xy(ML, MT + 13)
        else:
            self.f("B", 24, BLACK)
            self.set_xy(ML, MT)
            self.cell(TW, 12, name, ln=1)
        self.hrule(0.4, LGRN)
        self.ln(2)
        self.f("", 10, MGRN)                # contact font: 9 → 10
        self.cell(TW, 5, contact, ln=1, align="C")
        self.ln(4)

    def sec(self, title, gap_before=5, gap_after=2.5):
        self.ln(gap_before)
        self.f("B", 12, BLACK)              # section header: 11 → 12
        self.cell(TW, 6, title.upper(), ln=1)
        self.hrule(0.4, DGRN)
        self.ln(gap_after)

    def job(self, company, dates, role):
        dw = self.get_string_width(dates)
        self.f("B", 11, BLACK)              # company font: 10 → 11
        self.set_xy(ML, self.get_y())
        self.cell(TW - dw, 6, company, ln=0)
        self.f("", 10, MGRN)               # dates font: 9.5 → 10
        self.cell(dw, 6, dates, ln=1, align="R")
        self.f("BI", 10, DGRN)             # role font: 9.5 → 10
        self.cell(TW, 5, role, ln=1)
        self.ln(1)

    def proj(self, name, dates):
        dw = self.get_string_width(dates)
        self.f("B", 11, BLACK)              # project name: 10 → 11
        self.set_xy(ML, self.get_y())
        self.cell(TW - dw, 5.5, name, ln=0)
        self.f("", 10, MGRN)
        self.cell(dw, 5.5, dates, ln=1, align="R")
        self.ln(0.8)

    def bullet(self, text, size=10, lh=LHS):     # bullet text: 9.5 → 10
        BX, TX = ML + 3, ML + 7
        tokens = self._tokens(text)
        lines  = self._pack(tokens, TW - 7, size)
        y = self.get_y()
        if y + len(lines) * lh + 2 > PH - MB:
            self.add_page(); y = self.get_y()
        for li, ltoks in enumerate(lines):
            if li == 0:
                self.f("", size, MGRN)
                self.set_xy(BX, y)
                self.cell(TX - BX, lh, "\u2022", ln=0)
            else:
                self.set_xy(TX, y)
            sp = self._sw(size)
            for i, (w, b) in enumerate(ltoks):
                if i:
                    self.f("", size, BLACK); self.cell(sp, lh, " ", ln=0)
                self.f("B" if b else "", size, BLACK)
                self.cell(self._ww(w, b, size), lh, w, ln=0)
            y += lh
        self.set_xy(ML, y + 0.8)

    def skill_row(self, category, value, size=10.5, lh=LH):   # skills: 10 → 10.5
        self.set_xy(ML, self.get_y())
        self.f("B", size, BLACK)
        cw = self.get_string_width(category + ":  ")
        self.cell(cw, lh, category + ":", ln=0)
        self.inline_text(value, max_w=TW - cw, size=size, lh=lh,
                         x=ML + cw, gap_after=0.5)

    def edu(self, institution, dates, degree, detail):
        dw = self.get_string_width(dates)
        self.f("B", 10.5, BLACK)            # edu: 10 → 10.5
        self.set_xy(ML, self.get_y())
        self.cell(TW - dw, 5.5, institution, ln=0)
        self.f("", 10, MGRN)
        self.cell(dw, 5.5, dates, ln=1, align="R")
        self.f("I", 10, DGRN)
        self.cell(TW, 5, degree, ln=1)
        self.f("", 10, MGRN)
        self.cell(TW, 4.5, detail, ln=1)
        self.ln(1.5)

    def lang_row(self, items):
        col_w = TW / len(items)
        y = self.get_y()
        for i, (lang, level) in enumerate(items):
            self.f("B", 10.5, BLACK)
            self.set_xy(ML + i * col_w, y)
            self.cell(col_w * 0.45, LH, lang, ln=0)
            self.f("", 10.5, MGRN)
            self.cell(col_w * 0.55, LH, level, ln=0)
        self.ln(LH + 1)


class CoverLetterPDF(PDFBase):

    def sender_block(self, name, lines):
        self.f("B", 18, BLACK)
        self.cell(TW, 9, name, ln=1, align="C")
        self.hrule(0.3, LGRN)
        self.ln(2)
        for line in lines:
            self.f("", 10, MGRN)
            self.cell(TW, 5, line, ln=1, align="C")
        self.ln(5)

    def date_addressee(self, date, addressee):
        self.f("B", 10.5, BLACK)
        self.cell(TW, LH, addressee, ln=0)
        self.f("", 10.5, MGRN)
        dw = self.get_string_width(date)
        self.set_x(ML + TW - dw)
        self.cell(dw, LH, date, ln=1, align="R")
        self.ln(5)

    def subject(self, text):
        self.f("B", 11, BLACK)
        self.inline_text(text, max_w=TW, size=11, lh=LH, gap_after=5)

    def paragraph(self, text, size=10.5, lh=5.5, gap_after=4.5):
        self.f("", size, BLACK)
        self.multi_cell(TW, lh, text, align="J")
        self.ln(gap_after)

    def closing(self, valediction, name):
        self.f("", 10.5, BLACK)
        self.cell(TW, LH, valediction, ln=1)
        self.ln(3)
        self.f("B", 10.5, BLACK)
        self.cell(TW, LH, name, ln=1)


# ═══════════════════════════════════════════════════════════════════════════════
# Content  –  English
# ═══════════════════════════════════════════════════════════════════════════════

EN = {
    "name":    "SHEFIN FRANCIS JUSTINE",
    "contact": "f.shefin01@gmail.com  |  +49 15510703983  |  linkedin.com/in/shefin01  |  Erlangen, Germany",

    "summary": (
        "Computational Engineering student at FAU with about 1.5 years of work experience "
        "writing Python and MATLAB code for sensor systems and data processing. At my last job "
        "I built the full pipeline from hardware control to signal processing to live output — "
        "mostly working with ultrasonic sensors in a small deep-tech team. I enjoy problems "
        "that sit at the border of physics and software, and I am comfortable picking up new "
        "tools and working independently on longer tasks. I also have simulation experience "
        "with OpenFOAM, Simulink, and Abaqus from both university and side projects."
    ),

    "experience": [
        {
            "company": "Xyma Analytics Private Limited, IIT Madras Research Park, India",
            "dates":   "July 2022 – September 2023",
            "role":    "Python Developer – Ultrasonic Sensor Systems",
            "bullets": [
                "There was no live output from the sensors — engineers had to wait hours for any feedback. "
                "Built a **Python** pipeline (**pandas, matplotlib**) to read raw sensor data and display "
                "results in real time, cutting the feedback loop from hours down to seconds.",
                "Hardware control was still being done manually for every test run, making results hard "
                "to reproduce. Automated all transducer control using the **PicoSDK API** in **Python** "
                "(**asyncio, struct**) — the same idea as Arduino programming but fully scripted, which "
                "made test runs reproducible and removed a lot of manual steps.",
                "The sensors had to work in noisy, high-temperature environments where signal quality "
                "was poor. Wrote custom filtering and feature extraction code in **Python (SciPy, "
                "PeakUtils)** and **MATLAB** that pushed detection accuracy up by 15%.",
                "Several legacy processing scripts were still being run by hand each time a test "
                "finished. Hooked them into the SDK and HTTP APIs (**requests**) so they ran "
                "automatically and cut manual effort roughly in half.",
                "Real-time processing was too slow on CPU to meet timing requirements. Moved the "
                "signal processing to GPU using **CUDA and CuPy** — throughput went up by 200% "
                "and the system met its real-time constraints.",
            ],
        },
        {
            "company": "Renault Nissan Technology & Business Centre India",
            "dates":   "March 2021 – December 2022",
            "role":    "Intern – Research & Development Lab",
            "bullets": [
                "The team had no systematic tool for comparing combustion behaviour across fuel types. "
                "Built a **Simulink** digital twin modelling how air-fuel ratio affects flame temperature "
                "for 6 different hydrocarbons, giving engineers a clear way to compare fuels side by side.",
                "The earlier methane combustion model had numerical stability issues. Rebuilt it as a "
                "213-reaction model in **MATLAB** using 4th-order Runge-Kutta integration — the "
                "instability went away and the results matched published data.",
                "Team members without Simulink access couldn't use the models at all. Rebuilt the same "
                "calculations in **Excel with VBA** so everyone could use them — also cut manual "
                "calculation time by 50%.",
                "Reviewed 7 research papers on catalytic converter kinetics and put together a short "
                "comparison that helped the team narrow down catalyst formulations for further testing.",
            ],
        },
    ],

    "projects": [
        {
            "name": "Particle Simulation in 3D (C++, CUDA, MPI)", "dates": "Apr 2025 – Jun 2025",
            "bullets": [
                "Built a physics simulation in **C++** and **CUDA** that models particle motion, "
                "spring-damper contact forces, and wall collisions using explicit time stepping — "
                "all force and motion kernels written from scratch, no physics library involved.",
                "Extended the single-GPU version to run across multiple GPUs using **MPI** with "
                "domain decomposition. Communication overhead was the main challenge — partitioned "
                "the domain carefully so inter-GPU data transfer happened only at boundaries, "
                "keeping scaling efficiency above 80% on 4 GPUs.",
            ],
        },
        {
            "name": "Numerical PDE Solvers using Python", "dates": "Nov 2024 – Feb 2025",
            "bullets": [
                "Wrote solvers from scratch in **Python** for the unsteady heat equation, laminar "
                "boundary layer flow, and the steady **Navier-Stokes equations using FVM** — no "
                "solver libraries, just **NumPy** and careful handling of discretisation and "
                "boundary conditions.",
                "Validated each solver against known analytical solutions before moving on — for "
                "the heat equation the error dropped below 0.1% at reasonable grid refinement, "
                "and the FVM Navier-Stokes solver matched the lid-driven cavity benchmark within "
                "expected tolerances. Used **Matplotlib** throughout for visual convergence checks.",
            ],
        },
        {
            "name": "Dam Break Simulation using OpenFOAM", "dates": "Apr 2025 – Jun 2025",
            "bullets": [
                "Set up and ran a two-phase dam break case in **OpenFOAM**, worked through mesh "
                "refinement and grid convergence checks, and compared **RANS, URANS, and LES** "
                "to understand how turbulence model choice affected the free-surface behaviour.",
                "Post-processed results in **ParaView** — tracked free-surface height over time "
                "and validated against the Martin & Moyce experimental data. The **LES** model "
                "matched peak height within 8%, while **RANS** over-predicted by roughly 20%, "
                "which matched the trend described in the literature.",
            ],
        },
        {
            "name": "Handwriting Recognition (CNN – MNIST)", "dates": "Nov 2024 – Jan 2025",
            "bullets": [
                "Implemented a convolutional neural network in **C++** without any ML library — "
                "wrote all the layers, activations, loss function, and backpropagation by hand. "
                "Used **Git, CMake, and shell scripts** to keep the project structured.",
                "Reached 97.2% test accuracy on **MNIST** after tuning learning rate, mini-batch "
                "size, and network depth through manual iteration — no hyperparameter library, "
                "just systematic trial and error. The full 60-epoch training run completed in "
                "under 3 minutes on CPU, which was faster than expected for a bare-metal build.",
            ],
        },
        {
            "name": "SAE – BAJA Powertrain Simulation", "dates": "Sep 2021 – Mar 2023",
            "bullets": [
                "Built torque mapping and gear optimisation tools in **Python (NumPy, SciPy, "
                "Pandas)**. Running automated parameter sweeps instead of manual tuning improved "
                "powertrain efficiency by 12% and cut the iteration time roughly in half.",
                "The simulation results fed directly into gear ratio selection for the competition "
                "prototype — presented the methodology to the faculty review panel, who approved "
                "the final drivetrain configuration based on the sweep output. The vehicle "
                "completed all dynamic events at the regional SAE BAJA round.",
            ],
        },
    ],

    "skills": [
        ("Programming",                "Python, MATLAB, C++, CUDA"),
        ("High Performance Computing", "Multi-Threading, GPU programming (CUDA, CuPy), MPI"),
        ("Simulation Software",        "OpenFOAM, Star-CCM+, Simulink, Abaqus"),
        ("Hardware Integration",       "PicoSDK API, embedded hardware interfaces, asyncio"),
        ("Documentation",              "MS-Office, LaTeX, Canva"),
        ("Methodology",                "Agile, CI/CD, Git, CMake"),
        ("Soft Skills",                "Analytical thinking, problem-solving, independent work, technical communication"),
    ],
    "education": [
        {"institution": "Friedrich-Alexander-Universität (FAU), Erlangen-Nürnberg, Germany",
         "dates": "Nov 2024 – Present",
         "degree": "Master of Science – Computational Engineering", "detail": "GPA: 2.8"},
        {"institution": "Anna University, Chennai, India",
         "dates": "June 2018 – May 2022",
         "degree": "Bachelor of Engineering – Mechanical Engineering", "detail": "GPA: 2.5"},
    ],
    "languages": [("Tamil", "Native"), ("German", "B1"), ("English", "C1")],
}


# ═══════════════════════════════════════════════════════════════════════════════
# Content  –  German (Lebenslauf)
# ═══════════════════════════════════════════════════════════════════════════════

DE = {
    "name":    "SHEFIN FRANCIS JUSTINE",
    "contact": "f.shefin01@gmail.com  |  +49 15510703983  |  linkedin.com/in/shefin01",
    "address": "Westlichestadtmauer str. 54m, 91054 Erlangen",
    "birth":   "Geburtsdatum: [bitte eintragen]",

    "summary": (
        "Ich studiere Computational Engineering an der FAU und habe knapp eineinhalb Jahre "
        "Berufserfahrung im Bereich Python- und MATLAB-basierter Daten- und Signalverarbeitung. "
        "Den Großteil dieser Zeit habe ich bei einem Deep-Tech-Startup gearbeitet, wo ich die "
        "gesamte Messkette von der Hardware-Steuerung bis zur Echtzeit-Auswertung selbst aufgebaut "
        "habe. Ich arbeite gerne an Aufgaben, die Physik und Programmierung verbinden, und bin es "
        "gewohnt, Themen eigenständig aufzugreifen und umzusetzen. Simulationserfahrung habe ich "
        "mit OpenFOAM, Simulink und Abaqus aus Studium und eigenen Projekten."
    ),

    "experience": [
        {
            "company": "Xyma Analytics Private Limited, IIT Madras Research Park, Indien",
            "dates":   "Juli 2022 – September 2023",
            "role":    "Python Developer – Ultraschall-Sensorsysteme",
            "bullets": [
                "Es gab keine Echtzeit-Ausgabe — Ingenieure mussten Stunden auf Auswertungen warten. "
                "Eine **Python**-Pipeline (**pandas, matplotlib**) entwickelt, die Rohdaten direkt "
                "verarbeitet und die Ergebnisse live anzeigt — der Feedback-Zyklus wurde von Stunden "
                "auf Sekunden verkürzt.",
                "Die Hardware-Steuerung der Ultraschallwandler lief noch manuell, was Messreihen "
                "schwer reproduzierbar machte. Gesamte Steuerung über die **PicoSDK API** in "
                "**Python** (**asyncio, struct**) automatisiert — ähnlich wie Arduino-Programmierung, "
                "aber vollständig geskriptet. Dadurch wurden Tests reproduzierbar und viele manuelle "
                "Schritte weggefallen.",
                "Die Sensoren mussten in lauten, heißen Umgebungen funktionieren, was die "
                "Signalqualität stark beeinträchtigte. Eigene Filter- und Merkmalsextraktions-"
                "algorithmen in **Python (SciPy, PeakUtils)** und **MATLAB** entwickelt, die die "
                "Erkennungsgenauigkeit um 15 % verbessert haben.",
                "Mehrere ältere Auswertungsskripte liefen noch manuell nach jedem Test. Über SDK "
                "und HTTP-APIs (**requests**) automatisiert, sodass der manuelle Aufwand ungefähr "
                "halbiert wurde.",
                "Die Signalverarbeitung war auf der CPU zu langsam für Echtzeit-Betrieb. Auf die "
                "GPU mit **CUDA und CuPy** verlagert — der Durchsatz stieg um 200 % und die "
                "Timing-Anforderungen wurden erfüllt.",
            ],
        },
        {
            "company": "Renault Nissan Technology & Business Centre India",
            "dates":   "März 2021 – Dezember 2022",
            "role":    "Praktikant – Forschungs- und Entwicklungslabor",
            "bullets": [
                "Das Team hatte kein systematisches Werkzeug zum Vergleich des Verbrennungsverhaltens "
                "verschiedener Kraftstoffe. Einen **Simulink**-Digitalen-Zwilling aufgebaut, der den "
                "Einfluss des Luft-Kraftstoff-Verhältnisses auf die Flammentemperatur für 6 "
                "Kraftstofftypen modelliert.",
                "Das bestehende Methanverbrennungsmodell hatte numerische Stabilitätsprobleme. Als "
                "213-Reaktionen-Modell in **MATLAB** mit Runge-Kutta-Verfahren 4. Ordnung neu "
                "implementiert — die Instabilität wurde behoben und die Ergebnisse stimmten mit "
                "veröffentlichten Daten überein.",
                "Kollegen ohne Simulink-Zugang konnten die Modelle nicht nutzen. Die gleichen "
                "Berechnungen in **Excel mit VBA** nachgebaut — hat außerdem manuelle Berechnungszeit "
                "um 50 % reduziert.",
                "7 Forschungsartikel zur Katalysatorkinetik ausgewertet und einen kurzen Vergleich "
                "erstellt, der dem Team bei der Auswahl geeigneter Katalysatorformulierungen geholfen hat.",
            ],
        },
    ],

    "projects": [
        {
            "name": "Partikelsimulation in 3D (C++, CUDA, MPI)", "dates": "Apr. 2025 – Jun. 2025",
            "bullets": [
                "Eine Physiksimulation in **C++** und **CUDA** entwickelt, die Partikelbewegung, "
                "Feder-Dämpfer-Kontaktkräfte und Wandkollisionen mit expliziter Zeitintegration "
                "berechnet — alle Kraft- und Bewegungskernel von Grund auf selbst geschrieben.",
                "Die Einzelprozessor-Version auf mehrere GPUs mit **MPI** und Domain Decomposition "
                "erweitert. Der Kommunikations-Overhead war die Hauptherausforderung — die Domain "
                "so partitioniert, dass GPU-Datentransfer nur an Grenzen stattfindet, wodurch die "
                "Skalierungseffizienz auf 4 GPUs über 80 % gehalten wurde.",
            ],
        },
        {
            "name": "Numerische PDE-Löser mit Python", "dates": "Nov. 2024 – Feb. 2025",
            "bullets": [
                "Löser für die instationäre Wärmegleichung, Grenzschichtströmung und stationäre "
                "**Navier-Stokes-Gleichungen (FVM)** von Grund auf in **Python** geschrieben — "
                "ohne Solver-Bibliotheken, nur **NumPy** und sorgfältige Diskretisierung.",
                "Jeden Löser gegen bekannte analytische Lösungen validiert. Beim Wärmegleichungs-"
                "löser lag der Fehler bei vernünftiger Gitterverfeinerung unter 0,1 %. Der "
                "FVM-Navier-Stokes-Löser traf das Benchmark-Ergebnis (Deckel-getriebene Kavität) "
                "innerhalb der erwarteten Toleranzen. **Matplotlib** für visuelle Konvergenzprüfungen.",
            ],
        },
        {
            "name": "Dambruch-Simulation mit OpenFOAM", "dates": "Apr. 2025 – Jun. 2025",
            "bullets": [
                "Zweiphasen-Dambruch in **OpenFOAM** aufgesetzt und simuliert, Netzverfeinerung "
                "und Gitterkonvergenz untersucht sowie **RANS, URANS und LES** verglichen, um "
                "den Einfluss des Turbulenzmodells auf das Freispiegelverhalten zu verstehen.",
                "Ergebnisse in **ParaView** ausgewertet und gegen experimentelle Daten (Martin & "
                "Moyce) validiert. Das **LES**-Modell traf die gemessene Maximalwellenhöhe auf "
                "8 % genau, während **RANS** um etwa 20 % abwich — entspricht dem in der "
                "Literatur beschriebenen Trend.",
            ],
        },
        {
            "name": "Handschrifterkennung (CNN – MNIST)", "dates": "Nov. 2024 – Jan. 2025",
            "bullets": [
                "Ein neuronales Netz in **C++** von Grund auf implementiert — alle Schichten, "
                "Aktivierungen, Loss-Funktion und Backpropagation selbst geschrieben, ohne "
                "ML-Bibliothek. Projekt mit **Git, CMake und Shell-Skripten** strukturiert.",
                "Nach manueller Abstimmung von Lernrate, Batch-Größe und Netzwerktiefe eine "
                "Testgenauigkeit von 97,2 % auf **MNIST** erreicht. Die Trainingszeit für "
                "60 Epochen lag unter 3 Minuten auf einer normalen CPU — für eine so direkte "
                "Implementierung überraschend schnell.",
            ],
        },
        {
            "name": "SAE – BAJA Antriebsstrang-Simulation", "dates": "Sep. 2021 – Mär. 2023",
            "bullets": [
                "Drehmomentkartierung und Getriebeoptimierung in **Python (NumPy, SciPy, Pandas)** "
                "umgesetzt. Automatisierte Parameterstudien statt manuellem Tuning haben den "
                "Wirkungsgrad um 12 % verbessert und die Iterationszeit halbiert.",
                "Die Getriebeempfehlungen aus der Simulation flossen direkt in den Fahrzeugprototypen "
                "ein — die Methodik dem Fakultätsgremium präsentiert, das die finale Antriebskonfiguration "
                "auf Basis der Sweep-Ergebnisse freigab. Das Fahrzeug absolvierte alle Wertungsprüfungen "
                "beim regionalen SAE-BAJA-Wettbewerb.",
            ],
        },
    ],

    "skills": [
        ("Programmierung",        "Python, MATLAB, C++, CUDA"),
        ("Hochleistungsrechnen",  "Multi-Threading, GPU-Programmierung (CUDA, CuPy), MPI"),
        ("Simulationssoftware",   "OpenFOAM, Star-CCM+, Simulink, Abaqus"),
        ("Hardware-Integration",  "PicoSDK API, eingebettete Hardware-Schnittstellen, asyncio"),
        ("Dokumentation",         "MS-Office, LaTeX, Canva"),
        ("Methodik",              "Agile, CI/CD, Git, CMake"),
        ("Soziale Kompetenzen",   "Analytisches Denken, eigenständige Arbeitsweise, technische Kommunikation, Teamarbeit"),
    ],
    "education": [
        {"institution": "Friedrich-Alexander-Universität (FAU), Erlangen-Nürnberg",
         "dates": "Nov. 2024 – heute",
         "degree": "Master of Science – Computational Engineering", "detail": "Note: 2,8"},
        {"institution": "Anna University, Chennai, Indien",
         "dates": "Juni 2018 – Mai 2022",
         "degree": "Bachelor of Engineering – Maschinenbau", "detail": "Note: 2,5"},
    ],
    "languages": [("Tamil", "Muttersprache"), ("Deutsch", "B1"), ("Englisch", "C1")],
}


# ═══════════════════════════════════════════════════════════════════════════════
# Cover letter content  –  English
# ═══════════════════════════════════════════════════════════════════════════════

CL_EN = {
    "sender_name":  "Shefin Francis Justine",
    "sender_lines": [
        "Westlichestadtmauer str. 54m, 91054 Erlangen",
        "+49 15510703983  |  f.shefin01@gmail.com  |  linkedin.com/in/shefin01",
    ],
    "date":      "01 April 2026",
    "addressee": "Wölfel Engineering  —  Höchberg",
    "subject":   "Application: Working Student – Mechatronic Product Development / Vibroacoustic Test Benches",
    "paragraphs": [
        ("I came across your job posting and it describes almost exactly the kind of work I have been "
         "doing for the past year and a half. At Xyma Analytics I built the measurement software for "
         "an ultrasonic sensor system from scratch — that meant writing the hardware control code "
         "(using an embedded API similar to Arduino), building the data pipeline in Python, and "
         "writing my own signal processing algorithms to deal with noise and extract useful features. "
         "The whole thing was essentially a software-driven test bench, which is why your role "
         "caught my attention straight away."),
        ("Looking at the three main tasks you describe: I have done all of them. Setting up and "
         "maintaining test benches — yes, that was my day-to-day at Xyma, including automating "
         "sensor hardware and writing scripts so tests could run without manual input. Running "
         "experiments and evaluating results — I did this iteratively to improve algorithm "
         "performance, so reading measurement data, spotting problems, and adjusting the approach "
         "is familiar work. And analysing data in MATLAB and Python — I use both regularly. MATLAB "
         "for signal processing and modelling (also at my Renault Nissan internship), Python for "
         "everything data-heavy. On top of that, my M.Sc. coursework gives me a decent background "
         "in the physical side — fluid mechanics, structural mechanics, FEM — which I think helps "
         "when working on vibration and acoustics problems."),
        ("I would be glad to join Wölfel and contribute to the team. I am available immediately "
         "and happy to work on-site in Höchberg. If you would like to talk further, I am easy "
         "to reach by phone or email."),
    ],
    "valediction": "Kind regards,",
    "name": "Shefin Francis Justine",
}


# ═══════════════════════════════════════════════════════════════════════════════
# Cover letter content  –  German
# ═══════════════════════════════════════════════════════════════════════════════

CL_DE = {
    "sender_name":  "Shefin Francis Justine",
    "sender_lines": [
        "Westlichestadtmauer str. 54m, 91054 Erlangen",
        "+49 15510703983  |  f.shefin01@gmail.com  |  linkedin.com/in/shefin01",
    ],
    "date":      "01. April 2026",
    "addressee": "Wölfel Engineering  —  Höchberg",
    "subject":   "Bewerbung: Werkstudent – Mechatronische Produktentwicklung / Vibroakustische Prüfstände",
    "paragraphs": [
        ("Ihre Stellenanzeige hat mich direkt angesprochen, weil sie genau die Art von Arbeit "
         "beschreibt, mit der ich in den letzten eineinhalb Jahren beschäftigt war. Bei Xyma "
         "Analytics habe ich die Messsoftware für ein Ultraschall-Sensorsystem von Grund auf "
         "aufgebaut — von der Hardware-Steuerung über die Datenpipeline bis zur Signalverarbeitung. "
         "Das war im Wesentlichen ein softwaregesteuerter Prüfstand, weshalb Ihre Ausschreibung "
         "sofort meine Aufmerksamkeit hatte."),
        ("Zu den drei Aufgabenbereichen, die Sie nennen: Prüfstandsentwicklung und -betrieb war "
         "mein Alltag bei Xyma — ich habe Sensorhardware automatisiert und Testabläufe so "
         "aufgebaut, dass sie ohne manuelle Eingriffe laufen. Versuche durchführen und auswerten "
         "habe ich ebenfalls regelmäßig gemacht, meistens um Algorithmen iterativ zu verbessern. "
         "Und Messdaten in MATLAB und Python analysieren gehört für mich zum Standard — MATLAB "
         "für Signalverarbeitung und Modelle (auch während meines Praktikums bei Renault Nissan), "
         "Python für alles Datenintensive. Dazu kommt mein Studium, das mir eine solide Grundlage "
         "in Strömungsmechanik, Strukturmechanik und numerischen Methoden gegeben hat."),
        ("Ich würde mich freuen, Teil des Wölfel-Teams zu werden und an echten Produktprojekten "
         "mitzuarbeiten. Ich bin ab sofort verfügbar und gerne auch vor Ort in Höchberg. "
         "Für Rückfragen stehe ich jederzeit zur Verfügung."),
    ],
    "valediction": "Mit freundlichen Grüßen,",
    "name": "Shefin Francis Justine",
}


# ═══════════════════════════════════════════════════════════════════════════════
# Render helpers
# ═══════════════════════════════════════════════════════════════════════════════

def build_resume(data, photo_path=""):
    pdf = ResumePDF()
    pdf.add_page()
    pdf.name_header(data["name"], data["contact"], photo_path)
    if "address" in data:
        pdf.f("", 10, MGRN)
        pdf.cell(TW, 4.5, data["address"], ln=1, align="C")
        pdf.cell(TW, 4.5, data["birth"],   ln=1, align="C")
        pdf.ln(2)
    pdf.sec("Summary", gap_before=0)
    pdf.inline_text(data["summary"], size=10.5, lh=LH, gap_after=1)
    pdf.sec("Work Experience")
    for j in data["experience"]:
        pdf.job(j["company"], j["dates"], j["role"])
        for b in j["bullets"]: pdf.bullet(b)
        pdf.ln(1.5)
    pdf.sec("Skills")
    for cat, val in data["skills"]: pdf.skill_row(cat, val)
    pdf.ln(1)
    pdf.sec("Languages")
    pdf.lang_row(data["languages"])
    pdf.sec("Education")
    for e in data["education"]: pdf.edu(e["institution"], e["dates"], e["degree"], e["detail"])
    pdf.sec("Projects")
    for p in data["projects"]:
        pdf.proj(p["name"], p["dates"])
        for b in p["bullets"]: pdf.bullet(b)
        pdf.ln(1.5)
    return pdf


def build_cover_letter(data):
    pdf = CoverLetterPDF()
    pdf.add_page()
    pdf.sender_block(data["sender_name"], data["sender_lines"])
    pdf.date_addressee(data["date"], data["addressee"])
    pdf.subject(data["subject"])
    for para in data["paragraphs"]: pdf.paragraph(para)
    pdf.closing(data["valediction"], data["name"])
    return pdf


def build_all(output_folder, photo_path=PHOTO_PATH):
    """Generate all 4 documents into output_folder. Returns list of written paths."""
    os.makedirs(output_folder, exist_ok=True)
    photo = photo_path if os.path.isfile(photo_path) else ""
    if not photo:
        print(f"Note: photo not found at {photo_path}")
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


# ═══════════════════════════════════════════════════════════════════════════════
# CLI entry point
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    written = build_all(OUTPUT_FOLDER)
    print(f"Output: {OUTPUT_FOLDER}\n")
    for path in written:
        print(f"  OK  {os.path.basename(path)}")
    print("\nDone.")


if __name__ == "__main__":
    main()

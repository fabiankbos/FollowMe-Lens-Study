#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FollowMe Lens Study
Lensstudie voor Follow-Me trackingcamera's (Marshall CV574).
- Importeert een stage uit een DXF (SCAD Re-Event export)
- Camera's plaatsen, richten en een lens kiezen (vaste lenzentabel)
- Heatmap van beeldkwaliteit (pixels per meter) op doelhoogte boven het podium
- Obstakels (uit de DXF of handmatig) met zichtlijncontrole
- Multicam: gedeelde heatmap en overlap van samenwerkende camera's
- PDF-rapport met heatmap, cameranaam, lens en alle waarden

Blauwdruk: één Python-bestand, tkinter, PyInstaller + NSIS, auto-update via GitHub Releases.
"""

import sys
import os
import math
import json
import re
import random
import time
import gc
import zlib
import array
import hashlib
import cProfile
import pstats
import plistlib
import io
import base64
import struct
import tempfile
import threading
import traceback
import subprocess
import datetime
import urllib.request
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont

try:
    import ctypes
except ImportError:          # pragma: no cover
    ctypes = None

CREDIT = "Created by Fabian Bos"          # maker (Engels, besloten 20-12; ook in de PDF-voettekst vanaf v0.028)
DEFAULT_AUTHOR = "Fabian Bos"             # auteur op het voorblad (Instellingen)
APP_NAME = "FollowMe Lens Study"
APP_ID = "FollowMe-Lens-Study"
VERSION = "v0.036"
GITHUB_USER = "fabiankbos"
GITHUB_REPO = "FollowMe-Lens-Study"
# Permanente auto-update-URL's: NOOIT wijzigen
VERSION_URL = "https://raw.githubusercontent.com/%s/%s/main/version.json" % (GITHUB_USER, GITHUB_REPO)
SETUP_URL = "https://github.com/%s/%s/releases/latest/download/%s-Setup.exe" % (GITHUB_USER, GITHUB_REPO, APP_ID)
PROJECT_EXT = ".fmls"


# ===========================================================================
#  CRASHLOG
# ===========================================================================

def app_data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_ID)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        path = tempfile.gettempdir()
    return path


CRASH_LOG = os.path.join(app_data_dir(), "crash.log")


def write_crash(exc_type, exc, tb, where="main"):
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(CRASH_LOG, "a", encoding="utf-8") as fh:
            fh.write("=" * 70 + "\n")
            fh.write("%s  %s %s  (%s)\n" % (datetime.datetime.now().isoformat(timespec="seconds"),
                                            APP_NAME, VERSION, where))
            fh.write(text + "\n")
    except OSError:
        pass
    return text


def _excepthook(exc_type, exc, tb):
    write_crash(exc_type, exc, tb, "excepthook")
    try:
        messagebox.showerror(APP_NAME, "Er ging iets mis. Details staan in:\n%s\n\n%s" % (CRASH_LOG, exc))
    except tk.TclError:
        pass


def _thread_excepthook(args):
    write_crash(args.exc_type, args.exc_value, args.exc_traceback, "thread")




# ===========================================================================
#  TEKSTEN EN BEGRIPPEN (één plek; alles wat in de PDF komt, plus vaste begrippen)
# ===========================================================================
# Sleutel -> (Nederlands, Engels). Engels volgt in het PDF-pakket; None = nog niet vertaald (dan Nederlands).
# Gebruik: tx("sleutel") of tx("sleutel", waarde, ...) voor teksten met %-velden.
TEXT_LANG = "nl"
TEXTS = {
    # --- begrippen (interface en PDF) ---
    "camera": ("Camera", None),
    "cameras": ("Camera's", None),
    "block": ("Blok", None),
    "blocks": ("Blokken", None),
    "area": ("Gebied", None),
    "areas": ("Gebieden", None),
    "obstacles": ("Obstakels", None),
    "q_good": ("Goed", None),
    "q_fair": ("Matig", None),
    "q_poor": ("Slecht", None),
    "not_visible": ("Niet in beeld", None),
    "blocked": ("Geblokkeerd", None),
    "yes": ("ja", None),
    "no": ("nee", None),
    # --- legenda ---
    "lg_title": ("Legenda heatmap", None),
    "lg_none": ("Geen bruikbare camera", None),
    "lg_one": ("1 camera", None),
    "lg_two": ("2 camera's", None),
    "lg_three": ("3 of meer", None),
    "lg_usable_short": ("(bruikbaar = ≥ %d px/m)", None),
    "lg_gap_short": ("Gat (gearceerd)", None),
    "lg_miss": ("Mist (gearceerd)", None),
    "miss": ("mist %s", None),
    "lg_pxm": ("(px/m; tussen haakjes: persoon 1,80 m in beeld)", None),
    "lg_gap": ("Gat: geen camera >= %d px/m (gearceerd)", None),
    "lg_usable": ("Bruikbaar = zicht vrij en >= %d px/m", None),
    "lg_note1": ("Gemeten op %s boven het podium,", None),
    "lg_note2": ("beeldresolutie %s, px/m op horizontale resolutie.", None),
    "lg_note3": ("Persoon 1,80 m = px/m x 1,8 pixels hoog.", None),
    "lg_shared": ("Legenda gedeeld", None),
    "lg_overlap": ("Legenda overlap", None),
    # --- kop en voet ---
    "page_of": ("Pagina %d / %d", None),
    "subtitle_model": ("Follow-Me trackingcamera's  •  %s", None),
    # --- PDF-pakket: voorblad, kop en voet (v0.028) ---
    "pdf_doc": ("Lensstudie", None),
    "cv_venue": ("Venue", None),
    "cv_client": ("Klant", None),
    "cv_date": ("Showdatum", None),
    "cv_author": ("Auteur", None),
    "cv_rev": ("Revisie", None),
    "cv_export": ("Geëxporteerd", None),
    "cv_note": ("Opmerking", None),
    "cv_cams": ("Camera's", None),
    "cv_made": ("Gemaakt met %s %s", None),
    "ft_export": ("Geëxporteerd %s", None),
    "rev": ("v%d", None),
    "on": ("aan", None),
    "off": ("uit", None),
    # --- hoe lees je dit ---
    "hw_title": ("Hoe lees je dit", None),
    "hw_sub": ("Uitleg bij de begrippen, kleuren en tekeningen in deze lensstudie", None),
    "hw_pxm_h": ("Pixels per meter (px/m)", None),
    "hw_pxm1": ("Hoeveel pixels van het Follow-Me-beeld één meter beslaat, gemeten op de doelhoogte.", None),
    "hw_pxm2": ("Hoe meer pixels, hoe beter Follow-Me iemand kan volgen.", None),
    "hw_pxm_ex": ("Voorbeeld: een persoon van 1,80 m op een plek met %s px/m is 1,80 x %s = %s px hoog in beeld.",
                  None),
    "hw_col_h": ("Kleuren (grenzen bij deze export)", None),
    "hw_cal": ("Deze grenzen zijn geijkt op echte shows.", None),
    "hw_own": ("Dit project gebruikt eigen grenzen. Die wijken af van de ijking.", None),
    "own_short": ("Eigen grenzen", None),
    "hw_miss_h": ("Mist", None),
    "hw_miss1": ("Het deel van de tracking area dat de camera niet ziet: het valt buiten beeld of er staat iets voor. Vanaf 5 % "
                 "staat het erbij, in het rood. De gekleurde rand op de plattegrond is de tracking area.", None),
    "hw_blk_h": ("Geblokkeerd", None),
    "hw_blk1": ("Er staat iets tussen de camera en de plek, zoals truss, decor of een LED-wall. De camera ziet daar "
                "niemand, hoe goed de lens ook is.", None),
    "hw_gap_h": ("Gat (gearceerd)", None),
    "hw_gap1": ("Plek waar geen enkele camera van de multicam-groep bruikbaar is (zicht vrij en >= %d px/m).", None),
    "hw_mc_h": ("Gedeeld en Overlap (multicam)", None),
    "hw_mc1": ("Gedeeld: per plek de beste camera van de groep.", None),
    "hw_mc2": ("Overlap: hoeveel camera's een plek bruikbaar zien. Bij 2 of meer kan een andere camera overnemen.",
               None),
    "hw_cam_h": ("Het camerabeeld lezen", None),
    "hw_cam1": ("Wat de camera ziet, met de echte lensvervorming uit het Follow-Me-lensprofiel.", None),
    "hw_cam2": ("Gekleurde punten zijn de heatmap op doelhoogte, donkere punten zijn geblokkeerd.", None),
    "hw_cam3": ("Grijze vlakken zijn obstakels. Het kruis is het focuspunt.", None),
    "hw_angle": ("De hoek waaronder de camera op de vloer kijkt (0° = plat, 90° = recht van boven). Goed is "
                "14° tot 65°. Platter: lastiger te zien of iemand vooraan of achteraan staat. Steiler: minder lichaam en "
                "houding te zien.", None),
    "hw_cam4": ("Personen staan erin als figuur, met hun lengte in pixels.", None),
    "hw_fm_h": ("Follow-Me-instellingen", None),
    "hw_fm1": ("Per camera de waarden zoals je ze in Follow-Me invult: Calculated Camera Position en Mirror/Flip.",
               None),
    "hw_prj_h": ("Dit project", None),
    "hw_prj_target": ("Doelhoogte", None),
    "hw_prj_target_v": ("%s boven het podium", None),
    "hw_prj_res": ("Beeldresolutie", None),
    "hw_prj_model": ("Camera", None),
    "hw_prj_overlap": ("Overlapgrens multicam", None),
    "hw_prj_grid": ("Rastermaat heatmap", None),
    # --- Follow-Me-instellingen ---
    "fm_title": ("Follow-Me-instellingen", None),
    "fm_sub": ("Per camera de waarden voor Follow-Me  •  Calculated Camera Position en Controls", None),
    "fm_xp": ("X Position", None),
    "fm_yp": ("Y Position", None),
    "fm_zp": ("Z Position", None),
    "fm_xr": ("X Rotation", None),
    "fm_yr": ("Y Rotation", None),
    "fm_zr": ("Z Rotation", None),
    "fm_hfov": ("hFov", None),
    "fm_vfov": ("vFov", None),
    "fm_mirror": ("Mirror", None),
    "fm_flip": ("Flip", None),
    "fm_note1": ("Posities in meters (de coördinaten van de tekening), rotaties en beeldhoeken in graden.", None),
    "fm_note2": ("hFov en vFov zonder lensvervorming, zoals Follow-Me ze toont. Mirror + Flip aan = camera "
                 "ondersteboven.", None),
    # --- tracking area (v0.029) ---
    "ta": ("Tracking area", None),
    "ta_all": ("alle gebieden", None),
    "ta_out": ("Buiten tracking area", None),
    "hw_ta_h": ("Tracking area", None),
    "hw_ta1": ("Een camera met een eigen tracking area telt alleen de gebieden waar hij voor bedoeld is. Dekking, px/m, "
               "persoon en multicam gaan alleen over die gebieden; de rest staat vaag op zijn heatmap.", None),
    # --- camerapagina (v0.028.1: kort en voor de klant) ---
    "cp_t_cover": ("Dekking", None),
    "cp_t_pxm": ("Px/m (min – max)", None),
    "cp_t_person": ("Persoon 1,80 m", None),
    "sp_blocked": ("geblokkeerd", None),
    "sp_out": ("niet in beeld", None),
    "cp_mount": ("Ophanghoogte", None),
    "cp_dist": ("Afstand tot het speelvlak", None),
    # --- inkijkhoek (v0.032) ---
    "an_name": ("Inkijkhoek", None),
    "an_flat": ("Plat", None),
    "an_good": ("Goed", None),
    "an_steep": ("Steil", None),
    "an_val": ("%s in het focuspunt (%s)", None),
    "an_part_small": ("%s op een klein deel (%s)", None),
    "an_part_big": ("%s op een groot deel (%s)", None),
    "an_part_all": ("%s op bijna de hele tracking area (%s)", None),
    "an_unit": ("Hoek:", None),
    "cp_areas": ("In beeld per gebied", None),
    "cp_total": ("Totaal", None),
    "cp_fm": ("Follow-Me", None),
    "cp_fm_pos": ("Position X / Y / Z", None),
    "cp_fm_rot": ("Rotation X / Y / Z", None),
    "cp_fm_misc": ("hFov  •  Mirror / Flip", None),
    # --- personen ---
    "ps_title": ("Personen", None),
    "ps_name": ("Persoon", None),
    "ps_len": ("Lengte", None),
    "ps_px": ("In beeld", None),
    "ps_state": ("Zicht", None),
    "ps_more": ("+ %d meer", None),
    # --- operator view ---
    "op_title": ("Operator view", None),
    "op_sub": ("Monitoren naast elkaar, zoals de volgspotters ze zien  •  %s", None),
    "op_group": ("Multicam-groep", None),
    "op_rest": ("Camera's buiten de multicam-groep", None),
    "op_all": ("Alle camera's", None),
    "op_mon": ("Monitor %d – %s  •  %s", None),
    # --- overzicht ---
    "ov_title": ("Overzicht", None),
    "ov_setup": ("Opstelling", None),
    "ov_setup1": ("Posities en beeldkaders van alle camera's.", None),
    "ov_setup2": ("De heatmap per camera staat op de camerapagina's.", None),
    "ov_obst": ("Obstakels: %s, %d uit de DXF (lagen/DXF-blokken)", None),
    "n_block": ("%d eigen blok", None),
    "n_blocks": ("%d eigen blokken", None),
    "ov_shared": ("Gedeelde dekking multicam: %s", None),
    "col_camera": ("Camera", None),
    "col_lens": ("Lens", None),
    "col_hv": ("H x V", None),
    "col_pos": ("Positie X / Y / Z (m)", None),
    "col_pantilt": ("Pan / Tilt", None),
    "col_cover": ("Dekking", None),
    "col_pxm": ("Px/m min–max", None),
    "col_person": ("Persoon 1,80 m", None),
    "range_px": ("%s – %s px", None),
    # --- opstelling ---
    "st_title": ("Opstelling", None),
    "st_sub": ("Camera's met kijkkegel tot de doelhoogte  •  voor-, zij- en bovenaanzicht", None),
    "st_front": ("Vooraanzicht – vanuit de zaal", None),
    "st_side": ("Zijaanzicht – zaal links, podium rechts", None),
    "st_top": ("Bovenaanzicht", None),
    "ortho_floor": ("vloer %s m", None),
    "ortho_target": ("doelhoogte %s m", None),
    "scale_m": ("%d m", None),
    # --- multicam ---
    "mc_title": ("Multicam", None),
    "mc_sub": ("%d samenwerkende camera's  •  gedeelde heatmap en overlap", None),
    "mc_shared": ("Gedeeld – beste camera per plek", None),
    "mc_overlap": ("Overlap – aantal bruikbare camera's", None),
    "mc_group": ("Groep", None),
    "mc_xyz": ("X / Y / Z (m)", None),
    "mc_pxm": ("Px/m min – max", None),
    "mc_shared_row": ("Gedeelde dekking (≥ 1 camera ≥ %d px/m)", None),
    "mc_overlap_row": ("Overlap (≥ 2 camera's)", None),
    "mc_gap_row": ("Gat (geen bruikbare camera)", None),
    "mc_shared_area": ("Gedeelde dekking %s", None),
    # --- camerapagina ---
    "cp_sub": ("%s  •  lens %s", None),
    "cp_view": ("Camerabeeld (met lensvervorming)", None),
    "cp_plan": ("Plattegrond – heatmap", None),
    "cp_side": ("Zijaanzicht in kijkrichting", None),
    "cp_values": ("Waarden", None),
    # --- waarden per camera (scherm en PDF) ---
    "v_camera": ("Camera", None),
    "v_lens": ("Lens", None),
    "v_profile": ("Lensprofiel", None),
    "v_profile_val": ("Follow-Me %s (%s px)", None),
    "v_fisheye": ("fisheye", None),
    "v_calib": ("kalibratie", None),
    "v_fov": ("Beeldhoek H x V", None),
    "v_res": ("Resolutie", None),
    "v_flip": ("Ondersteboven (Mirror + Flip)", None),
    "v_pos": ("Positie X / Y / Z", None),
    "v_ptr": ("Pan / Tilt / Roll", None),
    "v_height": ("Hoogte boven doelvlak", None),
    "v_aim": ("Focuspunt", None),
    "v_aim_dist": ("Afstand tot focuspunt", None),
    "v_aim_img": ("Beeld bij focuspunt (B x H)", None),
    "v_aim_pxm": ("Px/m in focuspunt", None),
    "v_aim_none": ("Focuspunt", None),
    "v_aim_none_val": ("raakt doelvlak niet (camera kijkt omhoog)", None),
    "v_cover_area": ("Dekking %s", None),
    "v_cover_total": ("Dekking totaal", None),
    "v_cover": ("Dekking speelvlak", None),
    "v_blocked": ("Geblokkeerd door obstakel", None),
    "v_near": ("Dichtstbij in beeld", None),
    "v_far": ("Verst in beeld", None),
    "v_near_img": ("Beeld dichtstbij (B x H)", None),
    "v_far_img": ("Beeld verst (B x H)", None),
    "v_pxm": ("Pixels per meter (min – max)", None),
    "v_person": ("Persoon 1,80 m (min – max)", None),
    "v_worst": ("Slechtste plek in beeld", None),
}


def tx(key, *args):
    """Tekst uit TEXTS in de gekozen taal (TEXT_LANG), eventueel met %-waarden ingevuld."""
    nl, en = TEXTS[key]
    s = en if TEXT_LANG == "en" and en else nl
    return s % args if args else s


def fmt(v, nd=1, unit=""):
    """Getal met komma als decimaalteken."""
    if v is None:
        return "–"
    if abs(v) < 0.5 * 10 ** (-nd):
        v = 0.0                      # geen "-0,00"
    s = ("%." + str(nd) + "f") % v
    s = s.replace(".", ",")
    if not unit:
        return s
    return s + unit if unit == "°" else s + " " + unit


def parse_num(s):
    return float(str(s).strip().replace(",", "."))


def version_tuple(v):
    v = str(v).strip().lstrip("vV")
    parts = []
    for p in v.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts)

# ===========================================================================
#  DXF-INLEZEN (pure Python, streaming)
# ===========================================================================

DXF_KEEP_TYPES = {"INSERT", "LINE", "LWPOLYLINE", "ARC", "CIRCLE", "POLYLINE",
                  "VERTEX", "SEQEND", "3DFACE"}
DXF_SOLID_TYPES = {"3DSOLID", "BODY", "REGION", "SURFACE", "PLANESURFACE", "EXTRUDEDSURFACE", "LOFTEDSURFACE",
                   "REVOLVEDSURFACE", "SWEPTSURFACE"}        # vorm staat als binaire ACIS-data achteraan de DXF
DXF_KEEP_TYPES |= DXF_SOLID_TYPES
DXF_SOLID_CODES = {"5", "8", "67"}
DXF_KEEP_CODES = {"2", "8", "10", "20", "30", "11", "21", "31", "12", "22", "32",
                  "13", "23", "33", "38", "40", "41", "42", "43", "50", "51",
                  "67", "70", "71", "72", "73", "74", "210", "220", "230"}

# $INSUNITS -> meter per tekeningeenheid
DXF_UNITS = {
    "mm": 0.001,
    "cm": 0.01,
    "m": 1.0,
    "inch": 0.0254,
    "feet": 0.3048,
}
INSUNITS_MAP = {1: "inch", 2: "feet", 4: "mm", 5: "cm", 6: "m"}


class DxfData:
    def __init__(self):
        self.insunits = None
        self.blocks = {}      # naam -> (basispunt, [entiteiten])
        self.model = []       # entiteiten in model space
        self.solids = {}      # handle -> binaire ACIS-data (SAB) van een 3D-solid
        self.path = ""


def dxf_read(path, progress=None):
    """Leest een ASCII-DXF. Bewaart alleen geometrie die de tool nodig heeft.
    Geoptimaliseerd: het snelle pad (entiteitsdata) staat bovenaan de lus."""
    data = DxfData()
    data.path = path
    total = max(1, os.path.getsize(path))
    keep_codes = DXF_KEEP_CODES
    keep_types = DXF_KEEP_TYPES
    blocks = data.blocks
    model = data.model
    section = None
    pending = None            # "section", "header", "blockhdr" of None
    header_var = None
    cur_block = None          # [naam, [bx, by, bz], ents]
    ent = None                # [type, [(code, waarde), ...]] of None (overslaan)
    keep_solid = DXF_SOLID_CODES
    sab = None                # [handle, [hex, ...]] van de solid-data die nu gelezen wordt
    count = 0

    def sab_done():
        if sab is not None and sab[0] and sab[1]:
            try:
                raw = bytes.fromhex("".join(sab[1]))
            except ValueError:
                return
            if raw[:4] in (b"ASM ", b"ACIS"):
                data.solids[sab[0]] = raw

    with open(path, "r", encoding="cp1252", errors="replace") as fh:
        for code_line, val_line in zip(fh, fh):
            code = code_line.strip()
            if code != "0":
                if ent is not None:
                    if code in keep_codes:
                        ent[1].append((code, val_line.rstrip("\r\n")))
                    continue
                if sab is not None:
                    if code == "310":
                        sab[1].append(val_line.strip())
                    elif code == "320":
                        sab[0] = val_line.strip()
                    continue
                if pending is None:
                    continue
                val = val_line.strip()
                if pending == "section":
                    if code == "2":
                        section = val
                        pending = "header" if val == "HEADER" else None
                elif pending == "header":
                    if code == "9":
                        header_var = val
                    elif header_var == "$INSUNITS" and code == "70":
                        try:
                            data.insunits = int(val)
                        except ValueError:
                            data.insunits = None
                elif pending == "blockhdr":
                    if code == "2" and cur_block[0] is None:
                        cur_block[0] = val_line.rstrip("\r\n")
                    elif code == "10":
                        cur_block[1][0] = _num(val)
                    elif code == "20":
                        cur_block[1][1] = _num(val)
                    elif code == "30":
                        cur_block[1][2] = _num(val)
                continue
            # ---- groepscode 0: nieuw object ----
            count += 1
            if count % 3000 == 0:
                time.sleep(0)     # GIL vrijgeven: de interface blijft reageren tijdens het laden
            if progress is not None and count % 50000 == 0:
                progress(min(0.99, fh.buffer.tell() / total) if hasattr(fh, "buffer") else 0.5)
            val = val_line.strip()
            if section == "BLOCKS":
                if val == "BLOCK":
                    cur_block = [None, [0.0, 0.0, 0.0], []]
                    pending = "blockhdr"
                    ent = None
                    continue
                if val == "ENDBLK":
                    if cur_block is not None and cur_block[0] is not None:
                        blocks[cur_block[0]] = (tuple(cur_block[1]), cur_block[2])
                    cur_block = None
                    pending = None
                    ent = None
                    continue
                if val == "ENDSEC":
                    section = None
                    ent = None
                    pending = None
                    continue
                pending = None
                if cur_block is not None and val in keep_types:
                    ent = (val, [])
                    keep_codes = keep_solid if val in DXF_SOLID_TYPES else DXF_KEEP_CODES
                    cur_block[2].append(ent)
                else:
                    ent = None
                continue
            if section == "ENTITIES":
                if val == "ENDSEC":
                    section = None
                    ent = None
                    continue
                if val in keep_types:
                    ent = (val, [])
                    keep_codes = keep_solid if val in DXF_SOLID_TYPES else DXF_KEEP_CODES
                    model.append(ent)
                else:
                    ent = None
                continue
            if section == "ACDSDATA":
                sab_done()
                sab = None
                if val == "ACDSRECORD":
                    sab = [None, []]
                elif val == "ENDSEC":
                    section = None
                continue
            ent = None
            if val == "SECTION":
                pending = "section"
            elif val == "ENDSEC":
                section = None
                pending = None
    if progress is not None:
        progress(1.0)
    return data


def _num(s, default=0.0):
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


def _first(kv):
    d = {}
    for c, v in kv:
        if c not in d:
            d[c] = v
    return d


def _m_mul(a, b):
    return [[a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j] + a[i][3] * b[3][j]
             for j in range(4)] for i in range(4)]


def _m_ident():
    return [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def _m_ocs(nx, ny, nz):
    """Arbitrary Axis Algorithm (DXF-standaard) als 4x4-matrix OCS -> WCS."""
    ln = math.sqrt(nx * nx + ny * ny + nz * nz)
    if ln < 1e-12:
        return _m_ident()
    nx, ny, nz = nx / ln, ny / ln, nz / ln
    if abs(nz - 1.0) < 1e-12:
        return _m_ident()
    if abs(nx) < 1.0 / 64 and abs(ny) < 1.0 / 64:
        ax = (nz, 0.0, -nx)
    else:
        ax = (-ny, nx, 0.0)
    la = math.sqrt(ax[0] ** 2 + ax[1] ** 2 + ax[2] ** 2)
    ax = (ax[0] / la, ax[1] / la, ax[2] / la)
    ay = (ny * ax[2] - nz * ax[1], nz * ax[0] - nx * ax[2], nx * ax[1] - ny * ax[0])
    return [[ax[0], ay[0], nx, 0.0], [ax[1], ay[1], ny, 0.0], [ax[2], ay[2], nz, 0.0],
            [0.0, 0.0, 0.0, 1.0]]


def _xf(m, x, y, z):
    return (m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
            m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
            m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3])


_BLOCK_SUFFIX = re.compile(r"_\d+$")


def block_base(name):
    """SCAD maakt kopieen van een blok als naam_2, naam_3 ...: die horen bij elkaar."""
    return _BLOCK_SUFFIX.sub("", name.strip())


class FlatGeometry:
    """Model-space geometrie in meters. Elk lijnstuk / elke driehoek hoort bij een groep
    (effectieve laag, pad van bloknamen) zodat obstakels op laag of blok gekozen kunnen worden."""

    def __init__(self):
        self.segs = []
        self.tris = []
        self.seg_g = []
        self.tri_g = []
        self.groups = []          # gid -> (laag, (bloknaam, ...))
        self.solid_n = 0          # 3D-solids in de tekening
        self.solid_bad = {}       # groep -> aantal solids dat niet (helemaal) gelezen is


# ---------------------------------------------------------------------------
#  3D-SOLIDS (v0.036): de vorm staat als binaire ACIS-data (SAB) in de DXF. Alleen lezen wat nodig is om er
#  driehoeken van te maken: vlakken, randen, hoekpunten en de verplaatsing van het geheel.
# ---------------------------------------------------------------------------

SOLID_MIN_FACE = 0.10      # m; kleinere vlakjes (boutgaten, koppelingen) overslaan
SOLID_MIN_WIDTH = 0.06     # m; smallere vlakken (kokers, randen van platen) overslaan
SOLID_SKIP = 0.25          # m; kleinere voorwerpen (koppelingen, magneten) helemaal overslaan
SOLID_BOX = 1.5            # m; kleinere voorwerpen met veel details (lampen, led-panelen) worden een doos
SOLID_BOX_TRIS = 60        # vanaf zoveel driehoeken
SOLID_MIN_RADIUS = 0.10    # m; dunnere buizen overslaan: steigerwerk zou miljoenen vlakken geven


class SolidError(ValueError):
    pass


def sab_records(b):
    """SAB -> ([(naam, [(soort, waarde), ...]), ...], gedeelde krommen).
    soort: p = verwijzing, i = getal, d = kommagetal, v = punt/richting, b = ja/nee, t = tekst."""
    unpack = struct.unpack_from
    wide = b[:15] == b"ASM BinaryFile8"          # 8 bytes per getal/verwijzing in plaats van 4
    isz, ifm = (8, "<q") if wide else (4, "<i")
    i = 15 + 4 * isz
    n = len(b)
    for _ in range(3):                           # programma, versie, datum
        i += 2 + b[i + 1]
    i += 27                                      # schaal en toleranties
    recs = []
    subs = []                                    # gedeelde krommen/vlakken: [recordnummer, eerste waarde, naamdeel]
    cur = []
    name = []
    opened = False
    while i < n:
        t = b[i]
        i += 1
        if t == 12:
            cur.append(("p", unpack(ifm, b, i)[0]))
            i += isz
        elif t == 6:
            cur.append(("d", unpack("<d", b, i)[0]))
            i += 8
        elif t == 4 or t == 21:
            cur.append(("i", unpack(ifm, b, i)[0]))
            i += isz
        elif t == 10 or t == 11:
            cur.append(("b", t == 10))
        elif t == 13 or t == 14:
            ln = b[i]
            part = b[i + 1:i + 1 + ln].decode("latin-1")
            if opened:
                if part != "ref":
                    subs.append((len(recs), len(cur), len(name)))
                opened = False
            name.append(part)
            i += 1 + ln
            if part.startswith("End-of"):
                break
        elif t == 17:
            recs.append(("-".join(name), cur, name))
            cur = []
            name = []
        elif t == 19 or t == 20:
            cur.append(("v", unpack("<3d", b, i)))
            i += 24
        elif t == 15:
            opened = True
        elif t == 16:
            opened = False
        elif t == 7:
            i += 1 + b[i]
        elif t == 8:
            i += 2 + unpack("<H", b, i)[0]
        elif t == 9 or t == 18:
            ln = unpack("<I", b, i)[0]
            cur.append(("t", b[i + 4:i + 4 + ln]))
            i += 4 + ln
        elif t == 2:
            i += 1
        elif t == 3:
            i += 2
        elif t == 5:
            i += 4
        elif t == 22:
            i += 16
        elif t == 23:
            i += 8
        else:
            raise SolidError("onbekend onderdeel %d" % t)
    return recs, subs


def _bspline_points(deg, knots, ctrl, rational, t0, t1, n):
    """n + 1 punten van een B-spline tussen t0 en t1 (De Boor)."""
    out = []
    last = len(ctrl) - 1
    for s in range(n + 1):
        t = min(max(t0 + (t1 - t0) * s / n, knots[deg]), knots[last + 1])
        k = deg
        while k < last and t >= knots[k + 1]:
            k += 1
        d = [ctrl[j + k - deg] for j in range(deg + 1)]
        for r in range(1, deg + 1):
            for j in range(deg, r - 1, -1):
                lo, hi = knots[j + k - deg], knots[j + 1 + k - r]
                a = (t - lo) / (hi - lo) if hi > lo else 0.0
                d[j] = tuple((1.0 - a) * u + a * v for u, v in zip(d[j - 1], d[j]))
        p = d[deg]
        out.append((p[0] / p[3], p[1] / p[3], p[2] / p[3]) if rational else p)
    return out


def _dist2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2


class SolidReader:
    """Eén 3D-solid: van SAB naar punten en driehoeken (in tekeningeenheden)."""

    def __init__(self, raw, scale):
        self.recs, self.subs = sab_records(raw)
        self.scale = scale                       # tekeningeenheid -> meter
        self.eps = 0.001 / scale                 # 1 mm
        self.kind = ["surface" if ("-surface" in r[0]) else "curve" if "-curve" in r[0] and "coedge" not in r[0]
                     else r[2][-1] if r[2] and r[2][-1] in ("vertex", "edge", "point", "loop", "face", "coedge") else
                     "coedge" if "coedge" in r[2] else r[0] for r in self.recs]
        self.edges = {}
        self.points = []
        self.index = {}
        self.tris = []
        self.missed = 0                          # vlakke delen die niet gelukt zijn

    def ptr(self, k, kind):
        kinds = self.kind
        n = len(kinds)
        return [v for q, v in self.recs[k][1] if q == "p" and 0 <= v < n and kinds[v] == kind]

    def vertex(self, k):
        pt = self.ptr(k, "point")
        for q, v in self.recs[pt[0]][1]:
            if q == "v":
                return v
        raise SolidError("hoekpunt zonder plaats")

    def steps(self, radius, span):
        """Aantal lijnstukken voor een boog: dunne buizen grof, grote rondingen fijn."""
        r = radius * self.scale
        per = 6 if r < 0.1 else 12 if r < 0.5 else 32 if r < 5.0 else 64
        return max(1, int(math.ceil(per * abs(span) / (2.0 * math.pi) - 1e-6)))

    def curve(self, k, t0, t1):
        """Punten op kromme k van t0 naar t1, of None als deze soort niet te lezen is."""
        name, args, parts = self.recs[k]
        if name.startswith("ellipse"):
            c, nrm, maj = [v for q, v in args if q == "v"][:3]
            ratio = next(v for q, v in args if q == "d")
            r = math.sqrt(maj[0] ** 2 + maj[1] ** 2 + maj[2] ** 2)
            mnr = ((nrm[1] * maj[2] - nrm[2] * maj[1]) * ratio, (nrm[2] * maj[0] - nrm[0] * maj[2]) * ratio,
                   (nrm[0] * maj[1] - nrm[1] * maj[0]) * ratio)
            n = self.steps(r, t1 - t0)
            out = []
            for s in range(n + 1):
                a = t0 + (t1 - t0) * s / n
                ca, sa = math.cos(a), math.sin(a)
                out.append((c[0] + ca * maj[0] + sa * mnr[0], c[1] + ca * maj[1] + sa * mnr[1],
                            c[2] + ca * maj[2] + sa * mnr[2]))
            return out
        if not name.startswith("intcurve"):
            return None
        first = 0
        if len(parts) > 2 and parts[2] == "ref":      # verwijst naar een kromme die al eerder in het bestand staat
            ref = next((v for q, v in args[1:] if q == "i" and v >= 0), -1)
            if not 0 <= ref < len(self.subs):
                return None
            rk, first, np = self.subs[ref]
            _n, args, parts = self.recs[rk]
            parts = parts[np:]
        else:
            first = next((j for j, (q, _v) in enumerate(args) if q == "b"), 2) + 1
            parts = parts[2:]
        form = next((p for p in parts if p in ("nubs", "nurbs")), None)
        if form is None:
            return None
        a = args[first:]
        if len(a) < 6 or [q for q, _v in a[:5]] != ["i"] * 5:
            return None
        deg, nk = a[2][1], a[4][1]
        if not 1 <= deg <= 9 or not 2 <= nk <= 5000:
            return None
        knots = []
        for j in range(nk):
            knots.extend([a[5 + 2 * j][1]] * a[6 + 2 * j][1])
        knots = [knots[0]] + knots + [knots[-1]]
        nc = len(knots) - deg - 1
        dim = 4 if form == "nurbs" else 3
        vals = a[5 + 2 * nk:5 + 2 * nk + nc * dim]
        if nc <= deg or len(vals) < nc * dim or any(q != "d" for q, _v in vals):
            return None
        vals = [v for _q, v in vals]
        ctrl = [tuple(vals[j * dim:j * dim + dim]) for j in range(nc)]
        if dim == 4:
            ctrl = [(x * w, y * w, z * w, w) for x, y, z, w in ctrl]
        if deg == 1 and nc == 2:
            n = 1
        else:
            ln = math.sqrt(sum(_dist2([c / (p[3] if dim == 4 else 1.0) for c in p[:3]],
                                      [c / (q[3] if dim == 4 else 1.0) for c in q[:3]])
                               for p, q in zip(ctrl, ctrl[1:]))) * self.scale
            n = 6 if ln < 0.3 else min(64, max(12, 2 * (nk - 1)))
        return _bspline_points(deg, knots, ctrl, dim == 4, t0, t1, n)

    def edge(self, k):
        """Punten van rand k, van begin- naar eindpunt."""
        got = self.edges.get(k)
        if got is not None:
            return got
        vs = self.ptr(k, "vertex")
        if not vs:
            raise SolidError("rand zonder hoekpunten")
        p0 = self.vertex(vs[0])
        p1 = self.vertex(vs[-1])
        out = [p0, p1]
        cv = self.ptr(k, "curve")
        ts = [v for q, v in self.recs[k][1] if q == "d"][:2]
        if cv and len(ts) == 2 and not self.recs[cv[0]][0].startswith("straight"):
            lim = max(self.eps * 4.0, 1e-6) ** 2
            pts = None
            for sg in (1.0, -1.0):                    # kromme kan omgekeerd doorlopen worden
                c = self.curve(cv[0], sg * ts[0], sg * ts[1])
                if c is None:
                    break
                if _dist2(c[0], p0) <= lim and _dist2(c[-1], p1) <= lim:
                    pts = c
                    break
            if pts is not None:
                out = [p0] + pts[1:-1] + [p1]
        self.edges[k] = out
        return out

    def loops(self, face):
        """Randen per gat/omtrek van een vlak: [[rand (puntenlijst), ...], ...]."""
        out = []
        lp = self.ptr(face, "loop")
        seen = set()
        while lp and lp[0] not in seen:
            k = lp[0]
            seen.add(k)
            ce = self.ptr(k, "coedge")
            edges = []
            c = ce[0] if ce else None
            done = set()
            while c is not None and c not in done:
                done.add(c)
                ed = self.ptr(c, "edge")
                if ed:
                    pts = self.edge(ed[0])
                    rev = next((v for q, v in self.recs[c][1] if q == "b"), False)
                    edges.append(pts[::-1] if rev else pts)
                nxt = self.recs[c][1][3]
                c = nxt[1] if nxt[0] == "p" and 0 <= nxt[1] < len(self.kind) and self.kind[nxt[1]] == "coedge" else None
            if edges:
                out.append(edges)
            lp = self.ptr(k, "loop")
        return out

    def ring(self, edges):
        """Randen achter elkaar -> gesloten puntenlijst (zonder dubbele punten), of None als hij niet sluit."""
        lim = (self.eps * 4.0) ** 2
        out = []
        for pts in edges:
            if out and _dist2(out[-1], pts[0]) > lim:
                if _dist2(out[-1], pts[-1]) > lim:
                    return None
                pts = pts[::-1]
            for p in pts:
                if not out or _dist2(out[-1], p) > 1e-12:
                    out.append(p)
        if len(out) > 1:
            if _dist2(out[0], out[-1]) > lim:
                return None
            out.pop()
        return out

    def add(self, a, b, c):
        if a is b or b is c or a is c:
            return
        idx = []
        for p in (a, b, c):
            k = self.index.get(p)
            if k is None:
                k = self.index[p] = len(self.points)
                self.points.append(p)
            idx.append(k)
        if idx[0] != idx[1] and idx[1] != idx[2] and idx[0] != idx[2]:
            self.tris.append(tuple(idx))

    def flat(self, rings, surface):
        """Vlakke omtrek met gaten -> driehoeken. False als de punten niet in één vlak liggen."""
        big = max(rings, key=len)
        nx = ny = nz = 0.0
        for (ax, ay, az), (bx, by, bz) in zip(big, big[1:] + big[:1]):     # Newell: normaal van een willekeurige veelhoek
            nx += (ay - by) * (az + bz)
            ny += (az - bz) * (ax + bx)
            nz += (ax - bx) * (ay + by)
        ln = math.sqrt(nx * nx + ny * ny + nz * nz)
        if ln < 1e-9:
            return False
        nx, ny, nz = nx / ln, ny / ln, nz / ln
        o = big[0]
        if not surface.startswith("plane"):
            for r in rings:
                for p in r:
                    if abs((p[0] - o[0]) * nx + (p[1] - o[1]) * ny + (p[2] - o[2]) * nz) > self.eps:
                        return False
        drop = 0 if abs(nx) >= max(abs(ny), abs(nz)) else 1 if abs(ny) >= abs(nz) else 2
        i, j = ((1, 2), (0, 2), (0, 1))[drop]
        polys = [[(p[i], p[j], p) for p in r] for r in rings if len(r) >= 3]
        if not polys:
            return False
        around = sum(math.sqrt(_dist2(p, q)) for p, q in zip(big, big[1:] + big[:1]))
        if ln / max(around, 1e-9) < SOLID_MIN_WIDTH / self.scale:      # ln = 2 x oppervlak; / omtrek = breedte
            return True
        for a, b, c in polygon_triangles(polys):
            self.add(a[2], b[2], c[2])
        return True

    def strip(self, a, b):
        """Vlak tussen twee randen (puntenlijsten in dezelfde richting)."""
        i = j = 0
        na, nb = len(a) - 1, len(b) - 1
        while i < na or j < nb:
            if j >= nb or (i < na and (i + 1) * nb <= (j + 1) * na):
                self.add(a[i], a[i + 1], b[j])
                i += 1
            else:
                self.add(a[i], b[j + 1], b[j])
                j += 1

    def curved(self, loops, rings, surface):
        """Gebogen vlak benaderen: tussen twee randen, of vanuit het midden van de omtrek."""
        if len(rings) >= 2:
            a, b = sorted(rings, key=len)[-2:]
            k = min(range(len(b)), key=lambda q: _dist2(a[0], b[q]))
            b = b[k:] + b[:k]
            q = len(b) // 4 or 1
            pa = a[len(a) // 4 or 1 if len(a) > 1 else 0]
            if _dist2(pa, b[-q]) < _dist2(pa, b[q % len(b)]):
                b = [b[0]] + b[1:][::-1]
            self.strip(a + a[:1], b + b[:1])
            return
        edges = [e for e in loops[0] if len(e) > 1 and any(_dist2(e[0], p) > 1e-12 for p in e[1:])]
        if len(edges) == 4:
            k = 0 if len(edges[0]) + len(edges[2]) >= len(edges[1]) + len(edges[3]) else 1
            self.strip(edges[k], edges[k + 2][::-1])
            return
        r = rings[0]
        mid = (sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r), sum(p[2] for p in r) / len(r))
        for a, b in zip(r, r[1:] + r[:1]):
            self.add(a, b, mid)

    def thin(self, k, surface):
        """Dunne buis of kleine afronding?"""
        args = self.recs[k][1]
        if surface.startswith("cone"):
            maj = [v for q, v in args if q == "v"][2]
            r = math.sqrt(maj[0] ** 2 + maj[1] ** 2 + maj[2] ** 2)
        else:
            r = [abs(v) for q, v in args if q == "d"][1]
        return r * self.scale < SOLID_MIN_RADIUS

    def sphere(self, k):
        args = self.recs[k][1]
        c = next(v for q, v in args if q == "v")
        r = abs(next(v for q, v in args if q == "d"))
        if r * self.scale < SOLID_MIN_RADIUS:
            return
        rows = []
        for a in range(5):
            la = math.pi * (a / 4.0 - 0.5)
            rows.append([(c[0] + r * math.cos(la) * math.cos(q * math.pi / 4), c[1] + r * math.cos(la) *
                          math.sin(q * math.pi / 4), c[2] + r * math.sin(la)) for q in range(9)])
        for a, b in zip(rows, rows[1:]):
            self.strip(a, b)

    def transform(self):
        for k, (name, args, _parts) in enumerate(self.recs):
            if name == "body":
                for v in self.ptr(k, "transform"):
                    raw = next((x for q, x in self.recs[v][1] if q == "t"), None)
                    if raw is not None:
                        m = [float(x) for x in raw.split()[:13]]
                    else:
                        m = [x for q, y in self.recs[v][1] if q in "dv" for x in (y if q == "v" else (y,))][:13]
                    if len(m) == 13:
                        return m
        return None

    def simplify(self):
        """Kleine voorwerpen: weglaten of een doos ervan maken. Zo blijft een zaal vol lampen klein genoeg."""
        if not self.points:
            return
        lo = [min(p[a] for p in self.points) for a in (0, 1, 2)]
        hi = [max(p[a] for p in self.points) for a in (0, 1, 2)]
        size = max(h - v for v, h in zip(lo, hi)) * self.scale
        if size < SOLID_SKIP:
            self.points, self.tris = [], []
        elif size < SOLID_BOX and len(self.tris) > SOLID_BOX_TRIS:
            self.points = [((lo, hi)[k & 1][0], (lo, hi)[k >> 1 & 1][1], (lo, hi)[k >> 2][2]) for k in range(8)]
            self.tris = [(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
                         (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)]

    def mesh(self):
        faces = 0
        small = SOLID_MIN_FACE / self.scale
        for k, kind in enumerate(self.kind):
            if kind != "face":
                continue
            faces += 1
            su = self.ptr(k, "surface")
            surface = self.recs[su[0]][0] if su else ""
            try:
                loops = self.loops(k)
                if not loops:
                    if surface.startswith("sphere"):
                        self.sphere(su[0])
                    continue
                rings = [self.ring(e) for e in loops]
                pts = [p for e in loops for ed in e for p in ed]
                if max(max(p[a] for p in pts) - min(p[a] for p in pts) for a in (0, 1, 2)) < small:
                    continue
                if None in rings:
                    raise SolidError("rand niet gesloten")
                rings = [r for r in rings if len(r) >= 2]
                if not rings:
                    continue
                if surface.startswith(("plane", "spline")) or not surface:
                    if self.flat(rings, surface):
                        continue
                    if surface.startswith("plane"):
                        if max(len(r) for r in rings) >= 3:
                            raise SolidError("vlak zonder oppervlak")
                        continue
                if surface.startswith(("cone", "torus")) and self.thin(su[0], surface):
                    continue
                self.curved(loops, rings, surface)
            except (SolidError, IndexError, StopIteration, ValueError, ZeroDivisionError, OverflowError):
                self.missed += 1
        self.simplify()
        m = self.transform()
        pts = self.points
        if m is not None:
            s = m[12]
            pts = [((x * m[0] + y * m[3] + z * m[6]) * s + m[9], (x * m[1] + y * m[4] + z * m[7]) * s + m[10],
                    (x * m[2] + y * m[5] + z * m[8]) * s + m[11]) for x, y, z in pts]
        return pts, self.tris, faces > 0 and self.missed == 0


def solid_mesh(raw, scale):
    """Binaire data van één 3D-solid -> (punten, driehoeken als indexen, helemaal gelezen)."""
    if not raw:
        return [], [], False
    try:
        return SolidReader(raw, scale).mesh()
    except (SolidError, struct.error, IndexError, StopIteration, ValueError, ZeroDivisionError, OverflowError):
        return [], [], False


def polygon_triangles(polys):
    """Veelhoek met gaten -> driehoeken. polys: lijsten van (x, y, ...); de grootste is de omtrek, de rest gaten."""
    def area(r):
        return sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(r, r[1:] + r[:1])) / 2.0
    order = sorted(polys, key=lambda r: abs(area(r)), reverse=True)
    out = order[0] if area(order[0]) > 0 else order[0][::-1]
    holes = [h if area(h) < 0 else h[::-1] for h in order[1:]]

    def crosses(p, q, ring):
        for a, b in zip(ring, ring[1:] + ring[:1]):
            if a is p or a is q or b is p or b is q:
                continue
            d1 = (q[0] - p[0]) * (a[1] - p[1]) - (q[1] - p[1]) * (a[0] - p[0])
            d2 = (q[0] - p[0]) * (b[1] - p[1]) - (q[1] - p[1]) * (b[0] - p[0])
            d3 = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
            d4 = (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])
            if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
                return True
        return False
    holes.sort(key=lambda h: max(p[0] for p in h), reverse=True)
    for n, h in enumerate(holes):                    # gat met een snede aan de omtrek vastmaken
        k = max(range(len(h)), key=lambda q: h[q][0])
        hp = h[k]
        best = None
        for j in sorted(range(len(out)), key=lambda q: (out[q][0] - hp[0]) ** 2 + (out[q][1] - hp[1]) ** 2):
            if not crosses(hp, out[j], out) and not any(crosses(hp, out[j], g) for g in holes[n:]):
                best = j
                break
        if best is None:
            continue
        out = out[:best + 1] + h[k:] + h[:k + 1] + out[best:]
    n = len(out)
    if n < 3:
        return []

    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    turns = [turn(out[j - 1], out[j], out[(j + 1) % n]) for j in range(n)]
    if len(polys) == 1 and min(turns) >= -1e-9 and n <= 4:
        return [(out[0], out[j], out[j + 1]) for j in range(1, n - 1)]
    res = []
    idx = list(range(n))
    j = 0
    stuck = 0
    while len(idx) > 3:
        m = len(idx)
        j %= m
        a, b, c = out[idx[j - 1]], out[idx[j]], out[idx[(j + 1) % m]]
        t = turn(a, b, c)
        ear = t > 0.0
        if ear:
            x0, x1 = min(a[0], b[0], c[0]), max(a[0], b[0], c[0])
            y0, y1 = min(a[1], b[1], c[1]), max(a[1], b[1], c[1])
            for q in idx:
                p = out[q]
                if x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and p[:2] != a[:2] and p[:2] != b[:2] and p[:2] != c[:2]:
                    if turn(a, b, p) >= 0 and turn(b, c, p) >= 0 and turn(c, a, p) >= 0:
                        ear = False
                        break
        if ear or abs(t) < 1e-12 or stuck > m:       # punt op een rechte lijn: weglaten; vastgelopen: toch door
            if t > 0.0:
                res.append((a, b, c))
            idx.pop(j)
            stuck = 0
            j -= 1 if j else 0
        else:
            j += 1
            stuck += 1
    a, b, c = (out[q] for q in idx)
    if turn(a, b, c) > 0:
        res.append((a, b, c))
    return res


def dxf_flatten(data, unit_scale):
    """Zet alle model-space geometrie om naar wereldcoordinaten in meters -> FlatGeometry.
    Entiteiten op laag 0 binnen een blok krijgen de laag van de INSERT (DXF-regel)."""
    geo = FlatGeometry()
    segs = geo.segs
    tris = geo.tris
    seg_g = geo.seg_g
    tri_g = geo.tri_g
    gids = {}
    blocks = data.blocks
    root = _m_ident()
    root[0][0] = root[1][1] = root[2][2] = unit_scale
    solids = {}               # (handle, schaal) -> (punten, driehoeken, gelezen): elke solid één keer ontleden
    handles = set()

    def gid_of(layer, path):
        key = (layer, path)
        g = gids.get(key)
        if g is None:
            g = gids[key] = len(geo.groups)
            geo.groups.append(key)
        return g

    def walk(ents, m, depth, lay, path):
        if depth > 40:
            return
        n = len(ents)
        k = 0
        g = -1
        while k < n:
            # geometrie van de vorige entiteit krijgt zijn groep (één plek, geen extra werk per lijnstuk)
            if len(seg_g) < len(segs):
                seg_g.extend([g] * (len(segs) - len(seg_g)))
            if len(tri_g) < len(tris):
                tri_g.extend([g] * (len(tris) - len(tri_g)))
            etype, kv = ents[k]
            d = _first(kv)
            if d.get("67", "0").strip() == "1":       # paper space
                k += 1
                if etype == "POLYLINE":
                    while k < n and ents[k][0] == "VERTEX":
                        k += 1
                continue
            el = d.get("8", "0").strip() or "0"
            if el == "0" and lay is not None:
                el = lay
            g = gid_of(el, path)
            if etype == "INSERT":
                bname = d.get("2")
                blk = blocks.get(bname)
                if blk is not None:
                    (bx, by, bz), bents = blk
                    ix, iy, iz = _num(d.get("10")), _num(d.get("20")), _num(d.get("30"))
                    sx = _num(d.get("41"), 1.0)
                    sy = _num(d.get("42"), 1.0)
                    sz = _num(d.get("43"), 1.0)
                    rot = math.radians(_num(d.get("50")))
                    cr, sr = math.cos(rot), math.sin(rot)
                    loc = [[cr * sx, -sr * sy, 0.0, 0.0], [sr * sx, cr * sy, 0.0, 0.0],
                           [0.0, 0.0, sz, 0.0], [0.0, 0.0, 0.0, 1.0]]
                    loc[0][3] = ix - (loc[0][0] * bx + loc[0][1] * by)
                    loc[1][3] = iy - (loc[1][0] * bx + loc[1][1] * by)
                    loc[2][3] = iz - sz * bz
                    ocs = _m_ocs(_num(d.get("210"), 0.0), _num(d.get("220"), 0.0),
                                 _num(d.get("230"), 1.0))
                    sub = path if bname.startswith("*") else path + (block_base(bname),)
                    walk(bents, _m_mul(m, _m_mul(ocs, loc)), depth + 1, el, sub)
                k += 1
                continue
            if etype == "LINE":
                segs.append((_xf(m, _num(d.get("10")), _num(d.get("20")), _num(d.get("30"))),
                             _xf(m, _num(d.get("11")), _num(d.get("21")), _num(d.get("31")))))
                k += 1
                continue
            if etype == "LWPOLYLINE":
                mm = _m_mul(m, _m_ocs(_num(d.get("210"), 0.0), _num(d.get("220"), 0.0),
                                      _num(d.get("230"), 1.0)))
                elev = _num(d.get("38"))
                pts = []
                px = None
                for c, v in kv:
                    if c == "10":
                        px = _num(v)
                    elif c == "20" and px is not None:
                        pts.append(_xf(mm, px, _num(v), elev))
                        px = None
                for a in range(len(pts) - 1):
                    segs.append((pts[a], pts[a + 1]))
                if (int(_num(d.get("70"))) & 1) and len(pts) > 2:
                    segs.append((pts[-1], pts[0]))
                k += 1
                continue
            if etype in ("ARC", "CIRCLE"):
                mm = _m_mul(m, _m_ocs(_num(d.get("210"), 0.0), _num(d.get("220"), 0.0),
                                      _num(d.get("230"), 1.0)))
                cx, cy, cz, r = _num(d.get("10")), _num(d.get("20")), _num(d.get("30")), _num(d.get("40"))
                if etype == "ARC":
                    a0 = math.radians(_num(d.get("50")))
                    a1 = math.radians(_num(d.get("51"), 360.0))
                    if a1 <= a0:
                        a1 += 2 * math.pi
                else:
                    a0, a1 = 0.0, 2 * math.pi
                steps = max(4, int((a1 - a0) / (math.pi / 16)))
                prev = None
                for s in range(steps + 1):
                    a = a0 + (a1 - a0) * s / steps
                    p = _xf(mm, cx + r * math.cos(a), cy + r * math.sin(a), cz)
                    if prev is not None:
                        segs.append((prev, p))
                    prev = p
                k += 1
                continue
            if etype == "POLYLINE":
                flags = int(_num(d.get("70")))
                verts = []
                k += 1
                while k < n and ents[k][0] == "VERTEX":
                    verts.append(_first(ents[k][1]))
                    k += 1
                if k < n and ents[k][0] == "SEQEND":
                    k += 1
                if flags & 64:                              # polyface mesh
                    pos = []
                    faces = []
                    for vd in verts:
                        vf = int(_num(vd.get("70")))
                        if vf & 64:
                            pos.append(_xf(m, _num(vd.get("10")), _num(vd.get("20")), _num(vd.get("30"))))
                        elif vf & 128:
                            faces.append(vd)
                    for vd in faces:
                        idx = []
                        for c in ("71", "72", "73", "74"):
                            q = abs(int(_num(vd.get(c))))
                            if q > 0:
                                idx.append(q - 1)
                        if len(idx) >= 3 and max(idx) < len(pos):
                            tris.append((pos[idx[0]], pos[idx[1]], pos[idx[2]]))
                            if len(idx) == 4:
                                tris.append((pos[idx[0]], pos[idx[2]], pos[idx[3]]))
                elif flags & 16:                            # polygon mesh (M x N)
                    mc = int(_num(d.get("71")))
                    nc = int(_num(d.get("72")))
                    pts = [_xf(m, _num(vd.get("10")), _num(vd.get("20")), _num(vd.get("30"))) for vd in verts]
                    if mc > 1 and nc > 1 and len(pts) >= mc * nc:
                        for a in range(mc - 1):
                            for b in range(nc - 1):
                                p00 = pts[a * nc + b]
                                p01 = pts[a * nc + b + 1]
                                p10 = pts[(a + 1) * nc + b]
                                p11 = pts[(a + 1) * nc + b + 1]
                                tris.append((p00, p01, p11))
                                tris.append((p00, p11, p10))
                else:
                    if flags & 8:                           # 3D-polylijn (WCS)
                        pts = [_xf(m, _num(vd.get("10")), _num(vd.get("20")), _num(vd.get("30"))) for vd in verts]
                    else:                                   # 2D-polylijn (OCS)
                        mm = _m_mul(m, _m_ocs(_num(d.get("210"), 0.0), _num(d.get("220"), 0.0),
                                              _num(d.get("230"), 1.0)))
                        el = _num(d.get("30"))
                        pts = [_xf(mm, _num(vd.get("10")), _num(vd.get("20")), el) for vd in verts]
                    for a in range(len(pts) - 1):
                        segs.append((pts[a], pts[a + 1]))
                    if (flags & 1) and len(pts) > 2:
                        segs.append((pts[-1], pts[0]))
                continue
            if etype in DXF_SOLID_TYPES:
                h = d.get("5", "").strip()
                # echte maat: een blok kan in centimeters getekend zijn en 10 x vergroot in de tekening staan
                f = max(math.sqrt(m[0][c] ** 2 + m[1][c] ** 2 + m[2][c] ** 2) for c in (0, 1, 2))
                key = (h, float("%.3g" % f))
                sol = solids.get(key)
                if sol is None:
                    sol = solids[key] = solid_mesh(data.solids.get(h), key[1] or unit_scale)
                    new = h not in handles
                    handles.add(h)
                    if new and not sol[2]:
                        geo.solid_bad[g] = geo.solid_bad.get(g, 0) + 1
                if sol[1]:
                    pts = [_xf(m, x, y, z) for x, y, z in sol[0]]
                    tris.extend([(pts[a], pts[b], pts[c]) for a, b, c in sol[1]])
                k += 1
                continue
            if etype == "3DFACE":
                ps = [_xf(m, _num(d.get("1%d" % q)), _num(d.get("2%d" % q)), _num(d.get("3%d" % q)))
                      for q in range(4)]
                tris.append((ps[0], ps[1], ps[2]))
                if ps[3] != ps[2]:
                    tris.append((ps[0], ps[2], ps[3]))
                k += 1
                continue
            k += 1
        if len(seg_g) < len(segs):
            seg_g.extend([g] * (len(segs) - len(seg_g)))
        if len(tri_g) < len(tris):
            tri_g.extend([g] * (len(tris) - len(tri_g)))

    walk(data.model, root, 0, None, ())
    geo.solid_n = len(handles)
    return geo


# ===========================================================================
#  STAGEMODEL: lijnen voor tekening, hoogtekaart van het speelvlak
# ===========================================================================

HEIGHTMAP_RES = 0.10       # m per cel
MIN_SURFACE_WIDTH = 0.12   # m; dunnere vlakken (leuningen) tellen niet als speelvlak
MIN_SEG_LEN = 0.05         # m; kortere lijnen (tekst, details) worden niet getekend
MAX_FLOOR_HEIGHT = 4.0     # m boven de laagste geometrie; hogere vlakken (gevlogen truss, rig) zijn geen vloer
RAISED_MIN = 0.2           # m; vloer zoveel hoger dan de laagste vloer = podium
RAISED_MIN_AREA = 20.0     # m²; zo groot moet een verhoogd podium minstens zijn om de zaalvloer weg te laten
MIN_HEADROOM = 2.0         # m; vrije hoogte die een vloer nodig heeft (onder een tribune)
HALL_AREA = 1000.0         # m²; zoveel vloer zonder keuze = complete zaal in de DXF: de gebruiker kiest zelf
CLUSTER_CELL = 10.0        # m; maat voor het zoeken van het werkgebied (losse objecten ver weg vallen af)


def main_extent(geo):
    """Werkgebied: de grootste aaneengesloten groep geometrie (in vakken van 10 m).
    Losse objecten honderden meters of kilometers verderop (verdwaalde blokken) vallen erbuiten.
    -> (x0, y0, x1, y1) of None als er geen geometrie is."""
    cnt = {}
    c = CLUSTER_CELL
    for t in geo.tris:
        k = (int(math.floor(t[0][0] / c)), int(math.floor(t[0][1] / c)))
        cnt[k] = cnt.get(k, 0) + 1
    for sg in geo.segs:
        k = (int(math.floor(sg[0][0] / c)), int(math.floor(sg[0][1] / c)))
        cnt[k] = cnt.get(k, 0) + 1
    if not cnt:
        return None
    seen = set()
    best = None
    for start in cnt:
        if start in seen:
            continue
        stack = [start]
        seen.add(start)
        comp = []
        total = 0
        while stack:
            k = stack.pop()
            comp.append(k)
            total += cnt[k]
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    nb = (k[0] + di, k[1] + dj)
                    if nb in cnt and nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
        if best is None or total > best[0]:
            best = (total, comp)
    comp = best[1]
    return (min(k[0] for k in comp) * c - c, min(k[1] for k in comp) * c - c,
            (max(k[0] for k in comp) + 2) * c, (max(k[1] for k in comp) + 2) * c)


class StageModel:
    def __init__(self):
        self.plan_segs = []     # [(x1, y1, x2, y2)]
        self.segs3d = []        # [((x,y,z),(x,y,z))]
        self.hm_x0 = 0.0
        self.hm_y0 = 0.0
        self.hm_nx = 0
        self.hm_ny = 0
        self.hm = []            # rijen (y) met z of None
        self.bbox = (0.0, 0.0, 1.0, 1.0)
        self.zmin = 0.0
        self.zmax = 0.0
        self.surface_z = 0.0    # meest voorkomende vloerhoogte van het speelvlak
        self.plan_chains = []   # polylijnen plattegrond
        self.view_chains = []   # 3D-polylijnen (onderverdeeld) voor camerabeeld
        self.view_spheres = []  # omhullende bol per polylijn
        self.obst_view_spheres = []
        self.grid = None        # StageGrid (raster voor de heatmap)
        # obstakels uit de DXF
        self.obst_layers = []
        self.obst_blocks = []
        self.obst_tris = []         # vlakken die het zicht blokkeren
        self.obst_plan_chains = []
        self.obst_view_chains = []
        self.ctx_plan_chains = []   # context (zaal, rig) als het speelvlak gekozen is: lichter getekend
        self.ctx_view_chains = []
        self.ctx_view_spheres = []
        self.layer_counts = {}      # laag -> [lijnen, vlakken]
        self.dropped = 0            # objecten ver buiten het werkgebied (genegeerd)
        self.contour_count = 0      # contourlijnen gemaakt voor objecten zonder lijnen
        self.floor_note = ""        # uitleg als de zaalvloer niet als speelvlak telt
        self.needs_choice = False   # complete zaal zonder keuze: geen heatmap tot de gebruiker kiest
        self.hm_all = []            # vloerkaart van alle geometrie (voor getekende gebieden)
        self.hz_tris = []           # horizontale vlakken (onderste vloer / vrije hoogte)
        self._hm_low = None
        self.heat_tris = []         # vlakken van de heatmap-lagen: blokkeren ook het zicht
        self.floor_max = None       # instelbare hoogste vloer (Z, m); None = automatisch
        self.auto_floor_max = 0.0
        self.preview = {}           # ("L"/"B", naam) -> vereenvoudigde lijnen voor het voorbeeld
        self.floor_layers = []      # gekozen speelvlak (leeg = automatisch)
        self.floor_blocks = []
        self.area_bbox = (0.0, 0.0, 1.0, 1.0)   # omvang van het speelvlak
        self.block_counts = {}      # blok -> [lijnen, vlakken]
        self.hidden = []            # verborgen lagen/blokken [("L"/"B", naam)] (v0.030)

    def floor_low_at(self, x, y):
        """Onderste vloer met minstens MIN_HEADROOM vrije hoogte erboven (bv. zaalvloer onder een tribune),
        of None. De kaart wordt de eerste keer gemaakt."""
        if self._hm_low is None:
            if not self.hm_nx:
                return None
            low = _heightmap(self.hz_tris, self.hm_x0, self.hm_y0, self.hm_nx, self.hm_ny, self.auto_floor_max, "min")
            ceil = _heightmap(self.hz_tris, self.hm_x0, self.hm_y0, self.hm_nx, self.hm_ny, 1e9, "above", low,
                              wide_only=False)
            for lr, cr in zip(low, ceil):
                for i, (zl, zc) in enumerate(zip(lr, cr)):
                    if zl is not None and zc is not None and zc - zl < MIN_HEADROOM:
                        lr[i] = None
            self._hm_low = low
        i = int((x - self.hm_x0) / HEIGHTMAP_RES)
        j = int((y - self.hm_y0) / HEIGHTMAP_RES)
        if 0 <= i < self.hm_nx and 0 <= j < self.hm_ny:
            return self._hm_low[j][i]
        return None

    def floor_all_at(self, x, y):
        """Vloer van álle geometrie (ook zaalvloer); voor getekende heatmap-gebieden."""
        i = int((x - self.hm_x0) / HEIGHTMAP_RES)
        j = int((y - self.hm_y0) / HEIGHTMAP_RES)
        if 0 <= i < self.hm_nx and 0 <= j < self.hm_ny and self.hm_all:
            return self.hm_all[j][i]
        return None

    def height_at(self, x, y):
        i = int((x - self.hm_x0) / HEIGHTMAP_RES)
        j = int((y - self.hm_y0) / HEIGHTMAP_RES)
        if 0 <= i < self.hm_nx and 0 <= j < self.hm_ny:
            return self.hm[j][i]
        return None


def chain_segments(segs, dims):
    """Koppelt losse lijnstukken met gedeelde eindpunten tot polylijnen (minder tekenwerk)."""
    def key(p):
        return (round(p[0], 3), round(p[1], 3)) if dims == 2 else (round(p[0], 3), round(p[1], 3), round(p[2], 3))
    ends = {}
    for idx, (p, q) in enumerate(segs):
        ends.setdefault(key(p), []).append(idx)
        ends.setdefault(key(q), []).append(idx)
    used = [False] * len(segs)
    chains = []

    def other(idx, k):
        p, q = segs[idx]
        return q if key(p) == k else p

    for start in range(len(segs)):
        if used[start]:
            continue
        used[start] = True
        p, q = segs[start]
        pts = [p, q]
        for direction in (0, 1):
            while True:
                tip = pts[-1] if direction == 0 else pts[0]
                k = key(tip)
                nxt = None
                for cand in ends.get(k, ()):
                    if not used[cand]:
                        nxt = cand
                        break
                if nxt is None:
                    break
                used[nxt] = True
                o = other(nxt, k)
                if direction == 0:
                    pts.append(o)
                else:
                    pts.insert(0, o)
        chains.append(pts)
    return chains


def chain_spheres(chains):
    """Omhullende bol (midden, straal) per polylijn: om in het camerabeeld snel over te slaan wat buiten beeld ligt."""
    out = []
    for pts in chains:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        zs = [p[2] for p in pts]
        c = ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0, (min(zs) + max(zs)) / 2.0)
        r = math.sqrt((max(xs) - min(xs)) ** 2 + (max(ys) - min(ys)) ** 2 + (max(zs) - min(zs)) ** 2) / 2.0
        out.append((c, r))
    return out


def subdivide_chains(chains, max_len):
    out = []
    for pts in chains:
        res = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            n = max(1, int(math.sqrt(dx * dx + dy * dy + dz * dz) / max_len))
            for s in range(1, n + 1):
                t = s / n
                res.append((a[0] + dx * t, a[1] + dy * t, a[2] + dz * t))
        out.append(res)
    return out


def obstacle_groups(groups, layers, blocks):
    """Per groep True als hij een obstakel is (laag aangevinkt of in een aangevinkt blok)."""
    layers = set(layers)
    blocks = set(blocks)
    return [lay in layers or any(b in blocks for b in path) for lay, path in groups]


def geometry_index(geo):
    """Lagen en blokken met hoeveel lijnen / vlakken erin zitten -> ({laag: [n_lijn, n_vlak]}, {blok: [...]})."""
    per_group = [[0, 0] for _ in geo.groups]
    for g in geo.seg_g:
        per_group[g][0] += 1
    for g in geo.tri_g:
        per_group[g][1] += 1
    layers = {}
    blocks = {}
    for (lay, path), (ns, nt) in zip(geo.groups, per_group):
        if ns == 0 and nt == 0:
            continue
        c = layers.setdefault(lay, [0, 0])
        c[0] += ns
        c[1] += nt
        for b in set(path):
            c = blocks.setdefault(b, [0, 0])
            c[0] += ns
            c[1] += nt
    return layers, blocks


CONTOUR_ANGLE = 30.0       # graden; knik tussen vlakken vanaf deze hoek wordt een contourlijn
UNDER_DECK = 0.10          # m; zoveel onder het dek ligt een lijn eronder
CONTOUR_MANY = 15000       # zoveel contourlijnen bij speelvlak en obstakels: dan alleen de lange
CONTOUR_MIN_LEN = 0.5      # m; kortere contourranden (details van armaturen) alleen bij speelvlak en obstakels


def mesh_contours(tris, tri_g, keep, groups_without_lines):
    """Contourlijnen voor objecten die alleen uit vlakken bestaan (3D-solids, meshes uit SCAD):
    randen die maar bij één vlak horen en knikken van meer dan CONTOUR_ANGLE graden.
    -> lijst (lijnstuk, groep). Hoekpunten op 1 mm afgerond, zodat aangrenzende vlakken hun rand delen.
    Randen korter dan MIN_SEG_LEN tellen niet (details van armaturen e.d.)."""
    cos_lim = math.cos(math.radians(CONTOUR_ANGLE))
    sqrt = math.sqrt
    per_group = {}
    for t, g, k in zip(tris, tri_g, keep):
        if k and g in groups_without_lines:
            edges = per_group.get(g)
            if edges is None:
                edges = per_group[g] = {}
            p1, p2, p3 = t
            ux, uy, uz = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
            vx, vy, vz = p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ln = sqrt(nx * nx + ny * ny + nz * nz)
            if ln < 1e-12:
                continue
            n = (nx / ln, ny / ln, nz / ln)
            q1 = (round(p1[0], 3), round(p1[1], 3), round(p1[2], 3))
            q2 = (round(p2[0], 3), round(p2[1], 3), round(p2[2], 3))
            q3 = (round(p3[0], 3), round(p3[1], 3), round(p3[2], 3))
            for a, b in ((q1, q2), (q2, q3), (q3, q1)):
                e = (a, b) if a < b else (b, a)
                v = edges.get(e)
                if v is None:
                    edges[e] = n
                elif v.__class__ is tuple:
                    edges[e] = (v[0] * n[0] + v[1] * n[1] + v[2] * n[2]) <= cos_lim
    out = []
    lim2 = MIN_SEG_LEN * MIN_SEG_LEN
    for g, edges in per_group.items():
        for e, v in edges.items():
            if v is not False:
                (ax, ay, az), (bx, by, bz) = e
                if (ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2 >= lim2:
                    out.append((e, g))
    return out


PREVIEW_SEGS = 2500        # zoveel lijnen (de langste) per laag/blok voor het voorbeeld en Aanwijzen


def layer_previews(geo, keep_s, contours):
    """Per laag en per blok een vereenvoudigde set lijnen op de plattegrond (de langste), voor het voorbeeld."""
    per = {}
    groups = geo.groups
    gkeys = [[("L", lay)] + [("B", b) for b in set(path)] for lay, path in groups]

    def add(sg, g):
        (ax, ay, _az), (bx, by, _bz) = sg
        ln = abs(ax - bx) + abs(ay - by)
        if ln < 0.2:
            return
        rec = (ln, ax, ay, bx, by)
        for k in gkeys[g]:
            lst = per.get(k)
            if lst is None:
                per[k] = [rec]
            else:
                lst.append(rec)

    for sg, g, k in zip(geo.segs, geo.seg_g, keep_s):
        if k:
            add(sg, g)
    for sg, g in contours:
        add(sg, g)
    out = {}
    for k, lst in per.items():
        if len(lst) > PREVIEW_SEGS:
            lst.sort(reverse=True)
            lst = lst[:PREVIEW_SEGS]
        out[k] = [r[1:] for r in lst]
    return out


def _dedup_lines(st_plan, st_3d, segs, seen2, seen3):
    for p, q in segs:
        dx, dy, dz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
        if math.hypot(dx, dy) >= MIN_SEG_LEN:
            a = (round(p[0], 2), round(p[1], 2))
            b = (round(q[0], 2), round(q[1], 2))
            key = (a, b) if a <= b else (b, a)
            if key not in seen2:
                seen2.add(key)
                st_plan.append((p[0], p[1], q[0], q[1]))
        if math.sqrt(dx * dx + dy * dy + dz * dz) >= MIN_SEG_LEN:
            a3 = (round(p[0], 2), round(p[1], 2), round(p[2], 2))
            b3 = (round(q[0], 2), round(q[1], 2), round(q[2], 2))
            key3 = (a3, b3) if a3 <= b3 else (b3, a3)
            if key3 not in seen3:
                seen3.add(key3)
                st_3d.append((p, q))


def _heightmap(tris, x0, y0, nx, ny, zmax, mode="max", base=None, wide_only=True):
    """Horizontaal vlak per cel van HEIGHTMAP_RES (rijen y, kolommen x).
    mode "max": hoogste vlak (vloer van boven gezien); "min": laagste vlak; "above": laagste vlak dat meer dan
    5 cm boven base ligt (plafond boven een vloer). Smalle vlakken (leuningen) tellen niet als wide_only;
    vlakken boven zmax (rig) tellen niet."""
    res = HEIGHTMAP_RES
    hm = [[None] * nx for _ in range(ny)]
    for p1, p2, p3 in tris:
        if p1[2] > zmax or p2[2] > zmax or p3[2] > zmax:
            continue
        ux, uy, uz = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
        vx, vy, vz = p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]
        cx_ = uy * vz - uz * vy
        cy_ = uz * vx - ux * vz
        cz_ = ux * vy - uy * vx
        nl = math.sqrt(cx_ * cx_ + cy_ * cy_ + cz_ * cz_)
        if nl < 1e-12 or abs(cz_) / nl < 0.85:
            continue
        txs = (p1[0], p2[0], p3[0])
        tys = (p1[1], p2[1], p3[1])
        if wide_only and min(max(txs) - min(txs), max(tys) - min(tys)) < MIN_SURFACE_WIDTH:
            continue
        den = (p2[1] - p3[1]) * (p1[0] - p3[0]) + (p3[0] - p2[0]) * (p1[1] - p3[1])
        if abs(den) < 1e-12:
            continue
        i0 = max(0, int((min(txs) - x0) / res))
        i1 = min(nx - 1, int((max(txs) - x0) / res))
        j0 = max(0, int((min(tys) - y0) / res))
        j1 = min(ny - 1, int((max(tys) - y0) / res))
        a1, a2 = (p2[1] - p3[1]) / den, (p3[1] - p1[1]) / den        # l1, l2 en l3 langs een rij: a * cx + b
        wide = i1 - i0 > 6
        for j in range(j0, j1 + 1):
            cy = y0 + (j + 0.5) * res
            row = hm[j]
            k0, k1 = i0, i1
            if wide:                             # v0.036: alleen het stuk van de rij dat in de driehoek ligt (plus 1 cel speling)
                b1 = (p3[0] - p2[0]) * (cy - p3[1]) / den - a1 * p3[0]
                b2 = (p1[0] - p3[0]) * (cy - p3[1]) / den - a2 * p3[0]
                lo, hi = -1e30, 1e30
                for a, b in ((a1, b1), (a2, b2), (-a1 - a2, 1.0 - b1 - b2)):
                    if a > 1e-9:
                        lo = max(lo, -b / a)
                    elif a < -1e-9:
                        hi = min(hi, -b / a)
                    elif b < -1e-3:
                        hi = -1e30
                if hi < lo - res:
                    continue
                k0 = max(i0, int((lo - x0) / res) - 2)
                k1 = min(i1, int((hi - x0) / res) + 2)
            for i in range(k0, k1 + 1):
                cx = x0 + (i + 0.5) * res
                l1 = ((p2[1] - p3[1]) * (cx - p3[0]) + (p3[0] - p2[0]) * (cy - p3[1])) / den
                l2 = ((p3[1] - p1[1]) * (cx - p3[0]) + (p1[0] - p3[0]) * (cy - p3[1])) / den
                l3 = 1.0 - l1 - l2
                if l1 < -1e-6 or l2 < -1e-6 or l3 < -1e-6:
                    continue
                z = l1 * p1[2] + l2 * p2[2] + l3 * p3[2]
                cur = row[i]
                if mode == "max":
                    if cur is None or z > cur:
                        row[i] = z
                elif mode == "min":
                    if cur is None or z < cur:
                        row[i] = z
                else:
                    b = base[j][i]
                    if b is not None and z > b + 0.05 and (cur is None or z < cur):
                        row[i] = z
    return hm


def horizontal_tris(tris):
    """Alleen (bijna) horizontale vlakken: genoeg om later vloer en vrije hoogte te bepalen."""
    out = []
    sqrt = math.sqrt
    for t in tris:
        p1, p2, p3 = t
        ux, uy, uz = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
        vx, vy, vz = p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]
        cx_ = uy * vz - uz * vy
        cy_ = uz * vx - ux * vz
        cz_ = ux * vy - uy * vx
        nl = sqrt(cx_ * cx_ + cy_ * cy_ + cz_ * cz_)
        if nl > 1e-12 and abs(cz_) / nl >= 0.85:
            out.append(t)
    return out


def stage_prep(geo, contours=None, keep_s=None, keep_t=None, hz=None, gstat=None):
    """Alles van build_stage dat niet van de DXF-indeling afhangt (één keer per DXF, v0.030): werkgebied,
    welke lijnen/vlakken erin vallen, contourlijnen van objecten zonder lijnen (het zwaarste deel),
    aantallen per laag/blok en het voorbeeld per laag/blok. contours/keep_s/keep_t: al bekend (uit de cache)."""
    ext = main_extent(geo)
    if ext is None:
        raise ValueError("Geen geometrie gevonden in model space.")
    ex0, ey0, ex1, ey1 = ext

    def inside(p):
        return ex0 <= p[0] <= ex1 and ey0 <= p[1] <= ey1

    if keep_s is None:
        keep_s = [inside(sg[0]) and inside(sg[1]) for sg in geo.segs]
    if keep_t is None:
        keep_t = [inside(t[0]) and inside(t[1]) and inside(t[2]) for t in geo.tris]
    if contours is None:
        # objecten zonder lijnen krijgen contourlijnen (anders zijn ze nergens te zien)
        without = set(range(len(geo.groups))) - set(geo.seg_g)
        contours = mesh_contours(geo.tris, geo.tri_g, keep_t, without) if without else []
    if hz is None:
        hz = tri_flags(geo.tris)
    if gstat is None:
        gstat = group_tri_stats(geo, keep_t)
    counts = geometry_index(geo)
    return {"ext": ext, "keep_s": keep_s, "keep_t": keep_t, "contours": contours, "counts": counts,
            "dropped": list(keep_s).count(False) + list(keep_t).count(False), "hz": hz, "gstat": gstat,
            "preview": layer_previews(geo, keep_s, contours)}


FLOOR_MIN_AREA = 5.0       # m²; zoveel vlak moet er minstens liggen voordat een hoogte als laagste vloer telt


def lowest_floor(tris_h, zmin):
    """Laagste hoogte waar echt vloer ligt (minstens FLOOR_MIN_AREA). Een los voorwerp ver onder de vloer telt niet mee:
    anders zou de hoogste vloer te laag uitkomen en het podium wegvallen (v0.036). zmin: laagste punt van alles."""
    if zmin is None:
        return None
    area = {}
    for (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) in tris_h:
        k = int(math.floor(min(z1, z2, z3) * 4.0))
        area[k] = area.get(k, 0.0) + abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1)) / 2.0
    ks = [k for k, a in area.items() if a >= FLOOR_MIN_AREA]
    if not ks:
        return zmin
    k = min(ks)
    if zmin >= (k - 1) / 4.0:                    # niets ver eronder: gewoon het laagste punt
        return zmin
    return max(zmin, min(min(t[0][2], t[1][2], t[2][2]) for t in tris_h
                         if int(math.floor(min(t[0][2], t[1][2], t[2][2]) * 4.0)) == k))


def tri_flags(tris):
    """Per vlak 1 als het (bijna) horizontaal is (zelfde toets als horizontal_tris en _heightmap)."""
    out = bytearray(len(tris))
    sqrt = math.sqrt
    for k, (p1, p2, p3) in enumerate(tris):
        ux, uy, uz = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
        vx, vy, vz = p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]
        cx_ = uy * vz - uz * vy
        cy_ = uz * vx - ux * vz
        cz_ = ux * vy - uy * vx
        nl = sqrt(cx_ * cx_ + cy_ * cy_ + cz_ * cz_)
        if nl > 1e-12 and abs(cz_) / nl >= 0.85:
            out[k] = 1
    return out


def group_tri_stats(geo, keep_t):
    """Per groep [xmin, ymin, xmax, ymax, zmin] van de vlakken binnen het werkgebied (None = geen vlakken)."""
    st = [None] * len(geo.groups)
    for t, g, k in zip(geo.tris, geo.tri_g, keep_t):
        if not k:
            continue
        p1, p2, p3 = t
        a = st[g]
        x0 = min(p1[0], p2[0], p3[0])
        x1 = max(p1[0], p2[0], p3[0])
        y0 = min(p1[1], p2[1], p3[1])
        y1 = max(p1[1], p2[1], p3[1])
        z0 = min(p1[2], p2[2], p3[2])
        if a is None:
            st[g] = [x0, y0, x1, y1, z0]
        else:
            if x0 < a[0]:
                a[0] = x0
            if y0 < a[1]:
                a[1] = y0
            if x1 > a[2]:
                a[2] = x1
            if y1 > a[3]:
                a[3] = y1
            if z0 < a[4]:
                a[4] = z0
    return st


def build_stage(geo, obst_layers=(), obst_blocks=(), floor_layers=(), floor_blocks=(), floor_max=None, pre=None,
                hidden=()):
    """FlatGeometry -> StageModel. Geometrie op een obstakellaag of in een obstakelblok telt niet als
    speelvlak; de vlakken ervan blokkeren het zicht (st.obst_tris). floor_layers / floor_blocks: alleen
    die vlakken vormen het speelvlak (leeg = automatisch: alles, zonder grote zaalvloer).
    pre: uitkomst van stage_prep (hergebruik). hidden: [("L"/"B", naam)] die helemaal wegblijven (v0.030)."""
    st = StageModel()
    if pre is None:
        pre = stage_prep(geo)
    keep_s, keep_t, contours = pre["keep_s"], pre["keep_t"], pre["contours"]
    st.dropped = pre["dropped"]
    st.hidden = sorted(set((k, n) for k, n in hidden))
    if st.hidden:
        is_hid = obstacle_groups(geo.groups, [n for k, n in st.hidden if k == "L"],
                                 [n for k, n in st.hidden if k == "B"])
        if any(is_hid):
            keep_s = [k and not is_hid[g] for k, g in zip(keep_s, geo.seg_g)]
            keep_t = [k and not is_hid[g] for k, g in zip(keep_t, geo.tri_g)]
            contours = [c for c in contours if not is_hid[c[1]]]
    else:
        is_hid = None
    st.obst_layers = sorted(set(obst_layers))
    st.obst_blocks = sorted(set(obst_blocks))
    st.layer_counts, st.block_counts = pre["counts"]
    is_obst = obstacle_groups(geo.groups, st.obst_layers, st.obst_blocks)
    st.floor_layers = sorted(set(floor_layers))
    st.floor_blocks = sorted(set(floor_blocks))
    chosen_floor = bool(st.floor_layers or st.floor_blocks)
    is_floor = obstacle_groups(geo.groups, st.floor_layers, st.floor_blocks) if chosen_floor else None
    st.contour_count = len(contours)
    # heel veel contourlijnen (steigerwerk als 3D-solids): de korte weglaten, ook bij het speelvlak en obstakels (v0.036)
    many = sum(1 for _sg, g in contours if is_obst[g] or (is_floor is not None and is_floor[g])) > CONTOUR_MANY
    lim2 = CONTOUR_MIN_LEN * CONTOUR_MIN_LEN

    def long_enough(sg):
        (ax, ay, az), (bx, by, bz) = sg
        return (ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2 >= lim2

    # hoofdlijnen (speelvlak) en context (zaal, rig, decor): context wordt lichter getekend
    segs = []
    ctx_segs = []
    floor_con = []                     # contourlijnen van het speelvlak zelf
    for sg, g, k in zip(geo.segs, geo.seg_g, keep_s):
        if k and not is_obst[g]:
            (segs if is_floor is None or is_floor[g] else ctx_segs).append(sg)
    for sg, g in contours:
        if is_obst[g]:
            continue
        if is_floor is not None and is_floor[g] and (not many or long_enough(sg)):
            floor_con.append(sg)
        elif long_enough(sg):
            (segs if is_floor is None else ctx_segs).append(sg)
    hz = pre["hz"]
    tris = [t for t, g, k in zip(geo.tris, geo.tri_g, keep_t) if k and not is_obst[g]]
    floor_tris = tris if is_floor is None else [t for t, g, k in zip(geo.tris, geo.tri_g, keep_t)
                                                if k and not is_obst[g] and is_floor[g]]
    # horizontale vlakken vooraf (v0.030): de hoogtekaart slaat schuine vlakken toch over
    tris_h = [t for t, g, k, h in zip(geo.tris, geo.tri_g, keep_t, hz) if k and h and not is_obst[g]]
    floor_h = tris_h if is_floor is None else [t for t, g, k, h in zip(geo.tris, geo.tri_g, keep_t, hz)
                                               if k and h and not is_obst[g] and is_floor[g]]
    obst_segs = [sg for sg, g, k in zip(geo.segs, geo.seg_g, keep_s) if k and is_obst[g]]
    obst_segs += [sg for sg, g in contours if is_obst[g] and (not many or long_enough(sg))]
    st.obst_tris = [t for t, g, k in zip(geo.tris, geo.tri_g, keep_t) if k and is_obst[g]]
    # --- lijnen voor plattegrond (2D) en camerabeeld (3D), ontdubbeld ---
    seen2 = set()
    seen3 = set()
    _dedup_lines(st.plan_segs, st.segs3d, segs, seen2, seen3)
    obst_plan = []
    obst_3d = []
    _dedup_lines(obst_plan, obst_3d, obst_segs, seen2, seen3)
    ctx_plan = []
    ctx_3d = []
    _dedup_lines(ctx_plan, ctx_3d, ctx_segs, seen2, seen3)
    xs = []
    ys = []
    zmin_t = None
    for g, a in enumerate(pre["gstat"]):            # omhullende van de vlakken per groep (vooraf berekend)
        if a is None or (is_hid is not None and is_hid[g]):
            continue
        xs.append(a[0]); xs.append(a[2]); ys.append(a[1]); ys.append(a[3])
        if not is_obst[g] and (zmin_t is None or a[4] < zmin_t):
            zmin_t = a[4]
    for pl in (st.plan_segs, obst_plan, ctx_plan):
        for x1, y1, x2, y2 in pl:
            xs.append(x1); xs.append(x2); ys.append(y1); ys.append(y2)
    if not xs:
        raise ValueError("Geen geometrie gevonden in model space.")
    st.bbox = (min(xs), min(ys), max(xs), max(ys))
    # --- hoogtekaart ---
    x0, y0, x1, y1 = st.bbox
    st.hm_x0, st.hm_y0 = x0, y0
    st.hm_nx = max(1, int(math.ceil((x1 - x0) / HEIGHTMAP_RES)) + 1)
    st.hm_ny = max(1, int(math.ceil((y1 - y0) / HEIGHTMAP_RES)) + 1)
    res = HEIGHTMAP_RES
    zs_all = []
    zlow = lowest_floor(tris_h, zmin_t)
    zfloor_max = (zlow + MAX_FLOOR_HEIGHT) if (tris and zlow is not None) else 0.0
    st.floor_max = floor_max
    st.auto_floor_max = zfloor_max
    # vloerkaart van álle geometrie (voor getekende heatmap-gebieden) en van het gekozen speelvlak;
    # de instelbare 'hoogste vloer' geldt alleen voor de gekozen heatmap-lagen
    hm_all = _heightmap(tris_h, x0, y0, st.hm_nx, st.hm_ny, zfloor_max)
    if chosen_floor:
        cap = floor_max if floor_max is not None else zfloor_max
        hm = _heightmap(floor_h, x0, y0, st.hm_nx, st.hm_ny, cap)
    else:
        hm = [list(row) for row in hm_all]
        area = sum(1 for row in hm for z in row if z is not None) * res * res
        if area > HALL_AREA:
            # complete zaal in de DXF: niet gokken, de gebruiker kiest wat de heatmap is
            st.needs_choice = True
            hm = [[None] * st.hm_nx for _ in range(st.hm_ny)]
    st.hm_all = hm_all
    st.hm = hm
    # contourlijnen van het speelvlak: wat onder het dek zit (balken, steigerwerk) niet tekenen: dat zou de
    # heatmap en de punten in het camerabeeld onleesbaar maken (v0.036)
    top = []
    for sg in floor_con:
        (ax, ay, az), (bx, by, bz) = sg
        z = st.height_at((ax + bx) / 2.0, (ay + by) / 2.0)
        if z is None or (az + bz) / 2.0 > z - UNDER_DECK:
            top.append(sg)
    _dedup_lines(st.plan_segs, st.segs3d, top, seen2, seen3)
    # voor 'onderste vloer' van gebieden: horizontale vlakken bewaren, kaart pas maken als het nodig is
    st.hz_tris = tris_h + [t for t, g, k, h in zip(geo.tris, geo.tri_g, keep_t, hz) if k and h and is_obst[g]]
    # heatmap-geometrie (podium, tribune) blokkeert ook het zicht
    st.heat_tris = [] if st.needs_choice else list(floor_tris)
    st.plan_chains = chain_segments([((x1, y1, 0.0), (x2, y2, 0.0)) for x1, y1, x2, y2 in st.plan_segs], 2)
    st.view_chains = subdivide_chains(chain_segments(st.segs3d, 3), 0.4)
    st.view_spheres = chain_spheres(st.view_chains)
    st.obst_plan_chains = chain_segments([((x1, y1, 0.0), (x2, y2, 0.0)) for x1, y1, x2, y2 in obst_plan], 2)
    st.obst_view_chains = subdivide_chains(chain_segments(obst_3d, 3), 0.4)
    st.obst_view_spheres = chain_spheres(st.obst_view_chains)
    st.ctx_plan_chains = chain_segments([((x1, y1, 0.0), (x2, y2, 0.0)) for x1, y1, x2, y2 in ctx_plan], 2)
    st.ctx_view_chains = subdivide_chains(chain_segments(ctx_3d, 3), 0.4)
    st.ctx_view_spheres = chain_spheres(st.ctx_view_chains)
    for row in (hm_all if st.needs_choice else hm):
        for z in row:
            if z is not None:
                zs_all.append(z)
    if zs_all:
        st.zmin = min(zs_all)
        st.zmax = max(zs_all)
        buckets = {}
        for z in zs_all:
            b = round(z, 1)
            buckets[b] = buckets.get(b, 0) + 1
        st.surface_z = max(buckets.items(), key=lambda kv: kv[1])[0]
    st.preview = pre["preview"]
    st.grid = StageGrid(st)
    if st.grid.cells:
        g = st.grid.res / 2.0
        st.area_bbox = (min(c[2] for c in st.grid.cells) - g, min(c[3] for c in st.grid.cells) - g,
                        max(c[2] for c in st.grid.cells) + g, max(c[3] for c in st.grid.cells) + g)
    else:
        st.area_bbox = st.bbox
    return st


# ===========================================================================
#  LENSMODEL MARSHALL CV574 – Follow-Me lensprofielen (OpenCV-kalibratie)
# ===========================================================================

CAMERA_MODEL = "Marshall CV574"

# Vaste waarden uit de Follow-Me lensprofielen "CV574 - <lens>.xml" (OpenCV, 3840 x 2160).
# naam, mm, fisheye, fx, fy, cx, cy, vervorming, kalibratie-breedte, -hoogte, fout (px), datum
LENS_PROFILES = [
    ("2.3 mm", 2.3, 1, 1614.2442651359625, 1618.277459595769, 1910.6382563084817, 1115.8817620910772, (-0.03626070737197175, -0.014477066880879633, 0.005289558119508792, -0.0018100982597042087), 3840, 2160, 0.53123405452155, 'Thu Mar 13 15:42:34 2025'),
    ("2.5 mm", 2.5, 0, 2264.531633763083, 2264.531633763083, 1907.9966014775214, 1159.8803612627803, (-0.4154192335826666, 0.1663708538675491, 0.0, 0.0, -0.031123903691663804), 3840, 2160, 1.2382866353908009, 'Mon Feb 16 17:09:35 2026'),
    ("2.8 mm", 2.8, 0, 2180.0280497789536, 2180.0280497789536, 1929.7505403080756, 1057.8775091800599, (-0.3730692513226374, 0.13803965642185917, 0.0, 0.0, -0.023709124093058052), 3840, 2160, 1.4689845151507883, 'Thu Mar 13 15:22:49 2025'),
    ("3.6 mm", 3.6, 0, 2741.934961389455, 2741.934961389455, 1915.3399406027095, 1135.6538154803216, (-0.40506254339650094, 0.17718156473494537, 0.0, 0.0, -0.0437500316041681), 3840, 2160, 0.5839833603393604, 'Thu Mar 13 15:21:32 2025'),
    ("4 mm", 4, 0, 2857.259372109449, 2866.556955499568, 1924.3212627895762, 1073.9284633403672, (-0.3824646214553874, 0.22628226823569192, 0.0, 0.0, -0.09387991855699723), 3840, 2160, 0.7428613115016741, 'Thu Mar 13 15:52:28 2025'),
    ("6 mm", 6, 0, 4225.52289139585, 4225.52289139585, 1888.648934550781, 1127.7896932034125, (-0.4269649931564802, 0.320654162677044, 0.0, 0.0, -0.21497081139725588), 3840, 2160, 1.0768588377474975, 'Thu Mar 13 15:17:53 2025'),
    ("8 mm", 8, 0, 5917.867376937755, 5917.867376937755, 1963.365426320022, 1074.9020899223865, (-0.7443691037015117, 0.8657745545784326, 0.0, 0.0, -2.677359797667382), 3840, 2160, 0.6552061175626307, 'Thu Mar 13 15:15:36 2025'),
    ("12 mm", 12, 0, 8694.880664506532, 8694.880664506532, 1938.2964242873813, 1070.0131903669278, (-0.47435437205576203, 1.3106090438638782, 0.0, 0.0, -21.51640240930209), 3840, 2160, 0.5059578682072648, 'Thu Mar 13 15:14:14 2025'),
    ("16 mm", 16, 0, 11189.160830116325, 11189.160830116325, 2392.319173273247, 774.0355941329135, (0.11833467983359923, -1.2167608133681023, -0.009696885171603144, 0.019702605753640315, 9.788442258293044), 3840, 2160, 0.454445450619617, 'Thu Mar 13 15:07:25 2025'),
]

# Follow-Me ontvangt 1080i van de CV574. Horizontaal telt 1920 px; interlaced halveert
# alleen de verticale detaillering bij beweging (540 lijnen per halfbeeld).
DEFAULT_RES = "1920 x 1080i"
RESOLUTIONS = {
    "1920 x 1080i": (1920, 1080),
    "1920 x 1080p": (1920, 1080),
    "3840 x 2160": (3840, 2160),
}

# Kwaliteitsklassen heatmap (pixels per meter op doelhoogte). IJking (v0.033): geijkt op echte shows met het oordeel van
# de operator. Goed = volgen gaat zonder moeite, Matig = het lukt maar je moet goed opletten, Slecht = regelmatig ernaast.
# Het nummer is alleen voor onszelf (zelftestrapport), nooit in het programma of de PDF. Grenzen aanpassen = nummer
# ophogen, hier EN in elke testcases/<show>/verwacht.json ("ijking"); anders wordt de zelftest rood.
IJKING = 3
DEFAULT_THRESHOLDS = (40.0, 27.0)       # Goed vanaf, Slecht onder (px/m); ertussen = Matig
IJKING_SHOWS = 5                        # aantal shows waar de ijking op rust
IJKING_CHECKED = "v0.036"               # laatst nagelopen in deze versie
IJKING_MAX_AGE = 10                     # na zoveel versies: melding in de zelftest dat nalopen nodig is
QUALITY_STYLE = [(tx("q_good"), "#4FA84F"), (tx("q_fair"), "#F2B632"), (tx("q_poor"), "#E0533D")]
QUALITY_CLASSES = []
COLOR_NOT_VISIBLE = "#D5DBE3"
COLOR_BLOCKED = "#6E7887"           # in beeld, maar zicht geblokkeerd door een obstakel
PERSON_HEIGHT = 1.80


# Inkijkhoek (v0.032): hoek waaronder de camera op een plek kijkt; 0° = plat over de vloer, 90° = recht van boven.
# Vaste grenzen (geen instelling): ondergrens, naam, kleur. IJking 2 (v0.034): 15-60° is goed op meerdere shows. Daaronder en
# daarboven is er nog te weinig bewijs voor rood: alleen een waarschuwing (oranje).
ANGLE_GOOD = "#4FA84F"
ANGLE_CLASSES = ((65.0, tx("an_steep"), "#F2B632"), (14.0, tx("an_good"), ANGLE_GOOD), (-90.0, tx("an_flat"), "#F2B632"))
ANGLE_FLAT, ANGLE_STEEP = 14.0, 65.0
ANGLE_WARN_PCT = 25.0                    # vanaf dit deel van de tracking area krijgt de camera een teken in de lijst
ANGLE_MARK = {"flat": "▼", "steep": "▲"}


def view_angle(cam, x, y, z):
    """Inkijkhoek in graden van camera cam op punt (x, y, z)."""
    return math.degrees(math.atan2(cam.z - z, math.hypot(x - cam.x, y - cam.y)))


def angle_class(deg):
    """(naam, kleur) bij een inkijkhoek, gerekend met de waarde zoals hij getoond wordt (1 decimaal)."""
    deg = round(deg, 1)
    for lo, name, col in ANGLE_CLASSES:
        if deg >= lo:
            return name, col
    return ANGLE_CLASSES[-1][1:]


def angle_flag(st):
    """Waarschuwing voor de cameralijst: "flat", "steep" of None. Slecht in het focuspunt, of slecht op meer dan
    ANGLE_WARN_PCT van de tracking area."""
    aim = st.get("angle_aim")
    if aim is not None:
        name = angle_class(aim)[0]
        if name == tx("an_flat"):
            return "flat"
        if name == tx("an_steep"):
            return "steep"
    flat, steep = st.get("angle_flat") or 0.0, st.get("angle_steep") or 0.0
    if max(flat, steep) <= ANGLE_WARN_PCT:
        return None
    return "flat" if flat >= steep else "steep"


def angle_parts(st):
    """Gewone zinnen over het deel dat plat of steil is, bv. 'Plat op een klein deel (12 %)'."""
    out = []
    for key, name in (("angle_flat", tx("an_flat")), ("angle_steep", tx("an_steep"))):
        pct = st.get(key) or 0.0
        if pct >= 1.0:                              # een paar losse plekken aan de rand zijn geen melding waard
            size = "an_part_small" if pct <= 25.0 else "an_part_big" if pct <= 75.0 else "an_part_all"
            shown = "%d %%" % min(99 if pct < 100.0 else 100, int(round(pct)))
            out.append(tx(size, name, shown))
    return out


class Lens:
    """Exact hetzelfde cameramodel als OpenCV / Follow-Me.
    Pinhole: k1, k2, p1, p2, k3.  Fisheye: k1..k4 (equidistant).
    Cameracoordinaten: x rechts, y omhoog, z vooruit. De omzetting naar OpenCV (y omlaag)
    gebeurt op precies één plek: in _build_kernel."""

    def __init__(self, name, f_mm, fisheye, fx, fy, cx, cy, dist, cw, ch, err, date):
        self.name = name
        self.f = float(f_mm)
        self.fisheye = bool(fisheye)
        self.fx, self.fy, self.cx, self.cy = fx, fy, cx, cy
        self.D = tuple(dist)
        self.W, self.H = cw, ch
        self.calib_error = err
        self.calib_date = date
        if self.fisheye:
            self._limit = self._fisheye_limit()          # max theta (rad)
            self._dmax = self._fisheye_d(self._limit)    # max vervormde straal
        else:
            self._limit = self._pinhole_limit()          # max r^2 (genormaliseerd)
            self._dmax = self._pinhole_rd(math.sqrt(self._limit))
        self.kernel = self._build_kernel()
        self.hfov = self._edge_angle(0.0, self.cy) + self._edge_angle(self.W, self.cy)
        self.vfov = self._edge_angle(self.cx, 0.0) + self._edge_angle(self.cx, self.H)

    # --- radiale functies (voor modelgrens en inverse) ---
    def _pinhole_rd(self, r):
        k1, k2, _p1, _p2, k3 = self.D
        r2 = r * r
        return r * (1.0 + k1 * r2 + k2 * r2 * r2 + k3 * r2 * r2 * r2)

    def _pinhole_limit(self):
        """Grootste r^2 waarbij de vervorming nog monotoon stijgt (daarbuiten is het model ongeldig)."""
        prev = 0.0
        step = 0.0025
        r = step
        while r < 6.0:
            v = self._pinhole_rd(r)
            if v <= prev:
                r -= step
                break
            prev = v
            r += step
        return (r * 0.995) ** 2

    def _fisheye_d(self, th):
        k1, k2, k3, k4 = self.D
        t2 = th * th
        return th * (1.0 + k1 * t2 + k2 * t2 * t2 + k3 * t2 * t2 * t2 + k4 * t2 * t2 * t2 * t2)

    def _fisheye_limit(self):
        prev = 0.0
        step = 0.002
        th = step
        lim = math.pi / 2.0 * 0.999
        while th < lim:
            v = self._fisheye_d(th)
            if v <= prev:
                th -= step
                break
            prev = v
            th += step
        return min(th, lim) * 0.998

    # --- de enige kopie van de voorwaartse projectie ---
    def _build_kernel(self):
        """kernel(x, y, z) in cameracoordinaten -> (u, v, vergroting) of None buiten het model.
        u, v in kalibratiepixels (mag buiten de sensor liggen); vergroting = kleinste van radiale en
        tangentiele vergroting in pixels per radiaal (conservatief)."""
        fx, fy, cx, cy = self.fx, self.fy, self.cx, self.cy
        limit = self._limit
        sqrt, atan2, sin = math.sqrt, math.atan2, math.sin
        if self.fisheye:
            k1, k2, k3, k4 = self.D

            def kernel(x, y, z):
                rho = sqrt(x * x + y * y)
                th = atan2(rho, z)
                if th >= limit:
                    return None
                if rho < 1e-12:
                    return cx, cy, fx
                t2 = th * th
                thd = th * (1.0 + k1 * t2 + k2 * t2 * t2 + k3 * t2 * t2 * t2 + k4 * t2 * t2 * t2 * t2)
                sc = thd / rho
                radial = fx * (1.0 + 3 * k1 * t2 + 5 * k2 * t2 * t2 + 7 * k3 * t2 * t2 * t2 + 9 * k4 * t2 * t2 * t2 * t2)
                tang = fx * thd / sin(th)
                return fx * x * sc + cx, -fy * y * sc + cy, (radial if radial < tang else tang)
            return kernel
        k1, k2, p1, p2, k3 = self.D

        def kernel(x, y, z):
            if z <= 1e-9:
                return None
            a = x / z
            b = -y / z
            r2 = a * a + b * b
            if r2 >= limit:
                return None
            rad = 1.0 + k1 * r2 + k2 * r2 * r2 + k3 * r2 * r2 * r2
            one = 1.0 + r2
            radial = fx * (1.0 + 3 * k1 * r2 + 5 * k2 * r2 * r2 + 7 * k3 * r2 * r2 * r2) * one
            tang = fx * rad * sqrt(one)
            return (fx * (a * rad + 2.0 * p1 * a * b + p2 * (r2 + 2.0 * a * a)) + cx,
                    fy * (b * rad + p1 * (r2 + 2.0 * b * b) + 2.0 * p2 * a * b) + cy,
                    (radial if radial < tang else tang))
        return kernel

    def unproject(self, u, v):
        """Pixel -> eenheidsrichting (x rechts, y omhoog, z vooruit), of None buiten het model."""
        xd = (u - self.cx) / self.fx
        yd = (v - self.cy) / self.fy
        rd = math.sqrt(xd * xd + yd * yd)
        if rd < 1e-12:
            return 0.0, 0.0, 1.0
        if rd > self._dmax:
            return None
        if self.fisheye:
            lo, hi = 0.0, self._limit
            for _ in range(60):
                mid = (lo + hi) / 2.0
                if self._fisheye_d(mid) < rd:
                    lo = mid
                else:
                    hi = mid
            th = (lo + hi) / 2.0
            s = math.sin(th)
            return s * xd / rd, -s * yd / rd, math.cos(th)
        lo, hi = 0.0, math.sqrt(self._limit)
        for _ in range(60):
            mid = (lo + hi) / 2.0
            if self._pinhole_rd(mid) < rd:
                lo = mid
            else:
                hi = mid
        r = (lo + hi) / 2.0
        a, b = xd * r / rd, yd * r / rd
        k1, k2, p1, p2, k3 = self.D
        if p1 or p2:                       # tangentiele correctie (alleen 16 mm)
            for _ in range(20):
                r2 = a * a + b * b
                rad = 1.0 + k1 * r2 + k2 * r2 * r2 + k3 * r2 * r2 * r2
                dx = 2.0 * p1 * a * b + p2 * (r2 + 2.0 * a * a)
                dy = p1 * (r2 + 2.0 * b * b) + 2.0 * p2 * a * b
                a = (xd - dx) / rad
                b = (yd - dy) / rad
        n = math.sqrt(a * a + b * b + 1.0)
        return a / n, -b / n, 1.0 / n

    def _edge_angle(self, u, v):
        d = self.unproject(u, v)
        if d is None:          # rand valt buiten het geldige model: begrens op de modelgrens
            if self.fisheye:
                return math.degrees(self._limit)
            return math.degrees(math.atan(math.sqrt(self._limit)))
        return math.degrees(math.acos(max(-1.0, min(1.0, d[2]))))


LENSES = [Lens(*row) for row in LENS_PROFILES]
LENS_BY_NAME = {l.name: l for l in LENSES}


def _flipped_profile(row):
    """Lensprofiel voor een ondersteboven gemonteerde camera (beeld 180° gedraaid, zoals Mirror + Flip in
    Follow-Me): het optische midden spiegelt in het beeld, de tangentiële vervorming (p1, p2) keert om."""
    name, mm, fish, fx, fy, cx, cy, dist, w, h, err, date = row
    if not fish:
        k1, k2, p1, p2, k3 = dist
        dist = (k1, k2, -p1, -p2, k3)
    return (name, mm, fish, fx, fy, w - cx, h - cy, dist, w, h, err, date)


LENS_FLIPPED = {row[0]: Lens(*_flipped_profile(row)) for row in LENS_PROFILES}
DEFAULT_LENS = "4 mm"


_Q_THRESH = []


def split_parts(split):
    """Eerlijke dekking (v0.035): (goed, matig, slecht, geblokkeerd, niet in beeld) in % -> [(naam, %, tekst, kleur)] zonder
    wat 0 is. Hele procenten die samen 100 zijn; een klein restje blijft zichtbaar als '<1 %'."""
    names = [q[0].lower() for q in QUALITY_STYLE] + [tx("sp_blocked"), tx("sp_out")]
    cols = [q[1] for q in QUALITY_STYLE] + [COLOR_BLOCKED, COLOR_NOT_VISIBLE]
    vals = [max(0.0, v) for v in split]
    whole = [int(v) for v in vals]
    rest = int(round(sum(vals))) - sum(whole)
    for k in sorted(range(len(vals)), key=lambda i: whole[i] - vals[i])[:max(0, rest)]:
        whole[k] += 1
    some = sum(1 for v in vals if v > 1e-9)
    out = []
    for name, v, w, col in zip(names, vals, whole, cols):
        if v > 1e-9:
            w = min(w, 99) if some > 1 else w
            out.append((name, v, "<1 %" if w == 0 else fmt(w, 0, "%"), col))
    return out


def split_text(split):
    """'62 % goed, 38 % matig'."""
    return ", ".join("%s %s" % (t, name) for name, _v, t, _c in split_parts(split))


def good_text(split):
    """Alleen het deel goed, voor de cameralijst en de tabellen."""
    return next((t for n, _v, t, _c in split_parts(split) if n == QUALITY_STYLE[0][0].lower()), "0 %")


MISS_MIN = 5.0               # %; mist een lens meer dan dit van de tracking area, dan staat dat voorop (v0.036)
SPLIT_NEAR = 5.0             # %-punt; lenzen die zo dicht bij de meeste bruikbare dekking zitten doen mee voor 'beste'


def miss_text(split, hall=False):
    """'mist 30 %' als deze camera meer dan MISS_MIN van de tracking area niet ziet (niet in beeld of geblokkeerd), anders
    leeg. hall = een hele zaal zonder tracking area: dan zegt het niets, want geen camera hoort alles te zien."""
    if hall or split[3] + split[4] <= MISS_MIN + 1e-9:
        return ""
    seen = 0
    for name, _v, t, _c in split_parts(split):
        if name not in (tx("sp_blocked"), tx("sp_out")):
            seen += int(t.split()[0]) if t[0] != "<" else 0
    return tx("miss", fmt(100 - seen, 0, "%"))


def cover_short(split, hall=False):
    """Eén ding, het belangrijkste: wat hij mist of hoeveel slecht is (het grootste), anders hoeveel goed is (v0.036)."""
    m = miss_text(split, hall)
    if m and split[3] + split[4] >= split[2]:
        return m
    if split[2] > MISS_MIN:
        name = QUALITY_STYLE[2][0].lower()
        return "%s %s" % (next(t for n, _v, t, _c in split_parts(split) if n == name), name)
    return "%s %s" % (good_text(split), QUALITY_STYLE[0][0].lower())


def valid_thresholds(v):
    """Eigen grenzen (Goed, Matig) uit een project -> tuple, of None als ze ontbreken of niet kunnen."""
    try:
        good, fair = (float(x) for x in v)
    except (TypeError, ValueError):
        return None
    return (good, fair) if 1000.0 >= good > fair > 0.0 else None


def set_quality_thresholds(thresholds=None):
    """Grenzen (Goed, Matig) zetten; None of ongeldig = de ijking."""
    global QUALITY_CLASSES, _Q_THRESH
    t = valid_thresholds(thresholds) or DEFAULT_THRESHOLDS
    QUALITY_CLASSES = [(th,) + st for th, st in zip(t + (0.0,), QUALITY_STYLE)]
    _Q_THRESH = [(th, col) for th, _name, col in QUALITY_CLASSES]
    return t


def quality_thresholds():
    return tuple(th for th, _n, _c in QUALITY_CLASSES[:-1])


def usable_min():
    """Vanaf hier telt een camera als bruikbaar bij multicam (overlap, gedeeld, gaten): de grens van Matig."""
    return quality_thresholds()[1]


def own_thresholds():
    """True als de grenzen nu afwijken van de ijking."""
    return quality_thresholds() != DEFAULT_THRESHOLDS


set_quality_thresholds()


def quality_color(pxm):
    """Kleur bij px/m (None = niet in beeld)."""
    if pxm is None:
        return COLOR_NOT_VISIBLE
    for th, col in _Q_THRESH:
        if pxm >= th:
            return col
    return _Q_THRESH[-1][1]


def quality_name(pxm):
    for th, name, _col in QUALITY_CLASSES:
        if pxm >= th:
            return name
    return QUALITY_CLASSES[-1][1]


# ===========================================================================
#  CAMERA
# ===========================================================================

CAMERA_COLORS = ["#1F7AE0", "#E0533D", "#13B38B", "#9C4DCC", "#F28C28", "#00A3B4",
                 "#D6336C", "#5C6BC0"]


class Camera:
    def __init__(self, name="Camera 1", lens=DEFAULT_LENS, x=0.0, y=0.0, z=6.0,
                 pan=0.0, tilt=-10.0, roll=0.0, color="#1F7AE0", mc=True, flip=False, areas=None):
        self.mc = mc            # hoort bij de multicam-groep
        self.areas = None if not areas else list(areas)   # tracking area (v0.029): None = alle gebieden
        self.flip = flip        # ondersteboven gemonteerd (Follow-Me: Mirror + Flip): lensmidden gespiegeld
        self.name = name
        self.lens = lens
        self.x = x
        self.y = y
        self.z = z
        self.pan = pan
        self.tilt = tilt
        self.roll = roll
        self.color = color

    def to_dict(self):
        out = {"name": self.name, "lens": self.lens, "x": self.x, "y": self.y, "z": self.z,
                "pan": self.pan, "tilt": self.tilt, "roll": self.roll, "color": self.color, "mc": self.mc,
                "flip": self.flip}
        if self.areas is not None:
            out["areas"] = list(self.areas)                 # alleen als de camera niet alle gebieden doet
        return out

    @staticmethod
    def from_dict(d):
        c = Camera()
        for key in ("name", "lens", "color"):
            if key in d:
                setattr(c, key, str(d[key]))
        for key in ("x", "y", "z", "pan", "tilt", "roll"):
            if key in d:
                setattr(c, key, float(d[key]))
        c.mc = bool(d.get("mc", True))
        c.flip = bool(d.get("flip", False))
        ar = d.get("areas")
        c.areas = [str(a) for a in ar] if isinstance(ar, list) and ar else None
        if c.lens not in LENS_BY_NAME:
            c.lens = DEFAULT_LENS
        return c

    def copy(self):
        return Camera.from_dict(self.to_dict())

    def lens_obj(self):
        table = LENS_FLIPPED if self.flip else LENS_BY_NAME
        return table.get(self.lens, table[DEFAULT_LENS])

    def basis(self):
        """Eenheidsvectoren rechts, omhoog, vooruit in wereldcoordinaten.
        Pan 0 = richting +Y (boven op de plattegrond), positief = met de klok mee.
        Tilt positief = omhoog."""
        p = math.radians(self.pan)
        t = math.radians(self.tilt)
        r = math.radians(self.roll)
        fwd = (math.sin(p) * math.cos(t), math.cos(p) * math.cos(t), math.sin(t))
        right0 = (math.cos(p), -math.sin(p), 0.0)
        up0 = (right0[1] * fwd[2] - right0[2] * fwd[1],
               right0[2] * fwd[0] - right0[0] * fwd[2],
               right0[0] * fwd[1] - right0[1] * fwd[0])
        cr, sr = math.cos(r), math.sin(r)
        right = tuple(right0[i] * cr + up0[i] * sr for i in range(3))
        up = tuple(up0[i] * cr - right0[i] * sr for i in range(3))
        return right, up, fwd

    def aim_at(self, tx, ty, tz):
        dx, dy, dz = tx - self.x, ty - self.y, tz - self.z
        self.pan = math.degrees(math.atan2(dx, dy)) % 360.0
        self.tilt = math.degrees(math.atan2(dz, math.hypot(dx, dy)))


def camera_key(cam, target_h, res):
    """Alles waar de berekening van één camera van afhangt (naam en kleur niet)."""
    return (cam.lens, round(cam.x, 4), round(cam.y, 4), round(cam.z, 4), round(cam.pan, 4),
            round(cam.tilt, 4), round(cam.roll, 4), round(target_h, 4), tuple(res), bool(cam.flip))


def target_plane_z(stage, target_h):
    """Standaard doelvlak: meest voorkomende vloerhoogte van het speelvlak + doelhoogte.
    Per camera wordt camera_plane_z gebruikt; de heatmap rekent per cel met de plaatselijke vloer."""
    return stage.surface_z + target_h


PLANE_STEP = 0.2       # m; stapgrootte langs de kijkrichting bij het zoeken van het doelvlak
PLANE_MAX_DIST = 150.0


def camera_plane_z(stage, cam, target_h):
    """Doelvlak van één camera: de vloer (heatmap) onder het beeldmidden + doelhoogte. De kijkrichting wordt
    gevolgd tot hij voor het eerst op doelhoogte boven de vloer komt (podium, tribune of zaalvloer).
    Kijkt de camera niet omlaag of raakt hij geen vloer, dan het standaard doelvlak."""
    default = stage.surface_z + target_h
    f = cam.basis()[2]
    if f[2] >= -1e-6:
        return default
    height_at = stage.height_at
    x, y, z = cam.x, cam.y, cam.z
    dx, dy, dz = f[0] * PLANE_STEP, f[1] * PLANE_STEP, f[2] * PLANE_STEP
    lowest = stage.zmin + target_h
    for _ in range(int(PLANE_MAX_DIST / PLANE_STEP)):
        pz = z
        x += dx
        y += dy
        z += dz
        fl = height_at(x, y)
        # alleen een vloer waar de straal van bovenaf doorheen komt (niet de tribune boven de camera)
        if fl is not None and z <= fl + target_h < pz:
            return fl + target_h
        if z < lowest - 0.5:
            break
    return default


class PosedCamera:
    """Eén geplaatste camera: pose + lens + Follow-Me-resolutie.
    Interface:
      project(x, y, z)      -> (u, v) kalibratiepixels, of None buiten het lensmodel (mag naast de sensor)
      sample(x, y, z)       -> (u, v, px/m) als het punt op de sensor valt, anders None
      sample_points(punten) -> lijst van sample-resultaten (snelle lus, geen methode-aanroep per punt)
      ray(u, v), footprint(vlak_z), axis_hit(vlak_z)
    px/m is altijd in Follow-Me-pixels (resolutie res)."""

    def __init__(self, cam, res):
        self.cam = cam
        self.lens = cam.lens_obj()
        self.right, self.up, self.fwd = cam.basis()
        self.res = tuple(res)
        self.scale = res[0] / float(self.lens.W)
        self.W = self.lens.W
        self.H = self.lens.H
        self.hfov = self.lens.hfov
        self.vfov = self.lens.vfov

    def _to_cam(self, x, y, z):
        dx, dy, dz = x - self.cam.x, y - self.cam.y, z - self.cam.z
        r, u, f = self.right, self.up, self.fwd
        return (dx * r[0] + dy * r[1] + dz * r[2],
                dx * u[0] + dy * u[1] + dz * u[2],
                dx * f[0] + dy * f[1] + dz * f[2])

    def project(self, x, y, z):
        k = self.lens.kernel(*self._to_cam(x, y, z))
        return None if k is None else (k[0], k[1])

    def sample(self, x, y, z):
        return self.sample_points([(x, y, z)])[0]

    def sample_points(self, points):
        (r0, r1, r2), (u0, u1, u2), (f0, f1, f2) = self.right, self.up, self.fwd
        cx, cy, cz = self.cam.x, self.cam.y, self.cam.z
        kernel = self.lens.kernel
        W, H = self.W, self.H
        scale = self.scale
        sqrt = math.sqrt
        out = []
        append = out.append
        for (x, y, z) in points:
            dx = x - cx
            dy = y - cy
            dz = z - cz
            a = dx * r0 + dy * r1 + dz * r2
            b = dx * u0 + dy * u1 + dz * u2
            c = dx * f0 + dy * f1 + dz * f2
            k = kernel(a, b, c)
            if k is None:
                append(None)
                continue
            u, v, mag = k
            if u < 0.0 or u > W or v < 0.0 or v > H:
                append(None)
                continue
            dist = sqrt(a * a + b * b + c * c)
            append((u, v, mag * scale / dist) if dist > 1e-6 else None)
        return out

    def ray(self, u, v):
        d = self.lens.unproject(u, v)
        if d is None:
            return None
        r, up, f = self.right, self.up, self.fwd
        return (d[0] * r[0] + d[1] * up[0] + d[2] * f[0],
                d[0] * r[1] + d[1] * up[1] + d[2] * f[1],
                d[0] * r[2] + d[1] * up[2] + d[2] * f[2])

    def footprint(self, plane_z, max_dist=80.0, steps=24):
        """Omtrek van het beeld op horizontaal vlak z=plane_z (lijst (x, y))."""
        W, H = self.W, self.H
        border = []
        for s in range(steps):
            border.append((W * s / steps, H))
        for s in range(steps):
            border.append((W, H - H * s / steps))
        for s in range(steps):
            border.append((W - W * s / steps, 0.0))
        for s in range(steps):
            border.append((0.0, H * s / steps))
        pts = []
        cx, cy, cz = self.cam.x, self.cam.y, self.cam.z
        for u, v in border:
            d = self.ray(u, v)
            if d is None:
                continue
            t = None
            if abs(d[2]) > 1e-9:
                t = (plane_z - cz) / d[2]
            if t is None or t <= 0:
                h = math.hypot(d[0], d[1])
                if h < 1e-9:
                    continue
                pts.append((cx + d[0] / h * max_dist, cy + d[1] / h * max_dist))
                continue
            hx, hy = d[0] * t, d[1] * t
            hl = math.hypot(hx, hy)
            if hl > max_dist:
                hx, hy = hx / hl * max_dist, hy / hl * max_dist
            pts.append((cx + hx, cy + hy))
        return pts

    def axis_hit(self, plane_z):
        d = self.fwd
        if d[2] >= -1e-9 or plane_z >= self.cam.z:
            return None
        t = (plane_z - self.cam.z) / d[2]
        return (self.cam.x + d[0] * t, self.cam.y + d[1] * t, plane_z, t)


# ===========================================================================
#  FOLLOW-ME: camerapositie uit Follow-Me omrekenen (los rekenstuk, zonder interface)
# ===========================================================================
# Follow-Me toont per camera "Calculated Camera Position": X/Y/Z Position (m, zelfde assen en nulpunt als de
# DXF), X/Y/Z Rotation (graden) en hFov/vFov. De rotaties zijn draaiingen om de vaste assen, eerst X, dan Y,
# dan Z (R = Rz * Ry * Rx), van een camera die in de basisstand langs +Y kijkt met +Z omhoog. hFov/vFov zijn de
# beeldhoeken zonder lensvervorming: 2 * atan(halve sensorbreedte / brandpuntsafstand).
# Gecontroleerd met de Disney-testcase (3 targets, camera 6 mm): binnen 1 graad.

def _rot_matrix(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    if axis == "x":
        return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))
    if axis == "y":
        return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def _mat_mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def fm_to_pose(rx, ry, rz):
    """Follow-Me X/Y/Z Rotation (graden) -> (pan, tilt, roll) van dit programma (graden)."""
    m = _mat_mul(_mat_mul(_rot_matrix("z", rz), _rot_matrix("y", ry)), _rot_matrix("x", rx))
    fwd = (m[0][1], m[1][1], m[2][1])                  # basisrichting +Y
    up = (m[0][2], m[1][2], m[2][2])                   # basis-omhoog +Z
    return _axes_to_pose(fwd, up)


def pose_to_fm(cam):
    """Pan/tilt/roll van een camera -> Follow-Me (X, Y, Z Rotation) in graden (omgekeerde van fm_to_pose)."""
    right, up, fwd = cam.basis()
    m = ((right[0], fwd[0], up[0]), (right[1], fwd[1], up[1]), (right[2], fwd[2], up[2]))
    ry = math.degrees(math.asin(max(-1.0, min(1.0, -m[2][0]))))
    rx = math.degrees(math.atan2(m[2][1], m[2][2]))
    rz = math.degrees(math.atan2(m[1][0], m[0][0]))
    return rx, ry, rz


def fm_fov(lens):
    """hFov/vFov zoals Follow-Me ze toont (zonder lensvervorming) voor een lens van dit programma."""
    return (math.degrees(2.0 * math.atan(lens.W / 2.0 / lens.fx)),
            math.degrees(2.0 * math.atan(lens.H / 2.0 / lens.fy)))


def lens_from_fm_fov(hfov):
    """Lens die hoort bij de hFov uit Follow-Me -> (lensnaam, afwijking in graden)."""
    best = min(LENSES, key=lambda l: abs(fm_fov(l)[0] - hfov))
    return best.name, abs(fm_fov(best)[0] - hfov)


def fm_import(x, y, z, rx, ry, rz, hfov, mirror=False, flip=False):
    """Waarden zoals Follow-Me ze toont -> camera-instellingen van dit programma.
    -> dict met x, y, z, pan, tilt, roll, lens, lens_dev (afwijking hFov in graden), flip, warn (tekst of '')."""
    pan, tilt, roll = fm_to_pose(rx, ry, rz)
    lens, dev = lens_from_fm_fov(hfov)
    warn = ""
    if dev > 0.5:
        warn = "hFov %s past niet goed bij een vaste lens (dichtstbij: %s, %s ernaast)." % (fmt(hfov, 2, "°"), lens,
                                                                                          fmt(dev, 2, "°"))
    if bool(mirror) != bool(flip):
        warn = (warn + "  " if warn else "") + ("Alleen Mirror of alleen Flip aan is een gespiegeld beeld; het programma "
                                                "rekent met ondersteboven = beide aan.")
    return {"x": x, "y": y, "z": z, "pan": pan % 360.0, "tilt": tilt, "roll": roll, "lens": lens, "lens_dev": dev,
            "flip": bool(mirror) and bool(flip), "warn": warn}


# Nulpunt (v0.034): waar het nulpunt van Follow-Me in de tekening ligt (X, Y, Z in m, draaiing in graden met de klok mee).
# Per project; bijna altijd 0. De app zet hem, fm_values en de vensters gebruiken hem.
FM_ORIGIN = [(0.0, 0.0, 0.0, 0.0)]


def valid_origin(v):
    """Nulpunt uit een project -> (x, y, z, draaiing); ontbreekt of onzin = alles 0."""
    try:
        o = tuple(float(q) for q in v)
    except (TypeError, ValueError):
        return 0.0, 0.0, 0.0, 0.0
    return o if len(o) == 4 and all(math.isfinite(q) and abs(q) <= 10000.0 for q in o) else (0.0, 0.0, 0.0, 0.0)


def fm_point_to_world(x, y, z, origin):
    """Punt in Follow-Me -> punt in de tekening."""
    c, s = math.cos(math.radians(origin[3])), math.sin(math.radians(origin[3]))
    return x * c + y * s + origin[0], -x * s + y * c + origin[1], z + origin[2]


def fm_pose_to_world(res, origin):
    """Uitkomst van fm_import / fmd_camera (assen van Follow-Me) -> zelfde dict in de tekening."""
    out = dict(res)
    out["x"], out["y"], out["z"] = fm_point_to_world(res["x"], res["y"], res["z"], origin)
    out["pan"] = (res["pan"] + origin[3]) % 360.0
    return out


def fm_camera(cam, origin=None):
    """Kopie van een camera uit de tekening in de assen van Follow-Me (omgekeerde van fm_pose_to_world)."""
    ox, oy, oz, rot = FM_ORIGIN[0] if origin is None else origin
    c = cam.copy()
    co, si = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    dx, dy = cam.x - ox, cam.y - oy
    c.x, c.y, c.z, c.pan = dx * co - dy * si, dx * si + dy * co, cam.z - oz, (cam.pan - rot) % 360.0
    return c


ORIGIN_MARGIN = 10.0                    # m buiten de tekening: daar ligt normaal geen kalibratiepunt


def origin_warning(points, bbox, origin):
    """Ligt het grootste deel van de kalibratiepunten buiten de tekening, dan klopt het nulpunt niet -> tekst of ''.
    Een verschil van een paar meter is hiermee NIET te zien (onderzocht 23-12-2026)."""
    if not points:
        return ""
    x0, y0, x1, y1 = bbox
    out = 0
    for p in points:
        x, y, _z = fm_point_to_world(p[0], p[1], p[2], origin)
        out += not (x0 - ORIGIN_MARGIN <= x <= x1 + ORIGIN_MARGIN and y0 - ORIGIN_MARGIN <= y <= y1 + ORIGIN_MARGIN)
    if out * 2 <= len(points):
        return ""
    return "Het nulpunt van Follow-Me past niet bij deze tekening: %d van %d kalibratiepunten vallen erbuiten." % (
        out, len(points))


# ===========================================================================
#  FOLLOW-ME-SHOWBESTAND (.fmdShow, DELTA): camera terugrekenen (los rekenstuk, zonder interface)  (v0.034)
# ===========================================================================
# Een .fmdShow is een CoreData-archief: 64 bytes kop en daarna een binaire plist (NSKeyedArchiver). De camerapositie staat
# er niet als getal in. Wel staat bij elk kalibratiepunt waar het in de zaal is (X, Y, Z) en waar het in het camerabeeld
# zit (0..1, y van onder, mét lensvervorming). Met de lens erbij is de camera daaruit exact terug te rekenen.
# Getoetst op 7 echte bestanden tegen 'Calculated Camera Position' (onderzoek 23-12-2026).
# LET OP: in deze bestanden staan leesbare inloggegevens. Alleen lens, kalibratiedatum en kalibratiepunten worden gelezen;
# niets anders mag in een uitkomst, melding of logboek terechtkomen. Foutmeldingen noemen daarom nooit inhoud.

FMD_POINT = (9, 13, 12, 16, 19)         # plek van u, v, X, Y, Z in een kalibratiepunt (SCCalibrationTarget)
FMD_ATTRS = 20                          # minstens zoveel eigenschappen (gezien: 32 in mei 2026, 34 sinds augustus 2026)
FMD_OK_PX, FMD_MAX_PX = 2.0, 10.0       # tot hier goed; daarboven een waarschuwing; boven het maximum geweigerd
FMD_MIN_POINTS = 4                      # minder punten in één vlak = niet te berekenen
SHOWFILES_MAX = 6                       # zoveel showbestanden tegelijk (past in het venster)


class ShowfileError(Exception):
    """Showbestand niet bruikbaar; de tekst is voor de gebruiker (nooit met inhoud uit het bestand)."""


def fmd_read(path):
    """Alleen wat nodig is uit een .fmdShow -> {"lens": "6 mm", "date": tekst, "points": [(x, y, z, u, v)]}."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        raise ShowfileError("Het bestand kan niet worden gelezen.") from None
    if data[:8] != b"CoreData" or len(data) < 128:
        raise ShowfileError("Dit is geen showbestand van Follow-Me DELTA (.fmdShow).")
    try:
        off, size = struct.unpack(">qq", data[32:48])
        objs = plistlib.loads(data[off:off + size], fmt=plistlib.FMT_BINARY)["$objects"]
        data = None

        def get(u):
            return objs[u.data] if isinstance(u, plistlib.UID) else u
        settings, targets = [], []
        for ob in objs:
            if isinstance(ob, dict) and "NSEntityName" in ob:
                name = get(ob["NSEntityName"])
                if name in ("SCSettings", "SCCalibrationTarget"):
                    vals = [get(u) for u in get(ob["NSAttributeValues"])["NS.objects"]]
                    (settings if name == "SCSettings" else targets).append(vals)
    except Exception:                       # elk soort beschadigd bestand; de oorzaak kan inhoud bevatten: niet doorgeven
        raise ShowfileError("Het showbestand is beschadigd of van een onbekende versie van Follow-Me.") from None
    text = ""
    for vals in settings:
        for v in vals:
            if isinstance(v, str) and v.startswith("Camera last calibrated on "):
                text = v
    m = re.match(r"Camera last calibrated on (\d{1,2} \w{3,9} \d{4}) at [\d:]+ .*Camera and lens: (\w[\w ]*?) - ([\d.]+) ?mm",
                 text)
    if m is None:
        raise ShowfileError("In dit showbestand is de camera niet gekalibreerd.")
    lens = "%s mm" % m.group(3)
    if m.group(2) != "CV574" or lens not in {l.name for l in LENSES}:
        raise ShowfileError("Deze camera of lens zit niet in het programma (alleen Marshall CV574).")
    points = []
    for vals in targets:
        if len(vals) < FMD_ATTRS or not isinstance(vals[FMD_POINT[0]], (int, float)):
            raise ShowfileError("Het showbestand is van een onbekende versie van Follow-Me.")
        u, v, x, y, z = (vals[k] for k in FMD_POINT)
        if all(isinstance(q, (int, float)) and not isinstance(q, bool) and math.isfinite(q) for q in (u, v, x, y, z)):
            if 0.0 < u < 1.0 and 0.0 < v < 1.0 and max(abs(x), abs(y), abs(z)) < 1000.0:
                points.append((float(x), float(y), float(z), float(u), float(v)))
    return {"lens": lens, "date": m.group(1), "points": points}


def solve_linear(a, b):
    """Stelsel a·x = b (Gauss met pivot) -> lijst, of None als het niet oplosbaar is."""
    n = len(b)
    m = [list(row) + [v] for row, v in zip(a, b)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-12:
            return None
        m[c], m[p] = m[p], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            if f:
                for k in range(c, n + 1):
                    m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for c in range(n - 1, -1, -1):
        x[c] = (m[c][n] - sum(m[c][k] * x[k] for k in range(c + 1, n))) / m[c][c]
    return x


def _axes_to_pose(fwd, up):
    """Kijkrichting + omhoog (eenheidsvectoren) -> (pan, tilt, roll) van dit programma (graden)."""
    pan = math.degrees(math.atan2(fwd[0], fwd[1])) % 360.0
    tilt = math.degrees(math.asin(max(-1.0, min(1.0, fwd[2]))))
    p = math.radians(pan)
    r0 = (math.cos(p), -math.sin(p), 0.0)
    u0 = (r0[1] * fwd[2] - r0[2] * fwd[1], r0[2] * fwd[0] - r0[0] * fwd[2], r0[0] * fwd[1] - r0[1] * fwd[0])
    roll = math.degrees(math.atan2(-sum(a * b for a, b in zip(up, r0)), sum(a * b for a, b in zip(up, u0))))
    return pan, tilt, roll


def _pose_from_plane(pts, z0):
    """Camera uit 4 punten op hoogte z0 [(x, y, a, b)], a/b = beeldrichting (rechts, omhoog per meter vooruit)
    -> (positie, rechts, omhoog, vooruit) of None."""
    rows, rhs = [], []
    for x, y, a, b in pts:
        rows.append([x, y, 1.0, 0.0, 0.0, 0.0, -a * x, -a * y])
        rhs.append(a)
        rows.append([0.0, 0.0, 0.0, x, y, 1.0, -b * x, -b * y])
        rhs.append(b)
    h = solve_linear(rows, rhs)
    if h is None:
        return None
    c1, c2, t = [h[0], h[3], h[6]], [h[1], h[4], h[7]], [h[2], h[5], 1.0]
    n1, n2 = math.sqrt(sum(v * v for v in c1)), math.sqrt(sum(v * v for v in c2))
    if min(n1, n2) < 1e-9 or max(n1, n2) > 1.5 * min(n1, n2):
        return None
    s = 2.0 / (n1 + n2)
    if (c1[2] * pts[0][0] + c2[2] * pts[0][1] + t[2]) * s < 0.0:
        s = -s                                              # de punten liggen vóór de camera
    e1 = [v / n1 * (1.0 if s > 0 else -1.0) for v in c1]
    e2 = [v / n2 * (1.0 if s > 0 else -1.0) for v in c2]
    d = sum(a * b for a, b in zip(e1, e2)) / 2.0
    e1, e2 = [a - d * b for a, b in zip(e1, e2)], [b - d * a for a, b in zip(e1, e2)]
    n1, n2 = math.sqrt(sum(v * v for v in e1)), math.sqrt(sum(v * v for v in e2))
    if min(n1, n2) < 1e-6:
        return None
    e1, e2 = [v / n1 for v in e1], [v / n2 for v in e2]
    e3 = [-(e1[1] * e2[2] - e1[2] * e2[1]), -(e1[2] * e2[0] - e1[0] * e2[2]), -(e1[0] * e2[1] - e1[1] * e2[0])]
    q = [-t[k] * s for k in range(3)]                       # rijen: rechts, omhoog, vooruit (linkshandig: det = -1)
    pos = (e1[0] * q[0] + e1[1] * q[1] + e1[2] * q[2], e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2],
           e3[0] * q[0] + e3[1] * q[1] + e3[2] * q[2] + z0)
    return pos, (e1[0], e2[0], e3[0]), (e1[1], e2[1], e3[1]), (e1[2], e2[2], e3[2])


def _solve_flip(points, lens, flip):
    """Beste camera voor één stand (rechtop of ondersteboven) -> (rms in px op 1920, [x, y, z, pan, tilt, roll],
    aantal passende punten, aantal punten vóór de camera, middelste afwijking in px) of None."""
    lob = Camera("t", lens, flip=flip).lens_obj()
    obs = []
    for x, y, z, u, v in points:
        d = lob.unproject(u * lob.W, (1.0 - v) * lob.H)
        if d is not None and d[2] > 1e-3:
            obs.append((x, y, z, d[0] / d[2], d[1] / d[2], u * lob.W, (1.0 - v) * lob.H))
    planes = {}
    for o in obs:
        planes.setdefault(round(o[2] * 10.0), []).append(o)
    planes = [p for p in planes.values() if len(p) >= FMD_MIN_POINTS]
    if not planes:
        return None
    rnd = random.Random(1)                                  # vast zaad: zelfde bestand = zelfde uitkomst
    best = (0, None)
    for k in range(400):
        pl = planes[k % len(planes)] if k % 3 else max(planes, key=len)
        smp = rnd.sample(pl, 4)
        pose = _pose_from_plane([(o[0], o[1], o[3], o[4]) for o in smp], sum(o[2] for o in smp) / 4.0)
        if pose is None:
            continue
        (cx, cy, cz), r, up, f = pose
        n = 0
        for x, y, z, a, b, _u, _v in obs:
            dx, dy, dz = x - cx, y - cy, z - cz
            w = dx * f[0] + dy * f[1] + dz * f[2]
            if w > 0.05 and abs((dx * r[0] + dy * r[1] + dz * r[2]) / w - a) < 0.02 and \
                    abs((dx * up[0] + dy * up[1] + dz * up[2]) / w - b) < 0.02:
                n += 1
        if n > best[0]:
            best = (n, pose)
            if n >= 0.98 * len(obs) and k > 20:
                break
    if best[1] is None:
        return None
    pos, _r, up, fwd = best[1]
    par = list(pos) + list(_axes_to_pose(fwd, up))

    def residuals(p, use):
        pc = PosedCamera(Camera("t", lens, p[0], p[1], p[2], p[3], p[4], p[5], flip=flip), (1920, 1080))
        out = []
        for o in use:
            q = pc.project(o[0], o[1], o[2])
            out.extend((1e3, 1e3) if q is None else ((q[0] - o[5]) / 2.0, (q[1] - o[6]) / 2.0))    # px op 1920
        return out
    use = obs
    for lim in (40.0, 15.0, 15.0):
        res = residuals(par, obs)
        use = [o for k, o in enumerate(obs) if math.hypot(res[2 * k], res[2 * k + 1]) < lim]
        if len(use) < FMD_MIN_POINTS:
            return None
        lam = 1e-4
        res = residuals(par, use)
        cost = sum(v * v for v in res)
        for _ in range(25):
            step = (1e-5, 1e-5, 1e-5, 1e-5, 1e-5, 1e-5)
            jac = []
            for k in range(6):
                q = list(par)
                q[k] += step[k]
                jac.append([(b - a) / step[k] for a, b in zip(res, residuals(q, use))])
            ata = [[sum(a * b for a, b in zip(jac[i], jac[j])) for j in range(6)] for i in range(6)]
            atb = [-sum(a * b for a, b in zip(jac[i], res)) for i in range(6)]
            for i in range(6):
                ata[i][i] *= 1.0 + lam
            d = solve_linear(ata, atb)
            if d is None:
                break
            new = [a + b for a, b in zip(par, d)]
            nres = residuals(new, use)
            ncost = sum(v * v for v in nres)
            if ncost < cost:
                done = cost - ncost < 1e-9 * (1.0 + cost)
                par, res, cost = new, nres, ncost
                lam = max(lam * 0.2, 1e-9)
                if done:
                    break
            else:
                lam *= 10.0
                if lam > 1e6:
                    break
    pc = PosedCamera(Camera("t", lens, *par, flip=flip), (1920, 1080))
    front = sum(1 for o in obs if pc._to_cam(o[0], o[1], o[2])[2] > 0.05)
    par[3] %= 360.0
    par[5] = (par[5] + 180.0) % 360.0 - 180.0
    dist = sorted(math.hypot(a, b) for a, b in zip(res[::2], res[1::2]))
    return math.sqrt(2.0 * cost / max(1, len(res))), par, len(use), front, dist[len(dist) // 2]


def fmd_camera(show, want=None):
    """Camera uit fmd_read() -> dict zoals fm_import (x, y, z, pan, tilt, roll, lens, flip) in Follow-Me-assen, plus
    error (px op 1920), used, count, flip_sure, warn. want = ondersteboven (True/False) opleggen; None = zelf bepalen. Gooit ShowfileError als het niet betrouwbaar te berekenen is."""
    pts = show["points"]
    found = []
    if len(pts) >= FMD_MIN_POINTS:
        for flip in ((True, False) if want is None else (bool(want),)):
            r = _solve_flip(pts, show["lens"], flip)
            if r is not None and r[2] >= max(FMD_MIN_POINTS, 0.6 * r[3]):
                found.append((r[4], flip, r))
    if not found:
        raise ShowfileError("De camera is niet te berekenen: te weinig kalibratiepunten die bij elkaar passen (%d in beeld)." % len(pts))
    found.sort(key=lambda t: t[0])
    # de middelste afwijking: een paar later aangeklikte punten passen nooit precies en mogen de keuze niet bepalen
    mid, flip, r = found[0]
    sure = len(found) == 1 or found[1][0] > 3.0 * mid + 0.05
    if not sure:                                            # bijna gelijk: in de praktijk hangen ze ondersteboven
        mid, flip, r = next(t for t in found if t[1])
    err = r[0]
    if err > FMD_MAX_PX:
        raise ShowfileError("De kalibratie past niet bij de lens (%s px afwijking); de camera is niet betrouwbaar te "
                            "berekenen." % fmt(err, 0))
    x, y, z, pan, tilt, roll = r[1]
    warn = []
    if err > FMD_OK_PX:
        warn.append("De punten kloppen maar matig (%s px afwijking). Controleer de waarden." % fmt(err, 1))
    if not sure:
        warn.append("Rechtop of ondersteboven is uit dit bestand niet zeker te halen. Ondersteboven staat aan: controleer dat.")
    return {"x": x, "y": y, "z": z, "pan": pan, "tilt": tilt, "roll": roll, "lens": show["lens"], "lens_dev": 0.0,
            "flip": flip, "flip_sure": sure, "error": err, "used": r[2], "count": len(pts), "warn": "  ".join(warn),
            "date": show["date"]}


# ===========================================================================
#  OBSTAKELS EN ZICHTLIJN
# ===========================================================================

class Obstacle:
    """Handmatig obstakel: rechthoekig blok. x, y = midden op de plattegrond, z = onderkant (absoluut,
    net als de camerahoogte), b x d x h in meters, draaiing in graden met de klok mee (zoals pan)."""

    FIELDS = ("x", "y", "z", "w", "d", "h", "rot")

    def __init__(self, name="Blok 1", x=0.0, y=0.0, z=0.0, w=3.0, d=0.5, h=2.0, rot=0.0):
        self.name = name
        self.x, self.y, self.z = x, y, z
        self.w, self.d, self.h = w, d, h
        self.rot = rot

    def to_dict(self):
        out = {"name": self.name}
        for k in self.FIELDS:
            out[k] = getattr(self, k)
        return out

    @staticmethod
    def from_dict(d):
        o = Obstacle()
        if "name" in d:
            o.name = str(d["name"])
        for k in Obstacle.FIELDS:
            if k in d:
                setattr(o, k, float(d[k]))
        o.w, o.d, o.h = max(0.01, o.w), max(0.01, o.d), max(0.01, o.h)
        return o

    def copy(self):
        return Obstacle.from_dict(self.to_dict())

    def key(self):
        return tuple(round(getattr(self, k), 4) for k in self.FIELDS)

    def corners(self):
        """Hoekpunten op de plattegrond (x, y), rondom."""
        r = math.radians(self.rot)
        ex = (math.cos(r), -math.sin(r))
        ey = (math.sin(r), math.cos(r))
        hw, hd = self.w / 2.0, self.d / 2.0
        return [(self.x + sx * hw * ex[0] + sy * hd * ey[0], self.y + sx * hw * ex[1] + sy * hd * ey[1])
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    def vertices(self):
        z0, z1 = self.z, self.z + self.h
        c = self.corners()
        return [(x, y, z0) for x, y in c] + [(x, y, z1) for x, y in c]

    def faces(self):
        """Zes vlakken als vierhoeken (lijst van 4 hoekpunten)."""
        v = self.vertices()
        return [[v[0], v[1], v[2], v[3]], [v[4], v[5], v[6], v[7]],
                [v[0], v[1], v[5], v[4]], [v[1], v[2], v[6], v[5]],
                [v[2], v[3], v[7], v[6]], [v[3], v[0], v[4], v[7]]]

    def triangles(self):
        out = []
        for a, b, c, d in self.faces():
            out.append((a, b, c))
            out.append((a, c, d))
        return out

    def edges(self):
        v = self.vertices()
        idx = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
        return [(v[a], v[b]) for a, b in idx]

    def contains(self, x, y):
        r = math.radians(self.rot)
        dx, dy = x - self.x, y - self.y
        lx = dx * math.cos(r) - dy * math.sin(r)
        ly = dx * math.sin(r) + dy * math.cos(r)
        return abs(lx) <= self.w / 2.0 and abs(ly) <= self.d / 2.0


class HeatZone(Obstacle):
    """Zelf getekend heatmap-gebied: x, y = midden, b x d, draaiing (met de klok mee).
    De vloer komt uit de DXF onder het gebied; z is de reservehoogte als daar geen vloer is.
    Vrije vorm (v0.025): poly = omtrek als punten (u, v) binnen [-0,5 .. 0,5] van b x d. Daardoor werken
    verslepen, draaien, de grepen en de velden precies zoals bij een rechthoek (de vorm schaalt mee)."""

    FIELDS = ("x", "y", "w", "d", "rot", "z")

    def __init__(self, name="Gebied 1", x=0.0, y=0.0, w=10.0, d=5.0, rot=0.0, z=0.0, level="top", pdf_name=True):
        Obstacle.__init__(self, name, x, y, z, w, d, 0.0, rot)
        self.level = level            # "top" = bovenste vloer, "bottom" = onderste vloer (onder een tribune)
        self.pdf_name = pdf_name      # naam tonen in de PDF
        self.poly = None              # None = rechthoek; anders [(u, v), ...] (zie boven)

    def to_dict(self):
        out = Obstacle.to_dict(self)
        out["level"] = self.level
        out["pdf_name"] = self.pdf_name
        if self.poly:
            out["pts"] = [[round(u, 5), round(v, 5)] for u, v in self.poly]
        return out

    def key(self):
        return Obstacle.key(self) + (self.level,) + (tuple((round(u, 5), round(v, 5)) for u, v in self.poly)
                                                     if self.poly else ())

    def corners(self):
        if not self.poly:
            return Obstacle.corners(self)
        r = math.radians(self.rot)
        ex = (math.cos(r), -math.sin(r))
        ey = (math.sin(r), math.cos(r))
        out = []
        for u, v in self.poly:
            lx, ly = u * self.w, v * self.d
            out.append((self.x + lx * ex[0] + ly * ey[0], self.y + lx * ex[1] + ly * ey[1]))
        return out

    def contains(self, x, y):
        if not self.poly:
            return Obstacle.contains(self, x, y)
        r = math.radians(self.rot)
        dx, dy = x - self.x, y - self.y
        u = (dx * math.cos(r) - dy * math.sin(r)) / self.w
        v = (dx * math.sin(r) + dy * math.cos(r)) / self.d
        return point_in_poly(u, v, self.poly)

    @staticmethod
    def from_dict(d):
        o = HeatZone()
        if "name" in d:
            o.name = str(d["name"])
        for k in HeatZone.FIELDS:
            if k in d:
                setattr(o, k, float(d[k]))
        o.w, o.d = max(0.25, o.w), max(0.25, o.d)
        o.level = "bottom" if d.get("level") == "bottom" else "top"
        o.pdf_name = bool(d.get("pdf_name", True))
        pts = d.get("pts")
        if isinstance(pts, list) and len(pts) >= 3:
            try:
                o.poly = [(float(u), float(v)) for u, v in pts]
            except (TypeError, ValueError):
                o.poly = None
        return o

    def copy(self):
        return HeatZone.from_dict(self.to_dict())


def point_in_poly(x, y, pts):
    """Ligt (x, y) binnen de veelhoek pts (even-oneven-regel)?"""
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def polygon_area(pts):
    """Oppervlakte van een veelhoek (m²)."""
    a = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        a += x0 * y1 - x1 * y0
    return abs(a) / 2.0


def simplify_poly(pts, tol):
    """Douglas-Peucker op een gesloten veelhoek: punten weg die minder dan tol van de lijn afwijken."""
    if len(pts) < 4:
        return list(pts)

    def dp(seg):
        if len(seg) < 3:
            return seg
        (ax, ay), (bx, by) = seg[0], seg[-1]
        L = math.hypot(bx - ax, by - ay) or 1e-12
        best, bi = -1.0, 0
        for i in range(1, len(seg) - 1):
            px, py = seg[i]
            dist = abs((bx - ax) * (ay - py) - (ax - px) * (by - ay)) / L
            if dist > best:
                best, bi = dist, i
        if best <= tol:
            return [seg[0], seg[-1]]
        return dp(seg[:bi + 1])[:-1] + dp(seg[bi:])

    far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
    a = dp(pts[:far + 1])
    b = dp(pts[far:] + [pts[0]])
    return a[:-1] + b[:-1]


OUTLINE_GAP = 0.6         # m; gaten tot zo groot in de lijnen worden gedicht bij 'Omtrek uit DXF'
OUTLINE_CELLS = 400       # raster voor de omtrek: hoogstens zoveel cellen langs de langste kant


def outline_from_segments(segs, gap=OUTLINE_GAP):
    """Buitenomtrek van het grootste stuk van een verzameling lijnen -> [(x, y), ...] rondom, of None."""
    out = outlines_from_segments(segs, gap, 1)
    return out[0] if out else None


OUTLINE_GAPS = (0.6, 1.2, 2.2)       # m; een podium van losse delen heeft soms een groter gat nodig


def fitting_outlines(groups):
    """Zoals merged_outlines, maar zoekt zelf het gat dat past (v0.036): het kleinste waarbij groter dichten de vorm niet veel
    groter meer maakt. Zo wordt een podium dat alleen uit lijnen van losse delen bestaat toch één vlak."""
    outs = []
    segs = [sg for g in groups for sg in g]
    for gap in OUTLINE_GAPS:
        got = outlines_from_segments(segs, gap)
        big = sum(polygon_area(o) for o in got[:1])
        outs.append((big, got))
    top = max(a for a, _o in outs)
    if top <= 0.0:
        return []
    return next(o for a, o in outs if a >= 0.85 * top)


def merged_outlines(groups, gap=OUTLINE_GAP):
    """Omtrek van een paar lagen/blokken samen (v0.035): groups = [lijnen per laag/blok]. Van elk eerst de eigen omtrek
    (losse snippers vallen weg), daarna samen: wat aansluit wordt één vorm, losse eilanden blijven apart. Grootste eerst."""
    own = [o for o in (outline_from_segments(g, gap) for g in groups) if o]
    if len(own) < 2:
        return own
    return outlines_from_segments([a + b for o in own for a, b in zip(o, o[1:] + o[:1])], gap)


def outlines_from_segments(segs, gap=OUTLINE_GAP, most=None):
    """Buitenomtrek van elk los stuk (grootste eerst, hooguit most) van een verzameling lijnen (x0, y0, x1, y1) op de
    plattegrond -> [[(x, y), ...], ...]. Werkwijze: lijnen op een raster zetten, gaten tot 'gap' dichten, van buitenaf vullen,
    terugkrimpen en de buitenrand volgen; daarna vereenvoudigen."""
    if not segs:
        return []
    xs = [v for sg in segs for v in (sg[0], sg[2])]
    ys = [v for sg in segs for v in (sg[1], sg[3])]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    size = max(x1 - x0, y1 - y0)
    if size < 0.5:
        return []
    r = max(0.05, size / OUTLINE_CELLS)
    k = max(1, int(math.ceil(gap / 2.0 / r)))
    pad = k + 2
    nx = int((x1 - x0) / r) + 1 + 2 * pad
    ny = int((y1 - y0) / r) + 1 + 2 * pad
    occ = bytearray(nx * ny)
    for ax, ay, bx, by in segs:
        n = int(math.hypot(bx - ax, by - ay) / (r * 0.5)) + 1
        for i in range(n + 1):
            t = i / float(n)
            ix = int((ax + (bx - ax) * t - x0) / r) + pad
            iy = int((ay + (by - ay) * t - y0) / r) + pad
            occ[iy * nx + ix] = 1
    # gaten dichten: groeien met k cellen (eerst langs x, dan langs y)
    grown = bytearray(nx * ny)
    for iy in range(ny):
        row = iy * nx
        last = -10 ** 9
        for ix in range(nx):
            if occ[row + ix]:
                last = ix
            if ix - last <= k:
                grown[row + ix] = 1
        last = 10 ** 9
        for ix in range(nx - 1, -1, -1):
            if occ[row + ix]:
                last = ix
            if last - ix <= k:
                grown[row + ix] = 1
    dil = bytearray(nx * ny)
    for ix in range(nx):
        last = -10 ** 9
        for iy in range(ny):
            if grown[iy * nx + ix]:
                last = iy
            if iy - last <= k:
                dil[iy * nx + ix] = 1
        last = 10 ** 9
        for iy in range(ny - 1, -1, -1):
            if grown[iy * nx + ix]:
                last = iy
            if last - iy <= k:
                dil[iy * nx + ix] = 1
    # van buitenaf vullen: alles wat niet bereikt wordt hoort bij de vorm
    outside = bytearray(nx * ny)
    stack = [0]
    outside[0] = 1
    while stack:
        c = stack.pop()
        cx, cy = c % nx, c // nx
        for nb in ((c - 1) if cx > 0 else -1, (c + 1) if cx < nx - 1 else -1,
                   (c - nx) if cy > 0 else -1, (c + nx) if cy < ny - 1 else -1):
            if nb >= 0 and not outside[nb] and not dil[nb]:
                outside[nb] = 1
                stack.append(nb)
    # terugkrimpen met k cellen: vorm = niet-buiten, zonder de rand die erbij gegroeid is
    near_out = bytearray(nx * ny)
    for iy in range(ny):
        row = iy * nx
        last = -10 ** 9
        for ix in range(nx):
            if outside[row + ix]:
                last = ix
            if ix - last <= k:
                near_out[row + ix] = 1
        last = 10 ** 9
        for ix in range(nx - 1, -1, -1):
            if outside[row + ix]:
                last = ix
            if last - ix <= k:
                near_out[row + ix] = 1
    shape = bytearray(nx * ny)
    for ix in range(nx):
        last = -10 ** 9
        for iy in range(ny):
            if near_out[iy * nx + ix]:
                last = iy
            shape[iy * nx + ix] = 0 if iy - last <= k else 1
        last = 10 ** 9
        for iy in range(ny - 1, -1, -1):
            if near_out[iy * nx + ix]:
                last = iy
            if last - iy <= k:
                shape[iy * nx + ix] = 0
    # aaneengesloten stukken, het grootste eerst
    label = [0] * (nx * ny)
    sizes, cur = [], 0
    for c0 in range(nx * ny):
        if not shape[c0] or label[c0]:
            continue
        cur += 1
        label[c0] = cur
        stack, n = [c0], 0
        while stack:
            c = stack.pop()
            n += 1
            cx, cy = c % nx, c // nx
            for nb in ((c - 1) if cx > 0 else -1, (c + 1) if cx < nx - 1 else -1,
                       (c - nx) if cy > 0 else -1, (c + nx) if cy < ny - 1 else -1):
                if nb >= 0 and shape[nb] and not label[nb]:
                    label[nb] = cur
                    stack.append(nb)
        sizes.append((-n, cur))
    out = []
    for _n, best in sorted(sizes)[:most]:
        world = _trace_outline(bytearray(1 if v == best else 0 for v in label), nx, ny)
        world = simplify_poly([(x0 + (ix - pad) * r, y0 + (iy - pad) * r) for ix, iy in world], r * 1.5)
        if len(world) >= 3 and polygon_area(world) > 0.5:
            out.append(world)
    return out


def _trace_outline(shape, nx, ny):
    """Buitenrand van één aaneengesloten stuk cellen -> hoekpunten (ix, iy) rondom."""
    # buitenrand volgen (randpunten van cellen, met de klok mee) vanaf de laagste-linkse cel
    start = shape.index(1)

    def filled(ix, iy):
        return 0 <= ix < nx and 0 <= iy < ny and shape[iy * nx + ix]

    sx, sy = start % nx, start // nx
    # randvolgen langs de hoekpunten van het cellenraster (vierkantjes)
    px, py, dx_, dy_ = sx, sy, 1, 0
    pts = []
    for _ in range(4 * nx * ny):
        pts.append((px, py))
        # cellen links-voor en rechts-voor ten opzichte van de looprichting
        if (dx_, dy_) == (1, 0):
            lf, rf = filled(px, py - 1), filled(px, py)
        elif (dx_, dy_) == (0, 1):
            lf, rf = filled(px, py), filled(px - 1, py)
        elif (dx_, dy_) == (-1, 0):
            lf, rf = filled(px - 1, py), filled(px - 1, py - 1)
        else:
            lf, rf = filled(px - 1, py - 1), filled(px, py - 1)
        if lf:
            dx_, dy_ = dy_, -dx_
        elif not rf:
            dx_, dy_ = -dy_, dx_
        px, py = px + dx_, py + dy_
        if (px, py) == (sx, sy):
            break
    return pts


def zone_from_polygon(name, pts, z=0.0):
    """Gebied met vrije vorm uit een omtrek op de plattegrond (wereldpunten)."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    w, d = max(max(xs) - min(xs), 0.25), max(max(ys) - min(ys), 0.25)
    zn = HeatZone(name, cx, cy, w, d, 0.0, z)
    zn.poly = [((x - cx) / w, (y - cy) / d) for x, y in pts]
    return zn


SHAPE_STEP = 0.1          # m; maten afronden bij slepen met grepen
ROT_STEP = 5.0            # graden per stap met de draaigreep (Shift = 1°)
ROT_HANDLE_PX = 26        # draaigreep zoveel pixels boven de bovenrand
HANDLE_PX = 8             # grootte greep (pixels)
HANDLE_SIDE_MIN_PX = 40   # zijgreep alleen als die zijde op het scherm minstens zo lang is
HANDLE_CORNER_MIN_PX = 20  # hoekgrepen alleen als de vorm op het scherm minstens zo groot is


def shape_axes(o):
    """Eenheidsvectoren (breedte-as, diepte-as) van een blok of gebied op de plattegrond."""
    r = math.radians(o.rot)
    return (math.cos(r), -math.sin(r)), (math.sin(r), math.cos(r))


def shape_handles(o):
    """Grepen van een blok/gebied: [(sx, sy, (x, y))] voor 4 hoeken en 4 zijmiddens (sx, sy in -1/0/1)."""
    ex, ey = shape_axes(o)
    out = []
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1), (0, -1), (1, 0), (0, 1), (-1, 0)):
        out.append((sx, sy, (o.x + sx * o.w / 2.0 * ex[0] + sy * o.d / 2.0 * ey[0],
                             o.y + sx * o.w / 2.0 * ex[1] + sy * o.d / 2.0 * ey[1])))
    return out


def resize_shape(o, sx, sy, wx, wy, min_size, step=SHAPE_STEP):
    """Greep (sx, sy) naar wereldpunt (wx, wy) slepen: de tegenoverliggende hoek/zijde blijft staan."""
    ex, ey = shape_axes(o)
    ax = o.x - sx * o.w / 2.0 * ex[0] - sy * o.d / 2.0 * ey[0]
    ay = o.y - sx * o.w / 2.0 * ex[1] - sy * o.d / 2.0 * ey[1]
    lx = (wx - ax) * ex[0] + (wy - ay) * ex[1]
    ly = (wx - ax) * ey[0] + (wy - ay) * ey[1]
    if sx:
        o.w = max(min_size, round(sx * lx / step) * step)
    if sy:
        o.d = max(min_size, round(sy * ly / step) * step)
    o.x = ax + sx * o.w / 2.0 * ex[0] + sy * o.d / 2.0 * ey[0]
    o.y = ay + sx * o.w / 2.0 * ex[1] + sy * o.d / 2.0 * ey[1]


def rotate_shape(o, wx, wy, fine=False):
    """Draaigreep naar wereldpunt (wx, wy): draaiing met de klok mee, in stappen van 5° (fine: 1°)."""
    if math.hypot(wx - o.x, wy - o.y) < 1e-6:
        return
    a = math.degrees(math.atan2(wx - o.x, wy - o.y))
    step = 1.0 if fine else ROT_STEP
    o.rot = (round(a / step) * step) % 360.0


def obstacle_triangles(stage, obstacles):
    """Vlakken van obstakels (DXF + handmatig): voor de grijze vulling in het camerabeeld."""
    tris = list(stage.obst_tris) if stage is not None else []
    for o in obstacles:
        tris.extend(o.triangles())
    return tris


OCC_MIN_SIZE = 0.10   # m; onderdelen kleiner dan dit (bouten, koppelstukken) kunnen geen persoon afschermen


def occluder_triangles(stage, obstacles):
    """Alle vlakken die het zicht blokkeren: obstakels + de geometrie van de heatmap-lagen (podium, tribune).
    Piepkleine vlakken (langste rand < OCC_MIN_SIZE) tellen niet mee."""
    tris = obstacle_triangles(stage, obstacles)
    if stage is not None:
        tris.extend(stage.heat_tris)
    lim = OCC_MIN_SIZE * OCC_MIN_SIZE
    out = []
    for t in tris:
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = t
        if ((x1 - x2) ** 2 + (y1 - y2) ** 2 + (z1 - z2) ** 2 >= lim or (x2 - x3) ** 2 + (y2 - y3) ** 2 + (z2 - z3) ** 2 >= lim
                or (x3 - x1) ** 2 + (y3 - y1) ** 2 + (z3 - z1) ** 2 >= lim):
            out.append(t)
    return out


def obstacle_signature(stage, obstacles):
    """Identiteit van alles wat het zicht kan blokkeren; None als er niets is."""
    if (stage is None or (not stage.obst_tris and not stage.heat_tris)) and not obstacles:
        return None
    return (id(stage), tuple(o.key() for o in obstacles))


OCC_FULL_CELLS = 40000   # vanaf zoveel cellen: zichtlijn per 2x2 (of 3x3) cellen
OCC_BINS = [120, 45]  # hoek-vakjes (azimut, elevatie) voor de zichtlijn
OCC_SLICE = 0.008          # s; zichtlijnberekening geeft na zoveel rekenwerk de interface weer even de beurt
OCC_NEAR = 0.15     # m; vlakken zo dicht bij de camera (beugel, truss waar hij aan hangt) blokkeren niet
OCC_EPS = 1e-3      # fractie van de zichtlijn bij het doelpunt die niet telt (punt op een vlak)


def _angle_span(a0, a1, a2):
    """Kleinste hoekinterval (rad) dat drie richtingen bevat -> lijst van (lo, hi) binnen [-pi, pi]."""
    angs = sorted((a0, a1, a2))
    gaps = [angs[1] - angs[0], angs[2] - angs[1], angs[0] + 2 * math.pi - angs[2]]
    k = gaps.index(max(gaps))
    if k == 2:
        return [(angs[0], angs[2])]
    lo = angs[k + 1]
    hi = angs[k] + 2 * math.pi
    if hi <= math.pi:
        return [(lo, hi)]
    return [(lo, math.pi), (-math.pi, hi - 2 * math.pi)]


def _dist_point_tri2d(px, py, t):
    """Afstand van punt tot driehoek op de plattegrond (0 als het punt erin ligt)."""
    (x1, y1, _), (x2, y2, _), (x3, y3, _) = t
    d1 = (px - x2) * (y1 - y2) - (x1 - x2) * (py - y2)
    d2 = (px - x3) * (y2 - y3) - (x2 - x3) * (py - y3)
    d3 = (px - x1) * (y3 - y1) - (x3 - x1) * (py - y1)
    if not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0)):
        return 0.0
    best = None
    for (ax, ay), (bx, by) in (((x1, y1), (x2, y2)), ((x2, y2), (x3, y3)), ((x3, y3), (x1, y1))):
        vx, vy = bx - ax, by - ay
        l2 = vx * vx + vy * vy
        t_ = 0.0 if l2 < 1e-18 else max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
        dx, dy = ax + vx * t_ - px, ay + vy * t_ - py
        d = dx * dx + dy * dy
        if best is None or d < best:
            best = d
    return math.sqrt(best)


def occlusion_steps(tris, origin, cells, keys=None):
    """Zichtlijncontrole voor één camerapositie, onafhankelijk van pan/tilt/lens.
    cells: [(x, y, z)] doelpunten. Generator: levert af en toe een fractie (0..1) op zodat de
    interface tussendoor kan tekenen; de returnwaarde (StopIteration.value) is een bytearray met
    1 = zicht geblokkeerd. Zie occlusion_bins_steps en occlusion_query_steps."""
    if not tris or not cells:
        return bytearray(len(cells))
    bins = yield from occlusion_bins_steps(tris, origin, cells)
    return (yield from occlusion_query_steps(bins, cells, keys))


def occlusion_bins_steps(tris, origin, cells):
    """Vlakken in hoek-vakjes (azimut x elevatie) rond de camera zetten, voor alle doelpunten in cells (het hele
    raster: dan kan dezelfde indeling later voor elk deel van het raster gebruikt worden, bv. na pan/tilt).
    Generator (fractie 0..0,5); returnwaarde = indeling voor occlusion_query_steps."""
    ox, oy, oz = origin
    atan2, sqrt, pi = math.atan2, math.sqrt, math.pi
    clock = time.perf_counter
    t_last = clock()
    elo = ehi = None
    pz_lo = pz_hi = None
    for q, (x, y, z) in enumerate(cells):
        if q & 255 == 0 and clock() - t_last > OCC_SLICE:
            t_last = clock()
            yield 0.0
        if pz_lo is None or z < pz_lo:
            pz_lo = z
        if pz_hi is None or z > pz_hi:
            pz_hi = z
        dx, dy, dz = x - ox, y - oy, z - oz
        el = atan2(dz, sqrt(dx * dx + dy * dy))
        if elo is None or el < elo:
            elo = el
        if ehi is None or el > ehi:
            ehi = el
    out = {"origin": origin, "bins": {}, "elo": 0.0, "we": 1.0, "wa": 2 * pi / OCC_BINS[0]}
    if elo is None or not tris:
        return out
    NA = OCC_BINS[0]
    NE = OCC_BINS[1]
    elo -= 1e-6
    ehi += 1e-6
    wa = 2 * pi / NA
    we = (ehi - elo) / NE
    bins = {}
    ntri = len(tris)
    for k, t in enumerate(tris):
        # v0.030.2: teruggeven op tijd, niet per 1500 vlakken (grote vloervlakken in veel vakjes duurden op de
        # laptop tot 0,35 s per stap: dan hapert de interface)
        if k & 31 == 0 and clock() - t_last > OCC_SLICE:
            t_last = clock()
            yield 0.5 * k / ntri
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = t
        # horizontaal vlak: blokkeert alleen als er doelpunten aan de andere kant liggen dan de camera
        if abs(z1 - z2) < 0.02 and abs(z1 - z3) < 0.02:
            if (z1 < oz and z1 <= pz_lo) or (z1 > oz and z1 >= pz_hi):
                continue
        rz = (z1 - oz, z2 - oz, z3 - oz)
        h1 = sqrt((x1 - ox) ** 2 + (y1 - oy) ** 2)
        h2 = sqrt((x2 - ox) ** 2 + (y2 - oy) ** 2)
        h3 = sqrt((x3 - ox) ** 2 + (y3 - oy) ** 2)
        hmax = max(h1, h2, h3)
        hmin = _dist_point_tri2d(ox, oy, t)
        zmax = max(rz)
        zmin = min(rz)
        # dicht bij de camera (beugel / truss waaraan hij hangt): negeren
        if hmax < OCC_NEAR and max(abs(zmin), abs(zmax)) < OCC_NEAR:
            continue
        # elevatiegrenzen (conservatief: hoogste punt op kleinste horizontale afstand)
        e_hi = atan2(zmax, hmin) if zmax >= 0 else atan2(zmax, hmax)
        e_lo = atan2(zmin, hmax) if zmin >= 0 else atan2(zmin, hmin)
        if e_hi < elo or e_lo > ehi:
            continue
        j0 = max(0, int((e_lo - elo) / we))
        j1 = min(NE - 1, int((e_hi - elo) / we))
        if hmin <= 1e-9:
            spans = [(-pi, pi)]                  # camera staat boven/onder het vlak: alle richtingen
        else:
            spans = _angle_span(atan2(y1 - oy, x1 - ox), atan2(y2 - oy, x2 - ox), atan2(y3 - oy, x3 - ox))
        e1 = (x2 - x1, y2 - y1, z2 - z1)
        e2 = (x3 - x1, y3 - y1, z3 - z1)
        tv = (ox - x1, oy - y1, oz - z1)
        qv = (tv[1] * e1[2] - tv[2] * e1[1], tv[2] * e1[0] - tv[0] * e1[2], tv[0] * e1[1] - tv[1] * e1[0])
        # ondergrens van de afstand camera -> vlak (middelpunt min straal): verder weg dan het doelpunt
        # kan een vlak het zicht niet blokkeren
        mx, my, mz = (x1 + x2 + x3) / 3.0, (y1 + y2 + y3) / 3.0, (z1 + z2 + z3) / 3.0
        rad = sqrt(max((x1 - mx) ** 2 + (y1 - my) ** 2 + (z1 - mz) ** 2, (x2 - mx) ** 2 + (y2 - my) ** 2 + (z2 - mz) ** 2,
                       (x3 - mx) ** 2 + (y3 - my) ** 2 + (z3 - mz) ** 2))
        dmin = sqrt((mx - ox) ** 2 + (my - oy) ** 2 + (mz - oz) ** 2) - rad
        rec = (dmin, e1[0], e1[1], e1[2], e2[0], e2[1], e2[2], tv[0], tv[1], tv[2], qv[0], qv[1], qv[2],
               e2[0] * qv[0] + e2[1] * qv[1] + e2[2] * qv[2])
        for lo, hi in spans:
            i0 = max(0, int((lo + pi) / wa))
            i1 = min(NA - 1, int((hi + pi) / wa))
            for j in range(j0, j1 + 1):
                base = j * NA
                for i in range(i0, i1 + 1):
                    lst = bins.get(base + i)
                    if lst is None:
                        bins[base + i] = [rec]
                    else:
                        lst.append(rec)
    for q, lst in enumerate(bins.values()):
        lst.sort()                           # dichtstbijzijnde vlakken eerst: vroeg stoppen per doelpunt
        if q & 15 == 0 and clock() - t_last > OCC_SLICE:
            t_last = clock()
            yield 0.5                        # ook het sorteren in stukjes (was op de laptop ~2,6 s in één keer)
    out.update(bins=bins, elo=elo, we=we, wa=wa)
    return out


def occlusion_query_steps(binning, cells, keys=None):
    """Zichtlijn voor de doelpunten in cells met een indeling uit occlusion_bins_steps (exacte Moller-Trumbore per
    vlak in het vakje van het doelpunt). Generator (fractie 0,5..1); returnwaarde = bytearray, 1 = geblokkeerd."""
    n = len(cells)
    mask = bytearray(n)
    bins = binning["bins"]
    if not n or not bins:
        return mask
    # groot raster: één doelpunt per blok van step x step cellen (zelfde niveau), buren nemen de uitkomst over
    step = 1 if keys is None or n <= OCC_FULL_CELLS else (2 if n <= OCC_FULL_CELLS * 4 else 3)
    if step > 1:
        reps = {}
        members = []
        clock = time.perf_counter
        t_last = clock()
        for idx, ((i, j), c) in enumerate(zip(keys, cells)):
            if idx & 255 == 0 and clock() - t_last > OCC_SLICE:
                t_last = clock()
                yield 0.5
            k = (i // step, j // step, round(c[2], 1))
            r = reps.get(k)
            if r is None:
                r = reps[k] = idx
            members.append(r)
        rep_idx = sorted(set(members))
        sub = yield from occlusion_query_steps(binning, [cells[r] for r in rep_idx])
        pos = {r: q for q, r in enumerate(rep_idx)}
        t_last = clock()
        for idx, r in enumerate(members):
            if idx & 1023 == 0 and clock() - t_last > OCC_SLICE:
                t_last = clock()
                yield 1.0
            mask[idx] = sub[pos[r]]
        return mask
    ox, oy, oz = binning["origin"]
    atan2, sqrt, pi = math.atan2, math.sqrt, math.pi
    NA = OCC_BINS[0]
    NE = OCC_BINS[1]
    elo, we, wa = binning["elo"], binning["we"], binning["wa"]
    clock = time.perf_counter
    t_last = clock()
    for idx, (x, y, z) in enumerate(cells):
        if idx & 15 == 0 and clock() - t_last > OCC_SLICE:
            t_last = clock()
            yield 0.5 + 0.5 * idx / n
        dx, dy, dz = x - ox, y - oy, z - oz
        hh = sqrt(dx * dx + dy * dy)
        dist = sqrt(hh * hh + dz * dz)
        i = int((atan2(dy, dx) + pi) / wa)
        j = int((atan2(dz, hh) - elo) / we)
        if j < 0:
            continue
        lst = bins.get((j if j < NE else NE - 1) * NA + (i if i < NA else NA - 1))
        if lst is None:
            continue
        tmin = OCC_NEAR / dist if dist > 1e-9 else 1.0
        tmax = 1.0 - OCC_EPS
        for dmin, e1x, e1y, e1z, e2x, e2y, e2z, tx, ty, tz, qx, qy, qz, tq in lst:
            if dmin > dist:
                break
            px = dy * e2z - dz * e2y
            py = dz * e2x - dx * e2z
            pz = dx * e2y - dy * e2x
            det = e1x * px + e1y * py + e1z * pz
            if -1e-12 < det < 1e-12:
                continue
            inv = 1.0 / det
            u = (tx * px + ty * py + tz * pz) * inv
            if u < 0.0 or u > 1.0:
                continue
            v = (dx * qx + dy * qy + dz * qz) * inv
            if v < 0.0 or u + v > 1.0:
                continue
            tt = tq * inv
            if tmin < tt < tmax:
                mask[idx] = 1
                break
    return mask


def occlusion_mask(tris, origin, cells, keys=None):
    """Zelfde als occlusion_steps, maar in één keer (voor PDF-export en tests)."""
    gen = occlusion_steps(tris, origin, cells, keys)
    while True:
        try:
            next(gen)
        except StopIteration as stop:
            return stop.value


OCC_UNKNOWN, OCC_CLEAR, OCC_BLOCKED = 0, 1, 2     # zichtlijn per cel
_OCC_TO_BLOCKED = bytes(1 if k == OCC_BLOCKED else 0 for k in range(256))


_OCC_SEQ = [0]             # versies van zichtlijnmaskers: uniek in het hele programma (ook na reset)


def occlusion_update(entry, n, idxs, result):
    """Zichtlijn-uitkomst voor een deel van de cellen in de toestand verwerken -> nieuw (versie, toestand).
    De versie is uniek (v0.030): Analysis bewaart oudere uitkomsten op versie, en na Sightline.reset() mag een
    nieuw masker nooit dezelfde versie krijgen als een vergeten masker."""
    state = entry[1] if entry is not None else bytes(n)
    new = bytearray(state)
    for k, m in zip(idxs, result):
        new[k] = OCC_BLOCKED if m else OCC_CLEAR
    _OCC_SEQ[0] += 1
    return _OCC_SEQ[0], bytes(new)


def occlusion_needed(entry, raw):
    """Cellen die de camera ziet en waarvan de zichtlijn nog onbekend is."""
    if entry is None:
        return [k for k, v in enumerate(raw) if v is not None]
    state = entry[1]
    return [k for k, v in enumerate(raw) if v is not None and state[k] == OCC_UNKNOWN]


def occlusion_key(sig, cam, target_h, grid_sig=None):
    """Een zichtlijnmasker hangt alleen af van de obstakels, de camerapositie, de doelhoogte en het raster."""
    return (sig, round(cam.x, 4), round(cam.y, 4), round(cam.z, 4), round(target_h, 4), grid_sig)


class Sightline:
    """Zichtlijn met obstakels voor een Analysis, in kleine stukjes uit te rekenen.

    Interface (alles wat een aanroeper moet weten):
      masks          -> geef door als Analysis(masks=...); daarna zegt Analysis.complete / missing() wat ontbreekt
      step(an, prefer=None, budget=0.012)
                     -> rekent ~budget seconden; geeft "klaar" (niets meer te doen), "bezig" (nog niet af) of
                        "nieuw" (een masker is af: maak een nieuwe Analysis, dan wordt het zichtbaar)
      finish(an)     -> rekent alles wat an mist in één keer (PDF); True als er iets is berekend
      status(an, dragging, auto) -> (tekst, soort) met soort "ok" / "bezig" / "fout", of None (geen obstakels)
      forced         -> True na Bereken (ook rekenen als automatisch uit staat); gaat uit als alles klaar is
      reset()        -> alles vergeten (nieuwe stage)
    Gedrag: camera verschuiven = opnieuw rekenen; pan/tilt/lens = alleen de nieuw zichtbare cellen (de indeling
    van de vlakken blijft per camera bewaard, maximaal MAX_BINS camera's); obstakels wijzigen = alles opnieuw;
    gebied hernoemen = niets (de sleutel bevat geen namen). Grof raster (slepen) wordt niet afgemaakt."""

    MAX_MASKS = 150
    MAX_BINS = 3          # bewaarde vlakken-indelingen (~190 MB per stuk bij een grote zaal), één per camera

    def __init__(self):
        self.reset()

    def reset(self):
        self.masks = {}
        self.forced = False
        self.frac = 0.0
        self._bins = {}
        self._tris = (None, [])
        self._gen = None
        self._cur = None
        self._idx = []
        self._n = 0

    def step(self, an, prefer=None, budget=0.012):
        missing = an.missing()
        if not missing:
            self._gen = None
            self._cur = None
            self.forced = False
            return "klaar"
        if self._gen is None or self._cur not in {k for _i, k in missing}:
            i, okey = sorted(missing, key=lambda m: m[0] != prefer)[0]
            cam = an.cameras[i]
            idxs = occlusion_needed(self.masks.get(okey), an.raw[i])
            self._gen = self._job(an, i, okey, (cam.x, cam.y, cam.z), idxs)
            self._cur = okey
            self._idx = idxs
            self._n = len(an.cells)
            self.frac = 0.0
        t0 = time.perf_counter()
        try:
            while time.perf_counter() - t0 < budget:
                self.frac = next(self._gen)
        except StopIteration as stop:
            if len(self.masks) > self.MAX_MASKS:
                for k in list(self.masks)[:50]:
                    del self.masks[k]
            self.masks[self._cur] = occlusion_update(self.masks.get(self._cur), self._n, self._idx, stop.value)
            self._gen = None
            self._cur = None
            return "nieuw"
        return "bezig"

    def finish(self, an):
        if an is None or an.complete or an.grid.coarse:
            return False
        self._gen = None
        self._cur = None
        todo = an.missing()
        for i, okey in todo:
            cam = an.cameras[i]
            entry = self.masks.get(okey)
            idxs = occlusion_needed(entry, an.raw[i])
            res = run_steps(self._job(an, i, okey, (cam.x, cam.y, cam.z), idxs))
            self.masks[okey] = occlusion_update(entry, len(an.cells), idxs, res)
        return bool(todo)

    def status(self, an, dragging, auto):
        if an is None or an.occ_sig is None:
            return None
        if an.complete:
            return "Zichtlijn met obstakels: berekend", "ok"
        if dragging:
            return "Zichtlijn volgt na loslaten…", "ok"
        if self._gen is not None:
            return ("Zichtlijn berekenen…  nog %d camera('s)  %d%%"
                    % (len(an.missing()), int(self.frac * 100)), "bezig")
        if not (auto or self.forced):
            return "Zichtlijn niet bijgewerkt – klik op Bereken", "fout"
        return "Zichtlijn wordt berekend…", "bezig"

    @property
    def busy(self):
        return self._gen is not None

    def _triangles(self, an):
        if self._tris[0] != an.occ_sig:
            self._tris = (an.occ_sig, occluder_triangles(an.stage, an.obstacles))
        return self._tris[1]

    def bins_kept(self):
        """Aantal bewaarde vlakken-indelingen (voor de zelftest)."""
        return len(self._bins)

    def _job(self, an, cam_i, okey, origin, idxs):
        """Indeling per camera bewaren (camera i -> (sleutel, indeling)); de langst niet gebruikte valt eruit."""
        binning = None
        for slot, (key, b) in list(self._bins.items()):
            if key == okey:
                binning = b
                del self._bins[slot]
                break
        if binning is None:
            binning = yield from occlusion_bins_steps(self._triangles(an), origin, an.cells)
        self._bins.pop(cam_i, None)
        while len(self._bins) >= self.MAX_BINS:
            del self._bins[next(iter(self._bins))]
        self._bins[cam_i] = (okey, binning)
        gc_ = an.grid.cells
        cells = []
        keys = []
        t_last = time.perf_counter()
        for q, k in enumerate(idxs):                  # v0.030.2: ook dit in stukjes (121.000 cellen bij Disney)
            if q & 1023 == 0 and time.perf_counter() - t_last > OCC_SLICE:
                t_last = time.perf_counter()
                yield 0.5
            cells.append(an.cells[k])
            keys.append((gc_[k][0], gc_[k][1]))
        return (yield from occlusion_query_steps(binning, cells, keys))


# ===========================================================================
#  ANALYSE: heatmap en waarden per camera
# ===========================================================================

GRID_RES = 0.25   # m; resolutie heatmap
COARSE_MAX = 15000   # zoveel cellen hooguit tijdens slepen (grof raster)
RIGHT_GROWTH = 0.7      # rechterkolom groeit voor 70 % mee met de Windows-schaal (meer ruimte voor de plattegrond)
LIST_MIN_HEIGHT = 270   # px (bij 100 %): de lijst toont zo altijd minstens 4 regels
LIST_W = 300            # px (bij 100 %): breedte van het lijstpaneel naast de zijbalk (indeling C, v0.027)
LIST_GROW = 340         # px (bij 100 %): zoveel breder kun je het lijstpaneel slepen (v0.035)
PLAN_MIN_W = 540        # px (bij 100 %): zoveel houdt de plattegrond altijd
SECTIONS = [("Camera's", "cam"), ("Blokken", "obst"), ("Gebieden", "zone"), ("Personen", "person"),
            ("Project", "project"), ("Wereld", "world")]                    # zijbalk: tekst en icoon, volgorde = tabblad in nb_left
TAB_PROPS, TAB_VALUES, TAB_MC = 0, 1, 2              # rechts: Eigenschappen | Waarden | Multicam
SHORTCUTS = [("Ctrl+Shift+O", "DXF"), ("Ctrl+O", "Project"), ("Ctrl+S", "Opslaan"), ("Ctrl+P", "PDF"),
             ("Ctrl+N", "Camera"), ("Del", "Wissen"), ("F5", "Passend")]
DRAG_UI_INTERVAL = 0.25   # s; lijst en waarden tijdens slepen hooguit zo vaak bijwerken
DRAG_DELAY = 30      # ms; tijdens slepen hooguit zo lang wachten met verversen (meer muisbewegingen per ververs-stap)


FLOOR_SNIPPET = 3.0        # m²; kleinere losse stukjes vloer (steigervoeten, plateaus in een decor) zijn geen speelvlak


def without_snippets(cells, found, res):
    """Losse stukjes kleiner dan FLOOR_SNIPPET uit het speelvlak halen (v0.036: sinds 3D-solids gelezen worden, zitten ook
    de plateautjes van steigerwerk erin). Een getekend gebied erop werkt gewoon. found: (i, j) -> index, wordt bijgewerkt."""
    need = FLOOR_SNIPPET / (res * res)
    if len(cells) < need:
        return cells
    left = set(found)
    small = set()
    while left:
        part = [left.pop()]
        for i, j in part:                        # lijst groeit tijdens het lopen: alle buren erbij
            for nb in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if nb in left:
                    left.discard(nb)
                    part.append(nb)
        if len(part) < need:
            small.update(part)
    if not small or len(small) == len(cells):
        return cells
    out = [c for c in cells if (c[0], c[1]) not in small]
    found.clear()
    for k, c in enumerate(out):
        found[(c[0], c[1])] = k
    return out


class StageGrid:
    """Raster van de heatmap: het heatmap-deel uit de DXF plus de getekende gebieden.
    cells: [(i, j, x, y, vloer_z)] in vaste volgorde; alle cel-lijsten (analyse, kleuren, heatmap) volgen
    deze volgorde. areas: [(naam, [celindex])] voor de dekking per gebied. sig: identiteit van het raster."""

    def __init__(self, stage, zones=(), dxf_name="Speelvlak", res=GRID_RES):
        x0, y0, x1, y1 = stage.bbox
        found = {}
        cells = []
        nx = max(1, int(math.ceil((x1 - x0) / res)))
        ny = max(1, int(math.ceil((y1 - y0) / res)))
        # alleen rijen en kolommen waar in de hoogtekaart iets ligt (v0.036): in een grote zaal is bijna alles leeg
        rows = [k for k, row in enumerate(stage.hm) if any(z is not None for z in row)]
        if rows:
            c0 = min(next(k for k, z in enumerate(stage.hm[r]) if z is not None) for r in rows)
            c1 = max(len(stage.hm[r]) - 1 - next(k for k, z in enumerate(reversed(stage.hm[r])) if z is not None) for r in rows)
            f = HEIGHTMAP_RES / res
            ox, oy = (stage.hm_x0 - x0) / res, (stage.hm_y0 - y0) / res
            i_rng = range(max(0, int(c0 * f + ox) - 2), min(nx, int((c1 + 1) * f + ox) + 3))
            j_rng = range(max(0, int(rows[0] * f + oy) - 2), min(ny, int((rows[-1] + 1) * f + oy) + 3))
        else:
            i_rng = j_rng = range(0)
        for j in j_rng:
            for i in i_rng:
                cx = x0 + (i + 0.5) * res
                cy = y0 + (j + 0.5) * res
                z = _floor_sample(stage.height_at, cx, cy)
                if z is None:
                    continue
                found[(i, j)] = len(cells)
                cells.append((i, j, cx, cy, z))
        cells = without_snippets(cells, found, res)
        areas = [(dxf_name, list(range(len(cells))))] if cells else []
        imin, jmin, imax, jmax = 0, 0, nx - 1, ny - 1
        for zn in zones:
            cs = zn.corners()
            zi0 = int(math.floor((min(c[0] for c in cs) - x0) / res))
            zi1 = int(math.floor((max(c[0] for c in cs) - x0) / res))
            zj0 = int(math.floor((min(c[1] for c in cs) - y0) / res))
            zj1 = int(math.floor((max(c[1] for c in cs) - y0) / res))
            idxs = []
            for j in range(zj0, zj1 + 1):
                cy = y0 + (j + 0.5) * res
                for i in range(zi0, zi1 + 1):
                    cx = x0 + (i + 0.5) * res
                    if not zn.contains(cx, cy):
                        continue
                    if zn.level == "bottom":
                        # onderste vloer: eigen cel (kan onder een tribune liggen, boven de DXF-cel)
                        z = _floor_sample(stage.floor_low_at, cx, cy)
                        if z is None:
                            z = _floor_sample(stage.floor_all_at, cx, cy)
                        if z is None:
                            z = zn.z
                        k = found.get((i, j, "b"))
                        if k is None:
                            base = found.get((i, j))
                            if base is not None and abs(cells[base][4] - z) < 0.05:
                                k = base                     # zelfde vloer als het DXF-niveau
                            else:
                                k = found[(i, j, "b")] = len(cells)
                                cells.append((i, j, cx, cy, z))
                                imin, jmin = min(imin, i), min(jmin, j)
                                imax, jmax = max(imax, i), max(jmax, j)
                        idxs.append(k)
                        continue
                    k = found.get((i, j))
                    if k is None:
                        z = _floor_sample(stage.height_at, cx, cy)
                        if z is None:
                            z = _floor_sample(stage.floor_all_at, cx, cy)
                        if z is None:
                            z = zn.z
                        k = found[(i, j)] = len(cells)
                        cells.append((i, j, cx, cy, z))
                        imin, jmin = min(imin, i), min(jmin, j)
                        imax, jmax = max(imax, i), max(jmax, j)
                    idxs.append(k)
            areas.append((zn.name, idxs))
        if imin < 0 or jmin < 0:                 # gebied links/onder de tekening: raster opschuiven
            cells = [(i - imin, j - jmin, cx, cy, z) for i, j, cx, cy, z in cells]
            x0 += imin * res
            y0 += jmin * res
        self.x0, self.y0 = x0, y0
        self.res = res
        self.nx = imax - imin + 1
        self.ny = jmax - jmin + 1
        self.cells = cells
        self.areas = areas
        self.sig = (id(stage), tuple(zn.key() + (zn.name,) for zn in zones), dxf_name, round(res, 4))
        self.geo_sig = (id(stage), tuple(zn.key() for zn in zones), round(res, 4))   # zonder namen (zichtlijn)
        self.coarse = res > GRID_RES + 1e-9
        self.outline_cache = {}
        self.zone_n = len(zones)
        self.dxf_n = len(areas[0][1]) if areas and areas[0][0] == dxf_name else 0      # cellen uit de tekening zelf

    @property
    def cell_area(self):
        return self.res * self.res

    def __len__(self):
        return len(self.cells)


def _floor_sample(height_at, cx, cy):
    """Vloerhoogte in het midden van een cel; aan randen de hoogste van de omliggende punten."""
    z = height_at(cx, cy)
    if z is not None:
        return z
    zs = []
    for ox in (-0.08, 0.08):
        for oy in (-0.08, 0.08):
            zz = height_at(cx + ox, cy + oy)
            if zz is not None:
                zs.append(zz)
    return max(zs) if len(zs) >= 2 else None


TRACK_FADE = 0.3                 # sterkte van de kleur buiten de tracking area (v0.029)
TA_TIP = ("Tracking area van de geselecteerde camera: de gebieden waar hij voor bedoeld is (bv. alleen het "
          "podium). Alleen die tellen mee voor dekking, px/m, persoon en multicam; de rest staat vaag op zijn heatmap.")
TA_MARK = "  ◧"                  # teken achter de cameranaam in de lijst: eigen tracking area
VIEW_OUT_DOT = "#5C6470"         # punt in het camerabeeld buiten de tracking area (klein en grijs)


ANALYSIS_KEEP = 24          # zoveel eerdere camera-uitkomsten neemt een nieuwe analyse mee


def grid_cells(grid, target_h):
    """(cel-indices, middelpunten op doelhoogte) van een raster; één keer per raster en doelhoogte (v0.030)."""
    cache = grid.__dict__.setdefault("_cells_at", {})
    hit = cache.get(target_h)
    if hit is None:
        if len(cache) > 4:
            cache.clear()
        hit = cache[target_h] = ([(i, j) for i, j, _x, _y, _z in grid.cells],
                                 [(x, y, z + target_h) for _i, _j, x, y, z in grid.cells])
    return hit


GRID_CACHE_N = 3           # heatmap-rasters (per gebiedenstand) die bewaard blijven: Ctrl+Z van een gebied = direct
VIEW_CACHE_N = 24           # camerabeelden die bewaard blijven (terugklikken = direct, v0.030)


def lru_put(cache, key, value, limit):
    """In een dict als eenvoudige LRU: de oudste eruit als het vol is (dicts houden de volgorde vast)."""
    cache.pop(key, None)
    while len(cache) >= limit:
        cache.pop(next(iter(cache)))
    cache[key] = value


def grid_flat_index(grid):
    """Per cel de plek in een vlak nx*ny-raster (i + j * nx); één keer per raster."""
    fi = grid.__dict__.get("_flat_idx")
    if fi is None:
        nx = grid.nx
        fi = grid.__dict__["_flat_idx"] = [i + j * nx for i, j, _x, _y, _z in grid.cells]
    return fi


def tracking_cells_cached(grid, areas):
    """tracking_cells, per raster bewaard (hetzelfde bytearray-object; niet wijzigen)."""
    if not areas:
        return None
    cache = grid.__dict__.setdefault("_track_at", {})
    key = tuple(sorted(set(areas)))
    if key not in cache:
        if len(cache) > 32:
            cache.clear()
        cache[key] = tracking_cells(grid, areas)
    return cache[key]


def tracking_cells(grid, areas):
    """Tracking area van een camera als cellen: None = alle gebieden; anders bytearray, 1 = de plek ligt in minstens
    één gekozen gebied. Bestaat geen enkel gekozen gebied (meer), dan None (alles)."""
    if not areas:
        return None
    want = set(areas)
    hit = [idxs for name, idxs in grid.areas if name in want]
    if not hit:
        return None
    out = bytearray(len(grid.cells))
    for idxs in hit:
        for k in idxs:
            out[k] = 1
    return out


class Analysis:
    """Onveranderlijke momentopname: stage + kopie van camera's en obstakels + doelhoogte + resolutie
    + multicam-instelling. Hergebruikt per camera de uitkomst van een vorige analyse.
    Zichtlijn (masks: occlusion_key -> (versie, toestand per cel)) wordt van buiten aangeleverd. Toestand per
    cel: OCC_UNKNOWN / OCC_CLEAR / OCC_BLOCKED. Alleen de cellen die een camera ziet hoeven bekend te zijn; zolang
    er daarvan nog onbekend zijn, is die camera niet compleet (complete = False) en telt alleen wat al bekend is.
    Interface: per_cam (px/m na obstakels), raw (zonder obstakels), stats, cells, plane_z,
    colors(modus, sel), gaps(), group, group_stats, complete, missing(), key(i), view_key(i), matches()."""

    def __init__(self, stage, cameras, target_h, res, res_label="", previous=None, obstacles=(),
                 masks=None, multicam=False, overlap_min=None, grid=None):
        self.stage = stage
        self.cameras = [c.copy() for c in cameras]
        self.obstacles = [o.copy() for o in obstacles]
        self.target_h = target_h
        self.res = tuple(res)
        self.res_label = res_label or ("%d x %d" % self.res)
        self.multicam = bool(multicam)
        self.overlap_min = usable_min() if overlap_min is None else float(overlap_min)
        grid = grid if grid is not None else stage.grid
        self.grid = grid
        self.cell_index, self.cells = grid_cells(grid, target_h)
        self.plane_z = target_plane_z(stage, target_h)
        self.plane_zs = [camera_plane_z(stage, c, target_h) for c in self.cameras]
        self.keys = [camera_key(c, target_h, self.res) for c in self.cameras]
        self.counts = [tracking_cells_cached(grid, c.areas) for c in self.cameras]   # tracking area (v0.029)
        self.occ_sig = obstacle_signature(stage, self.obstacles)
        masks = masks or {}
        same = previous is not None and previous.stage is stage and previous.grid is grid
        reuse_raw = previous._raw if same else {}
        reuse_st = previous._st if same and previous.quality == quality_thresholds() else {}
        self.quality = quality_thresholds()
        self._raw = {}
        self._st = {}
        self._colors = {}
        self.raw = []
        self.per_cam = []
        self.masks = []
        self.occ_keys = []
        self.occ_ok = []
        self.stats = []
        for ci, (cam, key) in enumerate(zip(self.cameras, self.keys)):
            raw = self._raw.get(key) or reuse_raw.get(key)
            if raw is None:
                raw = [None if sm is None else sm[2] for sm in PosedCamera(cam, self.res).sample_points(self.cells)]
            self._raw[key] = raw
            okey = None if self.occ_sig is None else occlusion_key(self.occ_sig, cam, target_h, grid.geo_sig)
            entry = None if okey is None else masks.get(okey)
            count = self.counts[ci]
            asig = None if count is None else tuple(sorted(set(cam.areas)))
            skey = (key, okey if entry is not None else None, entry[0] if entry is not None else None, asig)
            hit = self._st.get(skey) or reuse_st.get(skey)
            if hit is None:
                if entry is None:
                    mask = None
                    done = okey is None
                else:
                    state = entry[1]
                    mask = state.translate(_OCC_TO_BLOCKED)          # 1 = geblokkeerd
                    done = OCC_UNKNOWN not in state or all(state[k] != OCC_UNKNOWN
                                                           for k, v in enumerate(raw) if v is not None)
                eff = raw if mask is None else [None if mk else v for v, mk in zip(raw, mask)]
                hit = (eff, self._stats(PosedCamera(cam, self.res), raw, eff, self.plane_zs[ci], count), mask, done)
            self._st[skey] = hit
            self.raw.append(raw)
            self.per_cam.append(hit[0])
            self.stats.append(hit[1])
            self.masks.append(hit[2])
            self.occ_keys.append(okey)
            self.occ_ok.append(hit[3])
        # recente uitkomsten bewaren (ook van camerastanden die nu niet gebruikt worden): terugklikken naar een
        # vorige lens/tracking area kost dan niets (v0.030)
        for k, v in list(reuse_st.items())[-ANALYSIS_KEEP:]:
            self._st.setdefault(k, v)
        keep = {k[0] for k in self._st}
        for k, v in list(reuse_raw.items())[-ANALYSIS_KEEP:]:
            if k in keep:
                self._raw.setdefault(k, v)
        self.complete = all(self.occ_ok)
        self._gaps = None
        # multicam: samenwerkende groep
        self.group = [i for i, c in enumerate(self.cameras) if c.mc] if self.multicam else []
        n = len(self.cells)
        ca = grid.cell_area
        best = [None] * n
        usable = [0] * n
        best_all = [None] * n                 # zonder tracking area: voor de vage kleur buiten elke tracking area
        usable_all = [0] * n
        counted = bytearray(n)               # 1 = minstens één camera van de groep telt deze plek (v0.029)
        thr = self.overlap_min
        for i in self.group:
            cnt = self.counts[i]
            for idx, q in enumerate(self.per_cam[i]):
                mine = cnt is None or cnt[idx]
                if mine:
                    counted[idx] = 1
                if q is not None:
                    if best_all[idx] is None or q > best_all[idx]:
                        best_all[idx] = q
                    if q >= thr:
                        usable_all[idx] += 1
                    if not mine:
                        continue
                    if best[idx] is None or q > best[idx]:
                        best[idx] = q
                    if q >= thr:
                        usable[idx] += 1
        self.shared = best
        self.usable = usable
        self.shared_all = best_all
        self.usable_all = usable_all
        self.counted = counted
        if self.group:
            nn = sum(counted)
            one = sum(1 for u, c in zip(usable, counted) if c and u >= 1)
            two = sum(1 for u, c in zip(usable, counted) if c and u >= 2)
            nd = max(nn, 1)
            self.group_stats = {"shared": 100.0 * one / nd, "overlap": 100.0 * two / nd,
                                "gap": 100.0 * (nn - one) / nd, "shared_area": one * ca,
                                "overlap_area": two * ca,
                                "areas": [(name, (100.0 * sum(1 for k in idxs if usable[k] >= 1) / len(idxs))
                                           if idxs else 0.0) for name, idxs in grid.areas
                                          if any(counted[k] for k in idxs)],
                                "gap_area": (nn - one) * ca, "counted_area": nn * ca}
        else:
            self.group_stats = None

    def key(self, i):
        return self.keys[i]

    def view_key(self, i):
        """Alles waar het camerabeeld van camera i van afhangt."""
        return (self.keys[i], self.occ_keys[i] if self.occ_ok[i] else None, self.occ_sig, self.quality,
                None if self.counts[i] is None else tuple(sorted(set(self.cameras[i].areas))), self.grid.sig)

    def missing(self):
        """Camera's waarvan het zichtlijnmasker nog ontbreekt -> [(index, occlusion_key)], uniek per sleutel."""
        out = []
        seen = set()
        for i, (okey, ok) in enumerate(zip(self.occ_keys, self.occ_ok)):
            if not ok and okey not in seen:
                seen.add(okey)
                out.append((i, okey))
        return out

    def matches(self, stage, cameras, target_h, res, obstacles=(), multicam=False, overlap_min=None):
        """True als deze analyse precies bij de huidige toestand hoort (ook naam, kleur en MC)."""
        if stage is not self.stage or tuple(res) != self.res or abs(target_h - self.target_h) > 1e-9:
            return False
        if bool(multicam) != self.multicam or abs((usable_min() if overlap_min is None else
                                                                      float(overlap_min)) - self.overlap_min) > 1e-9:
            return False
        if self.quality != quality_thresholds():
            return False
        if len(cameras) != len(self.cameras) or len(obstacles) != len(self.obstacles):
            return False
        if any(a.to_dict() != b.to_dict() for a, b in zip(obstacles, self.obstacles)):
            return False
        return all(a.to_dict() == b.to_dict() for a, b in zip(cameras, self.cameras))

    def missed(self, i):
        """1 per plek van de tracking area die camera i niet ziet (v0.036), of None als hij hooguit MISS_MIN mist."""
        if not 0 <= i < len(self.stats) or not miss_text(self.stats[i]["split"], self.stats[i]["hall"]):
            return None
        out = self._colors.get(("mist", i))
        if out is None:
            cnt = self.counts[i]
            eff = self.per_cam[i]
            out = bytes(1 if v is None else 0 for v in eff) if cnt is None else \
                bytes(1 if v is None and c else 0 for v, c in zip(eff, cnt))
            self._colors[("mist", i)] = out
        return out

    def track_outline(self, i):
        """Omtrek van het deel van de tracking area dat uit de tekening komt -> polylijnen [(x, y), ...]; gebieden hebben
        hun eigen rand. Leeg bij een hele zaal zonder keuze."""
        if not 0 <= i < len(self.stats) or self.stats[i]["hall"] or not self.grid.dxf_n:
            return []
        cnt = self.counts[i]
        key = ("rand", cnt is None)
        out = self.grid.outline_cache.get(key if cnt is None else ("rand", bytes(cnt)))
        if out is None:
            nd = self.grid.dxf_n
            flags = [k < nd and (cnt is None or bool(cnt[k])) for k in range(len(self.cells))]
            segs = region_outline(self.grid, flags)
            out = [[p[:2] for p in pts] for pts in chain_segments([((a, b, 0.0), (c, d, 0.0)) for a, b, c, d in segs], 2)]
            if len(self.grid.outline_cache) > 16:
                self.grid.outline_cache.clear()
            self.grid.outline_cache[key if cnt is None else ("rand", bytes(cnt))] = out
        return out

    def _blocked_at(self, i, idx):
        mask = self.masks[i]
        return mask is not None and mask[idx] and self.raw[i][idx] is not None

    def colors(self, mode, sel, fade_bg="#FFFFFF"):
        """Kleur per cel voor een heatmapmodus (sleutel uit HEAT_MODES). Buiten de tracking area (v0.029) dezelfde
        kleur, maar vaag (TRACK_FADE sterkte, gemengd met fade_bg = de achtergrond van de tekening).
        De analyse is onveranderlijk: de uitkomst wordt per (modus, camera, achtergrond) bewaard (v0.030)."""
        ck = (mode, sel, fade_bg, quality_thresholds())
        out = self._colors.get(ck)
        if out is None:
            out = self._colors[ck] = self._colors_now(mode, sel, fade_bg)
        return out

    def angle_colors(self, i):
        """Kleur van de inkijkhoek van camera i per cel (zonder te kijken of de cel in beeld is); één keer rekenen."""
        out = self._colors.get(("hoek", i))
        if out is None:
            cam = self.cameras[i]
            cx, cy, cz = cam.x, cam.y, cam.z
            hypot, atan2 = math.hypot, math.atan2
            lims = [(math.radians(lo), col) for lo, _n, col in ANGLE_CLASSES]
            out = []
            for x, y, z in self.cells:
                a = atan2(cz - z, hypot(x - cx, y - cy))
                for lo, col in lims:
                    if a >= lo:
                        break
                out.append(col)
            self._colors[("hoek", i)] = out
        return out

    def _colors_now(self, mode, sel, fade_bg):
        n = len(self.cells)
        if mode == "off":
            return [STAGE_FILL] * n
        fade = {}

        def faded(col):
            c = fade.get(col)
            if c is None:
                c = fade[col] = _mix(col, fade_bg, 1.0 - TRACK_FADE)
            return c
        if mode == "overlap":
            top = len(COUNT_COLORS) - 1
            return [COUNT_COLORS[u if u < top else top] if c else faded(COUNT_COLORS[ua if ua < top else top])
                    for u, ua, c in zip(self.usable, self.usable_all, self.counted)]
        if mode == "shared":
            blocked = bytearray(n)                   # 1 = minstens één camera uit de groep geblokkeerd
            for i in self.group:
                mask = self.masks[i]
                if mask is None:
                    continue
                for idx, (mk, r) in enumerate(zip(mask, self.raw[i])):
                    if mk and r is not None:
                        blocked[idx] = 1
            qc = {}
            out = []
            for q, qa, c, b in zip(self.shared, self.shared_all, self.counted, blocked):
                qq = q if c else qa
                if qq is not None:
                    col = qc.get(qq)
                    if col is None:
                        col = qc[qq] = quality_color(qq)
                elif b:
                    col = COLOR_BLOCKED
                else:
                    col = COLOR_NOT_VISIBLE
                out.append(col if c else faded(col))
            return out
        if sel is None or not 0 <= sel < len(self.per_cam):
            return [COLOR_NOT_VISIBLE] * n
        eff = self.per_cam[sel]
        raw = self.raw[sel]
        mask = self.masks[sel]
        if mode == "angle":
            out = [COLOR_NOT_VISIBLE if r is None else COLOR_BLOCKED if v is None else col
                   for v, r, col in zip(eff, raw, self.angle_colors(sel))]
        elif mask is None:
            out = [quality_color(v) for v in eff]
        else:
            out = [quality_color(v) if v is not None else (COLOR_BLOCKED if (mk and r is not None) else COLOR_NOT_VISIBLE)
                   for v, r, mk in zip(eff, raw, mask)]
        cnt = self.counts[sel]
        if cnt is not None:
            out = [col if c else faded(col) for col, c in zip(out, cnt)]
        return out

    def gaps(self):
        """Cellen waar geen enkele camera uit de groep bruikbaar is (multicam) -> lijst bool per cel.
        Losse stukjes kleiner dan GAP_MIN_AREA tellen niet (ruis aan randen)."""
        n = len(self.cells)
        if not self.group:
            return [False] * n
        if self._gaps is not None:
            return self._gaps
        grid = self.grid
        nx = grid.nx
        flat = grid_flat_index(grid)                 # celindex k -> i + j * nx
        size = nx * grid.ny
        cand = [-1] * size                          # vlakke plek -> celindex van een gat-kandidaat (v0.030)
        starts = []
        for k, (u, c) in enumerate(zip(self.usable, self.counted)):
            if u == 0 and c:                         # buiten elke tracking area: geen gat
                cand[flat[k]] = k                    # zelfde plek twee keer (onderste vloer): de laatste telt
                starts.append(flat[k])
        out = [False] * n
        min_cells = GAP_MIN_AREA / grid.cell_area
        for pos in starts:
            if cand[pos] < 0:
                continue
            comp = [cand[pos]]
            cand[pos] = -1
            stack = [pos]
            while stack:
                p = stack.pop()
                x = p % nx
                for q in ((p + 1) if x + 1 < nx else -1, (p - 1) if x > 0 else -1, p + nx, p - nx):
                    if 0 <= q < size and cand[q] >= 0:
                        comp.append(cand[q])
                        cand[q] = -1
                        stack.append(q)
            if len(comp) >= min_cells:
                for k in comp:
                    out[k] = True
        self._gaps = out
        return out

    def _stats(self, pc, raw, eff, plane_z, count=None):
        """Waarden van één camera; met een tracking area (count) alleen over de plekken die hij doet."""
        cam = pc.cam
        n = len(self.cells) if count is None else sum(count)
        vis = 0
        blocked = 0
        pmin = pmax = dmin = dmax = None
        a_sum, a_flat, a_steep = 0.0, 0, 0                   # inkijkhoek over de zichtbare tracking area (v0.032)
        asin, cam_z = math.asin, cam.z
        lim_flat, lim_steep = math.radians(ANGLE_FLAT), math.radians(ANGLE_STEEP)
        good, fair = self.quality
        n_good = n_poor = 0
        for idx, q in enumerate(eff):
            if count is not None and not count[idx]:
                continue
            if q is None:
                if raw[idx] is not None:
                    blocked += 1
                continue
            vis += 1
            if q >= good:
                n_good += 1
            elif q < fair:
                n_poor += 1
            x, y, z = self.cells[idx]
            dist = math.sqrt((x - cam.x) ** 2 + (y - cam.y) ** 2 + (z - cam.z) ** 2)
            if pmin is None or q < pmin:
                pmin = q
            if pmax is None or q > pmax:
                pmax = q
            if dmin is None or dist < dmin:
                dmin = dist
            if dmax is None or dist > dmax:
                dmax = dist
            a = asin((cam_z - z) / dist) if dist > 1e-9 else 0.0
            a_sum += a
            if a < lim_flat:
                a_flat += 1
            elif a >= lim_steep:
                a_steep += 1
        areas = []
        ca = self.grid.cell_area
        chosen = None if count is None else set(cam.areas or ())
        for name, idxs in self.grid.areas:
            if chosen is not None and name not in chosen:
                continue
            seen = sum(1 for k in idxs if eff[k] is not None)
            areas.append((name, (100.0 * seen / len(idxs)) if idxs else 0.0, seen * ca))
        st = {
            "areas": areas,
            "coverage": (100.0 * vis / n) if n else 0.0,
            "split": tuple(100.0 * v / n if n else 0.0 for v in (n_good, vis - n_good - n_poor, n_poor, blocked,
                                                                 n - vis - blocked)),
            "hall": count is None and not self.grid.zone_n and n * ca > HALL_AREA,      # hele zaal, niets gekozen
            "area": vis * ca,
            "blocked": (100.0 * blocked / n) if n else 0.0,
            "blocked_area": blocked * ca,
            "pxm_min": pmin,
            "pxm_max": pmax,
            "dist_min": dmin,
            "dist_max": dmax,
            "angle_avg": math.degrees(a_sum / vis) if vis else None,
            "angle_flat": 100.0 * a_flat / vis if vis else 0.0,
            "angle_steep": 100.0 * a_steep / vis if vis else 0.0,
        }
        for key, dist in (("near", dmin), ("far", dmax)):
            if dist is not None:
                st[key + "_w"] = 2.0 * dist * math.tan(math.radians(pc.hfov / 2.0)) if pc.hfov < 179 else None
                st[key + "_h"] = 2.0 * dist * math.tan(math.radians(pc.vfov / 2.0))
        hit = pc.axis_hit(plane_z)
        if hit is not None:
            sm = pc.sample(hit[0], hit[1], hit[2])
            st["aim"] = hit[:3]
            st["aim_dist"] = hit[3]
            st["angle_aim"] = view_angle(cam, *hit[:3])
            st["aim_pxm"] = None if sm is None else sm[2]
        else:
            st["aim"] = None
            st["aim_dist"] = None
            st["angle_aim"] = None
            st["aim_pxm"] = None
        st["height_above_target"] = cam.z - plane_z
        st["plane_z"] = plane_z
        return st


# ===========================================================================
#  GEDEELDE TEKENLOGICA (scherm en PDF)
# ===========================================================================

# Heatmapmodi: vaste sleutel + label (het label is alleen tekst, nooit de identiteit)
HEAT_MODES = [("selected", "Geselecteerde camera"), ("angle", "Inkijkhoek"), ("shared", "Gedeeld"), ("overlap", "Overlap"), ("off", "Uit")]
HEAT_MULTICAM = ("shared", "overlap")        # alleen met multicam aan
HEAT_SINGLE = ("selected", "angle")          # gaat over de gekozen camera (tracking area, knop daarvoor)
HEAT_LABEL = dict(HEAT_MODES)
HEAT_KEY = {label: key for key, label in HEAT_MODES}
COUNT_COLORS = ["#D5DBE3", "#9CC9F5", "#4A97E8", "#1C5FB8"]
GAP_COLOR = "#B3001B"
GAP_MIN_AREA = 1.0        # m²; kleinere gaten niet arceren
STAGE_FILL = "#E4E8EE"


def legend_items(mode, compact=False):
    """Legenda voor een heatmapmodus: [(kleur, tekst)] – voor scherm (compact) én PDF."""
    if mode == "off":
        return []
    if mode == "overlap":
        items = list(zip(COUNT_COLORS, [tx("lg_none"), tx("lg_one"), tx("lg_two"), tx("lg_three")]))
        if compact:
            items.append((None, tx("lg_usable_short", round(usable_min()))))
        return items
    if mode == "angle":
        items = [(None, tx("an_unit"))]
        hi = None
        for lo, name, col in ANGLE_CLASSES:
            rng = "≥%d" % lo if hi is None else "<%d" % hi if lo < 0 else "%d–%d" % (lo, hi)
            items.insert(1, (col, "%s %s" % (name, rng)))        # van plat naar steil
            hi = lo
        return items + [(COLOR_NOT_VISIBLE, tx("not_visible")), (COLOR_BLOCKED, tx("blocked"))]
    # kort: de eenheid één keer vooraan, niet alleen achter 'Slecht' (v0.031.1)
    items = [(None, "px/m:")] if compact else []
    prev = None
    ph = lambda v: int(round(v * PERSON_HEIGHT))     # persoon van 1,80 m in pixels
    for th, name, col in QUALITY_CLASSES:
        if prev is None:
            rng = "≥%d" % th if compact else ">= %d px/m, persoon >= %d px" % (th, ph(th))
        elif th == 0:
            rng = "<%d" % prev if compact else "< %d px/m, persoon < %d px" % (prev, ph(prev))
        else:
            rng = "%d–%d" % (th, prev) if compact else "%d – %d px/m, persoon %d – %d px" % (th, prev, ph(th), ph(prev))
        items.append((col, ("%s %s" if compact else "%s  (%s)") % (name, rng)))
        prev = th
    items.append((COLOR_NOT_VISIBLE, tx("not_visible")))
    items.append((COLOR_BLOCKED, tx("blocked")))
    if compact and mode == "shared":
        items.append((GAP_COLOR, tx("lg_gap_short")))
    if compact and own_thresholds():
        items.append((None, "(%s)" % tx("own_short").lower()))
    return items


def legend_person_text():
    """Tooltip bij de legenda: hoe lang een persoon van 1,80 m per kleur in beeld is (v0.027.1)."""
    lines = ["Persoon van 1,80 m in beeld:"]
    prev = None
    for th, name, _col in QUALITY_CLASSES:
        h = lambda v: int(round(v * PERSON_HEIGHT))
        if prev is None:
            lines.append("%s: %d px of meer" % (name, h(th)))
        elif th == 0:
            lines.append("%s: minder dan %d px" % (name, h(prev)))
        else:
            lines.append("%s: %d – %d px" % (name, h(th), h(prev)))
        prev = th
    lines.append("(px/m = pixels per meter op doelhoogte)")
    return "\n".join(lines)


def legend_angle_text():
    """Tooltip bij de legenda van de inkijkhoek (v0.032)."""
    return ("Hoek waaronder de camera op de vloer kijkt.\n0° = plat over het podium, 90° = recht van boven.\n"
            "Plat: lastiger te zien of iemand vooraan of achteraan staat.\n"
            "Steil: hoogte en houding van de persoon zijn lastiger te zien.")


def camera_glyph(cam, plane_z, res):
    """Wat er van een camera op de plattegrond staat (scherm én PDF), in wereldcoordinaten:
    beeldkader op het doelvlak, positie, kijkrichting (eenheidsvector in het vlak), kleur, naam."""
    pc = PosedCamera(cam, res)
    f = pc.fwd
    h = math.hypot(f[0], f[1]) or 1.0
    return {"footprint": pc.footprint(plane_z), "pos": (cam.x, cam.y), "dir": (f[0] / h, f[1] / h),
            "color": cam.color, "name": cam.name}


def heat_runs(grid, colors):
    """Aaneengesloten cellen met dezelfde kleur per rij -> [(x0, y0, x1, y1, kleur)] in meters."""
    rows = {}
    for (i, j, _x, _y, _z), col in zip(grid.cells, colors):
        rows.setdefault(j, []).append((i, col))
    runs = []
    g = grid.res
    for j, cells in rows.items():
        cells.sort()
        start_i, prev_i, col = cells[0][0], cells[0][0], cells[0][1]
        for i, c in cells[1:]:
            if i == prev_i + 1 and c == col:
                prev_i = i
                continue
            runs.append((grid.x0 + start_i * g, grid.y0 + j * g, grid.x0 + (prev_i + 1) * g, grid.y0 + (j + 1) * g, col))
            start_i, prev_i, col = i, i, c
        runs.append((grid.x0 + start_i * g, grid.y0 + j * g, grid.x0 + (prev_i + 1) * g, grid.y0 + (j + 1) * g, col))
    return runs


VIEW_OBST_FILL = "#566070"      # obstakel in het camerabeeld
LIGHT_CHAINS = 800              # zoveel (grootste) lijnen in het live camerabeeld tijdens slepen
LIGHT_POINTS = 12000            # en hooguit zoveel punten op die lijnen samen
KIND_COLOR = {"floor": "#1E9E5A", "obst": "#C2571A"}     # kleur van het lagenvenster: speelvlak / obstakels
FLOOR_WARN_AREA = 1000.0        # m²; groter gekozen speelvlak = waarschijnlijk de zaal gekozen
VIEW_LINE = "#C9D3DF"           # stagelijnen in het camerabeeld
VIEW_CTX_LINE = "#5E6B7C"       # context (zaal, rig) in het camerabeeld
PLAN_LINE = "#5B6675"           # speelvlak op de plattegrond
PLAN_CTX_LINE = "#C3CAD4"       # context (zaal, rig) op de plattegrond
PLAN_OBST_LINE = "#D08A5C"      # obstakels uit de DXF op de plattegrond
VIEW_OBST_LINE = "#A9B4C2"      # obstakellijnen in het camerabeeld
VIEW_BLOCKED_DOT = "#262D37"    # punt achter een obstakel


def _project_tri_px(pc, tri, sx, sy, w, h, out, depth=0):
    """Driehoek (wereld) -> geprojecteerde driehoeken in viewportpixels. Grote driehoeken en driehoeken
    die deels buiten het lensmodel vallen worden opgedeeld, zodat de lensvervorming klopt.
    Driehoeken die zeker buiten beeld liggen worden direct overgeslagen (scheelt veel rekenwerk)."""
    pr = [pc.project(*v) for v in tri]
    valid = [q for q in pr if q is not None]
    if len(valid) == 3:
        xs = [q[0] * sx for q in pr]
        ys = [q[1] * sy for q in pr]
        if max(xs) < 0 or min(xs) > w or max(ys) < 0 or min(ys) > h:
            # buiten beeld; alleen doorgaan als de driehoek groot is (kan om het beeld heen buigen)
            if depth >= 2 or _tri_angle(pc, tri) < 0.6:
                return
        elif depth >= 5 or max(max(xs) - min(xs), max(ys) - min(ys)) <= 40.0:
            out.append((xs[0], ys[0], xs[1], ys[1], xs[2], ys[2]))
            return
    elif depth >= 4:
        return
    elif not valid and (depth >= 1 or _tri_angle(pc, tri) < 0.6):
        return                                  # helemaal buiten het lensmodel en klein: weg
    a, b, c = tri
    ab = tuple((a[k] + b[k]) / 2.0 for k in range(3))
    bc = tuple((b[k] + c[k]) / 2.0 for k in range(3))
    ca = tuple((c[k] + a[k]) / 2.0 for k in range(3))
    for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)):
        _project_tri_px(pc, t, sx, sy, w, h, out, depth + 1)


def _tri_angle(pc, tri):
    """Grove hoekgrootte (rad) van een driehoek gezien vanuit de camera: langste rand / kortste afstand."""
    cx, cy, cz = pc.cam.x, pc.cam.y, pc.cam.z
    dmin = min(math.sqrt((v[0] - cx) ** 2 + (v[1] - cy) ** 2 + (v[2] - cz) ** 2) for v in tri)
    emax = max(math.sqrt(sum((tri[i][k] - tri[i - 1][k]) ** 2 for k in range(3))) for i in range(3))
    return emax / max(dmin, 1e-6)


def camera_view_geometry(stage, analysis, cam_index, w, h, context=True, dots=True):
    """Wat de camera ziet, in pixels van een w x h viewport (echte lensvervorming), in één keer.
    -> (dots [(x, y, kleur)], polylijnen speelvlak, polylijnen obstakels, obstakelvlakken [(x0,y0,x1,y1,x2,y2)],
        polylijnen context)"""
    return run_steps(camera_view_steps(stage, analysis, cam_index, w, h, context, dots=dots))


def run_steps(gen):
    """Een stappen-generator helemaal afwerken en de uitkomst teruggeven."""
    while True:
        try:
            next(gen)
        except StopIteration as stop:
            return stop.value


OP_PAD = 14        # px; rand rond de monitoren in de operator view
OP_GAP = 12        # px tussen twee monitoren
OP_HEAD = 22       # px voor de kop boven elke monitor


def operator_monitor_size(w, h, res, n, one):
    """Grootte van één monitor in de operator view -> (breedte, hoogte) in pixels. one=True: 1:1 (de beeldresolutie
    van Follow-Me, pixel-op-pixel); anders passend in w x h met n monitoren naast elkaar."""
    rw, rh = res
    if one:
        return rw, rh
    s = min((w - 2 * OP_PAD - OP_GAP * (n - 1)) / float(n * rw), (h - 2 * OP_PAD - OP_HEAD) / float(rh))
    s = max(s, 0.02)
    return max(16, int(rw * s)), max(9, int(rh * s))


def operator_image_steps(stage, analysis, idxs, w, h, context=True, dots=False):
    """Beelden van alle monitoren in de operator view (generator; returnwaarde = lijst PPM-bytes)."""
    out = []
    for i in idxs:
        out.append((yield from view_image_steps(stage, analysis, i, w, h, context, dots)))
    return out


def camera_box(w, h, res):
    """Grootste kader met de verhouding van de beeldresolutie (16:9) binnen w x h, gecentreerd
    -> (x, y, breedte, hoogte) in hele pixels."""
    rw, rh = res
    bw = min(w, int(h * rw / float(rh)))
    bh = min(h, int(bw * rh / float(rw)))
    bw = int(bh * rw / float(rh)) if bh < h else bw
    return (w - bw) // 2, (h - bh) // 2, max(bw, 16), max(bh, 9)


def view_image_steps(stage, analysis, cam_index, w, h, context=True, dots=True, angle=False):
    """Camerabeeld als PPM, in kleine stappen (generator; returnwaarde = PPM-bytes).
    dots=False: zonder de heatmap-punten (operator view: zoals de volgspotter het ziet)."""
    dots, polys, opolys, fills, cpolys = yield from camera_view_steps(stage, analysis, cam_index, w, h, context,
                                                                       dots=dots, angle=angle)
    buf = bytearray(_rgb(COL_VIEW_BG) * (w * h))
    fb = _rgb(VIEW_OBST_FILL)
    for k, t in enumerate(fills):
        if k % 2000 == 0:
            yield
        _fill_tri(buf, w, h, t, fb)
    for pl_list, col in ((cpolys, VIEW_CTX_LINE), (polys, VIEW_LINE), (opolys, VIEW_OBST_LINE)):
        cb = _rgb(col)
        for k in range(0, len(pl_list), 300):
            yield
            _draw_polylines(buf, w, h, pl_list[k:k + 300], cb)
    _draw_dots(buf, w, h, dots)
    return b"P6 %d %d 255\n" % (w, h) + bytes(buf)


def camera_view_steps(stage, analysis, cam_index, w, h, context=True, light=False, dots=True, angle=False):
    """Generatorversie van camera_view_geometry: levert af en toe None op (interface kan tussendoor
    werken); returnwaarde = (dots, polylijnen, obstakel-polylijnen, obstakelvlakken, context-polylijnen).
    light=True: alleen punten en lijnen van het speelvlak (live beeld tijdens slepen).
    angle=True: punten in de kleur van de inkijkhoek in plaats van px/m."""
    acol = analysis.angle_colors(cam_index) if angle else None
    pc = PosedCamera(analysis.cameras[cam_index], analysis.res)
    W, H = float(pc.W), float(pc.H)
    sx = w / W
    sy = h / H
    mask = analysis.masks[cam_index]
    cnt = analysis.counts[cam_index]
    want_dots = dots
    dots = []
    for idx, sm in enumerate(pc.sample_points(analysis.cells) if want_dots else ()):
        if sm is not None:
            if cnt is not None and not cnt[idx]:
                col = VIEW_OUT_DOT                                  # buiten de tracking area: klein en grijs
            else:
                col = VIEW_BLOCKED_DOT if (mask is not None and mask[idx]) else acol[idx] if acol else quality_color(sm[2])
            dots.append((sm[0] * sx, sm[1] * sy, col))
    lo_u, hi_u, lo_v, hi_v = -0.5 * W, 1.5 * W, -0.5 * H, 1.5 * H
    fov_half = math.atan(math.sqrt(pc.lens._limit)) if not pc.lens.fisheye else pc.lens._limit
    cx0, cy0, cz0 = pc.cam.x, pc.cam.y, pc.cam.z
    f0, f1, f2 = pc.fwd
    asin, acos, sqrt = math.asin, math.acos, math.sqrt

    def visible(sphere):
        (x, y, z), r = sphere
        dx, dy, dz = x - cx0, y - cy0, z - cz0
        dist = sqrt(dx * dx + dy * dy + dz * dz)
        if dist <= r:
            return True
        c = (dx * f0 + dy * f1 + dz * f2) / dist
        ang = acos(c if c < 1.0 else 1.0)
        return ang - asin(r / dist) <= fov_half + 0.02

    kernel = pc.lens.kernel
    (r0, r1, r2), (u0, u1, u2) = pc.right, pc.up
    fpx = pc.lens.fx * sx                     # brandpuntsafstand in viewportpixels

    def lines(chains, spheres=None):
        polys = []
        if spheres is not None:
            keep = []
            for ch, sp in zip(chains, spheres):
                if not visible(sp):
                    continue
                (x, y, z), r = sp
                dist = sqrt((x - cx0) ** 2 + (y - cy0) ** 2 + (z - cz0) ** 2)
                if dist > r and 2.0 * r / dist * fpx < 2.0:
                    continue                  # kleiner dan 2 pixels: niet zichtbaar
                keep.append(ch)
            chains = keep
        for ci, chain in enumerate(chains):
            if ci % 400 == 0:
                yield
            cur = []
            length = 0.0
            lx = ly = None
            for (x, y, z) in chain:
                dx = x - cx0
                dy = y - cy0
                dz = z - cz0
                k = kernel(dx * r0 + dy * r1 + dz * r2, dx * u0 + dy * u1 + dz * u2, dx * f0 + dy * f1 + dz * f2)
                if k is None or not (lo_u < k[0] < hi_u and lo_v < k[1] < hi_v):
                    # onzichtbaar kleine stukjes (< 3 px) niet tekenen: scheelt Tk-opdrachten
                    if len(cur) >= 4 and length >= 3.0:
                        polys.append(cur)
                    cur = []
                    length = 0.0
                    lx = ly = None
                    continue
                px = k[0] * sx
                py = k[1] * sy
                if lx is not None:
                    seg = abs(px - lx) + abs(py - ly)
                    if seg < 1.0:          # punten binnen 1 px samenvoegen
                        continue
                    length += seg
                cur.append(px)
                cur.append(py)
                lx, ly = px, py
            if len(cur) >= 4 and length >= 3.0:
                polys.append(cur)
        return polys

    if light:
        # live beeld: alleen de grootste lijnen (vorm van podium en tribunes herkenbaar, weinig rekenwerk)
        light_set = getattr(stage, "_light", None)
        if light_set is None:
            order = sorted(range(len(stage.view_spheres)), key=lambda k: -stage.view_spheres[k][1])[:LIGHT_CHAINS]
            total = sum(len(stage.view_chains[k]) for k in order)
            step = max(1, int(math.ceil(total / float(LIGHT_POINTS))))
            chains = []
            for k in sorted(order):
                ch = stage.view_chains[k]
                chains.append(ch[::step] + ([ch[-1]] if (len(ch) - 1) % step else []))
            light_set = stage._light = (chains, [stage.view_spheres[k] for k in sorted(order)])
        polys = yield from lines(light_set[0], light_set[1])
        return dots, polys, [], [], []
    polys = yield from lines(stage.view_chains, stage.view_spheres)
    ctx_polys = (yield from lines(stage.ctx_view_chains, stage.ctx_view_spheres)) if context else []
    obst_polys = yield from lines(stage.obst_view_chains, stage.obst_view_spheres)
    obst_polys += yield from lines([ch for o in analysis.obstacles
                                    for ch in subdivide_chains([[p, q] for p, q in o.edges()], 0.25)])
    fills = []
    if analysis.occ_sig is not None:
        for ti, t in enumerate(obstacle_triangles(stage, analysis.obstacles)):
            if ti % 500 == 0:
                yield
            if all(pc._to_cam(*v)[2] <= 0.0 for v in t) and not pc.lens.fisheye:
                continue                         # achter de camera
            _project_tri_px(pc, t, sx, sy, w, h, fills)
    return dots, polys, obst_polys, fills, ctx_polys


# ---------------------------------------------------------------------------
#  Aanzichten (voor / zij / camera-zij): orthografische projectie, gedeeld door scherm en PDF
# ---------------------------------------------------------------------------

VIEWS = [("top", "Boven"), ("front", "Voor"), ("side", "Zij"), ("camera", "Camera"), ("operator", "Operator")]
VIEW_LABEL = dict(VIEWS)
VIEW_KEY = {lab: k for k, lab in VIEWS}
ORTHO_LINE = "#9AA5B4"          # tekening in voor-/zijaanzicht
ORTHO_OBST = "#3D4756"          # obstakels in voor-/zijaanzicht
ORTHO_TARGET = "#1E9E5A"        # doelhoogte


def ortho_mapper(view, cam=None):
    """Wereld (x, y, z) -> (horizontaal, verticaal) in meters voor een aanzicht.
    front: vanuit de zaal (x, z); side: van opzij, zaal links en podium rechts (y, z);
    camside: in de kijkrichting van één camera (afstand langs de pan-richting, z)."""
    if view == "front":
        return lambda x, y, z: (x, z)
    if view == "side":
        return lambda x, y, z: (y, z)
    p = math.radians(cam.pan)
    fx, fy = math.sin(p), math.cos(p)
    cx, cy = cam.x, cam.y
    return lambda x, y, z: ((x - cx) * fx + (y - cy) * fy, z)


def camera_rays(cam, res, plane_z, max_dist=60.0):
    """Hoekpunten en midden van het beeld als stralen tot het doelvlak -> (hoeken [4 punten], midden)."""
    pc = PosedCamera(cam, res)
    out = []
    for u, v in ((0.0, 0.0), (pc.W, 0.0), (pc.W, pc.H), (0.0, pc.H), (pc.W / 2.0, pc.H / 2.0)):
        d = pc.ray(u, v)
        if d is None:
            d = pc.ray(pc.W / 2.0 + (u - pc.W / 2.0) * 0.9, pc.H / 2.0 + (v - pc.H / 2.0) * 0.9) or pc.fwd
        t = (plane_z - cam.z) / d[2] if abs(d[2]) > 1e-9 else -1.0
        if t <= 0 or t > max_dist:
            t = max_dist
        out.append((cam.x + d[0] * t, cam.y + d[1] * t, cam.z + d[2] * t))
    return out[:4], out[4]


def ortho_scene(stage, analysis, view, cam_index=None):
    """Alles voor een voor-/zij-/camera-zijaanzicht in meters (h, v):
    chains (tekening), obst_chains, boxes (handmatige obstakels als omtrek), cams (positie, kijkkegel),
    target (doelhoogte), floor (vloerhoogte), extent (h0, v0, h1, v1)."""
    cams_idx = list(range(len(analysis.cameras))) if cam_index is None else [cam_index]
    cam0 = analysis.cameras[cam_index] if cam_index is not None else None
    mp = ortho_mapper("camside" if view == "camside" else view, cam0)
    plane_z = analysis.plane_zs[cams_idx[0]] if cams_idx else analysis.plane_z
    cams = []
    for i in cams_idx:
        c = analysis.cameras[i]
        corners, mid = camera_rays(c, analysis.res, analysis.plane_zs[i])
        cams.append({"pos": mp(c.x, c.y, c.z), "color": c.color, "name": c.name,
                     "corners": [mp(*q) for q in corners], "mid": mp(*mid)})
    boxes = []
    for o in analysis.obstacles:
        pts = [mp(*v) for v in o.vertices()]
        hs = [q[0] for q in pts]
        vs = [q[1] for q in pts]
        boxes.append(((min(hs), min(vs), max(hs), max(vs)), o.name))
    # omvang: speelvlak + camera's + kegels
    x0, y0, x1, y1 = stage.area_bbox
    zf = stage.surface_z
    pts = [mp(x, y, zf) for x in (x0, x1) for y in (y0, y1)]
    for c in cams:
        pts.append(c["pos"])
        pts.extend(c["corners"])
    hs = [q[0] for q in pts]
    vs = [q[1] for q in pts] + [stage.zmin, plane_z + 1.0]
    h0, h1 = min(hs) - 2.0, max(hs) + 2.0
    v0, v1 = min(vs) - 1.0, max(vs) + 2.0
    return {"map": mp, "cams": cams, "boxes": boxes, "target": plane_z, "floor": zf,
            "extent": (h0, v0, h1, v1)}


def ortho_fit(extent, w, h, pad=24):
    """Schaal en oorsprong zodat het aanzicht in w x h pixels past -> functie (h, v) -> (px, py)."""
    h0, v0, h1, v1 = extent
    s = min((w - 2 * pad) / max(h1 - h0, 1e-6), (h - 2 * pad) / max(v1 - v0, 1e-6))
    ox = (w - (h1 - h0) * s) / 2.0 - h0 * s
    oy = (h + (v1 - v0) * s) / 2.0 + v0 * s
    return (lambda hh, vv: (ox + hh * s, oy - vv * s)), s


def ortho_lines_steps(chains, mp, to_px, w, h):
    """Tekeninglijnen van een aanzicht in pixels (generator; returnwaarde = polylijnen)."""
    polys = []
    for ci, chain in enumerate(chains):
        if ci % 1500 == 0:
            yield
        cur = []
        lx = ly = None
        for (x, y, z) in chain:
            hh, vv = mp(x, y, z)
            px, py = to_px(hh, vv)
            if lx is not None and abs(px - lx) + abs(py - ly) < 1.0:
                continue
            cur.append(px)
            cur.append(py)
            lx, ly = px, py
        if len(cur) >= 4:
            polys.append(cur)
    return polys


def ortho_image_steps(stage, analysis, view, w, h, cam_index=None, context=True):
    """Voor-/zijaanzicht als PPM-achtergrond (tekening + obstakels), in stappen.
    Returnwaarde: (ppm, scene, to_px). Camera's, kegels en teksten tekent de aanroeper zelf."""
    scene = ortho_scene(stage, analysis, view, cam_index)
    to_px, _s = ortho_fit(scene["extent"], w, h)
    mp = scene["map"]
    clines = (yield from ortho_lines_steps(stage.ctx_view_chains, mp, to_px, w, h)) if context else []
    lines = yield from ortho_lines_steps(stage.view_chains, mp, to_px, w, h)
    olines = yield from ortho_lines_steps(stage.obst_view_chains, mp, to_px, w, h)
    buf = bytearray(bytes(_rgb(THEME["plan_bg"])) * (w * h))
    for pl, col in ((clines, THEME["plan_ctx"]), (lines, THEME["ortho_line"]), (olines, THEME["plan_obst"])):
        cb = _rgb(col)
        for k in range(0, len(pl), 400):
            yield
            _draw_polylines(buf, w, h, pl[k:k + 400], cb)
    return b"P6 %d %d 255\n" % (w, h) + bytes(buf), scene, to_px


def region_outline(grid, flags):
    """Omtrek van de cellen met flag=True -> lijnstukken [(x0, y0, x1, y1)] in meters (samengevoegd)."""
    on = set()
    for (i, j, _x, _y, _z), f in zip(grid.cells, flags):
        if f:
            on.add((i, j))
    g = grid.res
    x0, y0 = grid.x0, grid.y0
    segs = []
    # horizontale randen (onder/boven), per rij samengevoegd
    for dj, off in ((-1, 0), (1, 1)):
        edges = sorted((j, i) for i, j in on if (i, j + dj) not in on)
        run = None
        for j, i in edges:
            if run is not None and run[0] == j and run[2] == i:
                run[2] = i + 1
                continue
            if run is not None:
                segs.append((x0 + run[1] * g, y0 + (run[0] + off) * g, x0 + run[2] * g, y0 + (run[0] + off) * g))
            run = [j, i, i + 1]
        if run is not None:
            segs.append((x0 + run[1] * g, y0 + (run[0] + off) * g, x0 + run[2] * g, y0 + (run[0] + off) * g))
    for di, off in ((-1, 0), (1, 1)):
        edges = sorted((i, j) for i, j in on if (i + di, j) not in on)
        run = None
        for i, j in edges:
            if run is not None and run[0] == i and run[2] == j:
                run[2] = j + 1
                continue
            if run is not None:
                segs.append((x0 + (run[0] + off) * g, y0 + run[1] * g, x0 + (run[0] + off) * g, y0 + run[2] * g))
            run = [i, j, j + 1]
        if run is not None:
            segs.append((x0 + (run[0] + off) * g, y0 + run[1] * g, x0 + (run[0] + off) * g, y0 + run[2] * g))
    return segs


def _rgb(col):
    col = col.lstrip("#")
    return bytes((int(col[0:2], 16), int(col[2:4], 16), int(col[4:6], 16)))


def _fill_tri(buf, w, h, t, cb):
    """Gevulde driehoek in een RGB-buffer (scanlines)."""
    x0, y0, x1, y1, x2, y2 = t
    pts = sorted(((y0, x0), (y1, x1), (y2, x2)))
    (ya, xa), (yb, xb), (yc, xc) = pts
    if yc - ya < 1e-9:
        return
    r0 = max(0, int(math.ceil(ya - 0.5)))
    r1 = min(h - 1, int(math.floor(yc - 0.5)))
    for r in range(r0, r1 + 1):
        yy = r + 0.5
        xl = xa + (xc - xa) * (yy - ya) / (yc - ya)
        if yy < yb:
            xr = xa + (xb - xa) * (yy - ya) / (yb - ya) if yb - ya > 1e-9 else xb
        else:
            xr = xb + (xc - xb) * (yy - yb) / (yc - yb) if yc - yb > 1e-9 else xb
        if xl > xr:
            xl, xr = xr, xl
        c0 = max(0, int(math.ceil(xl - 0.5)))
        c1 = min(w - 1, int(math.floor(xr - 0.5)))
        if c1 < c0:
            if 0 <= int(xl) < w:
                c0 = c1 = int(xl)
            else:
                continue
        o = (r * w + c0) * 3
        buf[o:o + (c1 - c0 + 1) * 3] = cb * (c1 - c0 + 1)


def _draw_polylines(buf, w, h, polys, cb):
    """Polylijnen (1 px) in een RGB- of RGBA-buffer (bytes per pixel = len(cb)); veel sneller dan duizenden
    canvaslijnen."""
    w1 = w - 1
    h1 = h - 1
    bpp = len(cb)
    for pl in polys:
        x0 = pl[0]
        y0 = pl[1]
        for i in range(2, len(pl), 2):
            x1 = pl[i]
            y1 = pl[i + 1]
            dx = x1 - x0
            dy = y1 - y0
            n = int(max(abs(dx), abs(dy))) + 1
            sx_ = dx / n
            sy_ = dy / n
            x = x0
            y = y0
            for _ in range(n + 1):
                xi = int(x)
                yi = int(y)
                if 0 <= xi <= w1 and 0 <= yi <= h1:
                    o = (yi * w + xi) * bpp
                    buf[o:o + bpp] = cb
                x += sx_
                y += sy_
            x0 = x1
            y0 = y1


def _chain_bboxes(stage, chains):
    """Omhullende rechthoek per polylijn (plattegrond), één keer per stage berekend."""
    cache = stage.__dict__.setdefault("_chain_bb", {})
    bbs = cache.get(id(chains))
    if bbs is None:
        bbs = cache[id(chains)] = [(min(p[0] for p in ch), min(p[1] for p in ch), max(p[0] for p in ch),
                                    max(p[1] for p in ch)) for ch in chains]
    return bbs


_NONZERO = bytes([0] + [255] * 255)
LINES_PAD_H = 240          # extra rijen onder het canvas in de lijnenlaag (canvas mag zoveel groeien zonder herrasteren)


class LinesLayer:
    """Tekeninglijnen van de plattegrond als laag over de heatmap, voor één beeld (schaal, oorsprong, maat).
    Per canvasrij met lijnen: (masker-invers, kleuren) als grote gehele getallen, zodat het mengen met een
    heatmaprij maar één bitbewerking is. Alleen opnieuw nodig na zoomen/pannen of Context aan/uit."""

    def __init__(self, stage, s, ox, oy, w, h, context=True):
        # sig zonder hoogte: de laag wordt hoger gemaakt dan het canvas (LINES_PAD_H), zodat een canvas dat
        # een paar pixels lager/hoger wordt (legenda, statusbalk) geen nieuwe rastering kost (v0.030)
        self.sig = (id(stage), round(s, 6), round(ox, 2), round(oy, 2), w, bool(context), THEME_KEY[0])
        h = h + LINES_PAD_H
        self.w, self.h = w, h
        buf = plan_lines_rgb(stage, s, ox, oy, w, h, context)
        stride = w * 3
        full = (1 << (stride * 8)) - 1
        rows = {}
        mv = memoryview(buf)
        for r in range(h):
            row = mv[r * stride:(r + 1) * stride].tobytes()
            if row.count(0) == stride:
                continue
            col = int.from_bytes(row, "big")
            mask = int.from_bytes(row.translate(_NONZERO), "big")
            rows[r] = (full ^ mask, col)
        self.rows = rows

    def fits(self, sig, h):
        """Hoort deze laag bij het beeld met kenmerk sig (zonder hoogte) en canvashoogte h?"""
        return self.sig == sig and h <= self.h

    def apply(self, row_bytes, canvas_y):
        """Heatmaprij (exact canvasbreed) met de lijnen van canvasrij canvas_y erover."""
        hit = self.rows.get(canvas_y)
        if hit is None:
            return row_bytes
        inv, col = hit
        return ((int.from_bytes(row_bytes, "big") & inv) | col).to_bytes(len(row_bytes), "big")


def plan_lines_rgb(stage, s, ox, oy, w, h, context=True):
    """Alle tekeninglijnen van de plattegrond in een RGB-buffer (zwart = geen lijn) voor het zichtbare deel van
    het canvas (schaal s, oorsprong ox/oy)."""
    buf = bytearray(w * h * 3)
    sets = [(stage.ctx_plan_chains, THEME["plan_ctx"])] if context else []      # schermkleuren (thema)
    sets += [(stage.plan_chains, THEME["plan_line"]), (stage.obst_plan_chains, THEME["plan_obst"])]
    vx0, vx1 = -ox / s, (w - ox) / s
    vy0, vy1 = (oy - h) / s, oy / s
    for chains, col in sets:
        polys = []
        for ch, (bx0, by0, bx1, by1) in zip(chains, _chain_bboxes(stage, chains)):
            if bx1 < vx0 or bx0 > vx1 or by1 < vy0 or by0 > vy1:
                continue                          # buiten beeld
            pl = []
            lx = ly = None
            for p in ch:
                px = ox + p[0] * s
                py = oy - p[1] * s
                if lx is not None and abs(px - lx) + abs(py - ly) < 1.0:
                    continue
                pl.append(px)
                pl.append(py)
                lx, ly = px, py
            if len(pl) >= 4:
                polys.append(pl)
        _draw_polylines(buf, w, h, polys, _rgb(col))
    return buf


def dots_ppm(dots, w, h, bg="#101820", fills=(), lines=()):
    """Achtergrond + obstakelvlakken + lijnen + gekleurde punten als één PPM-afbeelding.
    lines: [(polylijnen, kleur)]."""
    buf = bytearray(_rgb(bg) * (w * h))
    if fills:
        fb = _rgb(VIEW_OBST_FILL)
        for t in fills:
            _fill_tri(buf, w, h, t, fb)
    for polys, col in lines:
        _draw_polylines(buf, w, h, polys, _rgb(col))
    _draw_dots(buf, w, h, dots)
    return b"P6 %d %d 255\n" % (w, h) + bytes(buf)


def _draw_dots(buf, w, h, dots):
    colors = {}
    for x, y, col in dots:
        px = int(x)
        py = int(y)
        if px < -1 or px > w or py < -1 or py > h:
            continue
        cb = colors.get(col)
        if cb is None:
            cb = colors[col] = _rgb(col)
        if col == VIEW_OUT_DOT:                       # buiten de tracking area: één pixel
            if 0 <= px < w and 0 <= py < h:
                o = (py * w + px) * 3
                buf[o:o + 3] = cb
            continue
        x0 = max(0, px - 1)
        x1 = min(w, px + 2)
        if x0 >= x1:
            continue
        run = cb * (x1 - x0)
        n = len(run)
        for yy in (py - 1, py, py + 1):
            if 0 <= yy < h:
                o = (yy * w + x0) * 3
                buf[o:o + n] = run


def heat_image(grid, colors, s, ox, oy, w, h, hatch=None, lines=None):
    """Heatmap als één PPM-afbeelding, alleen het zichtbare deel van het canvas.
    lines (LinesLayer): de tekeninglijnen worden erin gemengd; het beeld is dan canvasgroot.
    -> (x, y, ppm) of None als er niets te tekenen is."""
    g = grid.res
    gx0, gy0, gnx, gny = grid.x0, grid.y0, grid.nx, grid.ny
    if lines is not None:
        X0, X1, Y0, Y1 = 0, w, 0, h
    else:
        X0 = max(0, int(math.floor(ox + gx0 * s)))
        X1 = min(w, int(math.ceil(ox + (gx0 + gnx * g) * s)))
        Y0 = max(0, int(math.floor(oy - (gy0 + gny * g) * s)))
        Y1 = min(h, int(math.ceil(oy - gy0 * s)))
    iw = X1 - X0
    ih = Y1 - Y0
    if iw < 1 or ih < 1:
        return None
    white = bytes(_rgb(THEME["plan_bg"]))          # achtergrond van de plattegrond (thema)
    rowcols = [None] * gny
    for (i, j, _x, _y, _z), col in zip(grid.cells, colors):
        row = rowcols[j]
        if row is None:
            row = rowcols[j] = [None] * gnx
        row[i] = col
    bounds = []
    for i in range(gnx + 1):
        b = int(round(ox + (gx0 + i * g) * s)) - X0
        bounds.append(0 if b < 0 else (iw if b > iw else b))
    rgb_cache = {}
    row_cache = {}
    blank = white * iw

    def row_bytes(j):
        rb = row_cache.get(j)
        if rb is not None:
            return rb
        row = rowcols[j]
        if row is None:
            rb = blank
        else:
            parts = []
            if bounds[0] > 0:
                parts.append(white * bounds[0])
            for i in range(gnx):
                n = bounds[i + 1] - bounds[i]
                if n <= 0:
                    continue
                c = row[i]
                if c is None:
                    parts.append(white * n)
                else:
                    cb = rgb_cache.get(c)
                    if cb is None:
                        cb = rgb_cache[c] = _rgb(c)
                    parts.append(cb * n)
            if bounds[gnx] < iw:
                parts.append(white * (iw - bounds[gnx]))
            rb = b"".join(parts)
        row_cache[j] = rb
        return rb

    spans = {}
    if hatch is not None:
        for (i, j, _x, _y, _z), hf in zip(grid.cells, hatch):
            if hf and bounds[i + 1] > bounds[i]:
                spans.setdefault(j, []).append((bounds[i], bounds[i + 1]))
    hb = _rgb(GAP_COLOR)
    nb = iw * 3
    full = (1 << (nb * 8)) - 1
    hb_int = int.from_bytes(hb * iw, "big")
    span_mask = {}                       # rasterrij j -> masker (0xFFFFFF per gearceerde pixel) als groot getal
    pat_mask = {}                        # schuif 0..7 -> masker van de schuine streep (2 van elke 8 pixels)

    def pattern(off):
        m = pat_mask.get(off)
        if m is None:
            on = b"\xff\xff\xff"
            px = bytearray(nb)
            for x in range(off % 8, iw, 8):
                px[x * 3:x * 3 + 3] = on
                if x + 1 < iw:
                    px[x * 3 + 3:x * 3 + 6] = on
            m = pat_mask[off] = int.from_bytes(px, "big")
        return m
    rows = []
    for py in range(ih):
        j = int(math.floor(((oy - (Y0 + py + 0.5)) / s - gy0) / g))
        rb = row_bytes(j) if 0 <= j < gny else blank
        sp = spans.get(j)
        if sp:
            # schuine arcering (2 van elke 8 pixels): de heatmapkleur blijft zichtbaar. Met maskers als grote
            # getallen: één bitbewerking per rij in plaats van een lus per pixel (v0.030)
            sm = span_mask.get(j)
            if sm is None:
                bb = bytearray(nb)
                for b0, b1 in sp:
                    bb[b0 * 3:b1 * 3] = b"\xff" * ((b1 - b0) * 3)
                sm = span_mask[j] = int.from_bytes(bb, "big")
            m = sm & pattern((-(py + Y0 + X0)) % 8)
            rb = ((int.from_bytes(rb, "big") & (full ^ m)) | (hb_int & m)).to_bytes(nb, "big")
        if lines is not None:
            rb = lines.apply(rb, Y0 + py)
        rows.append(rb)
    return X0, Y0, b"P6 %d %d 255\n" % (iw, ih) + b"".join(rows)


def _png_chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def no_heatmap_text(stage):
    """Uitleg als er geen heatmap over is: door Obstakel-keuzes, of omdat de gekozen lagen alleen lijnen hebben."""
    if stage.obst_layers or stage.obst_blocks:
        return ("Er is geen heatmap over: alle vloeren liggen op een laag of in een blok dat als Obstakel is "
                "gezet.\n\nOpen Wereld en zet alleen de objecten die het zicht blokkeren op Obstakel; "
                "het podium hoort bij Heatmap.")
    return ("Er is geen heatmap: in de gekozen DXF-lagen of -blokken staan geen vlakke vloeren, alleen lijnen "
            "(het podium is waarschijnlijk als lijnen of als 3D-solid getekend).\n\nTeken het podium als gebied "
            "(tabblad Gebieden, + Gebied) en zet 'Vloer reserve' op de hoogte van het podium.")


SMALL_HEAT_SHARE = 0.10   # heatmap kleiner dan 10 % van wat de gekozen lagen beslaan -> waarschuwen


def solids_text(bad, total):
    """Melding in Wereld als er 3D-solids niet gelezen zijn."""
    dots = lambda n: "{:,}".format(n).replace(",", ".")
    return "%s van de %s solids niet gelezen. Klik om te zien welke." % (dots(bad), dots(total))


def small_heatmap_text(stage):
    """Waarschuwing als de gekozen Heatmap-lagen/-blokken een groot vlak beslaan (lijnen), maar er bijna geen
    vlakke vloer in zit (het podium is dan als lijnen getekend). None = niets aan de hand."""
    xs, ys = [], []
    for ch in stage.plan_chains:
        for p in ch:
            xs.append(p[0])
            ys.append(p[1])
    if not xs:
        return None
    w, d = max(xs) - min(xs), max(ys) - min(ys)
    area = len(stage.grid) * stage.grid.cell_area
    if w * d < 50.0 or area >= SMALL_HEAT_SHARE * w * d:
        return None
    return ("De heatmap is maar %s m², terwijl de gekozen Heatmap-lagen/-blokken ongeveer %s x %s m beslaan.\n\n"
            "Het podium staat waarschijnlijk alleen als lijnen in de DXF (geen vlakke vloer). Teken het podium als "
            "gebied (tabblad Gebieden, + Gebied) en zet 'Vloer reserve' op de hoogte van het podium."
            % (fmt(area, 0), fmt(w, 0), fmt(d, 0)))


def big_heatmap_note(area):
    """Statusmelding bij een heatmap groter dan FLOOR_WARN_AREA."""
    return ("Let op: de heatmap is %s m² groot. Klopt dat? Zo niet, zet in Wereld alleen het "
            "podium op Heatmap." % "{:,}".format(int(round(area))).replace(",", "."))


def plan_extent(stage, cameras, margin=1.0, footprints=()):
    """Wat de plattegrond moet tonen: het speelvlak, de camera's en (PDF, v0.028.2) hun beeldkaders.
    Een beeldkader telt mee tot PLAN_FP_GROW x de maat van het speelvlak buiten het speelvlak (een camera die
    bijna horizontaal kijkt heeft een kader tot ver weg; dat hoeft niet helemaal in beeld)."""
    x0, y0, x1, y1 = stage.area_bbox
    for c in cameras:
        x0, y0 = min(x0, c.x), min(y0, c.y)
        x1, y1 = max(x1, c.x), max(y1, c.y)
    lx0, ly0, lx1, ly1 = plan_footprint_limit(stage)
    for pts in footprints:
        for x, y in pts:
            x, y = min(max(x, lx0), lx1), min(max(y, ly0), ly1)
            x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
    return x0 - margin, y0 - margin, x1 + margin, y1 + margin


PLAN_FP_GROW = 0.5


def plan_footprint_limit(stage):
    """Tot waar een beeldkader de plattegrond (PDF) groter mag maken -> (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = stage.area_bbox
    gx, gy = PLAN_FP_GROW * (x1 - x0), PLAN_FP_GROW * (y1 - y0)
    return x0 - gx, y0 - gy, x1 + gx, y1 + gy


def pdf_plan_cams(analysis, mode, only_cam=None):
    """Welke camera's een PDF-plattegrond tekent (zelfde keuze als _pdf_plan)."""
    if only_cam is not None:
        return [only_cam]
    if mode in HEAT_MULTICAM:
        return list(analysis.group)
    return list(range(len(analysis.cameras)))


def pdf_plan_extent(stage, analysis, cam_idx, show_cams=True):
    """Uitsnede van een PDF-plattegrond: speelvlak + camera's + hun beeldkaders (als die getekend worden)."""
    fps = [camera_glyph(analysis.cameras[i], analysis.plane_zs[i], analysis.res)["footprint"] for i in cam_idx] \
        if show_cams else ()
    return plan_extent(stage, [analysis.cameras[i] for i in cam_idx], 1.5, fps)


# ===========================================================================
#  PDF (pure Python)
# ===========================================================================

def _hex_rgb(col):
    col = col.lstrip("#")
    return int(col[0:2], 16) / 255.0, int(col[2:4], 16) / 255.0, int(col[4:6], 16) / 255.0


_PDF_SUBST = {"≥": ">=", "≤": "<=", "✓": "x"}


def _pdf_str(s):
    s = str(s)
    for k, v in _PDF_SUBST.items():
        s = s.replace(k, v)
    b = s.encode("cp1252", "replace")
    b = b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return b"(" + b + b")"


PDF_TEXT = "#1B1F24"         # tekst (wit papier, Graphite-accenten)
PDF_MUTED = "#677180"        # bijschriften
PDF_ACCENT = "#3A4048"       # accent: grijs (lijn onder de kop, kopregels van tabellen)
PDF_FILL = "#E6E9ED"         # kopregel van een tabel
PDF_ROW = "#F4F5F7"          # om-en-om regels
PDF_LINE = "#D8DCE1"         # randen
PDF_DARK = "#0E1012"         # donker vlak (operator view: monitorwand)
PDF_MARGIN = 28.0
PDF_FOOT_Y = 586.0           # basislijn van de voettekst (A4 liggend, 595 hoog)
PDF_CONTENT_BOTTOM = 572.0   # inhoud blijft hierboven (lijn van de voet op 576)

# Breedtes van Helvetica en Helvetica-Bold (Adobe AFM, 1/1000 em) voor tekens 32..126
_HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + [
    278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556,
    278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334,
    260, 334, 584]
_HELV_B = [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + [
    333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556,
    333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389,
    280, 389, 584]
_HELV_EXTRA = {"°": 400, "–": 556, "—": 1000, "•": 350, "×": 584, "…": 1000, "²": 333, "³": 333}
_HELV_ACCENT = str.maketrans("áàäâéèëêíìïîóòöôúùüûçñÁÀÄÂÉÈËÊÍÌÏÎÓÒÖÔÚÙÜÛÇÑ", "aaaaeeeeiiiioooouuuucnAAAAEEEEIIIIOOOOUUUUCN")


def _pdf_info_str(s):
    """Tekst voor de documentgegevens (titel, auteur): UTF-16 met BOM, zodat ook '–' en 'ë' goed staan."""
    return b"<FEFF" + str(s).encode("utf-16-be").hex().upper().encode("ascii") + b">"


def text_width(s, size, bold=False):
    """Breedte van een tekst in Helvetica (of -Bold) in punten."""
    s = str(s)
    for k, v in _PDF_SUBST.items():
        s = s.replace(k, v)
    tab = _HELV_B if bold else _HELV
    w = 0
    for ch in s.translate(_HELV_ACCENT):
        o = ord(ch)
        w += tab[o - 32] if 32 <= o <= 126 else _HELV_EXTRA.get(ch, 556)
    return w * size / 1000.0


def pdf_fit(s, size, maxw, bold=False):
    """Tekst inkorten met '…' tot hij in maxw punten past."""
    s = str(s)
    if text_width(s, size, bold) <= maxw:
        return s
    while s and text_width(s + "…", size, bold) > maxw:
        s = s[:-1]
    return s.rstrip() + "…"


def pdf_wrap(s, size, maxw, bold=False):
    """Tekst over regels verdelen (op woorden; harde regeleinden blijven) -> [regels]."""
    out = []
    for para in str(s).split("\n"):
        line = ""
        for word in para.split():
            test = (line + " " + word).strip()
            if line and text_width(test, size, bold) > maxw:
                out.append(line)
                line = word
            else:
                line = test
        out.append(line)
    return out


class PdfWriter:
    """Minimale PDF-schrijver: lijnen, vlakken, tekst. Oorsprong linksboven, punten (1/72 inch)."""

    def __init__(self):
        self.pages = []
        self.cur = None

    def new_page(self, w=842.0, h=595.0):
        self.cur = {"w": w, "h": h, "ops": []}
        self.pages.append(self.cur)

    def _o(self, s):
        self.cur["ops"].append(s if isinstance(s, bytes) else s.encode("ascii"))

    def _Y(self, y):
        return self.cur["h"] - y

    def fill_color(self, col):
        r, g, b = _hex_rgb(col)
        self._o("%.3f %.3f %.3f rg" % (r, g, b))

    def stroke_color(self, col):
        r, g, b = _hex_rgb(col)
        self._o("%.3f %.3f %.3f RG" % (r, g, b))

    def rect(self, x, y, w, h, fill=None, stroke=None, lw=0.5):
        if fill:
            self.fill_color(fill)
        if stroke:
            self.stroke_color(stroke)
            self._o("%.2f w" % lw)
        op = "B" if (fill and stroke) else ("f" if fill else "S")
        self._o("%.2f %.2f %.2f %.2f re %s" % (x, self._Y(y + h), w, h, op))

    def line(self, x1, y1, x2, y2, col="#000000", lw=0.5):
        self.stroke_color(col)
        self._o("%.2f w %.2f %.2f m %.2f %.2f l S" % (lw, x1, self._Y(y1), x2, self._Y(y2)))

    def polylines(self, polys, col="#000000", lw=0.3):
        """Polylijnen als vlakke lijsten [x1, y1, x2, y2, ...]."""
        if not polys:
            return
        self.stroke_color(col)
        self._o("%.2f w 1 J 1 j" % lw)
        parts = []
        for pl in polys:
            if len(pl) < 4:
                continue
            path = ["%.2f %.2f m" % (pl[0], self._Y(pl[1]))]
            for i in range(2, len(pl) - 1, 2):
                path.append("%.2f %.2f l" % (pl[i], self._Y(pl[i + 1])))
            parts.append(" ".join(path))
            if len(parts) >= 200:
                self._o(" ".join(parts) + " S")
                parts = []
        if parts:
            self._o(" ".join(parts) + " S")

    def polygon(self, pts, fill=None, stroke=None, lw=0.8, close=True, dash=None):
        if len(pts) < 2:
            return
        if fill:
            self.fill_color(fill)
        if stroke:
            self.stroke_color(stroke)
            self._o("%.2f w" % lw)
        if dash:
            self._o("[%s] 0 d" % " ".join(str(d) for d in dash))
        path = ["%.2f %.2f m" % (pts[0][0], self._Y(pts[0][1]))]
        for x, y in pts[1:]:
            path.append("%.2f %.2f l" % (x, self._Y(y)))
        if close:
            path.append("h")
        op = "B" if (fill and stroke) else ("f" if fill else "S")
        self._o(" ".join(path) + " " + op)
        if dash:
            self._o("[] 0 d")

    def circle(self, cx, cy, r, fill=None, stroke=None, lw=0.8):
        k = 0.5523 * r
        y = self._Y(cy)
        if fill:
            self.fill_color(fill)
        if stroke:
            self.stroke_color(stroke)
            self._o("%.2f w" % lw)
        self._o("%.2f %.2f m %.2f %.2f %.2f %.2f %.2f %.2f c %.2f %.2f %.2f %.2f %.2f %.2f c "
                "%.2f %.2f %.2f %.2f %.2f %.2f c %.2f %.2f %.2f %.2f %.2f %.2f c h %s" % (
                    cx + r, y,
                    cx + r, y + k, cx + k, y + r, cx, y + r,
                    cx - k, y + r, cx - r, y + k, cx - r, y,
                    cx - r, y - k, cx - k, y - r, cx, y - r,
                    cx + k, y - r, cx + r, y - k, cx + r, y,
                    "B" if (fill and stroke) else ("f" if fill else "S")))

    def rrect(self, x, y, w, h, r, fill=None, stroke=None, lw=0.8):
        """Rechthoek met afgeronde hoeken (straal r)."""
        r = max(0.0, min(r, w / 2.0, h / 2.0))
        k = 0.5523 * r
        if fill:
            self.fill_color(fill)
        if stroke:
            self.stroke_color(stroke)
            self._o("%.2f w 1 j" % lw)
        Y = self._Y
        x1, y1 = x + w, y + h
        self._o("%.2f %.2f m %.2f %.2f l %.2f %.2f %.2f %.2f %.2f %.2f c %.2f %.2f l %.2f %.2f %.2f %.2f %.2f %.2f c "
                "%.2f %.2f l %.2f %.2f %.2f %.2f %.2f %.2f c %.2f %.2f l %.2f %.2f %.2f %.2f %.2f %.2f c h %s" % (
                    x + r, Y(y), x1 - r, Y(y), x1 - r + k, Y(y), x1, Y(y + r - k), x1, Y(y + r),
                    x1, Y(y1 - r), x1, Y(y1 - r + k), x1 - r + k, Y(y1), x1 - r, Y(y1),
                    x + r, Y(y1), x + r - k, Y(y1), x, Y(y1 - r + k), x, Y(y1 - r),
                    x, Y(y + r), x, Y(y + r - k), x + r - k, Y(y), x + r, Y(y),
                    "B" if (fill and stroke) else ("f" if fill else "S")))

    def text(self, x, y, s, size=9.0, bold=False, col=PDF_TEXT, align="left"):
        if align != "left":
            tw = text_width(s, size, bold)
            x = x - tw if align == "right" else x - tw / 2.0
        self.fill_color(col)
        self._o(b"BT /" + (b"F2" if bold else b"F1") + (" %.2f Tf %.2f %.2f Td " % (size, x, self._Y(y))).encode("ascii")
                + _pdf_str(s) + b" Tj ET")

    def clip_begin(self, x, y, w, h):
        self._o("q %.2f %.2f %.2f %.2f re W n" % (x, self._Y(y + h), w, h))

    def clip_end(self):
        self._o("Q")

    def save(self, path, title="", author=""):
        objs = []

        def add(b):
            objs.append(b)
            return len(objs)

        cat_id = add(None)
        pages_id = add(None)
        f1 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        page_ids = []
        for pg in self.pages:
            raw = b"\n".join(pg["ops"])
            comp = zlib.compress(raw, 6)
            cid = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(comp) + comp + b"\nendstream")
            pid = add(("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] "
                       "/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> /Contents %d 0 R >>"
                       % (pages_id, pg["w"], pg["h"], f1, f2, cid)).encode("ascii"))
            page_ids.append(pid)
        objs[cat_id - 1] = ("<< /Type /Catalog /Pages %d 0 R >>" % pages_id).encode("ascii")
        objs[pages_id - 1] = ("<< /Type /Pages /Kids [%s] /Count %d >>"
                              % (" ".join("%d 0 R" % p for p in page_ids), len(page_ids))).encode("ascii")
        meta = b"<< /Producer " + _pdf_info_str(APP_NAME + " " + VERSION) + b" /Creator " + _pdf_info_str(CREDIT)
        if title:
            meta += b" /Title " + _pdf_info_str(title)
        if author:
            meta += b" /Author " + _pdf_info_str(author)
        info_id = add(meta + b" >>")
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for i, b in enumerate(objs):
            offsets.append(len(out))
            out += ("%d 0 obj\n" % (i + 1)).encode("ascii") + b + b"\nendobj\n"
        xref = len(out)
        out += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)).encode("ascii")
        for o in offsets:
            out += ("%010d 00000 n \n" % o).encode("ascii")
        out += ("trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
                % (len(objs) + 1, cat_id, info_id, xref)).encode("ascii")
        with open(path, "wb") as fh:
            fh.write(out)


OBST_FILL = "#AEB7C4"        # handmatig obstakel op de plattegrond
OBST_LINE = "#3D4756"        # obstakels (rand en DXF-lijnen) op de plattegrond


def _pdf_plan(pdf, box, stage, analysis, mode, sel, only_cam=None, show_cams=True):
    """Plattegrond met heatmap, stagelijnen, obstakels en camera's in rechthoek box=(x, y, w, h)."""
    bx, by, bw, bh = box
    cam_idx = pdf_plan_cams(analysis, mode, only_cam)
    x0, y0, x1, y1 = pdf_plan_extent(stage, analysis, cam_idx, show_cams)
    s = min(bw / (x1 - x0), bh / (y1 - y0))
    ox = bx + (bw - (x1 - x0) * s) / 2.0
    oy = by + (bh - (y1 - y0) * s) / 2.0

    def P(x, y):
        return ox + (x - x0) * s, oy + (y1 - y) * s

    pdf.rect(bx, by, bw, bh, fill="#FFFFFF", stroke=PDF_LINE, lw=0.6)
    pdf.clip_begin(bx, by, bw, bh)
    for rx0, ry0, rx1, ry1, col in heat_runs(analysis.grid, analysis.colors(mode, sel)):
        a = P(rx0, ry1)
        b = P(rx1, ry0)
        pdf.rect(a[0], a[1], b[0] - a[0] + 0.15, b[1] - a[1] + 0.15, fill=col)

    def chains_pl(chains):
        out = []
        for chain in chains:
            pl = []
            for p in chain:
                pl.extend(P(p[0], p[1]))
            out.append(pl)
        return out

    if getattr(pdf, "context", True):
        pdf.polylines(chains_pl(stage.ctx_plan_chains), PLAN_CTX_LINE, 0.2)
    pdf.polylines(chains_pl(stage.plan_chains), PLAN_LINE, 0.25)
    pdf.polylines(chains_pl(stage.obst_plan_chains), PLAN_OBST_LINE, 0.35)
    single = analysis.cameras[sel] if mode in HEAT_SINGLE and sel is not None else None
    if single is not None:                                      # rand van de tracking area en wat hij mist (v0.036)
        miss = analysis.missed(sel)
        if miss is not None:
            for rx0, ry0, rx1, ry1, col in heat_runs(analysis.grid, miss):
                if col:
                    a = P(rx0, ry1)
                    b = P(rx1, ry0)
                    _pdf_hatch(pdf, a[0], a[1], b[0] - a[0], b[1] - a[1], GAP_COLOR)
        rim = chains_pl(analysis.track_outline(sel))
        pdf.polylines(rim, "#FFFFFF", 3.2)
        pdf.polylines(rim, single.color, 1.6)
    for zn in getattr(pdf, "zones", ()):
        if single is not None and (not single.areas or zn.name in single.areas):      # hoort bij de tracking area
            pts = [P(x, y) for x, y in zn.corners()]
            pdf.polygon(pts, stroke="#FFFFFF", lw=3.4)
            pdf.polygon(pts, stroke=single.color, lw=1.8)
        else:
            pdf.polygon([P(x, y) for x, y in zn.corners()], stroke=KIND_COLOR["floor"], lw=1.0, dash=(4, 2))
        if zn.pdf_name:
            c = P(zn.x, zn.y)
            pdf.text(c[0], c[1] + 3, zn.name, 8.0, True, "#14703F", "center")
    for o in analysis.obstacles:
        pdf.polygon([P(x, y) for x, y in o.corners()], fill=OBST_FILL, stroke=OBST_LINE, lw=0.8)
        c = P(o.x, o.y)
        pdf.text(c[0], c[1] + 3, o.name, 6.5, False, PDF_TEXT, "center")
    if mode == "shared":
        gaps = analysis.gaps()
        for rx0, ry0, rx1, ry1, col in heat_runs(analysis.grid, ["g" if gp else "-" for gp in gaps]):
            if col == "g":
                a = P(rx0, ry1)
                b = P(rx1, ry0)
                _pdf_hatch(pdf, a[0], a[1], b[0] - a[0], b[1] - a[1], GAP_COLOR)
    if show_cams:
        for ci in cam_idx:
            cam = analysis.cameras[ci]
            g = camera_glyph(cam, analysis.plane_zs[ci], analysis.res)
            pdf.polygon([P(x, y) for x, y in g["footprint"]], stroke=g["color"], lw=1.1, dash=(4, 2))
            c = P(*g["pos"])
            dx, dy = g["dir"]
            pdf.line(c[0], c[1], c[0] + dx * 14, c[1] - dy * 14, g["color"], 1.6)
            pdf.circle(c[0], c[1], 5.4, fill=PDF_TEXT)
            pdf.circle(c[0], c[1], 4.4, fill="#FFFFFF")
            pdf.circle(c[0], c[1], 3.2, fill=g["color"])
            _pdf_tag(pdf, c[0] + 8, c[1] - 9, g["name"], 7.5, g["color"], "#FFFFFF", bold=True, where="right")
    people = []
    for p, infos in getattr(pdf, "persons", ()):
        seen = [infos[i] for i in cam_idx if i in infos and infos[i]["frame"] != "uit"]
        best = max(seen, key=lambda inf: inf["px"] or 0.0) if seen else (infos.get(cam_idx[0]) if cam_idx else None)
        people.append((p, best))
    if people:
        _pdf_persons_plan(pdf, P, s, people)
    pdf.clip_end()
    # schaalbalk
    m = 5.0 if (x1 - x0) > 20 else 2.0
    sx0, sy0 = bx + 10, by + bh - 12
    pdf.line(sx0, sy0, sx0 + m * s, sy0, PDF_TEXT, 1.2)
    pdf.line(sx0, sy0 - 3, sx0, sy0 + 3, PDF_TEXT, 1.0)
    pdf.line(sx0 + m * s, sy0 - 3, sx0 + m * s, sy0 + 3, PDF_TEXT, 1.0)
    pdf.text(sx0 + m * s + 5, sy0 + 3, tx("scale_m", m), 7.5)


def _pdf_ortho(pdf, box, stage, analysis, view, cam_index=None):
    """Voor-, zij- of camera-zijaanzicht als vectortekening in rechthoek box=(x, y, w, h)."""
    bx, by, bw, bh = box
    scene = ortho_scene(stage, analysis, view, cam_index)
    fit, _s = ortho_fit(scene["extent"], bw, bh, pad=12)

    def P(hh, vv):
        x, y = fit(hh, vv)
        return bx + x, by + y

    mp = scene["map"]
    pdf.rect(bx, by, bw, bh, fill="#FFFFFF", stroke=PDF_LINE, lw=0.6)
    pdf.clip_begin(bx, by, bw, bh)
    ctx = stage.ctx_view_chains if getattr(pdf, "context", True) else []
    for chains, col, lw in ((ctx, PLAN_CTX_LINE, 0.2), (stage.view_chains, ORTHO_LINE, 0.25),
                            (stage.obst_view_chains, PLAN_OBST_LINE, 0.35)):
        polys = []
        for chain in chains:
            pl = []
            lx = ly = None
            for (x, y, z) in chain:
                px, py = P(*mp(x, y, z))
                if lx is not None and abs(px - lx) + abs(py - ly) < 0.4:
                    continue
                pl.extend((px, py))
                lx, ly = px, py
            if len(pl) >= 4:
                polys.append(pl)
        pdf.polylines(polys, col, lw)
    for z, col, txt in ((scene["floor"], PDF_MUTED, tx("ortho_floor", fmt(scene["floor"], 2))),
                        (scene["target"], ORTHO_TARGET, tx("ortho_target", fmt(scene["target"], 2)))):
        _x, y = P(0.0, z)
        pdf.line(bx, y, bx + bw, y, col, 0.6)
        pdf.text(bx + 4, y - 2, txt, 6.5, True, col)
    for (h0, v0, h1, v1), name in scene["boxes"]:
        a = P(h0, v1)
        b = P(h1, v0)
        pdf.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], fill=OBST_FILL, stroke=OBST_LINE, lw=0.6)
    for c in scene["cams"]:
        p = P(*c["pos"])
        ends = [P(*q) for q in c["corners"]]
        for e in ends:
            pdf.polygon([p, e], stroke=c["color"], lw=0.6, close=False, dash=(3, 2))
        pdf.polygon(ends, stroke=c["color"], lw=1.1)
        m = P(*c["mid"])
        pdf.line(p[0], p[1], m[0], m[1], c["color"], 1.2)
        pdf.circle(p[0], p[1], 3.6, fill=c["color"], stroke="#FFFFFF", lw=0.8)
        pdf.text(p[0] + 6, p[1] - 5, c["name"], 7.5, True, c["color"])
    pdf.clip_end()


def _pdf_hatch(pdf, x, y, w, h, col, step=3.0, lw=0.5):
    """Schuine arcering in een rechthoek (de kleur eronder blijft zichtbaar)."""
    segs = []
    c = -h + (-(x + y)) % step                   # strepen lopen door van het ene vakje in het andere
    while c < w:
        vmin = max(0.0, -c)
        vmax = min(h, w - c)
        if vmin < vmax:
            segs.append([x + vmin + c, y + h - vmin, x + vmax + c, y + h - vmax])
        c += step
    pdf.polylines(segs, col, lw)


def _pdf_legend(pdf, x, y, mode, res_label, target_h, title=None, footnote=True, miss=False):
    pdf.text(x, y, title or tx("lg_title"), 9.5, True)
    y += 14
    for col, text in legend_items(mode):
        pdf.rect(x, y - 8, 12, 9, fill=col)
        pdf.text(x + 18, y, text, 8.5)
        y += 13
    if mode == "shared":
        pdf.rect(x, y - 8, 12, 9, fill="#FFFFFF", stroke=PDF_LINE, lw=0.4)
        _pdf_hatch(pdf, x, y - 8, 12, 9, GAP_COLOR, 2.5)
        pdf.text(x + 18, y, tx("lg_gap", round(usable_min())), 8.5)
        y += 13
    if miss:
        pdf.rect(x, y - 8, 12, 9, fill=COLOR_NOT_VISIBLE)
        _pdf_hatch(pdf, x, y - 8, 12, 9, GAP_COLOR, 2.5, 0.7)
        pdf.text(x + 18, y, tx("lg_miss"), 8.5)
        y += 13
    if mode == "overlap":
        pdf.text(x, y, tx("lg_usable", round(usable_min())), 7.5, False, PDF_MUTED)
        y += 10
    if own_thresholds() and mode != "angle":
        pdf.text(x, y, tx("own_short"), 7.5, True, PDF_MUTED)
        y += 10
    if not footnote:
        return y
    y += 4
    pdf.text(x, y, tx("lg_note1", fmt(target_h, 2, "m")), 7.5, False, PDF_MUTED)
    pdf.text(x, y + 10, tx("lg_note2", res_label), 7.5, False, PDF_MUTED)
    pdf.text(x, y + 20, tx("lg_note3"), 7.5, False, PDF_MUTED)
    return y + 30


PDF_PARTS = [("howto", "Hoe lees je dit"), ("setup", "Opstelling"), ("multicam", "Multicam"),
             ("cameras", "Camerapagina's"), ("fm", "Follow-Me-instellingen"), ("operator", "Operator view"),
             ("persons", "Personen")]
PDF_PART_KEYS = [k for k, _lab in PDF_PARTS]
INFO_KEYS = ("venue", "client", "showdate", "note")


def project_info(d=None):
    """Projectgegevens voor het voorblad en de kop (Show = de projectnaam staat apart) -> nette dict.
    revision = getal >= 1 (in de PDF als 'v3'); de rest is vrije tekst."""
    d = d if isinstance(d, dict) else {}
    out = {k: str(d.get(k, "") or "") for k in INFO_KEYS}
    try:
        out["revision"] = max(1, int(d.get("revision", 1)))
    except (TypeError, ValueError):
        out["revision"] = 1
    return out


def pdf_parts(d=None):
    """Welke onderdelen in de PDF komen -> {sleutel: bool}; ontbrekend = aan."""
    d = d if isinstance(d, dict) else {}
    return {k: bool(d.get(k, True)) for k in PDF_PART_KEYS}


def pdf_file_name(show, revision):
    """Voorgestelde bestandsnaam: '<Show> - Lensstudie v<N>.pdf' (tekens die Windows niet wil eruit)."""
    show = re.sub(r'[<>:"/\\|?*]', "", (show or "").strip()) or tx("pdf_doc")
    return "%s - %s %s.pdf" % (show, tx("pdf_doc"), tx("rev", revision))


def pdf_head_line(info):
    """Tweede regel van de kop: Venue · Klant · vN (lege velden weg)."""
    return "  •  ".join(v for v in (info.get("venue", "").strip(), info.get("client", "").strip(),
                                    tx("rev", info.get("revision", 1))) if v)


def _pdf_logo(pdf, x, y, size, line=PDF_TEXT, tile=None):
    """Het logo als vectortekening (camera met 3 x 3 punten), linksboven op (x, y), size x size punten."""
    k = size / 24.0
    lw = 1.9 * k
    for col, prim in logo_prims(line, tile):
        kind = prim[0]
        if kind == "rf":
            pdf.rrect(x + prim[1] * k, y + prim[2] * k, prim[3] * k, prim[4] * k, prim[5] * k, fill=col)
        elif kind == "r":
            pdf.rrect(x + prim[1] * k, y + prim[2] * k, prim[3] * k, prim[4] * k, prim[5] * k, stroke=col, lw=lw)
        elif kind == "pl":
            pts = [(x + px * k, y + py * k) for px, py in prim[1]]
            pdf._o("1 J 1 j")
            pdf.polygon(pts, stroke=col, lw=lw, close=False)
        elif kind == "d":
            pdf.circle(x + prim[1] * k, y + prim[2] * k, prim[3] * k, fill=col)


def _pdf_header(pdf, title, subtitle, show, info):
    """Kop van elke pagina behalve het voorblad: logo, titel + ondertitel links; Show en Venue · Klant · vN rechts."""
    w = pdf.cur["w"]
    _pdf_logo(pdf, PDF_MARGIN, 15, 24)
    right_w = 300.0
    pdf.text(PDF_MARGIN + 32, 30, pdf_fit(title, 15, w - 2 * PDF_MARGIN - 32 - right_w - 10, True), 15, True)
    pdf.text(PDF_MARGIN + 32, 44, pdf_fit(subtitle, 8.5, w - 2 * PDF_MARGIN - 32 - right_w - 10), 8.5, False,
             PDF_MUTED)
    pdf.text(w - PDF_MARGIN, 30, pdf_fit(show, 11, right_w, True), 11, True, PDF_TEXT, "right")
    pdf.text(w - PDF_MARGIN, 44, pdf_fit(pdf_head_line(info), 8.5, right_w), 8.5, False, PDF_MUTED, "right")
    pdf.line(PDF_MARGIN, 53, w - PDF_MARGIN, 53, PDF_ACCENT, 1.2)


def _pdf_footer(pdf, page_no, page_total, export_date):
    """Voet: maker · exportdatum · pagina x / y en programmaversie."""
    w = pdf.cur["w"]
    pdf.line(PDF_MARGIN, 576, w - PDF_MARGIN, 576, PDF_LINE, 0.6)
    pdf.text(PDF_MARGIN, PDF_FOOT_Y, CREDIT, 7.5, False, PDF_MUTED)
    pdf.text(w / 2.0, PDF_FOOT_Y, tx("ft_export", export_date), 7.5, False, PDF_MUTED, "center")
    pdf.text(w - PDF_MARGIN, PDF_FOOT_Y, "%s  •  %s %s" % (tx("page_of", page_no, page_total), APP_NAME, VERSION),
             7.5, False, PDF_MUTED, "right")


def _pdf_section(pdf, x, y, title, maxw):
    """Tussenkop met een korte grijze streep ervoor -> y onder de kop."""
    pdf.rect(x, y - 9, 3, 11, fill=PDF_ACCENT)
    pdf.text(x + 9, y, pdf_fit(title, 11, maxw - 9, True), 11, True)
    return y + 16


def _pdf_para(pdf, x, y, text, maxw, size=9.0, col=PDF_TEXT, bold=False):
    """Tekst over regels verdeeld -> y onder de laatste regel."""
    for line in pdf_wrap(text, size, maxw, bold):
        pdf.text(x, y, line, size, bold, col)
        y += size * 1.38
    return y


def _pdf_cover(pdf, show, info, author, export_date, analysis):
    """Voorblad: logo, 'Lensstudie', Show, de ingevulde projectgegevens, opmerking en wie het programma maakte."""
    w = pdf.cur["w"]
    x0 = 56.0
    pdf.rect(0, 0, w, 6, fill=PDF_ACCENT)
    _pdf_logo(pdf, x0, 60, 64)
    pdf.text(x0, 160, tx("pdf_doc").upper(), 12, True, PDF_MUTED)
    y = 196
    lines = pdf_wrap(show, 30, w - 2 * x0, True)[:2]
    for line in lines:
        pdf.text(x0, y, pdf_fit(line, 30, w - 2 * x0, True), 30, True)
        y += 36
    pdf.text(x0, y - 8, tx("subtitle_model", CAMERA_MODEL), 11, False, PDF_MUTED)
    y += 18
    pdf.line(x0, y, w - x0, y, PDF_LINE, 0.8)
    y += 26
    lenses = []
    for c in analysis.cameras:
        if c.lens not in lenses:
            lenses.append(c.lens)
    fields = [(tx("cv_venue"), info.get("venue", "")), (tx("cv_client"), info.get("client", "")),
              (tx("cv_date"), info.get("showdate", "")), (tx("cv_author"), author),
              (tx("cv_rev"), tx("rev", info.get("revision", 1))), (tx("cv_export"), export_date),
              (tx("cv_cams"), "%d  (%s)" % (len(analysis.cameras), ", ".join(lenses)) if analysis.cameras else "")]
    fields = [(k, str(v).strip()) for k, v in fields if str(v).strip()]
    colw = (w - 2 * x0) / 3.0
    for i, (lab, val) in enumerate(fields):
        cx = x0 + (i % 3) * colw
        cy = y + (i // 3) * 44
        pdf.text(cx, cy, lab, 8.5, False, PDF_MUTED)
        pdf.text(cx, cy + 16, pdf_fit(val, 12.5, colw - 14, True), 12.5, True)
    y += ((len(fields) + 2) // 3) * 44 + 6
    note = info.get("note", "").strip()
    if note:
        lines = pdf_wrap(note, 10, w - 2 * x0 - 28)
        lines = lines[:max(1, int((520 - y - 34) // 14))]
        bh = 30 + 14 * len(lines)
        pdf.rrect(x0, y, w - 2 * x0, bh, 6, fill=PDF_ROW)
        pdf.text(x0 + 14, y + 17, tx("cv_note"), 8.5, False, PDF_MUTED)
        yy = y + 32
        for line in lines:
            pdf.text(x0 + 14, yy, line, 10)
            yy += 14
    pdf.line(x0, 548, w - x0, 548, PDF_LINE, 0.8)
    pdf.text(x0, 566, "%s  •  %s" % (tx("cv_made", APP_NAME, VERSION), CREDIT), 9, False, PDF_MUTED)


def _pdf_howto(pdf, analysis, multi, with_fm):
    """Pagina 'Hoe lees je dit': px/m, kleuren met de grenzen van deze export, geblokkeerd, gat, multicam,
    camerabeeld, Follow-Me-instellingen en de vaste waarden van dit project."""
    lx, rx, cw = PDF_MARGIN, 440.0, 374.0
    y = _pdf_section(pdf, lx, 80, tx("hw_pxm_h"), cw)
    y = _pdf_para(pdf, lx, y, tx("hw_pxm1"), cw)
    y = _pdf_para(pdf, lx, y, tx("hw_pxm2"), cw)
    good = quality_thresholds()[0]
    ex = tx("hw_pxm_ex", fmt(good, 0), fmt(good, 0), fmt(good * PERSON_HEIGHT, 0))
    lines = pdf_wrap(ex, 9, cw - 20)
    pdf.rrect(lx, y - 2, cw, 10 + 12.4 * len(lines), 5, fill=PDF_ROW)
    yy = y + 10
    for line in lines:
        pdf.text(lx + 10, yy, line, 9, False, PDF_TEXT)
        yy += 12.4
    y = yy + 16
    y = _pdf_section(pdf, lx, y, tx("hw_col_h"), cw)
    for col, text in legend_items("selected"):
        pdf.rect(lx, y - 8, 14, 10, fill=col)
        pdf.text(lx + 22, y, pdf_fit(text, 8.8, cw - 22), 8.8)
        y += 14
    y = _pdf_para(pdf, lx, y + 1, tx("hw_own" if own_thresholds() else "hw_cal"), cw)
    y += 12
    y = _pdf_section(pdf, lx, y, tx("hw_blk_h"), cw)
    pdf.rect(lx, y - 8, 14, 10, fill=COLOR_BLOCKED)
    y = _pdf_para(pdf, lx + 22, y, tx("hw_blk1"), cw - 22)
    y = _pdf_section(pdf, lx, y + 12, tx("hw_miss_h"), cw)
    pdf.rect(lx, y - 8, 14, 10, fill=COLOR_NOT_VISIBLE)
    _pdf_hatch(pdf, lx, y - 8, 14, 10, GAP_COLOR, 2.5, 0.7)
    y = _pdf_para(pdf, lx + 22, y, tx("hw_miss1"), cw - 22)
    y += 12
    y = _pdf_section(pdf, lx, y, tx("an_name"), cw)
    y = _pdf_para(pdf, lx, y, tx("hw_angle"), cw)
    # rechterkolom
    y = _pdf_section(pdf, rx, 80, tx("hw_cam_h"), cw)
    for k in ("hw_cam1", "hw_cam2", "hw_cam3", "hw_cam4"):
        y = _pdf_para(pdf, rx, y, tx(k), cw)
    y += 12
    if multi:
        y = _pdf_section(pdf, rx, y, tx("hw_mc_h"), cw)
        y = _pdf_para(pdf, rx, y, tx("hw_mc1"), cw)
        y = _pdf_para(pdf, rx, y, tx("hw_mc2"), cw)
        y += 6
        pdf.rect(rx, y - 8, 14, 10, fill="#FFFFFF", stroke=PDF_LINE, lw=0.4)
        _pdf_hatch(pdf, rx, y - 8, 14, 10, GAP_COLOR, 2.5)
        pdf.text(rx + 22, y, tx("hw_gap_h"), 9, True)
        y = _pdf_para(pdf, rx + 22, y + 13, tx("hw_gap1", round(usable_min())), cw - 22)
        y += 12
    if any(c is not None for c in analysis.counts):            # een camera heeft een eigen tracking area
        y = _pdf_section(pdf, rx, y, tx("hw_ta_h"), cw)
        pdf.rect(rx, y - 8, 14, 10, fill=ta_legend_color())
        y = _pdf_para(pdf, rx + 22, y, tx("hw_ta1"), cw - 22)
        y += 12
    if with_fm:
        y = _pdf_section(pdf, rx, y, tx("hw_fm_h"), cw)
        y = _pdf_para(pdf, rx, y, tx("hw_fm1"), cw)
        y += 12
    y = _pdf_section(pdf, rx, y, tx("hw_prj_h"), cw)
    rows = [(tx("hw_prj_model"), CAMERA_MODEL),
            (tx("hw_prj_target"), tx("hw_prj_target_v", fmt(analysis.target_h, 2, "m"))),
            (tx("hw_prj_res"), analysis.res_label),
            (tx("hw_prj_grid"), fmt(analysis.grid.res if analysis.grid is not None else GRID_RES, 2, "m"))]
    if multi:
        rows.append((tx("hw_prj_overlap"), "%s px/m" % fmt(analysis.overlap_min, 0)))
    for i, (k, v) in enumerate(rows):
        if i % 2 == 0:
            pdf.rect(rx - 4, y - 10, cw + 4, 14, fill=PDF_ROW)
        pdf.text(rx, y, k, 8.5, False, PDF_MUTED)
        pdf.text(rx + 150, y, pdf_fit(v, 8.5, cw - 150, True), 8.5, True)
        y += 14


def fm_values(cam):
    """De waarden voor Follow-Me van één camera -> dict (positie, rotatie, beeldhoek zonder vervorming, Mirror/Flip)."""
    cam = fm_camera(cam)                                    # nulpunt van Follow-Me (v0.034)
    rx, ry, rz = pose_to_fm(cam)
    hf, vf = fm_fov(cam.lens_obj())
    return {"x": cam.x, "y": cam.y, "z": cam.z, "rx": rx, "ry": ry, "rz": rz, "hfov": hf, "vfov": vf,
            "mirror": bool(cam.flip), "flip": bool(cam.flip), "lens": cam.lens}


def camera_summary(cam, st):
    """Wat de camerapagina van de PDF toont (v0.028.1: kort, voor de klant) -> dict:
      split  (goed, matig, slecht, geblokkeerd, niet in beeld) in %: de balk Dekking (v0.035)
      tiles  [(label, waarde)]                 Px/m, Persoon 1,80 m
      rows   [(label, waarde)]                 Camera, Lens, Ophanghoogte, Afstand, Inkijkhoek, Geblokkeerd
      areas  [(naam, %, m²)]                   in beeld per gebied, gebieden met 0 % weg; leeg bij één gebied
      total  (%, m²)
      marks  {label: kleur}                    kleurstip vóór de waarde van die regel (inkijkhoek, v0.032)
      fm     [(label, waarde)]                 Follow-Me: Position, Rotation, hFov + Mirror/Flip"""
    pmin, pmax = st.get("pxm_min"), st.get("pxm_max")
    aim = st.get("angle_aim")
    tiles = [(tx("cp_t_pxm"), "%s – %s" % (fmt(pmin, 0), fmt(pmax, 0))),
             (tx("cp_t_person"), tx("range_px", fmt(person_px(pmin), 0), fmt(person_px(pmax), 0)))]
    rows = [(tx("v_camera"), CAMERA_MODEL), (tx("v_lens"), cam.lens_obj().name)] + \
        ([(tx("ta"), ", ".join(cam.areas))] if cam.areas else []) + [
        (tx("cp_mount"), fmt(cam.z, 2, "m")),
        (tx("cp_dist"), "%s – %s" % (fmt(st.get("dist_min"), 1), fmt(st.get("dist_max"), 1, "m"))),
        (tx("an_name"), "–" if aim is None else tx("an_val", fmt(aim, 1, "°"), angle_class(aim)[0].lower())),
        (tx("v_blocked"), "%s  (%s)" % (fmt(st.get("blocked", 0.0), 1, "%"), fmt(st.get("blocked_area", 0.0), 0, "m²")))]
    areas = st.get("areas", [])
    areas = [(n, pct, m2) for n, pct, m2 in areas if pct and pct > 0.0] if len(areas) > 1 else []
    v = fm_values(cam)
    onoff = lambda b: tx("on") if b else tx("off")
    fm = [(tx("cp_fm_pos"), "%s / %s / %s" % (fmt(v["x"], 2), fmt(v["y"], 2), fmt(v["z"], 2))),
          (tx("cp_fm_rot"), "%s / %s / %s" % (fmt(v["rx"], 2), fmt(v["ry"], 2), fmt(v["rz"], 2))),
          (tx("cp_fm_misc"), "%s  •  %s / %s" % (fmt(v["hfov"], 2, "°"), onoff(v["mirror"]), onoff(v["flip"])))]
    return {"split": st["split"], "miss": miss_text(st["split"], st["hall"]), "tiles": tiles, "rows": rows, "areas": areas, "total": (st.get("coverage"), st.get("area")), "fm": fm,
            "marks": {} if aim is None else {tx("an_name"): angle_class(aim)[1]}}


def _pdf_tiles(pdf, x, y, split, tiles, width, miss=""):
    """Dekking als één balk met één regel eronder (v0.035), en daaronder twee kerncijfers naast elkaar -> y eronder."""
    gap, th = 8.0, 46.0
    pdf.rrect(x, y, width, th, 5, fill=PDF_ROW)
    pdf.text(x + 12, y + 13, tx("cp_t_cover"), 7.5, False, PDF_MUTED)
    bx, bw = x + 12, width - 24
    if miss:                                     # voorop en in het rood (v0.036)
        pdf.text(x + width - 12, y + 13, miss, 10.0, True, GAP_COLOR, "right")
    for name, v, _t, col in split_parts(split):
        w = bw * v / 100.0
        pdf.rect(bx, y + 18, w, 8, fill=col)
        if miss and name in (tx("sp_blocked"), tx("sp_out")):
            _pdf_hatch(pdf, bx, y + 18, w, 8, GAP_COLOR, 2.5, 0.7)
        bx += w
    text = split_text(split)
    size = next((z for z in (9.5, 9.0, 8.5, 8.0, 7.5, 7.0) if text_width(text, z, True) <= bw), 6.5)
    pdf.text(x + 12, y + 38, pdf_fit(text, size, bw, True), size, True)
    y += th + gap
    tw = (width - gap) / 2.0
    for k, (lab, val) in enumerate(tiles):
        tx0 = x + k * (tw + gap)
        pdf.rrect(tx0, y, tw, th, 5, fill=PDF_ROW)
        pdf.text(tx0 + 12, y + 15, pdf_fit(lab, 7.5, tw - 18), 7.5, False, PDF_MUTED)
        pdf.text(tx0 + 12, y + 36, pdf_fit(val, 15, tw - 18, True), 15, True)
    return y + th


def ta_legend_color(bg="#FFFFFF"):
    """Kleurblokje 'Buiten tracking area' in de legenda: de kleur 'Goed', vaag."""
    return _mix(QUALITY_CLASSES[0][2], bg, 1.0 - TRACK_FADE)


def _pdf_legend_line(pdf, x, y, maxw, ta=False, miss=False):
    """Legenda op één regel (zoals onder de plattegrond op het scherm): kleurblokje + korte tekst.
    ta = ook 'Buiten tracking area', miss = ook 'Mist (gearceerd)'."""
    items = list(legend_items("selected", compact=True))
    if ta:
        items.append((ta_legend_color(), tx("ta_out")))
    if miss:
        items.append((GAP_COLOR, tx("lg_miss")))
    for size in (7.5, 7.0, 6.5, 6.0):
        need = sum((9 if c else 0) + text_width(t, size) + 10 for c, t in items)
        if need <= maxw:
            break
    for col, text in items:
        if col:
            if col == GAP_COLOR:
                pdf.rect(x, y - 6.5, 7, 7, fill=COLOR_NOT_VISIBLE)
                _pdf_hatch(pdf, x, y - 6.5, 7, 7, GAP_COLOR, 2.5, 0.7)
            else:
                pdf.rect(x, y - 6.5, 7, 7, fill=col)
            x += 9
        pdf.text(x, y, text, size, False, PDF_TEXT)
        x += text_width(text, size) + 10


def _pdf_fm_sheet(pdf, analysis):
    """Eén tabel met de Follow-Me-waarden van alle camera's."""
    onoff = lambda b: tx("on") if b else tx("off")
    cols = [(tx("col_camera"), 128, "l"), (tx("col_lens"), 52, "l"), (tx("fm_xp"), 62, "r"), (tx("fm_yp"), 62, "r"),
            (tx("fm_zp"), 62, "r"), (tx("fm_xr"), 62, "r"), (tx("fm_yr"), 62, "r"), (tx("fm_zr"), 62, "r"),
            (tx("fm_hfov"), 56, "r"), (tx("fm_vfov"), 56, "r"), (tx("fm_mirror"), 60, "c"), (tx("fm_flip"), 60, "c")]
    x = PDF_MARGIN
    ty = 84
    total_w = sum(c[1] for c in cols)
    pdf.rect(x, ty - 13, total_w, 19, fill=PDF_ACCENT)
    cx = x
    for lab, cw, al in cols:
        ax = cx + 6 if al == "l" else (cx + cw - 6 if al == "r" else cx + cw / 2.0)
        pdf.text(ax, ty, lab, 8.5, True, "#FFFFFF", {"l": "left", "r": "right", "c": "center"}[al])
        cx += cw
    y = ty + 20
    for i, cam in enumerate(analysis.cameras):
        if y > PDF_CONTENT_BOTTOM - 60:
            break
        v = fm_values(cam)
        if i % 2 == 0:
            pdf.rect(x, y - 12, total_w, 18, fill=PDF_ROW)
        vals = [cam.name, cam.lens, fmt(v["x"], 2), fmt(v["y"], 2), fmt(v["z"], 2), fmt(v["rx"], 2),
                fmt(v["ry"], 2), fmt(v["rz"], 2), fmt(v["hfov"], 2, "°"), fmt(v["vfov"], 2, "°"),
                onoff(v["mirror"]), onoff(v["flip"])]
        cx = x
        for k, ((_lab, cw, al), val) in enumerate(zip(cols, vals)):
            if k == 0:
                pdf.circle(cx + 9, y - 3, 3.2, fill=cam.color)
                pdf.text(cx + 17, y, pdf_fit(val, 9, cw - 20, True), 9, True)
            else:
                ax = cx + 6 if al == "l" else (cx + cw - 6 if al == "r" else cx + cw / 2.0)
                pdf.text(ax, y, val, 9, k >= 2, PDF_TEXT, {"l": "left", "r": "right", "c": "center"}[al])
            cx += cw
        y += 18
    pdf.line(x, y - 6, x + total_w, y - 6, PDF_LINE, 0.6)
    y += 14
    for k in ("fm_note1", "fm_note2"):
        pdf.text(x, y, tx(k), 8.5, False, PDF_MUTED)
        y += 13
    pdf.text(x, y, "%s: %s" % (tx("hw_prj_res"), analysis.res_label), 8.5, False, PDF_MUTED)


PERSON_TAG_BG = "#FFFFFF"     # label van een persoon: wit met donkere tekst (v0.028.3)
PERSON_TAG_FG = "#1B1F24"
PERSON_HALO = "#FFFFFF"       # witte omlijning om het poppetje


def tag_box(x, y, text, size, bold=True, where="above", shift=0.0):
    """Plek van een naambordje -> (x0, y0, x1, y1). shift = zoveel punten verder van het punt af (ontwijken)."""
    tw = text_width(text, size, bold)
    pad, h = 3.0, size + 4.0
    if where == "above":
        x0, y1 = x - tw / 2.0 - pad, y - 4.0 - shift
        y0 = y1 - h
    else:
        x0, y0 = x, y - h / 2.0 + shift
        y1 = y0 + h
    return x0, y0, x0 + tw + 2 * pad, y1


def place_tags(items, size, where="above", bold=True, gap=1.5):
    """Naambordjes zo plaatsen dat ze elkaar niet raken: schuif een bordje steeds een regel verder (omhoog bij
    'above', omlaag bij 'right') tot het vrij staat. items = [(x, y, tekst)] -> [(x, y, tekst, shift)]."""
    placed, out = [], []
    for x, y, text in items:
        shift = 0.0
        for _k in range(12):
            b = tag_box(x, y, text, size, bold, where, shift)
            if not any(b[0] < q[2] + gap and q[0] < b[2] + gap and b[1] < q[3] + gap and q[1] < b[3] + gap
                       for q in placed):
                break
            shift += size + 4.0 + gap
        placed.append(b)
        out.append((x, y, text, shift))
    return out


def _pdf_tag(pdf, x, y, text, size, fill, col, bold=True, where="above", edge=None, shift=0.0, part="all"):
    """Naambordje: afgeronde rechthoek met tekst. where='above': gecentreerd boven (x, y) met een pijltje naar het
    punt; where='right': rechts naast het punt, verticaal gecentreerd. Verschoven (shift) = met een lijntje naar het
    punt. -> (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = tag_box(x, y, text, size, bold, where, shift)
    h = y1 - y0
    if part in ("all", "line"):                    # eerst alle lijntjes, dan alle bordjes: geen lijn door een bordje
        if where == "above" and shift:
            pdf.line(x, y, x, y1, edge or fill, 0.6)
        elif shift:
            pdf.line(x - 2.0, y, x0, (y0 + y1) / 2.0, edge or fill, 0.6)
    if part == "line":
        return x0, y0, x1, y1
    if where == "above":
        pdf.polygon([(x - 3.0, y1 - 0.5), (x + 3.0, y1 - 0.5), (x, y1 + 3.5 if shift else y)], fill=fill)
    pdf.rrect(x0, y0, x1 - x0, h, min(3.0, h / 2.0), fill=fill, stroke=edge, lw=0.5)
    pdf.text(x0 + 3.0, y0 + h - 2.0 - size * 0.18, text, size, bold, col)
    return x0, y0, x1, y1


def _pdf_persons_view(pdf, pc, people, vx, vy, vw, vh, small=False):
    """Personen als figuur in een camerabeeld (people = [(persoon, z0, info)]), met naam en lengte in pixels."""
    sx, sy = vw / float(pc.W), vh / float(pc.H)
    pdf.clip_begin(vx, vy, vw, vh)
    labels = []
    for p, z0, info in people:
        polys = person_polys_camera(p, z0, pc, sx, sy, vx, vy, info)
        vis = []
        for flat, col in polys:
            xs, ys = flat[0::2], flat[1::2]
            if max(xs) < vx or min(xs) > vx + vw or max(ys) < vy or min(ys) > vy + vh:
                continue
            vis.append((list(zip(xs, ys)), col))
        for pts, _col in vis:                                   # witte omlijning (v0.028.3): springt eruit
            pdf.polygon(pts, stroke=PERSON_HALO, lw=1.6)
        for pts, col in vis:
            pdf.polygon(pts, fill=col, stroke=_shade(col, 0.55), lw=0.25)
        top = pc.project(p.x, p.y, z0 + p.h)
        if vis and top is not None:
            labels.append((vx + top[0] * sx, vy + top[1] * sy - 2, "%s  %s" % (p.name, person_label(info, short=True))))
    size = 5.5 if small else 6.5
    spots = place_tags(sorted(labels, key=lambda t: -t[1]), size)
    for part in ("line", "box"):
        for x, y, txt, shift in spots:
            _pdf_tag(pdf, x, y, txt, size, PERSON_TAG_BG, PERSON_TAG_FG, bold=True, edge=PERSON_EDGE, shift=shift,
                     part=part)
    pdf.clip_end()


def _pdf_persons_plan(pdf, P, s, people):
    """Personen op een plattegrond: rondje in de kwaliteitskleur, kijkrichting, naam en lengte in pixels.
    people = [(persoon, info of None)]."""
    tags = []
    for p, info in people:
        c = P(p.x, p.y)
        r = max(3.5, PERSON_R * s)
        col = PERSON_OUT if info is None else (PERSON_HIDDEN if info["state"] == "verborgen" else info["color"])
        _ex, ey = shape_axes(p)
        tip = (c[0] + ey[0] * r * 2.6, c[1] - ey[1] * r * 2.6)
        pdf.line(c[0], c[1], tip[0], tip[1], PERSON_HALO, 2.6)
        pdf.line(c[0], c[1], tip[0], tip[1], PERSON_EDGE, 1.1)
        pdf.circle(c[0], c[1], r + 1.2, fill=PERSON_HALO)
        pdf.circle(c[0], c[1], r, fill=col, stroke=PERSON_EDGE, lw=0.8)
        txt = p.name if info is None else "%s  %s" % (p.name, person_label(info, short=True))
        tags.append((c[0] + r + 3.0, c[1], txt))
    spots = place_tags(sorted(tags, key=lambda t: t[1]), 6.5, "right")
    for part in ("line", "box"):
        for x, y, txt, shift in spots:
            _pdf_tag(pdf, x, y, txt, 6.5, PERSON_TAG_BG, PERSON_TAG_FG, bold=True, where="right", edge=PERSON_EDGE,
                     shift=shift, part=part)


def person_px(pxm):
    return pxm * PERSON_HEIGHT if pxm else None


def camera_value_rows(cam, st, analysis):
    lens = cam.lens_obj()
    rows = [
        (tx("v_camera"), CAMERA_MODEL),
        (tx("v_lens"), lens.name),
        (tx("v_profile"), tx("v_profile_val", tx("v_fisheye") if lens.fisheye else tx("v_calib"),
                                                fmt(lens.calib_error, 2))),
        (tx("v_fov"), "%s x %s" % (fmt(lens.hfov, 1, "°"), fmt(lens.vfov, 1, "°"))),
        (tx("v_res"), analysis.res_label),
        (tx("v_flip"), tx("yes") if cam.flip else tx("no")),
        (tx("v_pos"), "%s / %s / %s m" % (fmt(cam.x, 2), fmt(cam.y, 2), fmt(cam.z, 2))),
        (tx("v_ptr"), "%s / %s / %s" % (fmt(cam.pan, 1, "°"), fmt(cam.tilt, 1, "°"), fmt(cam.roll, 1, "°"))),
        (tx("v_height"), fmt(st.get("height_above_target"), 2, "m")),
    ]
    if st.get("aim") is not None:
        ax, ay, _az = st["aim"]
        rows.append((tx("v_aim"), "X %s  Y %s m" % (fmt(ax, 2), fmt(ay, 2))))
        rows.append((tx("v_aim_dist"), fmt(st.get("aim_dist"), 1, "m")))
        d = st.get("aim_dist")
        if d:
            bw = 2 * d * math.tan(math.radians(lens.hfov / 2.0))
            bh = 2 * d * math.tan(math.radians(lens.vfov / 2.0))
            rows.append((tx("v_aim_img"), "%s x %s m" % (fmt(bw, 1), fmt(bh, 1))))
        rows.append((tx("v_aim_pxm"), fmt(st.get("aim_pxm"), 0)))
    else:
        rows.append((tx("v_aim_none"), tx("v_aim_none_val")))
    rows += [
    ]
    areas = st.get("areas", [])
    if len(areas) > 1:
        for name, pct, m2 in areas:
            rows.append((tx("v_cover_area", name), "%s  (%s)" % (fmt(pct, 1, "%"), fmt(m2, 0, "m²"))))
        rows.append((tx("v_cover_total"), "%s  (%s)" % (fmt(st["coverage"], 1, "%"), fmt(st["area"], 0, "m²"))))
    else:
        rows.append((tx("v_cover"), "%s  (%s)" % (fmt(st["coverage"], 1, "%"), fmt(st["area"], 0, "m²"))))
    rows += [
        (tx("v_blocked"), "%s  (%s)" % (fmt(st.get("blocked", 0.0), 1, "%"),
                                                    fmt(st.get("blocked_area", 0.0), 0, "m²"))),
        (tx("v_near"), fmt(st.get("dist_min"), 1, "m")),
        (tx("v_far"), fmt(st.get("dist_max"), 1, "m")),
        (tx("v_near_img"), "%s x %s m" % (fmt(st.get("near_w"), 1), fmt(st.get("near_h"), 1))),
        (tx("v_far_img"), "%s x %s m" % (fmt(st.get("far_w"), 1), fmt(st.get("far_h"), 1))),
        (tx("v_pxm"), "%s – %s" % (fmt(st.get("pxm_min"), 0), fmt(st.get("pxm_max"), 0))),
        (tx("v_person"), tx("range_px", fmt(person_px(st.get("pxm_min")), 0),
                            fmt(person_px(st.get("pxm_max")), 0))),
    ]
    if st.get("pxm_min") is not None:
        rows.append((tx("v_worst"), quality_name(st["pxm_min"])))
    return rows


def camera_more_rows(cam, st, analysis):
    """Onder 'Meer gegevens' in Waarden (v0.032): wat niet al in de blokken of in Eigenschappen staat."""
    keep = {tx(k) for k in ("v_camera", "v_profile", "v_fov", "v_res", "v_height", "v_aim", "v_aim_dist", "v_aim_img",
                            "v_aim_none", "v_near", "v_far", "v_near_img", "v_far_img")}
    return [r for r in camera_value_rows(cam, st, analysis) if r[0] in keep]


def multicam_table(analysis):
    """Camera's van de multicam-groep naast elkaar (scherm én PDF) -> (kolomkoppen, rijen, totalen)."""
    cams = [analysis.cameras[i] for i in analysis.group]
    heads = [c.name for c in cams]
    rows = []

    def row(label, fn):
        rows.append((label, [fn(i) for i in analysis.group]))

    row(tx("v_lens"), lambda i: analysis.cameras[i].lens)
    row(tx("mc_xyz"), lambda i: "%s / %s / %s" % (fmt(analysis.cameras[i].x, 1), fmt(analysis.cameras[i].y, 1),
                                                     fmt(analysis.cameras[i].z, 1)))
    row(tx("col_pantilt"), lambda i: "%s / %s" % (fmt(analysis.cameras[i].pan, 0, "°"), fmt(analysis.cameras[i].tilt, 0, "°")))
    row(tx("col_cover"), lambda i: cover_short(analysis.stats[i]["split"], analysis.stats[i]["hall"]))
    row(tx("blocked"), lambda i: fmt(analysis.stats[i].get("blocked", 0.0), 0, "%"))
    row(tx("mc_pxm"), lambda i: "%s – %s" % (fmt(analysis.stats[i].get("pxm_min"), 0),
                                                 fmt(analysis.stats[i].get("pxm_max"), 0)))
    row(tx("v_far"), lambda i: fmt(analysis.stats[i].get("dist_max"), 1, "m"))
    gs = analysis.group_stats or {}
    thr = round(analysis.overlap_min)
    totals = [
        (tx("mc_shared_row", thr),
         "%s  (%s)" % (fmt(gs.get("shared"), 1, "%"), fmt(gs.get("shared_area"), 0, "m²"))),
        (tx("mc_overlap_row"), "%s  (%s)" % (fmt(gs.get("overlap"), 1, "%"), fmt(gs.get("overlap_area"), 0, "m²"))),
        (tx("mc_gap_row"), "%s  (%s)" % (fmt(gs.get("gap"), 1, "%"), fmt(gs.get("gap_area"), 0, "m²"))),
    ]
    if len(gs.get("areas", [])) > 1:
        for name, pct in gs["areas"]:
            totals.append((tx("mc_shared_area", name), fmt(pct, 1, "%")))
    return heads, rows, totals


def overview_mode(analysis):
    """Heatmap op het overzicht: multicam -> gedeeld, één camera -> die camera, anders alleen posities."""
    if analysis.multicam and analysis.group:
        return "shared"
    if len(analysis.cameras) == 1:
        return "selected"
    return "off"


def _pdf_camera_view(pdf, stage, analysis, ci, vx, vy, vw, vh, dots=True, people=None):
    """Camerabeeld (donker, met lensvervorming) in rechthoek vx, vy, vw, vh. dots=False: zonder heatmap-punten
    (operator view). people = [(persoon, z0, info)]: personen als figuur erin."""
    pdf.rect(vx, vy, vw, vh, fill="#101820")
    dts, polys, opolys, fills, cpolys = camera_view_geometry(stage, analysis, ci, vw, vh,
                                                              getattr(pdf, "context", True), dots=dots)
    pdf.clip_begin(vx, vy, vw, vh)
    for t in fills:
        pdf.polygon([(vx + t[0], vy + t[1]), (vx + t[2], vy + t[3]), (vx + t[4], vy + t[5])], fill=VIEW_OBST_FILL)
    for px, py, col in dts:
        r = 0.7 if col == VIEW_OUT_DOT else 1.4                  # buiten de tracking area: klein
        pdf.rect(vx + px - r, vy + py - r, 2 * r, 2 * r, fill=col)
    shift = lambda pls: [[vx + v if k % 2 == 0 else vy + v for k, v in enumerate(pl)] for pl in pls]
    pdf.polylines(shift(cpolys), VIEW_CTX_LINE, 0.25)
    pdf.polylines(shift(polys), "#E8EDF3", 0.35)
    pdf.polylines(shift(opolys), "#A9B4C2", 0.45)
    pdf.clip_end()
    if people:
        _pdf_persons_view(pdf, PosedCamera(analysis.cameras[ci], analysis.res), people, vx, vy, vw, vh,
                          small=vw < 300)
    arm = max(4.0, min(8.0, vh / 40.0))
    pdf.line(vx + vw / 2 - arm, vy + vh / 2, vx + vw / 2 + arm, vy + vh / 2, "#FFFFFF", 0.6)
    pdf.line(vx + vw / 2, vy + vh / 2 - arm, vx + vw / 2, vy + vh / 2 + arm, "#FFFFFF", 0.6)


def _pdf_operator(pdf, stage, analysis, idxs, people_by_cam):
    """Operator view: de monitoren van idxs naast elkaar op een donkere wand (Passend, zonder heatmap-punten)."""
    x0, y0, w, h = PDF_MARGIN, 64.0, 842.0 - 2 * PDF_MARGIN, PDF_CONTENT_BOTTOM - 64.0
    pdf.rrect(x0, y0, w, h, 6, fill=PDF_DARK)
    n = max(1, len(idxs))
    pad, gap, head = 16.0, 12.0, 16.0
    rw, rh = analysis.res
    best = None
    for cols in ([n] if n <= 3 else range(2, n + 1)):          # tot 3 monitoren altijd naast elkaar
        rows = (n + cols - 1) // cols
        mw = min((w - 2 * pad - gap * (cols - 1)) / cols,
                 ((h - 2 * pad - (rows - 1) * gap) / rows - head) * rw / float(rh))
        if best is None or mw > best[0]:
            best = (mw, cols, rows)
    mw, cols, rows = best
    mh = mw * rh / float(rw)
    tot_w = cols * mw + (cols - 1) * gap
    tot_h = rows * (mh + head) + (rows - 1) * gap
    bx = x0 + (w - tot_w) / 2.0
    by = y0 + (h - tot_h) / 2.0
    for k, ci in enumerate(idxs):
        cam = analysis.cameras[ci]
        vx = bx + (k % cols) * (mw + gap)
        vy = by + (k // cols) * (mh + head + gap) + head
        pdf.text(vx, vy - 5, pdf_fit(tx("op_mon", k + 1, cam.name, cam.lens), 8.5, mw, True), 8.5, True, "#FFFFFF")
        _pdf_camera_view(pdf, stage, analysis, ci, vx, vy, mw, mh, dots=False, people=people_by_cam.get(ci))
        pdf.rect(vx, vy, mw, mh, stroke="#3A4656", lw=0.6)


def _pdf_value_table(pdf, x, y, rows, width, step, label_w=132, marks=None):
    """Waardenlijst (label grijs, waarde vet) met om-en-om regels -> y onder de lijst. marks: {label: kleur} geeft
    een kleurstip vóór de waarde."""
    size = 8.0 if step >= 13 else 7.2
    for i, (k, v) in enumerate(rows):
        if k is None:
            y += step * 0.5
            continue
        if i % 2 == 0:
            pdf.rect(x - 4, y - step + 5, width, step, fill=PDF_ROW)
        pdf.text(x, y, pdf_fit(k, size, label_w - 4), size, False, PDF_MUTED)
        dx = 0.0
        if marks and k in marks:
            pdf.rrect(x + label_w, y - 6.2, 6.5, 6.5, 3.2, fill=marks[k])
            dx = 10.0
        pdf.text(x + label_w + dx, y, pdf_fit(v, size, width - label_w - 6 - dx, True), size, True)
        y += step
    return y


def _pdf_person_table(pdf, x, y, people, width, max_rows):
    """Tabel personen op een camerapagina: naam, lengte, px in beeld, zicht -> y onder de tabel."""
    cols = [(tx("ps_name"), 0.0), (tx("ps_len"), 0.36), (tx("ps_px"), 0.52), (tx("ps_state"), 0.68)]
    pdf.rect(x - 4, y - 10, width, 14, fill=PDF_FILL)
    for lab, f in cols:
        pdf.text(x + f * width, y, lab, 7.5, True)
    y += 13
    shown = people[:max_rows]
    for i, (p, _z0, info) in enumerate(shown):
        if i % 2 == 1:
            pdf.rect(x - 4, y - 9, width, 12, fill=PDF_ROW)
        px = "–" if info["px"] is None or info["frame"] == "uit" else "%d px" % round(info["px"])
        vals = [p.name, fmt(p.h, 2, "m"), px, info["state"]]
        pdf.circle(x - 0.5, y - 2.6, 2.2, fill=PERSON_HIDDEN if info["state"] == "verborgen" else info["color"])
        for k, ((_lab, f), v) in enumerate(zip(cols, vals)):
            nxt = cols[k + 1][1] if k + 1 < len(cols) else 1.0
            pdf.text(x + f * width + (4 if k == 0 else 0), y, pdf_fit(v, 7.2, (nxt - f) * width - 6, k == 2), 7.2,
                     k == 2)
        y += 12
    if len(people) > len(shown):
        pdf.text(x, y, tx("ps_more", len(people) - len(shown)), 7.2, False, PDF_MUTED)
        y += 12
    return y


def export_pdf(path, project, stage, analysis, context=True, zones=(), info=None, parts=None, persons=(),
               author="", occ=None, export_date=None):
    """Het PDF-pakket: voorblad, (hoe lees je dit), overzicht, (opstelling), (multicam), (per camera),
    (Follow-Me-instellingen), (operator view). De analyse moet compleet zijn.
    project = Show (projectnaam); info = projectgegevens (project_info); parts = onderdelen aan/uit (pdf_parts);
    persons = [(persoon, z0)] (staan op de vloer z0); occ = OccIndex voor hun zichtlijn (None = zelf maken).
    context: zaal en rig meetekenen. zones: gebieden met omtrek (en naam als pdf_name) op de plattegronden.
    -> lijst met paginatitels (in volgorde)."""
    info = project_info(info)
    parts = pdf_parts(parts)
    show = (project or "").strip() or tx("pdf_doc")
    export_date = export_date or datetime.date.today().strftime("%d-%m-%Y")
    pdf = PdfWriter()
    pdf.context = context
    pdf.zones = list(zones)
    multi = analysis.multicam and len(analysis.group) > 0
    n_cam = len(analysis.cameras)
    # personen: per camera hoe ze in beeld komen
    persons = list(persons) if parts["persons"] else []
    if persons and occ is None and obstacle_signature(stage, analysis.obstacles) is not None:
        occ = OccIndex(occluder_triangles(stage, analysis.obstacles))
    pinfo = {}
    for pi, (p, z0) in enumerate(persons):
        for ci, cam in enumerate(analysis.cameras):
            pinfo[(pi, ci)] = person_in_camera(p, z0, cam, analysis.res, occ)
    people_by_cam = {ci: [(p, z0, pinfo[(pi, ci)]) for pi, (p, z0) in enumerate(persons)] for ci in range(n_cam)}
    pdf.persons = [(p, {ci: pinfo[(pi, ci)] for ci in range(n_cam)}) for pi, (p, _z0) in enumerate(persons)]

    def page_overview():
        om = overview_mode(analysis)
        _pdf_plan(pdf, (28, 64, 520, 440), stage, analysis, om, 0 if om == "selected" else None)
        x = 566
        if om == "off":
            pdf.text(x, 74, tx("ov_setup"), 9.5, True)
            pdf.text(x, 88, tx("ov_setup1"), 8.0, False, PDF_MUTED)
            pdf.text(x, 98, tx("ov_setup2"), 8.0, False, PDF_MUTED)
            y = 116
        else:
            y = _pdf_legend(pdf, x, 74, om, analysis.res_label, analysis.target_h,
                            miss=om == "selected" and analysis.missed(0) is not None)
        if analysis.obstacles or stage.obst_tris:
            nb = len(analysis.obstacles)
            pdf.text(x, y + 4, tx("ov_obst", tx("n_block" if nb == 1 else "n_blocks", nb),
                                  len(stage.obst_layers) + len(stage.obst_blocks)), 8.0)
            y += 14
        if multi:
            gs = analysis.group_stats
            pdf.text(x, y + 6, tx("ov_shared", fmt(gs["shared"], 1, "%")), 9.5, True)
        ty = 520
        cols = [(28, tx("col_camera")), (150, tx("col_lens")), (215, tx("col_hv")), (300, tx("col_pos")),
                (445, tx("col_pantilt")), (530, tx("col_cover")), (600, tx("col_pxm")), (700, tx("col_person"))]
        pdf.rect(28, ty - 12, 786, 16, fill=PDF_FILL)
        for cx, lab in cols:
            pdf.text(cx + 4, ty, lab, 8.0, True)
        yy = ty + 14
        for ci, cam in enumerate(analysis.cameras):
            if yy > PDF_CONTENT_BOTTOM - 2:
                break
            st = analysis.stats[ci]
            lens = cam.lens_obj()
            vals = [cam.name, lens.name,
                    "%s x %s" % (fmt(lens.hfov, 0, "°"), fmt(lens.vfov, 0, "°")),
                    "%s / %s / %s" % (fmt(cam.x, 1), fmt(cam.y, 1), fmt(cam.z, 1)),
                    "%s / %s" % (fmt(cam.pan, 0, "°"), fmt(cam.tilt, 0, "°")),
                    cover_short(st["split"], st["hall"]),
                    "%s – %s" % (fmt(st.get("pxm_min"), 0), fmt(st.get("pxm_max"), 0)),
                    tx("range_px", fmt(person_px(st.get("pxm_min")), 0), fmt(person_px(st.get("pxm_max")), 0))]
            pdf.circle(31, yy - 3, 3, fill=cam.color)
            miss = miss_text(st["split"], st["hall"])
            for (cx, _), v in zip(cols, vals):
                red = bool(miss) and v == miss
                pdf.text(cx + (10 if cx == 28 else 4), yy, pdf_fit(v, 8.0, 110, cx == 28) if cx == 28 else v, 8.0,
                         cx == 28 or red, GAP_COLOR if red else PDF_TEXT)
            yy += 12

    def page_setup():
        pdf.text(28, 70, tx("st_front"), 9.5, True)
        _pdf_ortho(pdf, (28, 76, 386, 230), stage, analysis, "front")
        pdf.text(428, 70, tx("st_side"), 9.5, True)
        _pdf_ortho(pdf, (428, 76, 386, 230), stage, analysis, "side")
        pdf.text(28, 330, tx("st_top"), 9.5, True)
        _pdf_plan(pdf, (28, 336, 786, 232), stage, analysis, "off", None)

    def page_multicam():
        pdf.text(28, 70, tx("mc_shared"), 9.5, True)
        _pdf_plan(pdf, (28, 76, 380, 250), stage, analysis, "shared", None)
        pdf.text(434, 70, tx("mc_overlap"), 9.5, True)
        _pdf_plan(pdf, (434, 76, 380, 250), stage, analysis, "overlap", None)
        heads, rows, totals = multicam_table(analysis)
        ty = 352
        colw = min(130.0, 440.0 / max(1, len(heads)))
        pdf.rect(28, ty - 12, 560, 16, fill=PDF_FILL)
        pdf.text(32, ty, tx("col_camera"), 8.0, True)
        for k, (hname, i) in enumerate(zip(heads, analysis.group)):
            pdf.circle(150 + k * colw, ty - 3, 3, fill=analysis.cameras[i].color)
            pdf.text(156 + k * colw, ty, pdf_fit(hname, 8.0, colw - 10, True), 8.0, True)
        ty += 15
        for r, (label, vals) in enumerate(rows):
            if r % 2 == 0:
                pdf.rect(28, ty - 10, 560, 14, fill=PDF_ROW)
            pdf.text(32, ty, label, 8.0, False, PDF_MUTED)
            for k, v in enumerate(vals):
                pdf.text(150 + k * colw, ty, pdf_fit(v, 8.0, colw - 4, True), 8.0, True)
            ty += 14
        ty += 10
        pdf.text(28, ty, tx("mc_group"), 9.5, True)
        ty += 14
        for label, v in totals:
            if ty > PDF_CONTENT_BOTTOM - 2:
                break
            pdf.text(32, ty, pdf_fit(label, 8.0, 222), 8.0, False, PDF_MUTED)
            pdf.text(260, ty, v, 8.0, True)
            ty += 14
        y = _pdf_legend(pdf, 620, 344, "shared", analysis.res_label, analysis.target_h, tx("lg_shared"),
                        footnote=False)
        y = _pdf_legend(pdf, 620, y + 6, "overlap", analysis.res_label, analysis.target_h, tx("lg_overlap"))
        if not all(analysis.counted):                         # plekken die geen enkele camera telt
            pdf.rect(620, y - 4, 12, 9, fill=ta_legend_color())
            pdf.text(638, y + 4, tx("ta_out"), 8.5)

    def page_camera(ci):
        cam = analysis.cameras[ci]
        vw, vh = 480.0, 270.0
        vx, vy = 28.0, 76.0
        pdf.text(vx, vy - 6, tx("cp_view"), 9.5, True)
        _pdf_camera_view(pdf, stage, analysis, ci, vx, vy, vw, vh, people=people_by_cam.get(ci))
        pdf.text(vx, 366, tx("cp_plan"), 9.5, True)
        _pdf_plan(pdf, (vx, 372, 236, 184), stage, analysis, "selected", ci, ci)
        pdf.text(vx + 244, 366, tx("cp_side"), 9.5, True)
        _pdf_ortho(pdf, (vx + 244, 372, 236, 184), stage, analysis, "camside", ci)
        _pdf_legend_line(pdf, vx, 568, 480, ta=analysis.counts[ci] is not None,
                         miss=analysis.missed(ci) is not None)
        x, w = 530.0, 284.0
        sm = camera_summary(cam, analysis.stats[ci])
        y = _pdf_tiles(pdf, x, 64, sm["split"], sm["tiles"], w, sm["miss"]) + 16
        people = people_by_cam.get(ci) or []
        y = _pdf_value_table(pdf, x + 4, y, sm["rows"], w, 14.0, label_w=130, marks=sm["marks"]) + 6
        ppl_rows = min(len(people), 6)
        if sm["areas"]:                          # bij één gebied zegt de balk Dekking al alles (v0.035)
            pdf.text(x, y, tx("cp_areas"), 9.5, True)
            y += 14
            rows = [(n, "%s  (%s)" % (fmt(pct, 1, "%"), fmt(m2, 0, "m²"))) for n, pct, m2 in sm["areas"]]
            rows.append((tx("cp_total"), "%s  (%s)" % (fmt(sm["total"][0], 1, "%"), fmt(sm["total"][1], 0, "m²"))))
            room = PDF_CONTENT_BOTTOM - y - 14 * 4 - 28 - ((30 + 12 * ppl_rows + 12) if people else 0)
            keep = max(1, min(len(rows) - 1, int(room // 13) - 1))
            if len(rows) - 1 > keep:
                rest = len(rows) - 1 - keep
                rows = rows[:keep] + [(tx("ps_more", rest), "")] + rows[-1:]
            y = _pdf_value_table(pdf, x + 4, y, rows, w, 13.0, label_w=130) + 6
        pdf.text(x, y, tx("cp_fm"), 9.5, True)
        y = _pdf_value_table(pdf, x + 4, y + 14, sm["fm"], w, 13.0, label_w=130)
        if people:
            pdf.text(x, y + 6, tx("ps_title"), 9.5, True)
            _pdf_person_table(pdf, x + 4, y + 22, people, w, ppl_rows)

    pages = [("cover", None, None, None)]
    if parts["howto"]:
        pages.append((tx("hw_title"), tx("hw_sub"), lambda: _pdf_howto(pdf, analysis, multi, parts["fm"]), "howto"))
    pages.append((tx("ov_title"), tx("subtitle_model", CAMERA_MODEL), page_overview, "overview"))
    if parts["setup"]:
        pages.append((tx("st_title"), tx("st_sub"), page_setup, "setup"))
    if multi and parts["multicam"]:
        pages.append((tx("mc_title"), tx("mc_sub", len(analysis.group)), page_multicam, "multicam"))
    if parts["cameras"]:
        for ci, cam in enumerate(analysis.cameras):
            pages.append((cam.name, tx("cp_sub", CAMERA_MODEL, cam.lens_obj().name),
                          (lambda ci=ci: page_camera(ci)), "camera"))
    if parts["fm"]:
        pages.append((tx("fm_title"), tx("fm_sub"), lambda: _pdf_fm_sheet(pdf, analysis), "fm"))
    if parts["operator"] and n_cam:
        if multi:
            groups = [(tx("op_group"), list(analysis.group))]
            rest = [i for i in range(n_cam) if i not in analysis.group]
            if rest:
                groups.append((tx("op_rest"), rest))
        else:
            groups = [(tx("op_all"), list(range(n_cam)))]
        for label, idxs in groups:
            pages.append((tx("op_title"), tx("op_sub", label),
                          (lambda idxs=idxs: _pdf_operator(pdf, stage, analysis, idxs, people_by_cam)), "operator"))
    total = len(pages)
    titles = []
    for no, (title, sub, fn, kind) in enumerate(pages, start=1):
        pdf.new_page()
        if title == "cover":
            _pdf_cover(pdf, show, info, author, export_date, analysis)
            titles.append(("cover", tx("pdf_doc")))
            continue
        _pdf_header(pdf, title, sub, show, info)
        fn()
        _pdf_footer(pdf, no, total, export_date)
        titles.append((kind, title))
    pdf.save(path, title="%s – %s %s" % (show, tx("pdf_doc"), tx("rev", info["revision"])), author=author)
    return titles


# ===========================================================================
#  STIJL (frisse kleuren, afgeronde hoeken via ttk-afbeeldingselementen)
# ===========================================================================

# ---- thema's (v0.027): één indeling, twee looks. Standaard donker (Graphite). De PDF blijft altijd wit papier
# en gebruikt eigen vaste kleuren (PLAN_LINE enz.), niet deze. ----
THEMES = {
    "dark": {
        "bg": "#0E1012", "menu": "#15171A", "card": "#17191C", "card2": "#1E2125", "border": "#2A2E33",
        "text": "#E4E7EB", "muted": "#8C939C", "accent": "#3D8BFD", "accent_h": "#5A9DFF", "accent_p": "#2F72D6",
        "accent_text": "#C9CED4", "soft": "#24282D", "soft_h": "#363C44", "soft_p": "#424952", "disabled": "#50565E",
        "dis_bg": "#1B1E22", "field": "#101215", "sel": "#363C44", "view_bg": "#0B0D10", "plan_bg": "#121417",
        "prim": "#D4D8DD", "prim_h": "#ECEEF1", "prim_p": "#BCC2C9", "prim_text": "#121417", "focus": "#9AA1AA",
        "chk_on": "#D4D8DD", "chk_mark": "#121417",
        "plan_line": "#8A94A0", "plan_ctx": "#373D45", "plan_obst": "#C27A4C", "ortho_line": "#7C8794",
        "warn": "#FF7A6E", "miss": "#FF7A6E", "zone_text": "#6CD99A", "handle": "#17191C", "cam_edge": "#E4E7EB", "empty_bar": "#0B0D10",
    },
    "light": {
        "bg": "#E9ECEF", "menu": "#F7F8F9", "card": "#FFFFFF", "card2": "#F4F6F8", "border": "#D8DCE1",
        "text": "#1B1F24", "muted": "#677180", "accent": "#1F6FE0", "accent_h": "#3A84EB", "accent_p": "#1659B8",
        "accent_text": "#2C3138", "soft": "#EDF0F3", "soft_h": "#DCE1E7", "soft_p": "#CDD4DC", "disabled": "#B3BAC4",
        "dis_bg": "#F2F4F6", "field": "#FFFFFF", "sel": "#DCE1E7", "view_bg": "#101820", "plan_bg": "#FFFFFF",
        "prim": "#3A4048", "prim_h": "#4C545E", "prim_p": "#2A2F35", "prim_text": "#FFFFFF", "focus": "#677180",
        "chk_on": "#3A4048", "chk_mark": "#FFFFFF",
        "plan_line": "#5B6675", "plan_ctx": "#C3CAD4", "plan_obst": "#D08A5C", "ortho_line": "#9AA5B4",
        "warn": "#C0392B", "miss": "#B3001B", "zone_text": "#14703F", "handle": "#FFFFFF", "cam_edge": "#1E2A38", "empty_bar": "#FFFFFF",
    },
}
THEME_NAMES = {"dark": "Donker", "light": "Licht"}
THEME = dict(THEMES["dark"])
THEME_KEY = ["dark"]
COL_BG = COL_CARD = COL_BORDER = COL_TEXT = COL_MUTED = COL_ACCENT = COL_ACCENT_H = COL_ACCENT_P = ""
COL_SOFT = COL_SOFT_H = COL_SOFT_P = COL_DISABLED = ""
COL_VIEW_BG = "#101820"


def apply_theme(name):
    """Kleuren van thema 'dark' of 'light' actief maken (alleen het scherm; de PDF heeft eigen kleuren)."""
    global COL_BG, COL_CARD, COL_BORDER, COL_TEXT, COL_MUTED, COL_ACCENT, COL_ACCENT_H, COL_ACCENT_P
    global COL_SOFT, COL_SOFT_H, COL_SOFT_P, COL_DISABLED, COL_VIEW_BG
    name = name if name in THEMES else "dark"
    THEME_KEY[0] = name
    THEME.clear()
    THEME.update(THEMES[name])
    t = THEME
    COL_BG, COL_CARD, COL_BORDER, COL_TEXT, COL_MUTED = t["bg"], t["card"], t["border"], t["text"], t["muted"]
    COL_ACCENT, COL_ACCENT_H, COL_ACCENT_P = t["accent"], t["accent_h"], t["accent_text"]
    COL_SOFT, COL_SOFT_H, COL_SOFT_P, COL_DISABLED = t["soft"], t["soft_h"], t["soft_p"], t["disabled"]
    COL_VIEW_BG = t["view_bg"]
    return name


apply_theme("dark")
FONT_FAMILY = "Segoe UI" if sys.platform.startswith("win") else "DejaVu Sans"
FONT_HEAD = FONT_FAMILY                  # koppen en knoppen (v0.027.1: Bahnschrift SemiBold als die er is)


def pick_fonts(root):
    """Lettertypen kiezen uit wat op deze pc staat (niets meeleveren): tekst Segoe UI Semibold, koppen en knoppen
    Bahnschrift SemiBold (Windows 10/11). Valt terug op Segoe UI / DejaVu Sans."""
    global FONT_FAMILY, FONT_HEAD
    have = {f.lower() for f in tkfont.families(root)}
    body = [f for f in ("Segoe UI Semibold", "Segoe UI", "DejaVu Sans") if f.lower() in have]
    head = [f for f in ("Bahnschrift SemiBold", "Bahnschrift", "Segoe UI Semibold", "Segoe UI", "DejaVu Sans")
            if f.lower() in have]
    FONT_FAMILY = body[0] if body else FONT_FAMILY
    FONT_HEAD = head[0] if head else FONT_FAMILY
    return FONT_FAMILY, FONT_HEAD


DWMWA_DARK = (20, 19)                    # DWMWA_USE_IMMERSIVE_DARK_MODE (Windows 11 / oudere Windows 10)


def set_titlebar(win):
    """Titelbalk van Windows in de kleur van het thema (donker/licht). -> True als Windows het accepteerde."""
    if not sys.platform.startswith("win"):
        return False
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        val = ctypes.c_int(1 if THEME_KEY[0] == "dark" else 0)
        ok = False
        for attr in DWMWA_DARK:
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                ok = True
                break
        # randen opnieuw laten tekenen (SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED)
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
        return ok
    except (AttributeError, OSError, tk.TclError):
        return False
SETTINGS_FILE = os.path.join(app_data_dir(), "settings.json")


def rounded_png(w, h, r, fill, border=None, bw=1.0):
    """Afgeronde rechthoek als PNG (RGBA, anti-aliased), base64.
    Analytische dekking per pixel; rijen buiten de hoeken worden hergebruikt (snel, ook voor grote afbeeldingen)."""
    fr, fg, fb = [int(fill[i:i + 2], 16) for i in (1, 3, 5)]
    if border:
        br, bgc, bb = [int(border[i:i + 2], 16) for i in (1, 3, 5)]
    else:
        br, bgc, bb = fr, fg, fb
    cx = w / 2.0
    cy = h / 2.0

    def sd(px, py, hw, hh, rad):
        qx = abs(px - cx) - (hw - rad)
        qy = abs(py - cy) - (hh - rad)
        ox = qx if qx > 0 else 0.0
        oy = qy if qy > 0 else 0.0
        inside = qx if qx > qy else qy
        return math.sqrt(ox * ox + oy * oy) + (inside if inside < 0 else 0.0) - rad

    def pixel(px, py):
        x = px + 0.5
        y = py + 0.5
        a_o = min(1.0, max(0.0, 0.5 - sd(x, y, cx, cy, r)))
        if border:
            a_i = min(a_o, max(0.0, 0.5 - sd(x, y, cx - bw, cy - bw, max(0.0, r - bw))))
        else:
            a_i = a_o
        if a_o <= 0:
            return b"\x00\x00\x00\x00"
        rr = (fr * a_i + br * (a_o - a_i)) / a_o
        gg = (fg * a_i + bgc * (a_o - a_i)) / a_o
        bl = (fb * a_i + bb * (a_o - a_i)) / a_o
        return bytes((int(rr + 0.5), int(gg + 0.5), int(bl + 0.5), int(a_o * 255 + 0.5)))

    band = r + bw + 2
    mid_row = None
    rows = []
    for py in range(h):
        in_corner_band = py < band or py >= h - band
        if not in_corner_band and mid_row is not None:
            rows.append(mid_row)
            continue
        row = b"\x00" + b"".join(pixel(px, py) for px in range(w))
        if not in_corner_band:
            mid_row = row
        rows.append(row)
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) \
        + _png_chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + _png_chunk(b"IEND", b"")
    return base64.b64encode(png).decode("ascii")


def ui_scale(root):
    """Schaalfactor van de interface: Windows-schaal (100 % = 1,0; 150 % = 1,5). Tk zet 'tk scaling' op dpi/72;
    vaste pixelmaten (kolombreedtes, rijhoogte, camerabeeld) groeien hiermee mee met de letters."""
    try:
        return max(1.0, float(root.tk.call("tk", "scaling")) / (96.0 / 72.0))
    except (tk.TclError, ValueError):
        return 1.0


def setup_style(root, scale=1.0):
    """ttk-stijlen voor het actieve thema (apply_theme). Mag opnieuw worden aangeroepen bij wisselen van thema:
    beeld-elementen krijgen de themanaam in hun naam (een element kan in Tk maar één keer worden gemaakt)."""
    style = ttk.Style(root)
    style.theme_use("clam")
    t = THEME
    tag = THEME_KEY[0]
    made = getattr(root, "_style_made", set())
    imgs = getattr(root, "_style_images", {})

    def img(key, w, h, r, fill, border=None):
        k = "%s_%s" % (tag, key)
        if k not in imgs:
            imgs[k] = tk.PhotoImage(master=root, data=rounded_png(w, h, r, fill, border))
        return imgs[k]

    def element(name, *args, **kw):
        full = "%s.%s" % (tag, name)
        if full not in made:
            style.element_create(full, "image", *args, **kw)
            made.add(full)
        return full

    base = (FONT_FAMILY, 10)
    bold = (FONT_FAMILY, 10, "bold")
    head = (FONT_HEAD, 10)                         # knoppen en tabbladen: Bahnschrift SemiBold (v0.027.1)
    root.option_add("*Font", base)
    style.configure(".", background=COL_BG, foreground=COL_TEXT, font=base, troughcolor=t["card2"],
                    bordercolor=COL_BORDER, lightcolor=t["card2"], darkcolor=t["card2"], arrowcolor=COL_MUTED)
    # kaarten (vlak, dunne rand, kleine ronding)
    card = element("card.bg", img("card", 256, 256, 6, COL_CARD, COL_BORDER), border=8, sticky="nsew",
                   width=20, height=20)
    style.layout("Card.TFrame", [(card, {"sticky": "nsew"})])
    style.configure("Card.TFrame", background=COL_BG)
    style.configure("Bg.TFrame", background=COL_BG)
    style.configure("Inner.TFrame", background=COL_CARD)
    style.configure("Menu.TFrame", background=t["menu"])
    style.configure("Rail.TFrame", background=t["menu"])
    style.configure("Status.TFrame", background=t["menu"])
    # labels
    style.configure("TLabel", background=COL_BG, foreground=COL_TEXT)
    style.configure("Card.TLabel", background=COL_CARD, foreground=COL_TEXT)
    style.configure("Muted.TLabel", background=COL_CARD, foreground=COL_MUTED, font=(FONT_FAMILY, 9))
    style.configure("Head.TLabel", background=COL_CARD, foreground=COL_TEXT, font=(FONT_HEAD, 12))
    style.configure("Value.TLabel", background=COL_CARD, foreground=COL_TEXT, font=bold)
    style.configure("Big.TLabel", background=COL_CARD, foreground=COL_TEXT, font=(FONT_HEAD, 16))
    style.configure("Small.TLabel", background=COL_CARD, foreground=COL_TEXT, font=(FONT_FAMILY, 9))
    style.configure("Warn.TLabel", background=COL_CARD, foreground=t["warn"], font=(FONT_FAMILY, 9))
    style.configure("Miss.TLabel", background=COL_CARD, foreground=t["miss"], font=(FONT_FAMILY, 10, "bold"))
    style.configure("Title.TLabel", background=t["menu"], foreground=COL_TEXT, font=(FONT_HEAD, 12))
    style.configure("Version.TLabel", background=t["menu"], foreground=t["accent_text"], font=(FONT_FAMILY, 9, "bold"))
    style.configure("MenuMuted.TLabel", background=t["menu"], foreground=COL_MUTED, font=(FONT_FAMILY, 9))
    style.configure("Logo.TLabel", background=t["menu"])
    style.configure("Status.TLabel", background=t["menu"], foreground=COL_MUTED, font=(FONT_FAMILY, 9))
    style.configure("Key.TLabel", background=t["menu"], foreground=COL_TEXT, font=(FONT_FAMILY, 9, "bold"))
    # knoppen
    acc = element("prim.btn", img("prim_n", 120, 40, 8, t["prim"]),
                  ("disabled", img("prim_d", 120, 40, 8, t["dis_bg"])),
                  ("pressed", img("prim_p", 120, 40, 8, t["prim_p"])),
                  ("active", img("prim_h", 120, 40, 8, t["prim_h"])),
                  border=9, sticky="nsew", width=22, height=22)
    style.layout("Accent.TButton", [(acc, {"sticky": "nsew", "children": [
        ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
    style.configure("Accent.TButton", foreground=t["prim_text"], background=t["prim"], font=head,
                    padding=(14, 6), anchor="center")
    style.map("Accent.TButton", foreground=[("disabled", COL_DISABLED)],
              background=[("disabled", t["dis_bg"]), ("pressed", t["prim_p"]), ("active", t["prim_h"])])
    soft = element("soft8.btn", img("soft8_n", 120, 40, 8, COL_SOFT, COL_BORDER),
                   ("disabled", img("soft8_d", 120, 40, 8, t["dis_bg"], COL_BORDER)),
                   ("pressed", img("soft8_p", 120, 40, 8, COL_SOFT_P, COL_BORDER)),
                   ("active", img("soft8_h", 120, 40, 8, COL_SOFT_H, COL_BORDER)),
                   border=9, sticky="nsew", width=22, height=22)
    style.layout("Soft.TButton", [(soft, {"sticky": "nsew", "children": [
        ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
    style.configure("Soft.TButton", foreground=COL_TEXT, background=COL_SOFT, font=head,
                    padding=(10, 5), anchor="center")
    style.layout("Compact.TButton", style.layout("Soft.TButton"))
    style.configure("Compact.TButton", foreground=COL_TEXT, background=COL_SOFT, font=(FONT_HEAD, 9),
                    padding=(8, 1), anchor="center")
    for st in ("Soft.TButton", "Compact.TButton"):
        style.map(st, foreground=[("disabled", COL_DISABLED)],
                  background=[("disabled", t["dis_bg"]), ("pressed", COL_SOFT_P), ("active", COL_SOFT_H)])
    # menubalk en zijbalk: vlakke knoppen met icoon, licht bij aanwijzen
    flat = element("flat8.btn", img("flat8_n", 120, 40, 8, t["menu"]),
                   ("disabled", img("flat8_d0", 120, 40, 0, t["menu"])),   # vol, zonder ronding: geen hoekjes (v0.031.1)
                   ("pressed", img("flat8_p", 120, 40, 8, COL_SOFT_P)),
                   ("active", img("flat8_h", 120, 40, 8, COL_SOFT_H)),
                   border=9, sticky="nsew", width=22, height=22)
    on = element("railon8.btn", img("rail8_on", 120, 40, 8, COL_SOFT_H),
                 ("active", img("rail8_onh", 120, 40, 8, COL_SOFT_P)), border=9, sticky="nsew", width=22, height=22)
    for st, el in (("Menu.TButton", flat), ("MenuIcon.TButton", flat), ("Rail.TButton", flat), ("RailOn.TButton", on)):
        style.layout(st, [(el, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
    style.configure("Menu.TButton", foreground=COL_TEXT, background=t["menu"], font=head, padding=(8, 4),
                    anchor="center")
    style.map("Menu.TButton", foreground=[("disabled", COL_DISABLED)])
    style.configure("MenuIcon.TButton", background=t["menu"], padding=(2, 4), anchor="center", width=0)   # v0.031.1
    style.configure("Rail.TButton", foreground=COL_MUTED, background=t["menu"], font=(FONT_HEAD, 8),
                    padding=(2, 6), anchor="center")
    style.configure("RailOn.TButton", foreground=COL_TEXT, background=t["menu"], font=(FONT_HEAD, 8),
                    padding=(2, 6), anchor="center")
    style.map("Rail.TButton", foreground=[("disabled", COL_DISABLED), ("active", COL_TEXT)])
    for st in ("Menu.TButton", "MenuIcon.TButton", "Rail.TButton", "RailOn.TButton"):    # v0.035: anders witte hoekjes
        style.map(st, background=[("pressed", t["menu"]), ("active", t["menu"])])
    # invoervelden
    style.configure("TEntry", fieldbackground=t["field"], foreground=COL_TEXT, insertcolor=COL_TEXT,
                    bordercolor=COL_BORDER, lightcolor=COL_BORDER, darkcolor=COL_BORDER, padding=(6, 4),
                    selectbackground=t["sel"], selectforeground=COL_TEXT)
    style.map("TEntry", bordercolor=[("focus", t["focus"])], lightcolor=[("focus", t["focus"])],
              fieldbackground=[("disabled", t["dis_bg"])], foreground=[("disabled", COL_DISABLED)])
    style.configure("TCombobox", fieldbackground=t["field"], background=COL_SOFT, foreground=COL_TEXT,
                    bordercolor=COL_BORDER, lightcolor=COL_BORDER, darkcolor=COL_BORDER, arrowcolor=COL_MUTED,
                    padding=(6, 4), insertcolor=COL_TEXT)
    style.map("TCombobox", fieldbackground=[("readonly", t["field"]), ("disabled", t["dis_bg"])],
              selectbackground=[("readonly", t["field"])], selectforeground=[("readonly", COL_TEXT)],
              foreground=[("disabled", COL_DISABLED)], background=[("active", COL_SOFT_H)],
              bordercolor=[("focus", t["focus"])])
    root.option_add("*TCombobox*Listbox.font", base)
    root.option_add("*TCombobox*Listbox.background", t["card2"])
    root.option_add("*TCombobox*Listbox.foreground", COL_TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", t["sel"])
    root.option_add("*TCombobox*Listbox.selectForeground", COL_TEXT)
    # tabel
    style.configure("Treeview", background=t["card"], fieldbackground=t["card"], foreground=COL_TEXT,
                    rowheight=int(round(26 * scale)), bordercolor=COL_BORDER, borderwidth=0)
    style.configure("World.Treeview", indent=int(round(8 * scale)))          # smal inspringen: meer plek voor de naam
    style.map("Treeview", background=[("selected", t["sel"])], foreground=[("selected", COL_TEXT)])
    style.configure("Treeview.Heading", background=t["card2"], foreground=COL_MUTED, relief="flat",
                    font=(FONT_FAMILY, 9, "bold"), bordercolor=COL_BORDER, lightcolor=t["card2"],
                    darkcolor=t["card2"])
    style.map("Treeview.Heading", background=[("active", COL_SOFT_H)])
    style.configure("TNotebook", background=COL_CARD, borderwidth=0, bordercolor=COL_BORDER,
                    lightcolor=COL_CARD, darkcolor=COL_CARD, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background=COL_CARD, foreground=COL_MUTED, padding=(12, 5), font=head,
                    bordercolor=COL_BORDER, lightcolor=COL_CARD, darkcolor=COL_CARD)
    style.map("TNotebook.Tab", background=[("selected", COL_SOFT_H), ("active", COL_SOFT)],
              foreground=[("selected", COL_TEXT)], lightcolor=[("selected", COL_SOFT_H)])
    # lijstpaneel: tabbladen verborgen (je kiest via de zijbalk)
    style.layout("Hidden.TNotebook.Tab", [])
    style.configure("Hidden.TNotebook", background=COL_CARD, borderwidth=0, lightcolor=COL_CARD,
                    darkcolor=COL_CARD, bordercolor=COL_CARD, tabmargins=(0, 0, 0, 0))
    # vinkjes: afgerond hokje, aangevinkt = gevuld met een ✓ (zelf getekend, per thema)
    ck = max(14, int(round(18 * scale)))

    def chk_img(key, on, col_box, col_mark=None):
        k = "%s_%s_%d" % (tag, key, ck)
        if k not in imgs:
            prims = [(col_box, ("rf" if on else "r", 1.5, 3.5, 17.0, 17.0, 4.0))]
            if on:
                prims.append((col_mark, ("pl", [(5.5, 12.0), (8.8, 15.4), (14.8, 8.4)])))
            imgs[k] = tk.PhotoImage(master=root, data=base64.b64encode(draw_png(prims, ck, sw=2.2)).decode("ascii"))
        return imgs[k]
    for st_name, bg in (("Card.TCheckbutton", COL_CARD), ("Status.TCheckbutton", t["menu"])):
        ind = element("chk%s.ind" % st_name[:4], chk_img("chk_off", False, COL_MUTED),
                      ("disabled selected", chk_img("chk_dis_on", True, COL_DISABLED, bg)),
                      ("disabled", chk_img("chk_dis", False, COL_DISABLED)),
                      ("selected", chk_img("chk_on", True, t["chk_on"], t["chk_mark"])), sticky="")
        style.layout(st_name, [("Checkbutton.padding", {"sticky": "nswe", "children": [
            (ind, {"side": "left", "sticky": ""}),
            ("Checkbutton.label", {"side": "left", "sticky": "nswe"})]})])
        style.configure(st_name, background=bg, foreground=COL_TEXT if bg == COL_CARD else COL_MUTED, padding=(0, 2),
                        font=base if bg == COL_CARD else (FONT_FAMILY, 9))
        style.map(st_name, background=[("active", bg)], foreground=[("disabled", COL_DISABLED)])
    style.configure("Horizontal.TProgressbar", troughcolor=COL_SOFT, background=t["prim"],
                    bordercolor=t["menu"], lightcolor=t["prim"], darkcolor=t["prim"])
    for orient in ("Vertical", "Horizontal"):
        style.configure("%s.TScrollbar" % orient, background=COL_SOFT, troughcolor=COL_CARD, bordercolor=COL_CARD,
                        lightcolor=COL_SOFT, darkcolor=COL_SOFT, arrowcolor=COL_MUTED, gripcount=0)
        style.map("%s.TScrollbar" % orient, background=[("active", COL_SOFT_P), ("pressed", COL_SOFT_P)])
    root.configure(background=COL_BG)
    root._style_images = imgs
    root._style_made = made
    return style


# ---- iconen en logo: zelf getekend (afstandsvelden, anti-aliased), geen losse bestanden ----
ICON_SPECS = {
    # 24 x 24 ontwerpraster. l = lijn, c = cirkel (omtrek), d = schijf (vol), r = afgeronde rechthoek, a = boog,
    # h = halve schijf (links). Polylijnen = lijnen achter elkaar.
    "dxf": [("pl", [(6, 3), (14, 3), (19, 8), (19, 21), (6, 21), (6, 3)]), ("pl", [(14, 3), (14, 8), (19, 8)]),
            ("l", 9, 13, 16, 13), ("l", 9, 17, 14, 17)],
    "open": [("pl", [(3, 7), (9, 7), (11, 9.5), (21, 9.5), (21, 19), (3, 19), (3, 7)])],
    "save": [("r", 4, 4, 16, 16, 2), ("pl", [(8, 4), (8, 9), (15, 9), (15, 4)]), ("l", 8, 15, 16, 15)],
    "pdf": [("pl", [(6, 3), (14, 3), (19, 8), (19, 21), (6, 21), (6, 3)]), ("pl", [(14, 3), (14, 8), (19, 8)]),
            ("l", 12.5, 10.5, 12.5, 17.5), ("pl", [(9.5, 14.5), (12.5, 17.5), (15.5, 14.5)])],
    "settings": [("c", 12, 12, 3), ("c", 12, 12, 7)] + [
        ("l", 12 + 7 * math.cos(math.radians(a)), 12 + 7 * math.sin(math.radians(a)),
         12 + 9.8 * math.cos(math.radians(a)), 12 + 9.8 * math.sin(math.radians(a))) for a in range(0, 360, 45)],
    "updates": [("a", 12, 12, 7.5, 40, 320), ("pl", [(19.5, 4.5), (18.5, 9.5), (13.5, 8.5)])],
    "theme": [("c", 12, 12, 8), ("h", 12, 12, 8)],
    "cam": [("r", 3, 7, 13, 10, 2), ("pl", [(16, 10.5), (21, 7.5), (21, 16.5), (16, 13.5), (16, 10.5)])],
    "obst": [("r", 4, 9, 11, 11, 1), ("pl", [(4, 9), (8.5, 4.5), (19.5, 4.5), (15, 9)]),
             ("pl", [(19.5, 4.5), (19.5, 15.5), (15, 20)])],
    "zone": [("pl", [(4, 6), (14, 3.5), (20.5, 10), (17, 20.5), (6, 18.5), (4, 6)])],
    "person": [("c", 12, 7.5, 3.5), ("a", 12, 21.5, 7.5, 20, 160)],
    "project": [("r", 5, 3.5, 14, 17, 2), ("l", 8.5, 9, 15.5, 9), ("l", 8.5, 12.5, 15.5, 12.5),
                ("l", 8.5, 16, 13, 16)],
    "undo": [("pl", [(9, 5), (4.5, 9.5), (9, 14)]),
             ("pl", [(4.5, 9.5), (14, 9.5), (17.5, 11), (19.5, 14.5), (17.5, 18), (14, 19.5), (9, 19.5)])],
    "redo": [("pl", [(15, 5), (19.5, 9.5), (15, 14)]),
             ("pl", [(19.5, 9.5), (10, 9.5), (6.5, 11), (4.5, 14.5), (6.5, 18), (10, 19.5), (15, 19.5)])],
    "pick": [("pl", [(6, 3), (6, 19), (10.5, 15), (13.5, 21.5), (16, 20.5), (13, 14), (19, 14), (6, 3)])],
    "world": [("c", 12, 12, 8.5), ("l", 3.5, 12, 20.5, 12), ("a", 4, 12, 9.6, -48, 48), ("a", 20, 12, 9.6, 132, 228)],
}
LOGO_DOTS = ("#FFC400", "#9BE000", "#00A846")      # rij boven, midden, onder (beeldkwaliteit)


def _sd_segment(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    ll = dx * dx + dy * dy
    t = 0.0 if ll == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / ll))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


def _sd_rrect(px, py, x, y, w, h, r):
    cx, cy = x + w / 2.0, y + h / 2.0
    qx = abs(px - cx) - (w / 2.0 - r)
    qy = abs(py - cy) - (h / 2.0 - r)
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r


def _prim_alpha(prim, px, py, sw, k):
    """Dekking (0..1) van één vorm op ontwerppunt (px, py); sw = lijndikte, k = pixels per ontwerpeenheid."""
    kind = prim[0]
    half = sw / 2.0
    if kind == "l":
        d = _sd_segment(px, py, *prim[1:5]) - half
    elif kind == "pl":
        pts = prim[1]
        d = min(_sd_segment(px, py, a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])) - half
    elif kind == "c":
        d = abs(math.hypot(px - prim[1], py - prim[2]) - prim[3]) - half
    elif kind == "d":
        d = math.hypot(px - prim[1], py - prim[2]) - prim[3]
    elif kind == "h":
        d = math.hypot(px - prim[1], py - prim[2]) - prim[3] + half * 0.6
        d = max(d, px - prim[1])
    elif kind == "r":
        d = abs(_sd_rrect(px, py, *prim[1:6])) - half
    elif kind == "rf":
        d = _sd_rrect(px, py, *prim[1:6])
    elif kind == "a":
        cx, cy, r, a0, a1 = prim[1:6]
        ang = math.degrees(math.atan2(cy - py, px - cx)) % 360.0
        if (a0 <= ang <= a1) if a0 <= a1 else (ang >= a0 or ang <= a1):
            d = abs(math.hypot(px - cx, py - cy) - r) - half
        else:
            ends = [(cx + r * math.cos(math.radians(a)), cy - r * math.sin(math.radians(a))) for a in (a0, a1)]
            d = min(math.hypot(px - ex, py - ey) for ex, ey in ends) - half
    else:
        return 0.0
    return max(0.0, min(1.0, 0.5 - d * k))


def draw_png(prims, size, sw=1.8, box=24.0):
    """Vormen [(kleur, vorm)] als PNG (RGBA, base64) van size x size pixels."""
    k = size / box
    rows = []
    for yy in range(size):
        row = bytearray(b"\x00")
        for xx in range(size):
            px, py = (xx + 0.5) / k, (yy + 0.5) / k
            r = g = b = a = 0.0
            for col, prim in prims:
                al = _prim_alpha(prim, px, py, sw, k)
                if al <= 0.0:
                    continue
                cr, cg, cb = _rgb_t(col)
                na = al + a * (1.0 - al)                        # 'over' samenstellen
                if na > 0:
                    r = (cr * al + r * a * (1.0 - al)) / na
                    g = (cg * al + g * a * (1.0 - al)) / na
                    b = (cb * al + b * a * (1.0 - al)) / na
                a = na
            row += bytes((int(r + 0.5), int(g + 0.5), int(b + 0.5), int(a * 255 + 0.5)))
        rows.append(bytes(row))
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) \
        + _png_chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + _png_chunk(b"IEND", b"")
    return png


def _rgb_t(col):
    return tuple(int(col[i:i + 2], 16) for i in (1, 3, 5))


def icon_png(name, size, color):
    return base64.b64encode(draw_png([(color, p) for p in ICON_SPECS[name]], size)).decode("ascii")


def logo_prims(line="#FFFFFF", tile=None):
    """Het logo: camera met een 3 x 3-raster van gekleurde punten (oranje, limoen, groen = beeldkwaliteit)."""
    out = []
    if tile:
        out.append((tile, ("rf", 0.5, 0.5, 23.0, 23.0, 5.0)))
    out.append((line, ("r", 2.4, 5.2, 14.4, 13.6, 3.2)))
    out.append((line, ("pl", [(18.6, 10.2), (22.2, 8.0), (22.2, 16.0), (18.6, 13.8), (18.6, 10.2)])))
    for rr, col in enumerate(LOGO_DOTS):
        for cc in range(3):
            out.append((col, ("d", 5.9 + cc * 3.7, 8.6 + rr * 3.4, 1.35)))
    return out


_LOGO_PNG = {}


def logo_png(size, line="#FFFFFF", tile=None):
    """Logo als PNG; één keer per maat/kleur getekend (vensters openen zonder wachten, v0.030)."""
    key = (size, line, tile)
    png = _LOGO_PNG.get(key)
    if png is None:
        png = _LOGO_PNG[key] = draw_png(logo_prims(line, tile), size, sw=1.9 if size >= 32 else 2.2)
    return png


def logo_ico_bytes(sizes=(16, 24, 32, 48, 64, 128, 256)):
    """icon.ico met PNG-plaatjes (Windows Vista en nieuwer): wit logo op een donkere tegel."""
    pngs = [logo_png(sz, "#FFFFFF", "#17191C") for sz in sizes]
    head = struct.pack("<HHH", 0, 1, len(sizes))
    off = 6 + 16 * len(sizes)
    ents = b""
    for sz, png in zip(sizes, pngs):
        ents += struct.pack("<BBBBHHII", sz % 256, sz % 256, 0, 0, 1, 32, len(png), off)
        off += len(png)
    return head + ents + b"".join(pngs)


NAV_KEYS = {"Return", "KP_Enter", "Tab", "ISO_Left_Tab", "Up", "Down", "Left", "Right", "Home", "End",
            "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Escape"}
NUDGE = {"x": (0.1, 2), "y": (0.1, 2), "z": (0.1, 2), "pan": (1.0, 1), "tilt": (1.0, 1), "roll": (1.0, 1)}
OBST_NUDGE = {"x": (0.1, 2), "y": (0.1, 2), "z": (0.1, 2), "w": (0.1, 2), "d": (0.1, 2), "h": (0.1, 2),
              "rot": (1.0, 1)}
ZONE_NUDGE = {"x": (0.1, 2), "y": (0.1, 2), "w": (0.1, 2), "d": (0.1, 2), "rot": (1.0, 1), "z": (0.1, 2)}
ZONE_LEVEL_LABEL = {"top": "Bovenste vloer (podium, tribune)", "bottom": "Onderste vloer (onder tribune)"}
ZONE_LEVEL_KEY = {v: k for k, v in ZONE_LEVEL_LABEL.items()}
ZONE_LABELS = [("x", "X (m)"), ("y", "Y (m)"), ("z", "Vloer reserve (m)"), ("w", "Breedte (m)"), ("d", "Diepte (m)"),
               ("rot", "Draaiing (°)")]
OBST_LABELS = [("x", "X (m)"), ("y", "Y (m)"), ("z", "Z onderkant (m)"), ("w", "Breedte (m)"),
               ("d", "Diepte (m)"), ("h", "Hoogte (m)"), ("rot", "Draaiing (°)")]
PERSON_NUDGE = {"x": (0.1, 2), "y": (0.1, 2), "h": (0.05, 2), "rot": (5.0, 0)}
PERSON_LABELS = [("x", "X (m)"), ("y", "Y (m)"), ("h", "Lengte (m)"), ("rot", "Kijkrichting (°)")]


def load_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_settings(data):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
    except OSError:
        pass


def resource_path(name):
    """Pad naar meegebundeld bestand (PyInstaller) of naast het script."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def set_window_icon(win):
    """Logo in de titelbalk: icon.ico op Windows (scherp op elke maat), anders het zelf getekende logo.
    Zet ook de titelbalk in de kleur van het thema (Windows)."""
    try:
        win.after(30, lambda: set_titlebar(win))
    except tk.TclError:
        pass
    path = resource_path("icon.ico")
    if sys.platform.startswith("win") and os.path.isfile(path):
        try:
            win.iconbitmap(path)
            return
        except tk.TclError:
            pass
    try:
        imgs = [tk.PhotoImage(master=win, data=base64.b64encode(logo_png(sz, "#FFFFFF", "#17191C")).decode("ascii"))
                for sz in (16, 32, 64)]
        win.iconphoto(True, *imgs)
        win._logo_imgs = imgs
    except tk.TclError:
        pass


# ===========================================================================
#  STAGE LADEN, PROJECTBESTAND, ACHTERGRONDTAKEN (los van de interface)
# ===========================================================================

CACHE_VERSION = 2          # ophogen als de inhoud van de snelle kopie verandert (oude kopieën worden genegeerd)
CACHE_EXT = ".fmcache"
CACHE_MAGIC = b"FMLS-CACHE\n"
PICK_BUCKET = 1.0          # m; vakgrootte van de zoekindex voor Aanwijzen
HL_MAX_SEGS = 600          # markering (Aanwijzen/Wereld): hooguit zoveel lijnen, de langste
WORLD_ROWS = 8             # lijst Laag / blok in Wereld: minstens zoveel regels hoog
PICK_TOL_PX = 6            # px; zo dicht bij een lijn telt een klik in Aanwijzen
PICK_HOVER = "#FFD400"     # geel: object onder de muis
PICK_SEL = "#38B6FF"       # gekozen in Wereld / met Aanwijzen
ROLE_LABEL = {"heat": "Heatmap", "obst": "Obstakel", None: "—"}
ROLE_LABEL_LONG = {"heat": "Heatmap (speelvlak)", "obst": "Obstakel", None: "Alleen lijnen"}
ROLE_MENU = {"heat": "Heatmap (speelvlak)", "obst": "Obstakel", None: "Niets (alleen lijnen)"}


class Layout:
    """DXF-indeling: wat Heatmap (speelvlak) en Obstakel is, wat verborgen is, en de hoogste vloer."""

    def __init__(self, heat_layers=(), heat_blocks=(), obst_layers=(), obst_blocks=(), hidden=(), floor_max=None):
        self.heat_layers = sorted(set(heat_layers))
        self.heat_blocks = sorted(set(heat_blocks))
        self.obst_layers = sorted(set(obst_layers))
        self.obst_blocks = sorted(set(obst_blocks))
        self.hidden = sorted(set((k, n) for k, n in hidden))
        self.floor_max = floor_max

    def key(self):
        return (tuple(self.heat_layers), tuple(self.heat_blocks), tuple(self.obst_layers), tuple(self.obst_blocks),
                tuple(self.hidden), self.floor_max)

    def role(self, kind, name):
        """'heat', 'obst' of None voor een laag ('L') of blok ('B')."""
        if name in (self.heat_layers if kind == "L" else self.heat_blocks):
            return "heat"
        if name in (self.obst_layers if kind == "L" else self.obst_blocks):
            return "obst"
        return None

    def with_role(self, kind, name, role):
        """Nieuwe indeling met deze rol (None = Niets) voor één laag/blok."""
        lay = Layout(self.heat_layers, self.heat_blocks, self.obst_layers, self.obst_blocks, self.hidden,
                     self.floor_max)
        for lst_role, lst in (("heat", lay.heat_layers if kind == "L" else lay.heat_blocks),
                              ("obst", lay.obst_layers if kind == "L" else lay.obst_blocks)):
            if name in lst:
                lst.remove(name)
            if role == lst_role:
                lst.append(name)
                lst.sort()
        return lay

    def with_hidden(self, kind, name, hide):
        h = set(self.hidden)
        if hide:
            h.add((kind, name))
        else:
            h.discard((kind, name))
        return Layout(self.heat_layers, self.heat_blocks, self.obst_layers, self.obst_blocks, h, self.floor_max)

    def with_floor_max(self, fmax):
        return Layout(self.heat_layers, self.heat_blocks, self.obst_layers, self.obst_blocks, self.hidden, fmax)


def dxf_cache_paths(path):
    """Plekken van de snelle kopie: naast de DXF, en (als die map alleen-lezen is) in de programmamap."""
    own = path + CACHE_EXT
    h = hashlib.sha1(os.path.abspath(path).lower().encode("utf-8")).hexdigest()[:16]
    return [own, os.path.join(app_data_dir(), "cache", h + CACHE_EXT)]


def _dxf_stamp(path):
    st = os.stat(path)
    return [st.st_size, st.st_mtime_ns]


class DxfScene:
    """De DXF, één keer ingelezen en in het geheugen gehouden (v0.030). Interface:
      DxfScene.open(pad, eenheid=None, progress=None)  - inlezen; via de snelle kopie (.fmcache) als die klopt
      stage(indeling)                                   - StageModel voor een Layout, zonder opnieuw te lezen
      pick(x, y, tol)                                   - groep onder een punt op de plattegrond (of None)
      target(groep, niveau) / members(doel)             - welk blok/laag hoort bij een klik; groepen van een doel
      info(doel)                                        - naam, soort, aantallen, lagen/blokken eromheen
      outline(doel)                                     - lijnen voor 'omtrek → gebied'
    Hoekpunten worden gedeeld (één tuple per uniek punt): veel minder geheugen bij meshes."""

    def __init__(self, path, unit, geo, pre, from_cache=False):
        self.path = path
        self.unit = unit
        self.geo = geo
        self.pre = pre
        self.from_cache = from_cache
        self.nseg = len(geo.segs)
        self.ntri = len(geo.tris)
        self._pick = None
        self._pick_lock = threading.Lock()
        self.cache_path = None
        self.cache_note = ""
        self.stamp = None

    # ---- openen ----
    @classmethod
    def open(cls, path, unit=None, progress=None, use_cache=True, write_cache=True):
        gc.disable()          # miljoenen tijdelijke objecten: geen GC-pauzes tijdens het laden
        try:
            return cls._open(path, unit, progress, use_cache, write_cache)
        finally:
            gc.freeze()       # geometrie nooit meer laten scannen: geen haperingen achteraf
            gc.enable()

    @classmethod
    def _open(cls, path, unit, progress, use_cache, write_cache):
        def report(phase, frac):
            if progress is not None:
                progress(phase, frac)
        stamp = _dxf_stamp(path)
        if use_cache:
            report("Snelle kopie lezen", 0.05)
            sc = cls._read_cache(path, stamp, unit, report)
            if sc is not None:
                sc.stamp = stamp
                return sc
        data = dxf_read(path, lambda f: report("Lezen", f * 0.55))
        if unit is None:
            unit = INSUNITS_MAP.get(data.insunits, "mm")
        report("Geometrie opbouwen", 0.6)
        geo = dxf_flatten(data, DXF_UNITS[unit])
        data = None
        report("Geometrie opbouwen", 0.68)
        packed = _pack_geo(geo)                  # gedeelde hoekpunten
        solids = (geo.solid_n, geo.solid_bad)
        geo = None                               # eerst vrijgeven: anders twee keer de geometrie in het geheugen
        geo = _unpack_geo(packed)
        geo.solid_n, geo.solid_bad = solids
        report("Contouren", 0.72)
        pre = stage_prep(geo)
        scene = cls(path, unit, geo, pre)
        scene.stamp = stamp
        if write_cache:
            report("Snelle kopie maken", 0.85)
            scene._write_cache(packed, stamp)
        return scene

    @classmethod
    def _read_cache(cls, path, stamp, unit, report):
        for cp in dxf_cache_paths(path):
            try:
                if not os.path.isfile(cp):
                    continue
                with open(cp, "rb") as fh:
                    if fh.read(len(CACHE_MAGIC)) != CACHE_MAGIC:
                        continue
                    n = struct.unpack("<I", fh.read(4))[0]
                    meta = json.loads(fh.read(n).decode("utf-8"))
                    if (meta.get("version") != CACHE_VERSION or meta.get("stamp") != stamp
                            or meta.get("byteorder") != sys.byteorder or (unit is not None and meta.get("unit") != unit)):
                        continue
                    secs = {}
                    for name, code in (("verts", "d"), ("seg_i", "i"), ("seg_g", "i"), ("tri_i", "i"), ("tri_g", "i"),
                                       ("con", "d"), ("con_g", "i"), ("keep_s", "B"), ("keep_t", "B"), ("hz", "B")):
                        ln = struct.unpack("<Q", fh.read(8))[0]
                        raw = zlib.decompress(fh.read(ln))
                        a = array.array(code)
                        a.frombytes(raw)
                        secs[name] = a
                report("Snelle kopie lezen", 0.4)
                packed = (secs["verts"], secs["seg_i"], secs["seg_g"], secs["tri_i"], secs["tri_g"],
                          [(lay, tuple(pth)) for lay, pth in meta["groups"]])
                geo = _unpack_geo(packed)
                geo.solid_n = int(meta["solids"][0])
                geo.solid_bad = {int(g): int(n) for g, n in meta["solids"][1]}
                c = secs["con"]
                it = iter(c)
                cons = [(((a1, a2, a3), (b1, b2, b3)), g)
                        for (a1, a2, a3, b1, b2, b3), g in zip(zip(it, it, it, it, it, it), secs["con_g"])]
                report("Snelle kopie lezen", 0.6)
                pre = stage_prep(geo, cons, secs["keep_s"], secs["keep_t"], secs["hz"], meta["gstat"])
                scene = cls(path, meta["unit"], geo, pre, from_cache=True)
                scene.cache_path = cp
                return scene
            except (OSError, ValueError, KeyError, struct.error, zlib.error, EOFError, TypeError):
                continue                       # kapotte of oude kopie: gewoon de DXF lezen
        return None

    def _write_cache(self, packed, stamp):
        verts, seg_i, seg_g, tri_i, tri_g, groups = packed
        con = array.array("d")
        con_g = array.array("i")
        for (a, b), g in self.pre["contours"]:
            con.extend(a)
            con.extend(b)
            con_g.append(g)
        keep_s = array.array("B", [1 if k else 0 for k in self.pre["keep_s"]])
        keep_t = array.array("B", [1 if k else 0 for k in self.pre["keep_t"]])
        hz = array.array("B", bytes(self.pre["hz"]))
        meta = {"version": CACHE_VERSION, "stamp": stamp, "unit": self.unit, "byteorder": sys.byteorder,
                "groups": [[lay, list(pth)] for lay, pth in groups], "gstat": self.pre["gstat"], "app": VERSION,
                "solids": [self.geo.solid_n, sorted(self.geo.solid_bad.items())]}
        mb = json.dumps(meta).encode("utf-8")
        for cp in dxf_cache_paths(self.path):
            tmp = cp + ".tmp"
            try:
                os.makedirs(os.path.dirname(cp) or ".", exist_ok=True)
                with open(tmp, "wb") as fh:
                    fh.write(CACHE_MAGIC)
                    fh.write(struct.pack("<I", len(mb)))
                    fh.write(mb)
                    for a in (verts, seg_i, seg_g, tri_i, tri_g, con, con_g, keep_s, keep_t, hz):
                        z = zlib.compress(a.tobytes(), 1)
                        fh.write(struct.pack("<Q", len(z)))
                        fh.write(z)
                os.replace(tmp, cp)
                self.cache_path = cp
                return cp
            except OSError as exc:
                self.cache_note = str(exc)
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        return None

    # ---- stage ----
    def stage(self, layout, progress=None):
        if progress is not None:
            progress("Speelvlak bepalen", 0.9)
        gc.disable()
        try:
            return build_stage(self.geo, layout.obst_layers, layout.obst_blocks, layout.heat_layers,
                               layout.heat_blocks, layout.floor_max, pre=self.pre, hidden=layout.hidden)
        finally:
            gc.freeze()
            gc.enable()

    # ---- aanwijzen ----
    def prepare_pick(self):
        """Zoekindex van alle lijnen op de plattegrond (eenmalig, mag in een achtergrondthread)."""
        with self._pick_lock:
            if self._pick is not None:
                return self._pick
            geo = self.geo
            xy = array.array("d")
            gg = array.array("i")
            lim = 0.02
            for (a, b), g, k in zip(geo.segs, geo.seg_g, self.pre["keep_s"]):
                if k and abs(a[0] - b[0]) + abs(a[1] - b[1]) > lim:
                    xy.extend((a[0], a[1], b[0], b[1]))
                    gg.append(g)
            for (a, b), g in self.pre["contours"]:
                if abs(a[0] - b[0]) + abs(a[1] - b[1]) > lim:
                    xy.extend((a[0], a[1], b[0], b[1]))
                    gg.append(g)
            B = PICK_BUCKET
            buckets = {}
            floor = math.floor
            for k in range(len(gg)):
                x0, y0, x1, y1 = xy[4 * k:4 * k + 4]
                i0, i1 = int(floor(min(x0, x1) / B)), int(floor(max(x0, x1) / B))
                j0, j1 = int(floor(min(y0, y1) / B)), int(floor(max(y0, y1) / B))
                if (i1 - i0 + 1) * (j1 - j0 + 1) <= 9:
                    for i in range(i0, i1 + 1):
                        for j in range(j0, j1 + 1):
                            lst = buckets.get((i, j))
                            if lst is None:
                                buckets[(i, j)] = [k]
                            else:
                                lst.append(k)
                else:                                 # lange lijn: alleen de vakken langs de lijn
                    n = int(math.hypot(x1 - x0, y1 - y0) / (B * 0.5)) + 1
                    seen = set()
                    for t in range(n + 1):
                        f = t / n
                        key = (int(floor((x0 + (x1 - x0) * f) / B)), int(floor((y0 + (y1 - y0) * f) / B)))
                        if key not in seen:
                            seen.add(key)
                            lst = buckets.get(key)
                            if lst is None:
                                buckets[key] = [k]
                            else:
                                lst.append(k)
            self._pick = (xy, gg, buckets)
            return self._pick

    @property
    def pick_ready(self):
        return self._pick is not None

    def pick(self, x, y, tol, skip=None):
        """Groep (index in geo.groups) van de lijn het dichtst bij (x, y), binnen tol meter; skip(groep) -> True
        om een groep over te slaan (verborgen). None als er niets is."""
        if self._pick is None:
            self.prepare_pick()
        xy, gg, buckets = self._pick
        B = PICK_BUCKET
        best = None
        bd = tol * tol
        seen = set()
        for i in range(int(math.floor((x - tol) / B)), int(math.floor((x + tol) / B)) + 1):
            for j in range(int(math.floor((y - tol) / B)), int(math.floor((y + tol) / B)) + 1):
                for k in buckets.get((i, j), ()):
                    if k in seen:
                        continue
                    seen.add(k)
                    g = gg[k]
                    if skip is not None and skip(g):
                        continue
                    x0, y0, x1, y1 = xy[4 * k], xy[4 * k + 1], xy[4 * k + 2], xy[4 * k + 3]
                    dx, dy = x1 - x0, y1 - y0
                    ll = dx * dx + dy * dy
                    t = 0.0 if ll < 1e-12 else max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / ll))
                    ex, ey = x0 + dx * t - x, y0 + dy * t - y
                    d = ex * ex + ey * ey
                    if d <= bd:
                        bd = d
                        best = g
        return best

    def target(self, g, level="outer"):
        """Doel van een klik: level 'outer' = buitenste blok (anders de laag), 'inner' = binnenste blok,
        'layer' = de laag. -> ("B"/"L", naam)."""
        lay, path = self.geo.groups[g]
        if level == "layer" or not path:
            return ("L", lay)
        return ("B", path[-1] if level == "inner" else path[0])

    def members(self, target):
        """Alle groepen die bij een laag of blok horen (alle exemplaren van een blok)."""
        kind, name = target
        return [g for g, (lay, path) in enumerate(self.geo.groups)
                if (lay == name if kind == "L" else name in path)]

    def info(self, target):
        """Gegevens van een laag/blok voor het venster Info."""
        kind, name = target
        layers = set()
        blocks = set()
        for g in self.members(target):
            lay, path = self.geo.groups[g]
            layers.add(lay)
            blocks.update(path)
        blocks.discard(name)
        counts = self.pre["counts"][0 if kind == "L" else 1].get(name, [0, 0])
        segs = self.pre["preview"].get(target, [])
        size = None
        if segs:
            xs = [v for sg in segs for v in (sg[0], sg[2])]
            ys = [v for sg in segs for v in (sg[1], sg[3])]
            size = (min(xs), min(ys), max(xs), max(ys))
        return {"kind": kind, "name": name, "lines": counts[0], "faces": counts[1], "layers": sorted(layers),
                "blocks": sorted(blocks), "bbox": size}

    def outline(self, target):
        return self.pre["preview"].get(target, [])

    def outline_all(self, target):
        """Alle lijnen van een laag/blok (niet alleen de langste): voor een podium dat uit losse lijnen bestaat (v0.036)."""
        kind, name = target
        mine = [name == lay if kind == "L" else name in path for lay, path in self.geo.groups]
        out = [(a[0], a[1], b[0], b[1]) for (a, b), g, k in zip(self.geo.segs, self.geo.seg_g, self.pre["keep_s"])
               if k and mine[g] and abs(a[0] - b[0]) + abs(a[1] - b[1]) > 0.02]
        out += [(a[0], a[1], b[0], b[1]) for (a, b), g in self.pre["contours"] if mine[g]]
        return out


def _pack_geo(geo):
    """FlatGeometry -> compacte arrays met unieke hoekpunten (voor de snelle kopie en gedeelde tuples)."""
    vidx = {}
    get = vidx.get
    verts = array.array("d")
    seg_i = array.array("i")
    tri_i = array.array("i")
    for out, items in ((seg_i, (p for sg in geo.segs for p in sg)), (tri_i, (p for t in geo.tris for p in t))):
        for p in items:
            i = get(p)
            if i is None:
                i = vidx[p] = len(vidx)
                verts.extend(p)
            out.append(i)
    return (verts, seg_i, array.array("i", geo.seg_g), tri_i, array.array("i", geo.tri_g), list(geo.groups))


def _unpack_geo(packed):
    """Compacte arrays -> FlatGeometry; elk uniek hoekpunt is één gedeelde tuple."""
    verts, seg_i, seg_g, tri_i, tri_g, groups = packed
    it = iter(verts)
    vt = list(zip(it, it, it))
    geo = FlatGeometry()
    si = iter(seg_i)
    geo.segs = [(vt[a], vt[b]) for a, b in zip(si, si)]
    ti = iter(tri_i)
    geo.tris = [(vt[a], vt[b], vt[c]) for a, b, c in zip(ti, ti, ti)]
    geo.seg_g = seg_g
    geo.tri_g = tri_g
    geo.groups = list(groups)
    return geo


def load_stage(path, unit=None, progress=None, obst_layers=(), obst_blocks=(), floor_layers=(), floor_blocks=(),
               floor_max=None):
    """DXF -> StageModel inclusief heatmapraster. Mag in een achtergrondthread draaien.
    progress(fase, fractie) wordt af en toe aangeroepen. obst_layers / obst_blocks: wat een obstakel is.
    -> (stage, eenheid, aantal lijnen, aantal vlakken). Gooit een fout als de DXF onbruikbaar is."""
    def report(phase, frac):
        if progress is not None:
            progress(phase, frac)
    gc.disable()          # miljoenen tijdelijke objecten: geen GC-pauzes tijdens het laden
    try:
        data = dxf_read(path, lambda f: report("Lezen", f * 0.7))
        if unit is None:
            unit = INSUNITS_MAP.get(data.insunits, "mm")
        report("Geometrie opbouwen", 0.75)
        geo = dxf_flatten(data, DXF_UNITS[unit])
        data = None
        report("Speelvlak bepalen", 0.88)
        stage = build_stage(geo, obst_layers, obst_blocks, floor_layers, floor_blocks, floor_max)
        nseg, ntri = len(geo.segs), len(geo.tris)
        geo = None                             # geheugen direct vrijgeven
        return stage, unit, nseg, ntri
    finally:
        gc.freeze()       # stage-objecten nooit meer laten scannen: geen haperingen achteraf
        gc.enable()


def project_to_dict(project, dxf, unit, target_h, res_name, heat_mode, cameras, obstacles=(),
                    obst_layers=(), obst_blocks=(), multicam=False, floor_layers=(), floor_blocks=(), zones=(),
                    context=True, floor_max=None, zones_pdf=True, persons=(), info=None, parts=None, hidden=(), quality=None, fm_origin=None):
    return {
        "app": APP_NAME,
        "version": VERSION,
        "project": project,
        "dxf": dxf,
        "unit": unit,
        "target_height": target_h,
        "resolution": res_name,
        "heatmap": heat_mode,
        "multicam": bool(multicam),
        "cameras": [c.to_dict() for c in cameras],
        "obstacles": [o.to_dict() for o in obstacles],
        "obstacle_layers": sorted(obst_layers),
        "obstacle_blocks": sorted(obst_blocks),
        "floor_layers": sorted(floor_layers),
        "floor_blocks": sorted(floor_blocks),
        "zones": [z.to_dict() for z in zones],
        "context": bool(context),
        "floor_max": floor_max,
        "zones_pdf": bool(zones_pdf),
        "persons": [p.to_dict() for p in persons],
        "info": project_info(info),
        "pdf_parts": pdf_parts(parts),
        "hidden": [[k, n] for k, n in sorted(set((k, n) for k, n in hidden))],
        "quality": None if quality is None else list(quality),     # v0.033: eigen grenzen [Goed, Matig]; None = ijking
        "fm_origin": list(valid_origin(fm_origin)),                # v0.034: nulpunt van Follow-Me in de tekening
    }


def project_from_dict(data):
    """Projectbestand -> nette waarden, inclusief omzetting van oudere versies."""
    res_name = data.get("resolution")
    if res_name == "1920 x 1080":              # projecten van v0.001-v0.004
        res_name = DEFAULT_RES
    if res_name not in RESOLUTIONS:
        res_name = DEFAULT_RES
    heat = data.get("heatmap", "selected")
    heat = HEAT_KEY.get(heat, heat)             # tot v0.009 stond hier het label
    heat = {"best": "selected", "count": "selected"}.get(heat, heat)   # vervallen in v0.011
    if heat not in HEAT_LABEL:
        heat = "selected"
    multicam = bool(data.get("multicam", False))
    if heat in HEAT_MULTICAM and not multicam:
        heat = "selected"
    try:
        target_h = float(data.get("target_height", 1.5))
    except (TypeError, ValueError):
        target_h = 1.5
    return {
        "project": str(data.get("project", "")),
        "dxf": str(data.get("dxf", "")),
        "unit": data.get("unit") if data.get("unit") in DXF_UNITS else None,
        "target_h": target_h,
        "resolution": res_name,
        "heatmap": heat,
        "multicam": multicam,
        "cameras": [Camera.from_dict(c) for c in data.get("cameras", [])],
        "obstacles": [Obstacle.from_dict(o) for o in data.get("obstacles", []) if isinstance(o, dict)],
        "obst_layers": [str(v) for v in data.get("obstacle_layers", [])],
        "obst_blocks": [str(v) for v in data.get("obstacle_blocks", [])],
        "floor_layers": [str(v) for v in data.get("floor_layers", [])],
        "floor_blocks": [str(v) for v in data.get("floor_blocks", [])],
        "zones": [HeatZone.from_dict(z) for z in data.get("zones", []) if isinstance(z, dict)],
        "context": bool(data.get("context", True)),
        "floor_max": _num_or_none(data.get("floor_max")),
        "hidden": [(str(k), str(n)) for k, n in data.get("hidden", []) if k in ("L", "B")],
        "zones_pdf": bool(data.get("zones_pdf", True)),
        "persons": [Person.from_dict(p) for p in data.get("persons", []) if isinstance(p, dict)],
        "info": project_info(data.get("info")),              # v0.028; oud bestand: revisie 1, rest leeg
        "pdf_parts": pdf_parts(data.get("pdf_parts")),       # v0.028; oud bestand: alles aan
        "quality": valid_thresholds(data.get("quality")),    # v0.033; oud bestand: de ijking
        "fm_origin": valid_origin(data.get("fm_origin")),    # v0.034; oud bestand: zelfde nulpunt
    }


def _num_or_none(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def fetch_latest_version():
    """Versie uit version.json op GitHub (gooit een fout zonder internet)."""
    req = urllib.request.Request(VERSION_URL + "?t=%d" % int(time.time()),
                                 headers={"User-Agent": APP_ID, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8")).get("version")


def download_file(url, target, report=None):
    req = urllib.request.Request(url, headers={"User-Agent": APP_ID})
    with urllib.request.urlopen(req, timeout=30) as resp, open(target, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        got = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            out.write(chunk)
            got += len(chunk)
            if total and report is not None:
                report(got / total)
    return target


def run_in_background(root, work, on_done, on_progress=None, interval=100, log_errors=True):
    """Voert work(report) uit in een thread; on_progress(*args) en on_done(resultaat, fout)
    worden in de interface-thread aangeroepen (via root.after, nooit vanuit de thread zelf)."""
    state = {"done": False, "result": None, "error": None, "progress": None}

    def report(*args):
        state["progress"] = args

    def worker():
        try:
            state["result"] = work(report)
        except Exception as exc:
            if log_errors:
                write_crash(type(exc), exc, exc.__traceback__, "achtergrond")
            state["error"] = exc
        state["done"] = True

    def poll():
        if on_progress is not None and state["progress"] is not None:
            on_progress(*state["progress"])
        if state["done"]:
            on_done(state["result"], state["error"])
        else:
            root.after(interval, poll)

    threading.Thread(target=worker, daemon=True).start()
    root.after(interval, poll)


def perf_summary(rows):
    """Samenvatting van het meetlog: ververs-stappen tijdens slepen (aantal per seconde, ms per onderdeel)."""
    drag = [(t, v) for t, kind, dr, v in rows if kind == "render" and dr]
    if len(drag) < 2:
        return "Samenvatting: te weinig ververs-stappen tijdens slepen gemeten (sleep een camera terwijl het meten aan staat)."

    def med(vals):
        vals = sorted(vals)
        return vals[len(vals) // 2] * 1000.0

    gaps = [b[0] - a[0] for a, b in zip(drag, drag[1:])]
    keys = [k for k in ("totaal", "analyse", "heatmap", "hm_maken", "hm_tonen", "lijst", "vormen", "cameras", "waarden",
                        "rest", "overig", "tekenen") if k in drag[0][1]]
    per = "  ".join("%s %.0f ms" % (k, med([v[k] for _t, v in drag])) for k in keys)
    view = [v["rekenen"] + v["tekenen"] for _t, kind, _d, v in [(r[0], r[1], r[2], r[3]) for r in rows]
            if kind == "camerabeeld"]
    rate = 1.0 / max(1e-6, sorted(gaps)[len(gaps) // 2])
    line1 = "Samenvatting: %.1f verversingen per seconde tijdens slepen (%d stappen, %s)" % (
        rate, len(drag), "OK" if rate >= 8 else "TE TRAAG, grens 8 per seconde")
    line2 = "  mediaan per stap: " + per
    if view:
        line2 += "  |  camerabeeld %.0f ms" % med(view)
    return line1 + "\n" + line2


HALL_TIP_SHORT = "tip: kies een tracking area"
HALL_TIP = "Tip: geef deze camera een tracking area. Dan zie je ook hoeveel hij daarvan mist."


def draw_hatch(cv, x0, y0, x1, y1, tags="split", step=5):
    """Rode schuine arcering in een rechthoek op een canvas: 'dit stuk mist de camera' (v0.036)."""
    h = y1 - y0
    c = x0 - h
    while c < x1:
        a, b = max(c, x0), min(c + h, x1)
        if b > a:
            cv.create_line(a, y1 - (a - c), b, y1 - (b - c), fill=GAP_COLOR, width=2, tags=tags)
        c += step


def draw_split_bar(cv, x, y, w, h, split, tags="split", hall=False):
    """Balk met de verdeling (zie split_parts) op een canvas; alles boven 0 blijft minstens 2 px zichtbaar. Mist de camera
    veel, dan is dat stuk rood gearceerd (v0.036)."""
    x0 = float(x)
    miss = None
    for name, v, _t, col in split_parts(split):
        x1 = min(x + w, max(x0 + 2, x0 + w * v / 100.0))
        cv.create_rectangle(x0, y, x1, y + h, fill=col, outline="", tags=tags)
        if miss is None and name in (tx("sp_blocked"), tx("sp_out")):
            miss = x0
        x0 = x1
    if miss is not None and miss_text(split, hall):
        draw_hatch(cv, miss, y, x0, y + h, (tags if isinstance(tags, tuple) else (tags,)) + ("mist",))


def draw_name_tag(cv, x, y, text, color, size=9, tags="cam", taken=None):
    """Cameranaam op een eigen bordje (v0.035: op een drukke tekening niet te lezen). (x, y) = midden links van de tekst.
    taken = lijst met al geplaatste bordjes; bij overlap schuift dit bordje eronder."""
    t = cv.create_text(x + 5, y, text=text, anchor="w", fill=COL_TEXT, font=(FONT_FAMILY, size, "bold"), tags=tags)
    x0, y0, x1, y1 = cv.bbox(t)
    box = [x0 - 5, y0 - 1, x1 + 5, y1 + 1]
    for _ in range(12):
        hit = next((b for b in taken or () if box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3]), None)
        if hit is None:
            break
        dy = hit[3] + 2 - box[1]
        cv.move(t, 0, dy)
        box[1] += dy
        box[3] += dy
    if taken is not None:
        taken.append(tuple(box))
    r_ = cv.create_rectangle(*box, fill=COL_CARD, outline=color, width=2, tags=tags)
    cv.tag_raise(t, r_)
    return tuple(box)


def draw_ortho_overlay(cv, scene, to_px, w, h, view):
    """Doelhoogte, vloer, handmatige obstakels en camera's met kijkkegel op een aanzicht-canvas."""
    for z, col, txt, dash in ((scene["floor"], "#6B7A90", "vloer %s m" % fmt(scene["floor"], 2), (2, 3)),
                              (scene["target"], ORTHO_TARGET, "doelhoogte %s m" % fmt(scene["target"], 2), (6, 4))):
        _x, y = to_px(0.0, z)
        cv.create_line(0, y, w, y, fill=col, dash=dash)
        cv.create_text(8, y - 3, text=txt, anchor="sw", fill=col, font=(FONT_FAMILY, 8, "bold"))
    for (h0, v0, h1, v1), name in scene["boxes"]:
        a = to_px(h0, v1)
        b = to_px(h1, v0)
        cv.create_rectangle(a[0], a[1], b[0], b[1], fill=OBST_FILL, outline=OBST_LINE)
        cv.create_text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, text=name, fill=COL_TEXT, font=(FONT_FAMILY, 8))
    taken = []
    for c in scene["cams"]:
        p = to_px(*c["pos"])
        ends = [to_px(*q) for q in c["corners"]]
        for e in ends:
            cv.create_line(p[0], p[1], e[0], e[1], fill=c["color"], dash=(4, 3))
        pts = []
        for e in ends + ends[:1]:
            pts.extend(e)
        cv.create_line(*pts, fill=c["color"], width=2)
        m = to_px(*c["mid"])
        cv.create_line(p[0], p[1], m[0], m[1], fill=c["color"], width=2, arrow="last")
        cv.create_oval(p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6, fill=c["color"], outline="#FFFFFF", width=2)
        draw_name_tag(cv, p[0] + 10, p[1] - 14, c["name"], c["color"], 9, tags="camname", taken=taken)
    cv.create_text(w - 10, 10, anchor="ne", fill=COL_MUTED, font=(FONT_FAMILY, 9),
                   text={"front": "Vooraanzicht – vanuit de zaal (X / hoogte)",
                         "side": "Zijaanzicht – zaal links, podium rechts (Y / hoogte)"}.get(view, ""))


# ===========================================================================
#  PERSONEN: meetpoppen (v0.026). Tellen niet mee voor heatmap/dekking en blokkeren geen zicht.
# ===========================================================================
PERSON_MIN_H, PERSON_MAX_H = 0.5, 2.5   # m; lengte van een persoon
PERSON_R = 0.25                         # m; straal van het rondje op de plattegrond
PERSON_MIN_PX = 7.0                     # px; minimale straal van dat rondje op het scherm (v0.028.3; was 5)
PERSON_HIT_PX = 9                       # px; klikken binnen zoveel pixels pakt de persoon ook als hij klein is
PERSON_HIDDEN = "#8A939F"               # kleur van een verborgen deel (achter een obstakel)
PERSON_OUT = "#B9C1CC"                  # persoon niet in beeld van de camera
PERSON_EDGE = "#1E2A38"
PERSON_SAMPLES = (0.04, 0.28, 0.53, 0.75, 0.93)   # zichtlijn-punten als deel van de lengte: voeten .. hoofd
_PL = (0.35, -0.45, 0.82)
PERSON_LIGHT = tuple(v / math.sqrt(sum(c * c for c in _PL)) for v in _PL)   # licht van schuin boven/voor


def _part_box(cx, cy, z0, z1, w0, d0, w1=None, d1=None, skip=()):
    """Taps blok in lokale maten (x = opzij, y = kijkrichting, z = omhoog) -> (vlakken, middelpunt)."""
    w1 = w0 if w1 is None else w1
    d1 = d0 if d1 is None else d1
    b = [(cx - w0 / 2, cy - d0 / 2, z0), (cx + w0 / 2, cy - d0 / 2, z0), (cx + w0 / 2, cy + d0 / 2, z0),
         (cx - w0 / 2, cy + d0 / 2, z0)]
    t = [(cx - w1 / 2, cy - d1 / 2, z1), (cx + w1 / 2, cy - d1 / 2, z1), (cx + w1 / 2, cy + d1 / 2, z1),
         (cx - w1 / 2, cy + d1 / 2, z1)]
    faces = {"back": [b[0], b[1], t[1], t[0]], "right": [b[1], b[2], t[2], t[1]], "front": [b[2], b[3], t[3], t[2]],
             "left": [b[3], b[0], t[0], t[3]], "top": [t[0], t[1], t[2], t[3]], "bottom": [b[3], b[2], b[1], b[0]]}
    return [f for k, f in faces.items() if k not in skip], (cx, cy, (z0 + z1) / 2.0)


def _person_template():
    """Mensfiguur van 1,80 m als vlakken in lokale maten -> [(punten, buitenkant-normaal)]. 41 vlakken:
    voeten, benen, romp, armen en een hoofd (zeskantige dubbele piramide). Vlak gekleurd, licht en snel."""
    parts = []
    for sx in (-1, 1):
        parts.append(_part_box(0.10 * sx, 0.05, 0.0, 0.08, 0.10, 0.26, skip=("bottom", "back")))
        parts.append(_part_box(0.10 * sx, 0.0, 0.08, 0.92, 0.12, 0.13, 0.16, 0.18, skip=("top", "bottom")))
        parts.append(_part_box(0.265 * sx, 0.0, 0.82, 1.44, 0.08, 0.10, 0.10, 0.11, skip=("top", "bottom")))
    parts.append(_part_box(0.0, 0.0, 0.90, 1.48, 0.34, 0.20, 0.44, 0.22, skip=("bottom",)))
    zc, rh, vh = 1.665, 0.105, 0.135
    ring = [(rh * math.cos(math.radians(30 + 60 * k)), 0.01 + rh * math.sin(math.radians(30 + 60 * k)), zc)
            for k in range(6)]
    top, bot = (0.0, 0.01, zc + vh), (0.0, 0.01, zc - vh)
    head = []
    for k in range(6):
        a, b = ring[k], ring[(k + 1) % 6]
        head.append([a, b, top])
        head.append([b, a, bot])
    parts.append((head, (0.0, 0.01, zc)))
    out = []
    for faces, c in parts:
        for f in faces:
            p0, p1, p2 = f[0], f[1], f[2]
            ax, ay, az = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            bx, by, bz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            n = [ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx]
            ln = math.sqrt(sum(v * v for v in n)) or 1.0
            n = [v / ln for v in n]
            m = [sum(p[k] for p in f) / len(f) for k in range(3)]
            if sum(n[k] * (m[k] - c[k]) for k in range(3)) < 0:
                n = [-v for v in n]
            out.append((f, tuple(n)))
    return out


PERSON_TEMPLATE = _person_template()


class Person:
    """Meetpop: x, y = waar hij staat, h = lengte (m), rot = kijkrichting in graden met de klok mee (zoals pan;
    0 = +Y). De hoogte waarop hij staat volgt uit de tekening (person_floor), niet uit het bestand.
    w en d (vaste maat van het rondje) zijn er voor de draaigreep en de gedeelde vormen-code."""

    FIELDS = ("x", "y", "h", "rot")

    def __init__(self, name="Persoon 1", x=0.0, y=0.0, h=PERSON_HEIGHT, rot=180.0):
        self.name = name
        self.x, self.y = x, y
        self.h = h
        self.rot = rot
        self.w = self.d = 2.0 * PERSON_R

    def to_dict(self):
        out = {"name": self.name}
        for k in self.FIELDS:
            out[k] = getattr(self, k)
        return out

    @staticmethod
    def from_dict(d):
        p = Person()
        if "name" in d:
            p.name = str(d["name"])
        for k in Person.FIELDS:
            if k in d:
                try:
                    setattr(p, k, float(d[k]))
                except (TypeError, ValueError):
                    pass
        p.h = min(PERSON_MAX_H, max(PERSON_MIN_H, p.h))
        p.rot %= 360.0
        return p

    def copy(self):
        return Person.from_dict(self.to_dict())

    def key(self):
        return tuple(round(getattr(self, k), 4) for k in self.FIELDS)

    def corners(self):
        return Obstacle.corners(self)

    def contains(self, x, y):
        return math.hypot(x - self.x, y - self.y) <= PERSON_R * 1.3

    def mesh(self, z0):
        """Vlakken in de wereld -> [(punten, normaal, deel van de lengte bij het midden van het vlak)]."""
        s = self.h / PERSON_HEIGHT
        ex, ey = shape_axes(self)
        x0, y0 = self.x, self.y
        out = []
        for pts, (nx, ny, nz) in PERSON_TEMPLATE:
            wp = [(x0 + s * (lx * ex[0] + ly * ey[0]), y0 + s * (lx * ex[1] + ly * ey[1]), z0 + s * lz)
                  for lx, ly, lz in pts]
            n = (nx * ex[0] + ny * ey[0], nx * ex[1] + ny * ey[1], nz)
            frac = sum(p[2] for p in pts) / len(pts) / PERSON_HEIGHT
            out.append((wp, n, frac))
        return out


def person_floor(stage, blocks, zones, x, y):
    """Waar staat een persoon op -> (z, tekst). Een blok gaat voor (hij staat erbovenop: snappen), dan een
    getekend gebied, dan het speelvlak uit de DXF, dan elke vloer uit de DXF."""
    best = None
    for o in blocks:
        if o.contains(x, y) and (best is None or o.z + o.h > best[0]):
            best = (o.z + o.h, "blok %s" % o.name)
    if best is not None:
        return best
    if stage is None:
        return 0.0, "vloer"
    for zn in reversed(list(zones)):
        if zn.contains(x, y):
            z = _floor_sample(stage.floor_low_at if zn.level == "bottom" else stage.height_at, x, y)
            if z is None:
                z = _floor_sample(stage.floor_all_at, x, y)
            return (zn.z if z is None else z), zn.name
    z = _floor_sample(stage.height_at, x, y)
    if z is not None:
        return z, "speelvlak (DXF)"
    z = _floor_sample(stage.floor_all_at, x, y)
    if z is not None:
        return z, "vloer (DXF)"
    return stage.surface_z, "standaard vloer"


def person_default_rot(x, y, cameras):
    """Standaard kijkt een persoon naar de zaal: naar het midden van de camera's (5° stappen); zonder camera's
    naar -Y."""
    if not cameras:
        return 180.0
    cx = sum(c.x for c in cameras) / len(cameras)
    cy = sum(c.y for c in cameras) / len(cameras)
    if math.hypot(cx - x, cy - y) < 1e-6:
        return 180.0
    return (round(math.degrees(math.atan2(cx - x, cy - y)) / ROT_STEP) * ROT_STEP) % 360.0


def _segment_cells(x0, y0, x1, y1, c):
    """Vakken (i, j) van c x c m die het lijnstuk op de plattegrond raakt (Amanatides-Woo)."""
    i, j = int(math.floor(x0 / c)), int(math.floor(y0 / c))
    ie, je = int(math.floor(x1 / c)), int(math.floor(y1 / c))
    dx, dy = x1 - x0, y1 - y0
    si = 1 if dx > 0 else -1
    sj = 1 if dy > 0 else -1
    inf = float("inf")
    tdx = abs(c / dx) if dx else inf
    tdy = abs(c / dy) if dy else inf
    tmx = (((i + (si > 0)) * c - x0) / dx) if dx else inf
    tmy = (((j + (sj > 0)) * c - y0) / dy) if dy else inf
    out = [(i, j)]
    for _ in range(abs(ie - i) + abs(je - j)):
        if tmx < tmy:
            i += si
            tmx += tdx
        else:
            j += sj
            tmy += tdy
        out.append((i, j))
    return out


class OccIndex:
    """Vlakken die het zicht blokkeren in vakken van 1 x 1 m op de plattegrond: snel losse zichtlijnen controleren
    (personen), los van de indeling van de zichtlijn-module. Zelfde regels: vlakken vlak bij de camera en het
    doelpunt zelf tellen niet (OCC_NEAR, OCC_EPS)."""

    CELL = 1.0

    def __init__(self, tris):
        self.tris = tris
        idx = {}
        c = self.CELL
        for k, t in enumerate(tris):
            xs = (t[0][0], t[1][0], t[2][0])
            ys = (t[0][1], t[1][1], t[2][1])
            for i in range(int(math.floor(min(xs) / c)), int(math.floor(max(xs) / c)) + 1):
                for j in range(int(math.floor(min(ys) / c)), int(math.floor(max(ys) / c)) + 1):
                    lst = idx.get((i, j))
                    if lst is None:
                        idx[(i, j)] = [k]
                    else:
                        lst.append(k)
        self.idx = idx

    def blocked(self, origin, target):
        ox, oy, oz = origin
        dx, dy, dz = target[0] - ox, target[1] - oy, target[2] - oz
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist < 1e-9:
            return False
        tmin = OCC_NEAR / dist
        tmax = 1.0 - OCC_EPS
        seen = set()
        tris = self.tris
        for cell in _segment_cells(ox, oy, target[0], target[1], self.CELL):
            for k in self.idx.get(cell, ()):
                if k in seen:
                    continue
                seen.add(k)
                (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = tris[k]
                e1x, e1y, e1z = x2 - x1, y2 - y1, z2 - z1
                e2x, e2y, e2z = x3 - x1, y3 - y1, z3 - z1
                px = dy * e2z - dz * e2y
                py = dz * e2x - dx * e2z
                pz = dx * e2y - dy * e2x
                det = e1x * px + e1y * py + e1z * pz
                if -1e-12 < det < 1e-12:
                    continue
                inv = 1.0 / det
                tx, ty, tz = ox - x1, oy - y1, oz - z1
                u = (tx * px + ty * py + tz * pz) * inv
                if u < 0.0 or u > 1.0:
                    continue
                qx = ty * e1z - tz * e1y
                qy = tz * e1x - tx * e1z
                qz = tx * e1y - ty * e1x
                v = (dx * qx + dy * qy + dz * qz) * inv
                if v < 0.0 or u + v > 1.0:
                    continue
                tt = (e2x * qx + e2y * qy + e2z * qz) * inv
                if tmin < tt < tmax:
                    return True
        return False


def person_in_camera(person, z0, cam, res, occ=None):
    """Hoe ziet camera cam deze persoon -> dict:
      px      lengte in Follow-Me-pixels, echt gemeten in het beeld van voeten tot kruin (lensvervorming en kanteling
              tellen mee); None als voeten of kruin buiten het lensmodel vallen
      pxm     px/m op halve hoogte (zelfde maat als de heatmap); quality = naam van de klasse, color = kleur
      frame   "in" / "deels" / "uit": hoeveel van de zichtlijn-punten op de sensor vallen
      hidden  per zichtlijn-punt True als een obstakel ervoor zit (None zonder obstakels / niet berekend)
      state   tekst: zichtbaar / deels verborgen / verborgen / deels in beeld / niet in beeld"""
    pc = PosedCamera(cam, res)
    x, y, h = person.x, person.y, person.h
    a = pc.project(x, y, z0)
    b = pc.project(x, y, z0 + h)
    px = None if a is None or b is None else math.hypot(a[0] - b[0], a[1] - b[1]) * pc.scale
    k = pc.lens.kernel(*pc._to_cam(x, y, z0 + h / 2.0))
    dist = math.sqrt((x - cam.x) ** 2 + (y - cam.y) ** 2 + (z0 + h / 2.0 - cam.z) ** 2)
    pxm = k[2] * pc.scale / dist if k is not None and dist > 1e-6 else None
    pts = [(x, y, z0 + f * h) for f in PERSON_SAMPLES]
    on = [s is not None for s in pc.sample_points(pts)]
    frame = "in" if all(on) else ("uit" if not any(on) else "deels")
    hidden = None
    if occ is not None:
        org = (cam.x, cam.y, cam.z)
        hidden = [occ.blocked(org, p) for p in pts]
    if frame == "uit":
        state = "niet in beeld"
    elif hidden is not None and all(hd for hd, o in zip(hidden, on) if o):
        state = "verborgen"
    elif hidden is not None and any(hd for hd, o in zip(hidden, on) if o):
        state = "deels verborgen"
    elif frame == "deels":
        state = "deels in beeld"
    else:
        state = "zichtbaar"
    return {"px": px, "pxm": pxm, "quality": quality_name(pxm) if pxm else "-",
            "color": quality_color(pxm) if pxm and frame != "uit" else PERSON_OUT, "frame": frame,
            "hidden": hidden, "state": state}


def person_label(info, short=False):
    """'52 px · Matig' (+ ' · deels verborgen' als dat zo is)."""
    if info["frame"] == "uit" or info["px"] is None:
        return "niet in beeld"
    txt = "%d px" % round(info["px"]) if short else "%d px · %s" % (round(info["px"]), info["quality"])
    if info["state"] not in ("zichtbaar",):
        txt += " · " + info["state"]
    return txt


def _shade(col, f):
    r, g, b = _rgb(col)
    return "#%02X%02X%02X" % (min(255, int(r * f)), min(255, int(g * f)), min(255, int(b * f)))


def _mix(col, other, t):
    a, b = _rgb(col), _rgb(other)
    return "#%02X%02X%02X" % tuple(int(a[k] * (1 - t) + b[k] * t) for k in range(3))


def person_face_color(base, n, hidden_part):
    lit = 0.62 + 0.45 * max(0.0, n[0] * PERSON_LIGHT[0] + n[1] * PERSON_LIGHT[1] + n[2] * PERSON_LIGHT[2])
    return _shade(PERSON_HIDDEN if hidden_part else _mix(base, "#FFFFFF", 0.25), lit)


def _hidden_for(frac, hidden):
    if not hidden:
        return False
    best = min(range(len(PERSON_SAMPLES)), key=lambda k: abs(PERSON_SAMPLES[k] - frac))
    return hidden[best]


def person_polys_camera(person, z0, pc, sx, sy, ox, oy, info):
    """Vlakken van een persoon in een camerabeeld -> [(punten op het canvas, kleur)] van ver naar dichtbij.
    sx, sy = canvaspixels per kalibratiepixel, ox, oy = linkerbovenhoek van het beeld op het canvas."""
    cx, cy, cz = pc.cam.x, pc.cam.y, pc.cam.z
    out = []
    for pts, n, frac in person.mesh(z0):
        m = [sum(p[k] for p in pts) / len(pts) for k in range(3)]
        if n[0] * (cx - m[0]) + n[1] * (cy - m[1]) + n[2] * (cz - m[2]) <= 0:
            continue                                        # achterkant
        flat = []
        for p in pts:
            q = pc.project(*p)
            if q is None:
                flat = None
                break
            flat.extend((ox + q[0] * sx, oy + q[1] * sy))
        if flat is None:
            continue
        depth = (m[0] - cx) ** 2 + (m[1] - cy) ** 2 + (m[2] - cz) ** 2
        out.append((depth, flat, person_face_color(info["color"], n, _hidden_for(frac, info["hidden"]))))
    out.sort(key=lambda r: -r[0])
    return [(flat, col) for _d, flat, col in out]


def person_polys_ortho(person, z0, view, to_px, color):
    """Vlakken van een persoon in een voor- of zijaanzicht -> [(punten, kleur)] van ver naar dichtbij."""
    if view == "front":                     # vanuit de zaal: kijkt langs +Y
        look, mp, depth = (0.0, 1.0, 0.0), (lambda p: (p[0], p[2])), (lambda m: -m[1])
    else:                                   # zijaanzicht: kijkt langs -X
        look, mp, depth = (-1.0, 0.0, 0.0), (lambda p: (p[1], p[2])), (lambda m: m[0])
    out = []
    for pts, n, _frac in person.mesh(z0):
        if n[0] * look[0] + n[1] * look[1] + n[2] * look[2] >= 0:
            continue
        m = [sum(p[k] for p in pts) / len(pts) for k in range(3)]
        flat = []
        for p in pts:
            flat.extend(to_px(*mp(p)))
        out.append((depth(m), flat, person_face_color(color, n, False)))
    out.sort(key=lambda r: r[0])
    return [(flat, col) for _d, flat, col in out]


# ===========================================================================
#  VORMEN: handmatige blokken en getekende gebieden (één gedeeld onderdeel)
# ===========================================================================
class ShapeSet:
    """Een lijst getekende rechthoeken (blokken of gebieden) met hun lijst, eigenschappenvelden en tekening.

    Interface voor de App:
      items, sel          -> de vormen en de geselecteerde index (None = niets)
      build_list(parent)  -> lijst + knoppen (+ Nieuw / Kopie / Wissen) in het tabblad
      build_props(parent) -> eigenschappenvelden; frame in .props
      refresh(), select(i), load(), apply(reload=True)  -> lijst bijwerken / kiezen / velden <-> vorm
      add(), dup(), delete(), at(wx, wy), place_at(wx, wy), from_rubber(x0, y0, x1, y1), draw()
      moved(), resized(), released()  -> na slepen: velden + tekening + herberekening
      start_place()       -> modus 'klik waar hij moet komen'
    Alles wat per soort verschilt staat in de klasse-eigenschappen hieronder (BlockSet / AreaSet)."""

    KEY = ""                     # tabblad-sleutel en greep-soort ("obst" / "zone")
    TAB = 0                      # index van het tabblad
    NOUN = ""                    # in statusteksten ("blok" / "gebied")
    NEW_NAME = ""                # naam van een nieuwe vorm: "<NEW_NAME> <n>"
    DEL_WORD = ""                # "<DEL_WORD> 'naam' verwijderen?"
    PROPS_TITLE = ""
    MIN_APPLY = 0.01             # kleinste maat bij typen
    MIN_HANDLE = 0.1             # kleinste maat bij slepen met een greep
    MIN_DRAW = 0.1               # kleinste maat bij een getrokken rechthoek
    SMALL = (3.0, 0.5)           # maat bij alleen klikken
    DUP_DX = 1.0                 # kopie zoveel meter naar rechts
    TAGS = ("analysis",)         # wat opnieuw moet na een wijziging
    LIVE_TYPING = False          # wijzigingen al toepassen tijdens het typen
    LABELS = ()
    NUDGE = {}
    POS = {}
    TREE = ("", "", 140, 130)    # kop naam, kop maat, breedte naam, breedte maat
    ADD_TEXT = "+ Nieuw"
    PRESS_ANY_TAB = False        # ook vastpakken als het eigen tabblad niet open is

    def __init__(self, app):
        self.app = app
        self.items = []
        self.sel = None
        self._typing_job = None

    # ---- opbouw ----
    def build_list(self, parent):
        bar = ttk.Frame(parent, style="Inner.TFrame")
        bar.pack(side="bottom", fill="x")
        frame = ttk.Frame(parent, style="Inner.TFrame")
        frame.pack(fill="both", expand=True, pady=(6, 6))
        h0, h1, w0, w1 = self.TREE
        self.tree = ttk.Treeview(frame, columns=("size",), show="tree headings", height=5, selectmode="browse")
        self.tree.heading("#0", text=h0)
        self.tree.heading("size", text=h1)
        self.tree.column("#0", width=w0)
        self.tree.column("size", width=w1, anchor="center")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)
        self.tree.bind("<Delete>", lambda e: self.delete())
        self.btn_add = ttk.Button(bar, text=self.ADD_TEXT, style="Accent.TButton", command=self.add)
        self.btn_add.grid(row=0, column=0, sticky="ew")
        self.btn_dup = ttk.Button(bar, text="Kopie", style="Soft.TButton", command=self.dup)
        self.btn_dup.grid(row=0, column=1, sticky="ew", padx=6)
        self.btn_del = ttk.Button(bar, text="Wissen", style="Soft.TButton", command=self.delete)
        self.btn_del.grid(row=0, column=2, sticky="ew")
        for c in range(3):
            bar.columnconfigure(c, weight=1)
        for b in (self.btn_add, self.btn_dup, self.btn_del):
            b.configure(width=0)
        self.bar = bar

    def build_props(self, parent):
        app = self.app
        fr = ttk.Frame(parent, style="Inner.TFrame")
        self.props = fr
        self.var_name = tk.StringVar()
        self.vars = {k: tk.StringVar() for k, _l in self.LABELS}
        ttk.Label(fr, text="Naam", style="Muted.TLabel").grid(row=0, column=0, columnspan=6, sticky="w", pady=(6, 0))
        self.ent_name = ttk.Entry(fr, textvariable=self.var_name, width=14)
        self.ent_name.grid(row=1, column=0, columnspan=4, sticky="ew", padx=(0, 6))
        self.ent_name.bind("<Return>", lambda e: self.apply())
        self.ent_name.bind("<FocusOut>", lambda e: self.apply())
        self.entries = {}
        for key, lab in self.LABELS:
            r, c = self.POS[key]
            ttk.Label(fr, text=lab, style="Muted.TLabel").grid(row=r, column=c, columnspan=2, sticky="w", pady=(6, 0))
            e = ttk.Entry(fr, textvariable=self.vars[key], width=8)
            e.grid(row=r + 1, column=c, columnspan=2, sticky="ew", padx=(0, 6 if c < 4 else 0))
            e.bind("<Return>", lambda ev: self.apply())
            e.bind("<FocusOut>", lambda ev: self.apply())
            app._bind_nudge(e, lambda d, big, k=key: self.nudge(k, d, big))
            if self.LIVE_TYPING:
                e.bind("<KeyRelease>", self._on_typing, add="+")
            self.entries[key] = e
        for c in range(6):
            fr.columnconfigure(c, weight=1)
        row = self.build_extra(fr)
        self.btn_place = ttk.Button(fr, text="Plaats op tekening", style="Soft.TButton", command=self.start_place)
        self.btn_place.grid(row=row, column=0, columnspan=6, sticky="ew", pady=(10, 0))
        return fr

    def build_extra(self, fr):
        """Extra velden onder de maten; geeft de rij voor de knop 'Plaats op tekening'."""
        return 6

    def load_extra(self, o):
        pass

    def apply_extra(self, o):
        """Extra velden toepassen; True als de heatmap opnieuw moet."""
        return False

    # ---- lijst en selectie ----
    def size_text(self, o):
        return "%s x %s" % (fmt(o.w, 1), fmt(o.d, 1))

    def refresh(self):
        kids = self.tree.get_children()
        rebuild = len(kids) != len(self.items)
        if rebuild:
            self.tree.delete(*kids)
        for i, o in enumerate(self.items):
            if rebuild:
                self.tree.insert("", "end", iid=str(i), text="  " + o.name, values=(self.size_text(o),))
            else:
                self.tree.item(str(i), text="  " + o.name, values=(self.size_text(o),))
        if self.sel is not None and str(self.sel) in self.tree.get_children():
            if self.tree.selection() != (str(self.sel),):
                self.tree.selection_set(str(self.sel))

    def select(self, idx):
        self.sel = idx
        if idx is not None and str(idx) in self.tree.get_children():
            if self.tree.selection() != (str(idx),):
                self.tree.selection_set(str(idx))
            self.tree.see(str(idx))
        self.load()
        self.draw()

    def on_tree_select(self, _ev=None):
        s = self.tree.selection()
        if not s:
            return
        idx = int(s[0])
        if idx < len(self.items) and idx != self.sel:
            self.apply()
            self.select(idx)

    def current(self):
        return self.items[self.sel] if self.sel is not None and self.sel < len(self.items) else None

    # ---- velden ----
    def load(self):
        app = self.app
        app._loading_props = True
        o = self.current()
        if o is None:
            self.var_name.set("")
            for v in self.vars.values():
                v.set("")
        else:
            self.var_name.set(o.name)
            self.load_extra(o)
            for key, (_step, nd) in self.NUDGE.items():
                self.vars[key].set(fmt(getattr(o, key), nd))
        app._loading_props = False

    def apply(self, reload=True):
        o = self.current()
        if self.app._loading_props or o is None:
            return
        changed = False
        name = self.var_name.get().strip()
        if name and name != o.name:
            o.name = name
            changed = True
        if self.apply_extra(o):
            changed = True
        for key, (_step, nd) in self.NUDGE.items():
            text = self.vars[key].get().strip()
            if text == fmt(getattr(o, key), nd):
                continue
            try:
                v = parse_num(text)
            except ValueError:
                continue
            if key in ("w", "d", "h"):
                v = max(self.MIN_APPLY, v)
            if key == "rot":
                v = v % 360.0
            if abs(v - getattr(o, key)) > 1e-9:
                setattr(o, key, v)
                changed = True
        if changed:
            self.refresh()
            if reload:
                self.load()
            self.invalidate()

    def nudge(self, key, direction, big):
        o = self.current()
        if o is None:
            return
        step, nd = self.NUDGE[key]
        try:
            cur = parse_num(self.vars[key].get())
        except ValueError:
            cur = getattr(o, key)
        self.vars[key].set(fmt(cur + direction * step * (10 if big else 1), nd))
        self.apply()

    def _on_typing(self, ev):
        if ev.keysym in NAV_KEYS:
            return
        if self._typing_job is not None:
            self.app.root.after_cancel(self._typing_job)
        self._typing_job = self.app.root.after(450, self._apply_typed)

    def _apply_typed(self):
        self._typing_job = None
        self.apply(reload=False)

    def invalidate(self, **kw):
        self.app.invalidate(*self.TAGS, **kw)

    # ---- toevoegen, kopiëren, wissen, plaatsen ----
    def show_tab(self):
        if self.app._left_tab() != self.KEY:
            self.app.nb_left.select(self.TAB)
        if self.app.nb_vals.index("current") != TAB_PROPS:
            self.app.nb_vals.select(TAB_PROPS)            # eigenschappen in beeld (rechts)

    def add(self):
        """+ Blok / + Gebied: een rechthoek trekken op de tekening."""
        if self.app.stage is None:
            return
        self.show_tab()
        self.app.set_mode("draw_" + self.KEY)

    def dup(self):
        if self.sel is None:
            return
        src = self.items[self.sel]
        o = src.copy()
        o.name = src.name + " kopie"
        o.x += self.DUP_DX
        self.items.append(o)
        self.refresh()
        self.select(len(self.items) - 1)
        self.invalidate()

    def delete(self):
        o = self.current()
        if o is None:
            return
        if not messagebox.askyesno(APP_NAME, "%s '%s' verwijderen?" % (self.DEL_WORD, o.name)):
            return
        del self.items[self.sel]
        self.refresh()
        self.select(min(self.sel, len(self.items) - 1) if self.items else None)
        self.invalidate()

    def at(self, wx, wy):
        for i in range(len(self.items) - 1, -1, -1):
            if self.items[i].contains(wx, wy):
                return i
        return None

    def start_place(self):
        app = self.app
        o = self.current()
        if app.stage is None or o is None:
            return
        app.mode = "place_" + self.KEY
        app.canvas.configure(cursor="crosshair")
        app.status(self.place_text(o))

    def place_text(self, o):
        return ""

    def place_at(self, wx, wy):
        o = self.current()
        o.x, o.y = wx, wy
        self.place_z(o, wx, wy)
        self.app.set_mode(None)
        self.load()
        self.refresh()
        self.invalidate()

    def place_z(self, o, wx, wy):
        pass

    def new_shape(self, name, cx, cy, w, d):
        raise NotImplementedError

    def from_rubber(self, x0, y0, x1, y1):
        """Getrokken rechthoek -> nieuwe vorm (alleen klikken = standaardmaat rond dat punt)."""
        w = round(abs(x1 - x0) / SHAPE_STEP) * SHAPE_STEP
        d = round(abs(y1 - y0) / SHAPE_STEP) * SHAPE_STEP
        small = w < 0.3 and d < 0.3
        cx, cy = ((x0, y0) if small else ((x0 + x1) / 2.0, (y0 + y1) / 2.0))
        names = {o.name for o in self.items}
        k = len(self.items) + 1
        while "%s %d" % (self.NEW_NAME, k) in names:
            k += 1
        self.items.append(self.new_shape("%s %d" % (self.NEW_NAME, k), cx, cy,
                                         self.SMALL[0] if small else max(self.MIN_DRAW, w),
                                         self.SMALL[1] if small else max(self.MIN_DRAW, d)))
        self.refresh()
        self.show_tab()
        self.select(len(self.items) - 1)
        self.invalidate()
        e = self.ent_name
        e.focus_set()                       # meteen een naam typen (Enter = toepassen)
        e.select_range(0, "end")
        e.icursor("end")

    # ---- slepen ----
    def moved(self):
        self.load()
        self.draw()
        self.invalidate(delay=DRAG_DELAY, throttle=True)

    def released(self):
        self.app.canvas.configure(cursor="arrow")
        self.refresh()
        self.invalidate(delay=10)

    # ---- tekenen ----
    def draw(self):
        app = self.app
        cv = app.canvas
        cv.delete(self.KEY)
        if app.stage is None:
            return
        on_tab = app._left_tab() == self.KEY
        for i, o in enumerate(self.items):
            sel = on_tab and i == self.sel
            self.draw_one(cv, o, sel)
            if sel:
                app._draw_handles(o, self.KEY)
        cv.tag_raise("obst")
        cv.tag_raise("person")
        cv.tag_raise("cam")
        cv.tag_raise("occ")

    def draw_one(self, cv, o, sel):
        raise NotImplementedError

    _fonts = {}

    def name_fits(self, o, size, bold):
        """Past de naam (horizontaal) binnen de vorm zoals die op het scherm staat?"""
        f = self._fonts.get((size, bold))
        if f is None:
            f = tkfont.Font(family=FONT_FAMILY, size=size, weight="bold" if bold else "normal")
            self._fonts[(size, bold)] = f
        pts = [self.app.w2s(x, y) for x, y in o.corners()]
        bw = max(p[0] for p in pts) - min(p[0] for p in pts)
        bh = max(p[1] for p in pts) - min(p[1] for p in pts)
        return f.measure(o.name) <= bw * 0.9 and f.metrics("linespace") <= bh * 0.9


class BlockSet(ShapeSet):
    """Handmatige blokken (obstakels)."""
    KEY = "obst"
    TAB = 1
    NOUN = "blok"
    NEW_NAME = "Blok"
    DEL_WORD = "Blok"
    PROPS_TITLE = "Blok"
    MIN_APPLY = 0.01
    MIN_HANDLE = 0.1
    MIN_DRAW = 0.1
    SMALL = (3.0, 0.5)
    DUP_DX = 1.0
    TAGS = ("analysis", "obst")
    LIVE_TYPING = True
    LABELS = OBST_LABELS
    NUDGE = OBST_NUDGE
    POS = {"x": (2, 0), "y": (2, 2), "z": (2, 4), "w": (4, 0), "d": (4, 2), "h": (4, 4), "rot": (0, 4)}
    TREE = ("Blok", "B x D x H (m)", 140, 130)
    ADD_TEXT = "+ Blok"
    PRESS_ANY_TAB = True

    def size_text(self, o):
        return "%s x %s x %s" % (fmt(o.w, 1), fmt(o.d, 1), fmt(o.h, 1))

    def place_text(self, o):
        return "Klik op de tekening waar '%s' moet staan.  (Esc = annuleren)" % o.name

    def place_z(self, o, wx, wy):
        st = self.app.stage
        z = st.height_at(wx, wy)
        o.z = st.surface_z if z is None else z

    def new_shape(self, name, cx, cy, w, d):
        st = self.app.stage
        z = st.height_at(cx, cy)
        return Obstacle(name, cx, cy, st.surface_z if z is None else z, w, d)

    def draw_one(self, cv, o, sel):
        app = self.app
        pts = []
        for x, y in o.corners():
            pts.extend(app.w2s(x, y))
        cv.create_polygon(*pts, fill=OBST_FILL, outline=COL_ACCENT if sel else OBST_LINE,
                          width=3 if sel else 1.5, tags="obst")
        cx, cy = app.w2s(o.x, o.y)
        size = max(9, min(16, int(min(o.w, o.d) * app.view_s / 4)))
        if sel or self.name_fits(o, size, False):
            cv.create_text(cx, cy, text=o.name, fill=COL_TEXT, font=(FONT_FAMILY, size, "bold" if sel else "normal"),
                           tags="obst")


class AreaSet(ShapeSet):
    """Getekende heatmap-gebieden."""
    KEY = "zone"
    TAB = 2
    NOUN = "gebied"
    NEW_NAME = "Gebied"
    DEL_WORD = "Gebied"
    PROPS_TITLE = "Gebied"
    MIN_APPLY = 0.25
    MIN_HANDLE = 0.25
    MIN_DRAW = 0.25
    SMALL = (10.0, 4.0)
    DUP_DX = 2.0
    TAGS = ("analysis", "zones")
    LIVE_TYPING = True
    LABELS = ZONE_LABELS
    NUDGE = ZONE_NUDGE
    POS = {"x": (2, 0), "y": (2, 2), "z": (2, 4), "w": (4, 0), "d": (4, 2), "rot": (0, 4)}
    TREE = ("Gebied", "B x D (m)", 160, 110)
    ADD_TEXT = "+ Gebied"
    PRESS_ANY_TAB = False

    def size_text(self, o):
        return "%s x %s%s" % (fmt(o.w, 1), fmt(o.d, 1), "  ↓" if o.level == "bottom" else "")

    def build_extra(self, fr):
        ttk.Label(fr, text="Vloer", style="Muted.TLabel").grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.var_pdfname = tk.BooleanVar(value=True)
        ttk.Checkbutton(fr, text="Naam in PDF", variable=self.var_pdfname, style="Card.TCheckbutton",
                        command=self.apply).grid(row=6, column=3, columnspan=3, sticky="e", pady=(6, 0))
        self.var_level = tk.StringVar(value=ZONE_LEVEL_LABEL["top"])
        self.cmb_level = ttk.Combobox(fr, textvariable=self.var_level, state="readonly",
                                      values=[ZONE_LEVEL_LABEL["top"], ZONE_LEVEL_LABEL["bottom"]], width=22)
        self.cmb_level.grid(row=7, column=0, columnspan=6, sticky="ew")
        self.cmb_level.bind("<<ComboboxSelected>>", lambda e: self.apply())
        return 8

    def load_extra(self, o):
        self.var_level.set(ZONE_LEVEL_LABEL[o.level])
        self.var_pdfname.set(o.pdf_name)

    def apply_extra(self, o):
        changed = False
        lvl = ZONE_LEVEL_KEY.get(self.var_level.get(), o.level)
        if lvl != o.level:
            o.level = lvl
            changed = True
        o.pdf_name = bool(self.var_pdfname.get())          # alleen PDF: heatmap hoeft niet opnieuw
        return changed

    def place_text(self, o):
        return "Klik op de tekening waar het midden van '%s' moet komen.  (Esc = annuleren)" % o.name

    def new_shape(self, name, cx, cy, w, d):
        st = self.app.stage
        z = st.floor_all_at(cx, cy)
        return HeatZone(name, cx, cy, w, d, 0.0, st.surface_z if z is None else z)

    def next_name(self):
        names = {o.name for o in self.items}
        k = len(self.items) + 1
        while "%s %d" % (self.NEW_NAME, k) in names:
            k += 1
        return "%s %d" % (self.NEW_NAME, k)

    def drawing_name(self):
        """Naam voor een gebied uit de tekening: nooit de naam van een blok (v0.036)."""
        return self.next_name() if any(o.name == "Podium" for o in self.items) else "Podium"

    def from_polygon(self, pts, name=None, z=None):
        """Vrije vorm (punten op de plattegrond) -> nieuw gebied, geselecteerd, naamveld klaar om te typen."""
        st = self.app.stage
        if z is None:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            zf = st.floor_all_at(cx, cy)
            z = st.surface_z if zf is None else zf
        zn = zone_from_polygon(name or self.next_name(), pts, z)
        self.items.append(zn)
        self.refresh()
        self.show_tab()
        self.select(len(self.items) - 1)
        self.invalidate()
        e = self.ent_name
        e.focus_set()
        e.select_range(0, "end")
        e.icursor("end")
        return zn

    def draw_one(self, cv, zn, sel):
        app = self.app
        pts = []
        for x, y in zn.corners() + zn.corners()[:1]:
            pts.extend(app.w2s(x, y))
        tcol = app.tracking_color(zn.name)                 # hoort bij de tracking area van de geselecteerde camera
        if tcol and not sel:                               # lichte rand eromheen: ook op een drukke tekening te zien
            cv.create_line(*pts, fill=THEME["plan_bg"], width=6, tags="zone")
        cv.create_line(*pts, fill=COL_ACCENT if sel else (tcol or KIND_COLOR["floor"]),
                       width=3 if (sel or tcol) else 2, dash=() if (sel or tcol) else (8, 4), tags="zone")
        cx, cy = app.w2s(zn.x, zn.y)
        size = max(9, min(16, int(min(zn.w, zn.d) * app.view_s / 4)))
        if not (sel or self.name_fits(zn, size, True)):
            return
        cv.create_text(cx, cy, text=zn.name, fill=COL_ACCENT_P if sel else THEME["zone_text"],
                       font=(FONT_FAMILY, size, "bold"), tags="zone")


class PersonSet(ShapeSet):
    """Meetpoppen: + Persoon en klikken waar hij staat; verslepen, draaien met de draaigreep. Hij staat vanzelf op
    de vloer eronder of bovenop het blok waar hij op staat. Alleen tekenen: geen heatmap of zichtlijn opnieuw."""
    KEY = "person"
    TAB = 3
    NOUN = "persoon"
    NEW_NAME = "Persoon"
    DEL_WORD = "Persoon"
    PROPS_TITLE = "Persoon"
    MIN_APPLY = PERSON_MIN_H
    DUP_DX = 1.0
    TAGS = ("persons",)
    LIVE_TYPING = True
    LABELS = PERSON_LABELS
    NUDGE = PERSON_NUDGE
    POS = {"x": (2, 0), "y": (2, 2), "h": (2, 4), "rot": (0, 4)}
    TREE = ("Persoon", "Lengte  •  in beeld", 120, 150)
    ADD_TEXT = "+ Persoon"
    PRESS_ANY_TAB = True

    def build_list(self, parent):
        ShapeSet.build_list(self, parent)

    def build_extra(self, fr):
        ttk.Label(fr, text="Staat op", style="Muted.TLabel").grid(row=4, column=0, columnspan=6, sticky="w", pady=(6, 0))
        self.var_on = tk.StringVar(value="")
        ttk.Label(fr, textvariable=self.var_on, style="Small.TLabel").grid(row=5, column=0, columnspan=6, sticky="w")
        ttk.Label(fr, text="In beeld (lengte in Follow-Me-pixels)", style="Muted.TLabel").grid(
            row=6, column=0, columnspan=6, sticky="w", pady=(6, 0))
        self.var_cams = tk.StringVar(value="")
        self.lbl_cams = ttk.Label(fr, textvariable=self.var_cams, style="Small.TLabel", justify="left")
        self.lbl_cams.grid(row=7, column=0, columnspan=6, sticky="w")
        return 8

    def load_extra(self, o):
        self.load_info()

    def load_info(self):
        """Velden 'Staat op' en 'In beeld' bijwerken (na verslepen, nieuwe zichtlijn of andere camera)."""
        app = self.app
        o = self.current()
        if o is None or app.stage is None:
            self.var_on.set("")
            self.var_cams.set("")
            return
        z, on = app.person_floor(o)
        self.var_on.set("%s  (%s m)" % (on, fmt(z, 2)))
        lines = []
        if app._analysis_usable():
            for i, c in enumerate(app.analysis.cameras):
                info = app.person_info(o, i)
                lines.append("%s:  %s" % (c.name, person_label(info)))
        self.var_cams.set("\n".join(lines))

    def apply(self, reload=True):
        o = self.current()
        if o is not None and not self.app._loading_props:
            try:
                v = parse_num(self.vars["h"].get())
                if v > PERSON_MAX_H:
                    self.vars["h"].set(fmt(PERSON_MAX_H, 2))
            except ValueError:
                pass
        ShapeSet.apply(self, reload)

    def size_text(self, o):
        info = self.app.person_info(o, self.app.sel)
        return "%s m  •  %s" % (fmt(o.h, 2), "-" if info is None else person_label(info, short=True))

    def add(self):
        """+ Persoon: klik op de tekening waar hij moet staan."""
        if self.app.stage is None:
            return
        self.show_tab()
        self.app.set_mode("draw_person")

    def at(self, wx, wy):
        app = self.app
        sx, sy = app.w2s(wx, wy)
        lim = max(PERSON_HIT_PX, PERSON_R * 1.3 * app.view_s)
        for i in range(len(self.items) - 1, -1, -1):
            px, py = app.w2s(self.items[i].x, self.items[i].y)
            if math.hypot(px - sx, py - sy) <= lim:
                return i
        return None

    def place_text(self, o):
        return "Klik op de tekening waar '%s' moet staan.  (Esc = annuleren)" % o.name

    def next_name(self):
        names = {o.name for o in self.items}
        k = len(self.items) + 1
        while "%s %d" % (self.NEW_NAME, k) in names:
            k += 1
        return "%s %d" % (self.NEW_NAME, k)

    def new_at(self, wx, wy, name=None):
        """Nieuwe persoon op (wx, wy), kijkend naar de zaal; geselecteerd, naamveld klaar om te typen."""
        p = Person(name or self.next_name(), wx, wy, PERSON_HEIGHT, person_default_rot(wx, wy, self.app.cameras))
        self.items.append(p)
        self.refresh()
        self.show_tab()
        self.select(len(self.items) - 1)
        self.invalidate()
        e = self.ent_name
        e.focus_set()
        e.select_range(0, "end")
        e.icursor("end")
        return p

    def draw_one(self, cv, p, sel):
        app = self.app
        sx, sy = app.w2s(p.x, p.y)
        r = max(PERSON_MIN_PX, PERSON_R * app.view_s)
        info = app.person_info(p, app.sel)
        col = PERSON_OUT if info is None else (PERSON_HIDDEN if info["state"] == "verborgen" else info["color"])
        _ex, ey = shape_axes(p)
        tip = (sx + ey[0] * r * 2.4, sy - ey[1] * r * 2.4)
        cv.create_line(sx, sy, tip[0], tip[1], fill=PERSON_HALO, width=5, tags=("person", "phalo"))
        cv.create_line(sx, sy, tip[0], tip[1], fill=PERSON_EDGE, width=2, arrow="last",
                       arrowshape=(7, 8, 3), tags="person")
        cv.create_oval(sx - r - 2, sy - r - 2, sx + r + 2, sy + r + 2, fill=PERSON_HALO, outline="",
                       tags=("person", "phalo"))
        cv.create_oval(sx - r, sy - r, sx + r, sy + r, fill=col, outline=COL_ACCENT if sel else PERSON_EDGE,
                       width=3 if sel else 1.5, tags="person")
        txt = p.name if info is None else "%s  %s" % (p.name, person_label(info, short=True))
        app._person_tag(cv, sx + r + 4, sy, txt, (FONT_FAMILY, 8, "bold"), where="right", sel=sel)


# ===========================================================================
#  HOOFDVENSTER
# ===========================================================================

HIST_LIMIT = 100           # Ctrl+Z: zoveel stappen terug (v0.031)
HIST_MERGE_S = 1.0         # zelfde soort wijziging aan hetzelfde object binnen zoveel s = één stap (pijltjes)
TEXT_CLASSES = ("Entry", "TEntry", "Text", "TCombobox", "Spinbox", "TSpinbox")


class History:
    """Ongedaan maken / opnieuw met momentopnames van het project (v0.031). Interface:
      reset(stand)                 - nieuwe geschiedenis (project/DXF geopend); stand = opgeslagen stand
      record(label, stand, merge)  - nieuwe stand na een wijziging; zelfde merge-sleutel binnen HIST_MERGE_S
                                     = samen met de vorige stap (bv. pijltjestoetsen). Gelijk aan nu = niets.
      undo() / redo()              - (label, stand) om terug te zetten, of None
      can_undo / can_redo / label_undo / label_redo
      mark_saved() / dirty         - is de huidige stand anders dan de opgeslagen stand?
    Standen zijn teksten (JSON): vergelijken is goedkoop en ze kunnen niet per ongeluk veranderen."""

    def __init__(self, limit=HIST_LIMIT):
        self.limit = limit
        self.reset(None)

    def reset(self, state):
        self.undo_stack = []
        self.redo_stack = []
        self.cur = state
        self.saved = state
        self._last = None

    def record(self, label, state, merge=None, now=None):
        if state == self.cur:
            return False
        now = time.monotonic() if now is None else now
        if (merge is not None and self._last is not None and self._last[0] == merge and self.undo_stack
                and now - self._last[1] < HIST_MERGE_S):
            self.undo_stack[-1] = (label, self.undo_stack[-1][1])   # zelfde stap, nieuwe eindstand
        else:
            self.undo_stack.append((label, self.cur))
            del self.undo_stack[:-self.limit]
        self.redo_stack = []
        self.cur = state
        self._last = (merge, now)
        return True

    def undo(self):
        if not self.undo_stack:
            return None
        label, before = self.undo_stack.pop()
        self.redo_stack.append((label, self.cur))
        self.cur = before
        self._last = None
        return label, before

    def redo(self):
        if not self.redo_stack:
            return None
        label, after = self.redo_stack.pop()
        self.undo_stack.append((label, self.cur))
        self.cur = after
        self._last = None
        return label, after

    @property
    def can_undo(self):
        return bool(self.undo_stack)

    @property
    def can_redo(self):
        return bool(self.redo_stack)

    @property
    def label_undo(self):
        return self.undo_stack[-1][0] if self.undo_stack else ""

    @property
    def label_redo(self):
        return self.redo_stack[-1][0] if self.redo_stack else ""

    def mark_saved(self):
        self.saved = self.cur

    @property
    def dirty(self):
        return self.cur is not None and self.cur != self.saved


def hist_label(before, after):
    """Wat er veranderd is tussen twee standen -> (label, merge-sleutel, (onderdeel, index) om te kiezen)."""
    try:
        a = json.loads(before) if before else {}
        b = json.loads(after)
    except (TypeError, ValueError):
        return "Wijziging", None, None
    for key, word, sec in (("cameras", "Camera", "cam"), ("obstacles", "Blok", "obst"),
                           ("zones", "Gebied", "zone"), ("persons", "Persoon", "person")):
        la, lb = a.get(key, []), b.get(key, [])
        if la == lb:
            continue
        if len(lb) > len(la):
            k = next((i for i in range(len(la)) if la[i] != lb[i]), len(la))
            return "%s '%s' toegevoegd" % (word, lb[k].get("name", word)), None, (sec, k)
        if len(lb) < len(la):
            k = next((i for i in range(len(lb)) if la[i] != lb[i]), len(lb))
            return "%s '%s' verwijderd" % (word, la[k].get("name", word)), None, (sec, min(k, len(lb) - 1)
                                                                                 if lb else None)
        k = next(i for i in range(len(la)) if la[i] != lb[i])
        ca, cb = la[k], lb[k]
        diff = {f for f in set(ca) | set(cb) if ca.get(f) != cb.get(f)}
        name = cb.get("name", word)
        if diff <= {"x", "y", "z", "cx", "cy"}:
            what = "verplaatst"
        elif diff <= {"pan", "tilt", "roll", "rot", "angle"}:
            what = "gedraaid"
        elif diff == {"lens"}:
            what = "lens"
        elif diff == {"name"}:
            what = "naam"
        elif diff == {"areas"}:
            what = "tracking area"
        elif diff <= {"w", "d", "h", "x", "y", "cx", "cy"}:
            what = "maat"
        else:
            what = "aangepast"
        return "%s '%s' %s" % (word, name, what), (sec, k, what), (sec, k)
    if a.get("layout") != b.get("layout"):
        return "Wereld: indeling toegepast", None, ("world", None)
    if a.get("pending") != b.get("pending"):
        return "Wereld: wijziging (nog niet toegepast)", None, ("world", None)
    if a.get("project") != b.get("project") or a.get("info") != b.get("info"):
        return "Projectgegevens", ("info",), ("project", None)
    if a.get("target") != b.get("target") or a.get("res") != b.get("res"):
        return "Berekening (doelhoogte/resolutie)", ("calc",), ("project", None)
    if a.get("fm_origin") != b.get("fm_origin"):
        return "Nulpunt van Follow-Me", None, None
    if a.get("quality") != b.get("quality"):
        return "Kwaliteitsgrenzen", ("quality",), ("project", None)
    if a.get("multicam") != b.get("multicam"):
        return "Multicam %s" % ("aan" if b.get("multicam") else "uit"), None, ("cam", None)
    if a.get("pdf_parts") != b.get("pdf_parts") or a.get("zones_pdf") != b.get("zones_pdf"):
        return "PDF-keuzes", None, None
    if a.get("unit") != b.get("unit"):
        return "DXF-eenheid", None, ("world", None)
    return "Wijziging", None, None


LOAD_PAUSE_MS = 150        # zichtlijn en camerabeeld wachten zo lang per keer zolang er geladen/toegepast wordt
CLICK_SLOW = 0.15          # klik/actie die langer duurt komt in perf.log (v0.030)
CLICK_BUSY = 0.30          # zo lang of langer verwacht: wachtcursor (draaiend bolletje) tijdens het werk


class ClickTimer:
    """Meet hoe lang het duurt tot het programma na een klik weer klaar is, en toont de wachtcursor bij werk dat
    de vorige keer langer dan CLICK_BUSY duurde. Interface:
      watch(win)            - klikken in dit venster meten (bindt op het venster zelf, geen bind_all)
      busy(soort) / done()  - om zwaar werk heen (de tekenronde, DXF toepassen, PDF): cursor + meting
      log                   - laatste metingen [(wat, seconden)] (voor de zelftest)
    Trage klikken (> CLICK_SLOW) gaan met naam en tijd naar perf.log in de programmamap."""

    def __init__(self, root, cursor_widgets=(), path=None):
        self.root = root
        self.cursor_widgets = list(cursor_widgets)
        self.path = path
        self.t0 = None
        self.what = ""
        self.log = []
        self.last = {}              # soort werk -> duur vorige keer
        self._busy = None
        self._job = None

    def watch(self, win):
        win.bind("<ButtonRelease-1>", self._on_click, add="+")

    @staticmethod
    def describe(w):
        """Leesbare naam van een widget: tekst van de knop/het vinkje, anders de widgetsoort."""
        for opt in ("text", "textvariable"):
            try:
                v = w.cget(opt)
            except (tk.TclError, AttributeError):
                continue
            v = str(v)
            if opt == "textvariable" and v:
                try:
                    v = w.getvar(v)
                except tk.TclError:
                    v = ""
            if v:
                return "%s '%s'" % (w.winfo_class(), str(v).strip()[:40])
        try:
            return w.winfo_class()
        except (tk.TclError, AttributeError):
            return "?"

    def _on_click(self, ev):
        self.t0 = time.perf_counter()
        self.what = self.describe(ev.widget)
        hook = getattr(self, "after_click", None)
        if hook is not None:
            hook()
        if self._job is None:
            self._job = self.root.after(1, self._poll)

    def _poll(self):
        """Loopt pas als Tk weer vrij is: de klik en de tekenronde zijn dan klaar."""
        self._job = None
        if self.t0 is None:
            return
        app_busy = getattr(self, "pending", None)
        if app_busy is not None and app_busy():
            self._job = self.root.after(5, self._poll)
            return
        dt = time.perf_counter() - self.t0
        self.t0 = None
        self.record(self.what, dt)

    def record(self, what, dt):
        self.log.append((what, dt))
        del self.log[:-50]
        if dt > CLICK_SLOW and self.path:
            try:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write("%s  TRAAG  %-40s %6.0f ms\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), what, dt * 1000))
            except OSError:
                pass

    def busy(self, kind, force=False):
        """Begin van zwaar werk: wachtcursor als dit de vorige keer traag was (of force)."""
        self._busy = (kind, time.perf_counter())
        if force or self.last.get(kind, 0.0) >= CLICK_BUSY:
            self._cursor("watch")

    def done(self):
        if self._busy is None:
            return
        kind, t0 = self._busy
        self._busy = None
        self.last[kind] = time.perf_counter() - t0
        self._cursor(None)

    def _cursor(self, cur):
        for w in [self.root] + self.cursor_widgets:
            try:
                if cur is None:
                    old = getattr(w, "_ct_cursor", None)
                    if old is not None:
                        w.configure(cursor=old)
                        w._ct_cursor = None
                else:
                    if getattr(w, "_ct_cursor", None) is None:
                        w._ct_cursor = w.cget("cursor")
                    w.configure(cursor=cur)
            except tk.TclError:
                pass
        if cur is not None:
            try:
                self.root.update_idletasks()          # cursor meteen laten zien, voor het werk begint
            except tk.TclError:
                pass


def best_split(rows, names):
    """Naam met de beste verdeling: zie LensCompare.best."""
    rnd = lambda v: int(round(v))
    usable = {n: rows[n][0] + rows[n][1] for n in names}
    top = max(usable.values())
    return min((n for n in names if usable[n] >= top - SPLIT_NEAR - 1e-9),
               key=lambda n: (-rnd(rows[n][0]), rnd(rows[n][3] + rows[n][4]), rnd(rows[n][2])))


class LensCompare:
    """Venster Lenzen vergelijken. Rekent de lenzen één voor één (het venster blijft vlot), daarna de zichtlijn voor de
    breedste lens: dan kloppen de obstakels voor alle lenzen. De richting van de camera verandert nooit."""
    ROW, W = 34, 480                 # px bij 100 %; smal: de plattegrond blijft in beeld

    def __init__(self, app):
        self.app = app
        self.i = app.sel
        self.cam = app.cameras[self.i]
        self.start = self.shown = self.cam.lens
        self.rows = {}                   # lens -> verdeling (goed, matig, slecht, geblokkeerd, niet in beeld)
        self.exact = set()               # al doorgerekend door de gewone analyse (alle plekken)
        self.todo = [l.name for l in LENSES]
        self.wide = None                 # Analysis met de breedste lens, voor de zichtlijn
        self.wide_done = False
        self._job = None
        S = app.S
        win = self.win = app._lens_win = tk.Toplevel(app.root)
        app.clicks.watch(win)
        win._compare = self
        win.title("Lenzen vergelijken – %s" % APP_NAME)
        app._themed(win, background="bg")
        win.resizable(False, False)
        win.transient(app.root)
        set_window_icon(win)
        outer, inner = app._card(win)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        head = ttk.Frame(inner, style="Inner.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Lenzen vergelijken", style="Head.TLabel").pack(side="left")
        where = ", ".join(self.cam.areas) if self.cam.areas else tx("ta_all")
        ttk.Label(head, text=pdf_fit("%s  •  %s" % (self.cam.name, where), 9, 150), style="Muted.TLabel").pack(side="right")
        ttk.Label(inner, text="De camera blijft hangen en kijken zoals nu. Klik een lens aan om hem te bekijken.",
                  style="Muted.TLabel", wraplength=S(self.W), justify="left").pack(anchor="w", pady=(S(2), S(8)))
        self.cv = app._themed(tk.Canvas(inner, width=S(self.W), height=S(self.ROW) * len(LENSES), highlightthickness=0,
                                        cursor="hand2"), background="card")
        self.cv.pack()
        self.cv.bind("<Button-1>", lambda e: self.click(e.y))
        leg = ttk.Frame(inner, style="Inner.TFrame")
        leg.pack(fill="x", pady=(S(8), 0))
        items = [(q[0], q[1]) for q in QUALITY_STYLE] + [(tx("blocked"), COLOR_BLOCKED), (tx("not_visible"), COLOR_NOT_VISIBLE)]
        for name, col in items:
            dot = app._themed(tk.Canvas(leg, width=S(10), height=S(10), highlightthickness=0), background="card")
            dot.create_rectangle(0, 0, S(10), S(10), fill=col, outline="")
            k = len(leg.winfo_children()) // 2           # drie op een rij
            dot.grid(row=k // 3, column=2 * (k % 3), padx=(0, S(5)))
            ttk.Label(leg, text=name, style="Muted.TLabel").grid(row=k // 3, column=2 * (k % 3) + 1, sticky="w",
                                                                 padx=(0, S(16)))
        k = len(leg.winfo_children()) // 2
        dot = app._themed(tk.Canvas(leg, width=S(10), height=S(10), highlightthickness=0), background="card")
        dot.create_rectangle(0, 0, S(10), S(10), fill=COLOR_NOT_VISIBLE, outline="")
        draw_hatch(dot, 0, 0, S(10), S(10), "mist")
        dot.grid(row=k // 3 + 1, column=0, padx=(0, S(5)))
        ttk.Label(leg, text="Mist: niet in beeld of geblokkeerd", style="Muted.TLabel").grid(
            row=k // 3 + 1, column=1, columnspan=5, sticky="w")
        self.lbl = ttk.Label(inner, text="", style="Card.TLabel", wraplength=S(self.W), justify="left")
        self.lbl.pack(anchor="w", pady=(S(10), 0))
        self.note = ttk.Label(inner, text="", style="Muted.TLabel", wraplength=S(self.W), justify="left")
        self.note.pack(anchor="w")
        bf = ttk.Frame(inner, style="Inner.TFrame")
        bf.pack(fill="x", pady=(S(10), 0))
        self.btn_ok = ttk.Button(bf, text="Deze lens gebruiken", style="Accent.TButton", command=self.use)
        self.btn_ok.pack(side="right")
        ttk.Button(bf, text="Annuleren", style="Soft.TButton", command=self.cancel).pack(side="right", padx=(0, 8))
        win.protocol("WM_DELETE_WINDOW", self.cancel)
        win.bind("<Escape>", lambda e: self.cancel())
        win.bind("<Return>", lambda e: self.use())
        win.bind("<Up>", lambda e: self.move(-1))
        win.bind("<Down>", lambda e: self.move(1))
        win.bind("<Destroy>", self._gone, add="+")
        self.idx = self._cells()
        self.draw()
        win.geometry("+%d+%d" % (app.root.winfo_rootx() + S(4), app.root.winfo_rooty() + S(50)))
        win.update_idletasks()
        try:
            win.wait_visibility()
            win.grab_set()                   # alleen dit venster: het voorbeeld blijft een voorbeeld
        except tk.TclError:
            pass
        win.focus_set()
        self._job = win.after(10, self.tick)

    LIMIT = 24000                    # zoveel plekken hooguit per lens; de gekozen lens komt altijd uit de hele analyse

    def hall(self):
        """Hele zaal zonder tracking area: 'mist' zegt dan niets."""
        an = self.app.analysis
        return an is not None and self.i < len(an.stats) and an.stats[self.i]["hall"]

    def _cells(self):
        an = self.app.analysis
        cnt = an.counts[self.i]
        idx = [k for k in range(len(an.cells)) if cnt is None or cnt[k]]
        step = max(1, -(-len(idx) // self.LIMIT))
        return idx[::step]

    def _posed(self, lens):
        c = self.cam.copy()
        c.lens = lens
        return c

    def _state(self):
        """Zichtlijn per plek voor deze cameraplek, of None (geen obstakels of nog niets bekend)."""
        an = self.app.analysis
        entry = None if an.occ_sig is None else self.app.sightline.masks.get(
            occlusion_key(an.occ_sig, self.cam, an.target_h, an.grid.geo_sig))
        return None if entry is None else entry[1]

    def compute(self, lens):
        an, idx = self.app.analysis, self.idx
        if not idx:
            return 0.0, 0.0, 0.0, 0.0, 100.0
        good, fair = quality_thresholds()
        state = self._state()
        n = [0, 0, 0, 0, 0]
        pts = PosedCamera(self._posed(lens), an.res).sample_points([an.cells[k] for k in idx])
        for k, sm in zip(idx, pts):
            if sm is None:
                n[4] += 1
            elif state is not None and state[k] == OCC_BLOCKED:
                n[3] += 1
            else:
                n[0 if sm[2] >= good else 1 if sm[2] >= fair else 2] += 1
        return tuple(100.0 * v / len(idx) for v in n)

    def best(self):
        """Beste lens (v0.036): eerst telt hoeveel van de tracking area bruikbaar is (goed + matig). Lenzen die daarin
        hooguit SPLIT_NEAR onder de hoogste zitten doen mee; daarvan wint de lens met het meeste goed."""
        if len(self.rows) < len(LENSES):
            return None
        return best_split(self.rows, [l.name for l in LENSES])

    def tick(self):
        """Eén stukje rekenwerk: eerst alle lenzen, dan de zichtlijn, dan de lenzen nog eens mét de obstakels."""
        self._job = None
        app = self.app
        an = app.analysis
        wait = 60
        if app._loading or not app._analysis_usable() or an.grid.coarse:
            wait = 100
        elif self.todo:
            name = self.todo.pop(0)
            if name not in self.exact:
                self.rows[name] = self.compute(name)
            wait = 1
            self.draw()
        elif an.occ_sig is not None and not self.wide_done and (app.var_auto.get() or an.complete):
            wait = 1
            if self.wide is None:
                cams = [c.copy() for c in app.cameras]
                cams[self.i].lens = max(LENSES, key=lambda l: l.hfov).name
                self.wide = Analysis(app.stage, cams, an.target_h, an.res, previous=an, obstacles=app.obstacles,
                                     masks=app.sightline.masks, grid=an.grid)
            if any(i == self.i for i, _k in self.wide.missing()):
                res = app.sightline.step(self.wide, prefer=self.i)
                if res == "nieuw":
                    app.invalidate("analysis")
                    self.wide = None                     # nog eens kijken met het nieuwe masker
            else:
                self.wide_done = True
                self.wide = None
                self.todo = [l.name for l in LENSES]
        elif an.complete and an.cameras[self.i].lens == self.shown and self.shown not in self.exact:
            self.rows[self.shown] = an.stats[self.i]["split"]   # precies wat Waarden toont
            self.exact.add(self.shown)
            self.draw()
        busy = an is not None and an.occ_sig is not None and not self.wide_done
        text = (HALL_TIP if self.hall() else "") if not busy else "Obstakels worden nog meegerekend…" if app.var_auto.get() else \
            "Obstakels tellen nog niet mee (Zichtlijn staat niet op Automatisch)."
        if str(self.note.cget("text")) != text:
            self.note.configure(text=text)
        self._job = self.win.after(wait, self.tick)

    def draw(self):
        cv, S = self.cv, self.app.S
        cv.delete("all")
        h, w = S(self.ROW), S(self.W)
        best = self.best()
        for k, l in enumerate(LENSES):
            y = k * h
            if l.name == self.shown:
                cv.create_rectangle(1, y + 1, w - 1, y + h - 1, fill=THEME["sel"], outline=THEME["focus"], tags="gekozen")
            mid = y + h / 2
            cv.create_text(S(10), mid, text=l.name, anchor="w", fill=COL_TEXT, font=(FONT_FAMILY, 10, "bold"))
            sp = self.rows.get(l.name)
            if sp is None:
                cv.create_text(S(72), mid, text="…", anchor="w", fill=COL_MUTED, font=(FONT_FAMILY, 10))
                continue
            hall = self.hall()
            draw_split_bar(cv, S(72), mid - S(6), S(130), S(12), sp, ("split", "l%d" % k), hall)
            miss = miss_text(sp, hall)
            tx0 = S(212)
            if miss:
                t = cv.create_text(tx0, mid, text=miss, anchor="w", fill=THEME["miss"], font=(FONT_FAMILY, 10, "bold"),
                                   tags="misttekst")
                tx0 = cv.bbox(t)[2]
            cv.create_text(tx0, mid, text=("  •  " if miss else "") + cover_short(sp, True), anchor="w",
                           fill=COL_TEXT, font=(FONT_FAMILY, 10), tags="dekking")
            mark = ([] if l.name != best else ["beste"]) + ([] if l.name != self.start else ["nu"])
            cv.create_text(w - S(10), mid, text="  •  ".join(mark), anchor="e", fill=COL_MUTED, font=(FONT_FAMILY, 9),
                           tags="merk")
        sp = self.rows.get(self.shown)
        self.lbl.configure(text="%s: %s" % (self.shown, split_text(sp) if sp is not None else "…"))

    def click(self, y):
        self.show(LENSES[min(len(LENSES) - 1, max(0, int(y // self.app.S(self.ROW))))].name)

    def move(self, step):
        names = [l.name for l in LENSES]
        self.show(names[min(len(names) - 1, max(0, names.index(self.shown) + step))])

    def show(self, lens):
        """Voorbeeld: de camera krijgt tijdelijk deze lens (alleen de lens, nooit de richting)."""
        if lens == self.shown:
            return
        self.shown = lens
        self._set(lens)
        self.draw()

    def _set(self, lens):
        self.cam.lens = lens
        self.app.refresh_tree()
        self.app.load_props()
        self.app.invalidate("analysis")

    def use(self):
        lens = self.shown
        self._close()
        if lens != self.start:
            self.app._hist_soon(force=True)
            self.app.status("Lens van %s: %s (was %s)." % (self.cam.name, lens, self.start))

    def cancel(self):
        if self.cam.lens != self.start:
            self._set(self.start)
        self._close()

    def _close(self):
        try:
            self.win.grab_release()
        except tk.TclError:
            pass
        self.win.destroy()

    def _gone(self, ev):
        if ev.widget is self.win:
            if self._job is not None:
                self.win.after_cancel(self._job)
                self._job = None
            self.app._lens_win = None


class App:
    def __init__(self, root, check_updates=True):
        self.root = root
        self.settings = load_settings()
        for key in ("quality", "overlap_min"):         # tot v0.032 instelbaar per pc; nu geijkt, eigen grenzen per project
            self.settings.pop(key, None)
        FM_ORIGIN[0] = valid_origin(None)
        self._first_cam = None                         # de camera die een nieuw project vanzelf krijgt
        self._quality_shown = DEFAULT_THRESHOLDS       # grenzen waarmee legenda en heatmap het laatst getekend zijn
        self.own_quality = None                        # eigen grenzen van dit project (Goed, Matig) of None = de ijking
        set_quality_thresholds()
        self.stage = None
        self.analysis = None
        self.cameras = []
        self.sel = None
        self.blocks = BlockSet(self)     # handmatige blokken (obstakels)
        self._poly_pts = []              # vrije vorm in wording (wereldpunten)
        self.areas = AreaSet(self)       # getekende heatmap-gebieden
        self.persons = PersonSet(self)   # meetpoppen (v0.026)
        self._pocc = None                # (obstakel-handtekening, OccIndex) voor de zichtlijn naar personen
        self._pinfo = {}                 # cache: persoon + camera -> person_in_camera
        self._op_one = False             # operator view 1:1 (pixel-op-pixel) in plaats van passend
        self._aux_geom = None            # waar de beelden in het aanzicht staan (voor de personen erover)
        self._aux_imgs = []
        self._grid = None
        self._cgrid = None               # grof raster tijdens slepen
        self._plan_ready = False         # canvas klaar voor de tekening (lijnen als één afbeelding)
        self._lines = None               # LinesLayer (tekeninglijnen, in de heatmap gemengd)
        self._lines_job = None
        self._perf = None                # meetlog (Ctrl+Shift+D)
        self.clicks = ClickTimer(root, path=os.path.join(app_data_dir(), "perf.log"))   # klikmeter (v0.030)
        self.clicks.pending = lambda: self._render_job is not None
        self.clicks.watch(root)
        self.clicks.after_click = self._hist_soon           # ook klikken in losse vensters (v0.031)
        self._heat_t = (0.0, 0.0)
        self._drag_ui_t = 0.0            # laatste keer lijst/waarden bijgewerkt tijdens slepen
        self._dirty_ui = set()
        self._ui_job = None
        self._val_cw = None
        self._perf_rows = []
        self._shape_sig = None
        self._last_fine = None           # laatste analyse op het fijne raster (hergebruik na slepen)
        self.obst_layers = []            # gekozen obstakellagen/-blokken (de stage is daarmee gebouwd)
        self.obst_blocks = []
        self.floor_layers = []           # gekozen speelvlak (leeg = automatisch)
        self.floor_blocks = []
        self.floor_max = None            # hoogste vloer (Z, m) voor de heatmap-lagen; None = automatisch
        self.hidden = []                 # verborgen lagen/blokken [("L"/"B", naam)] (v0.030)
        self.scene = None                # DxfScene: de DXF in het geheugen (v0.030)
        self.world_pending = None        # Layout met nog niet toegepaste wijzigingen (Wereld)
        self.world_sel = []              # gekozen lagen/blokken [("L"/"B", naam)] (Wereld / Aanwijzen)
        self._pick_hover = None          # doel onder de muis in Aanwijzen
        self.pick_zone = False           # Aanwijzen voor 'Uit tekening…' (Gebieden): klik = gebied (v0.035)
        self._lens_win = None            # venster Lenzen vergelijken; open = lens is een voorbeeld, geen stap in Ctrl+Z
        self._pick_level = "outer"       # wat een klik kiest: outer (buitenste blok), inner, layer
        self._sel_key = None             # wat de blauwe markering nu toont (niet opnieuw tekenen als gelijk)
        self._hold_bg = False            # zelftest: achtergrondwerk even stil om alleen de klik zelf te meten
        self.history = History()         # Ctrl+Z / Ctrl+Y (v0.031)
        self._hist_job = None
        self._hist_force = False
        self._hist_restoring = False
        self._hist_reset_next = True     # na het eerstvolgende laden: nieuwe geschiedenis
        self._hover_key = None
        # zichtlijn (achtergrondberekening in kleine stukjes in de interface-thread)
        self.sightline = Sightline()
        self._occ_job = None
        self._settings_win = None
        self._export_win = None
        self._ta_win = None              # venster tracking area (v0.029)
        self._ta_known = None            # {id(gebied): naam} om hernoemen/wissen/nieuw te zien
        self._pdf_pages = []
        self._layers_win = None
        self._keep_view = False
        self.dxf_path = ""
        self.unit = "mm"
        self.project_path = ""
        self.mode = None                 # None, "place", "aim"
        self.drag = None
        self.view_s = 20.0
        self.view_ox = 0.0
        self.view_oy = 0.0
        self._loading = False
        self._loading_props = False
        self._pending_cams = None
        self._updates_win = None
        self._latest_version = None
        # planner: wat moet opnieuw (zie invalidate)
        self._dirty = set()
        self._render_job = None
        self._view_job = None
        self._typing_job = None
        # tekencaches (alleen weergave; de rekencache zit in Analysis)
        self._fp_cache = {}
        self._view_cache = {}
        self._view_key = None
        self._view_img = None
        self._view_gen = None
        self._heat_item = None
        self._heat_img = None
        self._heat_sig = None
        self._val_rows = []
        root.title("%s %s" % (APP_NAME, VERSION))
        set_window_icon(root)
        self.ui = ui_scale(root)
        root.minsize(1100, 700)
        apply_theme(self.settings.get("theme", "dark"))
        pick_fonts(root)
        setup_style(root, self.ui)
        self._build_ui()
        self._wire_left_scroll()
        self._wire_left_scroll(self.list_panel)       # ook het lijstpaneel: keuzelijsten wisselen niet door scrollen
        root.after(50, lambda: set_titlebar(root))
        root.after(150, self._fit_bars)
        root.report_callback_exception = self._tk_exception
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        if check_updates:                 # niet tijdens de zelftest
            self.root.after(400, self._start_update_check)
        self._draw_empty()

    # ------------------------------------------------------------------ UI
    def _card(self, parent, **grid):
        outer = ttk.Frame(parent, style="Card.TFrame")
        inner = ttk.Frame(outer, style="Inner.TFrame")
        inner.pack(fill="both", expand=True, padx=12, pady=10)
        if grid:
            outer.grid(**grid)
        return outer, inner

    def _themed(self, widget, **opts):
        """Gewone Tk-widget met kleuren uit het thema: opts = optie -> themasleutel. Wordt bij wisselen van thema
        opnieuw gezet (set_theme)."""
        widget._th = opts
        widget.configure(**{o: THEME[k] for o, k in opts.items()})
        return widget

    def _icon(self, name, size=18, color=None):
        """Icoon als PhotoImage in de tekstkleur van het thema (gecachet per thema en maat)."""
        key = (name, size, color or COL_TEXT)
        img = self._icons.get(key)
        if img is None:
            img = self._icons[key] = tk.PhotoImage(master=self.root, data=icon_png(name, self.S(size), key[2]))
        return img

    def _build_ui(self):
        root = self.root
        S = self.S
        self._icons = {}
        root.columnconfigure(2, weight=1)
        root.rowconfigure(1, weight=1)

        # --- menubalk ---
        top = ttk.Frame(root, style="Menu.TFrame", padding=(S(8), S(4)))
        top.grid(row=0, column=0, columnspan=4, sticky="ew")
        self.top_bar = top
        self.lbl_logo = ttk.Label(top, style="Logo.TLabel")
        self.lbl_logo.pack(side="left", padx=(2, 8))
        self._sub_after = self.lbl_logo
        # naam en versie staan al in de titelbalk; hier de projectnaam (v0.027.1)
        self.var_project = tk.StringVar(value="")
        self.lbl_sub = ttk.Label(top, textvariable=self.var_project, style="Title.TLabel")
        self.lbl_sub.pack(side="left")
        top.bind("<Configure>", lambda e: self._fit_bars())
        self.menu_btns = {}

        def mbtn(key, text, icon, cmd, side="right", padx=(2, 0)):
            b = ttk.Button(top, text=text, style="Menu.TButton", compound="left", command=cmd)
            if not text:                    # alleen een icoon: smal, niet de standaardbreedte van 11 tekens (v0.031.1)
                b.configure(style="MenuIcon.TButton", width=0)
            b._icon_name = icon
            b.pack(side=side, padx=padx)
            self.menu_btns[key] = b
            return b
        mbtn("settings", "Instellingen", "settings", self.show_settings)     # Updates zit in Instellingen (v0.027.2)
        self.btn_pdf = mbtn("pdf", "PDF exporteren", "pdf", self.export_pdf, padx=(2, S(24)))
        self.btn_save = mbtn("save", "Project opslaan", "save", self.save_project)
        self.btn_openp = mbtn("openp", "Project openen", "open", self.open_project)
        self.btn_dxf = mbtn("dxf", "DXF openen", "dxf", self.open_dxf)
        self.btn_redo = mbtn("redo", "", "redo", self.redo, padx=(0, S(16)))       # v0.031 (rechts van ↶)
        self.btn_undo = mbtn("undo", "", "undo", self.undo)
        self.btn_undo._tip_text = "Ongedaan maken (Ctrl+Z): niets"     # al bij opstarten (muis erop = crash, v0.031.2)
        self.btn_redo._tip_text = "Opnieuw (Ctrl+Y): niets"
        for b in (self.btn_undo, self.btn_redo):
            b.bind("<Enter>", lambda e, bb=b: self._widget_tip(bb, True), add="+")
            b.bind("<Leave>", lambda e, bb=b: self._widget_tip(bb, False), add="+")

        # --- zijbalk (indeling C): kies wat er in de lijst staat ---
        rail = ttk.Frame(root, style="Rail.TFrame", padding=(S(4), S(6)))
        rail.grid(row=1, column=0, sticky="ns")
        self.rail = rail
        self.rail_btns = []
        for k, (text, icon) in enumerate(SECTIONS):
            b = ttk.Button(rail, text=text, style="Rail.TButton", compound="top", width=0,
                           command=lambda k=k: self.show_section(k))
            b._icon_name = icon
            b.pack(fill="x", pady=(0, S(2)))
            self.rail_btns.append(b)

        # --- lijstpaneel ---
        _, cl = self._card(root, row=1, column=1, sticky="ns", padx=(S(6), S(6)), pady=(S(8), S(6)))
        self.list_panel = cl
        cl.configure(width=S(LIST_W))
        cl.master.configure(width=S(LIST_W) + 24)
        cl.master.grid_propagate(False)
        cl.master.pack_propagate(False)
        self.list_w = S(LIST_W)
        grip = self.list_grip = self._themed(tk.Frame(root, width=S(5), cursor="sb_h_double_arrow"), background="bg")
        grip.place(in_=cl.master, relx=1.0, x=1, rely=0.0, relheight=1.0)
        grip.bind("<Enter>", lambda e: grip.configure(background=COL_SOFT_P))
        grip.bind("<Leave>", lambda e: grip.configure(background=COL_BG))
        self._bind_list_drag(grip)
        root.bind("<Configure>", self._list_room, add="+")
        self._list_room_w = 0
        self.lbl_section = ttk.Label(cl, text="Camera's", style="Head.TLabel")
        self.lbl_section.pack(anchor="w", pady=(0, 4))
        self.nb_left = ttk.Notebook(cl, style="Hidden.TNotebook")
        self.nb_left.pack(fill="both", expand=True)
        # ---- camera's ----
        tc = ttk.Frame(self.nb_left, style="Inner.TFrame")
        self.nb_left.add(tc, text="Camera's")
        self.var_multicam = tk.BooleanVar(value=False)
        self.chk_multicam = ttk.Checkbutton(tc, text="Multicam (MC = werkt samen)", variable=self.var_multicam,
                                            style="Card.TCheckbutton", command=self.on_multicam)
        self.chk_multicam.pack(anchor="w")
        bf = ttk.Frame(tc, style="Inner.TFrame")
        bf.pack(side="bottom", fill="x")
        tv_frame = ttk.Frame(tc, style="Inner.TFrame")
        tv_frame.pack(fill="both", expand=True, pady=(4, 6))
        self.tree = ttk.Treeview(tv_frame, columns=("mc", "lens", "cov"), show="tree headings", height=5,
                                 selectmode="browse", displaycolumns=("lens", "cov"))
        self.tree.heading("#0", text="Naam")
        self.tree.heading("mc", text="MC")
        self.tree.heading("lens", text="Lens")
        self.tree.heading("cov", text=tx("col_cover"))
        self.tree.tag_configure("mist", foreground=THEME["miss"])
        self.tree.column("#0", width=110, stretch=False, minwidth=20)
        self.tree.column("mc", width=36, anchor="center", stretch=False, minwidth=20)
        self.tree.column("lens", width=60, anchor="center", stretch=False, minwidth=20)
        self.tree.column("cov", width=66, anchor="e", stretch=False, minwidth=20)
        sb = ttk.Scrollbar(tv_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")                     # eerst de schuifbalk: die wordt nooit weggedrukt
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Configure>", lambda e: self._fit_tree_cols(), add="+")
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)
        self.tree.bind("<Button-1>", self.on_tree_click, add="+")
        self._tree_tip_row = None
        self.tree.bind("<Motion>", self._tree_tip, add="+")
        self.tree.bind("<Leave>", lambda e: self._tree_tip(None), add="+")
        self.btn_add = ttk.Button(bf, text="+ Camera", style="Accent.TButton", command=self.add_camera)
        self.btn_add.grid(row=0, column=0, sticky="ew")
        self.btn_dup = ttk.Button(bf, text="Kopie", style="Soft.TButton", command=self.dup_camera)
        self.btn_dup.grid(row=0, column=1, sticky="ew", padx=6)
        self.btn_del = ttk.Button(bf, text="Wissen", style="Soft.TButton", command=self.del_camera)
        self.btn_del.grid(row=0, column=2, sticky="ew")
        for c in range(3):
            bf.columnconfigure(c, weight=1)
        for b in (self.btn_add, self.btn_dup, self.btn_del):
            b.configure(width=0)                            # knoppen zo breed als hun tekst (+ Camera past altijd)
        self.btn_show = ttk.Button(bf, text="Uit showbestand…", style="Soft.TButton", width=0,
                                   command=self.add_from_showfiles)
        self.btn_show.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(S(6), 0))
        # ---- obstakels ----
        to = ttk.Frame(self.nb_left, style="Inner.TFrame")
        self.nb_left.add(to, text="Blokken")
        ttk.Label(to, text="Eigen blokken die het zicht blokkeren (bv. een truss of decorstuk dat niet in de DXF staat). "
                           "Wat uit de DXF een obstakel is, kies je in Wereld.",
                  style="Muted.TLabel", wraplength=S(LIST_W - 10)).pack(anchor="w")
        self.blocks.build_list(to)
        # ---- gebieden (getekende heatmap-gebieden) ----
        tz = ttk.Frame(self.nb_left, style="Inner.TFrame")
        self.nb_left.add(tz, text="Gebieden")
        ttk.Label(tz, text="Extra heatmap-gebieden, bv. podium, B-stage, catwalk of looproute. + Gebied = rechthoek "
                           "trekken; Vrije vorm = hoekpunten klikken; Uit tekening = een blok aanklikken.",
                  style="Muted.TLabel", wraplength=S(LIST_W - 10)).pack(anchor="w")
        self.var_zones_pdf = tk.BooleanVar(value=True)
        ttk.Checkbutton(tz, text="Gebieden in PDF tonen", variable=self.var_zones_pdf,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(4, 0))
        zrow = ttk.Frame(tz, style="Inner.TFrame")
        zrow.pack(side="bottom", fill="x", pady=(6, 0))
        self.btn_zpoly = ttk.Button(zrow, text="Vrije vorm", style="Soft.TButton",
                                    command=lambda: self.set_mode("draw_poly"))
        self.btn_zpoly.grid(row=0, column=0, sticky="ew")
        self.btn_zdraw = ttk.Button(zrow, text="Uit tekening…", style="Soft.TButton", width=0, command=self.pick_area)
        self.btn_zdraw.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        for c in range(2):
            zrow.columnconfigure(c, weight=1, uniform="z")
        self.btn_zpoly.configure(width=0)
        self.areas.build_list(tz)
        # ---- personen (meetpoppen) ----
        tp = ttk.Frame(self.nb_left, style="Inner.TFrame")
        self.nb_left.add(tp, text="Personen")
        ttk.Label(tp, text="Meetpoppen: zie hoe groot iemand in beeld is. + Persoon = klikken waar hij staat. Telt niet "
                           "mee voor de heatmap en blokkeert geen zicht.",
                  style="Muted.TLabel", wraplength=S(LIST_W - 10)).pack(anchor="w")
        self.persons.build_list(tp)
        # ---- project ----
        st = ttk.Frame(self.nb_left, style="Inner.TFrame")
        self.nb_left.add(st, text="Project")
        self.var_unit = tk.StringVar(value="mm")
        self.var_target = tk.StringVar(value=fmt(1.5, 2))
        self.var_res = tk.StringVar(value=DEFAULT_RES)
        # projectgegevens (voorblad en kop van de PDF, v0.028)
        self.var_venue = tk.StringVar(value="")
        self.var_client = tk.StringVar(value="")
        self.var_showdate = tk.StringVar(value="")
        self.var_rev = tk.StringVar(value="1")
        self.pdf_parts = pdf_parts()
        info = ttk.Frame(st, style="Inner.TFrame")
        info.grid(row=0, column=0, sticky="ew")
        info.columnconfigure(0, weight=3)
        info.columnconfigure(1, weight=1)
        self.lbl_info_head = ttk.Label(info, text="Projectgegevens", style="Value.TLabel")
        self.lbl_info_head.grid(row=0, column=0, columnspan=2, sticky="w")
        self.ent_show = ttk.Entry(info, textvariable=self.var_project, width=22)
        self.ent_venue = ttk.Entry(info, textvariable=self.var_venue, width=22)
        self.ent_client = ttk.Entry(info, textvariable=self.var_client, width=22)
        self.ent_showdate = ttk.Entry(info, textvariable=self.var_showdate, width=14)
        self.ent_rev = ttk.Entry(info, textvariable=self.var_rev, width=5)
        r = 1
        for lab, w in (("Show", self.ent_show), ("Venue", self.ent_venue), ("Klant", self.ent_client)):
            ttk.Label(info, text=lab, style="Muted.TLabel").grid(row=r, column=0, columnspan=2, sticky="w", pady=(4, 0))
            w.grid(row=r + 1, column=0, columnspan=2, sticky="ew")
            r += 2
        ttk.Label(info, text="Showdatum", style="Muted.TLabel").grid(row=r, column=0, sticky="w", pady=(4, 0))
        ttk.Label(info, text="Revisie (v)", style="Muted.TLabel").grid(row=r, column=1, sticky="w", padx=(8, 0),
                                                                      pady=(4, 0))
        self.ent_showdate.grid(row=r + 1, column=0, sticky="ew")
        self.ent_rev.grid(row=r + 1, column=1, sticky="ew", padx=(8, 0))
        self._bind_nudge(self.ent_rev, self._nudge_rev)
        ttk.Label(info, text="Opmerking (op het voorblad)", style="Muted.TLabel").grid(row=r + 2, column=0, columnspan=2,
                                                                                      sticky="w", pady=(4, 0))
        self.txt_note = self._themed(tk.Text(info, height=3, width=22, wrap="word", relief="flat", borderwidth=0,
                                             highlightthickness=1, padx=4, pady=3, font=(FONT_FAMILY, 9),
                                             undo=True),
                                     background="field", foreground="text", insertbackground="text",
                                     highlightbackground="border", highlightcolor="focus",
                                     selectbackground="sel", selectforeground="text")
        self.txt_note.grid(row=r + 3, column=0, columnspan=2, sticky="ew")
        self.lbl_calc_head = ttk.Label(st, text="Berekening", style="Value.TLabel")
        self.lbl_calc_head.grid(row=1, column=0, sticky="w", pady=(12, 0))
        rows = [("Doelhoogte boven podium (m)", ttk.Entry(st, textvariable=self.var_target, width=22)),
                ("Beeldresolutie Follow-Me", ttk.Combobox(st, textvariable=self.var_res,
                                                          values=list(RESOLUTIONS.keys()),
                                                          state="readonly", width=20))]
        for r, (lab, w) in enumerate(rows, start=1):
            ttk.Label(st, text=lab, style="Muted.TLabel").grid(row=r * 2, column=0, sticky="w", pady=(4, 0))
            w.grid(row=r * 2 + 1, column=0, sticky="ew")
        st.columnconfigure(0, weight=1)
        self.ent_target = rows[0][1]
        self.cmb_res = rows[1][1]
        self.ent_target.bind("<Return>", lambda e: self._target_changed())
        self.ent_target.bind("<FocusOut>", lambda e: self._target_changed())
        self._bind_nudge(self.ent_target, self._nudge_target)
        self.ent_target.bind("<KeyRelease>", lambda e: self._target_changed(500) if e.keysym not in NAV_KEYS else None,
                             add="+")
        rows[1][1].bind("<<ComboboxSelected>>", lambda e: self.invalidate("analysis"))
        self._build_quality(st, 6)
        # ---- wereld: alles uit de DXF (v0.030) ----
        tw = ttk.Frame(self.nb_left, style="Inner.TFrame")
        self.nb_left.add(tw, text="Wereld")
        self.var_context = tk.BooleanVar(value=True)
        self._build_world(tw)
        self.nb_left.bind("<<NotebookTabChanged>>", lambda e: self._on_left_tab())

        # --- midden: plattegrond ---
        _, mid = self._card(root, row=1, column=2, sticky="nsew", padx=0, pady=(S(8), S(6)))
        tb = ttk.Frame(mid, style="Inner.TFrame")
        tb.pack(fill="x", pady=(0, 6))
        self.tool_bar = tb
        tb.bind("<Configure>", lambda e: self._fit_bars())
        self.var_view = tk.StringVar(value=VIEW_LABEL["top"])
        self.cmb_view = ttk.Combobox(tb, textvariable=self.var_view, values=[lab for _k, lab in VIEWS],
                                     state="readonly", width=8)
        self.cmb_view.pack(side="left")
        self.cmb_view.bind("<<ComboboxSelected>>", lambda e: self.on_view_change())
        self.btn_one = ttk.Button(tb, text="1:1", style="Soft.TButton", width=0, command=lambda: self._op_set_one(True))
        self.var_opdots = tk.BooleanVar(value=False)
        self.chk_opdots = ttk.Checkbutton(tb, text="Heatmap-punten", variable=self.var_opdots, style="Card.TCheckbutton",
                                          command=lambda: self._schedule_aux(10))
        self.btn_pick = ttk.Button(tb, text="Aanwijzen", style="Soft.TButton", width=0, command=self.toggle_pick)
        self.btn_pick.pack(side="left", padx=(12, 0))
        self.btn_pick._tip_text = "Objecten in de wereld aanwijzen (A). Klik = kiezen, rechtsklik = menu, Esc = stoppen."
        self.btn_pick.bind("<Enter>", lambda e: self._widget_tip(self.btn_pick, True), add="+")
        self.btn_pick.bind("<Leave>", lambda e: self._widget_tip(self.btn_pick, False), add="+")
        self.btn_fit = ttk.Button(tb, text="Passend", style="Soft.TButton", width=0, command=self.fit_view)
        self.btn_fit.pack(side="right")
        self.var_heat = tk.StringVar(value=HEAT_LABEL["selected"])
        self.cmb_heat = ttk.Combobox(tb, textvariable=self.var_heat, values=[lab for key, lab in HEAT_MODES if key not in HEAT_MULTICAM],
                                     state="readonly", width=19)
        self.cmb_heat.pack(side="right", padx=(0, 8))
        self.cmb_heat.bind("<<ComboboxSelected>>", lambda e: self.on_heat_change())
        self.btn_ta = ttk.Button(tb, text="", style="Soft.TButton", width=0, command=self.show_tracking_area)
        self._ta_short = False
        self.btn_ta._tip_text = (TA_TIP)
        self.btn_ta.bind("<Enter>", lambda e: self._widget_tip(self.btn_ta, True), add="+")
        self.btn_ta.bind("<Leave>", lambda e: self._widget_tip(self.btn_ta, False), add="+")
        self.canvas = self._themed(tk.Canvas(mid, highlightthickness=0, cursor="arrow"), background="plan_bg")
        self.clicks.cursor_widgets.append(self.canvas)
        self.canvas.pack(fill="both", expand=True)
        # voor-, zij-, camera- en operatorbeeld (alleen bekijken)
        self.aux_box = ttk.Frame(mid, style="Inner.TFrame")
        self.aux_box.rowconfigure(0, weight=1)
        self.aux_box.columnconfigure(0, weight=1)
        self.aux = self._themed(tk.Canvas(self.aux_box, highlightthickness=0), background="plan_bg")
        self.aux.grid(row=0, column=0, sticky="nsew")
        self.aux_vsb = ttk.Scrollbar(self.aux_box, orient="vertical", command=self.aux.yview)
        self.aux_hsb = ttk.Scrollbar(self.aux_box, orient="horizontal", command=self.aux.xview)
        self.aux.configure(xscrollcommand=self.aux_hsb.set, yscrollcommand=self.aux_vsb.set)
        self.aux.bind("<Configure>", lambda e: self._schedule_aux(150))
        self.aux.bind("<ButtonPress-1>", lambda e: self.aux.scan_mark(e.x, e.y) if self._op_scroll() else None)
        self.aux.bind("<B1-Motion>", lambda e: self.aux.scan_dragto(e.x, e.y, gain=1) if self._op_scroll() else None)
        self.aux.bind("<MouseWheel>", self._aux_wheel)
        self.aux.bind("<Shift-MouseWheel>", lambda e: self._aux_wheel(e, True))
        self._aux_key = None
        self._aux_gen = None
        self._aux_job = None
        self._aux_cache = {}
        self._aux_img = None
        lbar = ttk.Frame(mid, style="Inner.TFrame")
        lbar.pack(fill="x", side="bottom", pady=(6, 0))
        self.legend_bar = lbar

        self.legend = self._themed(tk.Canvas(lbar, height=20, highlightthickness=0), background="card")
        self.legend.pack(side="left", fill="x", expand=True)
        self.legend.bind("<Configure>", lambda e: self._build_legend())
        self.legend.bind("<Enter>", lambda e: self._legend_tip(True))
        self.legend.bind("<Leave>", lambda e: self._legend_tip(False))
        self._tip = None
        self._build_legend()
        cv = self.canvas
        cv.bind("<Configure>", lambda e: self._on_canvas_resize())
        cv.bind("<ButtonPress-1>", self.on_press)
        cv.bind("<B1-Motion>", self.on_drag)
        cv.bind("<ButtonRelease-1>", self.on_release)
        cv.bind("<ButtonPress-2>", self.on_pan_start)
        cv.bind("<B2-Motion>", self.on_pan_move)
        cv.bind("<ButtonPress-3>", self.on_pan_start)
        cv.bind("<B3-Motion>", self.on_pan_move)
        cv.bind("<Motion>", self.on_motion)
        cv.bind("<ButtonPress-3>", lambda e: setattr(self, "_r3", (e.x, e.y)), add="+")
        cv.bind("<ButtonRelease-3>", self._on_right_release, add="+")
        cv.bind("<Leave>", lambda e: (self._widget_tip_hide(), self._pick_leave()), add="+")
        cv.bind("<Double-Button-1>", lambda e: self._finish_poly())
        cv.bind("<MouseWheel>", self.on_wheel)
        cv.bind("<Button-4>", lambda e: self.zoom_at(e.x, e.y, 1.15))
        cv.bind("<Button-5>", lambda e: self.zoom_at(e.x, e.y, 1 / 1.15))
        root.bind("<Escape>", lambda e: self._escape())
        root.bind("<Return>", lambda e: self._finish_poly() if self.mode == "draw_poly" else
                  self._finish_pick_area() if self.pick_zone else None, add="+")
        # sneltoetsen
        root.bind("<Control-o>", lambda e: self.open_project())
        root.bind("<Control-O>", lambda e: self.open_dxf())
        root.bind("<Control-s>", lambda e: self.save_project())
        root.bind("<Control-p>", lambda e: self.export_pdf())
        root.bind("<Control-n>", lambda e: self.add_camera() if self.stage is not None else None)
        root.bind("<F5>", lambda e: self.fit_view())
        root.bind("<KeyPress-a>", self._pick_key, add="+")
        root.bind("<Control-z>", self._key_undo)                # v0.031: ongedaan maken / opnieuw
        root.bind("<Control-Z>", self._key_redo)                # Ctrl+Shift+Z
        root.bind("<Control-y>", self._key_redo)
        root.bind("<Control-Y>", self._key_redo)
        root.bind("<ButtonRelease>", lambda e: self._hist_soon(), add="+")
        root.bind("<KeyRelease>", self._hist_key, add="+")
        root.bind("<FocusOut>", lambda e: self._hist_soon(force=True), add="+")
        root.bind("<FocusIn>", self._hist_focus_in, add="+")
        root.bind("<KeyPress-A>", self._pick_key, add="+")
        root.bind("<Control-D>", lambda e: self.toggle_perf())
        self.tree.bind("<Delete>", lambda e: self.del_camera())

        # --- rechts: camerabeeld + Eigenschappen | Waarden (| Multicam) ---
        rs = lambda n: int(round(n * (1.0 + RIGHT_GROWTH * (self.ui - 1.0))))   # rechterkolom groeit minder mee
        right = ttk.Frame(root, style="Bg.TFrame", width=rs(470))
        right.grid(row=1, column=3, sticky="nse", padx=(S(6), S(8)), pady=(S(8), S(6)))
        self.right_col = right
        right.grid_propagate(False)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        _, vw = self._card(right, row=0, column=0, sticky="ew", pady=(0, 6))
        vh = ttk.Frame(vw, style="Inner.TFrame")
        vh.pack(fill="x")
        self.lbl_view = ttk.Label(vh, text="Camerabeeld", style="Head.TLabel")
        self.lbl_view.pack(side="left")
        ttk.Button(vh, text="?", style="Compact.TButton", width=2, command=self.show_view_help).pack(side="right")
        self.view_w, self.view_h = rs(440), rs(248)
        self.view = self._themed(tk.Canvas(vw, width=self.view_w, height=self.view_h, highlightthickness=0),
                                 background="view_bg")
        self.view.pack(pady=(6, 0))
        _, vals = self._card(right, row=1, column=0, sticky="nsew")
        self.nb_vals = ttk.Notebook(vals)
        self.nb_vals.pack(fill="both", expand=True)
        # ---- Eigenschappen (scrollt als het niet past) ----
        tprops = ttk.Frame(self.nb_vals, style="Inner.TFrame", padding=(0, 6, 0, 0))
        self.nb_vals.add(tprops, text="Eigenschappen")
        tprops.rowconfigure(0, weight=1)
        tprops.columnconfigure(0, weight=1)
        self.left_canvas = self._themed(tk.Canvas(tprops, highlightthickness=0, borderwidth=0), background="card")
        self.left_canvas.grid(row=0, column=0, sticky="nsew")
        self.left_sb = ttk.Scrollbar(tprops, orient="vertical", command=self.left_canvas.yview)
        self.left_canvas.configure(yscrollcommand=self.left_sb.set)
        prc = ttk.Frame(self.left_canvas, style="Inner.TFrame")
        self.left_inner = prc
        self._left_win = self.left_canvas.create_window(0, 0, anchor="nw", window=prc)
        self.left_canvas.bind("<Configure>", lambda e: self._fit_left())
        prc.bind("<Configure>", lambda e: self._fit_left())
        for wdg in (self.left_canvas, prc):
            wdg.bind("<MouseWheel>", lambda e: self._left_wheel(-1 if e.delta > 0 else 1))
            wdg.bind("<Button-4>", lambda e: self._left_wheel(-1))
            wdg.bind("<Button-5>", lambda e: self._left_wheel(1))
        ph = ttk.Frame(prc, style="Inner.TFrame")
        ph.pack(fill="x")
        self.lbl_props = ttk.Label(ph, text="Camera", style="Head.TLabel")
        self.lbl_props.pack(side="left")
        ttk.Button(ph, text="?", style="Compact.TButton", width=2, command=self.show_props_help).pack(side="right")
        pr = ttk.Frame(prc, style="Inner.TFrame")
        pr.pack(fill="x")
        self.cam_props = pr
        self.var_name = tk.StringVar()
        self.var_lens = tk.StringVar(value="4 mm")
        self.vars_num = {k: tk.StringVar() for k in ("x", "y", "z", "pan", "tilt", "roll")}
        ttk.Label(pr, text="Naam", style="Muted.TLabel").grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(pr, text="Lens", style="Muted.TLabel").grid(row=1, column=3, sticky="w", pady=(6, 0))
        self.btn_lenses = ttk.Button(pr, text="Vergelijken…", style="Compact.TButton", width=0, command=self.show_lenses)
        self.btn_lenses.grid(row=1, column=4, columnspan=2, sticky="e", pady=(4, 2))
        self.ent_name = ttk.Entry(pr, textvariable=self.var_name, width=14)
        self.ent_name.grid(row=2, column=0, columnspan=3, sticky="ew", padx=(0, 6))
        self.cmb_lens = ttk.Combobox(pr, textvariable=self.var_lens, values=[l.name for l in LENSES],
                                     state="readonly", width=10)
        self.cmb_lens.grid(row=2, column=3, columnspan=3, sticky="ew")
        self.cmb_lens.bind("<<ComboboxSelected>>", lambda e: self.apply_props())
        self.ent_name.bind("<Return>", lambda e: self.apply_props())
        self.ent_name.bind("<FocusOut>", lambda e: self.apply_props())
        self.num_entries = {}
        labels = [("x", "X (m)"), ("y", "Y (m)"), ("z", "Z (m)"), ("pan", "Pan (°)"), ("tilt", "Tilt (°)"),
                  ("roll", "Roll (°)")]
        for n, (key, lab) in enumerate(labels):
            r = 3 + (n // 3) * 2
            c = (n % 3) * 2
            ttk.Label(pr, text=lab, style="Muted.TLabel").grid(row=r, column=c, columnspan=2, sticky="w",
                                                                pady=(6, 0))
            e = ttk.Entry(pr, textvariable=self.vars_num[key], width=8)
            e.grid(row=r + 1, column=c, columnspan=2, sticky="ew", padx=(0, 6 if c < 4 else 0))
            e.bind("<Return>", lambda ev: self.apply_props())
            e.bind("<FocusOut>", lambda ev: self.apply_props())
            self._bind_nudge(e, lambda d, big, k=key: self._nudge_cam(k, d, big))
            e.bind("<KeyRelease>", self._on_typing, add="+")
            self.num_entries[key] = e
        for c in range(6):
            pr.columnconfigure(c, weight=1)
        bf2 = ttk.Frame(pr, style="Inner.TFrame")
        bf2.grid(row=7, column=0, columnspan=6, sticky="ew", pady=(10, 0))
        self.btn_place = ttk.Button(bf2, text="Plaats op tekening", style="Soft.TButton",
                                    command=lambda: self.set_mode("place"))
        self.btn_place.pack(side="left", fill="x", expand=True)
        self.btn_aim = ttk.Button(bf2, text="Richt op punt", style="Soft.TButton",
                                  command=lambda: self.set_mode("aim"))
        self.btn_aim.pack(side="left", fill="x", expand=True, padx=(6, 0))
        bf3 = ttk.Frame(pr, style="Inner.TFrame")
        bf3.grid(row=8, column=0, columnspan=6, sticky="ew", pady=(6, 0))
        self.var_flip = tk.BooleanVar(value=False)
        ttk.Checkbutton(bf3, text="Ondersteboven", variable=self.var_flip, style="Card.TCheckbutton",
                        command=self.apply_props).pack(side="left")
        self.btn_fm = ttk.Button(bf3, text="Uit Follow-Me…", style="Soft.TButton", command=self.show_fm_import)
        self.btn_fm.pack(side="right")
        bf4 = ttk.Frame(pr, style="Inner.TFrame")
        bf4.grid(row=9, column=0, columnspan=6, sticky="ew", pady=(8, 0))
        ttk.Label(bf4, text=tx("ta"), style="Muted.TLabel").pack(side="left")
        self.lbl_cam_ta = ttk.Label(bf4, text="", style="Card.TLabel")
        self.lbl_cam_ta.pack(side="left", padx=(10, 0))
        self.blocks.build_props(prc)
        self.areas.build_props(prc)
        self.persons.build_props(prc)
        # ---- Waarden ----
        tv1 = ttk.Frame(self.nb_vals, style="Inner.TFrame", padding=(0, 6, 0, 0))
        self.nb_vals.add(tv1, text="Waarden")
        self.lbl_total = ttk.Label(tv1, text="", style="Warn.TLabel")     # melding onderin, alleen als er iets is
        vf = ttk.Frame(tv1, style="Inner.TFrame")
        vf.pack(fill="both", expand=True)
        self.val_canvas = self._themed(tk.Canvas(vf, highlightthickness=0), background="card")
        vsb = ttk.Scrollbar(vf, orient="vertical", command=self.val_canvas.yview)
        self.val_canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.val_canvas.pack(side="left", fill="both", expand=True)
        self.values = ttk.Frame(self.val_canvas, style="Inner.TFrame")
        self._val_win = self.val_canvas.create_window(0, 0, anchor="nw", window=self.values)
        self.val_canvas.bind("<Configure>", lambda e: self._wrap_values())
        self.values.bind("<Configure>", lambda e: self.val_canvas.configure(
            scrollregion=(0, 0, self.values.winfo_reqwidth(), self.values.winfo_reqheight())))
        for wdg in (self.val_canvas, self.values):
            self._val_wheel(wdg)
        self._build_value_blocks()
        self.mc_frame = ttk.Frame(self.nb_vals, style="Inner.TFrame", padding=(0, 6, 0, 0))
        self.nb_vals.add(self.mc_frame, text="Multicam")
        self.nb_vals.tab(TAB_MC, state="hidden")
        self._mc_sig = None

        # --- statusbalk met sneltoetsen ---
        sbar = ttk.Frame(root, style="Status.TFrame", padding=(S(10), S(3)))
        sbar.grid(row=2, column=0, columnspan=4, sticky="ew")
        self.status_bar = sbar
        self.keys_bar = ttk.Frame(sbar, style="Status.TFrame")
        self.keys_bar.pack(side="right")
        for k, (key, what) in enumerate(SHORTCUTS):
            ttk.Label(self.keys_bar, text=key, style="Key.TLabel").pack(side="left", padx=(S(12) if k else 0, 4))
            ttk.Label(self.keys_bar, text=what, style="Status.TLabel").pack(side="left")
        self.lbl_coord = ttk.Label(sbar, text="", style="Status.TLabel")
        self.lbl_coord.pack(side="right", padx=(0, S(16)))
        # zichtlijn: stand + Bereken + Automatisch (v0.027.1: van de tekening naar de statusbalk)
        occ = ttk.Frame(sbar, style="Status.TFrame")
        occ.pack(side="right", padx=(0, S(20)))
        self.occ_bar = occ
        self.lbl_occ = ttk.Label(occ, text="", style="Status.TLabel")
        self.lbl_occ.pack(side="left", padx=(0, 8))
        self.btn_calc = ttk.Button(occ, text="Bereken", style="Compact.TButton", width=0, command=self.calc_occlusion)
        self.btn_calc.pack(side="left", padx=(0, 8))
        self.var_auto = tk.BooleanVar(value=bool(self.settings.get("auto_occlusion", True)))
        self.chk_auto = ttk.Checkbutton(occ, text="Automatisch", variable=self.var_auto, style="Status.TCheckbutton",
                                        command=self.on_auto_toggle)
        self.chk_auto.pack(side="left")
        self.lbl_status = ttk.Label(sbar, text="Open een DXF om te beginnen.", style="Status.TLabel")
        self.lbl_status.pack(side="left")
        self._lbl_measure = ttk.Label(sbar, text="", style="Status.TLabel")      # nooit getoond: alleen meten
        self.progress = ttk.Progressbar(sbar, orient="horizontal", length=220, mode="determinate", maximum=100)
        self._paint_icons()
        self._rail_marks()
        self._set_enabled(False)

    def show_view_help(self):
        messagebox.showinfo("Camerabeeld", "Punten = speelvlak op doelhoogte, gekleurd naar beeldkwaliteit.\n"
                                           "Grijs vlak = obstakel, donkere punten = zicht geblokkeerd.\n"
                                           "Poppetjes = personen (tabblad Personen) met hun lengte in pixels.",
                            parent=self.root)

    def _widget_tip(self, widget, show, box=None):
        """Tooltip (tekst in widget._tip_text) onder een knop, of onder een regel (box = x, y, b, h) in een lijst."""
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None
        text = getattr(widget, "_tip_text", "")          # nog geen tekst: geen tooltip, geen crash (v0.031.2)
        if not show or not text:
            return
        tip = tk.Toplevel(self.root)
        tip.wm_overrideredirect(True)
        self._themed(tk.Label(tip, text=text, justify="left", font=(FONT_FAMILY, 9), padx=10, pady=6,
                              borderwidth=1, relief="solid", wraplength=self.S(320)),
                     background="card2", foreground="text").pack()
        tip.update_idletasks()
        x = min(widget.winfo_rootx(), self.root.winfo_rootx() + self.root.winfo_width() - tip.winfo_reqwidth() - 8)
        tip.geometry("+%d+%d" % (max(0, x), widget.winfo_rooty() + (box[1] + box[3] if box else
                                                                          widget.winfo_height()) + 4))
        self._tip = tip

    def _legend_tip(self, show):
        """Tooltip bij de legenda met de persoonslengte per kleur."""
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None
        if not show or self.heat_mode() in ("off", "overlap"):
            return
        tip = tk.Toplevel(self.root)
        tip.wm_overrideredirect(True)
        self._themed(tk.Label(tip, text=legend_angle_text() if self.heat_mode() == "angle" else legend_person_text(),
                              justify="left", font=(FONT_FAMILY, 9), padx=10, pady=6,
                              borderwidth=1, relief="solid"), background="card2", foreground="text").pack()
        tip.update_idletasks()
        x = self.legend.winfo_rootx()
        y = self.legend.winfo_rooty() - tip.winfo_reqheight() - 6
        tip.geometry("+%d+%d" % (x, max(0, y)))
        self._tip = tip

    def _paint_icons(self):
        """Iconen in de kleur van het thema (opnieuw na wisselen)."""
        self._icons = {}
        # eigen grijs icoon voor 'niet beschikbaar' i.p.v. het gerasterde icoon van Windows (v0.031.1)
        for b in self.menu_btns.values():
            b.configure(image=(self._icon(b._icon_name, 18), "disabled", self._icon(b._icon_name, 18, COL_DISABLED)))
        for b in self.rail_btns:
            b.configure(image=(self._icon(b._icon_name, 22), "disabled", self._icon(b._icon_name, 22, COL_DISABLED)))
        if hasattr(self, "btn_pick") and str(self.btn_pick.cget("text")) == "":
            self.btn_pick.configure(image=self._icon("pick", 18))        # icoonstand: nieuw icoon in themakleur
        self._logo_img = tk.PhotoImage(master=self.root, data=base64.b64encode(
            logo_png(self.S(26), COL_TEXT)).decode("ascii"))
        self.lbl_logo.configure(image=self._logo_img)

    def _rail_marks(self):
        k = self.nb_left.index("current") if self.nb_left.tabs() else 0
        for i, b in enumerate(self.rail_btns):
            b.configure(style="RailOn.TButton" if i == k else "Rail.TButton")
        self.lbl_section.configure(text=SECTIONS[k][0] if k < len(SECTIONS) else "")

    # ---- lijstpaneel breder slepen (v0.035) ----
    def _bind_list_drag(self, w, column=False):
        """Slepen aan de rand van het paneel (of, bij een lijst, aan een kolomrand) maakt het paneel breder; de naam krijgt die
        ruimte. Dubbelklik = standaard."""
        st = {}

        def press(ev):
            st.clear()
            if column and w.identify_region(ev.x, ev.y) != "separator":
                return None
            st.update(x=ev.x_root, w=self.list_w)
            return "break"

        def move(ev):
            if not st:
                return None
            self.set_list_width(st["w"] + ev.x_root - st["x"])
            return "break"

        def release(_ev):
            if not st:
                return None
            st.clear()
            self.settings["list_extra"] = int(round((self.list_w - self.S(LIST_W)) / self.ui))
            save_settings(self.settings)
            return "break"

        def reset(ev):
            if column and w.identify_region(ev.x, ev.y) != "separator":
                return None
            self.set_list_width(self.S(LIST_W))
            st.update(x=ev.x_root, w=self.list_w)
            return "break"
        w.bind("<Button-1>", press, add="+")
        w.bind("<B1-Motion>", move, add="+")
        w.bind("<ButtonRelease-1>", release, add="+")
        w.bind("<Double-Button-1>", reset, add="+")

    def set_list_width(self, want):
        """Breedte van het lijstpaneel (px); nooit smaller dan standaard, en de plattegrond houdt PLAN_MIN_W."""
        S = self.S
        room = self.root.winfo_width() - self.rail.winfo_width() - self.right_col.winfo_width() - S(PLAN_MIN_W) - S(50)
        w = max(S(LIST_W), min(int(want), S(LIST_W + LIST_GROW), room))
        if w == self.list_w:
            return
        self.list_w = w
        self.list_panel.configure(width=w)
        self.list_panel.master.configure(width=w + 24)

    def _list_room(self, ev):
        """Venster groter of kleiner: de bewaarde breedte (instelling van deze pc) opnieuw passend maken."""
        if ev.widget is self.root and ev.width != self._list_room_w:
            self._list_room_w = ev.width
            try:
                extra = float(self.settings.get("list_extra", 0) or 0)
            except (TypeError, ValueError):
                extra = 0.0
            self.set_list_width(self.S(LIST_W) + extra * self.ui)

    def show_section(self, k):
        """Zijbalk: wat staat er in de lijst (0 camera's, 1 blokken, 2 gebieden, 3 personen, 4 project, 5 wereld)."""
        self.nb_left.select(k)
        self._rail_marks()

    def toggle_theme(self):
        self.set_theme("light" if THEME_KEY[0] == "dark" else "dark")

    def set_theme(self, name, save=True):
        """Donker of licht, direct (zonder herstart). Wordt op deze pc onthouden, niet in het project."""
        name = apply_theme(name)
        setup_style(self.root, self.ui)

        def walk(w):
            yield w
            for c in w.winfo_children():
                yield from walk(c)
        for w in walk(self.root):
            th = getattr(w, "_th", None)
            if th:
                try:
                    w.configure(**{o: THEME[k] for o, k in th.items()})
                except tk.TclError:
                    pass
            if isinstance(w, ttk.Combobox):
                try:
                    pd = w.tk.eval("ttk::combobox::PopdownWindow %s" % w)
                    w.tk.call(pd + ".f.l", "configure", "-background", THEME["card2"], "-foreground", COL_TEXT,
                              "-selectbackground", THEME["accent"])
                except tk.TclError:
                    pass
        self._paint_icons()
        self._rail_marks()
        self._draw_angle_scale()
        for w in [self.root] + [c for c in self.root.winfo_children() if isinstance(c, tk.Toplevel)]:
            set_titlebar(w)
        self._lines = None
        self._heat_sig = None
        self._aux_key = None
        self._aux_cache = {}
        self._build_legend()
        if save:
            self.settings["theme"] = name
            save_settings(self.settings)
        if self.stage is None:
            self._draw_empty()
        else:
            self.invalidate("plan", "heat", "cameras", "obst", "zones", "persons", "view")
            if self.view_mode() != "top":
                self._schedule_aux(10)
        self._update_values() if self.stage is not None else None

    def S(self, n):
        """Pixelmaat geschaald met de Windows-schaal."""
        return int(round(n * self.ui))

    def _fit_bars(self):
        if not hasattr(self, "status_bar"):           # nog aan het opbouwen
            return
        self._fit_bars_guarded()

    def _fit_bars_guarded(self):
        """Bovenbalk en werkbalk passend houden bij grote Windows-schaal (150 %): eerst valt de ondertitel weg,
        de heatmap-keuzelijst wordt smaller (tot 12 tekens). Operator view: geen heatmap-keuze (zie Heatmap-punten).
        Niet opnieuw beginnen terwijl hij bezig is (een knop die van tekst naar icoon gaat, verandert de werkbalk)."""
        if getattr(self, "_fitting", False):
            return
        self._fitting = True
        try:
            self._fit_bars_now()
        finally:
            self._fitting = False

    def _fit_bars_now(self):
        top, sub = self.top_bar, self.lbl_sub
        # v0.030.2: niets veranderd aan maten en teksten -> niets doen (dit meten kost op Windows veel tijd en liep
        # bij elke statusmelding, ook tijdens Toepassen)
        key = (top.winfo_width(), self.status_bar.winfo_width(), self.tool_bar.winfo_width(),
               getattr(self, "_status_full", ""), self._loading, self.view_mode(), THEME_KEY[0],
               str(self.btn_ta.cget("text")), self.btn_ta.winfo_ismapped(), str(self.lbl_occ.cget("text")),
               str(sub.cget("text")), self.btn_calc.winfo_ismapped())
        if key == getattr(self, "_fit_key", None):
            return
        self._fit_key = key
        others = sum(c.winfo_reqwidth() for c in top.winfo_children() if c is not sub) + self.S(80)
        if sub.winfo_ismapped() and others + sub.winfo_reqwidth() > top.winfo_width():
            sub.pack_forget()
        elif not sub.winfo_ismapped() and others + sub.winfo_reqwidth() <= top.winfo_width() - self.S(20):
            sub.pack(side="left", pady=(2, 0), after=self._sub_after)
        # statusbalk: sneltoetsen wijken als de melding de ruimte nodig heeft; past de melding dan nog niet,
        # dan wordt hij ingekort met '…' (de hele tekst blijft in _status_full)
        sb, keys, lbl = self.status_bar, self.keys_bar, self.lbl_status
        full = getattr(self, "_status_full", str(lbl.cget("text")))
        meas = self._lbl_measure                       # onzichtbaar meetlabel: het echte label knippert niet

        def need_for(text):
            meas.configure(text=text)
            meas.update_idletasks()
            return meas.winfo_reqwidth()

        def padx(w):
            v = [int(float(x)) for x in re.findall(r"-?\d+(?:\.\d+)?", str(w.pack_info().get("padx", 0)))]
            return sum(v) if len(v) > 1 else 2 * (v[0] if v else 0)
        sb.update_idletasks()
        inner = sb.winfo_width() - 2 * self.S(10)
        right = sum(c.winfo_reqwidth() + padx(c) for c in sb.winfo_children()
                    if c not in (keys, lbl) and c.winfo_ismapped() and c.pack_info().get("side") == "right")
        left = sum(c.winfo_reqwidth() + padx(c) for c in sb.winfo_children()
                   if c is not lbl and c.winfo_ismapped() and c.pack_info().get("side") == "left")
        room_nokeys = inner - right - left - self.S(16)
        room_keys = room_nokeys - keys.winfo_reqwidth() - self.S(12)
        need = need_for(full)
        show_keys = need <= room_keys and not self._loading     # tijdens laden: geen sneltoetsen (rustig beeld)
        if show_keys and not keys.winfo_ismapped():
            keys.pack(side="right", before=self.lbl_coord)
        elif not show_keys and keys.winfo_ismapped():
            keys.pack_forget()
        r = room_keys if show_keys else room_nokeys
        txt = full
        if need > r > 40:
            n = max(1, int(len(full) * r / float(need)))
            while n > 1 and need_for(full[:n].rstrip() + "…") > r:
                n -= max(1, n // 20)
            txt = full[:n].rstrip() + "…"
        if str(lbl.cget("text")) != txt:
            lbl.configure(text=txt)
        tb = self.tool_bar
        op = self.view_mode() == "operator"
        if op and self.cmb_heat.winfo_ismapped():
            self.cmb_heat.pack_forget()
        elif not op and not self.cmb_heat.winfo_ismapped():
            self.cmb_heat.pack(side="right", padx=(0, 8), after=self.btn_fit)

        def too_wide():
            tb.update_idletasks()
            return sum(c.winfo_reqwidth() for c in tb.winfo_children() if c.winfo_ismapped()) + self.S(36) > \
                tb.winfo_width()
        if op:
            return
        width = 19
        self.cmb_heat.configure(width=width)
        icon_mode = str(self.btn_pick.cget("text")) == ""
        if not icon_mode:
            self._pick_text_w = self.btn_pick.winfo_reqwidth()
        elif getattr(self, "_pick_text_w", None):
            tb.update_idletasks()
            used = sum(c.winfo_reqwidth() for c in tb.winfo_children() if c.winfo_ismapped())
            if used - self.btn_pick.winfo_reqwidth() + self._pick_text_w + self.S(36) + 8 <= tb.winfo_width():
                self.btn_pick.configure(text="Aanwijzen", image="", compound="none")    # weer ruimte: tekst
                icon_mode = False
        if self._ta_short and self.btn_ta.winfo_ismapped():
            self._ta_short = False
            self.btn_ta.configure(text=getattr(self.btn_ta, "_full", self.btn_ta.cget("text")))
        while width > 9 and too_wide():
            width -= 1
            self.cmb_heat.configure(width=width)
        if self.btn_ta.winfo_ismapped() and too_wide():
            self._ta_short = True                        # krap (150 %): alleen 'Tracking area ▾'
            self.btn_ta.configure(text="%s ▾" % tx("ta"))
        if not icon_mode and too_wide():                 # nog steeds krap: Aanwijzen alleen als icoon (v0.030)
            self._pick_text_w = self.btn_pick.winfo_reqwidth()
            self.btn_pick.configure(text="", image=self._icon("pick", 18), compound="image")


    def _fit_left(self):
        """Linkerkolom: binnenkant even breed als de kolom en minstens even hoog (dan rekt de cameralijst mee);
        is de inhoud hoger dan het venster, dan verschijnt de scrollbalk."""
        cv = self.left_canvas
        cw, ch = cv.winfo_width(), cv.winfo_height()
        need = self.left_inner.winfo_reqheight()
        sb_w = self.left_sb.winfo_reqwidth()
        scroll = need > ch + 1
        if scroll and not self.left_sb.winfo_ismapped():
            self.left_sb.grid(row=0, column=1, sticky="ns")
        elif not scroll and self.left_sb.winfo_ismapped():
            self.left_sb.grid_remove()
            cv.yview_moveto(0)
        w = cw if not scroll else max(1, cw - (0 if self.left_sb.winfo_ismapped() else sb_w))
        cv.itemconfigure(self._left_win, width=w, height=max(ch, need))
        cv.configure(scrollregion=(0, 0, w, max(ch, need)))

    def _left_wheel(self, step):
        if self.left_sb.winfo_ismapped():
            self.left_canvas.yview_scroll(step, "units")

    # ------------------------------------------------------------- lenzen vergelijken (v0.035)
    def show_lenses(self):
        """Venster Lenzen vergelijken: per lens hoeveel van de tracking area goed, matig, slecht of niet in beeld is, met de
        huidige plek en richting. Aanklikken = voorbeeld op de plattegrond en in het camerabeeld; Annuleren zet terug."""
        if self.stage is None or self.sel is None or self.sel >= len(self.cameras) or self._lens_win is not None:
            return
        self.apply_props()
        self.render_now()
        if not self._analysis_usable():
            return
        self._hist_check(force=True)          # wat er al gewijzigd was, is een eigen stap
        LensCompare(self)

    def show_fm_import(self):
        """Venster 'Uit Follow-Me…': de waarden van 'Calculated Camera Position' in Follow-Me overtypen."""
        if self.stage is None or self.sel is None or self.sel >= len(self.cameras):
            return
        self.apply_props()
        cam = self.cameras[self.sel]
        win = tk.Toplevel(self.root)
        self.clicks.watch(win)                     # klikken meten (v0.030)
        win.title("Uit Follow-Me – %s" % APP_NAME)
        self._themed(win, background="bg")
        win.resizable(False, False)
        win.transient(self.root)
        set_window_icon(win)
        self._fm_win = win
        outer, inner = self._card(win)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        ttk.Label(inner, text="Uit Follow-Me – %s" % cam.name, style="Head.TLabel").grid(row=0, column=0, columnspan=6,
                                                                                         sticky="w")
        top = ttk.Frame(inner, style="Inner.TFrame")
        top.grid(row=1, column=0, columnspan=6, sticky="ew", pady=(4, 8))
        ttk.Button(top, text="Showbestand kiezen…", style="Soft.TButton", command=lambda: pick()).pack(side="left")
        ttk.Label(top, text="of typ de waarden over uit Camera > Calculated Camera Position (en Mirror / Flip bij Controls).",
                  style="Muted.TLabel", wraplength=self.S(270), justify="left").pack(side="left", padx=(10, 0))
        win._show = None                          # gelezen showbestand (fmd_read)
        win._note = win._info = ""
        fmc = fm_camera(cam)                      # in de assen van Follow-Me
        rx, ry, rz = pose_to_fm(fmc)
        hf = fm_fov(cam.lens_obj())[0]
        fields = [("X Position", fmc.x, "m", 2, 0), ("Y Position", fmc.y, "m", 3, 0), ("Z Position", fmc.z, "m", 4, 0),
                  ("X Rotation", rx, "°", 2, 2), ("Y Rotation", ry, "°", 3, 2), ("Z Rotation", rz, "°", 4, 2),
                  ("hFov", hf, "°", 2, 4)]
        vars_ = {}
        for lab, val, unit, r, c in fields:
            v = tk.StringVar(master=win, value=fmt(val, 2))
            vars_[lab] = v
            ttk.Label(inner, text=lab + ":", style="Muted.TLabel").grid(row=r, column=c, sticky="e", padx=(8, 4), pady=2)
            ttk.Entry(inner, textvariable=v, width=8).grid(row=r, column=c + 1, sticky="w", pady=2)
            v.trace_add("write", lambda *_a: update())        # ook bij plakken met de muis
        var_m = tk.BooleanVar(master=win, value=cam.flip)
        var_f = tk.BooleanVar(master=win, value=cam.flip)
        for v in (var_m, var_f):
            v.trace_add("write", lambda *_a: update())       # ook als de vinkjes anders dan met de muis veranderen
        ttk.Checkbutton(inner, text="Mirror image", variable=var_m, style="Card.TCheckbutton",
                        command=lambda: turned()).grid(row=3, column=4, columnspan=2, sticky="w", padx=(8, 0))
        ttk.Checkbutton(inner, text="Flip image", variable=var_f, style="Card.TCheckbutton",
                        command=lambda: turned()).grid(row=4, column=4, columnspan=2, sticky="w", padx=(8, 0))
        ofr, read_origin = self._origin_fields(win, inner, lambda: update())
        ofr.grid(row=8, column=0, columnspan=6, sticky="ew", pady=(12, 0))
        var_out = tk.StringVar(master=win, value="")
        var_warn = tk.StringVar(master=win, value="")
        win._vars = (vars_, var_m, var_f, var_out, var_warn)
        ttk.Label(inner, textvariable=var_out, style="Value.TLabel", wraplength=self.S(460)).grid(
            row=5, column=0, columnspan=6, sticky="w", pady=(10, 0))
        ttk.Label(inner, textvariable=var_warn, style="Warn.TLabel", wraplength=self.S(460)).grid(
            row=6, column=0, columnspan=6, sticky="w", pady=(2, 0))
        btn = None

        def read():
            try:
                vals = [parse_num(vars_[k].get()) for k in ("X Position", "Y Position", "Z Position", "X Rotation",
                                                            "Y Rotation", "Z Rotation", "hFov")]
            except ValueError:
                return None
            org = read_origin()
            if org is None:
                return None
            res = fm_pose_to_world(fm_import(*vals, mirror=var_m.get(), flip=var_f.get()), org)
            if win._show is not None:
                notes = [res["warn"], win._note, origin_warning(win._show["points"], self.stage.bbox, org)]
                res["warn"] = "  ".join(t for t in notes if t)
            res["origin"] = org
            return res

        def fill(res):
            """Uitkomst uit een showbestand (assen van Follow-Me) in de velden."""
            c = Camera("t", res["lens"], res["x"], res["y"], res["z"], res["pan"], res["tilt"], res["roll"], flip=res["flip"])
            for lab, val in zip(("X Position", "Y Position", "Z Position", "X Rotation", "Y Rotation", "Z Rotation", "hFov"),
                                (c.x, c.y, c.z) + tuple(pose_to_fm(c)) + (fm_fov(c.lens_obj())[0],)):
                vars_[lab].set(fmt(val, 2))
            var_m.set(res["flip"])
            var_f.set(res["flip"])
            win._note = res["warn"]
            win._info = "\nShowbestand: gekalibreerd %s, klopt binnen %s px (%d punten)." % (
                res["date"], fmt(max(0.1, res["error"]), 1), res["used"])

        def pick():
            path = self._ask_showfiles(win, many=False)
            if not path:
                return
            try:
                show = fmd_read(path[0])
                res = fmd_camera(show)
            except ShowfileError as exc:
                win._show = None
                messagebox.showerror(APP_NAME, "%s\n\n%s" % (os.path.basename(path[0]), exc), parent=win)
                update()
                return
            win._show = show
            fill(res)
            update()

        def turned():
            """Mirror/Flip omgezet: uit een showbestand de camera voor die stand opnieuw berekenen."""
            if win._show is not None and var_m.get() == var_f.get():
                try:
                    fill(fmd_camera(win._show, var_m.get()))
                except ShowfileError:
                    pass
            update()

        def update():
            if btn is None:
                return
            res = read()
            if res is None:
                var_out.set("Vul overal een getal in.")
                var_warn.set("")
                btn.state(["disabled"])
                return
            var_out.set("Wordt: lens %s  •  X %s  Y %s  Z %s m  •  pan %s  tilt %s  roll %s  •  ondersteboven %s" % (
                res["lens"], fmt(res["x"], 2), fmt(res["y"], 2), fmt(res["z"], 2), fmt(res["pan"], 1, "°"),
                fmt(res["tilt"], 1, "°"), fmt(res["roll"], 1, "°"), "ja" if res["flip"] else "nee") +
                (win._info if win._show is not None else ""))
            var_warn.set(res["warn"])
            btn.state(["!disabled"])

        def apply():
            res = read()                          # altijd de waarden die nu in de velden staan
            if res is None:
                return
            win.destroy()
            FM_ORIGIN[0] = res["origin"]
            for k in ("x", "y", "z", "pan", "tilt", "roll", "lens", "flip"):
                setattr(cam, k, res[k])
            self.load_props()
            self.refresh_tree()
            self.invalidate("analysis")
            self.status("'%s' overgenomen uit Follow-Me: lens %s, pan %s, tilt %s, roll %s." % (
                cam.name, res["lens"], fmt(res["pan"], 1, "°"), fmt(res["tilt"], 1, "°"), fmt(res["roll"], 1, "°")))

        bf = ttk.Frame(inner, style="Inner.TFrame")
        bf.grid(row=9, column=0, columnspan=6, sticky="ew", pady=(12, 0))
        btn = ttk.Button(bf, text="Toepassen", style="Accent.TButton", command=apply)
        btn.pack(side="right")
        ttk.Button(bf, text="Annuleren", style="Soft.TButton", command=win.destroy).pack(side="right", padx=(0, 8))
        win._apply = apply
        win._pick = pick
        win._turned = turned
        update()

    # ------------------------------------------------------------- showbestand van Follow-Me (v0.034)
    def _origin_fields(self, win, parent, changed):
        """Regel 'Nulpunt van Follow-Me in de tekening' (X, Y, Z, draaiing) -> (frame, functie die (x, y, z, rot) of None
        geeft)."""
        fr = ttk.Frame(parent, style="Inner.TFrame")
        ttk.Label(fr, text="Nulpunt van Follow-Me in de tekening (bijna altijd 0)", style="Muted.TLabel").grid(
            row=0, column=0, columnspan=8, sticky="w")
        vars_ = []
        for k, (lab, val) in enumerate(zip(("X (m)", "Y (m)", "Z (m)", "Draaiing (°)"), FM_ORIGIN[0])):
            v = tk.StringVar(master=win, value=fmt(val, 2 if k < 3 else 1))
            v.trace_add("write", lambda *_a: changed())
            vars_.append(v)
            ttk.Label(fr, text=lab, style="Muted.TLabel").grid(row=1, column=2 * k, sticky="e", padx=(0 if k == 0 else 10, 4),
                                                             pady=(2, 0))
            ttk.Entry(fr, textvariable=v, width=6).grid(row=1, column=2 * k + 1, sticky="w", pady=(2, 0))
        win._origin_vars = vars_

        def read():
            try:
                return tuple(parse_num(v.get()) for v in vars_)
            except ValueError:
                return None
        return fr, read

    def _ask_showfiles(self, parent, many=True):
        """Showbestand(en) kiezen -> lijst paden (leeg = geannuleerd)."""
        opt = dict(parent=parent, title="Showbestand van Follow-Me kiezen",
                   initialdir=self.settings.get("last_show_dir") or self.settings.get("last_dir", ""),
                   filetypes=[("Follow-Me DELTA-show", "*.fmdShow"), ("Alle bestanden", "*.*")])
        got = filedialog.askopenfilenames(**opt) if many else filedialog.askopenfilename(**opt)
        paths = [p for p in (got if many else (got,)) if p]
        if paths:
            self.settings["last_show_dir"] = os.path.dirname(paths[0])
            save_settings(self.settings)
        return paths

    def add_from_showfiles(self):
        """Camera's > Uit showbestand…: per bestand één camera (bij multicam heeft elke camera een eigen bestand)."""
        if self.stage is None:
            return
        paths = self._ask_showfiles(self.root)
        if len(paths) > SHOWFILES_MAX:
            messagebox.showinfo(APP_NAME, "Kies hooguit %d showbestanden tegelijk." % SHOWFILES_MAX, parent=self.root)
            return
        if not paths:
            return
        self.status("Showbestanden lezen…")

        def work(_report):
            out = []
            for p in paths:
                try:
                    show = fmd_read(p)
                    out.append((os.path.basename(p), show, fmd_camera(show), ""))
                except ShowfileError as exc:
                    out.append((os.path.basename(p), None, None, str(exc)))
                except Exception:               # nooit inhoud van het bestand in een melding of crash.log
                    out.append((os.path.basename(p), None, None, "Het showbestand kan niet worden verwerkt."))
            return out
        run_in_background(self.root, work, lambda rows, _err: self._show_showfiles(rows or []), log_errors=False)

    def _show_showfiles(self, rows):
        """Eerst laten zien wat er uit de showbestanden komt, dan pas toevoegen."""
        self.status("")
        if self.stage is None or not rows:
            return
        S = self.S
        win = tk.Toplevel(self.root)
        self.clicks.watch(win)
        win.title("Uit showbestand – %s" % APP_NAME)
        self._themed(win, background="bg")
        win.resizable(False, False)
        win.transient(self.root)
        set_window_icon(win)
        self._show_win = win
        outer, inner = self._card(win)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        ttk.Label(inner, text="Camera's uit showbestand", style="Head.TLabel").pack(anchor="w")
        items = []
        for name, show, res, err in rows:
            fr = ttk.Frame(inner, style="Inner.TFrame")
            fr.pack(fill="x", pady=(S(8), 0))
            ttk.Label(fr, text=pdf_fit(name, 9, 330), style="Value.TLabel").pack(anchor="w")
            if res is None:
                ttk.Label(fr, text=err, style="Warn.TLabel", wraplength=S(480), justify="left").pack(anchor="w")
                continue
            it = {"show": show, "res": res, "flip": tk.BooleanVar(master=win, value=res["flip"]),
                  "line": ttk.Label(fr, style="Card.TLabel", wraplength=S(480), justify="left"),
                  "warn": ttk.Label(fr, style="Warn.TLabel", wraplength=S(480), justify="left")}
            it["line"].pack(anchor="w")
            ttk.Checkbutton(fr, text="Ondersteboven", variable=it["flip"], style="Card.TCheckbutton",
                            command=lambda q=it: turned(q)).pack(anchor="w")
            it["warn"].pack(anchor="w")
            items.append(it)
        btn = None

        def turned(it):
            try:
                it["res"] = fmd_camera(it["show"], it["flip"].get())
            except ShowfileError as exc:
                it["flip"].set(it["res"]["flip"])
                messagebox.showinfo(APP_NAME, str(exc), parent=win)
            update()

        def update():
            org = read_origin()
            for it in items:
                if org is not None:
                    w = fm_pose_to_world(it["res"], org)
                    it["line"].configure(text="lens %s  •  X %s  Y %s  Z %s m  •  pan %s  tilt %s  roll %s  •  gekalibreerd %s, "
                                              "klopt binnen %s px" % (
                                                  w["lens"], fmt(w["x"], 2), fmt(w["y"], 2), fmt(w["z"], 2),
                                                  fmt(w["pan"], 1, "°"), fmt(w["tilt"], 1, "°"), fmt(w["roll"], 1, "°"),
                                                  w["date"], fmt(max(0.1, w["error"]), 1)))
                txt = "Vul bij het nulpunt overal een getal in." if org is None else "  ".join(t for t in (
                    it["res"]["warn"], origin_warning(it["show"]["points"], self.stage.bbox, org)) if t)
                it["warn"].configure(text=txt)
                if txt:
                    it["warn"].pack(anchor="w")
                else:
                    it["warn"].pack_forget()
            if btn is not None:
                btn.state(["!disabled"] if items and org is not None else ["disabled"])

        def apply():
            org = read_origin()
            if org is None or not items:
                return
            win.destroy()
            FM_ORIGIN[0] = org
            self._add_show_cameras([fm_pose_to_world(it["res"], org) for it in items])
        ofr, read_origin = self._origin_fields(win, inner, lambda: update())
        if items:
            ofr.pack(fill="x", pady=(S(12), 0))
        bf = ttk.Frame(inner, style="Inner.TFrame")
        bf.pack(fill="x", pady=(S(12), 0))
        if items:
            btn = ttk.Button(bf, text="%d camera%s toevoegen" % (len(items), "" if len(items) == 1 else "'s"),
                             style="Accent.TButton", command=apply)
            btn.pack(side="right")
        ttk.Button(bf, text="Annuleren" if items else "Sluiten", style="Soft.TButton", command=win.destroy).pack(
            side="right", padx=(0, 8))
        win._items, win._apply, win._turned = items, apply, turned
        update()

    def _add_show_cameras(self, poses):
        """Camera's toevoegen met de eerstvolgende vrije naam. De ongebruikte startcamera van een nieuw project maakt plaats."""
        if len(self.cameras) == 1 and self._first_cam is not None and self.cameras[0].to_dict() == self._first_cam:
            self.cameras = []
        for res in poses:
            names = {c.name for c in self.cameras}
            k = 1
            while "Camera %d" % k in names:
                k += 1
            cam = Camera("Camera %d" % k, res["lens"], res["x"], res["y"], res["z"], res["pan"], res["tilt"], res["roll"],
                         color=CAMERA_COLORS[len(self.cameras) % len(CAMERA_COLORS)], flip=res["flip"])
            self.cameras.append(cam)
        self.refresh_tree()
        self.select(len(self.cameras) - 1)
        self.invalidate("analysis", "cameras")
        self._hist_soon(force=True)
        self.status("%d camera%s toegevoegd uit showbestand." % (len(poses), "" if len(poses) == 1 else "'s"))

    def show_props_help(self):
        tab = self._left_tab()
        if tab == "obst":
            txt = ("Blokken blokkeren het zicht maar tellen niet als podiumvloer.\n\n+ Blok = rechthoek trekken op de "
                   "tekening. Sleep een blok om het te verplaatsen. Grepen op hoeken en zijden = maat, rondje = draaien "
                   "(Shift = per 1°).\n\nObstakels uit de DXF kies je in Wereld (of met Aanwijzen).")
        elif tab == "world":
            txt = ("Wereld = alles uit de DXF.\n\nIndeling: klik op een Rol om te wisselen. Heatmap = de bovenkant is "
                   "speelvlak (en blokkeert zicht), Obstakel = blokkeert zicht, — = alleen lijnen. Wijzigingen worden "
                   "verzameld: Toepassen rekent ze door, Ongedaan gooit ze weg.\n\nAanwijzen (A): klik in de "
                   "plattegrond op een object. Een klik kiest het buitenste blok (anders de laag); via rechtsklik kies je "
                   "het binnenste blok of de hele laag. Shift+klik = erbij. Een rol geldt voor alle exemplaren van een "
                   "blok. Esc = stoppen.\n\nVerbergen haalt een laag of blok helemaal weg (niet getekend, blokkeert "
                   "niets); terughalen met Tonen. Maak gebied maakt van de buitenrand een heatmap-gebied.\n\n"
                   "Hoogste vloer: alles hoger dan dit telt niet als speelvlak. Geldt alleen voor Heatmap-lagen, bv. 21 voor "
                   "tribunes tot 20 m.\n\nNamen te lang? Sleep de rand van dit paneel (of de kolomrand) naar rechts; dubbelklik = "
                   "standaard.\n\n"
                   "De eerste keer openen maakt een snelle kopie naast de DXF (.fmcache); daarna opent hij veel sneller.")
        elif tab == "person":
            txt = ("Personen zijn meetpoppen: ze laten zien hoe groot iemand in beeld is (in Follow-Me-pixels, van voeten tot "
                   "kruin) en of hij achter een obstakel staat. Ze tellen niet mee voor de heatmap en blokkeren geen zicht."
                   "\n\n+ Persoon = klik op de tekening. Een persoon staat vanzelf op de vloer eronder, of bovenop een blok "
                   "als je hem daarop zet. Sleep om te verplaatsen; rondje = kijkrichting (Shift = per 1°).\n\n"
                   "Aanzicht 'Operator' toont het beeld zoals de volgspotter het ziet; 1:1 = pixel-op-pixel.")
        elif tab == "zone":
            txt = ("Bovenste vloer = podium of tribune; onderste vloer = bv. een looproute onder een tribune (minstens "
                   "2 m vrij).\n\n'Vloer reserve' geldt waar de DXF geen vloer heeft.\n\n+ Gebied = rechthoek trekken. "
                   "Grepen op hoeken en zijden = maat, rondje = draaien (Shift = per 1°).\n\nUit tekening…: klik een blok "
                   "aan en het gebied krijgt die vorm. Meer blokken samen: Shift + klik, daarna Enter. Kan ook via Wereld → "
                   "Maak gebied.")
        else:
            txt = ("Sleep een camera op de tekening om hem te verplaatsen.\n\nGetallen aanpassen met de pijltjes of het "
                   "scrollwiel (Shift = grote stap).\n\nVergelijken…: alle lenzen naast elkaar, met de camera precies zoals hij "
                   "nu hangt en kijkt.\n\nOndersteboven: zet aan als de camera ondersteboven hangt (in "
                   "Follow-Me staan dan Mirror image en Flip image allebei aan).\n\nUit Follow-Me…: neem positie, rotatie en "
                   "lens over uit een showbestand (.fmdShow) of uit 'Calculated Camera Position'. Uit showbestand… (links) voegt per "
                   "bestand een camera toe.\n\nTracking area (knop naast de heatmapkeuze): "
                   "kies de gebieden waar deze camera voor bedoeld is, bv. alleen het podium. Alleen die tellen mee voor "
                   "dekking, px/m en multicam; de rest staat vaag op zijn heatmap.")
        messagebox.showinfo(APP_NAME, txt, parent=self.root)

    def on_heat_change(self):
        """Andere heatmap gekozen: legenda, kleuren en de rand van de tracking area."""
        self._build_legend()
        self.invalidate("heat", "view")
        self._update_ta_button()
        self.areas.draw()
        self._draw_cameras()

    # ------------------------------------------------------------- tracking area (v0.029)
    def tracking_color(self, name):
        """Camerakleur als gebied 'name' bij de tracking area van de geselecteerde camera hoort en de heatmap die camera
        toont, anders None. Zonder eigen keuze horen alle gebieden erbij (v0.036)."""
        c = self.cameras[self.sel] if self.sel is not None and self.sel < len(self.cameras) else None
        if c is None or self.heat_mode() not in HEAT_SINGLE or (c.areas and name not in c.areas):
            return None
        return c.color

    def area_names(self):
        """Namen van alle gebieden (Speelvlak uit de DXF + getekende), uniek, in volgorde van de dekkingslijst."""
        out = []
        grid = self.analysis.grid if self.analysis is not None else None
        names = [n for n, _i in grid.areas] if grid is not None else []
        for zn in self.zones:
            names.append(zn.name)
        for n in names:
            if n not in out:
                out.append(n)
        return out

    def _ta_in_view(self):
        """Toont de heatmap nu iets buiten een tracking area (dan legenda-item 'Buiten tracking area')?"""
        an = self.analysis
        if an is None or not self._analysis_usable():
            return False
        mode = self.heat_mode()
        if mode in HEAT_SINGLE:
            return self.sel is not None and self.sel < len(an.counts) and an.counts[self.sel] is not None
        if mode in HEAT_MULTICAM:
            return bool(an.group) and not all(an.counted)
        return False

    def _miss_in_view(self):
        """Is er nu een stuk rood gearceerd omdat de gekozen camera het mist (v0.036)?"""
        return (self.sel is not None and self.heat_mode() in HEAT_SINGLE and self._analysis_usable()
                and self.analysis.missed(self.sel) is not None)

    def ta_text(self, cam):
        return tx("ta_all") if not cam.areas else ", ".join(cam.areas)

    def _update_ta_button(self):
        """Knop 'Tracking area: … ▾' naast de heatmapkeuze: alleen met een geselecteerde camera en heatmap
        'Geselecteerde camera'; bij weinig ruimte kort ('Tracking area ▾')."""
        if not hasattr(self, "btn_ta"):
            return
        c = self.cameras[self.sel] if self.sel is not None and self.sel < len(self.cameras) else None
        show = (c is not None and self.stage is not None and self.heat_mode() in HEAT_SINGLE
                and self.view_mode() != "operator")
        if c is not None:
            full = "%s: %s ▾" % (tx("ta"), pdf_fit(self.ta_text(c), 9, 150))
            self.btn_ta.configure(text="%s ▾" % tx("ta") if self._ta_short else full)
            self.btn_ta._full = full
            if hasattr(self, "lbl_cam_ta"):
                self.lbl_cam_ta.configure(text=self.ta_text(c))
        lsig = (self.heat_mode(), self._ta_in_view(), self._miss_in_view(), THEME_KEY[0])
        if getattr(self, "_legend_sig", None) != lsig and hasattr(self, "legend"):
            self._legend_sig = lsig
            self._build_legend()                           # 'Buiten tracking area' erbij of eraf
        if show and not self.btn_ta.winfo_manager():
            ref = self.cmb_heat if self.cmb_heat.winfo_manager() else self.btn_fit
            self.btn_ta.pack(side="right", padx=(0, 8), after=ref)
            self.root.after_idle(self._fit_bars)
        elif not show and self.btn_ta.winfo_manager():
            self.btn_ta.pack_forget()
        win = self._ta_win
        if win is not None and win.winfo_exists():
            if c is None:
                win.destroy()
            elif getattr(win, "_sig", None) != (id(c), tuple(self.area_names())):
                self.root.after_idle(win._build)           # andere camera of andere gebieden: opnieuw opbouwen
            else:
                win._var_all.set(c.areas is None)             # zelfde camera: alleen de vinkjes bijwerken
                for n, v in win._vars.items():
                    v.set(c.areas is None or n in c.areas)

    def set_tracking_area(self, cam, areas, quiet=False):
        """Tracking area van een camera zetten (None of alle gebieden = alles)."""
        names = self.area_names()
        areas = [a for a in (areas or []) if a in names]
        cam.areas = None if not areas or set(areas) >= set(names) else areas
        self._ta_known = {id(z): z.name for z in self.zones}
        self.invalidate("analysis", "zones")
        self._update_ta_button()

    def show_tracking_area(self):
        """Venster 'Tracking area van Camera n': Alle gebieden of per gebied een vinkje; werkt direct."""
        if self.sel is None or self.sel >= len(self.cameras) or self.stage is None:
            return
        if self._ta_win is not None and self._ta_win.winfo_exists():
            self._ta_win.lift()
            return
        win = tk.Toplevel(self.root)
        self.clicks.watch(win)                     # klikken meten (v0.030)
        self._ta_win = win
        win.title("%s – %s" % (tx("ta"), APP_NAME))
        self._themed(win, background="bg")
        win.resizable(False, False)
        win.transient(self.root)
        set_window_icon(win)
        outer, inner = self._card(win)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        body = ttk.Frame(inner, style="Inner.TFrame")
        body.pack(fill="both", expand=True)
        win._vars = {}

        def build():
            for w in body.winfo_children():
                w.destroy()
            if self.sel is None or self.sel >= len(self.cameras):
                win.destroy()
                return
            cam = self.cameras[self.sel]
            names = self.area_names()
            win._cam = cam
            win._sig = (id(cam), tuple(names))
            win._lbl_head = ttk.Label(body, text="%s van %s" % (tx("ta"), cam.name), style="Head.TLabel")
            win._lbl_head.pack(anchor="w")
            ttk.Label(body, text="Alleen deze gebieden tellen mee voor dekking, px/m en multicam.",
                      style="Muted.TLabel", wraplength=self.S(340)).pack(anchor="w", pady=(2, 8))
            v_all = tk.BooleanVar(master=win, value=cam.areas is None)
            win._var_all = v_all
            win._chk_all = ttk.Checkbutton(body, text="Alle gebieden", variable=v_all, style="Card.TCheckbutton",
                                           command=lambda: (self.set_tracking_area(cam, None) if v_all.get() else
                                                            v_all.set(True)))
            win._chk_all.pack(anchor="w", pady=(0, 4))
            win._vars = {}
            win._chks = {}
            for n in names:
                v = tk.BooleanVar(master=win, value=cam.areas is None or n in cam.areas)
                win._vars[n] = v

                def toggle(n=n, v=v):
                    cur = list(names) if cam.areas is None else list(cam.areas)
                    if v.get() and n not in cur:
                        cur.append(n)
                    elif not v.get() and n in cur:
                        cur.remove(n)
                    if not cur:
                        v.set(True)
                        self.status("Een camera heeft minstens één gebied in zijn tracking area.")
                        return
                    self.set_tracking_area(cam, [x for x in names if x in cur])
                c = ttk.Checkbutton(body, text=n, variable=v, style="Card.TCheckbutton", command=toggle)
                c.pack(anchor="w", padx=(18, 0))
                win._chks[n] = c
            ttk.Label(body, text="Gebied ontbreekt? Teken het bij Gebieden.", style="Muted.TLabel").pack(
                anchor="w", pady=(8, 0))
        win._build = build
        build()
        bf = ttk.Frame(inner, style="Inner.TFrame")
        bf.pack(fill="x", pady=(12, 0))
        ttk.Button(bf, text="Klaar", style="Accent.TButton", command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Return>", lambda e: win.destroy())
        win.update_idletasks()                             # onder de knop, binnen het scherm
        b = self.btn_ta if self.btn_ta.winfo_ismapped() else self.canvas
        x = min(b.winfo_rootx(), self.root.winfo_rootx() + self.root.winfo_width() - win.winfo_reqwidth() - 16)
        win.geometry("+%d+%d" % (max(0, x), b.winfo_rooty() + b.winfo_height() + 6))

    def _sync_tracking_areas(self):
        """Gebieden hernoemd, gewist of nieuw: tracking areas van de camera's bijwerken + melding (v0.029)."""
        known = self._ta_known
        now = {id(z): z.name for z in self.zones}
        self._ta_known = now
        if known is None:
            return
        msgs = []
        for zid, old in known.items():
            new = now.get(zid)
            for c in self.cameras:
                if not c.areas or old not in c.areas:
                    continue
                if new is None:
                    if old in {z.name for z in self.zones}:
                        continue                      # er is nog een gebied met dezelfde naam
                    c.areas = [a for a in c.areas if a != old]
                    if not c.areas:
                        c.areas = None
                        msgs.append("%s had alleen '%s' als tracking area; nu weer alle gebieden." % (c.name, old))
                elif new != old:
                    c.areas = [new if a == old else a for a in c.areas]
        added = [n for zid, n in now.items() if zid not in known]
        for n in added:
            for c in self.cameras:
                if c.areas and n not in c.areas:
                    msgs.append("Nieuw gebied '%s' hoort niet bij de tracking area van %s (eigen keuze)." % (n, c.name))
        if msgs:
            self.status("  ".join(msgs))
            self._update_ta_button()

    def _build_legend(self):
        """Legenda onder de plattegrond; loopt door naar een tweede regel als hij niet past."""
        cv = self.legend
        cv.delete("all")
        width = max(cv.winfo_width(), 200)
        font = (FONT_FAMILY, 9)
        x, y, line_h = 0, 2, 18
        items = list(legend_items(self.heat_mode(), compact=True))
        if self._ta_in_view():
            good = ANGLE_GOOD if self.heat_mode() == "angle" else QUALITY_CLASSES[0][2]
            items.append((_mix(good, THEME["plan_bg"], 1.0 - TRACK_FADE), tx("ta_out")))
        if self._miss_in_view():
            items.append((GAP_COLOR, tx("lg_miss")))
        for col, text in items:
            t = cv.create_text(0, 0, text=text, anchor="nw", font=font, fill=COL_MUTED)
            x0, _y0, x1, _y1 = cv.bbox(t)
            need = (x1 - x0) + (18 if col is not None else 0)
            if x > 0 and x + need > width:
                x, y = 0, y + line_h
            if col is not None:
                if text == tx("lg_miss"):
                    cv.create_rectangle(x + 1, y + 1, x + 13, y + 13, fill=COLOR_NOT_VISIBLE, outline="")
                    draw_hatch(cv, x + 1, y + 1, x + 13, y + 13, "mist")
                else:
                    cv.create_rectangle(x + 1, y + 1, x + 13, y + 13, fill=col, outline="")
                x += 18
            cv.coords(t, x, y - 1)
            x += (x1 - x0) + 12
        h = y + line_h
        if int(cv.cget("height")) != h:
            cv.configure(height=h)

    def _set_enabled(self, on):
        state = ["!disabled"] if on else ["disabled"]
        for b in (self.btn_pdf, self.btn_save, self.btn_add, self.btn_dup, self.btn_del, self.btn_place, self.btn_fm, self.btn_show,
                  self.btn_aim, self.blocks.btn_add, self.blocks.btn_dup, self.blocks.btn_del, self.blocks.btn_place,
                  self.btn_calc, self.btn_pick, self.areas.btn_add, self.areas.btn_dup, self.areas.btn_del, self.areas.btn_place,
                  self.persons.btn_add, self.persons.btn_dup, self.persons.btn_del, self.persons.btn_place):
            b.state(state)

    def status(self, text):
        self._status_full = text
        self.lbl_status.configure(text=text)
        if not getattr(self, "_fit_pending", False):
            self._fit_pending = True

            def fit():
                self._fit_pending = False
                self._fit_bars()
            if self._loading:                    # v0.030.2: laadbalk-meldingen: hooguit één keer per seconde passen
                self.root.after(1000, fit)
            else:
                self.root.after_idle(fit)

    def _tk_exception(self, exc_type, exc, tb):
        write_crash(exc_type, exc, tb, "tk-callback")
        messagebox.showerror(APP_NAME, "Er ging iets mis. Details staan in:\n%s\n\n%s" % (CRASH_LOG, exc))

    # ------------------------------------------------------------- DXF laden
    def open_dxf(self):
        if self._loading or not self._confirm_discard():
            return
        path = filedialog.askopenfilename(title="Stage-DXF openen",
                                          initialdir=self.settings.get("last_dir", ""),
                                          filetypes=[("DXF-bestanden", "*.dxf"), ("Alle bestanden", "*.*")])
        if not path:
            return
        self.settings["last_dir"] = os.path.dirname(path)
        save_settings(self.settings)
        self._hist_reset_next = True
        self.cameras = []
        self.sel = None
        self.obstacles = []
        self.osel = None
        self.obst_layers = []
        self.obst_blocks = []
        self.floor_layers = []
        self.floor_blocks = []
        self.zones = []
        self.zsel = None
        self.persons.items = []
        self.persons.sel = None
        self.floor_max = None
        self.hidden = []
        self.world_pending = None
        self.analysis = None
        self.refresh_tree()
        self.blocks.refresh()
        self.areas.refresh()
        self.persons.refresh()
        self.var_project.set(os.path.splitext(os.path.basename(path))[0])
        FM_ORIGIN[0] = valid_origin(None)
        self.set_own_quality(None)                       # nieuw project begint altijd op de ijking (v0.033)
        self.set_project_info(None)                      # nieuw project: revisie 1, rest leeg, alle onderdelen aan
        self.project_path = ""
        self.load_dxf(path, None, None)

    def load_dxf(self, path, unit, cams_after):
        self._loading = True
        self._pending_cams = cams_after
        self._set_enabled(False)
        self.btn_dxf.state(["disabled"])
        self.btn_openp.state(["disabled"])
        self.progress.pack(side="left", padx=(0, 12), before=self.lbl_status)   # vaste plek: links in de statusbalk
        self.progress["value"] = 0
        self.status("DXF laden: %s" % os.path.basename(path))

        def progress(phase, frac):
            self.progress["value"] = frac * 100
            self.status("DXF laden – %s… %d%%" % (phase, int(frac * 100)))

        layout = self.layout()
        scene = self.scene
        try:
            reuse = (scene is not None and scene.path == path and (unit is None or scene.unit == unit)
                     and scene.stamp == _dxf_stamp(path))
        except OSError:
            reuse = False
        if reuse:
            self.status("Indeling toepassen…")
            self.clicks.busy("toepassen", force=True)

        def work(report):
            sc = scene if reuse else DxfScene.open(path, unit, report)
            return sc, sc.stage(layout, report)
        self._load_t0 = time.perf_counter()
        run_in_background(self.root, work, lambda result, err: self._load_done(path, result, err), progress)

    def layout(self):
        """De toegepaste DXF-indeling."""
        return Layout(self.floor_layers, self.floor_blocks, self.obst_layers, self.obst_blocks, self.hidden,
                      self.floor_max)

    def _load_done(self, path, result, err):
        self._loading = False
        self.clicks.done()
        self.progress.pack_forget()
        self.root.after_idle(self._fit_bars)
        self.btn_dxf.state(["!disabled"])
        self.btn_openp.state(["!disabled"])
        if err is not None:
            self.status("DXF laden mislukt.")
            messagebox.showerror(APP_NAME, "De DXF kon niet worden gelezen:\n\n%s\n\n"
                                           "Exporteer als ASCII-DXF (R2013 of R2018)." % (str(err) or err.__class__.__name__))
            if self.stage is not None:
                self._set_enabled(True)
            return
        scene, stage = result
        unit = scene.unit
        self.scene = scene
        self.world_pending = None
        self.last_load_s = time.perf_counter() - self._load_t0
        self.clicks.record("DXF %s" % ("toepassen" if self._keep_view else "openen"), self.last_load_s)
        if not scene.pick_ready:                    # zoekindex voor Aanwijzen alvast op de achtergrond
            run_in_background(self.root, lambda report: scene.prepare_pick(), lambda r, e: None)
        self.dxf_path = path
        self.unit = unit
        self.var_unit.set(unit)
        same_dxf = self._keep_view and self.stage is not None
        self._keep_view = False
        self.stage = stage
        self.analysis = None
        self._fp_cache = {}
        self._view_cache = {}
        self._view_key = None
        self.sightline.reset()
        self._set_enabled(True)
        self.world_refresh()
        w = stage.area_bbox[2] - stage.area_bbox[0]
        d = stage.area_bbox[3] - stage.area_bbox[1]
        self.status("DXF geladen: %s  •  speelvlak %s x %s m%s"
                    % (os.path.basename(path), fmt(w, 1), fmt(d, 1),
                       "  •  kies in Wereld wat de heatmap is" if stage.needs_choice else ""))
        self._grid = None
        area = len(stage.grid) * stage.grid.cell_area
        if stage.needs_choice:
            self.root.after(300, self._ask_heat_choice)
        elif (stage.floor_layers or stage.floor_blocks) and area > FLOOR_WARN_AREA:
            self.status(big_heatmap_note(area))
        if len(stage.grid) == 0 and not stage.needs_choice and not self.zones:
            messagebox.showwarning(APP_NAME, no_heatmap_text(stage))
        elif not stage.needs_choice and not self.zones and (stage.floor_layers or stage.floor_blocks):
            note = small_heatmap_text(stage)
            if note:
                messagebox.showwarning(APP_NAME, note)
        if self._pending_cams is not None:
            self.cameras = self._pending_cams
            self._pending_cams = None
        if not self.cameras:
            self.add_camera(initial=True)
        self.refresh_tree()
        self.blocks.refresh()
        self.select(self.sel if (same_dxf and self.sel is not None and self.sel < len(self.cameras))
                    else (0 if self.cameras else None))
        self.canvas.delete("all")
        self._plan_ready = False
        if same_dxf:
            self.invalidate("plan", "analysis")
        else:
            self.fit_view()
            self.invalidate("analysis")
        if self._hist_reset_next:            # v0.031: project/DXF geopend -> nieuwe geschiedenis, niets gewijzigd
            self._hist_reset_next = False
            self.history.reset(self.hist_state())
            self._hist_ui()
        elif not self._hist_restoring:
            self._hist_soon(force=True)      # Toepassen / eenheid: één stap

    def on_unit_change(self):
        u = self.var_unit.get()
        if not self.dxf_path or u == self.unit or self._loading:
            return
        self.load_dxf(self.dxf_path, u, list(self.cameras))

    # ------------------------------------------------------------- project
    def save_project(self):
        if self.stage is None:
            return
        self.apply_props()
        path = self.project_path
        if not path:
            name = (self.var_project.get().strip() or "Lens study") + PROJECT_EXT
            path = filedialog.asksaveasfilename(title="Project opslaan", defaultextension=PROJECT_EXT,
                                                initialdir=self.settings.get("last_dir", ""),
                                                initialfile=name,
                                                filetypes=[("Lens study project", "*" + PROJECT_EXT)])
            if not path:
                return
        self.blocks.apply()
        self.areas.apply()
        self.persons.apply()
        data = project_to_dict(self.var_project.get(), self.dxf_path, self.unit, self.target_h(),
                               self.var_res.get(), self.heat_mode(), self.cameras, self.obstacles,
                               self.obst_layers, self.obst_blocks, self.var_multicam.get(),
                               self.floor_layers, self.floor_blocks, self.zones, self.var_context.get(),
                               self.floor_max, self.var_zones_pdf.get(), self.persons.items,
                               self.project_info(), self.pdf_parts, self.hidden, self.own_quality,
                               FM_ORIGIN[0])
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
        except OSError as exc:
            messagebox.showerror(APP_NAME, "Opslaan mislukt:\n%s" % exc)
            return
        self.project_path = path
        self._hist_check(force=True)
        self.history.mark_saved()            # v0.031: ster uit de titel
        self._hist_ui()
        self.status("Project opgeslagen: %s" % path)

    def open_project(self):
        if self._loading or not self._confirm_discard():
            return
        path = filedialog.askopenfilename(title="Project openen", initialdir=self.settings.get("last_dir", ""),
                                          filetypes=[("Lens study project", "*" + PROJECT_EXT),
                                                     ("Alle bestanden", "*.*")])
        if not path:
            return
        self.open_project_path(path)

    def open_project_path(self, path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                proj = project_from_dict(json.load(fh))
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            messagebox.showerror(APP_NAME, "Project kon niet worden geopend:\n%s" % exc)
            return
        dxf = proj["dxf"]
        if not dxf or not os.path.isfile(dxf):
            messagebox.showinfo(APP_NAME, "De DXF van dit project is niet gevonden:\n%s\n\nWijs hem aan." % dxf)
            dxf = filedialog.askopenfilename(title="DXF van dit project", filetypes=[("DXF-bestanden", "*.dxf")])
            if not dxf:
                return
        self.project_path = path
        self._hist_reset_next = True
        self.settings["last_dir"] = os.path.dirname(path)
        save_settings(self.settings)
        self.var_project.set(proj["project"])
        self.set_project_info(proj["info"], proj["pdf_parts"])
        self.set_own_quality(proj["quality"])
        FM_ORIGIN[0] = proj["fm_origin"]
        self.var_target.set(fmt(proj["target_h"], 2))
        self.var_res.set(proj["resolution"])
        self.var_multicam.set(proj["multicam"])
        self.var_heat.set(HEAT_LABEL[proj["heatmap"]])
        self.cameras = []
        self.sel = None
        self.obstacles = proj["obstacles"]
        self.osel = 0 if self.obstacles else None
        self.obst_layers = proj["obst_layers"]
        self.obst_blocks = proj["obst_blocks"]
        self.floor_layers = proj["floor_layers"]
        self.floor_blocks = proj["floor_blocks"]
        self.zones = proj["zones"]
        self.floor_max = proj["floor_max"]
        self.hidden = list(proj["hidden"])
        self.world_pending = None
        self.zsel = 0 if self.zones else None
        self.persons.items = proj["persons"]
        self.persons.sel = 0 if self.persons.items else None
        self.persons.refresh()
        self.persons.load()
        self.var_context.set(proj["context"])
        self.var_zones_pdf.set(proj["zones_pdf"])
        self.areas.refresh()
        self.areas.load()
        self.analysis = None
        self._sync_multicam_ui()
        self.refresh_tree()
        self.blocks.refresh()
        self.blocks.load()
        self.load_dxf(dxf, proj["unit"], proj["cameras"])

    # ------------------------------------------------------------- camera's
    def target_h(self):
        try:
            v = parse_num(self.var_target.get())
        except ValueError:
            v = 1.5
        v = max(0.0, min(5.0, v))
        return v

    def resolution(self):
        return RESOLUTIONS.get(self.var_res.get(), (1920, 1080))

    def add_camera(self, initial=False):
        if self.stage is None:
            return
        st = self.stage
        cx = (st.area_bbox[0] + st.area_bbox[2]) / 2.0
        cy = (st.area_bbox[1] + st.area_bbox[3]) / 2.0
        n = len(self.cameras)
        names = {c.name for c in self.cameras}
        k = n + 1
        while "Camera %d" % k in names:
            k += 1
        if self.sel is not None and not initial and self.sel < n:
            base = self.cameras[self.sel]
            cam = Camera("Camera %d" % k, base.lens, base.x + 2.0, base.y, base.z, color=CAMERA_COLORS[n % len(CAMERA_COLORS)])
        else:
            cam = Camera("Camera %d" % k, "4 mm", cx, st.area_bbox[1] - 15.0, st.surface_z + 6.0,
                         color=CAMERA_COLORS[n % len(CAMERA_COLORS)])
        cam.aim_at(cx, cy, st.surface_z + self.target_h())
        if initial:
            self._first_cam = cam.to_dict()
        self.cameras.append(cam)
        if not initial:
            self.refresh_tree()
            self.select(len(self.cameras) - 1)
            self.invalidate("analysis")

    def dup_camera(self):
        if self.sel is None:
            return
        src = self.cameras[self.sel]
        cam = Camera.from_dict(src.to_dict())
        cam.name = src.name + " kopie"
        cam.x += 1.0
        cam.color = CAMERA_COLORS[len(self.cameras) % len(CAMERA_COLORS)]
        self.cameras.append(cam)
        self.refresh_tree()
        self.select(len(self.cameras) - 1)
        self.invalidate("analysis")

    def del_camera(self):
        if self.sel is None:
            return
        cam = self.cameras[self.sel]
        if not messagebox.askyesno(APP_NAME, "Camera '%s' verwijderen?" % cam.name):
            return
        del self.cameras[self.sel]
        self.refresh_tree()
        self.select(min(self.sel, len(self.cameras) - 1) if self.cameras else None)
        self.invalidate("analysis")

    def _fit_tree_cols(self):
        """Kolommen van de cameralijst precies passend op de breedte (v0.027.2): Lens, Goed en MC
        zo breed als kop/inhoud nodig hebben, Naam krijgt de rest. Nooit opzij scrollen."""
        t = self.tree
        w = t.winfo_width()
        if w < 40:
            return
        st = ttk.Style(t)
        fb = tkfont.Font(root=t, font=st.lookup("Treeview", "font") or "TkDefaultFont")
        fh = tkfont.Font(root=t, font=st.lookup("Treeview.Heading", "font") or st.lookup("Heading", "font")
                         or "TkDefaultFont")
        pad = int(round(16 * self.ui))

        def need(head, samples):
            return max([fh.measure(head)] + [fb.measure(x) for x in samples]) + pad
        shown = list(t.cget("displaycolumns"))
        cols = {"mc": need("MC", ["✓"]), "lens": need("Lens", ["12.5 mm", "100 mm"]),
                "cov": need(tx("col_cover"), ["mist 88 %", "88 % slecht", "100 % goed"])}
        rest = w - sum(v for k, v in cols.items() if k in shown) - 2
        widths = dict(cols, **{"#0": max(int(round(40 * self.ui)), rest)})
        for c, v in widths.items():
            if int(t.column(c, "width")) != v:
                t.column(c, width=v)

    def refresh_tree(self):
        self._update_ta_button()
        kids = self.tree.get_children()
        rebuild = len(kids) != len(self.cameras)
        if rebuild:
            self.tree.delete(*kids)
        an = self.analysis if self._analysis_usable() else None
        for i, c in enumerate(self.cameras):
            st = an.stats[i] if an is not None else None
            cov = cover_short(st["split"], st["hall"]) if st is not None else ""
            tags = ("mist",) if st is not None and miss_text(st["split"], st["hall"]) else ()
            vals = ("✓" if c.mc else "–", c.lens, cov)
            flag = angle_flag(an.stats[i]) if an is not None else None         # inkijkhoek plat/steil (v0.032)
            name = "  " + c.name + ("  " + ANGLE_MARK[flag] if flag else "") + \
                (TA_MARK if c.areas else "")                        # eigen tracking area: dekking gaat over een deel
            if rebuild:
                self.tree.insert("", "end", iid=str(i), text=name, values=vals, tags=tags)
            else:
                self.tree.item(str(i), text=name, values=vals, tags=tags)
        if self.sel is not None and str(self.sel) in self.tree.get_children():
            if self.tree.selection() != (str(self.sel),):
                self.tree.selection_set(str(self.sel))

    def angle_tip_text(self, i):
        """Uitleg bij het teken ▼/▲ achter de cameranaam; leeg als er niets mis is."""
        an = self.analysis
        if not self._analysis_usable() or not 0 <= i < len(an.stats) or angle_flag(an.stats[i]) is None:
            return ""
        st = an.stats[i]
        lines = list(angle_parts(st))
        if st.get("angle_aim") is not None:
            lines.insert(0, "%s %s" % (tx("an_name"), tx("an_val", fmt(st["angle_aim"], 1, "°"),
                                                          angle_class(st["angle_aim"])[0].lower())))
        return "\n".join(lines)

    def _tree_tip(self, ev):
        """Tooltip bij een cameranaam met ▼ of ▲ (v0.032) en bij de kolom Dekking (v0.035)."""
        hit, text = None, ""
        if ev is not None:
            col, iid = self.tree.identify_column(ev.x), self.tree.identify_row(ev.y)
            cid = "#0" if col == "#0" else (self.tree.column(col, "id") if col else "")
            if iid and cid in ("#0", "cov"):
                text = self.angle_tip_text(int(iid)) if cid == "#0" else self.cover_tip_text(int(iid))
                hit = (iid, cid) if text else None
        if hit == self._tree_tip_row:
            return
        self._tree_tip_row = hit
        self.tree._tip_text = text if hit is not None else ""
        self._widget_tip(self.tree, hit is not None, None if hit is None else self.tree.bbox(*hit))

    def cover_tip_text(self, i):
        """Hele verdeling bij de kolom Dekking (v0.035)."""
        an = self.analysis
        if not self._analysis_usable() or not 0 <= i < len(an.stats):
            return ""
        return split_text(an.stats[i]["split"]).replace(", ", "\n")

    def select(self, idx):
        self.sel = idx
        if idx is not None and str(idx) in self.tree.get_children():
            if self.tree.selection() != (str(idx),):
                self.tree.selection_set(str(idx))
            self.tree.see(str(idx))
        self.load_props()

    def on_tree_select(self, _ev=None):
        s = self.tree.selection()
        if not s:
            return
        idx = int(s[0])
        if idx >= len(self.cameras):
            return
        if idx != self.sel:
            self.apply_props()
            self.sel = idx
            self.load_props()
            self.invalidate("heat", "cameras", "values", "view")

    def load_props(self):
        self._loading_props = True
        if self.sel is None or self.sel >= len(self.cameras):
            self.var_name.set("")
            for v in self.vars_num.values():
                v.set("")
        else:
            c = self.cameras[self.sel]
            self.var_name.set(c.name)
            self.var_lens.set(c.lens)
            self.var_flip.set(c.flip)
            for key, nd in (("x", 2), ("y", 2), ("z", 2), ("pan", 1), ("tilt", 1), ("roll", 1)):
                self.vars_num[key].set(fmt(getattr(c, key), nd))
        self._loading_props = False
        self._update_ta_button()

    def apply_props(self, reload=True):
        if self._loading_props or self.sel is None or self.sel >= len(self.cameras):
            return
        c = self.cameras[self.sel]
        changed = False
        name = self.var_name.get().strip()
        if name and name != c.name:
            c.name = name
            changed = True
        if self.var_lens.get() in LENS_BY_NAME and self.var_lens.get() != c.lens:
            c.lens = self.var_lens.get()
            changed = True
        if bool(self.var_flip.get()) != c.flip:
            c.flip = bool(self.var_flip.get())
            changed = True
        for key in ("x", "y", "z", "pan", "tilt", "roll"):
            text = self.vars_num[key].get().strip()
            if text == fmt(getattr(c, key), NUDGE[key][1]):
                continue          # niet gewijzigd: afgeronde weergave mag de echte waarde niet overschrijven
            try:
                v = parse_num(text)
            except ValueError:
                continue
            if key == "tilt":
                v = max(-90.0, min(90.0, v))
            if key == "pan":
                v = v % 360.0
            if abs(v - getattr(c, key)) > 1e-9:
                setattr(c, key, v)
                changed = True
        if changed:
            self.refresh_tree()
            if reload:
                self.select(self.sel)
            self.invalidate("analysis")

    # ------------------------------------------------------------- invoer
    def _bind_nudge(self, widget, fn):
        """Pijltjes en scrollwiel op een getalveld; Shift = grote stap. Geen bind_all."""
        widget.bind("<Up>", lambda e: (fn(1, False), "break")[1])
        widget.bind("<Down>", lambda e: (fn(-1, False), "break")[1])
        widget.bind("<Shift-Up>", lambda e: (fn(1, True), "break")[1])
        widget.bind("<Shift-Down>", lambda e: (fn(-1, True), "break")[1])
        widget._nudge = True
        widget.bind("<MouseWheel>", lambda e: self._field_wheel(widget, fn, 1 if e.delta > 0 else -1, e.state))
        widget.bind("<Button-4>", lambda e: self._field_wheel(widget, fn, 1, e.state))
        widget.bind("<Button-5>", lambda e: self._field_wheel(widget, fn, -1, e.state))

    def _field_wheel(self, widget, fn, direction, state):
        """Scrollwiel boven een getalveld: alleen de waarde veranderen als het veld actief is (erin geklikt);
        anders gewoon de kolom scrollen. Zo verandert scrollen nooit per ongeluk een waarde."""
        if self.root.focus_get() is widget:
            fn(direction, bool(state & 1))
        else:
            self._scroll_from(widget, -direction)
        return "break"

    def _scroll_from(self, widget, step):
        """Scrollen doorgeven aan de kolom waar het widget in staat (links of het waardenpaneel)."""
        name = str(widget)
        if name.startswith(str(self.left_inner)):
            self._left_wheel(step)
        elif hasattr(self, "values") and name.startswith(str(self.values)):
            self.val_canvas.yview_scroll(step, "units")

    def _wire_left_scroll(self, widget=None):
        """Scrollwiel overal in de linkerkolom = kolom scrollen (keuzelijsten wisselen dan niet van keuze).
        Lijsten met een eigen scrollbalk (Treeview) scrollen zelf; getalvelden: zie _field_wheel."""
        widget = widget or self.left_inner
        for child in widget.winfo_children():
            if isinstance(child, (ttk.Treeview, ttk.Scrollbar)) or getattr(child, "_nudge", False):
                continue
            child.bind("<MouseWheel>", lambda e: (self._left_wheel(-1 if e.delta > 0 else 1), "break")[1])
            child.bind("<Button-4>", lambda e: (self._left_wheel(-1), "break")[1])
            child.bind("<Button-5>", lambda e: (self._left_wheel(1), "break")[1])
            self._wire_left_scroll(child)

    def _nudge_cam(self, key, direction, big):
        if self.sel is None or self.sel >= len(self.cameras):
            return
        step, nd = NUDGE[key]
        try:
            cur = parse_num(self.vars_num[key].get())
        except ValueError:
            cur = getattr(self.cameras[self.sel], key)
        self.vars_num[key].set(fmt(cur + direction * step * (10 if big else 1), nd))
        self.apply_props()

    def _target_changed(self, delay=60):
        if self.analysis is None or abs(self.target_h() - self.analysis.target_h) > 1e-9:
            self.invalidate("analysis", delay=delay)

    # ------------------------------------------------------------- kwaliteitsgrenzen (v0.033)
    def _build_quality(self, st, row):
        """Project > Kwaliteitsgrenzen: vast op de ijking; eigen grenzen per project achter een vinkje met een vraag."""
        S = self.S
        fr = ttk.Frame(st, style="Inner.TFrame")
        fr.grid(row=row, column=0, sticky="ew", pady=(S(12), 0))
        ttk.Label(fr, text="Kwaliteitsgrenzen", style="Value.TLabel").pack(anchor="w")
        self.lbl_quality = ttk.Label(fr, text="", style="Muted.TLabel", wraplength=S(LIST_W - 10), justify="left")
        self.lbl_quality.pack(anchor="w", pady=(S(2), 0))
        self.var_own = tk.BooleanVar(value=False)
        self.chk_own = ttk.Checkbutton(fr, text=tx("own_short"), variable=self.var_own, style="Card.TCheckbutton",
                                       command=self.on_own_quality)
        self.chk_own.pack(anchor="w", pady=(S(4), 0))
        self.fr_own = ttk.Frame(fr, style="Inner.TFrame")
        self.var_good, self.var_fair = tk.StringVar(value=""), tk.StringVar(value="")
        self.ent_good = ttk.Entry(self.fr_own, textvariable=self.var_good, width=8)
        self.ent_fair = ttk.Entry(self.fr_own, textvariable=self.var_fair, width=8)
        for k, (lab, ent) in enumerate((("Goed vanaf (px/m)", self.ent_good), ("Slecht onder (px/m)", self.ent_fair))):
            self.fr_own.columnconfigure(k, weight=1)
            ttk.Label(self.fr_own, text=lab, style="Muted.TLabel").grid(row=0, column=k, sticky="w", pady=(S(4), 0),
                                                                        padx=(S(8) if k else 0, 0))
            ent.grid(row=1, column=k, sticky="ew", padx=(S(8) if k else 0, 0))
            ent.bind("<Return>", lambda e: self._own_typed(True))
            ent.bind("<FocusOut>", lambda e: self._own_typed(True))
            ent.bind("<KeyRelease>", lambda e: self._own_typed(False) if e.keysym not in NAV_KEYS else None, add="+")
        self._show_quality()

    def _show_quality(self):
        """Tekst en velden gelijk zetten met self.own_quality."""
        own = self.own_quality
        self.var_own.set(own is not None)
        if own is None:
            self.lbl_quality.configure(text="Geijkt op echte shows: goed vanaf %s, slecht onder %s px/m." % tuple(
                fmt(v, 0) for v in DEFAULT_THRESHOLDS), style="Muted.TLabel")
            self.fr_own.pack_forget()
            return
        self.lbl_quality.configure(text="Eigen grenzen, op eigen risico.", style="Warn.TLabel")
        for var, v in ((self.var_good, own[0]), (self.var_fair, own[1])):
            var.set(fmt(v, 0 if abs(v - round(v)) < 1e-9 else 1))
        self.fr_own.pack(fill="x")

    def set_own_quality(self, own):
        """Grenzen van dit project: (Goed, Matig) of None = de ijking. Zet ook de velden, legenda en heatmap."""
        self.own_quality = valid_thresholds(own)
        self._show_quality()
        self._apply_quality()

    def _apply_quality(self):
        if set_quality_thresholds(self.own_quality) == self._quality_shown:
            return
        self._quality_shown = quality_thresholds()
        self._build_legend()
        self._mc_sig = None
        self.invalidate("analysis")

    def on_own_quality(self):
        """Vinkje Eigen grenzen: eerst vragen; uit = terug naar de ijking."""
        if self.var_own.get() and not messagebox.askyesno(
                "Eigen grenzen gebruiken?", "De standaard is geijkt op echte shows.\n\n"
                "Weet je zeker dat je eigen waarden wilt invullen?", default="no", icon="warning", parent=self.root):
            self.var_own.set(False)
            return
        self.set_own_quality(DEFAULT_THRESHOLDS if self.var_own.get() else None)
        self._hist_soon(force=True)

    def _own_typed(self, final):
        """Getypte grenzen toepassen zodra ze kloppen (Goed > Matig > 0); bij verlaten met een foute waarde terug."""
        if self.own_quality is None:
            return
        try:
            new = valid_thresholds((parse_num(self.var_good.get()), parse_num(self.var_fair.get())))
        except ValueError:
            new = None
        if new is None:
            if final:
                self._show_quality()
                self.status("Grenzen niet aangepast: 'Goed vanaf' moet hoger zijn dan 'Slecht onder', en allebei boven 0.")
            return
        if new != self.own_quality:
            self.own_quality = new
            self._apply_quality()

    # ------------------------------------------------------------- projectgegevens (v0.028)
    def revision(self):
        """Revisienummer uit het veld (getal >= 1; ongeldig = 1)."""
        try:
            return max(1, int(round(parse_num(self.var_rev.get()))))
        except ValueError:
            return 1

    def _nudge_rev(self, direction, big):
        self.var_rev.set(str(max(1, self.revision() + direction * (10 if big else 1))))

    def project_info(self):
        """Projectgegevens zoals ze in het bestand en de PDF komen (Show = var_project, apart)."""
        return project_info({"venue": self.var_venue.get().strip(), "client": self.var_client.get().strip(),
                             "showdate": self.var_showdate.get().strip(), "revision": self.revision(),
                             "note": self.txt_note.get("1.0", "end-1c").strip()})

    def set_project_info(self, info, parts=None):
        info = project_info(info)
        self.var_venue.set(info["venue"])
        self.var_client.set(info["client"])
        self.var_showdate.set(info["showdate"])
        self.var_rev.set(str(info["revision"]))
        self.txt_note.delete("1.0", "end")
        self.txt_note.insert("1.0", info["note"])
        self.txt_note.edit_reset()
        self.pdf_parts = pdf_parts(parts)

    def _nudge_target(self, direction, big):
        v = max(0.0, min(5.0, self.target_h() + direction * (0.5 if big else 0.1)))
        self.var_target.set(fmt(v, 2))
        self.invalidate("analysis", delay=150)

    def _on_typing(self, ev):
        """Live toepassen tijdens het typen (na korte pauze), zonder het veld te overschrijven."""
        if ev.keysym in NAV_KEYS:
            return
        if self._typing_job is not None:
            self.root.after_cancel(self._typing_job)
        self._typing_job = self.root.after(450, self._apply_typed)

    def _apply_typed(self):
        self._typing_job = None
        self.apply_props(reload=False)

    def dxf_heat_name(self):
        """Naam van het speelvlak uit de DXF in de dekkingslijsten (v0.028: altijd 'Speelvlak', niet meer de eerste
        laag + '+n')."""
        return "Speelvlak"

    def current_grid(self, coarse=False):
        """Heatmap-raster: DXF-heatmap + getekende gebieden (opnieuw gemaakt als die veranderen).
        coarse=True: grof raster met hooguit ~COARSE_MAX cellen (tijdens slepen)."""
        sig = (id(self.stage), tuple(z.key() + (z.name,) for z in self.zones), self.dxf_heat_name(), round(GRID_RES, 4))
        if coarse:
            n = len(self._grid) if self._grid is not None and self._grid.sig[0] == id(self.stage) else len(self.stage.grid)
            k = 1 if n <= COARSE_MAX else int(math.ceil(math.sqrt(n / float(COARSE_MAX))))
            if k > 1:
                res = GRID_RES * k
                csig = sig[:3] + (round(res, 4),)
                if self._cgrid is None or self._cgrid.sig != csig:
                    self._cgrid = StageGrid(self.stage, self.zones, self.dxf_heat_name(), res)
                return self._cgrid
        if self._grid is None or self._grid.sig != sig:
            cache = self.__dict__.setdefault("_grid_cache", {})      # v0.031: Ctrl+Z van een gebied = direct
            for k in [k for k in cache if k[0] != sig[0]]:
                del cache[k]                  # rasters van een vorig speelvlak: weg (geheugen)
            g = cache.pop(sig, None)
            if g is None:
                g = StageGrid(self.stage, self.zones, self.dxf_heat_name())
            lru_put(cache, sig, g, GRID_CACHE_N)
            self._grid = g
        return self._grid

    def _dragging(self):
        """Wordt er nu iets versleept dat de heatmap verandert (camera, blok, gebied of greep)?"""
        return self.drag is not None and self.drag[0] in ("cam", "obst", "zone", "handle")

    def heat_mode(self):
        mode = HEAT_KEY.get(self.var_heat.get(), "selected")
        if mode in HEAT_MULTICAM and not self.var_multicam.get():
            return "selected"
        return mode

    def _analysis_usable(self):
        """Analyse hoort bij deze stage en dit aantal camera's (mag één tekenronde achterlopen)."""
        an = self.analysis
        return an is not None and an.stage is self.stage and len(an.cameras) == len(self.cameras)

    # ------------------------------------------------------------- berekenen
    def invalidate(self, *parts, delay=0, throttle=False):
        """Meld wat er veranderd is: "analysis", "plan", "tree", "heat", "cameras", "values", "view".
        Eén tekenronde werkt alles bij in vaste volgorde. throttle=True: een al geplande ronde
        niet uitstellen (tijdens slepen blijft het beeld zo meelopen)."""
        self._dirty.update(parts)
        if self._render_job is not None:
            if throttle:
                return
            self.root.after_cancel(self._render_job)
        self._render_job = self.root.after(delay, self._render)

    def render_now(self):
        """Alles wat gepland staat direct afhandelen (voor PDF-export en tests)."""
        if self._render_job is not None:
            self.root.after_cancel(self._render_job)
            self._render_job = None
        self._render()

    def _render(self):
        self._render_job = None
        d = self._dirty
        self._dirty = set()
        if self.stage is None:
            return
        kind = "render:" + ",".join(sorted(d & {"analysis", "heat", "plan", "tree"}))
        self.clicks.busy(kind)
        try:
            self._render_parts(d)
        finally:
            self.clicks.done()

    def _render_parts(self, d):
        self._hist_soon()                    # v0.031: na elke wijziging kijken of het project anders is
        t0 = time.perf_counter()
        if "analysis" in d:
            self._sync_tracking_areas()
            grid = self.current_grid(self._dragging())
            prev = self.analysis
            if (prev is None or prev.grid is not grid) and self._last_fine is not None and self._last_fine.grid is grid:
                prev = self._last_fine
            self.analysis = Analysis(self.stage, self.cameras, self.target_h(), self.resolution(),
                                     self.var_res.get(), previous=prev, obstacles=self.obstacles,
                                     masks=self.sightline.masks, multicam=self.var_multicam.get(),
                                     grid=grid)
            if not grid.coarse:
                self._last_fine = self.analysis
            d.update(("tree", "heat", "cameras", "values", "view", "obst"))
        t_an = time.perf_counter()
        if "plan" in d or not self._plan_ready:
            self._draw_plan_lines()
            d.update(("heat", "cameras", "obst"))
            self._heat_sig = None
        # tijdens slepen: lijst en waarden hooguit ~4x per seconde (zijn dan toch voorlopig)
        now = time.perf_counter()
        slow_ui = self._dragging() and now - self._drag_ui_t < DRAG_UI_INTERVAL
        if slow_ui:
            self._dirty_ui.update(k for k in ("tree", "values") if k in d)
            d.discard("tree")
            d.discard("values")
        elif self._dirty_ui:
            d.update(self._dirty_ui)
            self._dirty_ui = set()
        if self._dragging() and not slow_ui and ("tree" in d or "values" in d):
            self._drag_ui_t = now
        if self._dirty_ui and self._dragging():
            self._schedule_ui_catchup()
        tt0 = time.perf_counter()
        if "tree" in d:
            self.refresh_tree()
        t_h0 = time.perf_counter()
        self._heat_t = (0.0, 0.0)
        if "heat" in d:
            self._update_heat()
        t_h1 = time.perf_counter()
        if "obst" in d or "zones" in d or "cameras" in d:
            # alleen opnieuw tekenen als blokken, gebieden, selectie of tabblad echt veranderd zijn
            tsel = self.cameras[self.sel] if self.sel is not None and self.sel < len(self.cameras) else None
            sig = (tuple(o.key() + (o.name,) for o in self.obstacles), tuple(z.key() + (z.name,) for z in self.zones),
                   self.osel, self.zsel, self._left_tab(), round(self.view_s, 6), round(self.view_ox, 2),
                   round(self.view_oy, 2), None if tsel is None else (tsel.color, tuple(tsel.areas or ())),
                   self.heat_mode())
            if sig != self._shape_sig or "plan" in d:
                self._shape_sig = sig
                self.blocks.draw()
                self.areas.draw()
        if d & {"persons", "analysis", "obst", "zones", "plan", "cameras"}:
            # personen: alleen tekenen (de beelden zelf blijven staan)
            self.persons.draw()
            self.persons.refresh()
            self.persons.load_info()
            self._draw_person_overlays()
        t_c0 = time.perf_counter()
        if "cameras" in d:
            self._draw_cameras()
        t_v0 = time.perf_counter()
        if "values" in d:
            self._update_values()
        t_v1 = time.perf_counter()
        if "view" in d:
            self._schedule_view()
        if "analysis" in d:
            self._occ_schedule()
        self._draw_occ_status()
        if self.view_mode() != "top":
            self._schedule_aux()
        if self._perf is not None:
            t_p0 = time.perf_counter()
            self.root.update_idletasks()             # Windows laten tekenen, zodat dat mee gemeten wordt
            t_p1 = time.perf_counter()
            self._perf_log("render", totaal=t_p1 - t0, analyse=t_an - t0 if "analysis" in d else 0.0,
                           heatmap=t_h1 - t_h0, overig=t_p0 - t_h1 - 0.0, tekenen=t_p1 - t_p0,
                           lijst=t_h0 - tt0, hm_maken=self._heat_t[0], hm_tonen=self._heat_t[1],
                           vormen=t_c0 - t_h1, cameras=t_v0 - t_c0, waarden=t_v1 - t_v0, rest=t_p0 - t_v1,
                           cellen=len(self.analysis.grid) if self.analysis is not None else 0,
                           grof=int(bool(self.analysis is not None and self.analysis.grid.coarse)))

    # ------------------------------------------------------------- plattegrond
    def w2s(self, x, y):
        return self.view_ox + x * self.view_s, self.view_oy - y * self.view_s

    def s2w(self, sx, sy):
        return (sx - self.view_ox) / self.view_s, (self.view_oy - sy) / self.view_s

    def _on_canvas_resize(self):
        if self.stage is None:
            self._draw_empty()
        else:
            self.invalidate("heat", delay=150)          # zichtbaar deel heatmap en lijnen opnieuw
            self._schedule_lines(200)

    def _draw_empty(self):
        cv = self.canvas
        cv.delete("all")
        self._plan_ready = False
        w = max(cv.winfo_width(), 400)
        h = max(cv.winfo_height(), 300)
        cv.create_text(w / 2, h / 2 - 12, text="Open een stage-DXF om te beginnen",
                       font=(FONT_FAMILY, 14, "bold"), fill=COL_TEXT)
        cv.create_text(w / 2, h / 2 + 14, text="Exporteer de stage uit SCAD als ASCII-DXF",
                       font=(FONT_FAMILY, 10), fill=COL_MUTED)
        cv.create_text(w / 2, h / 2 + 44, text="Sneltoetsen:  Ctrl+Shift+O DXF  •  Ctrl+O project  •  Ctrl+S opslaan  •  "
                                               "Ctrl+P PDF  •  Ctrl+N camera  •  Del wissen  •  F5 passend",
                       font=(FONT_FAMILY, 9), fill=COL_MUTED)

    def fit_view(self):
        if self.stage is None:
            return
        if self.view_mode() == "operator":
            self._op_set_one(False)            # operator view: Passend = alle monitoren in beeld
            return
        cv = self.canvas
        w = max(cv.winfo_width(), 200)
        h = max(cv.winfo_height(), 200)
        x0, y0, x1, y1 = plan_extent(self.stage, self.cameras, 2.0)
        s = min((w - 40) / (x1 - x0), (h - 40) / (y1 - y0))
        ox = w / 2.0 - (x0 + x1) / 2.0 * s
        oy = h / 2.0 + (y0 + y1) / 2.0 * s
        if self._plan_ready and self.view_s > 0:
            self.view_s, self.view_ox, self.view_oy = s, ox, oy
            self.areas.draw()
            self.blocks.draw()
            self.persons.draw()
            self._draw_cameras()
            self.invalidate("heat")
            self._schedule_lines(0)
        else:
            self.view_s, self.view_ox, self.view_oy = s, ox, oy
            self.invalidate("plan")

    def _draw_plan_lines(self):
        """Canvas leegmaken voor een nieuwe stage. De tekeninglijnen komen als één afbeelding (_update_lines);
        heatmap en camera's volgen in dezelfde ronde."""
        cv = self.canvas
        cv.delete("all")
        self._heat_item = None
        self._heat_sig = None
        self._lines = None
        self._shape_sig = None
        self._plan_ready = True
        self._update_lines(render=False)

    def _schedule_lines(self, delay=250):
        """Lijnen opnieuw maken zodra zoomen/pannen even stilstaat (rasteren kost enkele tienden van een seconde)."""
        if self._lines_job is not None:
            self.root.after_cancel(self._lines_job)
        self._lines_job = self.root.after(delay, self._update_lines)

    def _schedule_ui_catchup(self):
        """Na een pauze in het slepen lijst en waarden alsnog bijwerken."""
        if self._ui_job is None:
            self._ui_job = self.root.after(int(DRAG_UI_INTERVAL * 1000) + 20, self._ui_catchup)

    def _ui_catchup(self):
        self._ui_job = None
        if self._dirty_ui:
            self.invalidate(*self._dirty_ui)

    def _lines_sig_now(self):
        cv = self.canvas
        return (id(self.stage), round(self.view_s, 6), round(self.view_ox, 2), round(self.view_oy, 2),
                max(1, cv.winfo_width()), bool(self.var_context.get()), THEME_KEY[0])

    def _lines_ok(self):
        """De huidige lijnenlaag past bij het beeld (zoom/pan/breedte/Context gelijk, canvas niet te hoog)."""
        return self._lines is not None and self._lines.fits(self._lines_sig_now(),
                                                             max(1, self.canvas.winfo_height()))

    def _update_lines(self, render=True):
        """Tekeninglijnen opnieuw rasteren voor het huidige beeld (alleen als zoom/pan/maat/Context veranderd is);
        de heatmap mengt ze daarna in zijn afbeelding."""
        self._lines_job = None
        if self.stage is None or not self._plan_ready:
            return
        if self._lines_ok():
            return
        sig = self._lines_sig_now()
        hh = max(1, self.canvas.winfo_height())
        t0 = time.perf_counter()
        self._lines = LinesLayer(self.stage, self.view_s, self.view_ox, self.view_oy, sig[4], hh, sig[5])
        self._perf_log("lijnen", totaal=time.perf_counter() - t0, breed=sig[4], hoog=hh)
        self._heat_sig = None
        if render:
            self.invalidate("heat")

    def _cell_colors(self):
        if not self._analysis_usable():
            return [STAGE_FILL] * len(self.current_grid())
        return self.analysis.colors(self.heat_mode(), self.sel, THEME["plan_bg"])

    def _update_heat(self):
        """Heatmap als één afbeelding: alleen opnieuw maken als kleuren of beeld veranderen."""
        if self.stage is None:
            return
        cols = self._cell_colors()
        cv = self.canvas
        w = max(1, cv.winfo_width())
        h = max(1, cv.winfo_height())
        usable = self._analysis_usable()
        grid = self.analysis.grid if usable else self.current_grid()
        hatch = None
        if usable and self.heat_mode() == "shared":
            hatch = self.analysis.gaps()
        elif usable and self.heat_mode() in HEAT_SINGLE and self.sel is not None:
            hatch = self.analysis.missed(self.sel)                # wat deze camera mist (v0.036)
        # lijnen alleen meemengen als ze bij dit beeld horen (na zoomen/pannen even zonder, tot ze opnieuw zijn gemaakt)
        lines = self._lines if self._lines_ok() else None
        if lines is not None:
            h = lines.h           # beeld zo hoog als de lijnenlaag: kleiner/groter canvas = geen nieuw beeld
        sig = (tuple(cols), round(self.view_s, 6), round(self.view_ox, 2), round(self.view_oy, 2), w, h,
               id(grid), None if hatch is None else tuple(hatch), id(lines))
        if sig == self._heat_sig:
            return
        self._heat_sig = sig
        th0 = time.perf_counter()
        img = heat_image(grid, cols, self.view_s, self.view_ox, self.view_oy, w, h, hatch, lines)
        th1 = time.perf_counter()
        if img is None:
            if self._heat_item is not None:
                cv.delete(self._heat_item)
                self._heat_item = None
            return
        x0, y0, data = img
        self._heat_img = tk.PhotoImage(master=self.root, data=data, format="PPM")
        if self._heat_item is None:
            self._heat_item = cv.create_image(x0, y0, anchor="nw", image=self._heat_img, tags="heat")
            cv.tag_lower("heat")            # stapelvolgorde alleen bij het aanmaken
            cv.tag_raise("zone")
            cv.tag_raise("obst")
            cv.tag_raise("cam")
            cv.tag_raise("occ")
        else:
            cv.coords(self._heat_item, x0, y0)
            cv.itemconfigure(self._heat_item, image=self._heat_img)
        self._heat_t = (th1 - th0, time.perf_counter() - th1)

    def _footprint(self, cam, plane_z, res):
        key = (camera_key(cam, 0.0, res), round(plane_z, 4))
        fp = self._fp_cache.get(key)
        if fp is None:
            fp = camera_glyph(cam, plane_z, res)["footprint"]
            if len(self._fp_cache) > 64:
                self._fp_cache.clear()
            self._fp_cache[key] = fp
        return fp

    def _draw_track_outline(self):
        """Rand van de tracking area boven op de tekening: bij elke lens zie je hetzelfde vlak (v0.036)."""
        cv = self.canvas
        cv.delete("track")
        an = self.analysis
        if self.sel is None or self.heat_mode() not in HEAT_SINGLE or not self._analysis_usable() or \
                self.sel >= len(an.cameras):
            return
        col = self.cameras[self.sel].color
        for pts in an.track_outline(self.sel):
            xy = [v for x, y in pts for v in self.w2s(x, y)]
            cv.create_line(*xy, fill=THEME["plan_bg"], width=6, tags="track")
            cv.create_line(*xy, fill=col, width=3, tags=("track", "trackline"))
        if cv.find_withtag("zone"):
            cv.tag_raise("zone")
        if cv.find_withtag("obst"):
            cv.tag_raise("obst")

    def _draw_cameras(self):
        cv = self.canvas
        cv.delete("cam")
        if self.stage is None:
            cv.delete("track")
            return
        self._draw_track_outline()
        if self.world_sel or self._pick_hover is not None:   # na zoomen/pannen op de nieuwe plek
            self._draw_world_sel()
            self._draw_pick_hover()
        res = self.resolution()
        th = self.target_h()
        taken = []
        for i, c in enumerate(self.cameras):
            selected = (i == self.sel)
            fp = self._footprint(c, camera_plane_z(self.stage, c, th), res)
            if len(fp) > 2:
                pts = []
                for x, y in fp:
                    pts.extend(self.w2s(x, y))
                pts.extend(pts[0:2])
                cv.create_line(*pts, fill=c.color, width=3 if selected else 1.5,
                               dash=() if selected else (6, 4), tags="cam")
            sx, sy = self.w2s(c.x, c.y)
            r, u, f = c.basis()
            h = math.hypot(f[0], f[1]) or 1.0
            cv.create_line(sx, sy, sx + f[0] / h * 26, sy - f[1] / h * 26, fill=c.color, width=3,
                           arrow="last", arrowshape=(9, 11, 4), tags="cam")
            rad = 9 if selected else 7
            cv.create_oval(sx - rad, sy - rad, sx + rad, sy + rad, fill=c.color,
                           outline=THEME["cam_edge"] if selected else THEME["plan_bg"], width=2, tags="cam")
        for i, c in enumerate(self.cameras):              # namen als laatste: nooit een lijn door een naam
            sx, sy = self.w2s(c.x, c.y)
            draw_name_tag(cv, sx + 12, sy + 16, c.name, c.color, 10 if i == self.sel else 9, tags=("cam", "camname"),
                          taken=taken)

    def cam_at(self, sx, sy):
        best = None
        for i, c in enumerate(self.cameras):
            px, py = self.w2s(c.x, c.y)
            d = math.hypot(px - sx, py - sy)
            if d <= 13 and (best is None or d < best[1]):
                best = (i, d)
        return None if best is None else best[0]

    def pick_area(self):
        """Gebieden → Uit tekening…: een blok aanklikken en het gebied staat er (v0.035)."""
        if self.stage is None or self.scene is None:
            return
        if self.pick_zone:                              # nog een keer op de knop = stoppen
            self.set_mode(None)
            return
        self.set_mode(None)
        self.world_select([])
        self.pick_zone = True
        self.set_mode("pick")
        self.btn_zdraw.configure(style="Accent.TButton")
        self.status("Klik een blok aan in de tekening. Meer blokken samen: Shift + klik, daarna Enter.  (Esc = stoppen)")

    def _finish_pick_area(self, extra=()):
        """De gekozen blokken worden een gebied; zonder blok gebeurt er niets."""
        targets = list(self.world_sel) + [t for t in extra if t not in self.world_sel]
        if not targets:
            return
        self.set_mode(None)
        self.world_outline(targets)

    def set_mode(self, mode):
        self.canvas.delete("rubber")
        if self.pick_zone and mode != "pick":
            self.pick_zone = False
            self.btn_zdraw.configure(style="Soft.TButton")
            if mode is None:
                self.root.after_idle(self._draw_world_sel)
        if self.mode == "pick" and mode != "pick":
            self.btn_pick.configure(style="Soft.TButton")
            self._pick_hover = None
            self.canvas.delete("pickhover")
            self._widget_tip_hide()
        if mode == "pick":
            if self.stage is None or self.scene is None:
                return
            if self.view_mode() != "top":
                self.var_view.set(VIEW_LABEL["top"])
                self.on_view_change()
            self.mode = "pick"
            self.canvas.configure(cursor="hand2")
            self.btn_pick.configure(style="Accent.TButton")
            self.status("Aanwijzen: klik op een object (Shift = erbij), rechtsklik = menu.  (Esc = stoppen)")
            if self._left_tab() != "world" and not self.pick_zone:
                self.show_section(5)
                self._on_left_tab()
            self._draw_world_sel()
            return
        if mode in ("draw_zone", "draw_obst"):
            if self.stage is None:
                return
            self.mode = mode
            self.canvas.configure(cursor="crosshair")
            self.status("Trek een rechthoek op de tekening voor het nieuwe %s (klik en sleep).  (Esc = annuleren)"
                        % ("gebied" if mode == "draw_zone" else "blok"))
            return
        if mode in ("place_zone", "place_obst", "place_person"):
            self._shapes(mode[6:]).start_place()
            return
        if mode == "draw_person":
            if self.stage is None:
                return
            self.mode = mode
            self.canvas.configure(cursor="crosshair")
            self.status("Klik op de tekening waar de nieuwe persoon moet staan.  (Esc = annuleren)")
            return
        if mode == "draw_poly":
            if self.stage is None:
                return
            self.areas.show_tab()
            self.mode = mode
            self._poly_pts = []
            self.canvas.configure(cursor="crosshair")
            self.status("Klik de hoekpunten van het gebied. Afsluiten: klik op het eerste punt, dubbelklik of Enter. "
                        "(Esc = annuleren)")
            return
        if mode is not None and (self.stage is None or self.sel is None):
            return
        self.mode = mode
        if mode == "place":
            self.canvas.configure(cursor="crosshair")
            self.status("Klik op de tekening waar '%s' moet hangen.  (Esc = annuleren)" % self.cameras[self.sel].name)
        elif mode == "aim":
            self.canvas.configure(cursor="crosshair")
            self.status("Klik op het punt waar '%s' op moet richten.  (Esc = annuleren)" % self.cameras[self.sel].name)
        else:
            self.canvas.configure(cursor="arrow")
            if self.stage is not None:
                self.status("Klaar.")

    def _escape(self):
        if self.drag is not None and self.drag[0] == "rubber":
            self.drag = None
        self._poly_pts = []
        self.set_mode(None)

    # ------------------------------------------------------------- vrije vorm tekenen
    def _poly_click(self, ev):
        pts = self._poly_pts
        if len(pts) >= 3:
            fx, fy = self.w2s(*pts[0])
            if math.hypot(ev.x - fx, ev.y - fy) <= HANDLE_PX * 1.5:
                self._finish_poly()
                return
        p = self.s2w(ev.x, ev.y)
        if pts:
            lx, ly = self.w2s(*pts[-1])
            if math.hypot(ev.x - lx, ev.y - ly) < 3:          # dubbelklik: geen dubbel punt
                return
        pts.append(p)
        self._draw_poly_rubber(ev.x, ev.y)

    def _draw_poly_rubber(self, mx=None, my=None):
        cv = self.canvas
        cv.delete("rubber")
        pts = [self.w2s(*p) for p in self._poly_pts]
        if not pts:
            return
        line = [c for p in pts for c in p]
        if mx is not None:
            line += [mx, my]
        if len(line) >= 4:
            cv.create_line(*line, fill=COL_ACCENT, width=2, dash=(6, 3), tags="rubber")
        fx, fy = pts[0]
        cv.create_oval(fx - 6, fy - 6, fx + 6, fy + 6, outline=COL_ACCENT, width=2, fill=THEME["handle"], tags="rubber")
        for x, y in pts[1:]:
            cv.create_oval(x - 3, y - 3, x + 3, y + 3, outline=COL_ACCENT, fill=COL_ACCENT, tags="rubber")

    def _finish_poly(self):
        if self.mode != "draw_poly":
            return
        pts = list(self._poly_pts)
        self._poly_pts = []
        self.canvas.delete("rubber")
        self.set_mode(None)
        if len(pts) < 3 or polygon_area(pts) < 0.25:
            self.status("Te weinig punten voor een gebied (minstens 3).")
            return
        self.areas.from_polygon(pts)
        self.status("Typ een naam en druk op Enter. Grepen: hoeken en zijden = maat (de vorm schaalt mee), "
                    "rondje = draaien.")

    def on_press(self, ev):
        if self.stage is None:
            return
        if self.mode == "pick":
            self._pick_click(ev, add=bool(ev.state & 0x0001))
            return
        wx, wy = self.s2w(ev.x, ev.y)
        if self.mode in ("draw_zone", "draw_obst"):
            self.drag = ("rubber", self.mode, wx, wy)
            return
        if self.mode == "draw_poly":
            self._poly_click(ev)
            return
        if self.mode == "draw_person":
            self.set_mode(None)
            self.persons.new_at(wx, wy)
            self.status("Typ een naam en druk op Enter. Sleep de persoon om hem te verplaatsen; rondje = kijkrichting "
                        "(Shift = per 1°).")
            return
        for ss in (self.areas, self.blocks, self.persons):   # plaatsen gaat altijd voor (ook op een greep of camera)
            if self.mode == "place_" + ss.KEY and ss.sel is not None:
                ss.place_at(wx, wy)
                return
        if self.mode in ("place", "aim") and self.sel is not None:
            c = self.cameras[self.sel]
            if self.mode == "place":
                c.x, c.y = wx, wy
            else:
                z = self.stage.height_at(wx, wy)
                if z is None:
                    z = self.stage.surface_z
                c.aim_at(wx, wy, z + self.target_h())
            self.set_mode(None)
            self.load_props()
            self.invalidate("analysis")
            return
        hd = self._handle_at(ev.x, ev.y)
        if hd is not None:
            kind, idx, sx, sy = hd
            self._shapes(kind).apply()
            self.drag = ("handle", (kind, idx, sx, sy), 0, 0)
            self.canvas.configure(cursor="fleur")
            return
        idx = self.cam_at(ev.x, ev.y)
        if idx is not None:
            self.apply_props()
            self.drag = ("cam", idx, ev.x, ev.y)
            if idx != self.sel:
                self.select(idx)
                self.invalidate("heat", "cameras", "values", "view")
            self.canvas.configure(cursor="fleur")
            return
        for ss in (self.persons, self.areas, self.blocks):
            if not ss.PRESS_ANY_TAB and self._left_tab() != ss.KEY:
                continue
            i = ss.at(wx, wy)
            if i is None:
                continue
            ss.apply()
            o = ss.items[i]
            self.drag = (ss.KEY, i, wx - o.x, wy - o.y)
            ss.show_tab()
            if i != ss.sel:
                ss.select(i)
            self.canvas.configure(cursor="fleur")
            return
        self.drag = ("pan", None, ev.x, ev.y)

    def on_drag(self, ev):
        if self.drag is None:
            return
        kind, idx, lx, ly = self.drag
        if kind == "rubber":
            sx0, sy0 = self.w2s(lx, ly)
            self.canvas.delete("rubber")
            self.canvas.create_rectangle(sx0, sy0, ev.x, ev.y, outline=COL_ACCENT, width=2, dash=(6, 3),
                                         tags="rubber")
            return
        if kind == "handle":
            skind, sidx, hsx, hsy = idx
            ss = self._shapes(skind)
            shape = ss.items[sidx]
            wx, wy = self.s2w(ev.x, ev.y)
            if hsx is None:
                rotate_shape(shape, wx, wy, bool(ev.state & 0x0001))
            else:
                resize_shape(shape, hsx, hsy, wx, wy, ss.MIN_HANDLE)
            ss.moved()
            return
        if kind in ("zone", "obst", "person"):
            ss = self._shapes(kind)
            o = ss.items[idx]
            wx, wy = self.s2w(ev.x, ev.y)
            o.x, o.y = wx - lx, wy - ly
            ss.moved()
            return
        if kind == "cam":
            c = self.cameras[idx]
            c.x, c.y = self.s2w(ev.x, ev.y)
            self.load_props()
            self._draw_cameras()
            self.invalidate("analysis", delay=DRAG_DELAY, throttle=True)
        else:
            dx, dy = ev.x - lx, ev.y - ly
            self.canvas.move("all", dx, dy)
            self.view_ox += dx
            self.view_oy += dy
            self.invalidate("heat", delay=150)
            self._schedule_lines()
        self.drag = (kind, idx, ev.x, ev.y)

    def on_release(self, ev):
        drag = self.drag
        kind = drag[0] if drag is not None else None
        self.drag = None
        if kind == "rubber":
            self._finish_rubber(drag[1], drag[2], drag[3], *self.s2w(ev.x, ev.y))
            return
        if kind == "handle":
            self._shapes(drag[1][0]).released()
            return
        if kind in ("zone", "obst", "person"):
            self._shapes(kind).released()
        if kind == "cam":
            self.canvas.configure(cursor="arrow")
            self.invalidate("analysis", delay=10)

    def _finish_rubber(self, mode, x0, y0, x1, y1):
        """Getrokken rechthoek -> nieuw gebied of blok (alleen klikken = standaardmaat rond dat punt)."""
        self.canvas.delete("rubber")
        self.set_mode(None)
        self._shapes(mode[5:]).from_rubber(x0, y0, x1, y1)
        self.status("Typ een naam en druk op Enter. Grepen: hoeken en zijden = maat, rondje = draaien (Shift = per 1°).")

    def _selected_shape(self):
        """Het blok of gebied met grepen: alleen het geselecteerde, in zijn eigen tabblad -> (soort, index, object)."""
        tab = self._left_tab()
        for ss in (self.areas, self.blocks, self.persons):
            if tab == ss.KEY and ss.current() is not None:
                return ss.KEY, ss.sel, ss.current()
        return None

    def _rot_handle_pos(self, o):
        """Schermpositie (begin lijntje, rondje) van de draaigreep boven het midden van de bovenrand."""
        _ex, ey = shape_axes(o)
        tx, ty = o.x + o.d / 2.0 * ey[0], o.y + o.d / 2.0 * ey[1]
        sx, sy = self.w2s(tx, ty)
        return (sx, sy), (sx + ey[0] * ROT_HANDLE_PX, sy - ey[1] * ROT_HANDLE_PX)

    def _handle_at(self, px, py):
        """Greep onder de muis -> (soort, index, sx, sy); sx = None voor de draaigreep."""
        sel = self._selected_shape()
        if sel is None:
            return None
        kind, idx, o = sel
        _a, (rx, ry) = self._rot_handle_pos(o)
        if math.hypot(px - rx, py - ry) <= HANDLE_PX:
            return kind, idx, None, None
        for sx, sy, (x, y) in self._visible_handles(o):
            hx, hy = self.w2s(x, y)
            if abs(px - hx) <= HANDLE_PX and abs(py - hy) <= HANDLE_PX:
                return kind, idx, sx, sy
        return None

    def _visible_handles(self, o):
        """Grepen die op het scherm passen: zijgreep alleen bij een zijde >= HANDLE_SIDE_MIN_PX, hoekgrepen alleen
        bij een vorm >= HANDLE_CORNER_MIN_PX. Zo liggen ze bij kleine vormen niet over elkaar (verslepen en de
        draaigreep blijven altijd)."""
        if isinstance(o, Person):
            return []                     # een persoon heeft alleen de draaigreep (kijkrichting)
        wpx, dpx = o.w * self.view_s, o.d * self.view_s
        out = []
        for sx, sy, pt in shape_handles(o):
            if sx and sy:
                ok = min(wpx, dpx) >= HANDLE_CORNER_MIN_PX
            else:
                ok = (wpx if sx == 0 else dpx) >= HANDLE_SIDE_MIN_PX
            if ok:
                out.append((sx, sy, pt))
        return out

    def _draw_handles(self, o, tag):
        cv = self.canvas
        (ax, ay), (rx, ry) = self._rot_handle_pos(o)
        cv.create_line(ax, ay, rx, ry, fill=COL_ACCENT, width=2, tags=(tag, "handle"))
        cv.create_oval(rx - 6, ry - 6, rx + 6, ry + 6, fill=THEME["handle"], outline=COL_ACCENT, width=2,
                       tags=(tag, "handle"))
        hs = HANDLE_PX / 2.0 + 1
        for _sx, _sy, (x, y) in self._visible_handles(o):
            hx, hy = self.w2s(x, y)
            cv.create_rectangle(hx - hs, hy - hs, hx + hs, hy + hs, fill=THEME["handle"], outline=COL_ACCENT, width=2,
                                tags=(tag, "handle"))

    def on_pan_start(self, ev):
        self._pan_last = (ev.x, ev.y)

    def on_pan_move(self, ev):
        lx, ly = self._pan_last
        dx, dy = ev.x - lx, ev.y - ly
        self.canvas.move("all", dx, dy)
        self.view_ox += dx
        self.view_oy += dy
        self._pan_last = (ev.x, ev.y)
        self.invalidate("heat", delay=150)
        self._schedule_lines()

    def on_wheel(self, ev):
        if ev.delta == 0:
            return
        self.zoom_at(ev.x, ev.y, 1.15 if ev.delta > 0 else 1 / 1.15)

    def zoom_at(self, x, y, f):
        if self.stage is None:
            return
        news = self.view_s * f
        if news < 0.5 or news > 2000:
            return
        self.view_ox = x + (self.view_ox - x) * f
        self.view_oy = y + (self.view_oy - y) * f
        self.view_s = news
        self.areas.draw()
        self.blocks.draw()
        self.persons.draw()
        self._draw_cameras()
        self.invalidate("heat", delay=40)
        self._schedule_lines()

    def on_motion(self, ev):
        if self.stage is None:
            return
        if self.mode == "pick":
            self._pick_motion(ev)
        if self.mode == "draw_poly" and self._poly_pts:
            self._draw_poly_rubber(ev.x, ev.y)
        wx, wy = self.s2w(ev.x, ev.y)
        z = self.stage.height_at(wx, wy)
        txt = "X %s  Y %s m" % (fmt(wx, 2), fmt(wy, 2))
        if z is not None:
            txt += "   podium %s m" % fmt(z, 2)
        self.lbl_coord.configure(text=txt)

    # ------------------------------------------------------------- meten (Ctrl+Shift+D)
    def toggle_perf(self):
        """Meetlog aan/uit: per ververs-stap de tijd per onderdeel naar perf.log (in de programmamap)."""
        path = os.path.join(app_data_dir(), "perf.log")
        if self._perf is None:
            try:
                self._perf = open(path, "a", encoding="utf-8")
            except OSError as exc:
                messagebox.showerror(APP_NAME, "Meetlog kan niet worden geopend:\n%s" % exc)
                return
            self._perf_rows = []
            st = self.stage
            self._perf.write("\n" + "=" * 70 + "\n%s  %s %s  Python %s  %s\n" % (
                datetime.datetime.now().isoformat(timespec="seconds"), APP_NAME, VERSION, sys.version.split()[0],
                sys.platform))
            self._perf.write("scherm %dx%d  canvas %dx%d  project '%s'\n" % (
                self.root.winfo_screenwidth(), self.root.winfo_screenheight(), self.canvas.winfo_width(),
                self.canvas.winfo_height(), self.var_project.get()))
            if st is not None:
                self._perf.write("cellen %d  lijnen plattegrond %d (context %d)  obstakelvlakken %d  camera's %d\n" % (
                    len(st.grid), len(st.plan_chains), len(st.ctx_plan_chains), len(st.obst_tris), len(self.cameras)))
            self.status("Meten AAN – sleep nu een camera (Ctrl+Shift+D = stoppen). Log: %s" % path)
        else:
            summary = perf_summary(self._perf_rows)
            self._perf.write(summary + "\n")
            self._perf.close()
            self._perf = None
            self.status("Meten UIT – %s  (log: %s)" % (summary.splitlines()[0], path))

    def _perf_log(self, kind, **vals):
        if self._perf is None:
            return
        now = time.perf_counter()
        drag = self._dragging()
        self._perf_rows.append((now, kind, drag, vals))
        parts = ["%s=%s" % (k, ("%.1f" % (v * 1000)) if isinstance(v, float) else v) for k, v in vals.items()]
        self._perf.write("%9.3f  %-12s %s  %s\n" % (now, kind, "SLEPEN" if drag else "      ", "  ".join(parts)))

    # ------------------------------------------------------------- camerabeeld
    def _schedule_view(self):
        """Camerabeeld net na de rest tekenen; tijdens slepen hooguit ~4x per seconde."""
        if self._dragging():
            if self._view_job is None:
                self._view_job = self.root.after(250, self._draw_view_now)
            return
        if self._view_job is not None:
            self.root.after_cancel(self._view_job)
        self._view_job = self.root.after(15, self._draw_view_now)

    def _draw_view_now(self):
        """Camerabeeld tekenen. Uit de cache direct; anders eerst de punten (snel) en daarna in stappen
        van ~12 ms het volledige beeld met lijnen en obstakels, zodat de interface blijft reageren."""
        self._view_job = None
        cv = self.view
        w, h = self.view_w, self.view_h
        an = self.analysis
        if not self._analysis_usable() or self.sel is None or self.sel >= len(self.cameras):
            self._view_gen = None
            if self._view_key is not None or not cv.find_all():
                cv.delete("all")
                cv.create_text(w / 2, h / 2, text="Geen camera geselecteerd", fill="#8796A8")
                self.lbl_view.configure(text="Camerabeeld")
            self._view_key = None
            return
        cam = an.cameras[self.sel]
        angle = self.heat_mode() == "angle"            # punten in dezelfde kleuren als de plattegrond (v0.032)
        if self._dragging() or an.grid.coarse:
            # live beeld tijdens slepen: punten (grof raster) en lijnen van het speelvlak, geen obstakelvlakken
            self._view_gen = None
            self._view_key = None
            t0 = time.perf_counter()
            dots, polys, _o, _f, _c = run_steps(camera_view_steps(self.stage, an, self.sel, w, h, False, light=True,
                                                                  angle=angle))
            lens = cam.lens_obj()
            self.lbl_view.configure(text="Camerabeeld – %s (%s)" % (cam.name, lens.name))
            self._show_view(dots_ppm(dots, w, h, COL_VIEW_BG), lens, False, "live", polys)
            if self._perf is not None:
                t1 = time.perf_counter()
                self.root.update_idletasks()
                self._perf_log("camerabeeld", rekenen=t1 - t0, tekenen=time.perf_counter() - t1)
            return
        key = (id(self.stage), an.view_key(self.sel), self.var_context.get(), angle)   # sleutel uit de getekende analyse
        if key == self._view_key:
            if self._view_gen is not None and self._view_job is None:
                self._view_job = self.root.after(1, self._view_tick)     # opbouw hervatten
            return
        self._view_key = key
        lens = cam.lens_obj()
        self.lbl_view.configure(text="Camerabeeld – %s (%s)" % (cam.name, lens.name))
        data = self._view_cache.get(key)
        if data is not None:
            self._view_gen = None
            self._show_view(data, lens, True)
            return
        # snelle voorvertoning: alleen de punten
        pc = PosedCamera(cam, an.res)
        sxv, syv = w / float(pc.W), h / float(pc.H)
        mask = an.masks[self.sel]
        acol = an.angle_colors(self.sel) if angle else None
        dots = []
        for idx, sm in enumerate(pc.sample_points(an.cells)):
            if sm is not None:
                dots.append((sm[0] * sxv, sm[1] * syv,
                             VIEW_BLOCKED_DOT if (mask is not None and mask[idx]) else
                             acol[idx] if acol else quality_color(sm[2])))
        self._show_view(dots_ppm(dots, w, h, COL_VIEW_BG), lens, False)
        self._view_gen = (key, lens, view_image_steps(self.stage, an, self.sel, w, h, self.var_context.get(),
                                                      angle=angle))
        self._view_job = self.root.after(1, self._view_tick)

    def _view_tick(self):
        self._view_job = None
        if self._view_gen is None:
            return
        if self._loading or self._hold_bg:   # v0.030.1: niet meevechten met Toepassen/laden (zelfde processor)
            self._view_job = self.root.after(LOAD_PAUSE_MS, self._view_tick)
            return
        key, lens, gen = self._view_gen
        if key != self._view_key:
            self._view_gen = None
            return
        t0 = time.perf_counter()
        try:
            while time.perf_counter() - t0 < 0.012:
                next(gen)
        except StopIteration as stop:
            self._view_gen = None
            lru_put(self._view_cache, key, stop.value, VIEW_CACHE_N)
            self._show_view(stop.value, lens, True)
            return
        self._view_job = self.root.after(1, self._view_tick)

    def _show_view(self, data, lens, complete, busy="beeld opbouwen…", polys=()):
        cv = self.view
        w, h = self.view_w, self.view_h
        self._view_img = tk.PhotoImage(master=self.root, data=data, format="PPM")
        cv.delete("all")
        cv.create_image(0, 0, anchor="nw", image=self._view_img)
        for pl in polys:                        # live beeld: lijnen door Tk tekenen (snel)
            cv.create_line(*pl, fill=VIEW_LINE)
        cv.create_line(w / 2 - 8, h / 2, w / 2 + 8, h / 2, fill="#FFFFFF")
        cv.create_line(w / 2, h / 2 - 8, w / 2, h / 2 + 8, fill="#FFFFFF")
        txt = "%s   H %s  V %s" % (lens.name, fmt(lens.hfov, 1, "°"), fmt(lens.vfov, 1, "°"))
        cv.create_text(8, 8, text=txt, anchor="nw", fill="#FFFFFF", font=(FONT_FAMILY, 9, "bold"))
        if not complete:
            cv.create_text(w - 8, h - 8, text=busy, anchor="se", fill="#8796A8", font=(FONT_FAMILY, 8))
        self._draw_person_view()

    def on_context(self):
        """Context (zaal, stoelen, rig) tonen of verbergen in alle weergaven."""
        self._schedule_lines(0)
        self._view_key = None
        self._aux_key = None
        self.invalidate("view")
        self._schedule_aux()

    # ------------------------------------------------------------- aanzichten
    def view_mode(self):
        return VIEW_KEY.get(self.var_view.get(), "top")

    def on_view_change(self):
        self.root.after_idle(self._update_ta_button)
        op = self.view_mode() == "operator"
        if op and not self.btn_one.winfo_ismapped():
            self.btn_one.pack(side="left", padx=(8, 0), after=self.cmb_view)
            self.chk_opdots.pack(side="left", padx=(8, 0), after=self.btn_one)
        elif not op and self.btn_one.winfo_ismapped():
            self.btn_one.pack_forget()
            self.chk_opdots.pack_forget()
        self._op_scrollbars(False)
        self.aux.xview_moveto(0)
        self.aux.yview_moveto(0)
        self._fit_bars()
        if self.view_mode() == "top":
            self.aux_box.pack_forget()
            self.canvas.pack(fill="both", expand=True, before=self.legend_bar)
            self._aux_key = None
            self._aux_gen = None
            self.invalidate("heat")
        else:
            self.canvas.pack_forget()
            self.aux_box.pack(fill="both", expand=True, before=self.legend_bar)
            self._aux_key = None
            self._schedule_aux(30)

    def _schedule_aux(self, delay=20):
        if self.view_mode() == "top":
            return
        if self._aux_job is not None:
            self.root.after_cancel(self._aux_job)
        self._aux_job = self.root.after(delay, self._aux_start)

    def _aux_start(self):
        self._aux_job = None
        cv = self.aux
        view = self.view_mode()
        w, h = max(cv.winfo_width(), 200), max(cv.winfo_height(), 150)
        an = self.analysis
        if view == "top" or self.stage is None or not self._analysis_usable() or not an.cameras:
            return
        if view == "camera":
            if self.sel is None or self.sel >= len(an.cameras):
                return
            w, h = camera_box(w, h, an.res)[2:]           # beeld in de echte verhouding (16:9), niet uitgerekt
            key = ("camera", id(self.stage), an.view_key(self.sel), w, h, self.var_context.get())
        elif view == "operator":
            idxs = self._operator_cams()
            if not idxs:
                return
            w, h = operator_monitor_size(w, h, an.res, len(idxs), self._op_one)
            key = ("operator", id(self.stage), tuple(idxs), tuple(an.view_key(i) for i in idxs), w, h,
                   self.var_context.get(), self.var_opdots.get())
        else:
            key = (view, id(self.stage), tuple(an.keys), an.occ_sig, w, h, self.var_context.get(),
                   tuple(c.color for c in an.cameras), tuple(c.name for c in an.cameras))
        if key == self._aux_key:
            if self._aux_gen is not None and self._aux_job is None:
                self._aux_job = self.root.after(1, self._aux_tick)
            return
        self._aux_key = key
        hit = self._aux_cache.get(key)
        if hit is not None:
            self._aux_gen = None
            self._aux_show(view, an, hit, w, h)
            return
        if view == "camera":
            gen = view_image_steps(self.stage, an, self.sel, w, h, self.var_context.get())
        elif view == "operator":
            gen = operator_image_steps(self.stage, an, key[2], w, h, self.var_context.get(), self.var_opdots.get())
        else:
            gen = ortho_image_steps(self.stage, an, view, w, h, context=self.var_context.get())
        self._aux_gen = (key, view, an, w, h, gen)
        cv.delete("busy")
        cv.create_text(w - 10, h - 10, text="aanzicht opbouwen…", anchor="se", fill=COL_MUTED,
                       font=(FONT_FAMILY, 9), tags="busy")
        self._aux_job = self.root.after(1, self._aux_tick)

    def _aux_tick(self):
        self._aux_job = None
        if self._aux_gen is None:
            return
        if self._loading or self._hold_bg:   # v0.030.1: pauze tijdens laden/Toepassen
            self._aux_job = self.root.after(LOAD_PAUSE_MS, self._aux_tick)
            return
        key, view, an, w, h, gen = self._aux_gen
        if key != self._aux_key:
            self._aux_gen = None
            return
        t0 = time.perf_counter()
        try:
            while time.perf_counter() - t0 < 0.012:
                next(gen)
        except StopIteration as stop:
            self._aux_gen = None
            lru_put(self._aux_cache, key, stop.value, 8)
            self._aux_show(view, an, stop.value, w, h)
            return
        self._aux_job = self.root.after(1, self._aux_tick)

    def _aux_show(self, view, an, result, w, h):
        cv = self.aux
        cv.delete("all")
        self._aux_geom = None
        if view == "operator":
            self._operator_show(an, result, w, h)
            self._draw_person_overlays()
            return
        self._op_scrollbars(False)
        cv.configure(scrollregion=(0, 0, 0, 0))
        if view == "camera":
            self._aux_img = tk.PhotoImage(master=self.root, data=result, format="PPM")
            ox, oy, w, h = camera_box(max(cv.winfo_width(), 200), max(cv.winfo_height(), 150), an.res)
            cv.configure(background=THEME["view_bg"])
            cv.create_image(ox, oy, anchor="nw", image=self._aux_img, tags="camimg")
            cam = an.cameras[self.sel]
            lens = cam.lens_obj()
            cx, cy = ox + w / 2, oy + h / 2
            cv.create_line(cx - 10, cy, cx + 10, cy, fill="#FFFFFF")
            cv.create_line(cx, cy - 10, cx, cy + 10, fill="#FFFFFF")
            cv.create_text(ox + 10, oy + 10, anchor="nw", fill="#FFFFFF", font=(FONT_FAMILY, 10, "bold"),
                           text="%s  •  %s   H %s  V %s" % (cam.name, lens.name, fmt(lens.hfov, 1, "°"),
                                                          fmt(lens.vfov, 1, "°")))
            pc = PosedCamera(cam, an.res)
            self._aux_geom = ("camera", [(self.sel, ox, oy, w / float(pc.W), h / float(pc.H), w, h)])
            self._draw_person_overlays()
            return
        ppm, scene, to_px = result
        cv.configure(background=THEME["plan_bg"])
        self._aux_img = tk.PhotoImage(master=self.root, data=ppm, format="PPM")
        cv.create_image(0, 0, anchor="nw", image=self._aux_img)
        draw_ortho_overlay(cv, scene, to_px, w, h, view)
        self._aux_geom = (view, to_px)
        self._draw_person_overlays()

    # ------------------------------------------------------------- operator view
    def _operator_cams(self):
        """Camera's van de operator view: de multicam-groep van de geselecteerde camera (monitoren naast elkaar,
        in de volgorde van de lijst), anders alleen de geselecteerde camera."""
        an = self.analysis
        if an is None or self.sel is None or self.sel >= len(an.cameras):
            return []
        if self.var_multicam.get() and an.cameras[self.sel].mc:
            return [i for i, c in enumerate(an.cameras) if c.mc]
        return [self.sel]

    def _op_set_one(self, one):
        self._op_one = bool(one)
        self._op_center = bool(one)          # 1:1: eerst het midden (kruisdraad) in beeld
        self.aux.xview_moveto(0)
        self.aux.yview_moveto(0)
        self._schedule_aux(10)

    def _op_scroll(self):
        return self.view_mode() == "operator" and self._op_one

    def _op_scrollbars(self, show_h, show_v=False):
        for sb, show, pos in ((self.aux_hsb, show_h, dict(row=1, column=0, sticky="ew")),
                              (self.aux_vsb, show_v, dict(row=0, column=1, sticky="ns"))):
            if show and not sb.winfo_ismapped():
                sb.grid(**pos)
            elif not show and sb.winfo_ismapped():
                sb.grid_remove()

    def _aux_wheel(self, ev, horizontal=False):
        if not self._op_scroll():
            return
        step = -1 if ev.delta > 0 else 1
        (self.aux.xview_scroll if horizontal else self.aux.yview_scroll)(step * 3, "units")

    def _operator_show(self, an, imgs, mw, mh):
        """Monitoren naast elkaar (zoals bij de volgspotters): beeld, rand, kop en kruisdraad per camera."""
        cv = self.aux
        cv.configure(background=THEME["view_bg"])
        idxs = self._operator_cams()
        n = len(imgs)
        self._aux_imgs = [tk.PhotoImage(master=self.root, data=d, format="PPM") for d in imgs]
        self._aux_img = self._aux_imgs[0] if self._aux_imgs else None
        cw, ch = max(cv.winfo_width(), 200), max(cv.winfo_height(), 150)
        tot_w = 2 * OP_PAD + n * mw + (n - 1) * OP_GAP
        tot_h = 2 * OP_PAD + OP_HEAD + mh
        x0 = max(OP_PAD, (cw - tot_w) // 2 + OP_PAD)
        y0 = max(OP_PAD, (ch - tot_h) // 2 + OP_PAD)
        geom = []
        for k, (i, img) in enumerate(zip(idxs, self._aux_imgs)):
            cam = an.cameras[i]
            lens = cam.lens_obj()
            x = x0 + k * (mw + OP_GAP)
            y = y0 + OP_HEAD
            cv.create_image(x, y, anchor="nw", image=img)
            cv.create_rectangle(x - 1, y - 1, x + mw, y + mh, outline="#3A4656")
            cv.create_text(x, y - 6, anchor="sw", fill="#FFFFFF", font=(FONT_FAMILY, 10, "bold"),
                           text="Monitor %d  –  %s  •  %s" % (k + 1, cam.name, lens.name))
            cx, cy = x + mw / 2.0, y + mh / 2.0
            arm = max(10, mh // 30)
            cv.create_line(cx - arm, cy, cx + arm, cy, fill="#FFFFFF")
            cv.create_line(cx, cy - arm, cx, cy + arm, fill="#FFFFFF")
            pc = PosedCamera(cam, an.res)
            geom.append((i, x, y, mw / float(pc.W), mh / float(pc.H), mw, mh))
        pct = int(round(100.0 * mw / an.res[0]))
        cv.create_text(x0 + n * mw + (n - 1) * OP_GAP, y0 + OP_HEAD - 6, anchor="se", fill="#B9C1CC",
                       font=(FONT_FAMILY, 9), tags="scale",
                       text="1:1 – pixel-op-pixel (%d x %d per monitor)" % an.res if self._op_one
                       else "Passend – %d %% van %d x %d  (1:1 = ware grootte)" % (pct, an.res[0], an.res[1]))
        big_w, big_h = tot_w > cw, tot_h > ch
        cv.configure(scrollregion=(0, 0, max(cw, x0 + tot_w), max(ch, y0 + tot_h)))
        self._op_scrollbars(self._op_one and big_w, self._op_one and big_h)
        if self._op_one and getattr(self, "_op_center", False):
            self._op_center = False
            self.root.update_idletasks()
            rw, rh = max(cw, x0 + tot_w), max(ch, y0 + tot_h)
            cw2, ch2 = max(cv.winfo_width(), 1), max(cv.winfo_height(), 1)
            self.aux.xview_moveto(max(0.0, (rw - cw2) / 2.0) / rw)
            self.aux.yview_moveto(max(0.0, (rh - ch2) / 2.0) / rh)
        self._aux_geom = ("operator", geom)


    # ------------------------------------------------------------- personen
    def person_floor(self, p):
        return person_floor(self.stage, self.obstacles, self.zones, p.x, p.y)

    def _person_occ(self):
        """Zichtlijn-index voor personen (opnieuw als de obstakels veranderen); None tijdens slepen van iets dat
        de obstakels verandert (dan volgt hij na loslaten) of als er niets blokkeert."""
        if self.stage is None or self._dragging():
            return None
        sig = obstacle_signature(self.stage, self.obstacles)
        if sig is None:
            return None
        if self._pocc is None or self._pocc[0] != sig:
            self._pocc = (sig, OccIndex(occluder_triangles(self.stage, self.obstacles)))
            self._pinfo = {}
        return self._pocc[1]

    def person_info(self, p, ci):
        """person_in_camera voor persoon p en camera ci van de getekende analyse (None als die er niet is)."""
        an = self.analysis
        if p is None or ci is None or not self._analysis_usable() or ci >= len(an.cameras):
            return None
        cam = an.cameras[ci]
        z0, _on = self.person_floor(p)
        occ = self._person_occ()
        # tracking area (lijst, niet hashbaar) doet er voor een persoon niet toe (bug v0.029: crash bij tekenen)
        key = (p.key(), round(z0, 4), tuple(sorted((k, v) for k, v in cam.to_dict().items() if k != "areas")),
               an.res, an.quality,
               None if occ is None else self._pocc[0])
        hit = self._pinfo.get(key)
        if hit is None:
            if len(self._pinfo) > 2000:
                self._pinfo = {}
            hit = self._pinfo[key] = person_in_camera(p, z0, cam, an.res, occ)
        return hit

    def _draw_person_view(self):
        """Personen over het kleine camerabeeld rechtsboven."""
        cv = self.view
        cv.delete("person")
        an = self.analysis
        if not self.persons.items or not self._analysis_usable() or self.sel is None or self.sel >= len(an.cameras):
            return
        pc = PosedCamera(an.cameras[self.sel], an.res)
        self._persons_on(cv, pc, self.sel, 0, 0, self.view_w / float(pc.W), self.view_h / float(pc.H),
                         self.view_w, self.view_h, small=True)

    def _person_tag(self, cv, x, y, text, font, where="above", sel=False):
        """Wit naambordje met donkere tekst (en een pijltje naar het punt als where='above'), v0.028.3."""
        anchor = "s" if where == "above" else "w"
        ty = y - 7 if where == "above" else y
        tid = cv.create_text(x + (4 if where != "above" else 0), ty, text=text, anchor=anchor, fill=PERSON_TAG_FG,
                             font=font, justify="center", tags=("person", "ptag"))
        boxes = [cv.coords(i) for i in cv.find_withtag("ptagbox")]
        step = 0
        for _k in range(12):                                     # niet over een ander bordje heen
            x0, y0, x1, y1 = cv.bbox(tid)
            if not any(x0 - 3 < b[2] + 1 and b[0] < x1 + 3 + 1 and y0 - 1 < b[3] + 1 and b[1] < y1 + 1 + 1
                       for b in boxes):
                break
            d = (y1 - y0) + 4
            cv.move(tid, 0, -d if where == "above" else d)
            step += d
        x0, y0, x1, y1 = cv.bbox(tid)
        rid = cv.create_rectangle(x0 - 3, y0 - 1, x1 + 3, y1 + 1, fill=PERSON_TAG_BG,
                                  outline=COL_ACCENT if sel else PERSON_EDGE, width=2 if sel else 1,
                                  tags=("person", "ptag", "ptagbox"))
        cv.tag_lower(rid, tid)
        if step:
            lx = x if where == "above" else x0 - 3
            line = cv.create_line(x, y, lx, y1 + 1 if where == "above" else (y0 + y1) / 2.0, fill=PERSON_EDGE,
                                  tags=("person", "ptag"))
            cv.tag_lower(line, "ptagbox")                       # onder alle bordjes: geen lijn door een naam
        elif where == "above":
            cv.create_polygon(x - 4, y1 + 1, x + 4, y1 + 1, x, y - 1, fill=PERSON_TAG_BG, outline=PERSON_EDGE,
                              tags=("person", "ptag"))

    def _persons_on(self, cv, pc, ci, ox, oy, sx, sy, w, h, small=False):
        """Alle personen als 3D-figuur in een camerabeeld op een canvas (beeld op ox, oy, w x h)."""
        sel = self.persons.current() if self._left_tab() == "person" else None
        for p in self.persons.items:
            info = self.person_info(p, ci)
            if info is None:
                continue
            z0, _on = self.person_floor(p)
            polys = person_polys_camera(p, z0, pc, sx, sy, ox, oy, info)
            vis = []
            for flat, col in polys:
                xs, ys = flat[0::2], flat[1::2]
                if max(xs) < ox or min(xs) > ox + w or max(ys) < oy or min(ys) > oy + h:
                    continue
                vis.append((flat, col))
            if not vis:
                continue
            for flat, _col in vis:                              # witte omlijning (v0.028.3)
                cv.create_polygon(*flat, fill="", outline=PERSON_HALO, width=3, tags=("person", "phalo"))
            for flat, col in vis:
                cv.create_polygon(*flat, fill=col, outline=_shade(col, 0.55), width=1, tags="person")
            top = pc.project(p.x, p.y, z0 + p.h)
            if top is None:
                continue
            tx, ty = ox + top[0] * sx, oy + top[1] * sy - 2
            if small:
                txt = person_label(info, short=True)
                font = (FONT_FAMILY, 7, "bold")
            else:
                txt = "%s\n%s" % (p.name, person_label(info))
                font = (FONT_FAMILY, 9, "bold")
            self._person_tag(cv, tx, ty, txt, font, sel=p is sel)

    def _draw_person_overlays(self):
        """Personen opnieuw over het kleine camerabeeld en over het aanzicht (zonder de beelden opnieuw te maken)."""
        self._draw_person_view()
        cv = self.aux
        cv.delete("person")
        g = self._aux_geom
        an = self.analysis
        if g is None or not self.persons.items or not self._analysis_usable() or self.view_mode() == "top":
            return
        if g[0] in ("camera", "operator"):
            for ci, ox, oy, sx, sy, w, h in g[1]:
                if ci < len(an.cameras):
                    self._persons_on(cv, PosedCamera(an.cameras[ci], an.res), ci, ox, oy, sx, sy, w, h)
            return
        view, to_px = g
        for p in self.persons.items:
            z0, _on = self.person_floor(p)
            info = self.person_info(p, self.sel)
            col = PERSON_OUT if info is None else info["color"]
            polys = person_polys_ortho(p, z0, view, to_px, col)
            for flat, _fc in polys:
                cv.create_polygon(*flat, fill="", outline=PERSON_HALO, width=3, tags=("person", "phalo"))
            for flat, fc in polys:
                cv.create_polygon(*flat, fill=fc, outline=_shade(fc, 0.55), width=1, tags="person")
            hx, hy = to_px(p.x if view == "front" else p.y, z0 + p.h)
            self._person_tag(cv, hx, hy - 2, p.name, (FONT_FAMILY, 8, "bold"))

    # ------------------------------------------------------------- waarden
    def _val_wheel(self, wdg):
        """Scrollwiel boven een onderdeel van het paneel Waarden scrolt dat paneel."""
        wdg.bind("<MouseWheel>", lambda e: self.val_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        wdg.bind("<Button-4>", lambda e: self.val_canvas.yview_scroll(-1, "units"))
        wdg.bind("<Button-5>", lambda e: self.val_canvas.yview_scroll(1, "units"))

    def _build_value_blocks(self):
        """Paneel Waarden (v0.032): drie blokken (Inkijkhoek, Beeldkwaliteit, Dekking) met één groot getal, en
        'Meer gegevens' dat open- en dichtklapt."""
        S = self.S
        fr = self.val_blocks = ttk.Frame(self.values, style="Inner.TFrame")
        fr.pack(fill="x")
        self._val_w = w = {}

        def block(key, title, sub="", first=False):
            if not first:
                self._themed(tk.Frame(fr, height=1), background="border").pack(fill="x", pady=(S(8), S(6)))
            head = ttk.Frame(fr, style="Inner.TFrame")
            head.pack(fill="x")
            ttk.Label(head, text=title, style="Head.TLabel", font=(FONT_HEAD, 11)).pack(side="left")
            if sub:
                ttk.Label(head, text=sub, style="Muted.TLabel").pack(side="right")
            if key == "cover":                          # rechts naast 'Dekking': kost geen extra regel (v0.036)
                w["miss"] = ttk.Label(head, text="", style="Miss.TLabel")
                w["tip"] = ttk.Label(head, text="", style="Muted.TLabel")
            big = ttk.Frame(fr, style="Inner.TFrame")
            big.pack(fill="x")
            f = (FONT_HEAD, 17)              # los gezet: een lettertype uit de stijl komt niet door op een ttk.Label
            if key != "cover":               # getekend: het teken ● is per lettertype anders (klein op Windows, v0.033)
                d = S(13)
                dot = w[key + "_dot"] = self._themed(tk.Canvas(big, width=d, height=d, highlightthickness=0),
                                                     background="card")
                dot.create_oval(0, 0, d - 1, d - 1, fill=COL_MUTED, outline="", tags="stip")
                dot.pack(side="left", padx=(0, S(7)))
            w[key] = ttk.Label(big, text="", style="Big.TLabel", font=f)
            w[key].pack(side="left")
            w[key + "_name"] = ttk.Label(big, text="", style="Value.TLabel")
            w[key + "_name"].pack(side="left", padx=(S(8), 0), anchor="s", pady=(0, S(3)))

        def line(key, label):
            row = ttk.Frame(fr, style="Inner.TFrame")
            row.pack(fill="x")
            ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
            w[key] = ttk.Label(row, text="", style="Card.TLabel")
            w[key].pack(side="right")
        block("angle", tx("an_name"), "in het focuspunt", first=True)
        self.angle_scale = self._themed(tk.Canvas(fr, height=S(38), highlightthickness=0), background="card")
        self.angle_scale.pack(fill="x", pady=(S(2), 0))
        self.angle_scale.bind("<Configure>", lambda e: self._draw_angle_scale())
        self._angle_vals = (None, None)
        line("angle_avg", "Gemiddeld over de tracking area")
        w["angle_text"] = ttk.Label(fr, text="", style="Card.TLabel", justify="left")
        w["angle_text"].pack(anchor="w", fill="x")
        block("pxm", "Beeldkwaliteit", "in het focuspunt")
        line("pxm_range", "Hele tracking area")
        line("person", "Persoon van 1,80 m")
        block("cover", "Dekking")
        self.split_bar = self._themed(tk.Canvas(fr, height=S(12), highlightthickness=0), background="card")
        self.split_bar.pack(fill="x", pady=(S(2), S(1)))
        self.split_bar.bind("<Configure>", lambda e: self._draw_split())
        self._split_val = None
        w["split"] = ttk.Label(fr, text="", style="Small.TLabel", justify="left")
        w["split"].pack(anchor="w", fill="x")
        self.val_areas = ttk.Frame(fr, style="Inner.TFrame")
        self.val_areas.pack(fill="x")
        self.val_areas.columnconfigure(0, weight=1)
        self._val_area_rows = []
        self._more_open = False
        self.btn_more = ttk.Button(self.values, text="▸ Meer gegevens", style="Soft.TButton", width=0,
                                   command=self.toggle_more)
        self.btn_more.pack(anchor="w", pady=(S(10), S(4)))
        self.val_more = ttk.Frame(self.values, style="Inner.TFrame")

        def wire(x):
            self._val_wheel(x)
            for c in x.winfo_children():
                wire(c)
        wire(fr)
        self._val_wheel(self.btn_more)
        self._val_wheel(self.val_more)

    def toggle_more(self):
        """'Meer gegevens' open of dicht."""
        self._more_open = not self._more_open
        self.btn_more.configure(text="▾ Meer gegevens" if self._more_open else "▸ Meer gegevens")
        if self._more_open:
            self.val_more.pack(fill="x")
        else:
            self.val_more.pack_forget()

    def _draw_angle_scale(self):
        """Schaal 0–90° in de kleuren van de klassen; rondje = focuspunt, streepje = gemiddelde."""
        cv, S = self.angle_scale, self.S
        cv.delete("all")
        m = S(7)
        width = cv.winfo_width() - 2 * m
        if width < 40:
            return
        px = lambda a: m + width * min(90.0, max(0.0, a)) / 90.0
        y0, y1 = S(13), S(21)
        hi = 90.0
        for lo, _name, col in ANGLE_CLASSES:
            cv.create_rectangle(px(lo), y0, px(hi), y1, fill=col, outline="", tags="klasse")
            hi = lo
        for a in (ANGLE_FLAT, ANGLE_STEEP):
            cv.create_text(px(a), y1 + S(2), text="%d" % a, fill=COL_MUTED, font=(FONT_FAMILY, 8), anchor="n")
        aim, avg = self._angle_vals
        if avg is not None:
            cv.create_rectangle(px(avg) - S(1), y0 - S(4), px(avg) + S(1), y1 + S(3), fill=COL_TEXT, outline=COL_CARD,
                                tags="gemiddeld")
        if aim is not None:
            r = S(4)
            cv.create_oval(px(aim) - r, S(6) - r, px(aim) + r, S(6) + r, fill=COL_TEXT, outline="", tags="focus")

    def _draw_split(self):
        """Balk Dekking: goed, matig, slecht, geblokkeerd en niet in beeld, in de kleuren van de heatmap."""
        cv = self.split_bar
        cv.delete("all")
        if self._split_val is not None:
            draw_split_bar(cv, 0, 0, cv.winfo_width(), self.S(10), self._split_val[0], hall=self._split_val[1])

    def _show_value_blocks(self, cam, st):
        """De drie blokken vullen; zonder camera staan ze niet in beeld."""
        fr = self.val_blocks
        if st is None:
            if fr.winfo_manager():
                for x in (fr, self.btn_more, self.val_more):
                    x.pack_forget()
            return
        if not fr.winfo_manager():
            fr.pack(fill="x")
            self.btn_more.pack(anchor="w", pady=(self.S(10), self.S(4)))
            if self._more_open:
                self.val_more.pack(fill="x")
        w = self._val_w

        def put(key, text):
            lb = w[key]
            if str(lb.cget("text")) != text:
                lb.configure(text=text)
        aim = st.get("angle_aim")
        name, col = angle_class(aim) if aim is not None else ("camera kijkt niet omlaag", COL_MUTED)
        w["angle_dot"].itemconfigure("stip", fill=col)
        put("angle", fmt(aim, 1, "°"))
        put("angle_name", name.lower())
        put("angle_avg", fmt(st.get("angle_avg"), 1, "°"))
        put("angle_text", "\n".join(angle_parts(st)))
        if w["angle_text"].cget("text"):
            if not w["angle_text"].winfo_manager():
                w["angle_text"].pack(anchor="w", fill="x", after=w["angle_avg"].master)
        else:
            w["angle_text"].pack_forget()
        if (aim, st.get("angle_avg")) != self._angle_vals:
            self._angle_vals = (aim, st.get("angle_avg"))
            self._draw_angle_scale()
        q = st.get("aim_pxm")
        w["pxm_dot"].itemconfigure("stip", fill=quality_color(q) if q is not None else COL_MUTED)
        put("pxm", "%s px/m" % fmt(q, 0) if q is not None else "–")
        put("pxm_name", quality_name(q).lower() if q is not None else "")
        put("pxm_range", "%s – %s px/m" % (fmt(st.get("pxm_min"), 0), fmt(st.get("pxm_max"), 0)))
        put("person", tx("range_px", fmt(person_px(st.get("pxm_min")), 0), fmt(person_px(st.get("pxm_max")), 0)))
        put("cover", fmt(st.get("coverage"), 1, "%"))
        put("cover_name", "in beeld")
        put("split", split_text(st["split"]))
        if (st["split"], st["hall"]) != self._split_val:
            self._split_val = (st["split"], st["hall"])
            self._draw_split()
        miss = miss_text(st["split"], st["hall"])
        for key, text in (("miss", "%s van de tracking area" % miss if miss else ""),
                          ("tip", HALL_TIP_SHORT if st["hall"] else "")):
            put(key, text)
            if text and not w[key].winfo_manager():
                w[key].pack(side="right")
            elif not text and w[key].winfo_manager():
                w[key].pack_forget()
        areas = st.get("areas", [])
        areas = areas if len(areas) > 1 else []
        while len(self._val_area_rows) < len(areas):
            r = len(self._val_area_rows)
            kl = ttk.Label(self.val_areas, style="Muted.TLabel")
            vl = ttk.Label(self.val_areas, style="Card.TLabel")
            kl.grid(row=r, column=0, sticky="w")
            vl.grid(row=r, column=1, sticky="e")
            self._val_wheel(kl)
            self._val_wheel(vl)
            self._val_area_rows.append((kl, vl))
        for r, (kl, vl) in enumerate(self._val_area_rows):
            if r < len(areas):
                kl.configure(text=pdf_fit(areas[r][0], 9, 150))
                vl.configure(text=fmt(areas[r][1], 1, "%"))
                kl.grid()
                vl.grid()
            else:
                kl.grid_remove()
                vl.grid_remove()
        if areas and not self.val_areas.winfo_manager():
            self.val_areas.pack(fill="x", after=w["split"])
        elif not areas and self.val_areas.winfo_manager():
            self.val_areas.pack_forget()

    def _values_note(self, note):
        """Melding onderin Waarden; neemt geen plek in (geen lege regel, de waarden verspringen niet; v0.033)."""
        lb = self.lbl_total
        if lb.cget("text") == note:
            return
        lb.configure(text=note)
        if note:
            lb.place(relx=0.0, rely=1.0, anchor="sw")
            lb.lift()
        else:
            lb.place_forget()

    def _update_values(self):
        an = self.analysis
        rows, cam, st = [], None, None
        if not self._analysis_usable():
            self._values_note("")
        else:
            if an.grid.coarse:
                note = "Voorlopige waarden (grof raster tijdens slepen) – exact na loslaten."
            else:
                note = "" if an.complete else "Obstakels nog niet helemaal meegerekend – zichtlijn volgt."
            self._values_note(note)
            self._update_multicam_values()
            if self.sel is not None and self.sel < len(self.cameras):
                cam, st = an.cameras[self.sel], an.stats[self.sel]
                rows = camera_more_rows(cam, st, an)
        self._show_value_blocks(cam, st)
        while len(self._val_rows) < len(rows):
            r = len(self._val_rows)
            kl = ttk.Label(self.val_more, text="", style="Muted.TLabel")
            vl = ttk.Label(self.val_more, text="", style="Card.TLabel")
            kl.grid(row=r, column=0, sticky="w")
            vl.grid(row=r, column=1, sticky="w", padx=(10, 0))
            for wdg in (kl, vl):
                self._val_wheel(wdg)
            self._val_rows.append((kl, vl))
        for r, (kl, vl) in enumerate(self._val_rows):
            if r < len(rows):
                if kl.cget("text") != rows[r][0]:
                    kl.configure(text=rows[r][0])
                if vl.cget("text") != rows[r][1]:
                    vl.configure(text=rows[r][1])
                kl.grid()
                vl.grid()
            else:
                kl.grid_remove()
                vl.grid_remove()
        self._wrap_values()

    def _wrap_values(self):
        """Waarden-kolom even breed als het paneel; lange waarden lopen door op een tweede regel.
        Alleen iets doen als de breedte echt veranderd is (scheelt veel herindelen op Windows)."""
        cw = self.val_canvas.winfo_width()
        if cw < 50:
            return
        if not self._val_rows:
            self.val_canvas.itemconfigure(self._val_win, width=cw)
            return
        n = len(self._val_rows)
        if (cw, n) == self._val_cw:
            return
        self._val_cw = (cw, n)
        self._val_w["angle_text"].configure(wraplength=cw - 8)
        self._val_w["split"].configure(wraplength=cw - 8)
        self.val_canvas.itemconfigure(self._val_win, width=cw)
        kw = max(kl.winfo_reqwidth() for kl, _vl in self._val_rows)
        wrap = max(80, cw - kw - 16)
        for _kl, vl in self._val_rows:
            if int(vl.cget("wraplength") or 0) != wrap:
                vl.configure(wraplength=wrap)

    # ------------------------------------------------------------- multicam
    def on_tree_click(self, ev):
        """Klik in de MC-kolom zet een camera in of uit de multicam-groep."""
        if not self.var_multicam.get() or self.tree.identify_region(ev.x, ev.y) != "cell":
            return
        col = self.tree.identify_column(ev.x)
        try:
            cid = self.tree.column(col, "id")
        except tk.TclError:
            return
        row = self.tree.identify_row(ev.y)
        if cid != "mc" or not row:
            return
        idx = int(row)
        if idx < len(self.cameras):
            self.cameras[idx].mc = not self.cameras[idx].mc
            self.refresh_tree()
            self.invalidate("analysis")

    def _sync_multicam_ui(self):
        on = self.var_multicam.get()
        self.tree.configure(displaycolumns=("mc", "lens", "cov") if on else ("lens", "cov"))
        self._fit_tree_cols()
        vals = [lab for key, lab in HEAT_MODES if on or key not in HEAT_MULTICAM]
        self.cmb_heat.configure(values=vals)
        if self.var_heat.get() not in vals:
            self.var_heat.set(HEAT_LABEL["selected"])
        self.nb_vals.tab(TAB_MC, state="normal" if on else "hidden")
        if not on and self.nb_vals.index("current") == TAB_MC:
            self.nb_vals.select(TAB_PROPS)
        self._mc_sig = None
        self._build_legend()

    def on_multicam(self):
        on = self.var_multicam.get()
        self._sync_multicam_ui()
        if on and self.heat_mode() == "selected":
            self.var_heat.set(HEAT_LABEL["shared"])
            self._build_legend()
        self.refresh_tree()
        self.invalidate("analysis")

    def _update_multicam_values(self):
        an = self.analysis
        if not an.multicam:
            return
        heads, rows, totals = multicam_table(an)
        cols = [an.cameras[i].color for i in an.group]
        sig = (tuple(heads), tuple(cols), tuple((lab, tuple(v)) for lab, v in rows), tuple(totals))
        if sig == self._mc_sig:
            return
        self._mc_sig = sig
        fr = self.mc_frame
        for w in fr.winfo_children():
            w.destroy()
        if not heads:
            ttk.Label(fr, text="Vink in de cameralijst (kolom MC) aan welke camera's samenwerken.",
                      style="Muted.TLabel", wraplength=420).grid(row=0, column=0, sticky="w")
            return
        for k, (h, col) in enumerate(zip(heads, cols)):
            ttk.Label(fr, text=h, style="Value.TLabel", foreground=col).grid(row=0, column=k + 1, sticky="w",
                                                                             padx=(8, 0))
        for r, (lab, vals) in enumerate(rows, start=1):
            ttk.Label(fr, text=lab, style="Muted.TLabel").grid(row=r, column=0, sticky="w")
            for k, v in enumerate(vals):
                ttk.Label(fr, text=v, style="Small.TLabel").grid(row=r, column=k + 1, sticky="w", padx=(8, 0))
        tot = ttk.Frame(fr, style="Inner.TFrame")
        tot.grid(row=len(rows) + 1, column=0, columnspan=len(heads) + 1, sticky="ew", pady=(12, 0))
        ttk.Label(tot, text="Groep", style="Head.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 2))
        for k, (lab, v) in enumerate(totals):
            ttk.Label(tot, text=lab, style="Muted.TLabel").grid(row=k + 1, column=0, sticky="w")
            ttk.Label(tot, text=v, style="Value.TLabel").grid(row=k + 1, column=1, sticky="w", padx=(10, 0))

    # ------------------------------------------------------------- obstakels
    def _left_tab(self):
        return ("cam", "obst", "zone", "person", "project", "world")[self.nb_left.index("current")]

    def _on_left_tab(self):
        tab = self._left_tab()
        self.apply_props()
        self.blocks.apply()
        self.areas.apply()
        self.persons.apply()
        for f in (self.cam_props, self.blocks.props, self.areas.props, self.persons.props):
            f.pack_forget()
        if tab in ("obst", "zone", "person"):
            ss = self._shapes(tab)
            ss.props.pack(fill="x")
            self.lbl_props.configure(text=ss.PROPS_TITLE)
            if ss.sel is None and ss.items:
                ss.select(0)
        else:
            self.cam_props.pack(fill="x")
            self.lbl_props.configure(text="Camera")
        self._rail_marks()
        self.blocks.draw()
        self.areas.draw()
        self.persons.draw()
        if tab == "world":
            self.world_refresh()
        else:
            self._draw_world_sel()
        self._draw_person_overlays()

    def _shapes(self, key):
        """Blokken ("obst"), gebieden ("zone") of personen ("person")."""
        return {"obst": self.blocks, "zone": self.areas, "person": self.persons}[key]

    # vormen als lijst/selectie (zoals overal in de App gebruikt)
    @property
    def obstacles(self):
        return self.blocks.items

    @obstacles.setter
    def obstacles(self, items):
        self.blocks.items = items

    @property
    def osel(self):
        return self.blocks.sel

    @osel.setter
    def osel(self, idx):
        self.blocks.sel = idx

    @property
    def zones(self):
        return self.areas.items

    @zones.setter
    def zones(self, items):
        self.areas.items = items

    @property
    def zsel(self):
        return self.areas.sel

    @zsel.setter
    def zsel(self, idx):
        self.areas.sel = idx

    # ------------------------------------------------------------- wereld (v0.030)
    def _build_world(self, tw):
        """Onderdeel Wereld: alles uit de DXF op één plek (bestand, indeling, hoogte & omtrek, verborgen, context)."""
        S = self.S
        # balk Toepassen / Ongedaan: onderaan, alleen zichtbaar als er iets gewijzigd is
        # v0.030.1: de balk houdt altijd zijn plek (leeg zonder wijzigingen), zodat de lijst niet krimpt en je
        # regel niet uit beeld schuift; tekst en knoppen op twee regels, zodat Ongedaan nooit wegvalt
        self.world_bar = ttk.Frame(tw, style="Inner.TFrame")
        self.world_bar.pack(side="bottom", fill="x", pady=(8, 0))
        bar_in = ttk.Frame(self.world_bar, style="Inner.TFrame")
        self.world_bar_in = bar_in
        self.lbl_world_pending = ttk.Label(bar_in, text="", style="Warn.TLabel")
        self.lbl_world_pending.pack(side="top", anchor="w")
        brow2 = ttk.Frame(bar_in, style="Inner.TFrame")
        brow2.pack(side="top", fill="x", pady=(4, 0))
        self.btn_world_apply = ttk.Button(brow2, text="Toepassen", style="Accent.TButton", width=0,
                                          command=self.world_apply)
        self.btn_world_apply.pack(side="right")
        self.btn_world_undo = ttk.Button(brow2, text="Ongedaan", style="Soft.TButton", width=0,
                                         command=self.world_undo)
        self.btn_world_undo.pack(side="right", padx=(0, 6))
        self.root.after_idle(self._size_world_bar)
        # onderste delen eerst (vaste hoogte); de lijst krijgt de ruimte die overblijft
        low = ttk.Frame(tw, style="Inner.TFrame")
        low.pack(side="bottom", fill="x")
        self.world_low = low
        # 1. bestand
        ttk.Label(tw, text="Bestand", style="Value.TLabel").pack(anchor="w")
        self.lbl_world_file = ttk.Label(tw, text="Nog geen DXF geopend.", style="Muted.TLabel",
                                        wraplength=S(LIST_W - 10))
        self.lbl_world_file.pack(anchor="w")
        urow = ttk.Frame(tw, style="Inner.TFrame")
        urow.pack(fill="x", pady=(2, 0))
        ttk.Label(urow, text="DXF-eenheid", style="Muted.TLabel").pack(side="left")
        self.cmb_unit = ttk.Combobox(urow, textvariable=self.var_unit, values=list(DXF_UNITS.keys()),
                                     state="readonly", width=6)
        self.cmb_unit.pack(side="left", padx=(8, 0))
        self.cmb_unit.bind("<<ComboboxSelected>>", lambda e: self.on_unit_change())
        self.lbl_world_solid = ttk.Label(tw, text="", style="Warn.TLabel", wraplength=S(LIST_W - 10), cursor="hand2")
        self.lbl_world_solid.bind("<Button-1>", lambda e: self.world_show_unread())
        self.lbl_world_choice = ttk.Label(tw, text="", style="Warn.TLabel", wraplength=S(LIST_W - 10))
        # 2. indeling
        ttk.Label(tw, text="Indeling", style="Value.TLabel").pack(anchor="w", pady=(10, 0))
        ttk.Label(tw, text="Klik op een Rol om te wisselen, of kies met Aanwijzen in de plattegrond.",
                  style="Muted.TLabel", wraplength=S(LIST_W - 10)).pack(anchor="w")
        self.var_world_filter = tk.StringVar(value="")
        frow = ttk.Frame(tw, style="Inner.TFrame")
        frow.pack(fill="x", pady=(4, 0))
        ttk.Label(frow, text="Zoeken", style="Muted.TLabel").pack(side="left")
        self.ent_world_filter = ttk.Entry(frow, textvariable=self.var_world_filter)
        self.ent_world_filter.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.var_world_filter.trace_add("write", lambda *_a: self.world_fill())
        tf = ttk.Frame(tw, style="Inner.TFrame", height=int(round(26 * self.ui)) * (WORLD_ROWS + 1) + 4)
        tf.pack(fill="both", expand=True, pady=(4, 0))
        tf.pack_propagate(False)                     # minstens WORLD_ROWS regels; is er meer ruimte, dan groeit hij mee
        tv = ttk.Treeview(tf, columns=("role", "n"), show="tree headings", selectmode="extended", height=WORLD_ROWS,
                          style="World.Treeview")
        tv.heading("#0", text="Laag / blok")
        tv.heading("role", text="Rol")
        tv.heading("n", text="Vlakken")
        tv.column("#0", width=S(150), minwidth=40, stretch=False)
        tv.column("role", width=S(70), anchor="center", stretch=False)
        tv.column("n", width=S(64), anchor="e", stretch=False)
        tv.bind("<Configure>", lambda e: self._fit_world_cols(), add="+")
        self._bind_list_drag(tv, column=True)            # kolomrand slepen = paneel breder, de naam krijgt de ruimte
        self._world_tip = None
        tv.bind("<Motion>", self._world_name_tip, add="+")
        tv.bind("<Leave>", lambda e: self._world_name_tip(None), add="+")
        vsb = ttk.Scrollbar(tf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        tv.tag_configure("empty", foreground=COL_DISABLED)
        tv.tag_configure("heat", foreground=KIND_COLOR["floor"])
        tv.tag_configure("obst", foreground=KIND_COLOR["obst"])
        tv.tag_configure("changed", font=(FONT_FAMILY, 9, "bold"))
        tv.bind("<Button-1>", self._world_tree_click, add="+")
        tv.bind("<<TreeviewSelect>>", lambda e: self._world_tree_select())
        tv.bind("<Button-3>", self._world_tree_menu)
        self.world_tree = tv
        brow = ttk.Frame(low, style="Inner.TFrame")
        brow.pack(fill="x", pady=(4, 0))
        self.btn_world_info = ttk.Button(brow, text="Info", style="Soft.TButton", width=0,
                                         command=lambda: self.world_info(self.world_sel[:1]))
        self.btn_world_info.pack(side="left")
        self.btn_world_hide = ttk.Button(brow, text="Verbergen", style="Soft.TButton", width=0,
                                         command=lambda: self.world_hide(self.world_sel, True))
        self.btn_world_hide.pack(side="left", padx=(6, 0))
        self.btn_world_outline = ttk.Button(brow, text="Maak gebied", style="Soft.TButton", width=0,
                                            command=lambda: self.world_outline(self.world_sel))
        self.btn_world_outline.pack(side="left", padx=(6, 0))
        # 3. hoogte & omtrek
        ttk.Label(low, text="Hoogte", style="Value.TLabel").pack(anchor="w", pady=(10, 0))
        hrow = ttk.Frame(low, style="Inner.TFrame")
        hrow.pack(fill="x")
        ttk.Label(hrow, text="Hoogste vloer Z (m)", style="Muted.TLabel").pack(side="left")
        self.var_fmax = tk.StringVar(value="")
        self.ent_fmax = ttk.Entry(hrow, textvariable=self.var_fmax, width=7)
        self.ent_fmax.pack(side="left", padx=(8, 0))
        self.ent_fmax.bind("<Return>", lambda e: self._world_fmax())
        self.ent_fmax.bind("<FocusOut>", lambda e: self._world_fmax())
        self.lbl_fmax = ttk.Label(low, text="", style="Muted.TLabel", wraplength=S(LIST_W - 10))
        self.lbl_fmax.pack(anchor="w")
        # 4. verborgen: alleen in beeld als er iets verborgen is, anders gaat de ruimte naar de lijst (v0.035)
        vbox = self.world_hid_box = ttk.Frame(low, style="Inner.TFrame")
        ttk.Label(vbox, text="Verborgen", style="Value.TLabel").pack(anchor="w", pady=(10, 0))
        vf = ttk.Frame(vbox, style="Inner.TFrame")
        vf.pack(fill="x")
        self.world_hidden = ttk.Treeview(vf, show="tree", selectmode="extended", height=2)
        self.world_hidden.pack(side="left", fill="x", expand=True)
        self.btn_world_show = ttk.Button(vf, text="Tonen", style="Soft.TButton", width=0,
                                         command=self._world_unhide_selected)
        self.btn_world_show.pack(side="right", anchor="n", padx=(6, 0))
        # 5. context
        self.chk_context = ttk.Checkbutton(low, text="Context tonen (zaal, rig, decor)",
                                           variable=self.var_context, style="Card.TCheckbutton",
                                           command=self.on_context)
        self.chk_context.pack(anchor="w", pady=(10, 0))
        self.world_refresh()

    def _size_world_bar(self):
        """Hoogte van de balk Toepassen / Ongedaan vastzetten (na het opbouwen, als de maten bekend zijn)."""
        bar_in = self.world_bar_in
        shown = bar_in.winfo_ismapped()
        if not shown:
            bar_in.pack(fill="x")
        self.world_bar.update_idletasks()
        self.world_bar.configure(height=max(1, bar_in.winfo_reqheight()))
        self.world_bar.pack_propagate(False)
        if not shown and not self.world_changes():
            bar_in.pack_forget()

    def world_layout(self):
        """De indeling zoals in Wereld te zien: met de nog niet toegepaste wijzigingen."""
        return self.world_pending if self.world_pending is not None else self.layout()

    def _world_set(self, layout):
        """Nieuwe (nog niet toegepaste) indeling; gelijk aan de toegepaste = niets meer in afwachting."""
        self.world_pending = None if layout.key() == self.layout().key() else layout
        self.world_refresh()

    def world_changes(self):
        """Aantal laag/blok-wijzigingen t.o.v. de toegepaste indeling (plus hoogste vloer)."""
        if self.world_pending is None:
            return 0
        a, b = self.layout(), self.world_pending
        n = 0
        names = set()
        for lay in (a, b):
            names.update(("L", x) for x in lay.heat_layers + lay.obst_layers)
            names.update(("B", x) for x in lay.heat_blocks + lay.obst_blocks)
        for k, nm in names:
            if a.role(k, nm) != b.role(k, nm):
                n += 1
        n += len(set(a.hidden) ^ set(b.hidden))
        if a.floor_max != b.floor_max:
            n += 1
        return n

    def world_refresh(self):
        """Alles in Wereld bijwerken (na laden, wijzigen of toepassen)."""
        st = self.stage
        sc = self.scene
        if sc is None or st is None:
            self.lbl_world_file.configure(text="Nog geen DXF geopend.")
        else:
            nl = len(st.layer_counts)
            nb = len(st.block_counts)
            self.lbl_world_file.configure(text="%s\n%s lijnen  •  %s vlakken  •  %d %s  •  %d %s%s" % (
                os.path.basename(sc.path), "{:,}".format(sc.nseg).replace(",", "."),
                "{:,}".format(sc.ntri).replace(",", "."), nl, "laag" if nl == 1 else "lagen", nb,
                "blok" if nb == 1 else "blokken", "  •  snelle kopie" if sc.from_cache else ""))
        bad = 0 if sc is None else sum(sc.geo.solid_bad.values())
        if bad:
            self.lbl_world_solid.configure(text=solids_text(bad, sc.geo.solid_n))
            if not self.lbl_world_solid.winfo_manager():
                self.lbl_world_solid.pack(anchor="w", pady=(4, 0), after=self.lbl_world_file)
        else:
            self.lbl_world_solid.pack_forget()
        if st is not None and st.needs_choice and self.world_pending is None:
            self.lbl_world_choice.configure(text="Deze DXF bevat een complete zaal. Zet de lagen of blokken van het "
                                                 "podium op Heatmap en klik Toepassen. Zonder keuze is er geen heatmap.")
            if not self.lbl_world_choice.winfo_ismapped():
                self.lbl_world_choice.pack(anchor="w", pady=(4, 0), after=self.cmb_unit.master)
        else:
            self.lbl_world_choice.pack_forget()
        lay = self.world_layout()
        self.var_fmax.set("" if lay.floor_max is None else fmt(lay.floor_max, 2))
        self.lbl_fmax.configure(text="Leeg = automatisch%s" % ("" if st is None else " (%s m)" % fmt(st.auto_floor_max, 1)))
        self.world_fill()
        hv = self.world_hidden
        hv.delete(*hv.get_children())
        for k, nm in lay.hidden:
            hv.insert("", "end", iid="%s:%s" % (k, nm), text="%s  %s" % ("Laag" if k == "L" else "Blok", nm))
        if not lay.hidden:
            self.world_hid_box.pack_forget()
        elif not self.world_hid_box.winfo_manager():
            self.world_hid_box.pack(fill="x", before=self.chk_context)
        n = self.world_changes()
        if n:
            self.lbl_world_pending.configure(text="%d %s nog niet toegepast" % (n, "wijziging" if n == 1 else
                                                                                "wijzigingen"))
            if not self.world_bar_in.winfo_ismapped():
                self.world_bar_in.pack(fill="x")
        else:
            self.world_bar_in.pack_forget()
        on = ["!disabled"] if st is not None else ["disabled"]
        for b in (self.btn_world_info, self.btn_world_hide, self.btn_world_outline, self.btn_world_show,
                  self.cmb_unit):
            b.state(on)
        self._draw_world_sel()

    def world_show_unread(self):
        """Klik op de melding: de blokken met solids die niet gelezen zijn kiezen, in de lijst en in de tekening."""
        sc = self.scene
        if sc is None or not sc.geo.solid_bad:
            return []
        out = []
        for g, _n in sorted(sc.geo.solid_bad.items(), key=lambda gn: -gn[1]):
            lay, path = sc.geo.groups[g]
            t = ("B", path[-1]) if path else ("L", lay)
            if t not in out:
                out.append(t)
        if self.var_world_filter.get():
            self.var_world_filter.set("")
            self.world_fill()
        self.world_select(out)
        names = ", ".join(n for _k, n in out[:4]) + (" en nog %d" % (len(out) - 4) if len(out) > 4 else "")
        self.status("Blauw = niet gelezen: %s. Mis je iets? Teken het zelf met + Gebied of + Blok." % names)
        return out

    def world_fill(self):
        """Lijst Laag / blok opnieuw vullen (zoekterm, rol, aantal vlakken). De lijst blijft op dezelfde plek staan
        (v0.030.1: na een rolwissel sprong hij naar boven en was je regel weg)."""
        tv = self.world_tree
        st = self.stage
        sel = set(self.world_sel)
        lay = self.world_layout()
        fkey = (id(st), lay.key(), self.layout().key(), self.var_world_filter.get().strip().lower(), THEME_KEY[0])
        if fkey == getattr(self, "_world_fill_key", None) and tv.get_children():
            ids = [i for i in ("%s:%s" % t for t in sel) if tv.exists(i)]   # alleen de selectie bijwerken
            if set(tv.selection()) != set(ids):
                self._world_tree_quiet = True
                tv.selection_set(ids)
                self._world_tree_quiet = False
            return                              # v0.030.2: lijst ongewijzigd (Bokkenrijders: duizenden blokken)
        self._world_fill_key = fkey
        top = tv.yview()[0] if tv.get_children() else 0.0
        tv.delete(*tv.get_children())
        if st is None:
            return
        lay = self.world_layout()
        applied = self.layout()
        hidden = set(lay.hidden)
        flt = self.var_world_filter.get().strip().lower()
        for kind, title, counts in (("L", "Lagen", st.layer_counts), ("B", "Blokken", st.block_counts)):
            tv.insert("", "end", iid=kind, text=title, open=True)
            for name, (_ns, nt) in sorted(counts.items(), key=lambda kv: (kv[1][1] == 0, kv[0].lower())):
                if (kind, name) in hidden or (flt and flt not in name.lower()):
                    continue
                role = lay.role(kind, name)
                tags = ["empty"] if nt == 0 else ([role] if role else [])
                if role != applied.role(kind, name):
                    tags.append("changed")
                iid = "%s:%s" % (kind, name)
                tv.insert(kind, "end", iid=iid, text=name, tags=tuple(tags),
                          values=(ROLE_LABEL[role], "{:,}".format(nt).replace(",", ".") if nt else "0"))
        keep = [i for i in ("%s:%s" % t for t in sel) if tv.exists(i)]
        if keep:
            self._world_tree_quiet = True
            tv.selection_set(keep)
            self._world_tree_quiet = False
        tv.update_idletasks()
        tv.yview_moveto(top)
        if keep and not tv.bbox(keep[-1]):
            tv.see(keep[-1])

    def _fit_world_cols(self):
        """Rol en Vlakken precies zo breed als nodig; de naam krijgt de rest (v0.035)."""
        tv = self.world_tree
        w = tv.winfo_width()
        if w < 40:
            return
        fb = tkfont.Font(root=tv, font=(FONT_FAMILY, 9, "bold"))
        fn = tkfont.Font(root=tv, font=(FONT_FAMILY, 10))
        pad = int(round(14 * self.ui))
        role = max([fb.measure("Rol")] + [max(fb.measure(x), fn.measure(x)) for x in ROLE_LABEL.values()]) + pad
        n = max(fb.measure("Vlakken"), fn.measure("99.999")) + pad
        for c, v in (("role", role), ("n", n), ("#0", max(int(round(40 * self.ui)), w - role - n - 2))):
            if int(tv.column(c, "width")) != v:
                tv.column(c, width=v)

    def _world_name_tip(self, ev):
        """Hele naam als tooltip zodra hij niet in de kolom past (v0.035)."""
        tv = self.world_tree
        row = None
        if ev is not None and tv.identify_region(ev.x, ev.y) == "tree":
            iid = tv.identify_row(ev.y)
            box = tv.bbox(iid, "#0") if iid and ":" in iid else ""
            if box:
                font = tkfont.Font(root=tv, font=(FONT_FAMILY, 10))
                if font.measure(tv.item(iid, "text")) + int(round(36 * self.ui)) > box[2]:
                    row = iid
        if row == self._world_tip:
            return
        self._world_tip = row
        tv._tip_text = tv.item(row, "text") if row else ""
        self._widget_tip(tv, row is not None, tv.bbox(row, "#0") if row else None)

    def _world_target(self, iid):
        if not iid or ":" not in iid:
            return None
        k, nm = iid.split(":", 1)
        return (k, nm)

    def _world_tree_click(self, ev):
        """Klik in de kolom Rol: Heatmap → Obstakel → — → Heatmap."""
        tv = self.world_tree
        row = tv.identify_row(ev.y)
        t = self._world_target(row)
        if t is None or tv.identify_region(ev.x, ev.y) != "cell":
            return
        try:
            cid = tv.column(tv.identify_column(ev.x), "id")
        except tk.TclError:
            return
        if cid != "role":
            return
        lay = self.world_layout()
        nxt = {None: "heat", "heat": "obst", "obst": None}[lay.role(*t)]
        targets = self.world_sel if t in self.world_sel and len(self.world_sel) > 1 else [t]
        self.world_set_role(targets, nxt)
        return "break"

    def _world_tree_select(self):
        if getattr(self, "_world_tree_quiet", False):
            return
        sel = [self._world_target(i) for i in self.world_tree.selection()]
        self.world_sel = [t for t in sel if t is not None]
        self._draw_world_sel()

    def world_select(self, targets, add=False, see=True):
        """Kies lagen/blokken (vanuit Aanwijzen of de lijst); de lijst springt mee."""
        sel = list(self.world_sel) if add else []
        for t in targets:
            if t in sel and add:
                sel.remove(t)
            elif t not in sel:
                sel.append(t)
        self.world_sel = sel
        tv = self.world_tree
        ids = [i for i in ("%s:%s" % t for t in sel) if tv.exists(i)]
        self._world_tree_quiet = True
        tv.selection_set(ids)
        self._world_tree_quiet = False
        if ids and see:
            tv.see(ids[-1])
        self._draw_world_sel()

    def world_set_role(self, targets, role):
        lay = self.world_layout()
        for k, nm in targets:
            lay = lay.with_role(k, nm, role)
        self._world_set(lay)
        self.status("%s → %s. Klik Toepassen in Wereld om door te rekenen." % (
            ", ".join(nm for _k, nm in targets[:3]) + (" …" if len(targets) > 3 else ""), ROLE_LABEL[role]))

    def world_hide(self, targets, hide=True):
        if not targets:
            return
        lay = self.world_layout()
        for k, nm in targets:
            lay = lay.with_hidden(k, nm, hide)
        if hide:
            self.world_sel = [t for t in self.world_sel if t not in targets]
        self._world_set(lay)

    def _world_unhide_selected(self):
        ts = [self._world_target(i) for i in self.world_hidden.selection()]
        self.world_hide([t for t in ts if t is not None], False)

    def _world_fmax(self):
        txt = self.var_fmax.get().strip()
        lay = self.world_layout()
        try:
            fmax = None if not txt else parse_num(txt)
        except ValueError:
            self.status("Hoogste vloer: vul een getal in of laat het leeg.")
            self.var_fmax.set("" if lay.floor_max is None else fmt(lay.floor_max, 2))
            return
        if fmax != lay.floor_max:
            self._world_set(lay.with_floor_max(fmax))

    def world_apply(self):
        """Toepassen: de nieuwe indeling doorrekenen (zonder de DXF opnieuw te lezen)."""
        if self.world_pending is None or self.stage is None or self._loading:
            return
        lay = self.world_pending
        self.apply_props()
        self.blocks.apply()
        self.floor_layers, self.floor_blocks = list(lay.heat_layers), list(lay.heat_blocks)
        self.obst_layers, self.obst_blocks = list(lay.obst_layers), list(lay.obst_blocks)
        self.hidden = list(lay.hidden)
        self.floor_max = lay.floor_max
        self._keep_view = True
        self.load_dxf(self.dxf_path, self.unit, list(self.cameras))

    def world_undo(self):
        self.world_pending = None
        self.world_refresh()
        self.status("Wijzigingen in Wereld ongedaan gemaakt.")

    def world_info(self, targets):
        if not targets or self.scene is None:
            return
        t = targets[0]
        inf = self.scene.info(t)
        lay = self.world_layout()
        lines = ["%s: %s" % ("Laag" if t[0] == "L" else "Blok", t[1]),
                 "Rol: %s%s" % (ROLE_LABEL[lay.role(*t)], "  (nog niet toegepast)"
                                if lay.role(*t) != self.layout().role(*t) else ""),
                 "Lijnen: %s   •   Vlakken: %s" % ("{:,}".format(inf["lines"]).replace(",", "."),
                                                    "{:,}".format(inf["faces"]).replace(",", "."))]
        if inf["bbox"] is not None:
            x0, y0, x1, y1 = inf["bbox"]
            lines.append("Afmeting: %s x %s m (bovenaanzicht)" % (fmt(x1 - x0, 1), fmt(y1 - y0, 1)))
        if t[0] == "B":
            lines.append("Op %s: %s" % ("laag" if len(inf["layers"]) == 1 else "lagen",
                                         ", ".join(inf["layers"][:8]) + (" …" if len(inf["layers"]) > 8 else "")))
        if inf["blocks"]:
            lines.append("%s: %s" % ("Blokken erin/eromheen" if t[0] == "B" else "Blokken op deze laag",
                                      ", ".join(inf["blocks"][:8]) + (" …" if len(inf["blocks"]) > 8 else "")))
        messagebox.showinfo("Info – %s" % APP_NAME, "\n".join(lines), parent=self.root)

    def world_outline(self, targets):
        """Omtrek → gebied: de buitenrand van de lijnen van een of meer lagen/blokken wordt een heatmap-gebied. Meer
        tegelijk (v0.035): wat aansluit wordt samen één gebied, losse eilanden worden aparte gebieden. -> aantal."""
        if not targets or self.stage is None:
            self.status("Kies eerst een laag of blok (in de lijst of met Aanwijzen).")
            return 0
        segs = [self.scene.outline(t) if self.scene is not None else self.stage.preview.get(t, []) for t in targets]
        outs = merged_outlines(segs)
        if self.scene is not None and (not outs or sum(len(g) for g in segs) >= PREVIEW_SEGS):
            # veel kleine lijntjes of geen vlak gevonden: alle lijnen gebruiken en zelf het passende gat zoeken
            more = fitting_outlines([self.scene.outline_all(t) for t in targets])
            if more and (not outs or polygon_area(more[0]) > 1.2 * polygon_area(outs[0])):
                outs = more
        nm = targets[0][1] if len(targets) == 1 else "%d onderdelen" % len(targets)
        if not outs:
            self.status("Geen gebied gemaakt: de lijnen van %s vormen geen vlak." % nm)
            return 0
        made = [self.areas.from_polygon(o, self.areas.drawing_name()) for o in outs]
        if len(made) == 1:
            zn = made[0]
            self.status(("" if self.stage.floor_all_at(zn.x, zn.y) is not None else
                         "Controleer de hoogte: in de tekening ligt hier geen vloer. ") + "Gebied '%s' gemaakt uit de omtrek van %s (%s m², vloer %s m). Typ een naam en druk op Enter." % (
                zn.name, nm, fmt(polygon_area(zn.corners()), 0), fmt(zn.z, 2)))
        else:
            self.status("%d gebieden gemaakt uit de omtrek van %s: de delen liggen los van elkaar." % (len(made), nm))
        return len(made)

    def _world_tree_menu(self, ev):
        row = self.world_tree.identify_row(ev.y)
        t = self._world_target(row)
        if t is None:
            return
        if t not in self.world_sel:
            self.world_select([t])
        self._world_menu(ev.x_root, ev.y_root, list(self.world_sel), from_pick=False)

    def _world_menu(self, x, y, targets, from_pick=True, gid=None):
        """Menu bij rechtsklik (plattegrond of lijst): rol, omtrek, info, verbergen, ander niveau."""
        if not targets:
            return
        m = tk.Menu(self.root, tearoff=0)
        lay = self.world_layout()
        cur = lay.role(*targets[0]) if len(targets) == 1 else "?"
        name = targets[0][1] if len(targets) == 1 else "%d gekozen" % len(targets)
        m.add_command(label="%s: %s" % ("Laag" if targets[0][0] == "L" and len(targets) == 1 else
                                        ("Blok" if len(targets) == 1 else "Selectie"), name), state="disabled")
        m.add_separator()
        for role in ("heat", None, "obst"):
            m.add_command(label=("✓ " if cur == role else "    ") + ROLE_MENU[role],
                          command=lambda r=role: self.world_set_role(targets, r))
        m.add_separator()
        m.add_command(label="Maak gebied van de omtrek", command=lambda: self.world_outline(targets))
        m.add_command(label="Info", command=lambda: self.world_info(targets[:1]))
        m.add_command(label="Verbergen", command=lambda: self.world_hide(targets, True))
        if from_pick and gid is not None and self.scene is not None:
            m.add_separator()
            for lvl, lab in (("outer", "Buitenste blok"), ("inner", "Binnenste blok"), ("layer", "Hele laag")):
                t = self.scene.target(gid, lvl)
                m.add_command(label="%s%s:  %s" % ("✓ " if lvl == self._pick_level else "    ", lab, t[1]),
                              command=lambda lv=lvl, tt=t: self._set_pick_level(lv, tt))
        self._menu = m
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def _set_pick_level(self, level, target):
        self._pick_level = level
        self.world_select([target])
        self.status("Aanwijzen kiest nu: %s." % {"outer": "het buitenste blok", "inner": "het binnenste blok",
                                                 "layer": "de hele laag"}[level])

    # ---- aanwijzen in de plattegrond ----
    def toggle_pick(self):
        if self.mode == "pick":
            self.set_mode(None)
        else:
            self.set_mode("pick")

    def _pick_key(self, ev):
        """Sneltoets A (niet tijdens typen in een veld)."""
        w = ev.widget
        try:
            cls = w.winfo_class()
        except (tk.TclError, AttributeError):
            cls = ""
        if cls in ("Entry", "TEntry", "Text", "TCombobox", "Spinbox", "TSpinbox"):
            return
        if self.stage is not None and self.view_mode() == "top":
            self.toggle_pick()

    def _pick_skip(self):
        hid = set(self.world_layout().hidden) | set(self.layout().hidden)
        if not hid or self.scene is None:
            return None
        groups = self.scene.geo.groups
        cache = {}

        def skip(g):
            v = cache.get(g)
            if v is None:
                lay, path = groups[g]
                v = cache[g] = ("L", lay) in hid or any(("B", b) in hid for b in path)
            return v
        return skip

    def _pick_at(self, sx, sy):
        """(groep, doel) onder het schermpunt, of (None, None)."""
        if self.scene is None or self.stage is None:
            return None, None
        if not self.scene.pick_ready:
            self.status("Aanwijzen wordt voorbereid…")
            self.scene.prepare_pick()
        wx, wy = self.s2w(sx, sy)
        tol = PICK_TOL_PX / max(self.view_s, 1e-9)
        g = self.scene.pick(wx, wy, tol, self._pick_skip())
        if g is None:
            return None, None
        return g, self.scene.target(g, self._pick_level)

    def _pick_motion(self, ev):
        _g, t = self._pick_at(ev.x, ev.y)
        if t != self._pick_hover:
            self._pick_hover = t
            self._draw_pick_hover()
            if t is None:
                self._widget_tip_hide()
            else:
                lay = self.world_layout()
                self._canvas_tip(ev, "%s › %s\n%s" % (t[1], self.scene.target(_g, "layer")[1] if t[0] == "B"
                                                      else "laag", ROLE_LABEL_LONG[lay.role(*t)]))
        elif t is not None:
            self._canvas_tip_move(ev)

    def _pick_click(self, ev, add=False):
        _g, t = self._pick_at(ev.x, ev.y)
        if t is None:
            if not add:
                self.world_select([])
            return
        if self.pick_zone and not add:
            self._finish_pick_area([t])
            return
        self.world_select([t], add=add)
        if self.pick_zone:
            n = len(self.world_sel)
            self.status("%d blok%s gekozen. Shift + klik = erbij of eraf, Enter = maak het gebied.  (Esc = stoppen)" % (
                n, "" if n == 1 else "ken"))
            return
        if self._left_tab() != "world":
            self.show_section(5)
            self._on_left_tab()

    def _pick_menu(self, ev):
        g, t = self._pick_at(ev.x, ev.y)
        if t is None:
            return
        if t not in self.world_sel:
            self.world_select([t])
        self._world_menu(ev.x_root, ev.y_root, list(self.world_sel), from_pick=True, gid=g)

    def _on_right_release(self, ev):
        r3 = getattr(self, "_r3", None)
        if self.mode != "pick" or self.pick_zone or r3 is None or abs(ev.x - r3[0]) + abs(ev.y - r3[1]) > 4:
            return
        self._pick_menu(ev)

    def _pick_leave(self):
        if self._pick_hover is not None:
            self._pick_hover = None
            self._draw_pick_hover()

    def _draw_pick_hover(self):
        cv = self.canvas
        t = self._pick_hover
        key = None if (t is None or self.stage is None or self.mode != "pick") else \
            (t, id(self.stage), round(self.view_s, 6), round(self.view_ox, 2), round(self.view_oy, 2))
        if key is not None and key == self._hover_key and cv.find_withtag("pickhover"):
            cv.tag_raise("pickhover")
            return                                    # staat er al zo (v0.030.1: niet elke ronde opnieuw tekenen)
        cv.delete("pickhover")
        self._hover_key = key
        if key is not None:
            self._draw_target_lines(t, PICK_HOVER, 3, "pickhover")

    def _draw_world_sel(self):
        cv = getattr(self, "canvas", None)
        if cv is None:
            return
        show = (self.stage is not None and self.world_sel and self.view_mode() == "top" and
                (self._left_tab() == "world" or self.mode == "pick"))
        key = None if not show else (tuple(self.world_sel), id(self.stage), round(self.view_s, 6),
                                     round(self.view_ox, 2), round(self.view_oy, 2))
        if key is not None and key == self._sel_key and cv.find_withtag("picksel"):
            cv.tag_raise("picksel")
            cv.tag_raise("pickhover")
            return                                    # zelfde selectie en beeld: niets doen (v0.030.1)
        cv.delete("picksel")
        self._sel_key = key
        if key is None:
            return
        for t in self.world_sel:
            self._draw_target_lines(t, PICK_SEL, 2, "picksel")
        cv.tag_raise("pickhover")

    def _target_chains(self, t):
        """Markering van een laag/blok: de langste HL_MAX_SEGS lijnen van het voorbeeld, aan elkaar gekoppeld tot
        polylijnen (v0.030.1: 2.500 losse canvaslijnen per markering maakten Windows traag). Eén keer per stage."""
        cache = self.stage.__dict__.setdefault("_hl_chains", {})
        ch = cache.get(t)
        if ch is None:
            segs = self.stage.preview.get(t, [])
            if len(segs) > HL_MAX_SEGS:
                segs = sorted(segs, key=lambda sg: -(abs(sg[0] - sg[2]) + abs(sg[1] - sg[3])))[:HL_MAX_SEGS]
            ch = cache[t] = chain_segments([((ax, ay, 0.0), (bx, by, 0.0)) for ax, ay, bx, by in segs], 2)
        return ch

    def _draw_target_lines(self, t, col, width, tag):
        """Markering van een laag/blok over de plattegrond, als zo weinig mogelijk canvas-items."""
        cv = self.canvas
        s, ox, oy = self.view_s, self.view_ox, self.view_oy
        for chain in self._target_chains(t):
            pts = []
            for p in chain:
                pts.append(ox + p[0] * s)
                pts.append(oy - p[1] * s)
            if len(pts) >= 4:
                cv.create_line(*pts, fill=col, width=width, tags=tag)
        cv.tag_raise(tag)

    def _canvas_tip(self, ev, text):
        self._widget_tip_hide()
        tip = tk.Toplevel(self.root)
        tip.wm_overrideredirect(True)
        self._themed(tk.Label(tip, text=text, justify="left", font=(FONT_FAMILY, 9), padx=8, pady=4,
                              borderwidth=1, relief="solid"), background="card2", foreground="text").pack()
        tip.geometry("+%d+%d" % (ev.x_root + 16, ev.y_root + 18))
        self._tip = tip

    def _canvas_tip_move(self, ev):
        if self._tip is not None:
            try:
                self._tip.geometry("+%d+%d" % (ev.x_root + 16, ev.y_root + 18))
            except tk.TclError:
                pass

    def _widget_tip_hide(self):
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None

    def _ask_heat_choice(self):
        if self.stage is not None and self.stage.needs_choice:
            self.show_layers(ask=True)

    def show_layers(self, kind=None, ask=False):
        """DXF-indeling staat sinds v0.030 vast in de zijbalk (Wereld)."""
        if self.stage is None:
            return
        self.show_section(5)
        self._on_left_tab()
        self.world_refresh()

    # ------------------------------------------------------------- instellingen
    def show_settings(self):
        if self._settings_win is not None and self._settings_win.winfo_exists():
            self._settings_win.lift()
            return
        win = tk.Toplevel(self.root)
        self.clicks.watch(win)                     # klikken meten (v0.030)
        self._settings_win = win
        win.title("Instellingen – %s" % APP_NAME)
        self._themed(win, background="bg")
        win.resizable(False, False)
        win.transient(self.root)
        set_window_icon(win)
        outer, inner = self._card(win)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        ttk.Label(inner, text="Instellingen", style="Head.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(inner, text="Gelden voor het hele programma, op deze pc.", style="Muted.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 8))
        var_theme = tk.StringVar(master=win, value=THEME_NAMES[THEME_KEY[0]])
        win._var_theme = var_theme
        ttk.Label(inner, text="Thema (alleen op deze pc)", style="Muted.TLabel").grid(row=7, column=0, sticky="w",
                                                                                     pady=(10, 3))
        ttk.Combobox(inner, textvariable=var_theme, values=[THEME_NAMES["dark"], THEME_NAMES["light"]],
                     state="readonly", width=8).grid(row=7, column=1, sticky="e", padx=(16, 0), pady=(10, 3))
        var_author = tk.StringVar(master=win, value=self.author())
        win._var_author = var_author
        ttk.Label(inner, text="Auteur (voorblad van de PDF)", style="Muted.TLabel").grid(row=8, column=0, sticky="w",
                                                                                       pady=3)
        win._ent_author = ttk.Entry(inner, textvariable=var_author, width=18)
        win._ent_author.grid(row=8, column=1, sticky="e", padx=(16, 0), pady=3)
        about = ttk.Frame(inner, style="Inner.TFrame")
        about.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        ttk.Label(about, text="Over", style="Head.TLabel").pack(anchor="w")
        ttk.Label(about, text="%s %s" % (APP_NAME, VERSION), style="Card.TLabel").pack(anchor="w")
        ttk.Label(about, text=CREDIT, style="Card.TLabel").pack(anchor="w")
        ttk.Label(about, text="github.com/%s/%s" % (GITHUB_USER, GITHUB_REPO), style="Muted.TLabel").pack(anchor="w")
        win._btn_updates = ttk.Button(about, text="Updates…", style="Soft.TButton", compound="left",
                                      image=self._icon("updates", 16), command=self.show_updates)
        win._btn_updates.pack(anchor="w", pady=(8, 0))
        win._about = about
        bf = ttk.Frame(inner, style="Inner.TFrame")
        bf.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(12, 0))

        def save():
            self.settings["author"] = var_author.get().strip()
            save_settings(self.settings)
            win.destroy()
            want = "light" if var_theme.get() == THEME_NAMES["light"] else "dark"
            if want != THEME_KEY[0]:
                self.set_theme(want)

        ttk.Button(bf, text="Opslaan", style="Accent.TButton", command=save).pack(side="right")
        ttk.Button(bf, text="Annuleren", style="Soft.TButton", command=win.destroy).pack(side="right", padx=(0, 8))

    # ------------------------------------------------------------- zichtlijn
    def _occ_schedule(self, delay=250):
        an = self.analysis
        if an is None or an.complete or self.drag is not None:
            return
        if not (self.var_auto.get() or self.sightline.forced) or self._occ_job is not None:
            return
        self._occ_job = self.root.after(1 if self.sightline.busy else delay, self._occ_tick)

    def _occ_tick(self):
        """Rekent ~12 ms aan de zichtlijn en geeft de interface daarna weer de beurt."""
        self._occ_job = None
        an = self.analysis
        if an is None or self.stage is None or self.drag is not None:
            return
        if self._loading or self._hold_bg:   # v0.030.1: pauze tijdens laden/Toepassen (daarna nieuwe analyse)
            self._occ_job = self.root.after(LOAD_PAUSE_MS, self._occ_tick)
            return
        res = self.sightline.step(an, prefer=self.sel)
        if res == "klaar":
            self._draw_occ_status()
        elif res == "nieuw":
            self.invalidate("analysis")
            self._occ_job = self.root.after(5, self._occ_tick)
        else:
            self._draw_occ_status()
            self._occ_job = self.root.after(1, self._occ_tick)

    def calc_occlusion(self):
        self.sightline.forced = True
        self._occ_schedule(delay=1)
        self._draw_occ_status()

    def on_auto_toggle(self):
        self.settings["auto_occlusion"] = bool(self.var_auto.get())
        save_settings(self.settings)
        self._occ_schedule(delay=1)
        self._draw_occ_status()

    def finish_occlusion(self):
        """Ontbrekende zichtlijnen nu direct uitrekenen (voor de PDF)."""
        an = self.analysis
        if an is None or an.complete:
            return
        self.root.configure(cursor="watch")
        self.status("Zichtlijn berekenen…")
        self.root.update_idletasks()
        while True:
            did = self.sightline.finish(self.analysis)
            self.invalidate("analysis")
            self.render_now()
            an = self.analysis
            if not did or an is None or an.complete or an.grid.coarse:
                break
        self.root.configure(cursor="")

    def _draw_occ_status(self):
        """Stand van de zichtlijn in de statusbalk (sinds v0.027.1 niet meer op de tekening)."""
        st = None if self.stage is None else self.sightline.status(self.analysis, self.drag is not None,
                                                                    self.var_auto.get())
        if st is None:
            self.lbl_occ.configure(text="")
            return
        text, kind = st
        col = {"ok": COL_MUTED, "bezig": COL_TEXT, "fout": THEME["warn"]}[kind]
        self.lbl_occ.configure(text=text.replace("Zichtlijn met obstakels: ", "Zichtlijn: "), foreground=col)

    # ------------------------------------------------------------- PDF
    def author(self):
        """Auteur op het voorblad (Instellingen; standaard de maker van het programma)."""
        a = self.settings.get("author")
        return DEFAULT_AUTHOR if a is None else str(a)

    def export_pdf(self):
        """Venster 'PDF exporteren': samenvatting van de projectgegevens + vinkjes per onderdeel (per project
        onthouden). Exporteren vraagt daarna de bestandsnaam (run_export_pdf)."""
        if self.stage is None or self.analysis is None:
            return
        if not self.cameras:
            messagebox.showinfo(APP_NAME, "Voeg eerst minimaal één camera toe.")
            return
        if self._export_win is not None and self._export_win.winfo_exists():
            self._export_win.lift()
            return
        win = tk.Toplevel(self.root)
        self.clicks.watch(win)                     # klikken meten (v0.030)
        self._export_win = win
        win.title("PDF exporteren – %s" % APP_NAME)
        self._themed(win, background="bg")
        win.resizable(False, False)
        win.transient(self.root)
        set_window_icon(win)
        outer, inner = self._card(win)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        ttk.Label(inner, text="PDF exporteren", style="Head.TLabel").pack(anchor="w")
        info = self.project_info()
        show = self.var_project.get().strip() or tx("pdf_doc")
        win._lbl_sum = ttk.Label(inner, text="%s  •  %s" % (show, pdf_head_line(info)), style="Value.TLabel",
                                 wraplength=self.S(560))
        win._lbl_sum.pack(anchor="w", pady=(6, 0))
        row = ttk.Frame(inner, style="Inner.TFrame")
        row.pack(fill="x", pady=(2, 8))
        ttk.Label(row, text="Show, venue, klant, revisie en opmerking: aanpassen in Project.",
                  style="Muted.TLabel").pack(side="left")
        win._btn_project = ttk.Button(row, text="Project", style="Compact.TButton", width=0,
                                      command=lambda: (win.destroy(), self.show_section(4)))
        win._btn_project.pack(side="right", padx=(8, 0))
        ttk.Label(inner, text="Altijd: voorblad en overzicht. Verder:", style="Muted.TLabel").pack(anchor="w")
        win._vars = {}
        win._chks = {}
        has = {"multicam": bool(self.var_multicam.get()) and len(self.analysis.group) > 0,
               "persons": bool(self.persons.items)}
        for key, lab in PDF_PARTS:
            v = tk.BooleanVar(master=win, value=self.pdf_parts.get(key, True))
            win._vars[key] = v
            note = {"multicam": "  (multicam staat uit)", "persons": "  (geen personen)"}.get(key, "") \
                if not has.get(key, True) else ""
            c = ttk.Checkbutton(inner, text=lab + note, variable=v, style="Card.TCheckbutton")
            c.pack(anchor="w", pady=1)
            if not has.get(key, True):
                c.state(["disabled"])
            win._chks[key] = c
        bf = ttk.Frame(inner, style="Inner.TFrame")
        bf.pack(fill="x", pady=(12, 0))

        def go():
            self.pdf_parts = pdf_parts({k: v.get() for k, v in win._vars.items()})
            win.destroy()
            self.run_export_pdf()

        win._btn_go = ttk.Button(bf, text="Exporteren…", style="Accent.TButton", command=go)
        win._btn_go.pack(side="right")
        ttk.Button(bf, text="Annuleren", style="Soft.TButton", command=win.destroy).pack(side="right", padx=(0, 8))
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Return>", lambda e: go())
        win._go = go

    def run_export_pdf(self):
        """Bestandsnaam vragen en het PDF-pakket maken (met de onderdelen uit self.pdf_parts)."""
        if self.stage is None or self.analysis is None:
            return
        self.apply_props()
        self.blocks.apply()
        self.invalidate("analysis")
        self.render_now()
        if not self.cameras:
            messagebox.showinfo(APP_NAME, "Voeg eerst minimaal één camera toe.")
            return
        self.finish_occlusion()
        project = self.var_project.get().strip()
        info = self.project_info()
        path = filedialog.asksaveasfilename(title="PDF exporteren", defaultextension=".pdf",
                                            initialdir=self.settings.get("last_dir", ""),
                                            initialfile=pdf_file_name(project, info["revision"]),
                                            filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        self.root.configure(cursor="watch")
        self.status("PDF maken…")
        self.root.update_idletasks()
        try:
            self.areas.apply()
            self.persons.apply()
            persons = [(p, self.person_floor(p)[0]) for p in self.persons.items]
            occ = self._person_occ() if persons else None
            self._pdf_pages = export_pdf(path, project, self.stage, self.analysis, self.var_context.get(),
                                         self.zones if self.var_zones_pdf.get() else (), info, self.pdf_parts,
                                         persons, self.author(), occ)
        except OSError as exc:
            self.root.configure(cursor="")
            messagebox.showerror(APP_NAME, "PDF opslaan mislukt:\n%s\n\nIs het bestand nog open in een PDF-lezer?"
                                 % exc)
            return
        self.root.configure(cursor="")
        self.status("PDF opgeslagen: %s" % path)
        if sys.platform.startswith("win"):
            try:
                os.startfile(path)
            except OSError:
                pass

    # ------------------------------------------------------------- auto-update
    def fetch_latest(self, on_done):
        """Haalt version.json op GitHub op (achtergrond) en roept on_done(versie, fout) aan."""
        run_in_background(self.root, lambda report: fetch_latest_version(),
                          lambda v, err: on_done(v, None if err is None else (str(err) or err.__class__.__name__)),
                          interval=300, log_errors=False)

    def _start_update_check(self):
        def done(latest, _err):
            self._latest_version = latest
            if not latest or version_tuple(latest) <= version_tuple(VERSION):
                return
            if not getattr(sys, "frozen", False):
                self.status("Nieuwe versie beschikbaar: %s (Instellingen > Updates; auto-update werkt alleen in de exe)."
                            % latest)
                return
            if messagebox.askyesno(APP_NAME, "Er is een nieuwe versie beschikbaar: %s\n(nu: %s)\n\n"
                                             "Nu downloaden en installeren?" % (latest, VERSION)):
                self._download_update()
        self.fetch_latest(done)

    def show_updates(self):
        if self._updates_win is not None and self._updates_win.winfo_exists():
            self._updates_win.lift()
            return
        win = tk.Toplevel(self.root)
        self.clicks.watch(win)                     # klikken meten (v0.030)
        self._updates_win = win
        win.title("Updates – %s" % APP_NAME)
        self._themed(win, background="bg")
        win.resizable(False, False)
        win.transient(self.root)
        set_window_icon(win)
        outer, inner = self._card(win)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        ttk.Label(inner, text="Updates", style="Head.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        var_latest = tk.StringVar(master=win, value="controleren…")
        var_state = tk.StringVar(master=win, value="")
        var_cur = tk.StringVar(master=win, value=VERSION)
        win._vars = (var_cur, var_latest, var_state)      # referenties vasthouden
        rows = [("Geïnstalleerde versie", var_cur),
                ("Nieuwste op GitHub", var_latest),
                ("Status", var_state)]
        for r, (lab, var) in enumerate(rows, start=1):
            ttk.Label(inner, text=lab, style="Muted.TLabel").grid(row=r, column=0, sticky="w", pady=2)
            ttk.Label(inner, textvariable=var, style="Value.TLabel").grid(row=r, column=1, sticky="w",
                                                                         padx=(16, 0), pady=2)
        ttk.Label(inner, text="Bron: github.com/%s/%s" % (GITHUB_USER, GITHUB_REPO),
                  style="Muted.TLabel").grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))
        bf = ttk.Frame(inner, style="Inner.TFrame")
        bf.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        btn_check = ttk.Button(bf, text="Opnieuw controleren", style="Soft.TButton")
        btn_check.pack(side="left")
        btn_update = ttk.Button(bf, text="Nu bijwerken", style="Accent.TButton",
                                command=lambda: (win.destroy(), self._download_update()))
        btn_update.pack(side="left", padx=(8, 0))
        btn_update.state(["disabled"])

        def done(latest, err):
            if not win.winfo_exists():
                return
            btn_check.state(["!disabled"])
            self._latest_version = latest
            if err or not latest:
                var_latest.set("onbekend")
                var_state.set("Kon GitHub niet bereiken.")
                return
            var_latest.set(latest)
            if version_tuple(latest) > version_tuple(VERSION):
                if getattr(sys, "frozen", False):
                    var_state.set("Nieuwe versie beschikbaar.")
                    btn_update.state(["!disabled"])
                else:
                    var_state.set("Nieuwe versie (bijwerken kan alleen in de exe).")
            else:
                var_state.set("Je hebt de nieuwste versie.")

        def check():
            btn_check.state(["disabled"])
            btn_update.state(["disabled"])
            var_latest.set("controleren…")
            var_state.set("")
            self.fetch_latest(done)

        btn_check.configure(command=check)
        check()

    def _download_update(self):
        target = os.path.join(tempfile.gettempdir(), "%s-Setup.exe" % APP_ID)
        self.progress.pack(side="left", padx=(0, 12), before=self.lbl_status)

        def progress(frac):
            self.progress["value"] = frac * 100
            self.status("Update downloaden… %d%%" % int(frac * 100))

        def done(_result, err):
            self.progress.pack_forget()
            if err is not None:
                messagebox.showerror(APP_NAME, "Update downloaden mislukt:\n%s" % err)
                self.status("Update mislukt.")
                return
            try:
                if sys.platform.startswith("win"):
                    os.startfile(target)          # ShellExecute: toont UAC-vraag (installer vraagt admin)
                else:
                    subprocess.Popen([target], close_fds=True)
            except OSError as exc:
                messagebox.showerror(APP_NAME, "Installer starten mislukt:\n%s" % exc)
                return
            self.root.destroy()

        run_in_background(self.root, lambda report: download_file(SETUP_URL, target, report), done, progress,
                          interval=200)

    def on_close(self):
        if not self._confirm_discard():
            return
        save_settings(self.settings)
        self.root.destroy()

    # ------------------------------------------------------------- ongedaan maken (v0.031)
    def hist_state(self):
        """Projectstand als tekst: alles wat in het project staat, zonder weergave (zoom, aanzicht, heatmapmodus,
        context, selectie) en zonder instellingen."""
        lay = self.layout()
        pend = self.world_pending
        d = {"project": self.var_project.get(), "info": self.project_info(), "pdf_parts": self.pdf_parts,
             "zones_pdf": bool(self.var_zones_pdf.get()), "target": self.var_target.get(), "res": self.var_res.get(),
             "multicam": bool(self.var_multicam.get()), "unit": self.unit,
             "quality": None if self.own_quality is None else list(self.own_quality), "fm_origin": list(FM_ORIGIN[0]),
             "cameras": [c.to_dict() for c in self.cameras], "obstacles": [o.to_dict() for o in self.obstacles],
             "zones": [z.to_dict() for z in self.zones], "persons": [p.to_dict() for p in self.persons.items],
             "layout": [lay.heat_layers, lay.heat_blocks, lay.obst_layers, lay.obst_blocks,
                        [list(h) for h in lay.hidden], lay.floor_max],
             "pending": None if pend is None else [pend.heat_layers, pend.heat_blocks, pend.obst_layers,
                                                   pend.obst_blocks, [list(h) for h in pend.hidden], pend.floor_max]}
        return json.dumps(d, sort_keys=True, ensure_ascii=False, default=str)

    def _hist_soon(self, force=False):
        if force:
            self._hist_force = True
        if self._hist_job is None:
            try:
                self._hist_job = self.root.after_idle(self._hist_check)
            except tk.TclError:
                self._hist_job = None

    def _hist_key(self, ev):
        if ev.keysym in ("Return", "KP_Enter", "Tab"):
            self._hist_soon(force=True)
        elif ev.keysym not in ("Control_L", "Control_R", "Shift_L", "Shift_R", "Alt_L", "Alt_R"):
            self._hist_soon()

    def _focus_class(self):
        try:
            f = self.root.focus_get()
        except (KeyError, tk.TclError):
            return ""
        try:
            return f.winfo_class() if f is not None else ""
        except tk.TclError:
            return ""

    def _hist_check(self, force=False):
        """Is het project veranderd sinds de laatste stap? Dan een stap erbij (met een leesbaar label)."""
        self._hist_job = None
        force = force or self._hist_force
        self._hist_force = False
        if self.stage is None or self._loading or self._hist_restoring or self.history.cur is None:
            return
        if self._lens_win is not None:
            return                            # Lenzen vergelijken: een voorbeeld is geen stap (v0.035)
        if self.drag is not None or (self.mode == "draw_poly" and self._poly_pts):
            return                            # slepen/tekenen: pas bij loslaten één stap
        if not force and self._focus_class() in TEXT_CLASSES:
            return                            # typen in een veld: pas bij Enter/verlaten
        st = self.hist_state()
        if st == self.history.cur:
            return
        label, merge, _sel = hist_label(self.history.cur, st)
        self.history.record(label, st, merge)
        self._hist_ui()

    def _hist_ui(self):
        """Knoppen ↶ ↷, hun tooltips en de ster in de titel bijwerken."""
        h = self.history
        for b, ok, lab, word, keys in ((self.btn_undo, h.can_undo, h.label_undo, "Ongedaan maken", "Ctrl+Z"),
                                       (self.btn_redo, h.can_redo, h.label_redo, "Opnieuw", "Ctrl+Y")):
            b.state(["!disabled"] if ok else ["disabled"])
            b._tip_text = "%s: %s (%s)" % (word, lab, keys) if ok else "%s (%s): niets" % (word, keys)
        title = "%s%s %s" % ("● " if h.dirty else "", APP_NAME, VERSION)
        if str(self.root.title()) != title:
            self.root.title(title)

    def _hist_focus_in(self, ev):
        w = ev.widget
        try:
            if w.winfo_class() in ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox"):
                w._focus_val = w.get()        # Ctrl+Z in dit veld zet deze waarde terug
        except (tk.TclError, AttributeError):
            pass

    def _key_undo(self, ev):
        w = ev.widget
        try:
            cls = w.winfo_class()
        except (tk.TclError, AttributeError):
            cls = ""
        if cls == "Text":
            return None                       # het tekstvak doet zijn eigen ongedaan maken
        if cls in TEXT_CLASSES:
            old = getattr(w, "_focus_val", None)
            try:
                if old is not None and w.get() != old:
                    w.delete(0, "end")
                    w.insert(0, old)
            except tk.TclError:
                pass
            return "break"                    # in een veld: alleen dat veld terug (Q10)
        self.undo()
        return "break"

    def _key_redo(self, ev):
        try:
            cls = ev.widget.winfo_class()
        except (tk.TclError, AttributeError):
            cls = ""
        if cls in TEXT_CLASSES:
            return None if cls == "Text" else "break"
        self.redo()
        return "break"

    def undo(self):
        if self.drag is not None:             # Q11: tijdens slepen eerst het slepen afbreken (terug naar vóór)
            self.drag = None
            self.canvas.delete("rubber")
            if self.history.cur is not None and self.hist_state() != self.history.cur:
                self._hist_apply(self.history.cur, "slepen afgebroken")
            self.status("Slepen afgebroken.")
            return
        if self.mode is not None and self.mode != "pick" and self.mode.startswith(("draw", "place", "aim")):
            self._escape()                    # Q11: lopend tekenen/plaatsen eerst afbreken
            self.status("Tekenen afgebroken.")
            return
        if self._loading:
            return
        self._hist_check(force=True)          # een nog niet vastgelegde wijziging eerst als stap
        r = self.history.undo()
        if r is None:
            self.status("Niets om ongedaan te maken.")
            return
        label, state = r
        self._hist_apply(state, label)
        self.status("Ongedaan gemaakt: %s  •  Ctrl+Y = opnieuw" % label)

    def redo(self):
        if self._loading:
            return
        r = self.history.redo()
        if r is None:
            self.status("Niets om opnieuw te doen.")
            return
        label, state = r
        self._hist_apply(state, label)
        self.status("Opnieuw: %s" % label)

    def _hist_apply(self, state, label):
        """Een stand terugzetten (ongedaan maken / opnieuw). Kiest daarna het object dat veranderde."""
        before = self.hist_state()
        d = json.loads(state)
        _l, _m, sel = hist_label(before, state)
        self._hist_restoring = True
        try:
            self.var_project.set(d["project"])
            self.set_project_info(d["info"], d["pdf_parts"])
            self.set_own_quality(d["quality"])
            FM_ORIGIN[0] = valid_origin(d["fm_origin"])
            self.var_zones_pdf.set(d["zones_pdf"])
            self.var_target.set(d["target"])
            self.var_res.set(d["res"])
            mc = bool(d["multicam"])
            mc_changed = bool(self.var_multicam.get()) != mc
            self.var_multicam.set(mc)
            self.cameras = [Camera.from_dict(c) for c in d["cameras"]]
            self.obstacles = [Obstacle.from_dict(o) for o in d["obstacles"]]
            self.zones = [HeatZone.from_dict(z) for z in d["zones"]]
            self.persons.items = [Person.from_dict(p) for p in d["persons"]]
            for lst, attr in ((self.cameras, "sel"), (self.obstacles, "osel"), (self.zones, "zsel")):
                v = getattr(self, attr)
                setattr(self, attr, None if not lst else (min(v, len(lst) - 1) if v is not None else None))
            if self.persons.sel is not None:
                self.persons.sel = min(self.persons.sel, len(self.persons.items) - 1) if self.persons.items else None
            hl, hb, ol, ob, hid, fmax = d["layout"]
            new_lay = Layout(hl, hb, ol, ob, [tuple(h) for h in hid], fmax)
            need_load = new_lay.key() != self.layout().key() or d["unit"] != self.unit
            self.floor_layers, self.floor_blocks = list(new_lay.heat_layers), list(new_lay.heat_blocks)
            self.obst_layers, self.obst_blocks = list(new_lay.obst_layers), list(new_lay.obst_blocks)
            self.hidden = list(new_lay.hidden)
            self.floor_max = new_lay.floor_max
            p = d["pending"]
            self.world_pending = None if p is None else Layout(p[0], p[1], p[2], p[3], [tuple(h) for h in p[4]],
                                                               p[5])
            if mc_changed:
                self._sync_multicam_ui()
            self.refresh_tree()
            self.blocks.refresh()
            self.blocks.load()
            self.areas.refresh()
            self.areas.load()
            self.persons.refresh()
            self.persons.load()
            if sel is not None and sel[0] == "cam" and sel[1] is not None and 0 <= sel[1] < len(self.cameras):
                self.sel = sel[1]
            if self.sel is not None or self.cameras:
                self.select(self.sel if self.sel is not None else 0)
            self.invalidate("analysis", "cameras", "heat")
            if need_load and self.dxf_path:
                self._keep_view = True
                self.load_dxf(self.dxf_path, d["unit"], list(self.cameras))
            self.world_refresh()
            if sel is not None:                         # het onderdeel tonen dat terugging (Q8)
                sec = {"cam": 0, "obst": 1, "zone": 2, "person": 3, "project": 4, "world": 5}[sel[0]]
                if sel[1] is not None and sel[1] >= 0:
                    if sel[0] == "obst" and sel[1] < len(self.obstacles):
                        self.osel = sel[1]
                        self.blocks.refresh()
                        self.blocks.load()
                    elif sel[0] == "zone" and sel[1] < len(self.zones):
                        self.zsel = sel[1]
                        self.areas.refresh()
                        self.areas.load()
                    elif sel[0] == "person" and sel[1] < len(self.persons.items):
                        self.persons.sel = sel[1]
                        self.persons.refresh()
                        self.persons.load()
                if self._left_tab() != SECTIONS[sec][1]:
                    self.show_section(sec)
                    self._on_left_tab()
        finally:
            self._hist_restoring = False
        actual = self.hist_state()
        if actual != state:                   # kleine afronding: de echte stand geldt (geen extra stap)
            self.history.cur = actual
        self._hist_ui()

    def _confirm_discard(self):
        """Niet opgeslagen wijzigingen? Vragen: Opslaan / Niet opslaan / Annuleren. True = doorgaan."""
        self._hist_check(force=True)
        if not self.history.dirty:
            return True
        name = self.var_project.get().strip() or "dit project"
        ans = messagebox.askyesnocancel(APP_NAME, "Wijzigingen in '%s' opslaan?" % name, parent=self.root)
        if ans is None:
            return False
        if ans:
            self.save_project()
            return not self.history.dirty
        return True


# ===========================================================================
#  ZELFTEST (zelftest snel/gericht/volledig.bat: … --zelftest <project.fmls> --uit <map> --soort <soort>)
# ===========================================================================
# Follow-Me-controle met de Disney-testcase (19-12-2026): camera A (6 mm, ondersteboven) met 3 targets,
# camera B (4 mm, rechtop) met 2 punten; pixelposities zoals gemeten in de schermafbeeldingen.
SELFTEST_FM = [
    ("A 6 mm ondersteboven", (-5.97, 2.38, 21.58, -36.23, -4.41, -8.82, 48.87, True, True), "6 mm",
     [((-4.49, 22.36, 2.96), (494.0, 506.5)), ((-0.20, 23.18, 2.80), (701.5, 476.0)), ((3.69, 22.43, 2.95), (895.0, 484.0))],
     (1280.0, 720.0, 0.0, 21.0), 25.0),
    ("B 4 mm rechtop", (-6.16, -9.38, 20.93, -50.91, -9.84, -9.66, 67.8, False, False), "4 mm",
     [((-1.87, 0.0, 1.10), (761.3, 705.8)), ((-1.87, 0.0, 0.0), (753.3, 730.5))],
     (1577.0, 868.0, 3.0, 21.0), 20.0),
]


def selftest_fm():
    """Follow-Me-omrekening tegen de gemeten targets -> [(naam, ok, info)]."""
    out = []
    for name, (x, y, z, rx, ry, rz, hfov, mirror, flip), lens, targets, (sw, sh, ox, oy), tol in SELFTEST_FM:
        res = fm_import(x, y, z, rx, ry, rz, hfov, mirror, flip)
        cam = Camera("t", res["lens"], res["x"], res["y"], res["z"], res["pan"], res["tilt"], res["roll"], flip=res["flip"])
        pc = PosedCamera(cam, (1920, 1080))
        err = 0.0
        for w, (px, py) in targets:
            q = pc.project(*w)
            if q is None:
                err = 1e9
                break
            err = max(err, math.hypot(ox + q[0] / 3840.0 * sw - px, oy + q[1] / 2160.0 * sh - py))
        out.append(("Follow-Me %s: lens + targets" % name, res["lens"] == lens and err <= tol,
                    "lens %s, grootste afwijking %.1f px (grens %.0f)" % (res["lens"], err, tol)))
    return out


def button_text_need(w, style=None):
    """Breedte die de tekst van een knop nodig heeft: tekst + de opvulling links en rechts van zijn stijl."""
    style = style or ttk.Style(w)
    name = w.cget("style") or w.winfo_class()
    f = tkfont.Font(root=w, font=style.lookup(name, "font") or style.lookup("TButton", "font") or "TkDefaultFont")
    nums = [int(v) for v in re.findall(r"\d+", str(style.lookup(name, "padding") or ""))] or [0]
    lr = nums[0] + (nums[2] if len(nums) > 2 else nums[0])
    return f.measure(str(w.cget("text"))) + lr + 2


def clipped_widgets(top, scroll_areas=()):
    """Afgesneden tekst in een venster -> lijst met beschrijvingen (leeg = alles past). Controleert knoppen, labels en
    vinkjes (tekst past), lijsten (kolommen passen en kolomkoppen zijn leesbaar) en of iets rechts of onder buiten het
    venster valt. v0.026: het venster 'Omtrek uit DXF' viel bij 125 % rechts af.
    scroll_areas: delen die zelf scrollen (linkerkolom); wat daarin onder de rand valt telt niet als 'buiten'."""
    style = ttk.Style(top)
    x_end = top.winfo_rootx() + top.winfo_width()
    y_end = top.winfo_rooty() + top.winfo_height()
    fonts = {}

    def font_of(w, cls):
        name = (w.cget("style") or cls) if cls != "Treeview" else "Heading"
        f = style.lookup(name, "font") or style.lookup(cls, "font") or "TkDefaultFont"
        if f not in fonts:
            fonts[f] = tkfont.Font(root=top, font=f)
        return fonts[f]

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    inside = set()
    for area in scroll_areas:
        inside.update(str(c) for c in walk(area))
    out = []
    for w in walk(top):
        cls = w.winfo_class()
        if cls not in ("TButton", "TCheckbutton", "TLabel", "Treeview") or not w.winfo_ismapped():
            continue
        if w.winfo_toplevel() is not top:
            continue
        name = str(w.cget("text"))[:30] if cls != "Treeview" else "lijst"
        x0, y0 = w.winfo_rootx(), w.winfo_rooty()
        if x0 + w.winfo_width() > x_end + 1 or (y0 + w.winfo_height() > y_end + 1 and str(w) not in inside):
            out.append("buiten het venster: %s '%s'" % (cls, name))
        if cls in ("TLabel", "TCheckbutton"):
            need = w.winfo_reqwidth()
        elif cls == "TButton":
            need = button_text_need(w, style)
        else:
            show = str(w.cget("show"))
            cols = list(w.cget("displaycolumns"))
            if cols in (["#all"], ("#all",)) or "#all" in cols:
                cols = list(w.cget("columns"))
            cols = (["#0"] if "tree" in show else []) + cols
            need = sum(int(w.column(c, "width")) for c in cols)
            if "headings" in show:
                f = font_of(w, cls)
                for c in cols:
                    head = str(w.heading(c, "text"))
                    if head and f.measure(head) + 8 > int(w.column(c, "width")):
                        out.append("kolomkop afgekapt: '%s'" % head[:30])
        if need > w.winfo_width() + 2:
            out.append("afgekapt: %s '%s' (%d van %d px)" % (cls, name, w.winfo_width(), need))
    return out


def notebook_tabs_fit(nb):
    """Passen de namen van alle tabbladen naast elkaar? -> (ok, info)."""
    style = ttk.Style(nb)
    tab_style = (nb.cget("style") or "TNotebook") + ".Tab"
    f = tkfont.Font(root=nb, font=style.lookup(tab_style, "font") or style.lookup("TNotebook.Tab", "font")
                    or "TkDefaultFont")
    pad = style.lookup(tab_style, "padding") or style.lookup("TNotebook.Tab", "padding") or (0,)
    nums = [int(v) for v in re.findall(r"\d+", str(pad))] or [0]
    px = nums[0] + (nums[2] if len(nums) > 2 else nums[0])          # links + rechts
    need = sum(f.measure(str(nb.tab(t, "text"))) + px + 6 for t in nb.tabs())     # + rand en focusrand
    return need <= nb.winfo_width(), "%d van %d px" % (need, nb.winfo_width())


def selftest_layout(app):
    """Lay-out bij de huidige Windows-schaal -> [(naam, ok, info)]."""
    root = app.root
    out = []
    rh = int(round(26 * app.ui))
    th = app.tree.winfo_height()
    out.append(("cameralijst minstens 4 regels", th >= rh * 5 - 4, "%d px (nodig %d)" % (th, rh * 5 - 4)))
    cv = app.left_canvas
    x0, x1 = cv.winfo_rootx(), cv.winfo_rootx() + cv.winfo_width()

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    bad = []
    style = ttk.Style(root)
    for tab in range(len(app.nb_left.tabs())):
        app.show_section(tab)
        app.nb_vals.select(TAB_PROPS)
        root.update()
        for top in (app.list_panel, app.left_inner, app.view.master.master.master):
            for wdg in walk(top):
                cls = wdg.winfo_class()
                if not wdg.winfo_ismapped() or cls not in ("TButton", "TEntry", "TCombobox", "TCheckbutton", "TLabel",
                                                            "Treeview"):
                    continue
                if top is app.left_inner and not (x0 - 1 <= wdg.winfo_rootx() and
                                                  wdg.winfo_rootx() + wdg.winfo_width() <= x1 + 1):
                    bad.append("buiten kolom: %s" % cls)
                if cls in ("TLabel", "TCheckbutton"):
                    need = wdg.winfo_reqwidth()
                elif cls == "TButton":
                    need = button_text_need(wdg, style)
                else:
                    continue
                if need > wdg.winfo_width() + 2:
                    bad.append("afgekapt: '%s'" % str(wdg.cget("text"))[:30])
        if root.winfo_width() >= 1900:          # hele venster: pas vanaf de minimale schermbreedte (1920)
            bad.extend(clipped_widgets(root, (app.left_inner, app.values)))
    app.nb_vals.select(TAB_VALUES)
    root.update()
    if root.winfo_width() >= 1900:
        bad.extend(clipped_widgets(root, (app.left_inner, app.values)))
    app.nb_vals.select(TAB_PROPS)
    app.show_section(0)
    root.update()
    out.append(("niets buiten de kolom of afgekapt (ook lijsten en kolomkoppen)", not bad,
                "; ".join(sorted(set(bad))[:6]) or "ok"))
    tight = [str(b.cget("text")) for b in app.rail_btns if button_text_need(b, style) > b.winfo_width() + 2]
    out.append(("zijbalk: %d namen passen" % len(app.rail_btns), not tight, ", ".join(tight) or "ok"))
    ok, info = notebook_tabs_fit(app.nb_vals)
    out.append(("tabbladen rechts (Eigenschappen | Waarden) passen", ok, info))
    out.append(("plattegrond groot genoeg", app.canvas.winfo_width() >= 300 and app.canvas.winfo_height() >= 250,
                "%dx%d px" % (app.canvas.winfo_width(), app.canvas.winfo_height())))
    out.append(("waarden-paneel hoog genoeg", app.val_canvas.winfo_height() >= 120, "%d px" % app.val_canvas.winfo_height()))
    sb = app.lbl_status
    out.append(("statusbalk in beeld", sb.winfo_rooty() + sb.winfo_height() <= root.winfo_rooty() + root.winfo_height() + 1, ""))
    return out


def process_memory_mb():
    """Werkgeheugen van dit programma (MB), of None als het niet te bepalen is."""
    if ctypes is None:
        return None
    try:
        if sys.platform.startswith("win"):
            class PMC(ctypes.Structure):
                _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
            k32.K32GetProcessMemoryInfo.restype = ctypes.c_int
            if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return pmc.WorkingSetSize / 1e6        # v0.030.1: eerder psapi zonder argtypes -> altijd "?"
            return None
        with open("/proc/self/statm") as fh:
            return int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6
    except (OSError, ValueError, AttributeError):
        return None


def _wait(root, cond, timeout):
    t0 = time.perf_counter()
    while not cond() and time.perf_counter() - t0 < timeout:
        root.update()
        time.sleep(0.002)
    return cond()


def _png(w, h, rgb):
    """RGB-bytes -> PNG-bestand (bytes)."""
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def window_png(root, path):
    """Schermafbeelding van het venster waar root in zit (hoofdvenster of los venster) als PNG (alleen Windows)
    -> True als gelukt."""
    if not sys.platform.startswith("win") or ctypes is None:
        return False

    class _Rect(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class _BmpInfo(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                    ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                    ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                    ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                    ("biClrImportant", ctypes.c_uint32), ("pad", ctypes.c_uint32 * 4)]

    root.update()
    u32, g32 = ctypes.windll.user32, ctypes.windll.gdi32
    vp = ctypes.c_void_p
    for f, res in ((u32.GetAncestor, vp), (u32.GetWindowDC, vp), (g32.CreateCompatibleDC, vp),
                   (g32.CreateCompatibleBitmap, vp), (g32.SelectObject, vp)):
        f.restype = res
    hwnd = u32.GetAncestor(vp(root.winfo_id()), 2)
    r = _Rect()
    u32.GetWindowRect(vp(hwnd), ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        return False
    hdc_win = u32.GetWindowDC(vp(hwnd))
    hdc = g32.CreateCompatibleDC(vp(hdc_win))
    bmp = g32.CreateCompatibleBitmap(vp(hdc_win), w, h)
    old = g32.SelectObject(vp(hdc), vp(bmp))
    try:
        if not u32.PrintWindow(vp(hwnd), vp(hdc), 2):
            g32.BitBlt(vp(hdc), 0, 0, w, h, vp(hdc_win), 0, 0, 0x00CC0020)
        bi = _BmpInfo()
        bi.biSize = 40
        bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount, bi.biCompression = w, -h, 1, 32, 0
        buf = ctypes.create_string_buffer(w * h * 4)
        lines = g32.GetDIBits(vp(hdc), vp(bmp), 0, h, buf, ctypes.byref(bi), 0)
    finally:
        g32.SelectObject(vp(hdc), vp(old))
        g32.DeleteObject(vp(bmp))
        g32.DeleteDC(vp(hdc))
        u32.ReleaseDC(vp(hwnd), vp(hdc_win))
    if lines != h:
        return False
    bgra = buf.raw
    rgb = bytearray(w * h * 3)
    rgb[0::3] = bgra[2::4]
    rgb[1::3] = bgra[1::4]
    rgb[2::3] = bgra[0::4]
    with open(path, "wb") as fh:
        fh.write(_png(w, h, rgb))
    return True


def pdf_text(path):
    """Alle (uitgepakte) tekst-streams van een PDF van dit programma, voor controles."""
    with open(path, "rb") as fh:
        data = fh.read()
    out = b""
    for m in re.finditer(rb"stream\n(.*?)\nendstream", data, re.S):
        try:
            out += zlib.decompress(m.group(1))
        except zlib.error:
            out += m.group(1)
    return data, out


# Teksten die in elke PDF horen (overzicht met 2+ camera's, opstelling, camerapagina's, een blok en een gebied)
PDF_KEYS_BASE = ["subtitle_model", "ov_title", "ov_setup", "ov_setup1", "ov_setup2", "ov_obst", "n_block",
                 "col_camera", "col_lens", "col_hv", "col_pos", "col_pantilt", "col_cover", "col_pxm", "col_person",
                 "st_title", "st_sub", "st_front", "st_side", "st_top", "ortho_floor", "ortho_target", "cp_view",
                 "cp_plan", "cp_side", "page_of",
                 "q_good", "q_fair", "q_poor", "not_visible", "blocked", "v_camera", "v_lens",
                 "v_blocked", "cp_t_cover", "cp_t_pxm", "cp_t_person", "cp_mount", "cp_dist", "cp_areas",
                 "cp_total", "an_name", "cp_fm", "cp_fm_pos", "cp_fm_rot", "cp_fm_misc"]
# Niet meer op de camerapagina van de PDF (v0.028.1: kort, voor de klant); staan nog wel in het Waarden-paneel
PDF_KEYS_GONE = ["cp_values", "v_profile", "v_fov", "v_flip", "v_ptr", "v_height", "v_aim", "v_aim_dist",
                 "v_aim_img", "v_aim_pxm", "v_near_img", "v_far_img", "v_worst", "v_cover_total"]
# Teksten van het PDF-pakket (v0.028) die in een PDF met alle onderdelen, een persoon en multicam staan
PDF_KEYS_PKG = ["cv_venue", "cv_client", "cv_date", "cv_author", "cv_rev", "cv_export", "cv_note",
                "cv_cams", "cv_made", "ft_export", "hw_title", "hw_sub", "hw_pxm_h", "hw_pxm1", "hw_pxm2", "hw_pxm_ex",
                "hw_col_h", "hw_cal", "hw_blk_h", "hw_blk1", "hw_miss_h", "hw_miss1", "hw_gap_h", "hw_gap1", "hw_mc_h", "hw_mc1", "hw_mc2", "hw_cam_h",
                "hw_cam1", "hw_cam2", "hw_cam3", "hw_cam4", "hw_angle", "hw_fm_h", "hw_fm1", "hw_prj_h", "hw_prj_target",
                "hw_prj_target_v", "hw_prj_res", "hw_prj_model", "hw_prj_overlap", "hw_prj_grid", "fm_title", "fm_sub",
                "fm_xp", "fm_yp", "fm_zp", "fm_xr", "fm_yr", "fm_zr", "fm_hfov", "fm_vfov", "fm_mirror", "fm_flip",
                "fm_note1", "fm_note2", "ps_title", "ps_name", "ps_len",
                "ps_px", "ps_state", "op_title", "op_sub", "op_mon"]
# Alleen met multicam aan (hoe lees je dit: gat, gedeeld/overlap, overlapgrens; operator: groep)
PDF_KEYS_PKG_MC = ["hw_gap_h", "hw_gap1", "hw_mc_h", "hw_mc1", "hw_mc2", "hw_prj_overlap"]
# Alleen in het overzicht als er 2 of meer camera's zijn (met 1 camera staat daar de heatmap)
PDF_KEYS_MULTI_CAM = ["ov_setup", "ov_setup1", "ov_setup2"]
# Extra teksten in een PDF met multicam aan
PDF_KEYS_MC = ["ov_shared", "mc_title", "mc_sub", "mc_shared", "mc_overlap", "mc_group", "mc_xyz", "mc_pxm",
               "mc_shared_row", "mc_overlap_row", "mc_gap_row", "lg_shared", "lg_overlap", "lg_none", "lg_one",
               "lg_two", "lg_three", "lg_gap", "lg_usable", "lg_note1", "lg_note2", "lg_note3"]


def load_expectations(fmls):
    """verwacht.json in de map van het project -> dict, None (geen bestand) of {"fout": tekst}."""
    path = os.path.join(os.path.dirname(os.path.abspath(fmls)), "verwacht.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {"fout": "geen object"}
    except (OSError, ValueError) as exc:
        return {"fout": str(exc)}


def load_ijkpunten(fmls):
    """testcases\\ijkpunten.json (naast de mappen): shows zonder tekening met camera's en oordelen -> (lijst, fout)."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(fmls))), "ijkpunten.json")
    if not os.path.exists(path):
        return [], ""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return list(json.load(fh)["shows"]), ""
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [], str(exc)


FAKE_SECRETS = ("zelftest-gebruiker", "zelftest-wachtwoord", "10.99.88.77")


def fake_showfile(path, cam, points, noise=0.0, lens=None, calibrated=True, attrs=34):
    """Nagemaakt .fmdShow voor de zelftest: zelfde opbouw als een echt bestand, met verzonnen inloggegevens erin.
    points = (x, y, z); punten achter de camera krijgen een onzinplek in beeld, zoals in echte bestanden."""
    U = plistlib.UID
    objs = ["$null"]

    def put(v):
        objs.append(v)
        return U(len(objs) - 1)
    pc, rnd = PosedCamera(cam, (1920, 1080)), random.Random(3)
    null = put({"$class": U(0)})
    ent = {n: put(n) for n in ("SCSettings", "SCCalibrationTarget")}

    def row(name, vals):
        put({"NSEntityName": ent[name], "NSPrimaryKey64": len(objs),
             "NSAttributeValues": put({"NS.objects": [null if v is None else put(v) for v in vals]})})
    text = "Camera last calibrated on 1 Dec 2026 at 14:54:01 with an error of 0.5. Camera and lens: %s" % (
        lens or "CV574 - %smm" % cam.lens.replace(" mm", ""))
    row("SCSettings", [0, 1.5, FAKE_SECRETS[0], text if calibrated else "Camera not calibrated", FAKE_SECRETS[1],
                       FAKE_SECRETS[2]])
    for k, (x, y, z) in enumerate(points):
        q = pc.project(x, y, z)
        if q is None:                       # achter de camera: onzin in beeld; ernaast: buiten beeld
            u, v = (rnd.random(), rnd.random()) if pc._to_cam(x, y, z)[2] <= 0.0 else (3.0, 3.0)
        else:
            u, v = q[0] / 3840.0, 1.0 - q[1] / 2160.0
        vals = [None] * attrs
        vals[0], vals[2], vals[7] = k, 0, 0
        for i, val in zip(FMD_POINT, (u + rnd.uniform(-noise, noise) / 1920.0, v + rnd.uniform(-noise, noise) / 1080.0,
                                      float(x), float(y), float(z))):
            vals[i] = val
        row("SCCalibrationTarget", vals)
    body = plistlib.dumps({"$version": 100000, "$archiver": "NSKeyedArchiver", "$top": {"mapData": U(1)},
                           "$objects": objs}, fmt=plistlib.FMT_BINARY)
    with open(path, "wb") as fh:
        fh.write(b"CoreData" + struct.pack(">qqqqqq", 1, 64 + len(body), 0, 64, len(body), 0) + b"\0" * 8 + body)


def PDF_AREA_LABEL(name):
    """Naam van een gebied zoals hij OP DE PLATTEGROND staat (vet, 8 pt), niet in de dekkingstabel."""
    return re.compile(rb"/F2 8\.00 Tf [-0-9. ]+Td " + re.escape(_pdf_str(name)) + rb" Tj")


def pdf_plain(txt):
    """Alle teksten uit de (uitgepakte) PDF-streams achter elkaar, met een spatie ertussen: een tekst die over
    regels is verdeeld staat er dan weer in één stuk in (zoals _pdf_key_bytes hem zoekt)."""
    return b" ".join(re.findall(rb"\(((?:\\.|[^\\)])*)\) Tj", txt))


def _pdf_key_bytes(key):
    """Langste vaste stuk van een tekst (tussen de %-velden) zoals het in de PDF staat."""
    part = max(re.split(r"%[-0-9.]*[sdf]", tx(key)), key=len)
    return _pdf_str(part)[1:-1]


# Drie soorten zelftest (v0.031.3): snel (één show), gericht (alle shows), volledig (alles, alle shows).
# ZT_BASE   = duurt op elke show hooguit ~3 s: draait altijd mee (plus openen en afronden).
# ZT_CHANGED = onderdelen die bij DEZE versie horen: bij elke versie bijwerken, samen met ZT_ADVICE.
ZT_KINDS = ("snel", "gericht", "volledig")
ZT_BASE = ("vaste gegevens", "knoppen en tooltips", "Follow-Me-omrekening", "project openen", "testcase-verwachtingen",
           "lay-out", "namen en knoppen", "scrollwiel", "venster Uit Follow-Me", "vensters", "resolutie en doelhoogte",
           "personen (meetpoppen)", "projectgegevens", "aanzichten", "tekening en zoom",
           "zijbalk, logo en statusbalk", "thema licht en donker", "afronden")
ZT_ALWAYS = ("opslaan en openen",)
ZT_CHANGED = ("3D-solids en podium uit de tekening", "lenzen vergelijken en dekking", "kwaliteitsgrenzen en ijking",
              "vrije vorm en omtrek uit DXF", "camera's", "PDF", "PDF-pakket", "tracking area", "multicam en heatmap-modi",
              "wereld en aanwijzen", "snelle kopie (DXF-cache) en geheugen", "snelheid: klikken in menu's")
ZT_ADVICE = ("volledig", "3D-solids worden nu gelezen: speelvlak, obstakels, geheugen en snelle kopie zijn anders, en de dekking "
             "en tracking area zien er anders uit")


# Tot v0.035 was dit 800 en wisselde de uitkomst (788 of 834 MB) met het moment van meten: de zoekindex voor Aanwijzen wordt op
# de achtergrond gemaakt en was de ene keer al klaar en de andere keer niet. Nu wachten we daarop en meten we alles.
MEM_OPEN_MAX = 900


def ijking_age():
    """Aantal versies sinds de ijking is nagelopen (vX.NNN telt; opschoonversies niet)."""
    now, then = version_tuple(VERSION), version_tuple(IJKING_CHECKED)
    return (now[0] - then[0]) * 1000 + now[1] - then[1]


def ijking_text():
    """Regel bovenin het zelftestrapport: op welke ijking we zitten (alleen voor onszelf)."""
    age = ijking_age()
    return "ijking: IJking %d (goed %s, matig %s px/m), %d shows, nagelopen in %s%s" % (
        IJKING, fmt(DEFAULT_THRESHOLDS[0], 0), fmt(DEFAULT_THRESHOLDS[1], 0), IJKING_SHOWS, IJKING_CHECKED,
        "  –  LET OP: %d versies geleden, ijking nalopen" % age if age >= IJKING_MAX_AGE else "")


def selftest_titles(titles, kind, changed=ZT_CHANGED, only=()):
    """Welke onderdelen draaien, in de vaste volgorde. only = losse onderdelen (plus openen en afronden)."""
    if only:
        want = {"project openen", "afronden"} | set(only)
    elif kind == "volledig":
        want = set(titles)
    else:
        want = set(ZT_BASE) | set(ZT_ALWAYS) | set(changed)
    return [t for t in titles if t in want]


class SelfTestEvent:
    """Nagebootste muis- of toetsgebeurtenis voor de zelftest."""

    def __init__(self, x, y, state=0, keysym="5"):
        self.x, self.y, self.state, self.delta, self.keysym = int(x), int(y), state, 0, keysym


class SelfTest:
    """Zelftest op deze computer (zelftest.bat): opent het project, test ALLES wat het programma kan en schrijft een
    rapport, de PDF en schermafbeeldingen naar de uitmap. Het projectbestand zelf wordt nooit gewijzigd; opslaan
    gebeurt op een tijdelijke kopie. Elk onderdeel loopt los: loopt er één vast, dan gaan de andere door.
    Vaste regel: elke nieuwe functie of fix krijgt in dezelfde versie een stuk zelftest."""

    def __init__(self, app, fmls, outdir, kind="volledig", only=()):
        self.app = app
        self.root = app.root
        self.fmls = fmls
        self.outdir = outdir
        self.results = []          # (onderdeel, naam, ok, info)
        self.popups = []
        self.files = []
        self.rows = []             # meetlog slepen
        self.section = ""
        self.stamp = datetime.datetime.now().strftime("%Y-%m-%d %H%M%S")
        self.name = os.path.splitext(os.path.basename(fmls))[0]
        self.expect = load_expectations(fmls)
        self.filedir = os.path.join(outdir, "zelftest %s %s %s %s" % (
            self.name, VERSION, "los" if only else kind, self.stamp))
        self.tmp = tempfile.mkdtemp(prefix="fmls_zelftest_")
        self.step_no = 0
        self.steps = [("vaste gegevens", self.t_fixed), ("knoppen en tooltips", self.t_tips),
                      ("Follow-Me-omrekening", self.t_followme),
                      ("project openen", self.t_open), ("testcase-verwachtingen", self.t_case),
                      ("lay-out", self.t_layout), ("namen en knoppen", self.t_names),
                      ("scrollwiel", self.t_wheel),
                      ("venster Uit Follow-Me", self.t_fm_window), ("showbestand inlezen", self.t_showfile),
                      ("vensters", self.t_dialogs),
                      ("camera's", self.t_cameras), ("resolutie en doelhoogte", self.t_res_target),
                      ("slepen: grof/fijn + snelheid", self.t_drag), ("zichtlijn", self.t_sightline),
                      ("zichtlijn-geheugen per camera", self.t_bins),
                      ("gebieden", self.t_areas), ("vrije vorm en omtrek uit DXF", self.t_polygon),
                      ("blokken", self.t_blocks), ("personen (meetpoppen)", self.t_persons),
                      ("operator view", self.t_operator), ("projectgegevens", self.t_project_info),
                      ("PDF", self.t_pdf), ("PDF-pakket", self.t_pdf_pkg), ("tracking area", self.t_tracking),
                      ("snelheid: klikken in menu's", self.t_speed),
                      ("opslaan en openen", self.t_save_open), ("inkijkhoek", self.t_angle),
                      ("kwaliteitsgrenzen en ijking", self.t_quality),
                      ("lenzen vergelijken en dekking", self.t_lenses),
                      ("3D-solids en podium uit de tekening", self.t_solids),
                      ("multicam en heatmap-modi", self.t_multicam),
                      ("aanzichten", self.t_views), ("tekening en zoom", self.t_lines),
                      ("zijbalk, logo en statusbalk", self.t_chrome), ("thema licht en donker", self.t_theme),
                      ("wereld en aanwijzen", self.t_world), ("snelle kopie (DXF-cache) en geheugen", self.t_cache),
                      ("ongedaan maken (Ctrl+Z)", self.t_history),
                      ("afronden", self.t_finish)]
        self.kind = "los" if only else kind
        self.all_titles = [t for t, _f in self.steps]
        todo = selftest_titles(self.all_titles, kind, only=only)
        self.skipped = [t for t in self.all_titles if t not in todo]
        self.steps = [st for st in self.steps if st[0] in todo]

    # ---- hulpmiddelen ----
    def check(self, name, ok, info=""):
        self.results.append((self.section, name, bool(ok), str(info)))
        return bool(ok)

    def speed(self, name, ok, info=""):
        """Snelheidsdoel: niet gehaald = TRAAG in het rapport, geen FOUT (v0.035). Zo valt een echte fout op."""
        self.results.append((self.section, name, True if ok else "traag", str(info)))
        return bool(ok)

    def wait(self, cond, timeout=180):
        return _wait(self.root, cond, timeout)

    def settle(self, timeout=240):
        """Renderen en wachten tot de zichtlijn klaar is."""
        app = self.app
        app.render_now()
        ok = self.wait(lambda: app.analysis is not None and app.analysis.complete, timeout)
        for _ in range(3):
            self.root.update()
        app.render_now()
        return ok

    def shot(self, label, win=None):
        self.root.update()
        try:
            os.makedirs(self.filedir, exist_ok=True)
            path = os.path.join(self.filedir, "%02d %s.png" % (len(self.files) + 1, label))
            if window_png(win or self.root, path):
                self.files.append(path)
        except (OSError, ValueError, AttributeError) as exc:
            self.check("schermafbeelding '%s'" % label, False, exc)

    def ev(self, wx, wy, state=0):
        return SelfTestEvent(*self.app.w2s(wx, wy), state=state)

    def drag(self, p0, p1, state=0):
        """Muis indrukken op p0 (schermpunt), in 3 stappen naar p1, loslaten."""
        app = self.app
        app.on_press(SelfTestEvent(*p0))
        for f in (0.33, 0.66, 1.0):
            app.on_drag(SelfTestEvent(p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f, state))
            self.root.update()
        app.on_release(SelfTestEvent(*p1))
        self.root.update()

    def tab(self, k):
        self.app.nb_left.select(k)
        self.root.update()

    # ---- uitvoeren ----
    def run(self):
        app = self.app
        saved = (messagebox.showwarning, messagebox.showinfo, messagebox.showerror, messagebox.askyesno,
                 filedialog.asksaveasfilename, getattr(os, "startfile", None))
        settings = json.loads(json.dumps(app.settings))
        messagebox.showwarning = lambda *a, **k: self.popups.append(("waarschuwing", a[1] if len(a) > 1 else ""))
        messagebox.showinfo = lambda *a, **k: self.popups.append(("info", a[1] if len(a) > 1 else ""))
        messagebox.showerror = lambda *a, **k: self.popups.append(("fout", a[1] if len(a) > 1 else ""))
        messagebox.askyesno = lambda *a, **k: True
        saved_ync = messagebox.askyesnocancel
        messagebox.askyesnocancel = lambda *a, **k: False      # zelftest: nooit vragen (niet opslaan)
        os.startfile = lambda *a, **k: None
        t_all = time.perf_counter()
        try:
            for k, (title, fn) in enumerate(self.steps):
                self.section = title
                app.status("Zelftest stap %d/%d – %s…  (niet aanraken)" % (k + 1, len(self.steps), title))
                self.root.update()
                if title not in ("vaste gegevens", "knoppen en tooltips", "Follow-Me-omrekening", "project openen", "afronden") and (
                        app.stage is None or not app.cameras):
                    self.check("overgeslagen: project niet geopend", False)
                    continue
                t0 = time.perf_counter()
                try:
                    fn()
                except Exception as exc:      # zelftest mag nooit stil vastlopen: fout komt in het rapport
                    tb = traceback.extract_tb(exc.__traceback__)[-1]
                    self.check("liep vast", False, "%s: %s (regel %d, %s)" % (exc.__class__.__name__, exc,
                                                                              tb.lineno, tb.name))
                    write_crash(type(exc), exc, exc.__traceback__, "zelftest")
                    app.drag = None
                    app.mode = None
                self.check("duur", True, "%.1f s" % (time.perf_counter() - t0))
        finally:
            (messagebox.showwarning, messagebox.showinfo, messagebox.showerror, messagebox.askyesno,
             filedialog.asksaveasfilename) = saved[:5]
            messagebox.askyesnocancel = saved_ync
            if saved[5] is None:
                del os.startfile
            else:
                os.startfile = saved[5]
            app.settings.clear()
            app.settings.update(settings)
            save_settings(app.settings)
        return self.report(time.perf_counter() - t_all)

    # ---- onderdelen ----
    def t_tips(self):
        """Muis op elke knop vóór er een project open is (crash v0.031 bij opstarten), en het uiterlijk van de knoppen."""
        app = self.app
        n0 = len(self.popups)
        hit = []

        def walk(w):
            for c in w.winfo_children():
                if "<Enter>" in c.bind() and c.winfo_ismapped():
                    c.event_generate("<Enter>")
                    c.event_generate("<Leave>")
                    hit.append(c)
                walk(c)
        walk(self.root)
        self.check("muis op elk onderdeel met tooltip, zonder project: geen fout (v0.031.3)",
                   len(hit) >= 2 and len(self.popups) == n0,
                   "%d stuks %s" % (len(hit), "; ".join(str(x[1]) for x in self.popups[n0:])[:200]))
        order = {k: selftest_titles(self.all_titles, k) for k in ZT_KINDS}
        known = set(self.all_titles)
        self.check("zelftestsoorten: snel en gericht vallen binnen volledig, alle namen bestaan (v0.031.3)",
                   order["volledig"] == self.all_titles and set(order["snel"]) <= set(order["gericht"]) < known and
                   set(ZT_BASE + ZT_ALWAYS + ZT_CHANGED) <= known and ZT_ADVICE[0] in ZT_KINDS,
                   " / ".join("%s %d" % (k, len(order[k])) for k in ZT_KINDS))
        iw = max(app.btn_undo.winfo_height() * 1.25, app.S(18) + 8)
        bare = ttk.Button(app.root)
        try:
            app._widget_tip(bare, True)
            app._widget_tip(bare, False)
            ok_tip = True
        except AttributeError:
            ok_tip = False
        bare.destroy()
        self.check("tooltip op een knop zonder tekst: geen crash (v0.031.2)", ok_tip)
        lg = " ".join(t for _c, t in legend_items("selected", compact=True))
        self.check("legenda: px/m één keer, vooraan (v0.031.1)", lg.startswith("px/m:") and lg.count("px/m") == 1, lg)
        ims = [str(x) for x in app.btn_undo.cget("image")]
        self.check("niet beschikbaar: eigen grijs icoon, vlak zonder hoekjes (v0.031.1)",
                   "disabled" in ims and len(ims) == 3, " ".join(ims))
        self.check("knoppen ↶ ↷ smal: ongeveer vierkant, alleen het icoon (v0.031.1)",
                   app.btn_undo.winfo_width() <= iw and app.btn_redo.winfo_width() <= iw,
                   "%d / %d px (max %d)" % (app.btn_undo.winfo_width(), app.btn_redo.winfo_width(), iw))

    def t_followme(self):
        for n, ok, info in selftest_fm():
            self.check(n, ok, info)

    def t_open(self):
        app = self.app
        try:
            with open(self.fmls, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            self.check("project lezen", False, exc)
            return
        dxf = data.get("dxf", "")
        if dxf and not os.path.isabs(dxf):
            data["dxf"] = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(self.fmls)), dxf))
        tmp = os.path.join(self.tmp, "project.fmls")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        t0 = time.perf_counter()
        app.open_project_path(tmp)
        ok = self.wait(lambda: not app._loading and app.stage is not None, 240)
        self.check("project openen + DXF laden", ok and len(app.cameras) > 0,
                   "%.1f s, %d camera's, %d cellen" % (time.perf_counter() - t0, len(app.cameras),
                                                       len(app.analysis.cells) if app.analysis else 0))
        if not (ok and app.cameras):
            return
        self.wait(lambda: app.scene is None or app.scene.pick_ready, 60)      # zoekindex op de achtergrond telt mee (v0.036)
        gc.collect()
        self.mem_after_open = process_memory_mb()           # v0.030: geheugen direct na het openen
        self.auto_was = app.var_auto.get()
        app.var_auto.set(True)
        for _ in range(10):
            self.root.update()
        t0 = time.perf_counter()
        self.check("zichtlijn berekend", self.settle(), "%.1f s" % (time.perf_counter() - t0))
        self.start = self.state()
        self.fine_cells = len(app.analysis.cells)

    def t_case(self):
        """Controles uit verwacht.json naast het project: Follow-Me-waarden, targets, ankerwaarden, notities."""
        app = self.app
        ex = self.expect
        if ex is None:
            self.check("geen verwacht.json bij dit project (alleen de algemene tests)", True)
            return
        if "fout" in ex:
            self.check("verwacht.json lezen", False, ex["fout"])
            return
        self.check("testcase '%s'" % ex.get("naam", self.name), True, ex.get("beschrijving", ""))
        names = {c.name: i for i, c in enumerate(app.cameras)}
        for fm in ex.get("follow_me", []):
            cname = fm.get("camera")
            v = fm.get("waarden", {})
            try:
                res = fm_import(v["x"], v["y"], v["z"], v["rx"], v["ry"], v["rz"], v["hfov"],
                                bool(fm.get("mirror")), bool(fm.get("flip")))
            except (KeyError, TypeError, ValueError) as exc:
                self.check("Follow-Me-waarden %s lezen" % cname, False, exc)
                continue
            self.check("%s: Follow-Me-lens %s" % (cname, fm.get("lens")), res["lens"] == fm.get("lens"), res["lens"])
            if cname not in names:
                self.check("%s staat in het project" % cname, False)
                continue
            c = app.cameras[names[cname]]
            dpos = max(abs(c.x - res["x"]), abs(c.y - res["y"]), abs(c.z - res["z"]))
            dang = max(abs((c.pan - res["pan"] + 180) % 360 - 180), abs(c.tilt - res["tilt"]), abs(c.roll - res["roll"]))
            self.check("%s: project = Follow-Me (positie, richting, lens, ondersteboven)" % cname,
                       dpos < 0.01 and dang < 0.05 and c.lens == res["lens"] and c.flip == res["flip"],
                       "positie %s m, hoek %s°, lens %s/%s, ondersteboven %s/%s" % (
                           fmt(dpos, 3), fmt(dang, 2), c.lens, res["lens"], c.flip, res["flip"]))
            fv = fm_values(c)
            dfm = max(abs(fv[k] - float(v[k])) for k in ("x", "y", "z", "rx", "ry", "rz"))
            self.check("%s: Follow-Me-sheet in de PDF = waarden uit Follow-Me" % cname,
                       dfm < 0.011 and abs(fv["hfov"] - float(v["hfov"])) < 0.6 and fv["mirror"] == bool(fm.get("mirror"))
                       and fv["flip"] == bool(fm.get("flip")) and fv["lens"] == fm.get("lens"),
                       "grootste afwijking %s, hFov %s / %s" % (fmt(dfm, 3), fmt(fv["hfov"], 2), fmt(v["hfov"], 2)))
            targets = fm.get("targets") or []
            if targets:
                sw, sh, ox, oy = fm.get("scherm", (3840.0, 2160.0, 0.0, 0.0))
                pc = PosedCamera(Camera("t", res["lens"], res["x"], res["y"], res["z"], res["pan"], res["tilt"],
                                        res["roll"], flip=res["flip"]), (1920, 1080))
                err = 0.0
                for t in targets:
                    q = pc.project(*t["xyz"])
                    err = 1e9 if q is None else max(err, math.hypot(ox + q[0] / 3840.0 * sw - t["px"][0],
                                                                    oy + q[1] / 2160.0 * sh - t["px"][1]))
                lim = fm.get("grens_px", 20)
                self.check("%s: %d targets op de juiste plek" % (cname, len(targets)), err <= lim,
                           "grootste afwijking %.1f px (grens %s)" % (err, lim))
        an = app.analysis
        tol = float(ex.get("speling", 0.01))
        for cname, want in sorted(ex.get("anker", {}).items()):
            if cname not in names:
                self.check("anker %s: camera bestaat" % cname, False)
                continue
            st = an.stats[names[cname]]
            bad = []
            for key in ("aim_pxm", "pxm_min", "pxm_max", "cover", "blocked"):
                if key not in want:
                    continue
                a, b = want[key], st.get(key)
                if (a is None) != (b is None) or (a is not None and abs(b - a) > tol * max(abs(a), 1.0)):
                    bad.append("%s %s -> %s" % (key, a, None if b is None else round(b, 3)))
            areas = {n: (pct, m2) for n, pct, m2 in st.get("areas", [])}
            for zname, (pct, m2) in want.get("gebieden", {}).items():
                got = areas.get(zname)
                if got is None or abs(got[0] - pct) > 0.5 or abs(got[1] - m2) > tol * max(m2, 1.0):
                    bad.append("gebied %s %s -> %s" % (zname, (pct, m2), got))
            self.check("anker %s: px/m en dekking zoals vastgelegd (speling %s %%)" % (cname, fmt(tol * 100, 0)),
                       not bad, "; ".join(bad) or "aim %s px/m, min-max %s-%s" % (
                           fmt(st.get("aim_pxm"), 1), fmt(st.get("pxm_min"), 1), fmt(st.get("pxm_max"), 1)))
        # ijking (v0.033): nummer en grenzen in de testcase = die in de code, en elk oordeel van de operator klopt nog
        ij = ex.get("ijking") or {}
        self.check("ijking: nummer en grenzen in de testcase gelijk aan het programma",
                   (ij.get("nummer"), ij.get("goed"), ij.get("matig")) == (IJKING,) + DEFAULT_THRESHOLDS,
                   "testcase %s, programma IJking %d %s" % (ij or "geen", IJKING, DEFAULT_THRESHOLDS))
        oord = [(next((c for c in app.cameras if c.name == o.get("camera")), None), o.get("camera"), o)
                for o in ex.get("oordelen", [])]
        self.check("ijking: testcase heeft oordelen van Fabian", bool(oord), "%d plekken" % len(oord))
        extra, err = load_ijkpunten(self.fmls)
        if err:
            self.check("ijkpunten.json lezen", False, err)
        for sh in extra:                          # shows zonder tekening: alleen camera's en oordelen
            for cd in sh.get("cameras", []):
                v = cd["waarden"]
                res = fm_import(v["x"], v["y"], v["z"], v["rx"], v["ry"], v["rz"], v["hfov"], cd["flip"], cd["flip"])
                cam = Camera("t", res["lens"], res["x"], res["y"], res["z"], res["pan"], res["tilt"], res["roll"],
                             flip=res["flip"])
                self.check("ijkshow %s %s: lens %s" % (sh["show"], cd["naam"], cd["lens"]), res["lens"] == cd["lens"])
                oord += [(cam, "%s %s" % (sh["show"], cd["naam"]), o) for o in cd.get("oordelen", [])]
        root = os.path.dirname(os.path.dirname(os.path.abspath(self.fmls)))
        cases = [n for n in sorted(os.listdir(root)) if os.path.isfile(os.path.join(root, n, "verwacht.json"))]
        self.check("ijking: aantal shows klopt met het programma", not extra or len(extra) + len(cases) == IJKING_SHOWS,
                   "%d losse shows + %d testcases, programma %d" % (len(extra), len(cases), IJKING_SHOWS))
        for cam, who, o in oord:
            sm = None if cam is None else PosedCamera(cam, (1920, 1080)).sample_points([tuple(o["xyz"])])[0]
            if sm is None:
                self.check("oordeel %s, %s: in beeld" % (who, o.get("plek")), False)
                continue
            deg = view_angle(cam, *o["xyz"])
            flat = angle_class(deg)[0]
            mar = float(o.get("marge", 0.0))      # grensgeval: hooguit zoveel px/m naast de grens
            cls = [next(st[0] for th, st in zip(DEFAULT_THRESHOLDS + (0.0,), QUALITY_STYLE) if q >= th)
                   for q in (sm[2], sm[2] - mar, sm[2] + mar)]
            ok = ("oordeel" not in o or o["oordeel"] in cls) and ("hoek" not in o or flat == o["hoek"])
            self.check("oordeel %s, %s: %s" % (who, o["plek"], o.get("oordeel", "alleen hoek").lower()), ok,
                       "programma: %s (%s px/m%s), hoek %s (%s)  •  bron: %s" % (
                           cls[0].lower(), fmt(sm[2], 1), ", grensgeval" if mar else "", fmt(deg, 0, "°"), flat.lower(),
                           o.get("bron", "-")))
        for note in ex.get("notities", []):
            self.check("notitie", True, note)

    def state(self):
        app = self.app
        return json.dumps({"cams": [c.to_dict() for c in app.cameras], "zones": [z.to_dict() for z in app.zones],
                           "persons": [p.to_dict() for p in app.persons.items],
                           "obst": [o.to_dict() for o in app.obstacles], "mc": app.var_multicam.get(),
                           "zpdf": app.var_zones_pdf.get(), "ctx": app.var_context.get(),
                           "info": app.project_info(), "show": app.var_project.get(), "parts": app.pdf_parts,
                           "quality": app.own_quality, "origin": list(FM_ORIGIN[0])},
                          sort_keys=True)

    def t_fixed(self):
        """Dingen die nooit mogen veranderen of altijd moeten kloppen, zonder project."""
        self.check("update-adres version.json (vast)", VERSION_URL ==
                   "https://raw.githubusercontent.com/fabiankbos/FollowMe-Lens-Study/main/version.json", VERSION_URL)
        self.check("update-adres setup (vast)", SETUP_URL == "https://github.com/fabiankbos/FollowMe-Lens-Study/"
                   "releases/latest/download/FollowMe-Lens-Study-Setup.exe", SETUP_URL)
        self.check("versienummer vMAJOR.NNN (opschoning: vMAJOR.NNN.n)", re.match(r"^v\d+\.\d{3}(\.\d+)?$", VERSION)
                   is not None and version_tuple("v0.027.1") > version_tuple("v0.027") and
                   version_tuple("v0.028") > version_tuple("v0.027.9"), VERSION)
        self.check("teksttabel: elke tekst heeft Nederlands", all(nl for nl, _en in TEXTS.values()), len(TEXTS))
        self.check("teksttabel: PDF-sleutels bestaan", all(k in TEXTS for k in PDF_KEYS_BASE + PDF_KEYS_MC + PDF_KEYS_PKG))
        names = [l.name for l in LENSES]
        self.check("%d lensprofielen, namen uniek" % len(LENSES), len(names) == len(set(names)) and len(names) >= 9, names)
        bad, odd = [], []
        for l in LENSES:
            if not (5.0 < l.hfov < 180.0 and 3.0 < l.vfov < l.hfov):
                bad.append(l.name)
            cam = Camera("t", l.name, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
            q = PosedCamera(cam, (1920, 1080)).project(0.0, 10.0, 0.0)
            if q is None or abs(q[0] - 1920.0) > 0.2 * 3840 or abs(q[1] - 1080.0) > 0.2 * 2160:
                bad.append("%s midden %s" % (l.name, q))
            elif abs(q[0] - 1920.0) > 0.05 * 3840 or abs(q[1] - 1080.0) > 0.05 * 2160:
                odd.append("%s: beeldmidden %+d / %+d px van het sensormidden (Follow-Me-kalibratie)" % (
                    l.name, round(q[0] - 1920.0), round(q[1] - 1080.0)))
        self.check("lenzen: beeldhoek en beeldmidden binnen 20 %", not bad, "; ".join(bad))
        mm = sorted((l.f, l.hfov, l.name) for l in LENSES if not l.fisheye)
        for a, b in zip(mm, mm[1:]):
            if a[1] <= b[1]:
                odd.append("%s (%s) is volgens de kalibratie smaller dan %s (%s)" % (
                    a[2], fmt(a[1], 1, "°"), b[2], fmt(b[1], 1, "°")))
        self.check("lenzen: langere brandpuntsafstand = smallere beeldhoek (1° speling)",
                   all(a[1] > b[1] - 1.0 for a, b in zip(mm, mm[1:])))
        self.check("OPVALLEND in de lensprofielen (geen fout)", True, " | ".join(odd) or "niets")
        class _St:
            obst_layers, obst_blocks = [], []
        self.check("melding zonder heatmap: alleen lijnen -> teken een gebied", "+ Gebied" in no_heatmap_text(_St()))
        _St.obst_layers = ["x"]
        self.check("melding zonder heatmap: door Obstakel-keuze", "Obstakel" in no_heatmap_text(_St()))

        class _Grid(list):
            cell_area = 0.25
        _St.plan_chains = [[(-20.0, 7.0), (20.0, 7.0), (20.0, 32.0), (-20.0, 32.0)]]
        _St.grid = _Grid([0] * 16)
        self.check("melding kleine heatmap: 4 m² op 40 x 25 m", "40 x 25 m" in (small_heatmap_text(_St()) or ""))
        _St.grid = _Grid([0] * 3000)
        self.check("geen melding bij een normale heatmap", small_heatmap_text(_St()) is None)
        for w, h in ((860, 868), (1200, 500), (300, 200)):
            bx, by, bw, bh = camera_box(w, h, (1920, 1080))
            if abs(bw / float(bh) - 16 / 9.0) > 0.01 or bw > w or bh > h:
                self.check("camera_box %dx%d" % (w, h), False, (bx, by, bw, bh))
        rnd = random.Random(19122026)
        worst = 0.0
        for _ in range(300):
            cam = Camera("t", "6 mm", 0.0, 0.0, 10.0, rnd.uniform(0, 360), rnd.uniform(-85, 85), rnd.uniform(-30, 30))
            rx, ry, rz = pose_to_fm(cam)
            pan, tilt, roll = fm_to_pose(rx, ry, rz)
            worst = max(worst, abs((pan - cam.pan + 180) % 360 - 180), abs(tilt - cam.tilt), abs(roll - cam.roll))
        self.check("Follow-Me heen en terug (300 willekeurige standen)", worst < 1e-6, "grootste afwijking %.2g°" % worst)

    def t_names(self):
        app = self.app
        for widget, want in ((app.btn_add, "+ Camera"), (app.blocks.btn_add, "+ Blok"), (app.areas.btn_add, "+ Gebied")):
            self.check("knop '%s'" % want, widget.cget("text") == want, widget.cget("text"))
        self.check("nieuwe blokken heten 'Blok n'", BlockSet.NEW_NAME == "Blok" and BlockSet.DEL_WORD == "Blok")
        self.check("nieuwe gebieden heten 'Gebied n'", AreaSet.NEW_NAME == "Gebied")
        for ss, want in ((app.blocks, "Blok"), (app.areas, "Gebied")):
            ss.show_tab()
            self.root.update()
            self.check("titel '%s'" % want, app.lbl_props.cget("text") == want, app.lbl_props.cget("text"))
            self.check("lijstkop %s" % ss.NOUN, ss.tree.heading("#0", "text") == ("Blok" if ss is app.blocks else "Gebied"))
            pos = {"rot": (1, 4), "x": (3, 0), "y": (3, 2), "z": (3, 4), "w": (5, 0), "d": (5, 2), "h": (5, 4)}
            bad = []
            for k, e in ss.entries.items():
                gi = e.grid_info()
                if (int(gi["row"]), int(gi["column"])) != pos[k]:
                    bad.append("%s op %s,%s" % (k, gi["row"], gi["column"]))
            self.check("veldvolgorde %s (naam | draaiing / X Y Z / B D H)" % ss.NOUN, not bad and set(ss.entries) ==
                       ({"rot", "x", "y", "z", "w", "d", "h"} if ss is app.blocks else {"rot", "x", "y", "z", "w", "d"}),
                       "; ".join(bad))
            self.check("direct toepassen tijdens typen %s" % ss.NOUN, ss.LIVE_TYPING and
                       all("<KeyRelease>" in e.bind() for e in ss.entries.values()))
        self.tab(0)
        old = project_from_dict({"obstacles": [{"name": "Obstakel 1", "x": 0, "y": 0, "z": 0, "w": 1, "d": 1, "h": 1}]})
        self.check("oude bloknaam blijft staan", old["obstacles"][0].name == "Obstakel 1")
        for k, label in ((0, "camera's"), (1, "blokken"), (2, "gebieden")):
            self.tab(k)
            n0 = len(self.popups)
            app.show_props_help()
            got = self.popups[n0:]
            del self.popups[n0:]
            text = got[0][1] if got else ""
            need = {1: "+ Blok", 2: "+ Gebied"}.get(k, "Ondersteboven")
            self.check("hulptekst %s" % label, need in text, text[:60])
        self.tab(0)

    def t_wheel(self):
        """Scrollwiel mag nooit per ongeluk een waarde of keuze veranderen (v0.024: doelhoogte sprong naar 2,10)."""
        app = self.app
        self.tab(0)
        app.select(0)
        self.root.focus_set()
        self.root.update()
        before = (app.var_target.get(), app.var_res.get(), app.var_unit.get(), app.var_lens.get(),
                  {k: v.get() for k, v in app.vars_num.items()})

        def wheel(w, delta):
            try:
                w.event_generate("<MouseWheel>", delta=delta, x=4, y=4)
            except tk.TclError:
                w.event_generate("<Button-4>" if delta > 0 else "<Button-5>", x=4, y=4)
            self.root.update()

        combos = [w for w in self._descendants(app.left_inner) + self._descendants(app.list_panel)
                  if isinstance(w, ttk.Combobox)]
        entries = [app.ent_target] + list(app.num_entries.values())
        app.show_section(4)                                   # Project: doelhoogte, resolutie en eenheid in beeld
        self.root.update()
        for w in combos + entries:
            for d in (120, 120, -120, 120):
                wheel(w, d)
        after = (app.var_target.get(), app.var_res.get(), app.var_unit.get(), app.var_lens.get(),
                 {k: v.get() for k, v in app.vars_num.items()})
        self.check("scrollen boven %d velden en %d keuzelijsten verandert niets" % (len(entries), len(combos)),
                   before == after, "" if before == after else "%s -> %s" % (before, after))
        app.ent_target.focus_set()
        self.root.update()
        t0 = app.var_target.get()
        wheel(app.ent_target, 120)
        self.check("scrollen in een actief veld (erin geklikt) verandert de waarde wel", app.var_target.get() != t0,
                   "%s -> %s" % (t0, app.var_target.get()))
        app.var_target.set(t0)
        app.invalidate("analysis")
        self.root.focus_set()
        app.show_section(0)
        self.check("terug als eerst", self.settle() and app.var_target.get() == before[0])

    def _descendants(self, w):
        out = []
        for c in w.winfo_children():
            out.append(c)
            out.extend(self._descendants(c))
        return out

    def t_chrome(self):
        """Indeling C: zijbalk kiest de lijst, logo en iconen, statusbalk met sneltoetsen."""
        app = self.app
        keys = ("cam", "obst", "zone", "person", "project", "world")
        bad = []
        for k, b in enumerate(app.rail_btns):
            b.invoke()
            self.root.update()
            if app._left_tab() != keys[k] or str(b.cget("style")) != "RailOn.TButton" or \
                    app.lbl_section.cget("text") != SECTIONS[k][0]:
                bad.append(SECTIONS[k][0])
            if any(str(o.cget("style")) == "RailOn.TButton" for o in app.rail_btns if o is not b):
                bad.append("twee tegelijk aan")
        self.check("zijbalk: %d knoppen kiezen de lijst (Camera's, Blokken, Gebieden, Personen, Project, Wereld)"
                   % len(app.rail_btns), not bad and len(app.rail_btns) == 6, ", ".join(bad))
        app.show_section(4)
        self.root.update()
        self.check("Project in de zijbalk: projectvelden in beeld", app.ent_target.winfo_ismapped() and
                   app.cam_props.winfo_ismapped() is not None)
        app.show_section(0)
        self.root.update()
        self.check("menubalk: iconen bij alle knoppen", all(str(b.cget("image")) for b in app.menu_btns.values()) and
                   all(str(b.cget("image")) for b in app.rail_btns))
        self.check("logo in de menubalk", bool(str(app.lbl_logo.cget("image"))))
        ico = logo_ico_bytes()
        n = struct.unpack("<HHH", ico[:6])[2]
        self.check("icon.ico uit het logo (7 maten, PNG)", n == 7 and ico[6 + 16 * 7:6 + 16 * 7 + 8] == b"\x89PNG\r\n\x1a\n",
                   "%d maten, %d bytes" % (n, len(ico)))
        self.check("menubalk: logo + projectnaam (naam en versie staan in de titelbalk)",
                   app.lbl_sub.cget("textvariable") and str(app.lbl_sub.cget("textvariable")) == str(app.var_project)
                   and VERSION in self.root.title())
        self.check("eigenschappen: korte kop (Camera / Blok / Gebied / Persoon)", app.lbl_props.cget("text") in
                   ("Camera", "Blok", "Gebied", "Persoon"), app.lbl_props.cget("text"))
        self.check("zichtlijn: stand in de statusbalk, niet op de tekening", not app.canvas.find_withtag("occ") and
                   app.lbl_occ.winfo_ismapped() and app.btn_calc.winfo_ismapped() and app.chk_auto.winfo_ismapped()
                   and app.btn_calc.master is app.occ_bar, app.lbl_occ.cget("text"))
        app.var_view.set(VIEW_LABEL["top"])
        app.on_view_change()
        self.root.update()
        lh = int(app.legend.cget("height"))
        wide = self.root.winfo_width() >= 1900                  # minimale schermbreedte (1920); kleiner = ter info
        self.check("legenda op één regel" + ("" if wide else " (ter info: venster smaller dan 1920)"),
                   lh <= 22 or not wide, "%d px hoog" % lh)
        app._legend_tip(True)
        self.root.update()
        tip_ok = app._tip is not None and "1,80 m" in legend_person_text() and "px" in legend_person_text()
        app._legend_tip(False)
        self.check("legenda: tooltip met persoonslengte per kleur", tip_ok and app._tip is None)
        n0 = len(self.popups)
        app.show_view_help()
        got = self.popups[n0:]
        del self.popups[n0:]
        self.check("camerabeeld: uitleg via '?'", got and "Punten" in got[0][1])
        app.show_settings()
        self.root.update()
        win = app._settings_win
        texts = [str(w.cget("text")) for w in self._descendants(win._about)] if win is not None else []
        self.check("Instellingen: blok Over met '%s'" % CREDIT, CREDIT in texts and any(VERSION in t for t in texts),
                   "; ".join(texts))
        t = app.tree
        mc0, heat0, tab0 = app.var_multicam.get(), app.var_heat.get(), app.nb_vals.index("current")
        for on in (False, True):
            app.var_multicam.set(on)
            app._sync_multicam_ui()                     # alleen de weergave; analyse en heatmap blijven gelijk
            self.root.update()
            shown = ["#0"] + list(t.cget("displaycolumns"))
            need = sum(int(t.column(c, "width")) for c in shown)
            self.check("Cameralijst past zonder opzij scrollen (multicam %s)" % ("aan" if on else "uit"),
                       need <= t.winfo_width() + 1 and t.winfo_rootx() + t.winfo_width()
                       <= app.list_panel.winfo_rootx() + app.list_panel.winfo_width() + 1,
                       "kolommen %d px, lijst %d px" % (need, t.winfo_width()))
        app.var_multicam.set(mc0)
        app._sync_multicam_ui()
        app.var_heat.set(heat0)
        app.nb_vals.select(tab0)
        self.root.update()
        self.check("Updates zit in Instellingen (niet meer in de menubalk)", "updates" not in app.menu_btns and
                   win is not None and str(win._btn_updates.cget("text")).startswith("Updates"))
        if win is not None:
            win._btn_updates.invoke()
            self.root.update()
            uw = app._updates_win
            self.check("Instellingen > Updates… opent het venster Updates", uw is not None and uw.winfo_exists())
            if uw is not None and uw.winfo_exists():
                uw.destroy()
        if win is not None:
            win.destroy()
        style = ttk.Style(self.root)
        self.check("knoppen: grijs accent (geen blauw), lettertype voor koppen en knoppen",
                   style.lookup("Accent.TButton", "background").upper() == THEME["prim"].upper() and
                   (FONT_HEAD in str(style.lookup("Soft.TButton", "font")) or FONT_HEAD == FONT_FAMILY),
                   "%s / %s" % (FONT_FAMILY, FONT_HEAD))
        if sys.platform.startswith("win"):
            fams = {f.lower() for f in tkfont.families(self.root)}
            self.check("Windows: Bahnschrift SemiBold gebruikt (als die er is)", FONT_HEAD.lower().startswith(
                "bahnschrift") or not any(f.startswith("bahnschrift") for f in fams), FONT_HEAD)
            self.check("Windows: titelbalk donker/licht gezet", set_titlebar(self.root))
        # laadbalk (v0.027.1-bug): tijdens laden staan balk en tekst stil, niets springt of knippert
        keep_loading = app._loading
        app._loading = True
        app.progress.pack(side="left", padx=(0, 12), before=app.lbl_status)
        pos, texts, bad = set(), set(), []
        for k in range(0, 101, 4):
            app.progress["value"] = k
            app.status("DXF laden – %s… %d%%" % ("lagen lezen" if k < 50 else "heatmapraster maken", k))
            self.root.update()
            app._fit_bars()
            self.root.update()
            pos.add((app.progress.winfo_x(), app.lbl_status.winfo_x()))
            texts.add(app.keys_bar.winfo_ismapped())
            if app.lbl_status.winfo_reqwidth() > app.lbl_status.winfo_width() + 2:
                bad.append(k)
        app.progress.pack_forget()
        app._loading = keep_loading
        self.check("laadbalk: balk en tekst blijven op hun plek tijdens laden", len(pos) == 1, "%d posities" % len(pos))
        self.check("laadbalk: sneltoetsen weg tijdens laden (geen springen)", texts == {False})
        self.check("laadbalk: melding nooit afgekapt", not bad, str(bad[:5]))
        keep = app.lbl_status.cget("text")
        app.status("Klaar.")
        app._fit_bars()
        self.root.update()
        self.check("statusbalk: sneltoetsen zichtbaar bij een korte melding" + ("" if wide else " (ter info)"),
                   app.keys_bar.winfo_ismapped() or not wide)
        app.status("x" * 400)
        app._fit_bars()
        self.root.update()
        self.check("statusbalk: sneltoetsen wijken voor een lange melding", not app.keys_bar.winfo_ismapped())
        app.status(keep)
        app._fit_bars()
        self.shot("zijbalk en statusbalk")

    def t_theme(self):
        """Licht en donker: alles opnieuw gekleurd, niets afgesneden, niets veranderd aan het project; daarna weer
        terug naar het thema waarmee de zelftest begon. Slaat de keuze niet op (save=False)."""
        app = self.app
        start = THEME_KEY[0]
        sel0 = (app.sel, app._left_tab())
        for name in ("light", "dark") if start == "dark" else ("dark", "light"):
            app.set_theme(name, save=False)
            app.render_now()
            self.root.update()
            label = THEME_NAMES[name].lower()
            self.check("thema %s: kleuren gezet" % label, THEME_KEY[0] == name and
                       str(app.canvas.cget("background")).upper() == THEMES[name]["plan_bg"].upper() and
                       ttk.Style(self.root).lookup("Inner.TFrame", "background").upper() == THEMES[name]["card"].upper()
                       and str(app.legend.cget("background")).upper() == THEMES[name]["card"].upper())
            self.check("thema %s: tekeninglijnen en heatmap opnieuw in deze kleur" % label,
                       app._lines is None or app._lines.sig[-1] == name)
            self.check("thema %s: alleen in Instellingen te kiezen (geen knop in de menubalk)" % label,
                       "theme" not in app.menu_btns and not hasattr(app, "btn_theme"))
            if sys.platform.startswith("win"):
                self.check("thema %s: titelbalk van Windows volgt het thema" % label, set_titlebar(self.root))
            res = selftest_layout(app)
            bad = ["%s (%s)" % (n_, i_) for n_, ok_, i_ in res if not ok_]
            self.check("thema %s: lay-out in orde (alle lijsten, eigenschappen, waarden)" % label, not bad,
                       "; ".join(bad)[:300])
            for opener, attr, title in ((app.show_settings, "_settings_win", "Instellingen"),
                                        (app.show_lenses, "_lens_win", "Lenzen vergelijken")):
                opener()
                self.root.update()
                win = getattr(app, attr, None)
                if win is not None and win.winfo_exists():
                    cb = clipped_widgets(win)
                    self.check("thema %s: venster %s niets afgesneden" % (label, title), not cb, "; ".join(cb[:3]))
                    self.check("thema %s: venster %s in themakleur" % (label, title),
                               str(win.cget("background")).upper() == THEMES[name]["bg"].upper())
                    win.destroy()
            self.root.update()
            self.shot("thema %s" % label)
        self.check("wisselen verandert niets aan het project", self.state() == self.start and
                   (app.sel, app._left_tab()) == sel0)
        app.show_settings()
        self.root.update()
        win = app._settings_win
        ok = win is not None and hasattr(win, "_var_theme") and win._var_theme.get() == THEME_NAMES[THEME_KEY[0]]
        if win is not None:
            win.destroy()
        self.check("Instellingen toont het huidige thema", ok)
        if THEME_KEY[0] != start:
            app.set_theme(start, save=False)
            app.render_now()

    def t_dialogs(self):
        app = self.app
        app.show_settings()
        self.root.update()
        win = app._settings_win
        ok = win is not None and win.winfo_exists()
        self.check("venster Instellingen opent", ok)
        if ok:
            self.check("venster Instellingen: niets afgesneden", not clipped_widgets(win), "; ".join(clipped_widgets(win)[:4]))
            self.shot("venster Instellingen", win)
            win.destroy()
        app.show_layers()
        self.root.update()
        self.check("DXF-indeling = onderdeel Wereld in de zijbalk (geen apart venster meer)",
                   app._left_tab() == "world" and app.world_tree.winfo_ismapped() and app._layers_win is None)
        app.show_section(0)
        app._on_left_tab()
        self.root.update()
        self.check("vensters dicht, niets veranderd", self.state() == self.start)

    def t_cameras(self):
        app = self.app
        self.tab(0)
        n = len(app.cameras)
        app.select(0)
        app.add_camera()
        c = app.cameras[-1]
        self.check("+ Camera", len(app.cameras) == n + 1 and app.sel == n and c.name.startswith("Camera "), c.name)
        app.var_name.set("Zelftest-camera")
        app.apply_props()
        self.check("camera hernoemen", c.name == "Zelftest-camera" and app.tree.item(str(n), "text").strip().startswith(
            "Zelftest-camera"), app.tree.item(str(n), "text"))
        bad = []
        for l in LENSES:
            app.var_lens.set(l.name)
            app.apply_props()
            app.render_now()
            an = app.analysis
            rows = dict(camera_value_rows(c, an.stats[n], an))
            if c.lens != l.name or an.cameras[n].lens != l.name or \
                    rows.get(tx("v_fov")) != "%s x %s" % (fmt(l.hfov, 1, "°"), fmt(l.vfov, 1, "°")):
                bad.append(l.name)
        self.check("alle %d lenzen kiezen" % len(LENSES), not bad, ", ".join(bad))
        app.var_lens.set("6 mm")
        app.var_flip.set(True)
        app.apply_props()
        app.render_now()
        rows = dict(camera_value_rows(c, app.analysis.stats[n], app.analysis))
        self.check("ondersteboven aan", c.flip and rows.get(tx("v_flip")) == tx("yes"))
        app.var_flip.set(False)
        app.apply_props()
        x0 = c.x
        app._nudge_cam("x", 1, False)
        self.check("pijltje X (+0,1 m)", abs(c.x - (x0 + NUDGE["x"][0])) < 0.006, (x0, c.x))
        app._nudge_cam("x", -1, True)
        self.check("Shift + pijltje X (-1 m)", abs(c.x - (x0 + NUDGE["x"][0] - 10 * NUDGE["x"][0])) < 0.012, c.x)
        fx, fy = self._free_spot()
        app.set_mode("place")
        self.check("modus plaatsen", app.mode == "place" and "moet hangen" in app.lbl_status.cget("text"))
        p = tuple(int(v) for v in app.w2s(fx - 6, fy - 12))
        app.on_press(SelfTestEvent(*p))
        app.on_release(SelfTestEvent(*p))
        tx_, ty_ = app.s2w(*p)
        self.check("camera plaatsen", app.mode is None and abs(c.x - tx_) < 0.05 and abs(c.y - ty_) < 0.05)
        app.set_mode("aim")
        p = tuple(int(v) for v in app.w2s(fx, fy))
        app.on_press(SelfTestEvent(*p))
        app.on_release(SelfTestEvent(*p))
        app.render_now()
        aim = app.analysis.stats[n].get("aim")
        ax, ay = app.s2w(*p)
        self.check("richten op punt", app.mode is None and aim is not None and math.hypot(aim[0] - ax, aim[1] - ay) < 0.5,
                   "%s m naast het punt" % (fmt(math.hypot(aim[0] - ax, aim[1] - ay), 2) if aim else "-"))
        app.set_mode("place")
        app._escape()
        self.check("Esc annuleert plaatsen", app.mode is None)
        app.dup_camera()
        k = app.cameras[-1]
        self.check("camera kopie", len(app.cameras) == n + 2 and k.name == c.name + " kopie" and abs(k.x - c.x - 1.0) < 1e-9)
        self.check("nieuwe camera's krijgen een eigen kleur", len({cc.color for cc in app.cameras}) == len(app.cameras))
        self.settle()
        self.check("zichtlijn met extra camera's klaar", app.analysis.complete)
        self.shot("extra camera's")
        app.del_camera()
        app.select(n)
        app.del_camera()
        app.select(0)
        self.settle()
        self.check("camera's wissen: alles weer als eerst", len(app.cameras) == n and self.state() == self.start)

    def t_res_target(self):
        app = self.app
        res0, tgt0 = app.var_res.get(), app.var_target.get()
        pxm0 = app.analysis.stats[0].get("aim_pxm")
        app.var_res.set("3840 x 2160")
        app.invalidate("analysis")
        app.render_now()
        pxm1 = app.analysis.stats[0].get("aim_pxm")
        self.check("resolutie 4K = 2x zoveel px/m", pxm0 and pxm1 and abs(pxm1 / pxm0 - 2.0) < 0.01,
                   "%s -> %s" % (fmt(pxm0, 1), fmt(pxm1, 1)))
        app.var_res.set(res0)
        z0 = app.analysis.plane_zs[0]
        app.var_target.set("1,00")
        app.invalidate("analysis")
        app.render_now()
        z1 = app.analysis.plane_zs[0]
        self.check("doelhoogte 1,00 m: doelvlak 0,5 m lager", abs((z0 - z1) - 0.5) < 0.01, "%s -> %s m" % (fmt(z0, 2), fmt(z1, 2)))
        app.var_target.set(tgt0)
        app.invalidate("analysis")
        self.check("terug: zichtlijn klaar", self.settle() and abs(app.analysis.stats[0].get("aim_pxm") - pxm0) < 1e-9)

    def t_layout(self):
        for n, ok, info in selftest_layout(self.app):
            self.check(n, ok, info)
        for k, label in ((0, "tabblad camera's"), (1, "tabblad obstakels"), (2, "tabblad gebieden"),
                         (3, "tabblad personen")):
            self.tab(k)
            self.shot(label)
        self.tab(0)

    def t_fm_window(self):
        app = self.app
        keep = app.cameras[0].to_dict()
        app.select(0)
        app.show_fm_import()
        self.root.update()
        win = app._fm_win
        vars_, var_m, var_f, _o, _w = win._vars
        (x, y, z, rx, ry, rz, hf, mi, fl) = SELFTEST_FM[0][1]
        for k, v in (("X Position", x), ("Y Position", y), ("Z Position", z), ("X Rotation", rx),
                     ("Y Rotation", ry), ("Z Rotation", rz), ("hFov", hf)):
            vars_[k].set(fmt(v, 2))
        var_m.set(mi)
        var_f.set(fl)
        self.root.update()
        out = win._vars[3].get()
        self.check("regel 'Wordt' volgt Mirror/Flip", ("ondersteboven ja" in out) == bool(mi and fl), out[-40:])
        var_f.set(not fl)
        self.root.update()
        out2 = win._vars[3].get()
        self.check("regel 'Wordt' na vinkje om", out2 != out, out2[-40:])
        var_f.set(fl)
        self.root.update()
        bad = clipped_widgets(win)
        self.check("venster Uit Follow-Me: niets afgesneden", not bad, "; ".join(bad[:4]))
        self.shot("venster Uit Follow-Me", win)
        win._apply()
        self.root.update()
        c = app.cameras[0]
        want = fm_to_pose(rx, ry, rz)
        self.check("venster Uit Follow-Me", c.lens == "6 mm" and c.flip and abs(c.pan - want[0] % 360) < 0.05 and
                   abs(c.tilt - want[1]) < 0.05, "lens %s, pan %s, tilt %s, ondersteboven %s" % (
                       c.lens, fmt(c.pan, 2), fmt(c.tilt, 2), "ja" if c.flip else "nee"))
        app.cameras[0] = Camera.from_dict(keep)
        app.load_props()
        app.invalidate("analysis")
        self.check("camera teruggezet, zichtlijn klaar", self.settle() and self.state() == self.start)

    def t_showfile(self):
        """v0.034: .fmdShow lezen, camera terugrekenen, vensters, nulpunt; inloggegevens komen nergens terecht."""
        app = self.app
        n0 = len(self.popups)
        grid = [(x * 4.0, y * 4.0, 0.0) for x in range(-4, 5) for y in range(-3, 9)]
        stage = [(x * 2.0, 10.0 + y * 2.0, 1.2) for x in range(-3, 4) for y in range(4)]
        cams = [Camera("a", "6 mm", -5.97, 2.38, 21.58, *fm_to_pose(-36.23, -4.41, -8.82), flip=True),
                Camera("b", "2.3 mm", 0.44, -4.21, 15.53, *fm_to_pose(-51.91, -1.33, -3.20), flip=True),
                Camera("c", "4 mm", 3.0, -25.0, 9.0, *fm_to_pose(-20.0, 1.0, 6.0), flip=False),
                Camera("d", "12 mm", -8.0, -60.0, 14.0, *fm_to_pose(-9.0, 0.5, -6.0), flip=True)]
        path = lambda n: os.path.join(self.tmp, "%s.fmdShow" % n)
        far = lambda a, b: max(abs(a["x"] - b.x), abs(a["y"] - b.y), abs(a["z"] - b.z), abs(a["tilt"] - b.tilt),
                               abs((a["pan"] - b.pan + 180.0) % 360.0 - 180.0), abs((a["roll"] - b.roll + 180.0) % 360.0 - 180.0))
        for c in cams:
            fake_showfile(path(c.name), c, grid + stage, attrs=32 if c.name == "c" else 34)
            t0 = time.perf_counter()
            res = fmd_camera(fmd_read(path(c.name)))
            self.check("nagemaakt showbestand %s, %s: camera exact terug" % (
                c.lens, "ondersteboven" if c.flip else "rechtop"), far(res, c) < 0.005 and res["lens"] == c.lens and
                res["flip"] == c.flip and res["flip_sure"] and not res["warn"], "grootste verschil %.4f, %d punten, %.0f ms" % (
                    far(res, c), res["used"], 1000 * (time.perf_counter() - t0)))
        few = [(5, 1, 0), (5, 6, 0), (0, 0, 0), (-5, 1, 0), (-5, 6, 0)]
        fake_showfile(path("weinig"), cams[1], few, noise=0.8)
        res = fmd_camera(fmd_read(path("weinig")))
        self.check("5 aangeklikte punten (zoals Beth Hart): camera klopt ongeveer, ondersteboven aan met een vraag",
                   far(res, cams[1]) < 1.0 and res["flip"] and not res["flip_sure"] and "Ondersteboven" in res["warn"],
                   "verschil %.2f, %s" % (far(res, cams[1]), res["warn"]))
        fake_showfile(path("matig"), cams[0], grid, noise=8.0)
        res = fmd_camera(fmd_read(path("matig")))
        self.check("punten kloppen matig: waarschuwing", FMD_OK_PX < res["error"] <= FMD_MAX_PX and "maar matig" in res["warn"],
                   "%.1f px" % res["error"])
        bad = {}
        fake_showfile(path("slecht"), cams[0], grid, noise=60.0)
        fake_showfile(path("drie"), cams[0], few[:3])
        fake_showfile(path("ongekalibreerd"), cams[0], grid, calibrated=False)
        fake_showfile(path("andere camera"), cams[0], grid, lens="CV344 - 6mm")
        fake_showfile(path("andere lens"), cams[0], grid, lens="CV574 - 7mm")
        with open(path("a"), "rb") as fh:
            raw = fh.read()
        for n, d in (("leeg", b""), ("tekst", b"dit is geen show" * 20), ("afgekapt", raw[:len(raw) // 2])):
            with open(path(n), "wb") as fh:
                fh.write(d)
        for n in ("slecht", "drie", "ongekalibreerd", "andere camera", "andere lens", "leeg", "tekst", "afgekapt", "bestaat niet"):
            try:
                fmd_camera(fmd_read(path(n)))
                bad[n] = "GEEN FOUT"
            except ShowfileError as exc:
                bad[n] = str(exc)
        self.check("onbruikbare bestanden: geweigerd met uitleg", all(v != "GEEN FOUT" for v in bad.values()),
                   " | ".join("%s: %s" % kv for kv in bad.items()))
        # echte showbestanden bij de testcase (alleen op de laptop; staan nooit op GitHub)
        ex = self.expect if isinstance(self.expect, dict) else {}
        src = os.path.join(os.path.dirname(os.path.abspath(self.fmls)), "bron")
        real = [f for f in (os.listdir(src) if os.path.isdir(src) else []) if f.lower().endswith(".fmdshow")]
        for f in real:
            try:
                res = fmd_camera(fmd_read(os.path.join(src, f)))
            except ShowfileError as exc:
                self.check("echt showbestand lezen", False, exc)
                continue
            c = Camera("t", res["lens"], res["x"], res["y"], res["z"], res["pan"], res["tilt"], res["roll"], flip=res["flip"])
            got = (c.x, c.y, c.z) + tuple(pose_to_fm(c))
            best = min((max(abs(a - float(fm["waarden"][k])) for a, k in zip(got, ("x", "y", "z", "rx", "ry", "rz"))),
                        fm["camera"], fm["lens"]) for fm in ex.get("follow_me", []))
            self.check("echt showbestand = schermafbeelding van Follow-Me (%s)" % best[1], best[0] < 0.02 and
                       best[2] == res["lens"] and res["flip"], "grootste verschil %.3f, %d punten, afwijking %.2f px" % (
                           best[0], res["used"], res["error"]))
            pts = fmd_read(os.path.join(src, f))["points"]
            self.check("echt showbestand: nulpunt past bij de tekening, 200 m verschoven niet",
                       not origin_warning(pts, app.stage.bbox, (0, 0, 0, 0)) and
                       origin_warning(pts, app.stage.bbox, (200, 0, 0, 0)))
        if not real:
            self.check("echt showbestand: niet aanwezig bij deze testcase", True)
        # nulpunt
        org = (10.0, 5.0, 1.0, 90.0)
        res = fmd_camera(fmd_read(path("a")))
        w = fm_pose_to_world(res, org)
        c = Camera("t", w["lens"], w["x"], w["y"], w["z"], w["pan"], w["tilt"], w["roll"], flip=w["flip"])
        back = fm_camera(c, org)
        self.check("nulpunt: naar de tekening en terug geeft dezelfde camera; punt (0, 1) draait 90° met de klok mee",
                   far(res, back) < 1e-6 and max(abs(a - b) for a, b in zip(fm_point_to_world(0, 1, 0, org), (11, 5, 1))) < 1e-9)
        g = stage[17]
        q1 = PosedCamera(fm_camera(c, org), (1920, 1080)).project(*g)
        q2 = PosedCamera(c, (1920, 1080)).project(*fm_point_to_world(*g, org))
        self.check("nulpunt: camera en podium schuiven samen, het camerabeeld blijft gelijk", math.hypot(
            q1[0] - q2[0], q1[1] - q2[1]) < 1e-6)
        self.check("nulpunt: onzin wordt 0", valid_origin(None) == valid_origin("x") == valid_origin([1, 2]) == (0, 0, 0, 0))
        # venster: meerdere bestanden, eerst laten zien
        keep = (filedialog.askopenfilenames, filedialog.askopenfilename)
        filedialog.askopenfilenames = lambda *a, **k: (path("a"), path("weinig"), path("tekst"))
        filedialog.askopenfilename = lambda *a, **k: path("a")
        n_cam = len(app.cameras)
        app._show_win = None
        app.btn_show.invoke()
        self.wait(lambda: app._show_win is not None, 30)
        win = app._show_win
        self.root.update()
        labels = []

        def walk(x):
            for ch in x.winfo_children():
                if ch.winfo_class() in ("TLabel", "TButton"):
                    labels.append(str(ch.cget("text")))
                walk(ch)
        walk(win)
        shown = " ".join(labels)
        self.check("venster: 2 camera's en 1 geweigerd bestand, nog niets toegevoegd", len(win._items) == 2 and
                   len(app.cameras) == n_cam and "2 camera's toevoegen" in shown and "geen showbestand" in shown, shown[:200])
        self.check("venster Uit showbestand: niets afgesneden", not clipped_widgets(win), "; ".join(clipped_widgets(win)[:4]))
        self.shot("venster Uit showbestand", win)
        app._hist_check(force=True)
        win._apply()
        self.settle()
        app._hist_check(force=True)
        new = app.cameras[n_cam:]
        names = [c.name for c in app.cameras]
        self.check("camera's toegevoegd met de volgende vrije naam", len(new) == 2 and len(set(names)) == len(names) and
                   all(re.match(r"Camera \d+$", c.name) for c in new) and
                   far({k: getattr(new[0], k) for k in ("x", "y", "z", "pan", "tilt", "roll")}, cams[0]) < 0.01,
                   ", ".join(names))
        app.undo()
        self.settle()
        self.check("Ctrl+Z haalt ze weer weg", len(app.cameras) == n_cam)
        # één ongebruikte startcamera maakt plaats
        keep_c, keep_f = app.cameras, app._first_cam
        app.cameras = [Camera("Camera 1", "4 mm")]
        app._first_cam = app.cameras[0].to_dict()
        app._add_show_cameras([dict(res)])
        one = [c.name for c in app.cameras]
        app.cameras[0].x += 1.0
        app._add_show_cameras([dict(res)])
        two = [c.name for c in app.cameras]
        app.cameras, app._first_cam = keep_c, keep_f
        app.refresh_tree()
        app.select(0)
        self.check("nieuw project: startcamera wordt vervangen, een gebruikte camera niet", one == ["Camera 1"] and
                   two == ["Camera 1", "Camera 2"], "%s / %s" % (one, two))
        # venster Uit Follow-Me
        c0 = app.cameras[0].to_dict()
        app.show_fm_import()
        win = app._fm_win
        win._pick()
        self.root.update()
        v = {k: x.get() for k, x in win._vars[0].items()}
        self.check("Uit Follow-Me: showbestand vult de velden", v["X Position"] == "-5,97" and v["X Rotation"] == "-36,23" and
                   v["Z Rotation"] == "-8,82" and win._vars[1].get() and win._vars[2].get() and
                   "klopt binnen" in win._vars[3].get() and not win._vars[4].get(), "%s  •  %s" % (v, win._vars[3].get()))
        self.check("venster Uit Follow-Me met showbestand: niets afgesneden", not clipped_widgets(win),
                   "; ".join(clipped_widgets(win)[:4]))
        self.shot("venster Uit Follow-Me (showbestand)", win)
        for k, x in enumerate(("400", "0", "0", "0")):
            win._origin_vars[k].set(x)
        self.root.update()
        self.check("nulpunt past niet bij de tekening: melding", "nulpunt" in win._vars[4].get().lower(), win._vars[4].get())
        for k, x in enumerate(("10", "5", "1", "90")):
            win._origin_vars[k].set(x)
        win._apply()
        self.root.update()
        fv = fm_values(app.cameras[0])
        self.check("nulpunt toegepast en onthouden; de PDF houdt de waarden van Follow-Me", FM_ORIGIN[0] == org and
                   abs(app.cameras[0].x - w["x"]) < 0.01 and abs(fv["x"] + 5.97) < 0.011 and abs(fv["rz"] + 8.82) < 0.011,
                   "tekening X %s, Follow-Me X %s" % (fmt(app.cameras[0].x, 2), fmt(fv["x"], 2)))
        keep_path = app.project_path
        app.project_path = os.path.join(self.tmp, "nulpunt.fmls")
        app.save_project()
        with open(app.project_path, "r", encoding="utf-8") as fh:
            saved = fh.read()
        app.project_path = keep_path
        d = json.loads(saved)
        self.check("nulpunt staat in het project; oud project = 0", project_from_dict(d)["fm_origin"] == org and
                   project_from_dict({})["fm_origin"] == (0, 0, 0, 0))
        # inloggegevens
        try:
            with open(os.path.join(app_data_dir(), "crash.log"), "r", encoding="utf-8", errors="replace") as fh:
                log = fh.read()
        except OSError:
            log = ""
        everything = " ".join([shown, saved, log, json.dumps(app.settings), str(app._status_full), " ".join(bad.values()),
                               repr(fmd_read(path("a"))), " ".join(str(q) for q in self.popups[n0:]), str(v)])
        self.check("inloggegevens uit het showbestand komen nergens terecht", FAKE_SECRETS[1].encode() in raw and
                   not any(x in everything for x in FAKE_SECRETS))
        filedialog.askopenfilenames, filedialog.askopenfilename = keep
        FM_ORIGIN[0] = valid_origin(None)
        app.settings.pop("last_show_dir", None)
        app.cameras[0] = Camera.from_dict(c0)
        app.load_props()
        app.refresh_tree()
        app.invalidate("analysis")
        self.check("terug als eerst", self.settle() and self.state() == self.start)

    def t_drag(self):
        """Camera 3 s slepen zoals met de muis (60 bewegingen per seconde) met het meetlog aan."""
        app = self.app
        ci = len(app.cameras) - 1
        keep = app.cameras[ci].to_dict()
        self.tab(0)
        was_on = app._perf is not None
        if not was_on:
            app.toggle_perf()
        n0 = len(app._perf_rows)
        cam = app.cameras[ci]
        ev = self.ev(cam.x, cam.y)
        app.on_press(ev)
        st = {"k": 0, "coarse": [], "voorl": []}

        def move():
            if st["k"] >= 180:
                st["done"] = True
                return
            st["k"] += 1
            ev.x += 1 if (st["k"] // 45) % 2 == 0 else -1
            app.on_drag(ev)
            if st["k"] % 20 == 10 and app.analysis is not None:
                st["coarse"].append(app.analysis.grid.coarse)
                st["voorl"].append("Voorlopige" in app.lbl_total.cget("text"))
            self.root.after(16, move)

        self.root.after(16, move)
        self.wait(lambda: st.get("done"), 60)
        self.shot("tijdens slepen (grof raster)")
        big = self.fine_cells > COARSE_MAX
        self.check("grof raster tijdens slepen alleen bij een grote heatmap (> %d cellen)" % COARSE_MAX,
                   st["coarse"] and all(c == big for c in st["coarse"]),
                   "%d cellen, %d van %d metingen grof" % (self.fine_cells, sum(st["coarse"]), len(st["coarse"])))
        self.check("waarden 'Voorlopige' tijdens slepen alleen bij grof raster", st["voorl"] and any(st["voorl"]) == big)
        app.on_release(ev)
        self.root.update()
        self.rows = app._perf_rows[n0:]
        summ = perf_summary(self.rows)
        if not was_on:
            app.toggle_perf()
        try:
            rate = float(summ.split("Samenvatting: ")[1].split(" ")[0])
        except (IndexError, ValueError):
            rate = 0.0
        self.speed("snelheid slepen >= 8 per seconde", rate >= 8, summ.replace("\n", " |"))
        log = os.path.join(app_data_dir(), "perf.log")
        try:
            with open(log, "r", encoding="utf-8") as fh:
                logtxt = fh.read()
        except OSError:
            logtxt = ""
        self.check("meetlog-bestand perf.log geschreven", "Samenvatting:" in logtxt, log)
        app.render_now()
        an = app.analysis
        self.check("fijn raster na loslaten", an is not None and not an.grid.coarse and an.grid.res == GRID_RES,
                   "%d cellen" % (len(an.cells) if an else 0))
        t0 = time.perf_counter()
        self.check("zichtlijn na verplaatsen klaar", self.settle(), "%.1f s" % (time.perf_counter() - t0))
        app.cameras[ci] = Camera.from_dict(keep)
        app.load_props()
        app.invalidate("analysis")
        self.check("camera teruggezet", self.settle() and self.state() == self.start)

    def t_sightline(self):
        app = self.app
        g = globals()
        orig_u, orig_b = g["occlusion_update"], g["occlusion_bins_steps"]
        cnt = {"cells": 0, "bins": 0}

        def spy_u(entry, n, idxs, result):
            cnt["cells"] += len(idxs)
            return orig_u(entry, n, idxs, result)

        def spy_b(*a, **k):
            cnt["bins"] += 1
            return (yield from orig_b(*a, **k))

        def reset():
            cnt["cells"] = 0
            cnt["bins"] = 0

        def visible(i=0):
            return [k for k, v in enumerate(app.analysis.raw[i]) if v is not None]

        g["occlusion_update"], g["occlusion_bins_steps"] = spy_u, spy_b
        keep = app.cameras[0].to_dict()
        try:
            self.tab(0)
            app.select(0)
            cam = app.cameras[0]
            an = app.analysis
            self.check("status 'berekend'", app.sightline.status(an, False, True) == (
                "Zichtlijn met obstakels: berekend", "ok") if an.occ_sig is not None else True)
            # pannen: alleen nieuw zichtbare cellen
            pan0 = cam.pan
            for dp in (25, 45, 90, 135):
                entry = app.sightline.masks.get(app.analysis.occ_keys[0])
                state = entry[1] if entry else None
                cam.pan = (pan0 + dp) % 360
                app.load_props()
                app.invalidate("analysis")
                app.render_now()
                vis = visible()
                expect = sum(1 for k in vis if state is None or state[k] == OCC_UNKNOWN)
                if expect:
                    break
            reset()
            t0 = time.perf_counter()
            self.settle()
            self.check("pannen: alleen de nieuw zichtbare cellen", cnt["cells"] == expect and cnt["bins"] <= 1,
                       "pan +%d°: %d gerekend, %d nieuw, indeling %s, %.1f s" % (
                           dp, cnt["cells"], expect, "opnieuw (niet meer in geheugen)" if cnt["bins"] else "bewaard",
                           time.perf_counter() - t0))
            cam.pan = pan0
            app.load_props()
            app.invalidate("analysis")
            reset()
            self.settle()
            self.check("terugdraaien: niets opnieuw", cnt["cells"] == 0, cnt["cells"])
            # verplaatsen: alles opnieuw voor deze camera
            x_start = cam.x
            cam.x += 1.0
            app.load_props()
            app.invalidate("analysis")
            reset()
            t0 = time.perf_counter()
            self.settle()
            self.check("verplaatsen: nieuwe indeling + alle cellen in beeld", cnt["bins"] == 1 and
                       cnt["cells"] == len(visible()), "%d indeling, %d van %d cellen, %.1f s" % (
                           cnt["bins"], cnt["cells"], len(visible()), time.perf_counter() - t0))
            cam.x = x_start
            app.load_props()
            app.invalidate("analysis")
            reset()
            self.settle()
            self.check("terug naar oude plek: niets opnieuw", cnt["cells"] == 0 and self.state() == self.start, cnt["cells"])
            # blok tussen camera en beeldmidden
            blocked0 = app.analysis.stats[0].get("blocked", 0.0)
            aim = app.analysis.stats[0].get("aim")
            if not aim:
                self.check("camera 1 richt op de vloer (voor bloktest)", False)
                return
            bx, by = cam.x + (aim[0] - cam.x) * 0.6, cam.y + (aim[1] - cam.y) * 0.6
            n_obst = len(app.obstacles)
            self.tab(1)
            app.blocks.from_rubber(bx - 2, by - 0.5, bx + 2, by + 0.5)
            o = app.obstacles[-1]
            o.rot = (math.degrees(math.atan2(aim[0] - cam.x, aim[1] - cam.y)) + 90.0) % 360.0
            o.h = max(3.0, 0.8 * (cam.z - o.z))
            app.blocks.load()
            app.blocks.refresh()
            app.blocks.invalidate()
            reset()
            t0 = time.perf_counter()
            self.settle()
            npos = len({(round(c.x, 4), round(c.y, 4), round(c.z, 4)) for c in app.cameras})
            self.check("blok erbij: alle camera's opnieuw", cnt["bins"] == npos and
                       cnt["cells"] == sum(len(visible(i)) for i in range(len(app.cameras))) and app.analysis.complete,
                       "%d indelingen (%d posities), %d cellen, %.1f s" % (cnt["bins"], npos, cnt["cells"],
                                                                         time.perf_counter() - t0))
            blocked1 = app.analysis.stats[0].get("blocked", 0.0)
            self.check("blok blokkeert het zicht", blocked1 > blocked0 + 0.1, "%.1f%% -> %.1f%%" % (blocked0, blocked1))
            self.shot("blok blokkeert het zicht")
            # exacte controle (zelfde als de oude brute-force)
            an = app.analysis
            vis = visible()
            tris = occluder_triangles(app.stage, an.obstacles)
            t0 = time.perf_counter()
            ref = occlusion_mask(tris, (cam.x, cam.y, cam.z), [an.cells[k] for k in vis], None)
            d = sum(1 for k, r in zip(vis, ref) if bool(an.masks[0][k]) != bool(r))
            self.check("zichtlijn = exacte berekening", d <= len(vis) * 0.006,
                       "%d verschillen op %d cellen (grens 0,6%%), %.1f s" % (d, len(vis), time.perf_counter() - t0))
            # blok hernoemen: niets opnieuw
            reset()
            app.blocks.var_name.set("Zelftest-blok")
            app.blocks.apply()
            app.render_now()
            self.check("blok hernoemen: zichtlijn blijft klaar", app.analysis.complete and cnt["cells"] == 0)
            # afmaken voor PDF (zonder achtergrondberekening)
            cam.x += 0.5
            app.load_props()
            app.invalidate("analysis")
            app.render_now()
            was = app.analysis.complete
            t0 = time.perf_counter()
            app.finish_occlusion()
            self.check("afmaken voor PDF", not was and app.analysis.complete and not app.sightline.busy,
                       "%.1f s" % (time.perf_counter() - t0))
            cam.x = x_start
            app.load_props()
            # blok weg: alles weer als eerst (uit het geheugen)
            app.blocks.select(len(app.obstacles) - 1)
            app.blocks.delete()
            reset()
            self.settle()
            self.check("blok weg: alles weer als eerst", len(app.obstacles) == n_obst and self.state() == self.start and
                       abs(app.analysis.stats[0].get("blocked", 0.0) - blocked0) < 1e-6, "%d cellen opnieuw" % cnt["cells"])
        finally:
            g["occlusion_update"], g["occlusion_bins_steps"] = orig_u, orig_b
            if self.state() != self.start:
                app.cameras[0] = Camera.from_dict(keep)
                app.load_props()
                app.invalidate("analysis")
                self.settle()
            self.tab(0)

    def t_bins(self):
        """Per camera blijft de vlakken-indeling bewaard (max Sightline.MAX_BINS): camera 2 verslepen mag de
        indeling van camera 1 niet weggooien."""
        app = self.app
        g = globals()
        orig_b = g["occlusion_bins_steps"]
        cnt = {"bins": 0}

        def spy_b(*a, **k):
            cnt["bins"] += 1
            return (yield from orig_b(*a, **k))

        keep = [c.to_dict() for c in app.cameras]
        app.select(0)
        while len(app.cameras) < 2:
            app.dup_camera()
            app.cameras[-1].x += 4.0
        app.load_props()
        app.invalidate("analysis")
        self.settle()
        c1 = app.cameras[0]
        pan1 = c1.pan
        c1.pan = (pan1 + 40) % 360              # camera 1 eerst laten rekenen: zijn indeling staat dan in het geheugen
        app.invalidate("analysis")
        self.settle()
        g["occlusion_bins_steps"] = spy_b
        try:
            c2 = app.cameras[1]
            c2.x += 1.5
            app.invalidate("analysis")
            cnt["bins"] = 0
            self.settle()
            self.check("camera 2 verplaatst: één nieuwe indeling", cnt["bins"] == 1, cnt["bins"])
            c1.pan = (pan1 + 80) % 360
            app.invalidate("analysis")
            cnt["bins"] = 0
            self.settle()
            self.check("daarna camera 1 pannen: indeling van camera 1 nog bewaard", cnt["bins"] == 0, cnt["bins"])
            for k in range(3):
                app.select(0)
                app.dup_camera()
                app.cameras[-1].x += 3.0 * (k + 1)
                app.cameras[-1].y += 2.0
            app.invalidate("analysis")
            self.settle()
            kept = app.sightline.bins_kept()
            self.check("geheugen: nooit meer dan %d indelingen" % Sightline.MAX_BINS, kept <= Sightline.MAX_BINS,
                       "%d bewaard bij %d camera's" % (kept, len(app.cameras)))
        finally:
            g["occlusion_bins_steps"] = orig_b
            app.cameras[:] = [Camera.from_dict(d) for d in keep]
            app.refresh_tree()
            app.select(0)
            app.invalidate("analysis")
            self.settle()
        self.check("terug als eerst", self.state() == self.start)

    def _shape_scenario(self, ss, other):
        """Gezamenlijke controles voor blokken en gebieden (ss) -> de nieuwe vorm."""
        app = self.app
        cx, cy = self._free_spot()
        noun = ss.NOUN
        n0 = len(ss.items)
        ss.add()
        self.root.update()
        self.check("+ knop: tekenmodus en eigen tabblad", app.mode == "draw_" + ss.KEY and app._left_tab() == ss.KEY)
        app._escape()
        self.check("Esc annuleert tekenen", app.mode is None and len(ss.items) == n0)
        ss.add()
        w, d = (12.0, 6.0) if ss.KEY == "zone" else (4.0, 1.0)
        p0, p1 = app.w2s(cx - w / 2, cy - d / 2), app.w2s(cx + w / 2, cy + d / 2)
        self.drag(p0, p1)
        app.render_now()
        o = ss.items[-1]
        view = (app.view_s, app.view_ox, app.view_oy)
        if app.view_s < 40:                     # inzoomen, zodat de grepen niet over elkaar liggen
            app.zoom_at(*app.w2s(o.x, o.y), 40.0 / app.view_s)
            self.root.update()
        self.check("%s trekken %s x %s m" % (noun, fmt(w, 0), fmt(d, 0)), len(ss.items) == n0 + 1 and
                   abs(o.w - w) < 0.15 and abs(o.d - d) < 0.15, "%s x %s" % (fmt(o.w, 2), fmt(o.d, 2)))
        self.check("nieuwe naam '%s %d'" % (ss.NEW_NAME, n0 + 1), o.name.startswith(ss.NEW_NAME + " "), o.name)
        self.check("focus in naamveld", self.root.focus_get() == ss.ent_name)
        self.check("in de lijst met maat", ss.tree.item(str(len(ss.items) - 1), "values")[0] == ss.size_text(o),
                   ss.tree.item(str(len(ss.items) - 1), "values"))
        ss.var_name.set("Zelftest-%s" % noun)
        ss.apply()
        self.check("naam typen + Enter", o.name == "Zelftest-%s" % noun and
                   ss.tree.item(str(len(ss.items) - 1), "text").strip() == o.name)
        self.root.focus_set()
        self.check("grepen alleen op eigen tabblad", bool(app.canvas.find_withtag("handle")))
        self.tab(0 if ss.KEY == "zone" else 2)
        own = set(app.canvas.find_withtag(ss.KEY)) & set(app.canvas.find_withtag("handle"))
        hd = app._handle_at(*app._rot_handle_pos(o)[1])
        self.check("geen grepen op ander tabblad", not own and (hd is None or hd[0] != ss.KEY))
        ss.show_tab()
        self.root.update()
        self.check("titel eigenschappen", app.lbl_props.cget("text") == ss.PROPS_TITLE, app.lbl_props.cget("text"))
        # hoekgreep: overkant blijft staan
        opp = [h[2] for h in shape_handles(o) if h[0] == -1 and h[1] == -1][0]
        hp = [h[2] for h in shape_handles(o) if h[0] == 1 and h[1] == 1][0]
        w, d = o.w, o.d
        p = app.w2s(*hp)
        hd = app._handle_at(*p)
        self.check("hoekgreep gevonden", hd is not None and hd[0] == ss.KEY and hd[2] == 1 and hd[3] == 1, hd)
        self.drag(p, app.w2s(hp[0] + 3, hp[1] + 2))
        opp2 = [h[2] for h in shape_handles(o) if h[0] == -1 and h[1] == -1][0]
        self.check("hoekgreep: groter, overkant blijft", abs(o.w - (w + 3)) < 0.2 and abs(o.d - (d + 2)) < 0.2 and
                   math.hypot(opp[0] - opp2[0], opp[1] - opp2[1]) < 0.1, "%s x %s" % (fmt(o.w, 2), fmt(o.d, 2)))
        self.check("velden volgen de greep", ss.vars["w"].get() == fmt(o.w, 2), ss.vars["w"].get())
        # zijgreep: alleen breedte
        hp = [h[2] for h in shape_handles(o) if h[0] == 1 and h[1] == 0][0]
        wb, db = o.w, o.d
        self.drag(app.w2s(*hp), app.w2s(hp[0] - 1.5, hp[1] + 3))
        self.check("zijgreep: alleen breedte", abs(o.w - (wb - 1.5)) < 0.2 and abs(o.d - db) < 1e-9,
                   "%s x %s" % (fmt(o.w, 2), fmt(o.d, 2)))
        # draaigreep: 5° stappen, Shift = 1°
        (_a, r) = app._rot_handle_pos(o)
        hd = app._handle_at(*r)
        self.check("draaigreep gevonden", hd is not None and hd[2] is None, hd)
        app.on_press(SelfTestEvent(*r))
        ang = math.radians(32)
        t = app.w2s(o.x + 6 * math.sin(ang), o.y + 6 * math.cos(ang))
        app.on_drag(SelfTestEvent(*t))
        self.check("draaien in stappen van 5°", abs(o.rot - 30) < 1e-6, o.rot)
        app.on_drag(SelfTestEvent(*t, state=1))
        self.check("Shift = per 1°", abs(o.rot - round(o.rot)) < 1e-9 and abs(o.rot - 32) <= 1.0 and o.rot % 5 != 0, o.rot)
        app.on_release(SelfTestEvent(*t))
        self.root.update()
        # gedraaid: hoekgreep in eigen assen
        ex, _ey = shape_axes(o)
        opp = [h[2] for h in shape_handles(o) if h[0] == -1 and h[1] == -1][0]
        hp = [h[2] for h in shape_handles(o) if h[0] == 1 and h[1] == 1][0]
        wb, db = o.w, o.d
        self.drag(app.w2s(*hp), app.w2s(hp[0] + ex[0] * 2, hp[1] + ex[1] * 2))
        opp2 = [h[2] for h in shape_handles(o) if h[0] == -1 and h[1] == -1][0]
        self.check("gedraaid: hoekgreep in eigen assen", abs(o.w - (wb + 2)) < 0.25 and abs(o.d - db) < 0.15 and
                   math.hypot(opp[0] - opp2[0], opp[1] - opp2[1]) < 0.15, "%s x %s" % (fmt(o.w, 2), fmt(o.d, 2)))
        # grepen naar schermgrootte
        vs = app.view_s
        app.view_s = 8.0 / max(o.w, o.d)
        self.check("grepen: heel klein (< 20 px) -> geen grepen, wel draaigreep",
                   not app._visible_handles(o) and app._handle_at(*app._rot_handle_pos(o)[1]) is not None)
        app.view_s = 30.0 / min(o.w, o.d)
        wpx, dpx = o.w * app.view_s, o.d * app.view_s
        want = 4 + 2 * (wpx >= HANDLE_SIDE_MIN_PX) + 2 * (dpx >= HANDLE_SIDE_MIN_PX)
        self.check("grepen: klein -> hoeken, zijgrepen alleen bij zijden >= %d px" % HANDLE_SIDE_MIN_PX,
                   len(app._visible_handles(o)) == want, "%d grepen (%d x %d px)" % (
                       len(app._visible_handles(o)), wpx, dpx))
        app.view_s = 100.0 / min(o.w, o.d)
        self.check("grepen: groot -> alle 8", len(app._visible_handles(o)) == 8)
        app.view_s = 8.0 / max(o.w, o.d)
        self.check("naam verborgen als hij niet past", not ss.name_fits(o, 9, ss.KEY == "zone"))
        app.view_s = 400.0 / min(o.w, o.d)
        self.check("naam zichtbaar als hij past", ss.name_fits(o, 9, ss.KEY == "zone"))
        app.view_s = vs
        app.areas.draw()
        app.blocks.draw()
        self.root.update()
        # verslepen
        xb, yb = o.x, o.y
        p = app.w2s(o.x, o.y)
        self.drag(p, (p[0] + 40, p[1] - 25))
        self.check("verslepen", math.hypot(o.x - xb, o.y - yb) > 0.5 and ss.vars["x"].get() == fmt(o.x, 2),
                   "%.2f m" % math.hypot(o.x - xb, o.y - yb))
        # direct toepassen tijdens typen (zonder Enter)
        self.check("typen werkt direct door (zonder Enter)", ss.LIVE_TYPING and "<KeyRelease>" in ss.entries["w"].bind())
        ss.vars["w"].set("6,4")
        ss._on_typing(SelfTestEvent(0, 0))
        self.check("na een halve seconde toegepast", self.wait(lambda: abs(o.w - 6.4) < 1e-9, 3), o.w)
        # typen, grenzen en pijltjes
        ss.vars["w"].set("6,5")
        ss.apply()
        self.check("breedte typen (komma)", abs(o.w - 6.5) < 1e-9, o.w)
        ss.vars["d"].set("0,001")
        ss.apply()
        self.check("te klein getypt -> kleinste maat %s m" % fmt(ss.MIN_APPLY, 2), abs(o.d - ss.MIN_APPLY) < 1e-9, o.d)
        ss.vars["d"].set("abc")
        ss.apply()
        self.check("onzin typen verandert niets", abs(o.d - ss.MIN_APPLY) < 1e-9)
        ss.vars["d"].set(fmt(d, 2))
        ss.apply()
        rot0, x0_ = o.rot, o.x
        ss.nudge("rot", 1, False)
        ss.nudge("x", -1, True)
        self.check("pijltjes (1° en Shift = 10 x 0,1 m)", abs(o.rot - (rot0 + 1) % 360) < 1e-6 and abs(o.x - (x0_ - 1.0)) < 0.006,
                   (o.rot, o.x))
        ss.vars["rot"].set("370")
        ss.apply()
        self.check("draaiing 370° -> 10°", abs(o.rot - 10) < 1e-9, o.rot)
        # kopie, plaatsen, wissen
        n1 = len(ss.items)
        ss.dup()
        c = ss.items[-1]
        self.check("kopie", len(ss.items) == n1 + 1 and c.name == o.name + " kopie" and abs(c.x - o.x - ss.DUP_DX) < 1e-9 and
                   ss.sel == n1, c.name)
        app.set_mode("place_" + ss.KEY)
        self.check("plaatsmodus", app.mode == "place_" + ss.KEY and "Klik op de tekening" in app.lbl_status.cget("text"))
        hpts = app._visible_handles(c)
        if hpts:
            hx, hy = hpts[0][2]
            p = tuple(int(v) for v in app.w2s(hx, hy))
            wb = (c.w, c.d)
            app.on_press(SelfTestEvent(*p))
            app.on_release(SelfTestEvent(*p))
            px_, py_ = app.s2w(*p)
            self.check("plaatsen op een greep plaatst (geen maat veranderd)", app.mode is None and (c.w, c.d) == wb and
                       abs(c.x - px_) < 0.05 and abs(c.y - py_) < 0.05)
            app.set_mode("place_" + ss.KEY)
        tx, ty = c.x, c.y + c.d + max(c.w, c.d) + 3.0          # vrije plek, niet op een greep
        p = app.w2s(tx, ty)
        app.on_press(SelfTestEvent(*p))
        app.on_release(SelfTestEvent(*p))
        self.check("plaatsen op de tekening", app.mode is None and abs(c.x - tx) < 0.2 and abs(c.y - ty) < 0.2,
                   (round(c.x, 2), round(c.y, 2)))
        ss.delete()
        self.check("wissen", len(ss.items) == n1 and c not in ss.items and ss.sel == n1 - 1)
        # alleen klikken = standaardmaat
        ss.add()
        p = app.w2s(cx - 4, cy + 4)
        app.on_press(SelfTestEvent(*p))
        app.on_release(SelfTestEvent(*p))
        k = ss.items[-1]
        self.check("alleen klikken = standaardmaat %s x %s m" % (fmt(ss.SMALL[0], 1), fmt(ss.SMALL[1], 1)),
                   len(ss.items) == n1 + 1 and abs(k.w - ss.SMALL[0]) < 1e-9 and abs(k.d - ss.SMALL[1]) < 1e-9)
        ss.delete()
        # lijst kiezen
        if len(ss.items) > 1:
            ss.tree.selection_set("0")
            self.root.update()
            self.check("kiezen in de lijst", ss.sel == 0 and ss.var_name.get() == ss.items[0].name)
            ss.select(len(ss.items) - 1)
        app.view_s, app.view_ox, app.view_oy = view
        app.areas.draw()
        app.blocks.draw()
        app._draw_cameras()
        app.invalidate("heat")
        app._schedule_lines(0)
        self.root.update()
        return o

    def t_areas(self):
        app = self.app
        ss = app.areas
        zn = self._shape_scenario(ss, app.blocks)
        self.settle()
        areas = {a[0]: a for a in app.analysis.stats[0].get("areas", [])}
        self.check("gebied telt mee in de heatmap", zn.name in areas, list(areas))
        self.check("camera 1 ziet het gebied (dekking > 0)", zn.name in areas and areas[zn.name][1] > 0,
                   "%s (%s)" % (fmt(areas[zn.name][1], 1, "%"), fmt(areas[zn.name][2], 0, "m²")) if zn.name in areas else "-")
        self.shot("gebied getekend")
        sig = app.analysis.grid.sig
        app.areas.var_name.set("Zelftest-gebied 2")
        app.areas.apply()
        app.render_now()
        self.check("gebied hernoemen: zichtlijn blijft klaar", app.analysis.complete and zn.name == "Zelftest-gebied 2")
        app.areas.var_level.set(ZONE_LEVEL_LABEL["bottom"])
        app.areas.apply()
        self.check("onderste vloer: pijltje in de lijst", zn.level == "bottom" and "↓" in ss.size_text(zn) and
                   "↓" in ss.tree.item(str(ss.sel), "values")[0])
        app.areas.var_level.set(ZONE_LEVEL_LABEL["top"])
        app.areas.apply()
        zn.x += 3.0
        app.areas.load()
        app.areas.invalidate()
        self.settle()
        self.check("gebied verschuiven: heatmap opnieuw", app.analysis.grid.sig != sig and app.analysis.complete)
        app.areas.var_pdfname.set(False)
        app.areas.apply()
        self.check("'Naam in PDF' uit", zn.pdf_name is False)
        app.areas.var_pdfname.set(True)
        app.areas.apply()
        ss.delete()
        self.settle()
        self.check("gebied weg: alles weer als eerst", self.state() == self.start)
        self.tab(0)

    def t_polygon(self):
        """Gebied met vrije vorm: rekenwerk, tekenen met klikken (afsluiten op 3 manieren), maat/draaien schaalt
        de vorm mee, opslaan, en 'Uit tekening…' (v0.035)."""
        app = self.app
        ss = app.areas
        n0 = len(ss.items)
        # rekenwerk
        sq = zone_from_polygon("t", [(0, 0), (20, 0), (20, 10), (10, 4), (0, 10)], 1.0)
        self.check("vrije vorm: binnen/buiten (holle V)", sq.contains(10, 2) and not sq.contains(10, 8) and
                   sq.contains(2, 8) and not sq.contains(25, 5))
        self.check("vrije vorm: oppervlakte", abs(polygon_area(sq.corners()) - 140.0) < 1e-6,
                   fmt(polygon_area(sq.corners()), 1))
        back = HeatZone.from_dict(json.loads(json.dumps(sq.to_dict())))
        self.check("vrije vorm: opslaan en lezen", back.key() == sq.key() and back.poly is not None)
        rect = HeatZone("r", 10, 5, 20, 10)
        self.check("rechthoek blijft rechthoek (geen 'pts' in het bestand)", "pts" not in rect.to_dict())
        sq.w *= 2.0
        self.check("breedte x2 -> oppervlakte x2", abs(polygon_area(sq.corners()) - 280.0) < 1e-6)
        sq.w /= 2.0
        sq.rot = 90.0
        self.check("draaien houdt de oppervlakte", abs(polygon_area(sq.corners()) - 140.0) < 1e-6)
        segs = [(0, 0, 10, 0), (10, 0, 10, 10), (10, 10, 0, 10), (0, 10, 0, 6), (0, 5.6, 0, 0)]
        out = outline_from_segments(segs)
        self.check("omtrek uit lijnen met een gat van 0,4 m", out is not None and abs(polygon_area(out) - 100) < 3,
                   fmt(polygon_area(out), 1) if out else "-")
        # tekenen met klikken
        fx, fy = self._free_spot()
        tri = [(fx - 5, fy - 2), (fx + 5, fy - 2), (fx, fy + 4)]
        for finish in ("eerste punt", "Enter", "dubbelklik"):
            app.set_mode("draw_poly")
            self.check("Vrije vorm: tekenmodus (%s)" % finish, app.mode == "draw_poly" and app._left_tab() == "zone")
            for x, y in tri:
                app.on_press(SelfTestEvent(*app.w2s(x, y)))
                app.on_release(SelfTestEvent(*app.w2s(x, y)))
            mx, my = app.w2s(fx + 8, fy + 8)
            app.on_motion(SelfTestEvent(mx, my))
            self.check("stippellijn tijdens tekenen", bool(app.canvas.find_withtag("rubber")))
            if finish == "eerste punt":
                app.on_press(SelfTestEvent(*app.w2s(*tri[0])))
            elif finish == "Enter":
                app._finish_poly()
            else:
                p = app.w2s(*tri[-1])
                app.on_press(SelfTestEvent(*p))
                app._finish_poly()
            self.root.update()
            zn = ss.items[-1] if len(ss.items) > n0 else None
            want = polygon_area([app.s2w(*app.w2s(x, y)) for x, y in tri])
            self.check("afsluiten met %s -> driehoek" % finish, zn is not None and zn.poly and len(zn.poly) == 3 and
                       abs(polygon_area(zn.corners()) - want) < 0.05 * want and app.mode is None,
                       "%s m²" % fmt(polygon_area(zn.corners()), 1) if zn else "-")
            if zn is not None and len(ss.items) > n0:
                ss.select(len(ss.items) - 1)
                ss.delete()
        app.set_mode("draw_poly")
        for x, y in tri[:2]:
            app.on_press(SelfTestEvent(*app.w2s(x, y)))
        app._escape()
        self.check("Esc annuleert vrije vorm", app.mode is None and len(ss.items) == n0 and
                   not app.canvas.find_withtag("rubber"))
        app.set_mode("draw_poly")
        for x, y in tri[:2]:
            app.on_press(SelfTestEvent(*app.w2s(x, y)))
        app._finish_poly()
        self.check("2 punten = geen gebied", len(ss.items) == n0)
        # vrije vorm in de heatmap, verslepen, grepen, velden
        app.set_mode("draw_poly")
        for x, y in tri:
            app.on_press(SelfTestEvent(*app.w2s(x, y)))
        app._finish_poly()
        zn = ss.items[-1]
        ss.var_name.set("Zelftest-vrije-vorm")
        ss.apply()
        self.settle()
        areas = {a[0]: a for a in app.analysis.stats[0].get("areas", [])}
        self.check("vrije vorm telt mee in de heatmap", zn.name in areas and areas[zn.name][2] > 0,
                   areas.get(zn.name))
        a0 = polygon_area(zn.corners())
        ss.vars["w"].set(fmt(zn.w * 2, 2))
        ss.apply()
        self.check("breedte typen schaalt de vorm", abs(polygon_area(zn.corners()) - 2 * a0) < 0.05 * a0)
        x0 = zn.x
        p = app.w2s(zn.x, zn.y - 0.5)
        self.drag(p, (p[0] + 30, p[1]))
        self.check("vrije vorm verslepen", abs(zn.x - x0) > 0.3 and len(zn.poly) == 3)
        self.shot("vrije vorm")
        ss.delete()
        # omtrek uit de tekening: 'Uit tekening…' (v0.035), één blok, meer blokken samen, eilanden
        box = lambda x, y, w, d: [(x, y, x + w, y), (x + w, y, x + w, y + d), (x + w, y + d, x, y + d), (x, y + d, x, y)]
        two = merged_outlines([box(0, 0, 10, 8), box(10.3, 0, 6, 8)])
        self.check("twee blokken tegen elkaar (0,3 m ertussen) = één vorm", len(two) == 1 and
                   abs(polygon_area(two[0]) - 130.4) < 3, [fmt(polygon_area(o), 1) for o in two])
        isl = merged_outlines([box(0, 0, 10, 8), box(14, 0, 3, 3), box(16.8, 2, 4, 3)])
        self.check("los eiland = eigen gebied, grootste eerst", len(isl) == 2 and abs(polygon_area(isl[0]) - 80) < 2 and
                   abs(polygon_area(isl[1]) - 20.8) < 2, [fmt(polygon_area(o), 1) for o in isl])
        self.check("één blok met een losse snipper: alleen het blok", len(merged_outlines([box(0, 0, 10, 8) + box(20, 0, 1.5, 1)]))
                   == 1 and merged_outlines([[]]) == [] and merged_outlines([]) == [])
        st = app.stage
        cand = [k for k, v in st.preview.items() if len(v) >= 3]
        exp = (self.expect or {}).get("omtrek")
        if exp:
            key = (exp["soort"], exp["naam"])
        else:
            chosen = [(k, n) for k, n in cand if (k == "L" and n in st.floor_layers) or (k == "B" and n in st.floor_blocks)]
            key = (chosen or sorted(cand, key=lambda k: -len(st.preview[k])) or [None])[0]
        app.show_section(2)
        app._on_left_tab()
        self.root.update()
        self.check("Gebieden: knop 'Uit tekening…' naast Vrije vorm, niets afgekapt", app.btn_zdraw.winfo_ismapped() and
                   not clipped_widgets(self.root, (app.left_inner, app.values)),
                   "; ".join(clipped_widgets(self.root, (app.left_inner, app.values))[:3]))
        self.shot("gebieden, uit tekening")
        if key is None or key not in st.preview or app.scene is None:
            self.check("omtrek uit DXF: geen bruikbare laag in deze DXF", True)
        else:
            app._hist_check(force=True)                       # het wissen hierboven is een eigen stap
            app.btn_zdraw.invoke()
            self.root.update()
            self.check("Uit tekening…: aanwijzen aan, je blijft bij Gebieden", app.mode == "pick" and app.pick_zone and
                       app._left_tab() == "zone" and str(app.btn_zdraw.cget("style")) == "Accent.TButton", app._status_full)
            real = app._pick_at
            app._pick_at = lambda x, y: (0, key)              # altijd dit blok onder de muis
            try:
                app._pick_click(SelfTestEvent(5, 5))
            finally:
                app._pick_at = real
            self.root.update()
            zn = ss.items[n0] if len(ss.items) > n0 else None      # grootste eerst; losse eilanden (B-stage) komen erna
            area = polygon_area(zn.corners()) if zn else 0.0
            ok = exp["m2_min"] <= area <= exp["m2_max"] if exp else area > 0.5
            self.check("klik op %s '%s' = gebied met die vorm" % ("laag" if key[0] == "L" else "blok", key[1]),
                       zn is not None and ok and app.mode is None and not app.pick_zone and
                       app._left_tab() == "zone", "%s m², %d punten%s" % (
                           fmt(area, 0), len(zn.poly) if zn else 0,
                           " (verwacht %s-%s m²)" % (exp["m2_min"], exp["m2_max"]) if exp else ""))
            if zn is not None:
                self.settle()
                self.shot("omtrek uit DXF")
                app.history._last = None
                app._hist_check(force=True)
                app.undo()
                self.root.update()
                self.check("Ctrl+Z haalt het gebied in één keer weg", len(ss.items) == n0, app._status_full)
            while len(ss.items) > n0:
                ss.select(len(ss.items) - 1)
                ss.delete()
            # meer blokken: Shift + klik, Enter; Esc = niets
            def size(k):
                v = st.preview[k]
                return max(max(sg[0] for sg in v) - min(sg[0] for sg in v), max(sg[1] for sg in v) - min(sg[1] for sg in v))
            more = [key] + sorted((k for k in cand if k != key and k[0] == "B" and 1.0 < size(k) < 40.0), key=str)[:1]
            app.btn_zdraw.invoke()
            for t in more:
                app._pick_at = lambda x, y, t=t: (0, t)
                app._pick_click(SelfTestEvent(5, 5, state=1), add=True)
            app._pick_at = real
            chosen = list(app.world_sel)
            said = app._status_full
            app._finish_pick_area()
            self.root.update()
            self.check("Shift + klik verzamelt, Enter maakt het gebied (of losse eilanden)", chosen == more and
                       "gekozen" in said and 1 <= len(ss.items) - n0 <= len(more) and app.mode is None,
                       "%d blokken -> %d gebied(en); %s" % (len(more), len(ss.items) - n0, app._status_full[:90]))
            while len(ss.items) > n0:
                ss.select(len(ss.items) - 1)
                ss.delete()
            app.btn_zdraw.invoke()
            app._escape()
            self.root.update()
            self.check("Esc: geen gebied, knop weer gewoon", len(ss.items) == n0 and not app.pick_zone and
                       str(app.btn_zdraw.cget("style")) == "Soft.TButton" and not app.canvas.find_withtag("picksel"))
            app.world_select([])
        self.settle()
        self.check("terug als eerst", len(ss.items) == n0 and self.state() == self.start)
        self.tab(0)

    def t_blocks(self):
        app = self.app
        ss = app.blocks
        o = self._shape_scenario(ss, app.areas)
        self.settle()
        ss.vars["h"].set("2,5")
        ss.apply()
        self.check("hoogte typen", abs(o.h - 2.5) < 1e-9 and "2,5" in ss.tree.item(str(ss.sel), "values")[0])
        self.shot("blok getekend")
        # blok vastpakken vanaf het camera-tabblad: springt naar obstakels
        self.tab(0)
        p = app.w2s(o.x, o.y)
        if app.cam_at(*p) is None:
            self.drag(p, (p[0] + 20, p[1] + 10))
            self.check("blok slepen vanaf camera-tabblad: tabblad obstakels", app._left_tab() == "obst" and
                       app.obstacles[ss.sel] is o)
        self.tab(1)
        ss.select(app.obstacles.index(o))
        ss.delete()
        self.settle()
        self.check("blok weg: alles weer als eerst", self.state() == self.start)
        self.tab(0)

    def t_persons(self):
        """Meetpoppen: rekenwerk (model, vloer, zichtlijn, meting), tabblad en velden, plaatsen, slepen en draaien
        zonder herberekening, snappen op een blok, (deels) verborgen achter een obstakel, buiten beeld, tekenen in alle
        beelden, opslaan. Aan het eind is alles weer als eerst."""
        app = self.app
        ss = app.persons
        # ---- rekenwerk, zonder project ----
        p = Person("t", 1.0, 2.0, 1.80, 30.0)
        back = Person.from_dict(json.loads(json.dumps(p.to_dict())))
        self.check("persoon: opslaan en lezen", back.key() == p.key() and back.name == "t")
        self.check("persoon: lengte begrensd 0,5 – 2,5 m", Person.from_dict({"h": 0.1}).h == PERSON_MIN_H and
                   Person.from_dict({"h": 9}).h == PERSON_MAX_H and Person.from_dict({"rot": 370}).rot == 10.0)
        mesh = p.mesh(1.0)
        zs = [q[2] for f, _n, _fr in mesh for q in f]
        self.check("3D-poppetje: %d vlakken (max ~40), voeten op de vloer, kruin op 1,80 m" % len(mesh),
                   len(mesh) <= 44 and abs(min(zs) - 1.0) < 1e-9 and abs(max(zs) - 2.8) < 1e-9,
                   "%s – %s m" % (fmt(min(zs), 3), fmt(max(zs), 3)))
        self.check("3D-poppetje: normalen hebben lengte 1", all(abs(math.sqrt(sum(v * v for v in n)) - 1) < 1e-9
                                                               for _f, n, _fr in mesh))
        kid = Person("k", 1.0, 2.0, 0.9, 30.0).mesh(1.0)
        self.check("lengte 0,90 m -> figuur half zo hoog", abs(max(q[2] for f, _n, _fr in kid for q in f) - 1.9) < 1e-9)
        cams = [Camera("a", "6 mm", 0.0, -30.0, 8.0, 0, 0, 0)]
        self.check("kijkt standaard naar de zaal (naar de camera's)", person_default_rot(0, 0, cams) == 180.0 and
                   person_default_rot(0, 0, [Camera("b", "6 mm", 10.0, 0.0, 8.0, 0, 0, 0)]) == 90.0 and
                   person_default_rot(0, 0, []) == 180.0)
        rnd = random.Random(26)
        ok = True
        for _ in range(300):
            x0, y0, x1, y1 = (rnd.uniform(-20, 20) for _k in range(4))
            cells = _segment_cells(x0, y0, x1, y1, 1.0)
            if cells[0] != (math.floor(x0), math.floor(y0)) or cells[-1] != (math.floor(x1), math.floor(y1)):
                ok = False
            if any(abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1 for a, b in zip(cells, cells[1:])):
                ok = False
        self.check("zichtlijn naar personen: vakjes langs de lijn sluiten aan (300 lijnen)", ok)
        wall = Obstacle("w", 0.0, -10.0, 0.0, 6.0, 0.3, 6.0, 0.0)
        idx = OccIndex(wall.triangles())
        self.check("zichtlijn naar personen: muur ertussen = geblokkeerd, ernaast = vrij",
                   idx.blocked((0, -30, 3), (0, 0, 1)) and not idx.blocked((0, -30, 3), (10, 0, 1)) and
                   not idx.blocked((0, -10.1, 3), (0, -20, 1)))
        if app.stage is None:
            return
        # ---- tabblad en velden ----
        self.check("tabblad 'Personen'", app.nb_left.tab(3, "text") == "Personen")
        self.check("knop '+ Persoon'", ss.btn_add.cget("text") == "+ Persoon")
        ss.show_tab()
        self.root.update()
        self.check("titel 'Persoon'", app.lbl_props.cget("text") == "Persoon")
        pos = {"rot": (1, 4), "x": (3, 0), "y": (3, 2), "h": (3, 4)}
        bad = ["%s op %s,%s" % (k, e.grid_info()["row"], e.grid_info()["column"]) for k, e in ss.entries.items()
               if (int(e.grid_info()["row"]), int(e.grid_info()["column"])) != pos[k]]
        self.check("veldvolgorde (naam | kijkrichting / X Y lengte)", not bad and set(ss.entries) == set(pos),
                   "; ".join(bad))
        n0 = len(self.popups)
        app.show_props_help()
        got = self.popups[n0:]
        del self.popups[n0:]
        self.check("hulptekst personen", got and "+ Persoon" in got[0][1] and "Operator" in got[0][1])
        # ---- plaatsen ----
        an = app.analysis
        cam = an.cameras[0]
        fx, fy = self._free_spot()
        ss.add()
        self.check("+ Persoon: klikmodus", app.mode == "draw_person")
        e = self.ev(fx, fy)
        app.on_press(e)
        app.on_release(e)
        self.root.update()
        app.render_now()
        per = ss.current()
        self.check("persoon geplaatst en geselecteerd", per is not None and app.mode is None and
                   per.name.startswith("Persoon") and abs(per.x - fx) < 0.2 and abs(per.y - fy) < 0.2,
                   per.name if per else "-")
        if per is None:
            return
        self.check("kijkt naar de zaal", per.rot == person_default_rot(per.x, per.y, app.cameras), fmt(per.rot, 0))
        z0, on = app.person_floor(per)
        self.check("staat vanzelf op de vloer", ss.var_on.get().startswith(on) and fmt(z0, 2) in ss.var_on.get(),
                   ss.var_on.get())
        info = app.person_info(per, 0)
        pc = PosedCamera(cam, an.res)
        mid = (per.x, per.y, z0 + per.h / 2.0)
        sm = pc.sample(*mid)
        d = [mid[k] - (cam.x, cam.y, cam.z)[k] for k in range(3)]
        sin_t = math.sqrt(d[0] ** 2 + d[1] ** 2) / math.sqrt(sum(v * v for v in d))
        want = info["pxm"] * per.h * sin_t if info and info["pxm"] else None
        self.check("persoon in beeld met lengte in pixels", info is not None and info["frame"] == "in" and
                   info["px"] is not None, person_label(info) if info else "-")
        if info and info["px"] and want:
            self.check("px/m van de persoon = px/m van de heatmap-berekening", sm is not None and
                       abs(sm[2] - info["pxm"]) < 1e-9, "%s px/m" % fmt(info["pxm"], 1))
            self.check("gemeten lengte klopt met px/m x lengte x kanteling (3 %)", abs(info["px"] - want) / want < 0.03,
                       "gemeten %s px, verwacht %s px" % (fmt(info["px"], 1), fmt(want, 1)))
            self.check("kwaliteit volgens de grenzen", info["quality"] == quality_name(info["pxm"]), info["quality"])
        self.check("lijst toont lengte en pixels", "px" in ss.tree.item(str(ss.sel), "values")[0],
                   ss.tree.item(str(ss.sel), "values")[0])
        self.check("veld 'In beeld' per camera", all(c.name in ss.var_cams.get() for c in an.cameras), ss.var_cams.get())
        self.check("tekening: persoon getekend", bool(app.canvas.find_withtag("person")))
        self.check("camerabeeld rechtsboven: persoon getekend", bool(app.view.find_withtag("person")) or
                   info["frame"] == "uit")
        ovals = [app.canvas.coords(i) for i in app.canvas.find_withtag("person") if app.canvas.type(i) == "oval"
                 and not {"phalo", "handle"} & set(app.canvas.gettags(i))]
        self.check("tekening: rondje persoon groot genoeg (straal >= %d px), witte rand en wit naambordje"
                   % PERSON_MIN_PX, ovals and all((c[2] - c[0]) / 2.0 >= PERSON_MIN_PX - 0.01 for c in ovals) and
                   bool(app.canvas.find_withtag("phalo")) and bool(app.canvas.find_withtag("ptag")),
                   "straal %s px" % ", ".join(fmt((c[2] - c[0]) / 2.0, 1) for c in ovals))
        self.check("camerabeeld rechtsboven: witte omlijning en naambordje", info["frame"] == "uit" or (
            bool(app.view.find_withtag("phalo")) and bool(app.view.find_withtag("ptag"))))
        self.shot("personen")
        # ---- slepen en draaien: geen herberekening ----
        an_id = id(app.analysis)
        sp = app.w2s(per.x, per.y)
        x_old = per.x
        self.drag(sp, (sp[0] + 40, sp[1]))
        app.render_now()
        self.check("persoon slepen", per.x > x_old + 0.1 and ss.current() is per, "%s -> %s" % (fmt(x_old, 2), fmt(per.x, 2)))
        self.check("slepen rekent de heatmap niet opnieuw (alleen tekenen)", id(app.analysis) == an_id)
        (_a, (rx, ry)) = app._rot_handle_pos(per)
        hd = app._handle_at(rx, ry)
        self.check("draaigreep (kijkrichting), geen maatgrepen", hd is not None and hd[2] is None and
                   not app._visible_handles(per))
        r_old = per.rot
        self.drag((rx, ry), (sp[0] + 40 + 60, sp[1]))
        self.check("kijkrichting draaien met de greep", per.rot != r_old and abs(per.rot - 90.0) < 0.01,
                   "%s° -> %s°" % (fmt(r_old, 0), fmt(per.rot, 0)))
        ss.vars["h"].set("3,4")
        ss.apply()
        self.check("lengte begrensd bij typen (max 2,50 m)", abs(per.h - PERSON_MAX_H) < 1e-9, fmt(per.h, 2))
        ss.vars["h"].set("1,80")
        ss.apply()
        # ---- snappen op een blok ----
        blk = Obstacle("riser", per.x, per.y, z0, 2.0, 2.0, 0.40, 0.0)
        app.obstacles.append(blk)
        z1, on1 = app.person_floor(per)
        self.check("snapt op het blok eronder (staat erbovenop)", abs(z1 - (z0 + 0.40)) < 1e-9 and "riser" in on1,
                   "%s (%s m)" % (on1, fmt(z1, 2)))
        app.obstacles.remove(blk)
        self.check("blok weg: weer op de vloer", abs(app.person_floor(per)[0] - z0) < 1e-9)
        # ---- (deels) verborgen achter een obstakel ----
        info = app.person_info(per, 0)
        hx, hy = (cam.x + per.x) / 2.0, (cam.y + per.y) / 2.0
        horiz = math.hypot(per.x - cam.x, per.y - cam.y)
        ang = math.degrees(math.atan2(per.x - cam.x, per.y - cam.y))
        if info["frame"] == "in" and horiz > 4.0:
            near = 1.5 / horiz                                   # muur 1,5 m voor de persoon
            wx, wy = per.x + (cam.x - per.x) * near, per.y + (cam.y - per.y) * near

            def ray_z(frac):
                zp = z0 + frac * per.h
                return zp + (cam.z - zp) * near
            top = (ray_z(PERSON_SAMPLES[1]) + ray_z(PERSON_SAMPLES[2])) / 2.0
            low = Obstacle("muur laag", wx, wy, z0 - 0.5, 4.0, 0.2, top - z0 + 0.5, ang)
            app.obstacles.append(low)
            info2 = app.person_info(per, 0)
            self.check("lage muur: deels verborgen (voeten weg, hoofd zichtbaar)", info2["state"] == "deels verborgen"
                       and info2["hidden"][0] and not info2["hidden"][-1], "%s %s" % (info2["state"], info2["hidden"]))
            app.obstacles.remove(low)
            high = Obstacle("muur hoog", hx, hy, -5.0, 6.0, 0.2, cam.z + 20.0, ang)
            app.obstacles.append(high)
            info3 = app.person_info(per, 0)
            self.check("hoge muur: verborgen", info3["state"] == "verborgen" and all(info3["hidden"]), info3["state"])
            app.invalidate("persons")
            app.render_now()
            app._draw_person_view()
            cols = {app.view.itemcget(i, "fill") for i in app.view.find_withtag("person")
                    if app.view.type(i) == "polygon" and not {"phalo", "ptag"} & set(app.view.gettags(i))}
            grey = {person_face_color("#000000", n, True).upper() for _f, n, _fr in per.mesh(z0)}
            self.check("verborgen persoon wordt grijs getekend", cols and all(c.upper() in grey for c in cols),
                       "%d kleuren" % len(cols))
            self.shot("persoon verborgen")
            app.obstacles.remove(high)
            app.invalidate("persons")
            app.render_now()
            self.check("muur weg: weer zichtbaar", app.person_info(per, 0)["state"] in ("zichtbaar", "deels in beeld"),
                       app.person_info(per, 0)["state"])
        else:
            self.check("muur-test overgeslagen (persoon niet volledig in beeld)", True, info["state"])
        # ---- buiten beeld ----
        far = Person("achter", cam.x - 60 * math.sin(math.radians(cam.pan)),
                     cam.y - 60 * math.cos(math.radians(cam.pan)), 1.8, 0.0)
        z2 = app.person_floor(far)[0]
        info4 = person_in_camera(far, z2, cam, an.res)
        self.check("persoon achter de camera: niet in beeld", info4["frame"] == "uit" and
                   person_label(info4) == "niet in beeld", info4["state"])
        # ---- in de aanzichten ----
        for key in ("camera", "front", "side"):
            app.var_view.set(VIEW_LABEL[key])
            app.on_view_change()
            self.wait(lambda: app._aux_gen is None and app._aux_job is None, 120)
            self.root.update()
            self.check("aanzicht %s: persoon getekend" % VIEW_LABEL[key], bool(app.aux.find_withtag("person")))
            self.check("aanzicht %s: witte omlijning en naambordje" % VIEW_LABEL[key],
                       bool(app.aux.find_withtag("phalo")) and bool(app.aux.find_withtag("ptag")))
            if key == "camera":
                self.shot("persoon in camera-aanzicht")
        app.var_view.set(VIEW_LABEL["top"])
        app.on_view_change()
        self.root.update()
        # ---- tweede persoon, kopie, opslaan ----
        ss.dup()
        self.check("kopie van een persoon", len(ss.items) >= 2 and ss.items[-1].name.endswith("kopie"))
        path = os.path.join(self.tmp, "personen.fmls")
        keep_path = app.project_path
        app.project_path = path
        app.save_project()
        app.project_path = keep_path
        try:
            with open(path, "r", encoding="utf-8") as fh:
                saved = json.load(fh).get("persons", [])
        except (OSError, ValueError):
            saved = []
        self.check("personen in het projectbestand", [Person.from_dict(d).key() for d in saved] ==
                   [q.key() for q in ss.items], "%d stuks" % len(saved))
        self.check("oud projectbestand zonder personen", project_from_dict({})["persons"] == [])
        # ---- opruimen ----
        while ss.items:
            ss.select(len(ss.items) - 1)
            ss.delete()
        app.render_now()
        self.check("personen weg: niets meer getekend", not app.canvas.find_withtag("person") and
                   not app.view.find_withtag("person"))
        self.check("niet meegeteld: heatmap en zichtlijn ongewijzigd", self.settle() and self.state() == self.start)
        self.tab(0)

    def t_operator(self):
        """Operator view: monitoren naast elkaar (multicam-groep), Passend past in het vlak, 1:1 = de beeldresolutie
        pixel-op-pixel met schuifbalken, heatmap-punten standaard uit, poppetjes erin."""
        app = self.app
        an = app.analysis
        fx, fy = self._free_spot()
        per = app.persons.new_at(fx, fy, "Operator-test")
        app.root.focus_set()
        app.var_view.set(VIEW_LABEL["operator"])
        app.on_view_change()
        done = self.wait(lambda: app._aux_gen is None and app._aux_job is None, 180)
        self.root.update()
        cw, ch = app.aux.winfo_width(), app.aux.winfo_height()
        imgs = app._aux_imgs
        self.check("operator view: knoppen 1:1 en Heatmap-punten zichtbaar", app.btn_one.winfo_ismapped() and
                   app.chk_opdots.winfo_ismapped())
        self.check("heatmap-punten standaard uit", not app.var_opdots.get())
        tb = app.tool_bar
        app._fit_bars()
        need = sum(c.winfo_reqwidth() for c in tb.winfo_children() if c.winfo_ismapped())
        self.check("werkbalk past in operator view (geen heatmap-keuze)", need <= tb.winfo_width() and
                   not app.cmb_heat.winfo_ismapped(), "%d van %d px" % (need, tb.winfo_width()))
        self.check("Passend: één monitor, 16:9, past in het vlak", done and len(imgs) == 1 and
                   abs(imgs[0].width() / float(imgs[0].height()) - an.res[0] / float(an.res[1])) < 0.02 and
                   imgs[0].width() <= cw and imgs[0].height() <= ch,
                   "%dx%d in %dx%d" % (imgs[0].width(), imgs[0].height(), cw, ch) if imgs else "-")
        self.check("operator view: poppetje getekend", bool(app.aux.find_withtag("person")))
        self.shot("operator view passend")
        key_off = app._aux_key
        app.var_opdots.set(True)
        app._schedule_aux(1)
        self.wait(lambda: app._aux_job is None and app._aux_gen is None and app._aux_key != key_off, 120)
        on_bytes = app._aux_cache.get(app._aux_key)
        off_bytes = app._aux_cache.get(key_off)
        self.check("Heatmap-punten aan: ander beeld", on_bytes is not None and off_bytes is not None and
                   on_bytes != off_bytes)
        app.var_opdots.set(False)
        t0 = time.perf_counter()
        app._op_set_one(True)
        done = self.wait(lambda: app._aux_gen is None and app._aux_job is None, 300)
        self.root.update()
        imgs = app._aux_imgs
        self.check("1:1: pixel-op-pixel (%d x %d)" % an.res, done and imgs and imgs[0].width() == an.res[0] and
                   imgs[0].height() == an.res[1], "%.1f s" % (time.perf_counter() - t0))
        self.check("1:1: schuifbalken als het niet past", app.aux_hsb.winfo_ismapped() == (imgs[0].width() > cw))
        self.check("1:1: midden (kruisdraad) in beeld", app.aux.xview()[0] > 0.0 or imgs[0].width() <= cw,
                   "%s" % (app.aux.xview(),))
        self.shot("operator view 1-1")
        app.fit_view()
        self.wait(lambda: app._aux_gen is None and app._aux_job is None, 120)
        self.check("Passend zet 1:1 uit", not app._op_one and not app.aux_hsb.winfo_ismapped())
        # multicam: twee monitoren naast elkaar
        mc = app.var_multicam.get()
        n = len(app.cameras)
        added = n < 2
        if added:
            app.select(0)
            app.dup_camera()
        mcs = [c.mc for c in app.cameras]
        for c in app.cameras[:2]:
            c.mc = True
        app.var_multicam.set(True)
        app.on_multicam()
        app.select(0)
        self.settle()
        app._schedule_aux(1)
        self.wait(lambda: app._aux_gen is None and app._aux_job is None and app._aux_key is not None, 180)
        self.root.update()
        want = sum(1 for c in app.analysis.cameras if c.mc)
        imgs = app._aux_imgs
        self.check("multicam: %d monitoren naast elkaar" % want, len(imgs) == want and want >= 2 and
                   2 * OP_PAD + want * imgs[0].width() + (want - 1) * OP_GAP <= app.aux.winfo_width() + 1,
                   "%d beelden van %dx%d" % (len(imgs), imgs[0].width(), imgs[0].height()) if imgs else "-")
        self.shot("operator view multicam")
        for c, m in zip(app.cameras, mcs):
            c.mc = m
        if added:
            app.select(len(app.cameras) - 1)
            app.del_camera()
        app.var_multicam.set(mc)
        app.on_multicam()
        app.var_view.set(VIEW_LABEL["top"])
        app.on_view_change()
        self.root.update()
        self.check("terug naar Boven: knoppen operator weg", not app.btn_one.winfo_ismapped())
        app.persons.select(app.persons.items.index(per))
        app.persons.delete()
        self.check("terug als eerst", self.settle() and self.state() == self.start)
        self.tab(0)

    def t_pdf(self):
        app = self.app
        os.makedirs(self.filedir, exist_ok=True)
        path = os.path.join(self.filedir, "zelftest %s.pdf" % self.name)
        tmp = os.path.join(self.tmp, "t.pdf")
        fx, fy = self._free_spot()
        app.areas.items.append(HeatZone("Zelftest-PDF", fx, fy, w=6.0, d=3.0, z=app.stage.surface_z))
        app.areas.refresh()
        app.blocks.items.append(Obstacle("Zelftest-PDF-blok", fx + 8.0, fy + 8.0, app.stage.surface_z, 2.0, 1.0, 1.0))
        app.blocks.refresh()
        app.areas.invalidate()
        self.settle()
        zpdf = app.var_zones_pdf.get()
        app.var_zones_pdf.set(True)
        asked = {}

        def ask(**k):
            asked.update(k)
            return path

        filedialog.asksaveasfilename = ask
        t0 = time.perf_counter()
        app.run_export_pdf()
        want = pdf_file_name(app.var_project.get(), app.revision())
        self.check("PDF: voorgestelde bestandsnaam '<Show> - Lensstudie vN.pdf'", asked.get("initialfile") == want and
                   want.endswith(" - Lensstudie v%d.pdf" % app.revision()), asked.get("initialfile"))
        ok = os.path.exists(path)
        raw, txt = pdf_text(path) if ok else (b"", b"")
        pages = raw.count(b"/Type /Page") - raw.count(b"/Type /Pages")
        if ok:
            self.files.append(path)
        self.check("PDF gemaakt", ok and raw.startswith(b"%PDF") and pages >= 2,
                   "%d pagina's, %d kB, %.1f s" % (pages, len(raw) // 1024, time.perf_counter() - t0))
        for c in app.cameras:
            self.check("PDF: camera '%s' staat erin" % c.name, ("(%s" % c.name).encode("latin-1", "replace") in txt)
        self.check("PDF: gebiedsnaam staat op de plattegrond", PDF_AREA_LABEL("Zelftest-PDF").search(txt))
        self.check("PDF: project/versie", VERSION.encode() in raw or VERSION.encode() in txt)
        keys = [k for k in PDF_KEYS_BASE if len(app.cameras) >= 2 or k not in PDF_KEYS_MULTI_CAM]
        missing = [k for k in keys if _pdf_key_bytes(k) not in txt]
        self.check("PDF: alle %d vaste teksten staan erin" % len(keys), not missing, ", ".join(missing))
        gone = [k for k in PDF_KEYS_GONE if _pdf_key_bytes(k) in txt]
        self.check("camerapagina kort: %d technische regels staan er niet meer in (pan/tilt/roll, beeldmidden, "
                   "lensprofiel ...)" % len(PDF_KEYS_GONE), not gone, ", ".join(gone))
        cam = app.cameras[0]
        st = dict(app.analysis.stats[0])
        sm = camera_summary(cam, st)
        self.check("camerapagina: balk Dekking, 2 tegels, 6 regels (met inkijkhoek), Follow-Me in 3 regels",
                   [t[0] for t in sm["tiles"]] == [tx("cp_t_pxm"), tx("cp_t_person")] and sm["split"] == st["split"] and
                   [r[0] for r in sm["rows"]] == [tx("v_camera"), tx("v_lens"), tx("cp_mount"), tx("cp_dist"),
                                                  tx("an_name"), tx("v_blocked")] and len(sm["fm"]) == 3,
                   "; ".join("%s %s" % t for t in sm["tiles"]))
        self.check("camerapagina: lens zonder beeldhoek", sm["rows"][1][1] == cam.lens_obj().name and
                   "°" not in sm["rows"][1][1], sm["rows"][1][1])
        self.check("PDF: de regel bij de balk Dekking staat erin (v0.035)", _pdf_str(split_text(st["split"]))[1:-1] in txt, split_text(st["split"]))
        st["areas"] = [("A", 50.0, 10.0), ("B", 0.0, 5.0), ("C", 12.5, 3.0)]
        two = camera_summary(cam, st)["areas"]
        st["areas"] = [("A", 50.0, 10.0)]
        one = camera_summary(cam, st)["areas"]
        self.check("in beeld per gebied: 0 % weg, bij één gebied geen lijst", [a[0] for a in two] == ["A", "C"] and
                   one == [], [a[0] for a in two])
        grid = app.analysis.grid
        if grid is not None and grid.areas and app.stage.floor_layers + app.stage.floor_blocks:
            names = [n for n, _c in grid.areas]
            self.check("speelvlak uit de DXF heet 'Speelvlak' (geen laagnaam + '+n')", names[0] == "Speelvlak" and
                       not any(re.search(r" \+\d+$", n) for n in names), ", ".join(names))
            self.check("PDF: gebied 'Speelvlak' in de dekking (niet meer de laagnaam + '+n')", b"(Speelvlak)" in txt and
                       not re.search(rb"\([^)]* \+\d+\) Tj", txt))
        filedialog.asksaveasfilename = lambda **k: tmp
        app.areas.select(len(app.zones) - 1)
        app.areas.var_pdfname.set(False)
        app.areas.apply()
        app.run_export_pdf()
        self.check("PDF: naam uit per gebied (niet op de plattegrond)", not PDF_AREA_LABEL("Zelftest-PDF").search(
            pdf_text(tmp)[1]))
        app.areas.var_pdfname.set(True)
        app.areas.apply()
        app.var_zones_pdf.set(False)
        app.run_export_pdf()
        self.check("PDF: gebieden uit (niet op de plattegrond)", not PDF_AREA_LABEL("Zelftest-PDF").search(
            pdf_text(tmp)[1]))
        app.var_zones_pdf.set(zpdf)
        filedialog.asksaveasfilename = lambda **k: ""
        app.run_export_pdf()
        self.check("PDF annuleren maakt niets", not self.popups)
        app.areas.delete()
        app.blocks.select(len(app.obstacles) - 1)
        app.blocks.delete()
        self.settle()
        self.check("terug als eerst", self.state() == self.start)

    def t_project_info(self):
        """Projectgegevens in het Project-paneel (v0.028): velden, revisie, opmerking, terugzetten."""
        app = self.app
        keep = (app.project_info(), dict(app.pdf_parts))
        app.show_section(4)
        self.root.update()
        self.check("Project-paneel: blokken 'Projectgegevens' en 'Berekening'",
                   app.lbl_info_head.cget("text") == "Projectgegevens" and app.lbl_calc_head.cget("text") == "Berekening"
                   and app.lbl_info_head.winfo_ismapped() and app.lbl_calc_head.winfo_ismapped())
        self.check("Show = de projectnaam (één veld)", str(app.ent_show.cget("textvariable")) == str(app.var_project))
        fields = [app.ent_show, app.ent_venue, app.ent_client, app.ent_showdate, app.ent_rev, app.txt_note,
                  app.ent_target, app.cmb_res]
        self.check("Project-paneel: alle velden zichtbaar", all(w.winfo_ismapped() for w in fields))
        lp = app.list_panel
        bottom = lp.winfo_rooty() + lp.winfo_height()
        low = max(w.winfo_rooty() + w.winfo_height() for w in fields)
        self.check("Project-paneel: alles past in de hoogte", low <= bottom + 1, "onderkant %d, paneel tot %d px" % (
            low, bottom))
        self.shot("tabblad project")
        app.var_venue.set("Zelftest-Venue")
        app.var_client.set("Zelftest-Klant")
        app.var_showdate.set("1-2 jan 2027")
        app.var_rev.set("4")
        app.txt_note.delete("1.0", "end")
        app.txt_note.insert("1.0", "regel een\nregel twee")
        info = app.project_info()
        self.check("ingevulde projectgegevens", info == {"venue": "Zelftest-Venue", "client": "Zelftest-Klant",
                                                         "showdate": "1-2 jan 2027", "revision": 4,
                                                         "note": "regel een\nregel twee"}, info)
        app._nudge_rev(1, False)
        r1 = app.revision()
        app._nudge_rev(-1, True)
        r2 = app.revision()
        app.var_rev.set("abc")
        r3 = app.revision()
        app.var_rev.set("0")
        r4 = app.revision()
        self.check("revisie: pijltjes +1 / -10, ongeldig of 0 = 1", (r1, r2, r3, r4) == (5, 1, 1, 1), (r1, r2, r3, r4))
        self.check("bestandsnaam volgt Show en revisie", pdf_file_name("Show / test", 3) == "Show  test - Lensstudie v3.pdf"
                   and pdf_file_name("", 1) == "Lensstudie - Lensstudie v1.pdf", pdf_file_name("Show / test", 3))
        self.check("kopregel laat lege velden weg", pdf_head_line({"venue": "", "client": "K", "revision": 2}) ==
                   "K  •  v2" and pdf_head_line({"revision": 1}) == "v1")
        app.set_project_info(*keep)
        app.show_section(0)
        self.root.update()
        self.check("terug als eerst", self.state() == self.start)

    def t_pdf_pkg(self):
        """Het PDF-pakket (v0.028): exportvenster, voorblad, kop en voet, paginavolgorde, onderdelen aan/uit,
        Follow-Me-instellingen, operator view, personen, auteur, metadata."""
        app = self.app
        keep = (app.project_info(), dict(app.pdf_parts))
        keep_author = app.settings.get("author")
        os.makedirs(self.filedir, exist_ok=True)
        path = os.path.join(self.filedir, "zelftest %s pakket.pdf" % self.name)
        tmp = os.path.join(self.tmp, "pakket.pdf")
        fx, fy = self._free_spot()
        per = Person("Zelftest-Persoon", fx + 0.5, fy + 0.5)
        app.persons.items.append(per)
        app.persons.refresh()
        app.set_project_info({"venue": "Zelftest-Venue", "client": "Zelftest-Klant", "showdate": "1-2 jan 2027",
                              "revision": 7, "note": "Zelftest-opmerking op het voorblad"}, None)
        self.settle()
        # ---- exportvenster ----
        app.export_pdf()
        self.root.update()
        win = app._export_win
        if win is None or not win.winfo_exists():
            self.check("exportvenster opent", False)
            return
        labels = [str(win._chks[k].cget("text")).split("  (")[0] for k in PDF_PART_KEYS]
        self.check("exportvenster: 7 vinkjes in vaste volgorde", labels == [lab for _k, lab in PDF_PARTS], labels)
        self.check("exportvenster: vinkjes staan aan (nieuw/oud project)", all(v.get() for v in win._vars.values()))
        summ = str(win._lbl_sum.cget("text"))
        self.check("exportvenster: samenvatting Show · Venue · Klant · vN",
                   app.var_project.get().strip() in summ and "Zelftest-Venue" in summ and "Zelftest-Klant" in summ
                   and summ.endswith("v7"), summ)
        multi = bool(app.var_multicam.get()) and len(app.analysis.group) > 0
        self.check("exportvenster: Multicam alleen te kiezen met multicam aan",
                   win._chks["multicam"].instate(["disabled"]) == (not multi))
        self.check("exportvenster: Personen te kiezen (er is een persoon)", not win._chks["persons"].instate(["disabled"]))
        bad = clipped_widgets(win)
        self.check("exportvenster: niets afgesneden", not bad, "; ".join(bad[:4]))
        self.shot("venster PDF exporteren", win)
        asked = {}

        def ask(**k):
            asked.update(k)
            return path

        filedialog.asksaveasfilename = ask
        t0 = time.perf_counter()
        win._go()
        dt = time.perf_counter() - t0
        self.check("exportvenster sluit na Exporteren", not win.winfo_exists())
        self.check("bestandsnaam met revisie", asked.get("initialfile") == pdf_file_name(app.var_project.get(), 7),
                   asked.get("initialfile"))
        ok = os.path.exists(path)
        raw, txt = pdf_text(path) if ok else (b"", b"")
        if ok:
            self.files.append(path)
        pages = raw.count(b"/Type /Page") - raw.count(b"/Type /Pages")
        n = len(app.cameras)
        groups = 1 + (1 if multi and len(app.analysis.group) < n else 0)
        want = (["cover", "howto", "overview", "setup"] + (["multicam"] if multi else []) + ["camera"] * n + ["fm"]
                + ["operator"] * groups)
        kinds = [k for k, _t in app._pdf_pages]
        self.check("paginavolgorde: voorblad, hoe lees je dit, overzicht, opstelling, (multicam), camera's, "
                   "Follow-Me, operator", kinds == want and pages == len(want),
                   "%s (%d pagina's, %d kB, %.1f s)" % (", ".join(kinds), pages, len(raw) // 1024, dt))
        info = app.project_info()
        show = app.var_project.get().strip()
        today = datetime.date.today().strftime("%d-%m-%Y")
        miss = [s_ for s_ in (show, "Zelftest-Venue", "Zelftest-Klant", "1-2 jan 2027", "v7", app.author(), today,
                              "Zelftest-opmerking op het voorblad", tx("pdf_doc").upper())
                if _pdf_str(s_) not in txt]
        self.check("voorblad: Show, Venue, Klant, Showdatum, v7, Auteur, exportdatum, opmerking", not miss,
                   ", ".join(miss))
        made = _pdf_str("%s  •  %s" % (tx("cv_made", APP_NAME, VERSION), CREDIT))
        self.check("voorblad: 'Gemaakt met %s %s • %s'" % (APP_NAME, VERSION, CREDIT), made in txt)
        self.check("voorblad: logo (vector, 9 punten)", txt.count(b"c h f") >= 9)
        ncred = txt.count(_pdf_str(CREDIT))
        self.check("voet op elke pagina behalve het voorblad: '%s'" % CREDIT, ncred == pages - 1, "%d van %d" % (
            ncred, pages - 1))
        nums = [k for k in range(2, pages + 1) if _pdf_str(tx("page_of", k, pages))[:-1] not in txt]
        self.check("voet: 'Pagina x / %d' op elke pagina" % pages, not nums, nums)
        nexp = txt.count(_pdf_str(tx("ft_export", today)))
        self.check("voet: exportdatum op elke pagina", nexp == pages - 1, "%d" % nexp)
        nhead = txt.count(_pdf_str(pdf_head_line(info)))
        self.check("kop: Venue · Klant · v7 op elke pagina behalve het voorblad", nhead == pages - 1,
                   "%d van %d" % (nhead, pages - 1))
        self.check("PDF-gegevens: titel en auteur", b"/Title " + _pdf_info_str("%s – %s v7" % (show, tx("pdf_doc")))
                   in raw and b"/Author " + _pdf_info_str(app.author()) in raw)
        keys = [k for k in PDF_KEYS_PKG if multi or k not in PDF_KEYS_PKG_MC]
        plain = pdf_plain(txt)
        missing = [k for k in keys if _pdf_key_bytes(k) not in plain]
        self.check("PDF-pakket: alle %d vaste teksten staan erin" % len(keys), not missing, ", ".join(missing))
        bad = []
        for c in app.cameras:
            v = fm_values(c)
            for key in ("x", "y", "z", "rx", "ry", "rz"):
                if _pdf_str(fmt(v[key], 2)) not in txt:
                    bad.append("%s %s" % (c.name, key))
            if _pdf_str("%s / %s / %s" % (fmt(v["rx"], 2), fmt(v["ry"], 2), fmt(v["rz"], 2))) not in txt:
                bad.append("%s blok camerapagina" % c.name)
        self.check("Follow-Me-instellingen: waarden = omrekening (pose_to_fm) per camera", not bad, ", ".join(bad[:4]))
        an = app.analysis
        cut = []
        lim = plan_footprint_limit(app.stage)
        for mode in (["shared", "overlap"] if multi else []) + ["selected", "off"]:
            idxs = pdf_plan_cams(an, mode, 0 if mode == "selected" else None)
            ex0, ey0, ex1, ey1 = pdf_plan_extent(app.stage, an, idxs)
            for i in idxs:
                for x, y in camera_glyph(an.cameras[i], an.plane_zs[i], an.res)["footprint"]:
                    inside_lim = lim[0] <= x <= lim[2] and lim[1] <= y <= lim[3]
                    if inside_lim and not (ex0 <= x <= ex1 and ey0 <= y <= ey1):
                        cut.append("%s/%s" % (mode, an.cameras[i].name))
                        break
        self.check("PDF-plattegronden: beeldkaders van de camera's vallen er niet af (tot %d %% buiten het speelvlak)"
                   % round(PLAN_FP_GROW * 100), not cut, ", ".join(sorted(set(cut))))
        monitors = len(re.findall(rb"\(Monitor \d+ ", txt))
        self.check("operator view: één monitor per camera", monitors == n, "%d monitoren" % monitors)
        miss = [c.name for c in app.cameras if not re.search(rb"1\.000 1\.000 1\.000 rg\s+BT /F2 7\.50 Tf [-0-9. ]+Td "
                                                                 + re.escape(_pdf_str(c.name)) + rb" Tj", txt)]
        self.check("PDF-plattegronden: cameranaam als bordje (witte tekst op de camerakleur)", not miss, ", ".join(miss))
        self.check("PDF: persoon met witte omlijning en wit naambordje",
                   re.search(rb"1\.000 1\.000 1\.000 RG\s+1\.60 w", txt) and re.search(
                       rb"0\.106 0\.122 0\.141 rg\s+BT /F2 6\.50 Tf [-0-9. ]+Td \(Zelftest-Persoon  ", txt))
        self.check("personen: naam en tabel in de PDF", b"(Zelftest-Persoon" in txt and _pdf_str(tx("ps_title")) in txt
                   and _pdf_key_bytes("ps_px") in txt)
        # ---- lege velden weg ----
        filedialog.asksaveasfilename = lambda **k: tmp
        app.var_client.set("")
        app.var_venue.set("")
        app.run_export_pdf()
        t2 = pdf_text(tmp)[1] if os.path.exists(tmp) else b""
        self.check("lege velden: Klant en Venue niet op voorblad en kop", t2 and b"(Klant)" not in t2 and
                   b"(Venue)" not in t2 and b"Zelftest-Klant" not in t2 and t2.count(_pdf_str("v7")) >= pages - 1)
        # ---- onderdelen uit ----
        app.pdf_parts = pdf_parts({k: False for k in PDF_PART_KEYS})
        app.run_export_pdf()
        kinds = [k for k, _t in app._pdf_pages]
        t3 = pdf_text(tmp)[1]
        self.check("alle onderdelen uit: alleen voorblad en overzicht", kinds == ["cover", "overview"], kinds)
        self.check("personen uit: nergens in de PDF", b"Zelftest-Persoon" not in t3)
        app.pdf_parts = pdf_parts({"persons": False})
        app.run_export_pdf()
        t4 = pdf_text(tmp)[1]
        self.check("alleen Personen uit: geen persoon, geen tabel, wel de rest", b"Zelftest-Persoon" not in t4 and
                   _pdf_str(tx("ps_title")) not in t4 and len(app._pdf_pages) == len(want))
        # ---- vinkjes onthouden (per project) ----
        app.pdf_parts = pdf_parts()
        app.export_pdf()
        self.root.update()
        win = app._export_win
        win._vars["fm"].set(False)
        win._vars["operator"].set(False)
        win._go()
        kinds = [k for k, _t in app._pdf_pages]
        self.check("vinkje uit in het venster: onderdeel weg en onthouden", "fm" not in kinds and
                   "operator" not in kinds and app.pdf_parts["fm"] is False and app.pdf_parts["operator"] is False,
                   ", ".join(kinds))
        app.export_pdf()
        self.root.update()
        win = app._export_win
        self.check("venster opnieuw: keuze staat er nog", not win._vars["fm"].get() and win._vars["setup"].get())
        win.destroy()
        # ---- auteur uit Instellingen ----
        app.settings["author"] = "Zelftest-Auteur"
        app.pdf_parts = pdf_parts()
        app.run_export_pdf()
        self.check("auteur uit Instellingen op het voorblad", b"(Zelftest-Auteur)" in pdf_text(tmp)[1])
        if keep_author is None:
            app.settings.pop("author", None)
        else:
            app.settings["author"] = keep_author
        self.check("auteur standaard '%s'" % DEFAULT_AUTHOR, keep_author is not None or app.author() == DEFAULT_AUTHOR,
                   app.author())
        app.show_settings()
        self.root.update()
        sw = app._settings_win
        self.check("Instellingen: veld Auteur", sw is not None and sw._var_author.get() == app.author() and
                   sw._ent_author.winfo_ismapped())
        if sw is not None:
            sw.destroy()
        filedialog.asksaveasfilename = lambda **k: ""
        app.persons.select(app.persons.items.index(per))
        app.persons.delete()
        app.set_project_info(*keep)
        self.settle()
        self.check("terug als eerst", self.state() == self.start)

    def t_tracking(self):
        """Tracking area per camera (v0.029): kiezen, waarden, kleuren, camerabeeld, legenda, multicam, hernoemen,
        wissen, nieuw gebied, PDF, opslaan."""
        app = self.app
        self.tab(0)
        app.select(0)
        app.var_heat.set(HEAT_LABEL["selected"])
        app._build_legend()
        app.invalidate("heat")
        self.settle()
        cam = app.cameras[0]
        self.check("standaard: tracking area = alle gebieden (niets in het bestand)", cam.areas is None and
                   "areas" not in cam.to_dict() and app.analysis.counts[0] is None)
        app._update_ta_button()
        self.root.update()
        self.check("werkbalk: knop 'Tracking area: alle gebieden'", app.btn_ta.winfo_ismapped() and
                   app.btn_ta.cget("text").startswith(tx("ta")), app.btn_ta.cget("text"))
        st_all = dict(app.analysis.stats[0])
        fx, fy = self._free_spot()
        per = Person("Zelftest-TA-persoon", fx, fy)          # bug v0.029: persoon + tracking area liet tekenen crashen
        app.persons.items.append(per)
        app.persons.refresh()
        app.invalidate("persons")
        zn = HeatZone("Zelftest-TA", fx, fy, w=8.0, d=4.0, z=app.stage.surface_z)
        app.areas.items.append(zn)
        app.areas.refresh()
        app.areas.invalidate()
        self.settle()
        app.show_tracking_area()
        self.root.update()
        win = app._ta_win
        if win is None or not win.winfo_exists():
            self.check("venster Tracking area opent", False)
            return
        names = app.area_names()
        self.check("venster: kop, 'Alle gebieden' en een vinkje per gebied",
                   win._lbl_head.cget("text") == "%s van %s" % (tx("ta"), cam.name) and win._var_all.get() and
                   list(win._vars) == names and all(v.get() for v in win._vars.values()), ", ".join(names))
        for n in names:
            if n != "Zelftest-TA":
                win._chks[n].invoke()
        self.root.update()
        self.settle()
        an = app.analysis
        self.check("alleen 'Zelftest-TA' aangevinkt -> tracking area van camera 1", cam.areas == ["Zelftest-TA"] and
                   an.counts[0] is not None and not win._var_all.get(), cam.areas)
        bad = clipped_widgets(win)
        self.check("venster Tracking area: niets afgesneden", not bad, "; ".join(bad[:4]))
        self.shot("venster Tracking area", win)
        win._chks["Zelftest-TA"].invoke()
        self.root.update()
        app.invalidate("persons", "zones", "cameras")
        app.render_now()
        self.root.update()
        self.check("persoon + tracking area: tekenen gaat goed (geen foutmelding), persoon in beeld-info werkt",
                   not self.popups and app.person_info(per, 0) is not None and
                   bool(app.canvas.find_withtag("person")), "; ".join(str(p)[:60] for p in self.popups[:2]))
        self.check("laatste gebied uitvinken kan niet (minstens één)", cam.areas == ["Zelftest-TA"] and
                   win._vars["Zelftest-TA"].get() and "minstens" in app._status_full, app._status_full)
        idxs = [k for n, ks in an.grid.areas if n == "Zelftest-TA" for k in ks]
        st = an.stats[0]
        ca = an.grid.cell_area
        self.check("waarden alleen over de tracking area (oppervlakte, gebiedenlijst)",
                   abs((st["area"] + st["blocked_area"]) - len(idxs) * ca) <= len(idxs) * ca * 0.6 + 1e-6 and
                   [a[0] for a in st["areas"]] == ["Zelftest-TA"] and st["area"] <= st_all["area"] + 1e-6,
                   "%s m² van %s m² (gebied %s m²)" % (fmt(st["area"], 1), fmt(st_all["area"], 0), fmt(len(idxs) * ca, 1)))
        self.check("cameralijst: teken achter de naam, Dekking = tracking area",
                   app.tree.item("0", "text").endswith(TA_MARK) and cover_short(st["split"], st["hall"]) in
                   app.tree.item("0", "values"), app.tree.item("0", "text"))
        self.check("werkbalk en eigenschappen tonen de keuze (bij weinig ruimte kort: 'Tracking area ▾')",
                   "Zelftest-TA" in app.btn_ta._full and (app._ta_short or "Zelftest-TA" in app.btn_ta.cget("text"))
                   and app.lbl_cam_ta.cget("text") == "Zelftest-TA", app.btn_ta.cget("text"))
        cols = an.colors("selected", 0, "#FFFFFF")
        full = Analysis(app.stage, [Camera.from_dict({k: v for k, v in cam.to_dict().items() if k != "areas"})],
                        an.target_h, an.res, masks=app.sightline.masks, obstacles=app.obstacles, grid=an.grid)
        c0 = full.colors("selected", 0, "#FFFFFF")
        cnt = an.counts[0]
        inside = all(a == b for a, b, k in zip(cols, c0, cnt) if k)
        outside = all(a == _mix(b, "#FFFFFF", 1.0 - TRACK_FADE) for a, b, k in zip(cols, c0, cnt) if not k)
        self.check("heatmap: binnen gelijk, buiten vaag (%d %% sterkte)" % round(TRACK_FADE * 100), inside and outside)
        dots = camera_view_geometry(app.stage, an, 0, 480, 270, False)[0]
        self.check("camerabeeld: punten buiten de tracking area klein en grijs",
                   any(c == VIEW_OUT_DOT for _x, _y, c in dots) or all(cnt), "%d grijs van %d" % (
                       sum(1 for _x, _y, c in dots if c == VIEW_OUT_DOT), len(dots)))
        app._build_legend()
        self.root.update()
        texts = [app.legend.itemcget(i, "text") for i in app.legend.find_all() if app.legend.type(i) == "text"]
        self.check("legenda: 'Buiten tracking area'", tx("ta_out") in texts)
        app.areas.draw()
        lines = [i for i in app.canvas.find_withtag("zone") if app.canvas.type(i) == "line"]
        self.check("gebied in de tracking area: rand in de camerakleur",
                   any(app.canvas.itemcget(i, "fill").upper() == cam.color.upper() for i in lines))
        tb = app.tool_bar
        need = sum(c.winfo_reqwidth() for c in tb.winfo_children() if c.winfo_ismapped())
        self.check("werkbalk past met de knop Tracking area", need <= tb.winfo_width() + 2,
                   "%d van %d px%s" % (need, tb.winfo_width(), ", kort" if app._ta_short else ""))
        self.shot("tracking area")
        # ---- PDF ----
        tmp = os.path.join(self.tmp, "ta.pdf")
        filedialog.asksaveasfilename = lambda **k: tmp
        app.run_export_pdf()
        txt = pdf_plain(pdf_text(tmp)[1]) if os.path.exists(tmp) else b""
        self.check("PDF: regel 'Tracking area', legenda en uitleg in Hoe lees je dit",
                   _pdf_str(tx("ta"))[1:-1] in txt and _pdf_str(tx("ta_out"))[1:-1] in txt and
                   _pdf_key_bytes("hw_ta1") in txt)
        filedialog.asksaveasfilename = lambda **k: ""
        # ---- hernoemen, nieuw gebied, wissen ----
        app.areas.select(len(app.zones) - 1)
        app.areas.var_name.set("Zelftest-TA2")
        app.areas.apply()
        self.settle()
        self.check("gebied hernoemd: tracking area volgt", cam.areas == ["Zelftest-TA2"], cam.areas)
        zn2 = HeatZone("Zelftest-nieuw", fx + 12.0, fy, w=4.0, d=4.0, z=app.stage.surface_z)
        app.areas.items.append(zn2)
        app.areas.refresh()
        app.areas.invalidate()
        self.settle()
        self.check("nieuw gebied: niet bij een eigen keuze + melding", cam.areas == ["Zelftest-TA2"] and
                   "Zelftest-nieuw" in app._status_full, app._status_full)
        app.areas.select(app.zones.index(zn2))
        app.areas.delete()
        app.areas.select(app.zones.index(zn))
        app.areas.delete()
        self.settle()
        self.check("laatste gebied gewist: weer alle gebieden + melding", cam.areas is None and
                   "alle gebieden" in app._status_full, app._status_full)
        # ---- multicam en opslaan ----
        app.set_tracking_area(cam, [n for n in app.area_names()][:1])
        self.settle()
        d = cam.to_dict()
        back = Camera.from_dict(json.loads(json.dumps(d)))
        self.check("opslaan en lezen: tracking area blijft", back.areas == cam.areas and
                   Camera.from_dict({"name": "x"}).areas is None, d.get("areas"))
        app.set_tracking_area(cam, None)
        app.persons.items.remove(per)
        app.persons.sel = None
        app.persons.refresh()
        app.invalidate("persons")
        if win.winfo_exists():
            win.destroy()
        self.settle()
        self.check("terug als eerst", self.state() == self.start)

    def _free_spot(self):
        """Plek waar camera 1 naar kijkt (beeldmidden), anders het midden van de tekening."""
        an = self.app.analysis
        aim = an.stats[0].get("aim") if an is not None and an.stats else None
        if aim:
            return aim[0], aim[1]
        x0, y0, x1, y1 = self.app.stage.area_bbox
        return (x0 + x1) / 2.0, (y0 + y1) / 2.0

    def t_save_open(self):
        app = self.app
        before = self.state()
        path = os.path.join(self.tmp, "opslaan.fmls")
        keep_path = app.project_path
        app.project_path = path
        app.save_project()
        try:
            with open(path, "r", encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError) as exc:
            self.check("opslaan", False, exc)
            return
        self.check("opslaan: versie, camera's, gebieden, blokken", d.get("version") == VERSION and
                   len(d.get("cameras", [])) == len(app.cameras) and len(d.get("zones", [])) == len(app.zones) and
                   len(d.get("obstacles", [])) == len(app.obstacles), d.get("version"))
        self.check("opslaan: camera-waarden exact", [c.to_dict() for c in app.cameras] == d.get("cameras"))
        pr = project_from_dict(d)
        again = project_to_dict(pr["project"], pr["dxf"], pr["unit"], pr["target_h"], pr["resolution"],
                                pr["heatmap"], pr["cameras"], pr["obstacles"], pr["obst_layers"], pr["obst_blocks"],
                                pr["multicam"], pr["floor_layers"], pr["floor_blocks"], pr["zones"], pr["context"],
                                pr["floor_max"], pr["zones_pdf"], pr["persons"], pr["info"], pr["pdf_parts"],
                                quality=pr["quality"], fm_origin=pr["fm_origin"])
        self.check("lezen en opnieuw schrijven geeft hetzelfde", json.dumps(again, sort_keys=True) == json.dumps(
            d, sort_keys=True))
        old = json.loads(json.dumps(d))
        old.pop("zones_pdf", None)
        for z in old.get("zones", []):
            z.pop("pdf_name", None)
        for c in old.get("cameras", []):
            c.pop("flip", None)
        old.pop("info", None)
        old.pop("pdf_parts", None)
        pr = project_from_dict(old)
        self.check("oud projectbestand: standaardwaarden", pr["zones_pdf"] is True and
                   all(z.pdf_name for z in pr["zones"]) and all(not c.flip for c in pr["cameras"]))
        self.check("oud projectbestand: revisie 1, projectgegevens leeg, alle PDF-onderdelen aan",
                   pr["info"] == {"venue": "", "client": "", "showdate": "", "note": "", "revision": 1} and
                   all(pr["pdf_parts"].values()) and len(pr["pdf_parts"]) == len(PDF_PARTS), pr["info"])
        self.check("opslaan: projectgegevens en PDF-onderdelen staan in het bestand",
                   d.get("info") == app.project_info() and d.get("pdf_parts") == app.pdf_parts, d.get("info"))
        t0 = time.perf_counter()
        app.open_project_path(path)
        ok = self.wait(lambda: not app._loading and app.stage is not None, 240)
        self.settle()
        self.check("opnieuw openen: alles gelijk", ok and self.state() == before, "%.1f s" % (time.perf_counter() - t0))
        app.project_path = keep_path

    def t_multicam(self):
        app = self.app
        mc = app.var_multicam.get()
        n = len(app.cameras)
        app.select(0)
        added = n < 2
        if added:
            app.dup_camera()
        app.var_multicam.set(True)
        app.on_multicam()
        self.settle()
        an = app.analysis
        gs = an.group_stats
        self.check("multicam: samenwerkende groep", len(an.group) >= 2 and gs is not None,
                   "%d camera's, gedeeld %s" % (len(an.group), fmt(gs["shared"], 1, "%") if gs else "-"))
        self.shot("multicam")
        tmp = os.path.join(self.tmp, "mc.pdf")
        filedialog.asksaveasfilename = lambda **k: tmp
        app.run_export_pdf()
        txt = pdf_text(tmp)[1] if os.path.exists(tmp) else b""
        missing = [k for k in PDF_KEYS_MC if _pdf_key_bytes(k) not in txt]
        self.check("multicam-PDF met alle %d multicam-teksten" % len(PDF_KEYS_MC), txt and not missing,
                   ", ".join(missing) or "%d kB" % (os.path.getsize(tmp) // 1024))
        labels = list(app.cmb_heat.cget("values"))
        self.check("heatmap-keuzes met multicam", labels == [HEAT_LABEL[k] for k, _l in HEAT_MODES], labels)
        for key, label in HEAT_MODES:
            app.var_heat.set(label)
            app._build_legend()
            app.invalidate("heat")
            app.render_now()
            self.root.update()
            self.check("heatmap-modus '%s'" % label, app.heat_mode() == key and (key == "off" or app._heat_img is not None))
            if key == "overlap":
                self.shot("heatmap overlap")
        app.var_heat.set(HEAT_LABEL["selected"])
        app._build_legend()
        app.invalidate("heat")
        if added:
            app.select(len(app.cameras) - 1)
            app.del_camera()
        app.var_multicam.set(mc)
        app.on_multicam()
        self.settle()
        if not mc:
            labels = list(app.cmb_heat.cget("values"))
            self.check("heatmap-keuzes zonder multicam", labels == [HEAT_LABEL["selected"], HEAT_LABEL["angle"], HEAT_LABEL["off"]], labels)
        self.check("terug als eerst", self.state() == self.start)

    def t_views(self):
        app = self.app
        for key, label in VIEWS:
            app.var_view.set(label)
            app.on_view_change()
            t0 = time.perf_counter()
            done = self.wait(lambda: app._aux_gen is None and app._aux_job is None, 120)
            self.check("aanzicht %s" % label, done, "%.1f s" % (time.perf_counter() - t0))
            if key == "camera":
                img = app._aux_img
                cw, ch = app.aux.winfo_width(), app.aux.winfo_height()
                ratio = img.width() / float(img.height())
                want = app.analysis.res[0] / float(app.analysis.res[1])
                self.check("camera-aanzicht in de echte verhouding (%s)" % fmt(want, 2), abs(ratio - want) < 0.01 and
                           img.width() <= cw and img.height() <= ch,
                           "beeld %dx%d (%s) in vlak %dx%d" % (img.width(), img.height(), fmt(ratio, 3), cw, ch))
            if key != "top":
                self.shot("aanzicht %s" % label)
        app.var_view.set(VIEW_LABEL["top"])
        app.on_view_change()
        self.root.update()

    def t_lines(self):
        app = self.app
        cv = app.canvas
        n = len(cv.find_all())
        self.check("tekening als één afbeelding", app._lines is not None and n < 400, "%d canvas-items" % n)
        hi = app._heat_img
        self.check("heatmap dekt de plattegrond (even breed, %d px extra hoog voor een groeiend canvas)" % LINES_PAD_H,
                   hi.width() == cv.winfo_width() and cv.winfo_height() <= hi.height() <= cv.winfo_height() + LINES_PAD_H,
                   (hi.width(), hi.height(), cv.winfo_height()))
        sig = app._lines.sig
        t0 = time.perf_counter()
        app.zoom_at(cv.winfo_width() // 2, cv.winfo_height() // 2, 1.15)
        self.wait(lambda: app._lines_job is None, 20)
        app.render_now()
        tz = time.perf_counter() - t0
        self.check("zoomen: tekening opnieuw", app._lines.sig != sig and app._lines.sig == app._lines_sig_now())
        self.speed("zoomen: tekening opnieuw < 1 s", tz < 1.0, "%.2f s" % tz)
        ctx = app.var_context.get()
        app.var_context.set(not ctx)
        app.on_context()
        self.root.update()
        app.render_now()
        s1 = app._lines.sig
        app.var_context.set(ctx)
        app.on_context()
        self.root.update()
        app.render_now()
        self.check("context aan/uit tekent opnieuw", s1[5] is (not ctx) and app._lines.sig[5] is ctx)
        app.fit_view()
        self.shot("eindbeeld")

    def _timed(self, fn, why=None):
        """Tijd van een actie tot alles getekend is (zoals de klikmeter het ziet). why = lijst: krijgt het profiel
        (top 15) als de actie langer dan 0,3 s duurde, inclusief het tekenen door Tk (v0.030.2)."""
        self.app._hold_bg = True             # v0.030.2: zichtlijn/camerabeeld lopen tussen de klikken door, in
        try:                                 # stukjes van ~10 ms; root.update() zou ze anders allemaal meetellen
            t0 = time.perf_counter()
            if why is None:
                fn()
                self.app.render_now()
                self.root.update()
            else:
                why.append(self._profile(lambda: (fn(), self.app.render_now(), self.root.update()), 0.3))
            return time.perf_counter() - t0
        finally:
            self.app._hold_bg = False

    def _profile(self, fn, limit=0.5):
        """Doet fn() met cProfile; duurde het langer dan limit seconden, dan de 15 zwaarste functies als tekst
        (zo is op de laptop te zien waar de tijd zit, v0.030.1)."""
        pr = cProfile.Profile()
        t0 = time.perf_counter()
        pr.enable()
        try:
            fn()
        finally:
            pr.disable()
        if time.perf_counter() - t0 < limit:
            return ""
        out = io.StringIO()
        st = pstats.Stats(pr, stream=out)
        st.sort_stats("cumulative").print_stats(15)
        lines = [ln.strip() for ln in out.getvalue().splitlines() if "{" in ln or ".py:" in ln]
        return "  | profiel: " + " | ".join(re.sub(r"\s+", " ", ln)[:150] for ln in lines[:15])

    def t_speed(self):
        """v0.030: klikken in menu's mag niet wachten. Doelen (laptop): menuklik < 150 ms, camera-eigenschap
        < 300 ms, multicam < 300 ms. Plus klikmeter (perf.log) en wachtcursor."""
        app = self.app
        app.finish_occlusion()
        app.render_now()
        self.root.update()
        rows = []
        menu = []
        menu.append(("camera kiezen", self._timed(lambda: app.select(1 if len(app.cameras) > 1 else 0))))
        menu.append(("camera terug", self._timed(lambda: app.select(0))))
        for k in range(len(SECTIONS)):
            menu.append(("zijbalk %s" % SECTIONS[k][0],
                         self._timed(lambda k=k: (app.show_section(k), app._on_left_tab()))))
        app.show_section(0)
        app._on_left_tab()
        hm0 = app.var_heat.get()
        menu.append(("heatmap uit", self._timed(lambda: (app.var_heat.set(HEAT_LABEL["off"]), app._build_legend(),
                                                         app.invalidate("heat")))))
        menu.append(("heatmap aan", self._timed(lambda: (app.var_heat.set(hm0), app._build_legend(),
                                                         app.invalidate("heat")))))
        names = app.area_names()
        if names:
            cam = app.cameras[0]
            a0 = None if cam.areas is None else list(cam.areas)
            menu.append(("tracking area: %s" % names[0], self._timed(lambda: app.set_tracking_area(cam, [names[0]]))))
            menu.append(("tracking area: alles", self._timed(lambda: app.set_tracking_area(cam, a0))))
        for name, t in menu:
            rows.append("%s %.0f ms" % (name, t * 1000))
        slow = [(n, t) for n, t in menu if t > CLICK_SLOW]
        self.speed("menuklik < %d ms (%d klikken)" % (CLICK_SLOW * 1000, len(menu)), not slow,
                   "; ".join("%s %.0f ms" % (n, t * 1000) for n, t in slow) or "; ".join(rows))
        lens0 = app.cameras[0].lens
        other = "4 mm" if lens0 != "4 mm" else "6 mm"
        app.select(0)
        prof_l = []
        t_l1 = self._timed(lambda: (app.var_lens.set(other), app.apply_props()), prof_l)
        t_l2 = self._timed(lambda: (app.var_lens.set(lens0), app.apply_props()))
        self.speed("lens wisselen < 300 ms (terug: uit het geheugen)", t_l1 < 0.3 and t_l2 < 0.3,
                   "%.0f / %.0f ms%s" % (t_l1 * 1000, t_l2 * 1000, prof_l[0] if prof_l else ""))
        mb = process_memory_mb()
        self.check("info: geheugen nu", True, "%s MB" % ("?" if mb is None else int(mb)))
        mc0 = app.var_multicam.get()
        t_m1 = self._timed(lambda: (app.var_multicam.set(not mc0), app.on_multicam()))
        t_m2 = self._timed(lambda: (app.var_multicam.set(mc0), app.on_multicam()))
        self.speed("multicam aan/uit < 300 ms", t_m1 < 0.3 and t_m2 < 0.3, "%.0f / %.0f ms" % (t_m1 * 1000, t_m2 * 1000))
        for opener, attr, title in ((app.show_settings, "_settings_win", "Instellingen"),
                                    (app.export_pdf, "_export_win", "PDF exporteren")):
            t = self._timed(opener)
            win = getattr(app, attr, None)
            self.check("venster %s opent" % title, win is not None and win.winfo_exists())
            self.speed("venster %s opent < 300 ms" % title, t < 0.3, "%.0f ms" % (t * 1000))
            if win is not None and win.winfo_exists():
                win.destroy()
        # tracking-area-klik (v0.029.1 voelde traag): de tekening wordt niet opnieuw gerasterd
        if names:
            sig = app._lines.sig if app._lines is not None else None
            cam = app.cameras[0]
            a0 = None if cam.areas is None else list(cam.areas)
            app.set_tracking_area(cam, [names[0]])
            app.render_now()
            app.set_tracking_area(cam, a0)
            app.render_now()
            self.check("tracking area klikken: tekening niet opnieuw gerasterd", app._lines is not None and
                       app._lines.sig == sig)
        lines0 = app._lines
        app._build_legend()                         # legenda/canvas een paar pixels anders: geen nieuwe rastering
        app.canvas.configure(height=max(10, app.canvas.winfo_height() - 20))
        self.root.update()
        app._update_lines()
        self.check("canvas iets lager: tekeninglaag blijft (geen nieuwe rastering)", app._lines is lines0)
        # klikmeter en wachtcursor
        log = os.path.join(self.tmp, "perf_test.log")
        ct = ClickTimer(self.root, path=log)
        ct.record("Button 'test'", 0.05)
        ct.record("Button 'traag'", CLICK_SLOW + 0.1)
        try:
            with open(log, encoding="utf-8") as fh:
                txt = fh.read()
        except OSError:
            txt = ""
        self.check("klikmeter: trage klik met naam in perf.log, snelle niet", "traag" in txt and "TRAAG" in txt and
                   "'test'" not in txt, txt.strip()[:120])
        ct.last["werk"] = CLICK_BUSY + 0.1
        ct.busy("werk")
        cur = str(self.root.cget("cursor"))
        ct.done()
        self.check("wachtcursor (draaiend bolletje) bij werk dat de vorige keer traag was, daarna weer normaal",
                   cur == "watch" and str(self.root.cget("cursor")) != "watch", cur)
        ct.busy("snel")
        cur2 = str(self.root.cget("cursor"))
        ct.done()
        self.check("geen wachtcursor bij snel werk (geen geflikker)", cur2 != "watch", cur2)
        self.check("klikmeter hangt aan het hoofdvenster (geen bind_all)", "_on_click" in str(
            self.root.bind("<ButtonRelease-1>")) or bool(self.root.bind("<ButtonRelease-1>")))
        app._fit_bars()
        t0 = time.perf_counter()
        for _ in range(10):
            app._fit_bars()
        t_fit = time.perf_counter() - t0
        self.check("werkbalk/statusbalk passend maken zonder wijziging kost niets (v0.030.2)", t_fit < 0.02,
                   "10x %.1f ms" % (t_fit * 1000))
        app.sightline.reset()
        app.invalidate("analysis")
        app.render_now()
        an = app.analysis
        worst = 0.0
        for _ in range(400):
            t0 = time.perf_counter()
            r = app.sightline.step(an)
            worst = max(worst, time.perf_counter() - t0)
            if r != "bezig":
                break
        app.sightline.reset()
        app.invalidate("analysis")
        app.render_now()
        self.check("zichtlijn rekent in kleine stukjes: geen stap langer dan 250 ms (v0.030.3)", worst < 0.25,
                   "langste stap %.0f ms" % (worst * 1000))
        e1 = occlusion_update(None, 4, [0], [True])
        Sightline().reset()
        e2 = occlusion_update(None, 4, [0], [True])
        self.check("zichtlijnmasker: versie uniek, ook na reset (oude uitkomst nooit hergebruikt)", e1[0] != e2[0],
                   (e1[0], e2[0]))
        self.check("info: klikken", True, "; ".join(rows))

    def t_world(self):
        """v0.030: onderdeel Wereld (indeling, verbergen, omtrek, context) en Aanwijzen in de plattegrond."""
        app = self.app
        sc = app.scene
        self.check("DXF in het geheugen (DxfScene)", sc is not None and sc.geo is not None and sc.nseg + sc.ntri > 0)
        if sc is None or app.stage is None:
            return
        app.var_view.set(VIEW_LABEL["top"])
        app.on_view_change()
        app.show_section(5)
        app._on_left_tab()
        app.render_now()
        self.root.update()
        st = app.stage
        tv = app.world_tree
        self.check("Wereld: lijst met alle lagen en blokken", len(tv.get_children("L")) == len(st.layer_counts) -
                   sum(1 for k, _n in app.hidden if k == "L") and len(tv.get_children("B")) == len(st.block_counts) -
                   sum(1 for k, _n in app.hidden if k == "B"),
                   "%d lagen, %d blokken" % (len(tv.get_children("L")), len(tv.get_children("B"))))
        self.check("Wereld: bestand, eenheid en samenvatting", app.cmb_unit.winfo_ismapped() and
                   os.path.basename(sc.path) in app.lbl_world_file.cget("text") and "vlakken" in
                   app.lbl_world_file.cget("text"), app.lbl_world_file.cget("text").replace("\n", " | "))
        self.check("Wereld: Context-vinkje staat hier (niet meer in de werkbalk)", app.chk_context.winfo_ismapped() and
                   app.chk_context.master is app.world_low)
        self.check("Blokken: alleen eigen blokken (geen DXF-knop)", SECTIONS[1][0] == "Blokken" and
                   not hasattr(app, "btn_layers") and not hasattr(app, "lbl_obst_dxf"))
        full = min(len(tv.get_children("L")) + len(tv.get_children("B")) + 2, 5)
        rowh = int(ttk.Style(self.root).lookup("Treeview", "rowheight") or 26)
        rows = (tv.winfo_height() - rowh) / float(rowh)
        self.check("Wereld: minstens 5 regels van de lijst in beeld (v0.035; was 1 bij een complete zaal)",
                   rows >= full or self.root.winfo_height() < app.S(780), "%.1f regels, venster %d px" % (
                       rows, self.root.winfo_height()))
        app.lbl_world_choice.configure(text="x\nx\nx\nx")
        app.lbl_world_choice.pack(anchor="w", pady=(4, 0), after=app.cmb_unit.master)
        self.root.update()
        rows = (tv.winfo_height() - rowh) / float(rowh)
        self.check("ook met de melding 'complete zaal' erbij minstens 4 regels", rows >= min(full, 4) or
                   self.root.winfo_height() < app.S(780), "%.1f regels" % rows)
        app.world_refresh()
        self.root.update()
        self.check("Verborgen alleen in beeld als er iets verborgen is", bool(app.world_hid_box.winfo_ismapped()) ==
                   bool(app.world_layout().hidden))
        w0, c0, keep = app.list_w, int(tv.column("#0", "width")), app.settings.get("list_extra")
        app.set_list_width(w0 + app.S(60))
        self.wait(lambda: False, 1)
        self.check("lijstpaneel breder slepen: de naam krijgt alle ruimte, niets afgekapt", (app.list_w > w0 or self.root.winfo_width() < app.S(1500)) and
                   abs(int(tv.column("#0", "width")) - c0 - (app.list_w - w0)) <= 2 and
                   app.canvas.winfo_width() >= app.S(PLAN_MIN_W - 50) and
                   not clipped_widgets(self.root, (app.left_inner, app.values)), "%d -> %d px, naam %d -> %d px; %s" % (
                       w0, app.list_w, c0, int(tv.column("#0", "width")),
                       "; ".join(clipped_widgets(self.root, (app.left_inner, app.values))[:3])))
        self.shot("wereld, breder paneel")
        app.set_list_width(99999)
        self.root.update()
        big = app.list_w
        app.set_list_width(0)
        self.root.update()
        self.check("breedte heeft grenzen (plattegrond blijft bruikbaar, nooit smaller dan standaard)",
                   big <= app.S(LIST_W + LIST_GROW) and app.list_w == app.S(LIST_W), "%d tot %d px" % (app.list_w, big))
        sep = [x for x in range(0, tv.winfo_width(), 2) if tv.identify_region(x, 5) == "separator"]
        if sep:
            tv.event_generate("<Button-1>", x=sep[0], y=5, rootx=500, rooty=300)
            tv.event_generate("<B1-Motion>", x=sep[0] + 60, y=5, rootx=560, rooty=300)
            tv.event_generate("<ButtonRelease-1>", x=sep[0] + 60, y=5, rootx=560, rooty=300)
            self.root.update()
        self.check("slepen aan de kolomrand maakt het paneel breder", bool(sep) and (app.list_w > app.S(LIST_W) or
                                                                                        self.root.winfo_width() < app.S(1500)),
                   "%d px" % app.list_w)
        app.set_list_width(w0)
        app.settings["list_extra"] = keep or 0
        self.root.update()
        self.check("Gebieden: Omtrek uit DXF staat in Wereld", not hasattr(app, "btn_zdxf") and
                   app.btn_world_outline.winfo_exists())
        self.check("Project → Berekening: alleen doelhoogte en resolutie", not hasattr(app, "btn_floor") and
                   app.cmb_unit.master.master is app.world_low.master)
        self.check("werkbalk: knop Aanwijzen", app.btn_pick.winfo_ismapped())
        self.shot("wereld")
        # een blok met lijnen zoeken dat je kunt aanwijzen
        target = None
        pt = None
        for key, segs in sorted(st.preview.items(), key=lambda kv: -len(kv[1])):
            if key[0] != "B" or not segs or key in app.hidden:
                continue
            for ax, ay, bx, by in segs[:40]:
                x, y = (ax + bx) / 2.0, (ay + by) / 2.0
                g = sc.pick(x, y, 0.01)
                if g is not None and sc.target(g, "outer") == key:
                    target, pt = key, (x, y)
                    break
            if target is not None:
                break
        self.check("aanwijzen: een DXF-blok gevonden om te testen", target is not None, target)
        if target is None:
            return
        app.fit_view()
        app.render_now()
        self.root.update()
        app.set_mode("pick")
        self.root.update()
        self.check("Aanwijzen aan: knop oplicht, cursor hand", app.mode == "pick" and
                   str(app.btn_pick.cget("style")) == "Accent.TButton")

        class Ev:
            pass
        ev = Ev()
        sx, sy = app.w2s(*pt)
        ev.x, ev.y, ev.state = int(round(sx)), int(round(sy)), 0
        ev.x_root, ev.y_root, ev.widget = ev.x + app.canvas.winfo_rootx(), ev.y + app.canvas.winfo_rooty(), app.canvas
        t0 = time.perf_counter()
        app.on_motion(ev)
        self.root.update()
        t_hover = time.perf_counter() - t0
        self.check("hover: blok licht geel op met tooltip", app._pick_hover is not None and
                   bool(app.canvas.find_withtag("pickhover")) and app._tip is not None, app._pick_hover)
        self.speed("hover reageert < 150 ms", t_hover < 0.15, "%.0f ms" % (t_hover * 1000))
        app.on_press(ev)
        self.root.update()
        hit = app._pick_hover
        self.check("klik: kiest het buitenste blok (anders de laag)", hit is not None and app.world_sel == [hit] and
                   (hit[0] == "B" or not sc.geo.groups[sc.pick(pt[0], pt[1], 0.01)][1]), app.world_sel)
        self.check("klik: lijst springt mee (gesynchroniseerd)", tv.selection() == ("%s:%s" % hit,))
        self.check("gekozen blok blauw op de plattegrond", bool(app.canvas.find_withtag("picksel")))
        ids1 = app.canvas.find_withtag("picksel")
        app._draw_cameras()
        app.invalidate("cameras", "heat")
        app.render_now()
        self.root.update()
        ids2 = app.canvas.find_withtag("picksel")
        self.check("markering: hooguit %d lijnen, niet opnieuw getekend bij elke ronde (v0.030.1)" % HL_MAX_SEGS,
                   0 < len(ids1) <= HL_MAX_SEGS and ids1 == ids2, "%d canvas-items" % len(ids1))
        lens0 = app.cameras[0].lens
        other = "4 mm" if lens0 != "4 mm" else "6 mm"
        app.select(0)
        prof_s = []
        t_l = self._timed(lambda: (app.var_lens.set(other), app.apply_props()), prof_s)
        self._timed(lambda: (app.var_lens.set(lens0), app.apply_props()))
        self.speed("lens wisselen met een gekozen blok in beeld < 300 ms (v0.030.1)", t_l < 0.3,
                   "%.0f ms%s" % (t_l * 1000, prof_s[0] if prof_s else ""))
        g = sc.pick(pt[0], pt[1], 0.01)
        lay_t = sc.target(g, "layer")
        inner = sc.target(g, "inner")
        self.check("wisselen: binnenste blok / hele laag", lay_t[0] == "L" and inner[0] in ("B", "L"),
                   "%s / %s" % (inner, lay_t))
        ev2 = Ev()
        ev2.state = 0
        empty = None
        cw, ch = app.canvas.winfo_width(), app.canvas.winfo_height()
        for fx in (0.02, 0.98, 0.5, 0.1, 0.9):
            for fy in (0.02, 0.98, 0.5, 0.1, 0.9):
                if app._pick_at(int(cw * fx), int(ch * fy))[1] is None:
                    empty = (int(cw * fx), int(ch * fy))
                    break
            if empty is not None:
                break
        if empty is not None:
            ev2.x, ev2.y = empty
            app.on_press(ev2)                        # klik op niets: selectie leeg
            self.root.update()
        self.check("klik naast alles: selectie leeg", empty is None or app.world_sel == [],
                   "geen lege plek gevonden" if empty is None else "")
        tv.selection_set("%s:%s" % hit)
        self.root.update()
        self.check("kiezen in de lijst = gekozen op de plattegrond", app.world_sel == [hit])
        # v0.030.1 (filmpje Fabian): rol kiezen onderaan de lijst -> lijst mag niet krimpen, regel blijft zichtbaar
        rows_b = tv.get_children("B")
        if rows_b:
            last = rows_b[-1]
            tv.see(last)
            tv.selection_set(last)
            self.root.update()
            h0 = tv.winfo_height()
            vis0 = bool(tv.bbox(last))
            lt = app._world_target(last)
            r0 = app.world_layout().role(*lt)
            app.world_set_role([lt], "heat" if r0 != "heat" else None)
            self.root.update()
            app.render_now()
            self.root.update()
            self.check("rol kiezen onderaan de lijst: lijst even hoog, regel en nieuwe rol blijven in beeld",
                       vis0 and tv.winfo_height() == h0 and bool(tv.bbox(last)) and
                       tv.item(last, "values")[0] == ROLE_LABEL[app.world_layout().role(*lt)],
                       "hoogte %d -> %d, zichtbaar %s" % (h0, tv.winfo_height(), bool(tv.bbox(last))))
            app.world_undo()
            app.world_select([hit])
            self.root.update()
        # rol wijzigen -> in afwachting -> ongedaan
        lay0 = app.layout().key()
        role0 = app.layout().role(*hit)
        new = "obst" if role0 != "obst" else None
        app.world_set_role([hit], new)
        self.root.update()
        self.check("rol wijzigen: balk 'Toepassen / Ongedaan' met aantal", app.world_bar_in.winfo_ismapped() and
                   app.world_changes() == 1 and "1 wijziging" in app.lbl_world_pending.cget("text"))
        self.check("rol wijzigen: nog niets doorgerekend", app.layout().key() == lay0)
        self.root.update()
        bu, bar = app.btn_world_undo, app.world_bar
        self.check("balk: Ongedaan en Toepassen allebei helemaal in beeld (v0.030.1)",
                   bu.winfo_ismapped() and app.btn_world_apply.winfo_ismapped() and
                   bu.winfo_width() >= bu.winfo_reqwidth() and bu.winfo_rootx() >= bar.winfo_rootx() - 1,
                   "Ongedaan %d van %d px" % (bu.winfo_width(), bu.winfo_reqwidth()))
        app.world_undo()
        self.root.update()
        self.check("Ongedaan: terug, balk weg", app.world_pending is None and not app.world_bar_in.winfo_ismapped())
        # toepassen zonder de DXF opnieuw te lezen
        app.world_set_role([hit], new)
        scene0 = app.scene
        busy = [0]
        step0 = app.sightline.step

        def spy(*a, **k):
            if app._loading:
                busy[0] += 1
            return step0(*a, **k)
        app.sightline.step = spy
        app.sightline.reset()                         # zichtlijn onvolledig: zou anders meerekenen
        app.invalidate("analysis")
        app.render_now()
        app._hold_bg = True
        t0 = time.perf_counter()
        app.world_apply()
        self.wait(lambda: not app._loading, 120)
        app.render_now()
        self.root.update()
        t_apply = time.perf_counter() - t0
        app._hold_bg = False
        t_work = getattr(app, "last_load_s", 0.0)
        app.sightline.step = step0
        self.check("Toepassen: zichtlijn rekent niet mee tijdens het rekenwerk (v0.030.1)", busy[0] == 0,
                   "%d stappen" % busy[0])
        self.check("Toepassen: zelfde DXF in het geheugen (niet opnieuw gelezen)", app.scene is scene0)
        self.speed("Toepassen < 3,5 s", t_apply < 3.5, "%.1f s" % t_apply)
        self.check("Toepassen: rol doorgerekend", app.layout().role(*hit) == new and app.world_pending is None)
        app.world_set_role([hit], role0)
        prof = ""
        if t_apply >= 2.0:          # te traag: terugzetten met profiel, zodat het rapport laat zien waar de tijd zit
            prof = self._profile(lambda: (app.world_apply(), self.wait(lambda: not app._loading, 120),
                                          app.render_now()), 0.0) + "  (met profiel trager dan zonder)"
        else:
            app.world_apply()
            self.wait(lambda: not app._loading, 120)
        self.check("info: Toepassen opgesplitst", True, "rekenen (achtergrond) %.1f s, de rest %.1f s%s" % (
            t_work, max(0.0, t_apply - t_work), prof))
        self.check("terugzetten: indeling als eerst", app.layout().key() == lay0)
        # verbergen
        n_plan = len(app.stage.plan_chains) + len(app.stage.ctx_plan_chains) + len(app.stage.obst_plan_chains)
        app.world_hide([hit], True)
        app.world_apply()
        self.wait(lambda: not app._loading, 120)
        app.render_now()
        self.root.update()
        hid_ok = hit in app.hidden and app.world_hidden.exists("%s:%s" % hit) and not tv.exists("%s:%s" % hit)
        n_plan2 = len(app.stage.plan_chains) + len(app.stage.ctx_plan_chains) + len(app.stage.obst_plan_chains)
        self.check("verbergen: in lijst Verborgen, weg uit de indeling", hid_ok)
        self.check("verbergen: lijnen weg van de tekening", n_plan2 < n_plan, "%d -> %d" % (n_plan, n_plan2))
        g2 = sc.pick(pt[0], pt[1], 0.01, app._pick_skip())
        self.check("verborgen blok is niet meer aan te wijzen", g2 is None or sc.target(g2, "outer") != hit)
        path = os.path.join(self.tmp, "verborgen.fmls")
        pp, app.project_path = app.project_path, path
        app.save_project()
        app.project_path = pp
        try:
            with open(path, encoding="utf-8") as fh:
                saved = json.load(fh)
        except (OSError, ValueError):
            saved = {}
        self.check("verborgen wordt in het project opgeslagen", tuple(hit) in [tuple(h) for h in saved.get("hidden", [])],
                   saved.get("hidden"))
        app.world_hidden.selection_set("%s:%s" % hit)
        app._world_unhide_selected()
        app.world_apply()
        self.wait(lambda: not app._loading, 120)
        self.check("Tonen: terug zoals het was", hit not in app.hidden and app.layout().key() == lay0)
        # hoogste vloer (in afwachting) en omtrek -> gebied
        app.var_fmax.set("17,5")
        app._world_fmax()
        self.check("hoogste vloer: wijziging in afwachting", app.world_pending is not None and
                   app.world_pending.floor_max == 17.5)
        app.world_undo()
        nz = len(app.zones)
        app.world_select([hit])
        app.world_outline([hit])
        self.root.update()
        made = len(app.zones) > nz
        flat = not merged_outlines([st.preview.get(hit, [])])      # bv. losse led-strips: geen vlak, dan een duidelijke melding
        self.check("Maak gebied: nieuw gebied uit de omtrek, of de melding dat er geen vlak is", made or (
            flat and "geen vlak" in app._status_full), app._status_full[:120])
        while len(app.zones) > nz:
            app.areas.sel = len(app.zones) - 1
            app.areas.delete()
        inf = sc.info(hit)
        self.check("Info: naam, aantallen, lagen", inf["name"] == hit[1] and inf["lines"] + inf["faces"] > 0 and
                   (hit[0] == "L" or inf["layers"]), inf)
        # sneltoets A en Esc
        app.set_mode(None)
        ev3 = Ev()
        ev3.widget = app.canvas
        app._pick_key(ev3)
        on = app.mode == "pick"
        ev3.widget = app.ent_target
        app._pick_key(ev3)
        still = app.mode == "pick"
        app._escape()
        self.check("sneltoets A = Aanwijzen (niet tijdens typen), Esc stopt", on and still and app.mode is None)
        self.check("na Esc: geen gele markering meer", not app.canvas.find_withtag("pickhover"))
        app.world_select([])
        app.show_section(0)
        app._on_left_tab()
        app.render_now()
        self.root.update()

    def t_cache(self):
        """v0.030: snelle kopie naast de DXF; tweede keer openen < 3 s; geheugen < 900 MB."""
        app = self.app
        sc = app.scene
        if sc is None:
            return
        cps = [p for p in dxf_cache_paths(sc.path) if os.path.isfile(p)]
        self.check("snelle kopie bestaat (naast de DXF of in de programmamap)", bool(cps), cps[:1])
        t0 = time.perf_counter()
        sc2 = DxfScene.open(sc.path, sc.unit, write_cache=False)
        st2 = sc2.stage(app.layout())
        t_open = time.perf_counter() - t0
        st = app.stage
        same = (st2.bbox == st.bbox and len(st2.plan_segs) == len(st.plan_segs) and len(st2.grid.cells) ==
                len(st.grid.cells) and len(st2.obst_tris) == len(st.obst_tris) and abs(st2.surface_z - st.surface_z) < 1e-9)
        self.check("openen via de snelle kopie: zelfde speelvlak als uit de DXF", sc2.from_cache and same,
                   "uit kopie: %s" % sc2.from_cache)
        self.speed("openen via de snelle kopie < 4 s (lezen + speelvlak)", t_open < 4.0, "%.1f s" % t_open)
        sc2 = st2 = None
        old = [sc.stamp[0] + 1, sc.stamp[1]]
        self.check("kopie van een gewijzigde DXF wordt niet gebruikt", DxfScene._read_cache(sc.path, old, sc.unit,
                                                                                            lambda *a: None) is None)
        bad = os.path.join(self.tmp, "kapot.dxf")
        try:
            with open(bad, "w") as fh:
                fh.write("0\nEOF\n")
            with open(bad + CACHE_EXT, "wb") as fh:
                fh.write(CACHE_MAGIC + b"\x05\x00\x00\x00{oops")
            ok = DxfScene._read_cache(bad, _dxf_stamp(bad), None, lambda *a: None) is None
        except OSError:
            ok = False
        self.check("kapotte kopie: geen fout, gewoon de DXF lezen", ok)
        src = open(__file__, encoding="utf-8").read() if os.path.isfile(__file__) else ""
        self.check("snelle kopie zonder pickle (geen code uit een bestand)", "import " + "pickle" not in src)
        mb0 = getattr(self, "mem_after_open", None)
        first = not sc.from_cache                  # allereerste keer openen maakt de snelle kopie: eenmalig meer geheugen
        self.check("geheugen na openen < %d MB" % MEM_OPEN_MAX, first or mb0 is None or mb0 < MEM_OPEN_MAX, "%s MB%s (na alle tests: %s MB)" % (
            "?" if mb0 is None else int(mb0), ", eerste keer openen (telt niet)" if first else "",
            "?" if process_memory_mb() is None else int(process_memory_mb())))
        self.check("info: laadtijd van dit project", True, "%.1f s, %s" % (
            getattr(app, "last_load_s", 0.0), "snelle kopie" if sc.from_cache else "uit de DXF (kopie gemaakt)"))

    def t_angle(self):
        """v0.032: inkijkhoek (rekenen, heatmap, camerabeeld, Waarden, teken in de lijst, PDF-regel)."""
        app = self.app
        names = [angle_class(a)[0] for a in (-5, 0, 13.9, 14, 25, 45, 64.9, 65, 80, 90)]
        flat, good, steep = (tx(k) for k in ("an_flat", "an_good", "an_steep"))
        self.check("klassen: <14 plat, 14–65 goed, >=65 steil; alleen een waarschuwing, geen rood (v0.034)",
                   names == [flat] * 3 + [good] * 4 + [steep] * 3 and "#E0533D" not in {c for _l, _n, c in ANGLE_CLASSES},
                   " ".join(names))
        c = Camera()
        c.x, c.y, c.z = 1.0, 2.0, 11.5
        got = [view_angle(c, 1.0, 12.0, 1.5), view_angle(c, 1.0, 2.0, 1.5), view_angle(c, 1.0 + 10.0 * math.sqrt(3), 2.0, 1.5),
               view_angle(c, 5.0, 2.0, 11.5)]
        self.check("rekenen: 10 m hoger op 0 / 10 / 17,3 m afstand = 90 / 45 / 30 graden, zelfde hoogte = 0",
                   all(abs(a - b) < 1e-6 for a, b in zip(got, (45.0, 90.0, 30.0, 0.0))),
                   " ".join(fmt(a, 2) for a in got))
        flags = [angle_flag(dict(angle_aim=a, angle_flat=f, angle_steep=t)) for a, f, t in (
            (36, 0, 0), (13.5, 0, 0), (84, 0, 0), (36, 25, 0), (36, 26, 0), (36, 0, 40), (15, 10, 0), (None, 60, 0))]
        self.check("teken: plat of steil in het focuspunt, of op meer dan 25 % van de tracking area",
                   flags == [None, "flat", "steep", None, "flat", "steep", None, "flat"], str(flags))
        parts = [angle_parts(dict(angle_flat=f, angle_steep=0)) for f in (0, 0.4, 12, 48, 99.1, 99.8, 100)]
        self.check("zinnen: klein deel / groot deel / bijna de hele tracking area, nooit 100 % als het minder is",
                   parts[0] == parts[1] == [] and "klein deel (12 %)" in parts[2][0] and "groot deel (48 %)" in parts[3][0]
                   and "hele tracking area (99 %)" in parts[4][0] and "(99 %)" in parts[5][0] and "(100 %)" in parts[6][0],
                   " | ".join(x[0] for x in parts if x))
        # de berekening van het programma naast een losse berekening per plek
        an = app.analysis
        for i, cam in enumerate(an.cameras):
            st, eff, cnt = an.stats[i], an.per_cam[i], an.counts[i]
            angs = [view_angle(cam, *an.cells[k]) for k, v in enumerate(eff) if v is not None and (cnt is None or cnt[k])]
            n = max(1, len(angs))
            ok = not angs or (abs(sum(angs) / n - st["angle_avg"]) < 1e-6 and
                              abs(100.0 * sum(1 for a in angs if a < ANGLE_FLAT) / n - st["angle_flat"]) < 0.01 and
                              abs(100.0 * sum(1 for a in angs if a >= ANGLE_STEEP) / n - st["angle_steep"]) < 0.01)
            aim = st["angle_aim"]
            self.check("%s: gemiddelde en delen kloppen met een losse berekening; focuspunt = tilt" % cam.name,
                       ok and (aim is None or abs(aim + cam.tilt) < 0.05),
                       "focus %s, gemiddeld %s, plat %s, steil %s" % (
                           fmt(aim, 1, "°"), fmt(st["angle_avg"], 1, "°"), fmt(st["angle_flat"], 1, "%"),
                           fmt(st["angle_steep"], 1, "%")))
        # heatmap
        app.select(0)
        app.render_now()
        an = app.analysis
        cam = an.cameras[0]
        t0 = time.perf_counter()
        app.var_heat.set(HEAT_LABEL["angle"])
        app.cmb_heat.event_generate("<<ComboboxSelected>>")
        app.render_now()
        ms = 1000.0 * (time.perf_counter() - t0)
        self.check("heatmap Inkijkhoek kiezen", app.heat_mode() == "angle")
        self.speed("heatmap Inkijkhoek kiezen < 500 ms", ms < 500, "%.0f ms" % ms)
        cols = an.colors("angle", 0, "#000000")
        cnt = an.counts[0]
        bad = 0
        for k, col in enumerate(cols):
            if cnt is not None and not cnt[k]:
                continue
            if an.raw[0][k] is None:
                want = COLOR_NOT_VISIBLE
            elif an.per_cam[0][k] is None:
                want = COLOR_BLOCKED
            else:
                a = view_angle(cam, *an.cells[k])
                if min(abs(a - lo) for lo, _n, _c in ANGLE_CLASSES) < 0.06:
                    continue                                    # precies op een grens: afronding
                want = angle_class(a)[1]
            bad += col != want
        self.check("heatmap: elke plek heeft de kleur van zijn hoek (geblokkeerd en niet in beeld blijven)", bad == 0,
                   "%d van %d fout" % (bad, len(cols)))
        lg = " ".join(t for _c, t in legend_items("angle", compact=True))
        self.check("legenda: Hoek: van plat naar steil", lg.startswith("Hoek: Plat <14 Goed 14–65 Steil ≥65"), lg)
        dots = run_steps(camera_view_steps(app.stage, an, 0, 480, 270, False, light=True, angle=True))[0]
        allowed = {c for _l, _n, c in ANGLE_CLASSES} | {VIEW_BLOCKED_DOT, VIEW_OUT_DOT}
        self.check("camerabeeld: punten in dezelfde hoekkleuren", dots and all(d[2] in allowed for d in dots),
                   "%d punten" % len(dots))
        self.settle()
        self.wait(lambda: app._view_job is None and app._view_gen is None, 60)
        self.check("camerabeeld wisselt mee met de heatmapkeuze", app._view_key is not None and app._view_key[-1] is True)
        app.nb_vals.select(TAB_VALUES)
        self.root.update()
        self.shot("inkijkhoek")
        # paneel Waarden
        st = an.stats[0]
        w = app._val_w
        self.check("Waarden: grote getallen zijn hoek, px/m en dekking",
                   w["angle"].cget("text") == fmt(st["angle_aim"], 1, "°") and
                   w["cover"].cget("text") == fmt(st["coverage"], 1, "%") and
                   w["angle_avg"].cget("text") == fmt(st["angle_avg"], 1, "°") and
                   (st["aim_pxm"] is None or w["pxm"].cget("text") == "%s px/m" % fmt(st["aim_pxm"], 0)),
                   " / ".join(str(w[k].cget("text")) for k in ("angle", "angle_avg", "pxm", "cover")))
        cv = app.angle_scale
        if st["angle_aim"] is not None:
            x0, _y0, x1, _y1 = cv.coords("focus")
            m = app.S(7)
            want = m + (cv.winfo_width() - 2 * m) * min(90.0, max(0.0, st["angle_aim"])) / 90.0
            self.check("schaal: rondje op de hoek van het focuspunt, drie kleurvakken", abs((x0 + x1) / 2 - want) < 1.5 and
                       len(cv.find_withtag("klasse")) == 3 and cv.find_withtag("gemiddeld"), "%.0f / %.0f px" % ((x0 + x1) / 2, want))
        more = [str(kl.cget("text")) for kl, _v in app._val_rows if kl.winfo_manager()]
        self.check("Meer gegevens: standaard dicht, zonder wat al in Eigenschappen staat", not app.val_more.winfo_ismapped() and
                   tx("v_profile") in more and not {tx("v_lens"), tx("v_pos"), tx("v_ptr"), tx("v_flip")} & set(more),
                   ", ".join(more))
        app.btn_more.invoke()
        self.root.update()
        opened = app.val_more.winfo_manager() == "pack"
        cut = clipped_widgets(self.root, (app.left_inner, app.values))
        app.btn_more.invoke()
        self.root.update()
        self.check("Meer gegevens klapt open en weer dicht", opened and not app.val_more.winfo_manager())
        self.check("Waarden: niets afgekapt", not cut, "; ".join(cut[:4]))
        # teken in de lijst: camera laag = plat, recht erboven = steil
        cam = app.cameras[0]
        keep = (cam.x, cam.y, cam.z, cam.pan, cam.tilt)
        aim = st["aim"] or (cam.x, cam.y + 10.0, st["plane_z"])

        def put(dist, height):
            cam.x, cam.y, cam.z = aim[0], aim[1] - dist, aim[2] + height
            cam.aim_at(*aim)
            app.load_props()
            app.invalidate("analysis")
            app.render_now()
            self.settle()
            return app.tree.item("0", "text"), app.angle_tip_text(0)
        low, low_tip = put(30.0, 5.0)
        mid, mid_tip = put(10.0, 10.0)
        high, high_tip = put(0.5, 12.0)
        self.check("cameralijst: ▼ bij plat, ▲ bij steil (in het focuspunt)", "▼" in low and "▲" in high,
                   "%s | %s | %s" % (low.strip(), mid.strip(), high.strip()))
        self.check("tooltip bij het teken zegt wat er is", tx("an_flat").lower() in low_tip and
                   tx("an_steep").lower() in high_tip and bool(mid_tip) == ("▼" in mid or "▲" in mid),
                   low_tip.replace("\n", " / "))
        cam.x, cam.y, cam.z, cam.pan, cam.tilt = keep
        app.load_props()
        app.invalidate("analysis")
        app.render_now()
        self.settle()
        # bewaren in het project
        d = project_to_dict("p", "", app.unit if hasattr(app, "unit") else "m", 1.5, app.var_res.get(), "angle", app.cameras)
        self.check("project onthoudt de heatmapkeuze", d["heatmap"] == "angle" and
                   project_from_dict(json.loads(json.dumps(d)))["heatmap"] == "angle", d["heatmap"])
        app.var_heat.set(HEAT_LABEL["selected"])
        app._build_legend()
        app.invalidate("heat", "view")
        app.render_now()
        app.nb_vals.select(TAB_PROPS)
        row = dict(camera_summary(app.analysis.cameras[0], app.analysis.stats[0])["rows"]).get(tx("an_name"), "")
        self.check("PDF-regel: hoek in het focuspunt met oordeel", st["angle_aim"] is None or
                   row == tx("an_val", fmt(st["angle_aim"], 1, "°"), angle_class(st["angle_aim"])[0].lower()), row)
        self.check("terug als eerst", self.state() == self.start)

    def t_quality(self):
        """v0.033: vaste ijking (Goed / Matig / Slecht), eigen grenzen per project met een vraag, zichtbaar in legenda
        en PDF, opslaan/openen, Ctrl+Z; en de drie kleine punten in Waarden."""
        app = self.app
        app.select(0)
        app.nb_left.select(4)
        self.settle()
        legend = lambda: " ".join(t for _c, t in legend_items("selected", compact=True))
        g, m = DEFAULT_THRESHOLDS
        self.check("standaard: de ijking, drie klassen", app.own_quality is None and quality_thresholds() == (g, m) and
                   [n for _t, n, _c in QUALITY_CLASSES] == ["Goed", "Matig", "Slecht"] and (g, m) == (40.0, 27.0) and usable_min() == m,
                   "%s  •  bruikbaar bij multicam vanaf %s" % (legend(), fmt(usable_min(), 0)))
        self.check("Project: 'Geijkt op echte shows', velden dicht", "Geijkt" in str(app.lbl_quality.cget("text")) and
                   not app.fr_own.winfo_manager(), app.lbl_quality.cget("text"))
        shown = " ".join([legend(), str(app.lbl_quality.cget("text")), legend_person_text()] + [nl for nl, _e in TEXTS.values()])
        self.check("ijknummer staat nergens in beeld of in de PDF-teksten", re.search(r"ijking\s*\d", shown, re.I) is None)
        self.check("grenzen: onzin wordt geweigerd", valid_thresholds((60, 40)) == (60.0, 40.0) and all(
            valid_thresholds(v) is None for v in (None, (30, 40), (40, 0), (40,), ("a", 1), "x", 5, (float("nan"), 3))))
        old = project_from_dict({"cameras": [], "quality": [35, 45]})
        self.check("projectbestand zonder (geldige) grenzen: de ijking", old["quality"] is None and
                   project_from_dict({})["quality"] is None)
        # de vraag: Nee = niets, Ja = velden open
        asked = []
        keep_ask = messagebox.askyesno
        messagebox.askyesno = lambda *a, **k: asked.append(a) and False
        app.chk_own.invoke()
        self.check("Eigen grenzen: eerst een vraag; Nee = niets veranderd", len(asked) == 1 and app.own_quality is None and
                   not app.var_own.get() and "geijkt" in asked[0][1], asked[0][1].replace("\n", " ") if asked else "")
        messagebox.askyesno = lambda *a, **k: True
        app._hist_check(force=True)
        app.chk_own.invoke()
        self.root.update()
        self.check("Ja: velden open met de ijking erin, 'op eigen risico'", app.own_quality == (g, m) and
                   app.fr_own.winfo_ismapped() and app.var_good.get() == fmt(g, 0) and app.var_fair.get() == fmt(m, 0) and
                   "eigen risico" in app.lbl_quality.cget("text"), app.lbl_quality.cget("text"))
        self.check("zelfde waarden als de ijking: legenda noemt geen eigen grenzen", tx("own_short").lower() not in legend())
        app.var_good.set("60")
        app.var_fair.set("40")
        app._own_typed(True)
        app.render_now()
        an = app.analysis
        cols = an.colors("selected", 0, "#000000")
        bad = sum(1 for k, v in enumerate(an.per_cam[0]) if v is not None and (an.counts[0] is None or an.counts[0][k]) and
                  cols[k] != ("#4FA84F" if v >= 60 else "#F2B632" if v >= 40 else "#E0533D"))
        self.check("eigen grenzen 60/40: heatmap rekent ermee", an.quality == (60.0, 40.0) and bad == 0 and
                   an.overlap_min == 40.0, "%d van %d plekken fout" % (bad, len(cols)))
        drawn = " ".join(str(app.legend.itemcget(i, "text")) for i in app.legend.find_all()
                         if app.legend.type(i) == "text")
        self.check("legenda op het scherm: nieuwe grenzen en '(eigen grenzen)'", "≥60" in drawn and "40–60" in drawn and
                   "(eigen grenzen)" in drawn, drawn)
        self.check("Project: niets afgekapt met de velden open", not clipped_widgets(self.root, (app.left_inner, app.values)),
                   "; ".join(clipped_widgets(self.root, (app.left_inner, app.values))[:4]))
        labs = [str(x.cget("text")) for x in app.fr_own.winfo_children() if x.winfo_class() == "TLabel"]
        self.check("velden heten 'Goed vanaf' en 'Slecht onder' (v0.035)", labs == ["Goed vanaf (px/m)", "Slecht onder (px/m)"],
                   labs)
        self.shot("eigen grenzen")
        app.var_good.set("30")
        app._own_typed(False)
        still = app.own_quality
        app._own_typed(True)
        self.check("Goed lager dan Matig: niet overgenomen, veld springt terug", still == (60.0, 40.0) and
                   app.own_quality == (60.0, 40.0) and app.var_good.get() == "60", app.var_good.get())
        # PDF
        out = os.path.join(self.tmp, "eigen grenzen.pdf")
        keep_save = filedialog.asksaveasfilename
        filedialog.asksaveasfilename = lambda *a, **k: out
        keep_parts = app.pdf_parts
        app.pdf_parts = pdf_parts()
        app.run_export_pdf()
        txt = pdf_plain(pdf_text(out)[1])
        has = lambda t, key: all(_pdf_str(w)[1:-1] in t for w in tx(key).split(". "))
        self.check("PDF met eigen grenzen zegt dat ze afwijken", has(txt, "hw_own") and not has(txt, "hw_cal"))
        # opslaan en openen
        keep_path = app.project_path
        app.project_path = os.path.join(self.tmp, "grenzen.fmls")
        app.save_project()
        with open(app.project_path, "r", encoding="utf-8") as fh:
            d = json.load(fh)
        app.project_path = keep_path
        self.check("eigen grenzen staan in het project en komen terug", d.get("quality") == [60.0, 40.0] and
                   project_from_dict(d)["quality"] == (60.0, 40.0), d.get("quality"))
        self.check("eigen grenzen staan niet in de instellingen van de pc", not {"quality", "overlap_min"} & set(app.settings))
        # Ctrl+Z
        app._hist_check(force=True)
        app.history._last = None
        app.set_own_quality(None)
        app.render_now()
        app._hist_check(force=True)
        lab = app.history.label_undo
        app.undo()
        app.render_now()
        back = app.own_quality == (60.0, 40.0) and quality_thresholds() == (60.0, 40.0) and app.fr_own.winfo_manager() != ""
        app.redo()
        app.render_now()
        self.check("Ctrl+Z / Ctrl+Y van de grenzen", back and app.own_quality is None and quality_thresholds() == (g, m),
                   lab)
        app.run_export_pdf()
        txt = pdf_plain(pdf_text(out)[1])
        self.check("PDF met de ijking zegt 'geijkt op echte shows'", has(txt, "hw_cal") and not has(txt, "hw_own") and
                   re.search(rb"ijking\s*\d", txt, re.I) is None)
        app.pdf_parts = keep_parts
        filedialog.asksaveasfilename = keep_save
        messagebox.askyesno = keep_ask
        # Waarden: stip, geen lege regel, Meer gegevens in beeld
        app.nb_vals.select(TAB_VALUES)
        self.settle()
        self.root.update()
        w = app._val_w
        dots = [w[k + "_dot"] for k in ("angle", "pxm")]
        q = app.analysis.stats[0]["aim_pxm"]
        self.check("Waarden: kwaliteitsstip getekend, zo hoog als een letter", all(
            d.winfo_width() >= app.S(12) and d.find_withtag("stip") for d in dots) and (
                q is None or str(dots[1].itemcget("stip", "fill")) == quality_color(q)), "%d px" % dots[0].winfo_width())
        self.check("Waarden: geen lege regel bovenin (melding alleen als er iets is)", not app.lbl_total.winfo_ismapped() and
                   app.val_canvas.master.winfo_y() <= app.S(8), "%d px" % app.val_canvas.master.winfo_y())
        app._values_note("Test")
        self.root.update()
        y0 = app.val_canvas.master.winfo_y()
        shown = app.lbl_total.winfo_ismapped()
        app._values_note("")
        self.root.update()
        self.check("Waarden: melding laat de waarden niet verspringen", shown and
                   app.val_canvas.master.winfo_y() == y0 and not app.lbl_total.winfo_ismapped())
        app.val_canvas.yview_moveto(0.0)
        self.root.update()
        end = app.btn_more.winfo_rooty() + app.btn_more.winfo_height()
        lim = app.val_canvas.winfo_rooty() + app.val_canvas.winfo_height()
        many = len(app.analysis.stats[0].get("areas", [])) > 1 or bool(w["angle_text"].cget("text"))
        room = self.root.winfo_height() >= app.S(860)
        self.check("Waarden: 'Meer gegevens' zonder scrollen in beeld", end <= lim or many or not room,
                   "onderkant %d, zichtbaar tot %d px%s" % (end, lim, "" if room and not many else
                                                             " (extra regels of laag venster: scrollen mag)"))
        self.shot("waarden")
        app.nb_vals.select(TAB_PROPS)
        app.nb_left.select(0)
        self.settle()
        self.check("terug als eerst", self.state() == self.start)

    def t_lenses(self):
        """v0.035: eerlijke dekking (goed / matig / slecht / geblokkeerd / niet in beeld) en het venster Lenzen vergelijken."""
        app = self.app
        T = lambda *v: split_text(v)
        self.check("verdeling in woorden: wat 0 is, valt weg", T(62, 38, 0, 0, 0) == "62 % goed, 38 % matig" and
                   T(100, 0, 0, 0, 0) == "100 % goed" and good_text((0, 88, 12, 0, 0)) == "0 %", T(62, 38, 0, 0, 0))
        self.check("klein restje blijft zichtbaar, nooit 100 % als er nog iets anders is",
                   T(99.8, 0, 0.2, 0, 0) == "99 % goed, <1 % slecht", T(99.8, 0, 0.2, 0, 0))
        whole = [t for _n, _v, t, _c in split_parts((33.4, 33.3, 33.3, 0, 0))]
        self.check("afgeronde delen zijn samen 100 %", sum(int(t.split()[0]) for t in whole) == 100, " + ".join(whole))
        app.select(0)
        app.show_section(0)
        self.settle()
        g, m = quality_thresholds()
        bad = []
        for i, st in enumerate(app.analysis.stats):
            an = app.analysis
            cnt = an.counts[i]
            idx = [k for k in range(len(an.cells)) if cnt is None or cnt[k]]
            v, raw = an.per_cam[i], an.raw[i]
            n = [sum(1 for k in idx if v[k] is not None and v[k] >= g),
                 sum(1 for k in idx if v[k] is not None and m <= v[k] < g),
                 sum(1 for k in idx if v[k] is not None and v[k] < m),
                 sum(1 for k in idx if v[k] is None and raw[k] is not None), sum(1 for k in idx if raw[k] is None)]
            if max(abs(100.0 * a / len(idx) - b) for a, b in zip(n, st["split"])) > 1e-6 or abs(sum(st["split"]) - 100) > 1e-6:
                bad.append(app.cameras[i].name)
        self.check("verdeling klopt met een losse telling, samen 100 %", not bad, "; ".join(bad) or " | ".join(
            split_text(st["split"]) for st in app.analysis.stats))
        st = app.analysis.stats[0]
        w = app._val_w
        app.nb_vals.select(TAB_VALUES)
        self.root.update()
        bar = app.split_bar.find_withtag("split")
        self.check("Waarden: 'in beeld', balk en regel", w["cover_name"].cget("text") == "in beeld" and
                   w["split"].cget("text") == split_text(st["split"]) and
                   sum(1 for q in bar if app.split_bar.type(q) == "rectangle") == len(split_parts(st["split"])) and
                   app.split_bar.winfo_ismapped(), w["split"].cget("text"))
        self.check("cameralijst: kolom Dekking met het belangrijkste voorop", str(app.tree.heading("cov", "text")) == tx("col_cover")
                   and cover_short(st["split"], st["hall"]) in app.tree.item("0", "values") and
                   app.cover_tip_text(0).split("\n")[0] == split_text(st["split"]).split(", ")[0], app.tree.item("0", "values"))
        self.shot("dekking in Waarden")
        # andere grenzen = andere verdeling (niets uit het geheugen)
        app.set_own_quality((60.0, 40.0))
        self.settle()
        self.check("andere grenzen: verdeling rekent opnieuw", app.analysis.stats[0]["split"][0] <= st["split"][0] and
                   app.analysis.stats[0]["split"][2] >= st["split"][2], split_text(app.analysis.stats[0]["split"]))
        app.set_own_quality(None)
        self.settle()
        # venster
        app.nb_vals.select(TAB_PROPS)
        self.root.update()
        self.check("Eigenschappen: knop Vergelijken… bij Lens, niets afgekapt", app.btn_lenses.winfo_ismapped() and
                   not clipped_widgets(app.cam_props), "; ".join(clipped_widgets(app.cam_props)[:3]))
        app._hist_check(force=True)
        before, steps = self.state(), len(app.history.undo_stack)
        cam = app.cameras[0]
        lens0 = cam.lens
        app.btn_lenses.invoke()
        self.root.update()
        lc = app._lens_win._compare if app._lens_win is not None else None
        self.check("venster Lenzen vergelijken opent", lc is not None)
        if lc is None:
            return
        t0 = time.perf_counter()
        self.wait(lambda: len(lc.rows) == len(LENSES), 60)
        self.speed("alle %d lenzen uitgerekend < 4 s" % len(LENSES), time.perf_counter() - t0 < 4.0,
                   "%.1f s" % (time.perf_counter() - t0))
        self.wait(lambda: lc.wide_done or app.analysis.occ_sig is None, 240)
        self.wait(lambda: not lc.todo and lens0 in lc.exact, 60)
        self.root.update()
        self.check("tabel: huidige lens = precies wat Waarden toont", lc.rows[lens0] == st["split"], split_text(lc.rows[lens0]))
        self.check("elke lens samen 100 %", all(abs(sum(v) - 100) < 1e-6 for v in lc.rows.values()), "  |  ".join(
            "%s: %s" % (l.name, split_text(lc.rows[l.name])) for l in LENSES))
        self.check("venster: niets afgesneden, past op het scherm", not clipped_widgets(lc.win) and
                   lc.win.winfo_rooty() + lc.win.winfo_height() <= self.root.winfo_screenheight(),
                   "; ".join(clipped_widgets(lc.win)[:3]) or "%d x %d px" % (lc.win.winfo_width(), lc.win.winfo_height()))
        self.shot("venster Lenzen vergelijken", lc.win)
        pose = [getattr(cam, k) for k in ("x", "y", "z", "pan", "tilt", "roll", "flip")]
        est = dict(lc.rows)
        off = []
        for k, l in enumerate(LENSES):               # elke lens aanklikken: voorbeeld = echte analyse
            lc.click(app.S(lc.ROW) * (k + 0.5))
            self.root.update()
            self.settle()
            app.render_now()
            got = app.analysis.stats[0]["split"]
            if cam.lens != l.name or app.analysis.cameras[0].lens != l.name:
                off.append("%s niet gekozen" % l.name)
            elif max(abs(a - b) for a, b in zip(got, est[l.name])) > 1.0:
                off.append("%s: tabel %s, echt %s" % (l.name, split_text(est[l.name]), split_text(got)))
        self.check("aanklikken: plattegrond, camerabeeld en Waarden volgen; tabel klopt binnen 1 %", not off, "; ".join(off))
        self.check("een voorbeeld verandert nooit de plek of richting en is geen stap in Ctrl+Z",
                   [getattr(cam, k) for k in ("x", "y", "z", "pan", "tilt", "roll", "flip")] == pose and
                   len(app.history.undo_stack) == steps)
        use = {n: v[0] + v[1] for n, v in lc.rows.items()}
        near = [n for n in use if use[n] >= max(use.values()) - SPLIT_NEAR]
        self.check("beste lens: bruikbaar (goed + matig) hooguit 5 onder de hoogste, daarvan het meeste goed (v0.036)",
                   lc.best() in near and round(lc.rows[lc.best()][0]) == max(round(lc.rows[n][0]) for n in near),
                   "%s, nu %s" % (lc.best(), lens0))
        few = lambda n: miss_text(lc.rows[n], lc.hall())
        lc.draw()
        self.check("venster: 'mist x %' in het rood bij elke lens die veel mist, en alleen daar (v0.036)",
                   sorted(lc.cv.itemcget(q, "text") for q in lc.cv.find_withtag("misttekst")) ==
                   sorted(few(l.name) for l in LENSES if few(l.name)) and
                   bool(lc.cv.find_withtag("mist")) == any(few(l.name) for l in LENSES),
                   ", ".join("%s: %s" % (l.name, cover_short(lc.rows[l.name], lc.hall())) for l in LENSES))
        now = lc.start                                    # beste en nu op dezelfde regel, met de langste tekst: moet passen
        lc.start = lc.best()
        real, lc.rows = lc.rows, {n: (0.0, 20.0, 40.0, 10.0, 30.0) for n in lc.rows}
        lc.draw()
        ends = [lc.cv.bbox(q)[2] for q in lc.cv.find_withtag("dekking")]
        marks = [lc.cv.bbox(q)[0] for q in lc.cv.find_withtag("merk") if lc.cv.itemcget(q, "text")]
        lc.start, lc.rows = now, real
        lc.draw()
        self.check("venster: tekst en 'beste • nu' niet over elkaar", bool(marks) and max(ends) < min(marks),
                   "tekst tot %d, merk vanaf %d px" % (max(ends), min(marks or [0])))
        lc.cancel()
        self.settle()
        app._hist_check(force=True)
        self.check("Annuleren: alles terug, geen stap", self.state() == before and app._lens_win is None and
                   app.var_lens.get() == lens0 and len(app.history.undo_stack) == steps)
        other = next(l.name for l in LENSES if l.name != lens0)
        app.show_lenses()
        lc = app._lens_win._compare
        lc.show(other)
        self.root.update()
        lc.use()
        self.root.update()
        app._hist_check(force=True)
        ok = cam.lens == other and app.var_lens.get() == other and app._lens_win is None
        lab = app.history.label_undo
        app.undo()
        self.settle()
        self.check("Deze lens gebruiken: lens gekozen, één stap, Ctrl+Z zet terug", ok and "lens" in lab and
                   app.cameras[0].lens == lens0, lab)
        self._check_miss()
        # namen op de plattegrond
        app.show_section(0)
        self.settle()
        cv = app.canvas
        tags = [i for i in cv.find_withtag("camname")]
        box = [cv.bbox(i) for i in tags if cv.type(i) == "rectangle"]
        texts = [cv.itemcget(i, "text") for i in tags if cv.type(i) == "text"]
        clash = [1 for a in range(len(box)) for b in range(a) if box[a][0] < box[b][2] - 3 and box[b][0] < box[a][2] - 3 and
                 box[a][1] < box[b][3] - 3 and box[b][1] < box[a][3] - 3]
        self.check("cameranamen op een bordje, niet over elkaar (v0.035)", sorted(texts) == sorted(c.name for c in app.cameras)
                   and len(box) == len(app.cameras) and not clash, ", ".join(texts))
        # zelftest: TRAAG is geen FOUT
        keep = self.results
        self.results = []
        self.speed("x", False)
        self.speed("y", True)
        res, self.results = self.results, keep
        self.check("snelheid niet gehaald = TRAAG, geen FOUT", [q[2] for q in res] == ["traag", True])
        self.check("terug als eerst", self.state() == self.start)

    def _check_miss(self):
        """v0.036: wat een camera mist staat voorop, en de tracking area is altijd te zien."""
        app = self.app
        self.check("'mist' vanaf meer dan 5 %, geblokkeerd telt mee", miss_text((70, 0, 0, 0, 30)) == "mist 30 %" and
                   miss_text((90, 0, 0, 6, 4)) == "mist 10 %" and miss_text((95, 0, 0, 2, 3)) == "" and
                   miss_text((70, 0, 0, 0, 30), True) == "", miss_text((70, 0, 0, 0, 30)))
        self.check("kort: mist, anders slecht, anders goed", cover_short((70, 0, 0, 0, 30)) == "mist 30 %" and
                   cover_short((0, 64, 36, 0, 0)) == "36 % slecht" and cover_short((0, 59, 35, 6, 0)) == "35 % slecht" and cover_short((99, 1, 0, 0, 0)) == "99 % goed")
        rows = {"a": (70, 0, 0, 0, 30), "b": (55, 38, 0, 7, 0), "c": (60, 31, 9, 0, 0), "d": (0, 20, 80, 0, 0)}
        self.check("beste lens: 70 % goed maar 30 % mist wint niet", best_split(rows, "abcd") == "c", best_split(rows, "abcd"))
        cam = app.cameras[0]
        keep = (cam.lens, app.heat_mode())
        app.select(0)
        app.show_section(0)
        app.var_heat.set(HEAT_LABEL["selected"])
        app.on_heat_change()
        cam.lens = max(LENSES, key=lambda l: l.fx if hasattr(l, "fx") else -l.hfov).name
        app.invalidate("analysis")
        self.settle()
        an = app.analysis
        st = an.stats[0]
        miss = miss_text(st["split"], st["hall"])
        cnt = an.counts[0]
        want = sum(1 for k, v in enumerate(an.per_cam[0]) if v is None and (cnt is None or cnt[k]))
        got = an.missed(0)
        self.check("plattegrond: precies het gemiste stuk is gearceerd", (got is None) == (miss == "") and
                   (got is None or sum(got) == want), "%s, %d plekken" % (miss or "mist niets", 0 if got is None else sum(got)))
        cv = app.canvas
        zones = [zn for zn in app.zones if not cam.areas or zn.name in cam.areas]
        rim = cv.find_withtag("trackline")
        if st["hall"]:
            self.check("hele zaal zonder tracking area: geen rand of arcering, wel een tip", not rim and got is None and
                       app._val_w["tip"].cget("text") == HALL_TIP_SHORT)
        else:
            self.check("rand van de tracking area staat op de tekening", (bool(rim) or not an.grid.dxf_n or cnt is not None)
                       and all(app.tracking_color(zn.name) == cam.color for zn in zones), "%d lijnen" % len(rim))
        app.nb_vals.select(TAB_VALUES)
        self.root.update()
        lb = app._val_w["miss"]
        self.check("Waarden: 'mist x % van de tracking area' voorop", (lb.cget("text").startswith(miss) and lb.winfo_ismapped())
                   if miss else not lb.winfo_manager(), lb.cget("text"))
        self.check("cameralijst: rood als de camera veel mist", ("mist" in app.tree.item("0", "tags")) == bool(miss))
        self.check("legenda: 'Mist (gearceerd)' alleen als het er is", (tx("lg_miss") in [
            app.legend.itemcget(q, "text") for q in app.legend.find_all() if app.legend.type(q) == "text"]) == bool(miss))
        sm = camera_summary(an.cameras[0], st)
        self.check("PDF: 'mist' bij de dekking", sm["miss"] == miss)
        self.shot("wat de lens mist")
        cam.lens = keep[0]
        app.var_heat.set(HEAT_LABEL[keep[1]])
        app.on_heat_change()
        app.nb_vals.select(TAB_PROPS)
        app.invalidate("analysis")
        self.settle()

    @staticmethod
    def _solid_bytes(ring=None, z0=0.0, z1=1.0, radius=None, text_transform=b"1 0 0 0 1 0 0 0 1 0 0 0 1 "):
        """Bouwt zelf de binaire data van een 3D-solid: een plaat met deze omtrek, of een ronde schijf."""
        recs = []

        def rec(name, *args):
            recs.append((name, list(args)))
            return len(recs) - 1
        P = lambda k: ("p", k)
        base = [P(-1), ("i", -1), P(-1)]
        rec("body", *(base + [P(1), P(-1), P(1)]))
        rec("transform", *(base[:2] + [("t", text_transform)]))
        faces = []

        def face(surface, loops):
            """loops: [[(punt a, punt b, kromme of None), ...], ...]"""
            su = rec(*surface)
            first = nxt = -1
            for lp in reversed(loops):
                n = len(recs)
                m = len(lp)
                rec("loop", *(base + [P(nxt), P(n + 1), P(-1)]))
                for q in range(m):
                    rec("coedge", *(base + [P(n + 1 + (q + 1) % m), P(n + 1 + (q - 1) % m), P(-1), P(n + 1 + m + q),
                                            ("b", False), P(n), ("i", 0), P(-1)]))
                tail = n + 1 + 2 * m
                extra = []
                for q, (a, b, cv) in enumerate(lp):
                    v = tail + len(extra)
                    extra += [("vertex", base + [P(-1), ("i", 0), P(v + 1)]), ("point", base + [("v", a)]),
                              ("vertex", base + [P(-1), ("i", 0), P(v + 3)]), ("point", base + [("v", b)])]
                    c = -1
                    if cv is not None:
                        c = tail + len(extra)
                        extra.append(cv)
                    rec("edge", *(base + [P(v), ("d", 0.0), P(v + 2), ("d", 2.0 * math.pi if cv is not None else 1.0),
                                          P(-1), P(c), ("b", False)]))
                for name, args in extra:
                    rec(name, *args)
                nxt = first = n
            faces.append(rec("face", *(base + [P(-1), P(first), P(-1), P(-1), P(su), ("b", False), ("b", False)])))
        if radius is None:
            for z in (z0, z1):
                pts = [(x, y, z) for x, y in ring]
                face(("plane-surface", ("v", pts[0]), ("v", (0.0, 0.0, 1.0))),
                     [[(a, b, None) for a, b in zip(pts, pts[1:] + pts[:1])]])
            for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
                q = [(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)]
                face(("plane-surface", ("v", q[0]), ("v", (1.0, 0.0, 0.0))),
                     [[(a, b, None) for a, b in zip(q, q[1:] + q[:1])]])
        else:
            def circle(z):
                p = (radius, 0.0, z)
                return (p, p, ("ellipse-curve", base + [("v", (0.0, 0.0, z)), ("v", (0.0, 0.0, 1.0)),
                                                        ("v", (radius, 0.0, 0.0)), ("d", 1.0)]))
            for z in (z0, z1):
                face(("plane-surface", ("v", (0.0, 0.0, z)), ("v", (0.0, 0.0, 1.0))), [[circle(z)]])
            face(("cone-surface", ("v", (0.0, 0.0, 0.0)), ("v", (0.0, 0.0, 1.0)), ("v", (radius, 0.0, 0.0))),
                 [[circle(z0)], [circle(z1)]])
        out = [b"ASM BinaryFile4", struct.pack("<4i", 22000, 0, 1, 0)]
        out += [bytes((7, len(t))) + t for t in (b"zelftest", b"ASM", b"nu")]
        out.append(b"".join(b"\x06" + struct.pack("<d", v) for v in (1.0, 1e-6, 1e-10)))
        for name, args in recs:
            parts = name.split("-")
            for k, part in enumerate(parts):
                out.append(bytes((14 if k < len(parts) - 1 else 13, len(part))) + part.encode())
            for q, v in args:
                out.append(b"\x0c" + struct.pack("<i", v) if q == "p" else b"\x04" + struct.pack("<i", v) if q == "i" else
                           b"\x06" + struct.pack("<d", v) if q == "d" else (b"\x0a" if v else b"\x0b") if q == "b" else
                           b"\x13" + struct.pack("<3d", *v) if q == "v" else b"\x12" + struct.pack("<I", len(v)) + v)
            out.append(b"\x11")
        out.append(b"\x0d\x0fEnd-of-ASM-data")
        return b"".join(out)

    def t_solids(self):
        """v0.036: 3D-solids lezen, hoogste vloer, melding als iets niet gelezen is, podium uit alleen lijnen."""
        app = self.app
        # het podium is in centimeters getekend en wordt 10 x vergroot in de tekening gezet (zoals op een echte show)
        ring = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 400.0), (600.0, 400.0), (600.0, 600.0), (0.0, 600.0)]
        solids = [("A1", self._solid_bytes(ring, 80.0, 100.0)),
                  ("A2", self._solid_bytes(z0=130.0, z1=150.0, radius=200.0, text_transform=b"1 0 0 0 1 0 0 0 1 300 -300 0 1 ")),
                  ("A3", None), ("A4", self._solid_bytes([(0.0, 0.0), (5.0, 0.0), (5.0, 5.0), (0.0, 5.0)], 0.0, 5.0))]
        t = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC", "0", "SECTION", "2", "BLOCKS",
             "0", "BLOCK", "2", "Zelftestpodium", "10", "0", "20", "0", "30", "0"]
        for h, _b in solids:
            t += ["0", "3DSOLID", "5", h, "8", "Podium"]
        t += ["0", "ENDBLK", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES", "0", "INSERT", "8", "0", "2", "Zelftestpodium",
              "10", "5000", "20", "5000", "30", "0", "41", "10", "42", "10", "43", "10",
              "0", "3DFACE", "8", "Los", "10", "0", "20", "0", "30", "-9000", "11", "900", "21", "0", "31", "-9000",
              "12", "900", "22", "900", "32", "-9000", "13", "0", "23", "900", "33", "-9000", "0", "ENDSEC",
              "0", "SECTION", "2", "ACDSDATA"]
        for h, b in solids:
            if b is not None:
                hx = b.hex().upper()
                t += ["0", "ACDSRECORD", "90", "1", "320", h, "94", str(len(b))]
                for k in range(0, len(hx), 254):
                    t += ["310", hx[k:k + 254]]
        t += ["0", "ENDSEC", "0", "EOF"]
        path = os.path.join(self.tmp, "zelftest solids.dxf")
        with open(path, "w", encoding="cp1252") as fh:
            fh.write("\n".join(t) + "\n")
        sc = DxfScene.open(path)
        area = {}
        for tr in sc.geo.tris:
            z = [p[2] for p in tr]
            if max(z) - min(z) < 1e-6:
                (ax, ay, _a), (bx, by, _b), (cx, cy, _c) = tr
                k = round(z[0], 2)
                area[k] = area.get(k, 0.0) + abs((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) / 2.0
        info = ", ".join("%s m: %s m²" % (fmt(k, 2), fmt(v, 1)) for k, v in sorted(area.items()))
        self.check("3D-solid: vlakken op de goede hoogte en maat, ook in een vergroot blok",
                   abs(area.get(1.0, 0) - 52.0) < 0.01 and abs(area.get(0.8, 0) - 52.0) < 0.01, info)
        self.check("3D-solid: ronde vorm en eigen verplaatsing", abs(area.get(1.5, 0) - math.pi * 4.0) < 0.15, info)
        self.check("klein voorwerp doet niet mee, anders wordt het te zwaar", len(sc.geo.tris) < 400, len(sc.geo.tris))
        self.check("niet gelezen solids worden geteld, per blok", sc.geo.solid_n == 4 and sum(sc.geo.solid_bad.values()) == 1
                   and [sc.geo.groups[g][1] for g in sc.geo.solid_bad] == [("Zelftestpodium",)], solids_text(1, 4))
        two = DxfScene.open(path)
        self.check("snelle kopie bewaart de solids en het aantal", two.from_cache and two.ntri == sc.ntri and
                   (two.geo.solid_n, two.geo.solid_bad) == (sc.geo.solid_n, sc.geo.solid_bad))
        st = sc.stage(Layout(heat_blocks=["Zelftestpodium"]))
        self.check("hoogste vloer klopt vanzelf, ook met een los voorwerp ver onder de vloer",
                   4.5 < st.auto_floor_max < 5.5 and abs(st.surface_z - 1.0) < 0.05,
                   "hoogste vloer %s m, podium %s m" % (fmt(st.auto_floor_max, 1), fmt(st.surface_z, 1)))
        self.check("kapotte solid: geen fout, wel geteld", solid_mesh(b"ASM BinaryFile4" + b"\x07" * 40, 0.001) == ([], [], False))
        # rekenwerk los
        sq = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        tot = sum(abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2.0 for a, b, c in
                  polygon_triangles([sq(0, 0, 10, 10), sq(2, 2, 4, 4), sq(6, 5, 8, 9)]))
        self.check("vlak met gaten: oppervlakte klopt", abs(tot - 88.0) < 1e-6, fmt(tot, 2))
        w = math.sqrt(0.5)
        arc = _bspline_points(2, [0, 0, 0, 1, 1, 1], [(1, 0, 0, 1), (w, w, 0, w), (0, 1, 0, 1)], True, 0.0, 1.0, 8)
        self.check("kromme rand: kwart cirkel ligt op de cirkel", all(abs(math.hypot(p[0], p[1]) - 1.0) < 1e-9 for p in arc))
        # podium van losse lijnen: delen met een kier van 1,5 m
        segs = []
        for i in range(6):
            for j in range(4):
                p = sq(i * 3.5, j * 3.5, i * 3.5 + 2.0, j * 3.5 + 2.0)
                segs += [a + b for a, b in zip(p, p[1:] + p[:1])]
        outs = fitting_outlines([segs])
        self.check("podium van losse delen: toch één vlak", len(outs) == 1 and abs(polygon_area(outs[0]) - 19.5 * 12.5) < 25.0,
                   "%d, %s m²" % (len(outs), fmt(polygon_area(outs[0]), 0) if outs else "–"))
        # losse snippers
        grid = {(i, j): 0 for i in range(20) for j in range(20)}
        grid.update({(40 + i, 0): 0 for i in range(10)})
        cells = [(i, j, 0.0, 0.0, 0.0) for i, j in grid]
        found = {c[:2]: k for k, c in enumerate(cells)}
        self.check("losse stukjes vloer kleiner dan 3 m² tellen niet mee", len(without_snippets(cells, found, 0.25)) == 400 and
                   len(found) == 400)
        # melding in Wereld
        geo = app.scene.geo
        keep = (geo.solid_n, geo.solid_bad, list(app.world_sel))
        g = next((k for k, (_l, p) in enumerate(geo.groups) if p and app.stage.preview.get(("B", p[-1]))), 0)
        geo.solid_n, geo.solid_bad = 4745, {g: 12}
        app.show_section(5)
        app._on_left_tab()
        app.world_refresh()
        self.root.update()
        lb = app.lbl_world_solid
        self.check("melding in Wereld", lb.winfo_ismapped() and lb.cget("text") ==
                   "12 van de 4.745 solids niet gelezen. Klik om te zien welke.", lb.cget("text"))
        got = app.world_show_unread()
        self.root.update()
        self.check("klik op de melding: het blok is gekozen en licht op in de tekening", got and list(app.world_sel) == got and
                   bool(app.canvas.find_withtag("picksel")), ", ".join(n for _k, n in got))
        self.shot("solids niet gelezen")
        geo.solid_n, geo.solid_bad = keep[0], keep[1]
        app.world_select(keep[2])
        app.world_refresh()
        self.root.update()
        self.check("alles gelezen: geen melding", bool(geo.solid_bad) or not lb.winfo_manager(), "%d solids" % geo.solid_n)
        # naam van een gebied uit de tekening
        n0 = len(app.zones)
        t0 = next((("B", p[-1]) for _l, p in geo.groups if p and outline_from_segments(app.scene.outline(("B", p[-1])))), None)
        if t0 is not None:
            app.world_outline([t0])
            self.root.update()
            new = app.zones[n0:]
            self.check("gebied uit de tekening heet Podium of Gebied, nooit naar het blok", bool(new) and all(
                re.match(r"^(Podium|Gebied \d+)$", zn.name) for zn in new), ", ".join(zn.name for zn in new))
            del app.zones[n0:]
            app.areas.refresh()
            app.areas.invalidate()
        app.show_section(0)
        self.settle()
        self.check("terug als eerst", self.state() == self.start)

    def t_history(self):
        """v0.031: Ctrl+Z / Ctrl+Y voor elke projectwijziging, 100 stappen, ster in de titel en vragen bij
        afsluiten, Ctrl+Z in een veld, knoppen met tooltip, snelheid."""
        app = self.app
        h = app.history
        app.set_mode(None)
        app.render_now()
        app._hist_check(force=True)
        self.root.update()

        def commit():
            app.render_now()
            self.root.update()
            app._hist_check(force=True)

        def roundtrip(name, change):
            commit()
            h._last = None                      # geen samenvoegen met de vorige test
            before = app.hist_state()
            change()
            commit()
            after = app.hist_state()
            if after == before:
                self.check("Ctrl+Z: %s (wijziging gezien)" % name, False, "stand niet veranderd")
                return None
            lab = h.label_undo
            app._hold_bg = True
            t0 = time.perf_counter()
            app.undo()
            app.render_now()
            dt = time.perf_counter() - t0
            app._hold_bg = False
            self.wait(lambda: not app._loading, 120)
            app.render_now()
            back = app.hist_state() == before
            app.redo()
            self.wait(lambda: not app._loading, 120)
            app.render_now()
            fwd = app.hist_state() == after
            self.check("Ctrl+Z / Ctrl+Y: %s" % name, back and fwd, "%s  •  %.0f ms" % (lab, dt * 1000))
            return dt

        times = []
        s_start = app.hist_state()
        cam0 = app.cameras[0]

        def move():
            cam0.x += 1.25
            app.invalidate("analysis", "cameras")
        times.append(roundtrip("camera verplaatsen", move))

        def turn():
            app.cameras[0].pan += 7.0
            app.invalidate("analysis", "cameras")
        times.append(roundtrip("camera draaien", turn))

        def lens():
            app.select(0)
            app.var_lens.set("4 mm" if app.cameras[0].lens != "4 mm" else "6 mm")
            app.apply_props()
        times.append(roundtrip("camera-eigenschap (lens)", lens))
        times.append(roundtrip("camera toevoegen", lambda: app.add_camera()))
        n_cam = len(app.cameras)

        def delc():
            app.select(len(app.cameras) - 1)
            app.del_camera()
        roundtrip("camera verwijderen", delc)
        self.check("na verwijderen + Ctrl+Z + Ctrl+Y: camera's kloppen", len(app.cameras) == n_cam - 1)
        app.undo()                               # camera terug
        commit()
        app.undo()                               # toevoegen ongedaan
        commit()

        def add_block():
            st = app.stage
            ob = Obstacle.from_dict({"name": "Testblok", "x": st.area_bbox[0] + 2, "y": st.area_bbox[1] + 2,
                                     "z": st.surface_z, "w": 2.0, "d": 1.0, "h": 2.0, "rot": 0.0})
            app.obstacles.append(ob)
            app.osel = len(app.obstacles) - 1
            app.blocks.refresh()
            app.blocks.invalidate()
        times.append(roundtrip("blok toevoegen", add_block))

        def move_block():
            app.obstacles[-1].x += 1.0
            app.blocks.invalidate()
        roundtrip("blok verplaatsen", move_block)
        sel_ok = app._left_tab() == "obst"
        app.undo()
        commit()
        self.check("na Ctrl+Z: het juiste onderdeel (Blokken) open en het blok gekozen", sel_ok and
                   app._left_tab() == "obst" and app.osel == len(app.obstacles) - 1, app._left_tab())
        app.redo()
        commit()

        def add_zone():
            st = app.stage
            zn = HeatZone.from_dict({"name": "Testgebied", "x": st.area_bbox[0] + 3, "y": st.area_bbox[1] + 3,
                                     "w": 3.0, "d": 2.0, "rot": 0.0, "z": st.surface_z})
            app.zones.append(zn)
            app.zsel = len(app.zones) - 1
            app.areas.refresh()
            app.areas.invalidate()
        roundtrip("gebied toevoegen", add_zone)

        def add_poly():
            st = app.stage
            x0, y0 = st.area_bbox[0] + 1, st.area_bbox[1] + 1
            zn = HeatZone.from_dict({"name": "Testvorm", "x": x0, "y": y0, "w": 2.0, "d": 2.0, "rot": 0.0,
                                     "z": st.surface_z, "pts": [[x0, y0], [x0 + 2, y0], [x0 + 1, y0 + 2]]})
            app.zones.append(zn)
            app.areas.refresh()
            app.areas.invalidate()
        roundtrip("vrije vorm toevoegen", add_poly)

        def add_person():
            st = app.stage
            ps = Person.from_dict({"name": "Testpersoon", "x": (st.area_bbox[0] + st.area_bbox[2]) / 2,
                                   "y": (st.area_bbox[1] + st.area_bbox[3]) / 2, "h": 1.8, "rot": 0.0})
            app.persons.items.append(ps)
            app.persons.refresh()
            app.persons.invalidate()
        roundtrip("persoon toevoegen", add_person)

        def info():
            app.var_venue.set((app.var_venue.get() or "") + " test")
        roundtrip("projectgegevens", info)
        roundtrip("eigen grenzen", lambda: app.set_own_quality((55.0, 25.0)))
        roundtrip("nulpunt van Follow-Me", lambda: FM_ORIGIN.__setitem__(0, (1.0, 2.0, 0.5, 90.0)))
        mc0 = app.var_multicam.get()
        roundtrip("multicam aan/uit", lambda: (app.var_multicam.set(not mc0), app.on_multicam()))
        names = app.area_names()
        if names:
            roundtrip("tracking area", lambda: app.set_tracking_area(app.cameras[0], [names[-1]]))
        tgt = None
        for key in app.stage.preview:
            if key[0] == "B":
                tgt = key
                break
        if tgt is not None:
            role0 = app.world_layout().role(*tgt)
            roundtrip("Wereld: rol (nog niet toegepast)",
                      lambda: app.world_set_role([tgt], "obst" if role0 != "obst" else None))
            app.world_undo()
            commit()
            lay0 = app.layout().key()

            def apply_world():
                app.world_set_role([tgt], "obst" if role0 != "obst" else None)
                app.world_apply()
                self.wait(lambda: not app._loading, 120)
            roundtrip("Wereld: Toepassen (rekent terug)", apply_world)
            app.undo()
            self.wait(lambda: not app._loading, 120)
            commit()
            app.undo()
            commit()
            self.check("Wereld na Ctrl+Z: indeling weer als eerst", app.layout().key() == lay0)
        # weer netjes: met Ctrl+Z terug tot de stand van vóór deze test
        for _ in range(60):
            if app.hist_state() == s_start or not h.can_undo:
                break
            app.undo()
            self.wait(lambda: not app._loading, 120)
            commit()
        self.check("met Ctrl+Z helemaal terug naar de stand van vóór de test", app.hist_state() == s_start)
        # snelheid
        ok_t = [t for t in times if t is not None]
        self.speed("Ctrl+Z van camera/blok < 150 ms", ok_t and max(ok_t) < 0.15,
                   ", ".join("%.0f" % (t * 1000) for t in ok_t) + " ms")
        # samenvoegen (pijltjes binnen 1 s) en grens van 100 stappen
        commit()
        n0 = len(h.undo_stack)
        h._last = None
        for _ in range(5):
            app.cameras[0].x += 0.1
            app._hist_check(force=True)            # zonder tekenen: zoals snel achter elkaar pijltjes drukken
        self.check("vijf kleine verschuivingen binnen 1 s = één stap", len(h.undo_stack) == min(n0 + 1, HIST_LIMIT),
                   "%d -> %d" % (n0, len(h.undo_stack)))
        app.undo()
        commit()
        hh = History()
        hh.reset("0")
        for k in range(1, 131):
            hh.record("stap %d" % k, str(k))
        self.check("geschiedenis: hooguit %d stappen" % HIST_LIMIT, len(hh.undo_stack) == HIST_LIMIT and
                   hh.label_undo == "stap 130")
        hh.undo()
        hh.record("nieuw", "x")
        self.check("na Ctrl+Z en een nieuwe wijziging: Opnieuw vervalt", not hh.can_redo)
        # ster in de titel en opslaan
        path = os.path.join(self.tmp, "geschiedenis.fmls")
        pp, app.project_path = app.project_path, path
        app.save_project()
        clean = not h.dirty and not str(self.root.title()).startswith("●")
        app.cameras[0].x += 0.5
        app.invalidate("analysis", "cameras")
        commit()
        star = h.dirty and str(self.root.title()).startswith("●")
        app.undo()
        commit()
        back_clean = not h.dirty and not str(self.root.title()).startswith("●")
        self.check("titel: ● bij niet opgeslagen, weg na opslaan en na Ctrl+Z tot de opgeslagen stand",
                   clean and star and back_clean, str(self.root.title()))
        app.cameras[0].x += 0.5
        app.invalidate("analysis", "cameras")
        commit()
        asked = []
        old_ync = messagebox.askyesnocancel
        messagebox.askyesnocancel = lambda *a, **k: (asked.append(a), None)[1]     # Annuleren
        destroyed = []
        old_destroy = self.root.destroy
        self.root.destroy = lambda: destroyed.append(1)
        try:
            app.on_close()
            self.check("afsluiten met wijzigingen: vraagt 'opslaan?', Annuleren = blijft open", len(asked) == 1 and
                       not destroyed)
            self.check("vraag bij afsluiten: alleen de vraag, geen uitleg (v0.031.3)", asked and
                       str(asked[0][1]).endswith("opslaan?") and "\n" not in str(asked[0][1]), asked[0][1] if asked else "")
            messagebox.askyesnocancel = lambda *a, **k: True                     # Ja = opslaan
            app.on_close()
            self.check("afsluiten: Ja = eerst opslaan", not h.dirty and destroyed == [1])
        finally:
            messagebox.askyesnocancel = old_ync
            self.root.destroy = old_destroy
        app.project_path = pp
        app.undo()                               # de test-verschuiving weer terug
        commit()
        # knoppen + tooltip
        app._hist_ui()
        self.check("knoppen ↶ ↷ in de menubalk met tooltip van de stap", app.btn_undo.winfo_ismapped() and
                   app.btn_redo.winfo_ismapped() and h.label_undo in app.btn_undo._tip_text and
                   "Ctrl+Z" in app.btn_undo._tip_text, app.btn_undo._tip_text)
        # Ctrl+Z in een veld: alleen dat veld

        class Ev:
            pass
        ent = app.ent_target
        ent.focus_set()
        self.root.update()
        ev = Ev()
        ev.widget = ent
        app._hist_focus_in(ev)
        v0 = ent.get()
        n_steps = len(h.undo_stack)
        ent.insert("end", "9")
        res = app._key_undo(ev)
        self.check("Ctrl+Z in een invoerveld: alleen dat veld terug, project niet", ent.get() == v0 and res == "break"
                   and len(h.undo_stack) == n_steps)
        app.canvas.focus_set()
        self.root.update()
        # Ctrl+Z tijdens tekenen breekt eerst af
        app.set_mode("draw_poly")
        n_steps = len(h.undo_stack)
        app.undo()
        self.check("Ctrl+Z tijdens tekenen: eerst afbreken, geen stap terug", app.mode is None and
                   len(h.undo_stack) == n_steps)
        commit()

    def t_finish(self):
        app = self.app
        if getattr(self, "auto_was", None) is not None:
            app.var_auto.set(self.auto_was)
        if app.stage is not None and hasattr(self, "start"):
            now = json.loads(self.state())
            was = json.loads(self.start)
            self.check("project aan het eind onveranderd", now == was,
                       ", ".join(k for k in sorted(set(now) | set(was)) if now.get(k) != was.get(k)))
        if sys.platform.startswith("win"):
            self.check("schermafbeeldingen gemaakt", sum(1 for f in self.files if f.endswith(".png")) >=
                       (8 if self.kind == "volledig" else 4 if self.kind != "los" else 0),
                       "%d stuks" % sum(1 for f in self.files if f.endswith(".png")))
        self.check("geen foutmeldingen of pop-ups", not self.popups,
                   "; ".join("%s: %s" % p for p in self.popups)[:300])

    # ---- rapport ----
    def report(self, total):
        root, app = self.root, self.app
        ok_all = all(ok for _s, _n, ok, _i in self.results)
        n_ok = sum(1 for r in self.results if r[2] and r[1] != "duur")
        n_slow = sum(1 for r in self.results if r[2] == "traag")
        outcome = ("ALLES OK" if ok_all else "FOUT") + (", %d TRAAG" % n_slow if n_slow else "")
        n_all = sum(1 for r in self.results if r[1] != "duur")
        lines = ["Zelftest %s %s  –  %s" % (APP_NAME, VERSION, self.stamp),
                 "SOORT: %s  (%d van %d onderdelen)" % (self.kind.upper(), len(self.steps), len(self.all_titles)),
                 "advies bij deze versie: %s – %s" % ZT_ADVICE,
                 "overgeslagen: %s" % (", ".join(self.skipped) or "niets"),
                 ijking_text(),
                 "project: %s" % self.fmls,
                 "Python %s  %s  scherm %dx%d  venster %dx%d  Windows-schaal %d %%" % (
                     sys.version.split()[0], sys.platform, root.winfo_screenwidth(), root.winfo_screenheight(),
                     root.winfo_width(), root.winfo_height(), int(round(app.ui * 100))),
                 "UITKOMST: %s  (%d van %d controles goed, %.0f s)" % (outcome, n_ok, n_all, total),
                 ""]
        head = [(s_, n, i) for s_, n, ok, i in self.results if not ok]
        slow = [(s_, n, i) for s_, n, ok, i in self.results if ok == "traag"]
        for word, rows in (("FOUT", head), ("TRAAG", slow)):
            if rows:
                lines.append("In het kort – %s:" % word)
                lines += ["      %s: %s%s" % (s_, n, "  –  " + i[:120] if i else "") for s_, n, i in rows]
                lines.append("")
        cur = None
        for sec, n, ok, info in self.results:
            if sec != cur:
                lines.append("== %s ==" % sec)
                cur = sec
            if n == "duur":
                lines.append("      (%s)" % info)
                continue
            lines.append("%s  %s%s" % ("TRAAG" if ok == "traag" else "OK  " if ok else "FOUT", n, ("  –  " + info) if info else ""))
        lines.append("")
        lines.append("Bestanden (map '%s'):" % os.path.basename(self.filedir))
        for f in self.files:
            lines.append("  " + os.path.basename(f))
        lines.append("")
        lines.append("Meetlog slepen:")
        for t, kind, drag, vals in self.rows:
            lines.append("%9.3f  %-12s %s  %s" % (t, kind, "SLEPEN" if drag else "      ", "  ".join(
                "%s=%s" % (k, ("%.1f" % (v * 1000)) if isinstance(v, float) else v) for k, v in vals.items())))
        try:
            os.makedirs(self.outdir, exist_ok=True)
            with open(os.path.join(self.outdir, "zelftest %s %s %s %s.txt" % (self.name, VERSION, self.kind, self.stamp)), "w",
                      encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
            with open(os.path.join(self.outdir, "zelftest overzicht %s.txt" % VERSION), "a", encoding="utf-8") as fh:
                fh.write("%s  %-9s %-40s %-18s %3d/%-3d controles  %4.0f s\n" % (
                    self.stamp, self.kind, self.name, outcome, n_ok, n_all, total))
        except OSError:
            pass
        return 0 if ok_all else 1


def run_selftest(app, fmls, outdir, kind="volledig", only=()):
    """Zelftest (zie SelfTest) -> 0 (alles OK) of 1."""
    return SelfTest(app, fmls, outdir, kind, only).run()


def main():
    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook
    if sys.platform.startswith("win") and ctypes is not None:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    selftest = None
    if "--zelftest" in sys.argv:
        k = sys.argv.index("--zelftest")
        fmls = sys.argv[k + 1] if k + 1 < len(sys.argv) else ""
        outdir = sys.argv[sys.argv.index("--uit") + 1] if "--uit" in sys.argv else os.path.join(app_data_dir(), "zelftest")
        kind = sys.argv[sys.argv.index("--soort") + 1] if "--soort" in sys.argv else "volledig"
        only = sys.argv[sys.argv.index("--alleen") + 1].split(";") if "--alleen" in sys.argv else ()
        if kind not in ZT_KINDS:
            kind = "volledig"
        selftest = (fmls, outdir, kind, only)
    root = tk.Tk()
    app = App(root, check_updates=selftest is None)
    if sys.platform.startswith("win"):
        try:
            root.state("zoomed")
        except tk.TclError:
            pass
    else:
        root.geometry("1500x900")
    if selftest is not None:
        state = {"rc": 1}

        def go():
            state["rc"] = run_selftest(app, *selftest)
            root.destroy()

        root.after(500, go)
        root.mainloop()
        sys.exit(state["rc"])
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        arg = sys.argv[1]
        if arg.lower().endswith(".dxf"):
            app.var_project.set(os.path.splitext(os.path.basename(arg))[0])
            root.after(200, lambda: app.load_dxf(arg, None, None))
        elif arg.lower().endswith(PROJECT_EXT):
            root.after(200, lambda: app.open_project_path(arg))
    root.mainloop()


if __name__ == "__main__":
    main()

"""Ekspor laporan ke PDF dan Excel (SKPL 3.1.5e, TC63-TC64)."""
import re
from xml.sax.saxutils import escape

PESAN_LIB = ("Pustaka ekspor belum terpasang. Jalankan: "
             "pip install reportlab openpyxl")


def export_pdf(report, path, dicetak=""):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)

    st = getSampleStyleSheet()
    kecil = ParagraphStyle("kecil", parent=st["BodyText"], fontSize=8, leading=10)
    tebal = ParagraphStyle("tebal", parent=kecil, fontName="Helvetica-Bold")
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4),
                            leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                            title=report["title"])
    lebar = doc.width
    P = lambda teks, gaya=kecil: Paragraph(escape(str(teks)), gaya)

    isi = [Paragraph(escape(report["title"]), st["Title"])]
    if dicetak:
        isi.append(P(f"Dicetak: {dicetak}"))
    isi.append(Spacer(1, 8))

    info = Table([[P(k, tebal), P(v)] for k, v in report["info"]],
                 colWidths=[lebar * 0.3, lebar * 0.7])
    info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey)]))
    isi.append(info)

    for t in report["tables"]:
        isi += [Spacer(1, 14), Paragraph(escape(t["title"]), st["Heading3"])]
        if not t["rows"]:
            isi.append(P("(belum ada data)"))
            continue
        bobot = []
        for i, kol in enumerate(t["columns"]):
            panjang = max([len(str(kol))] + [len(str(r[i])) for r in t["rows"]])
            bobot.append(min(max(panjang, 6), 45))
        lebar_kol = [lebar * b / sum(bobot) for b in bobot]
        data = [[P(k, tebal) for k in t["columns"]]]
        data += [[P(c) for c in r] for r in t["rows"]]
        tab = Table(data, colWidths=lebar_kol, repeatRows=1)
        tab.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dff0d8")),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        isi.append(tab)
    doc.build(isi)


def _aman(v):
    s = str(v)
    return " " + s if s.startswith("=") else s  # cegah dibaca sebagai rumus


def _nama_sheet(judul, dipakai):
    dasar = re.sub(r"[\[\]:*?/\\]", "", judul)[:31] or "Sheet"
    nama, n = dasar, 2
    while nama in dipakai:
        sufiks = f" ({n})"
        nama, n = dasar[:31 - len(sufiks)] + sufiks, n + 1
    dipakai.add(nama)
    return nama


def _lebar(ws):
    from openpyxl.utils import get_column_letter
    for kolom in ws.columns:
        huruf = get_column_letter(kolom[0].column)
        ws.column_dimensions[huruf].width = min(
            max(len(str(c.value or "")) for c in kolom) + 2, 60)


def export_excel(report, path, dicetak=""):
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Ringkasan"
    dipakai = {"Ringkasan"}
    ws.append([_aman(report["title"])])
    ws["A1"].font = Font(bold=True, size=14)
    if dicetak:
        ws.append(["Dicetak", dicetak])
    ws.append([])
    for k, v in report["info"]:
        ws.append([_aman(k), _aman(v)])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    _lebar(ws)
    for t in report["tables"]:
        sh = wb.create_sheet(_nama_sheet(t["title"], dipakai))
        sh.append(list(t["columns"]))
        for c in sh[1]:
            c.font = Font(bold=True)
        for r in t["rows"]:
            sh.append([_aman(c) for c in r])
        _lebar(sh)
    wb.save(str(path))
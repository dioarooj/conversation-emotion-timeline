"""Excel report of the model evaluation, built from the warehouse.

    python -m warehouse.excel_report            # writes warehouse/results/emotion_report.xlsx

The workbook is live, not a pasted table: every number on the Overview, Per emotion and
Confusion sheets is an Excel formula (COUNTIFS, AVERAGEIFS, ...) over the Turns sheet, and a
drop-down on the Overview switches all of them between all test dialogues, the ones not seen
in training and the ones also in the training split. The tests recalculate the file in
LibreOffice and check every formula against warehouse/metrics.py.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

from . import metrics as m

HERE = Path(__file__).parent
SUBSET_LABELS = {"all": "All test dialogues", "clean": "Not seen in training", "leaked": "Also in training"}
HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="257DE0")
TITLE = Font(bold=True, size=16)
NOTE = Font(italic=True, color="666666")

# the subset filter as a COUNTIFS criterion pair on the Turns sheet's "subset_key" column:
# each turn carries "clean" or "leaked"; "all" matches both with a wildcard.
def _criterion(n: int) -> str:
    return 'Turns!$I$2:$I${n},IF(Overview!$B$3="{a}","*",IF(Overview!$B$3="{c}","clean","leaked"))'.format(
        n=n, a=SUBSET_LABELS["all"], c=SUBSET_LABELS["clean"])


def _header(ws, row: int, values: list[str]) -> None:
    for j, v in enumerate(values, 1):
        c = ws.cell(row=row, column=j, value=v)
        c.font, c.fill, c.alignment = HEAD, HEAD_FILL, Alignment(horizontal="center")


def build(con, path: Path, subset: str = "all") -> Path:
    turns = con.execute("""
        select dialog_key, turn, speaker, text, gold, pred,
               greatest(p_neutral, p_anger, p_disgust, p_fear, p_joy, p_sadness, p_surprise) as confidence,
               in_train
        from int_turns_scored order by dialog_no, turn""").df()
    wb = Workbook()

    # ---------------------------------------------------------------- Turns (data)
    wt = wb.active
    wt.title = "Turns"
    cols = ["dialog_key", "turn", "speaker", "text", "gold", "pred", "confidence", "correct", "subset_key"]
    wt.append(cols)
    for r in turns.itertuples(index=False):
        wt.append([r.dialog_key, int(r.turn), r.speaker, r.text, r.gold, r.pred, round(float(r.confidence), 6),
                   1 if r.gold == r.pred else 0, "leaked" if r.in_train else "clean"])
    n = len(turns) + 1
    CRIT = _criterion(n)
    col = lambda c: f"Turns!${c}$2:${c}${n}"  # noqa: E731
    tab = Table(displayName="Turns", ref=f"A1:I{n}")
    tab.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    wt.add_table(tab)
    wt.freeze_panes = "A2"
    for c, w in zip("ABCDEFGHI", [12, 6, 8, 70, 10, 10, 11, 8, 11]):
        wt.column_dimensions[c].width = w

    # ---------------------------------------------------------------- Overview
    wo = wb.create_sheet("Overview", 0)
    wo["A1"], wo["A1"].font = "Dialogue emotion report: DailyDialog test split", TITLE
    wo["A3"], wo["B3"] = "Dialogues", SUBSET_LABELS[subset]
    wo["B3"].fill = PatternFill("solid", fgColor="FFF4CC")
    dv = DataValidation(type="list", formula1='"' + ",".join(SUBSET_LABELS.values()) + '"', allow_blank=False)
    wo.add_data_validation(dv)
    dv.add("B3")
    wo["C3"], wo["C3"].font = "<- pick a subset; every number in the workbook follows", NOTE
    rows = [
        ("Turns", f"=COUNTIFS({CRIT})", "0"),
        ("Accuracy", f"=COUNTIFS({CRIT},{col('H')},1)/B5", "0.0%"),
        ("Macro-F1, six emotions", "=AVERAGE('Per emotion'!F4:F9)", "0.000"),
        ("Emotional turns, gold", f"=1-COUNTIFS({CRIT},{col('E')},\"neutral\")/B5", "0.0%"),
        ("Emotional turns, model", f"=1-COUNTIFS({CRIT},{col('F')},\"neutral\")/B5", "0.0%"),
        ("Mean confidence", f"=AVERAGEIFS({col('G')},{CRIT})", "0.000"),
        ("Overconfidence (mean confidence - accuracy)", "=B10-B6", "+0.000;-0.000"),
    ]
    for i, (label, formula, fmt) in enumerate(rows, 5):
        wo.cell(row=i, column=1, value=label)
        c = wo.cell(row=i, column=2, value=formula)
        c.number_format, c.font = fmt, Font(bold=True, size=12)
    wo["A13"], wo["A13"].font = ("Source: warehouse/excel_report.py from the DuckDB warehouse; formulas over the "
                                 "Turns sheet (one row per test turn)."), NOTE
    wo.column_dimensions["A"].width, wo.column_dimensions["B"].width = 44, 24

    # ---------------------------------------------------------------- Per emotion
    we = wb.create_sheet("Per emotion", 1)
    we["A1"], we["A1"].font = "Precision, recall and F1 per label (follows the Overview drop-down)", Font(bold=True)
    _header(we, 2, ["label", "support", "predicted", "precision", "recall", "f1"])
    for i, lab in enumerate(m.LABELS, 3):
        we.cell(row=i, column=1, value=lab)
        tp = f'COUNTIFS({CRIT},{col('E')},$A{i},{col('F')},$A{i})'
        we.cell(row=i, column=2, value=f'=COUNTIFS({CRIT},{col('E')},$A{i})')
        we.cell(row=i, column=3, value=f'=COUNTIFS({CRIT},{col('F')},$A{i})')
        we.cell(row=i, column=4, value=f"=IF(C{i}=0,0,{tp}/C{i})").number_format = "0.000"
        we.cell(row=i, column=5, value=f"=IF(B{i}=0,0,{tp}/B{i})").number_format = "0.000"
        we.cell(row=i, column=6, value=f"=IF(B{i}+C{i}=0,0,2*{tp}/(B{i}+C{i}))").number_format = "0.000"
    chart = BarChart()
    chart.type, chart.title, chart.y_axis.title = "bar", "Scores per label", None
    chart.add_data(Reference(we, min_col=4, max_col=6, min_row=2, max_row=9), titles_from_data=True)
    chart.set_categories(Reference(we, min_col=1, min_row=3, max_row=9))
    chart.height, chart.width = 9, 16
    we.add_chart(chart, "H2")
    for c in "ABCDEF":
        we.column_dimensions[c].width = 12

    # ---------------------------------------------------------------- Confusion
    wc = wb.create_sheet("Confusion", 2)
    wc["A1"], wc["A1"].font = "Confusion matrix: rows = gold label, columns = predicted (counts)", Font(bold=True)
    _header(wc, 2, ["gold \\ predicted"] + m.LABELS)
    for i, g in enumerate(m.LABELS, 3):
        wc.cell(row=i, column=1, value=g).font = Font(bold=True)
        for j, p in enumerate(m.LABELS, 2):
            letter = get_column_letter(j)
            wc.cell(row=i, column=j, value=f'=COUNTIFS({CRIT},{col('E')},$A{i},{col('F')},{letter}$2)')
    wc.conditional_formatting.add("B4:H9", ColorScaleRule(start_type="min", start_color="F3F8FE",
                                                          end_type="max", end_color="1B64BE"))
    wc["A11"], wc["A11"].font = "Colour scale on the six emotion rows only; neutral dominates the counts.", NOTE
    wc.column_dimensions["A"].width = 18

    from datetime import datetime
    wb.properties.creator = wb.properties.lastModifiedBy = "dioarooj"
    wb.properties.created = wb.properties.modified = datetime(2027, 1, 1)
    wb.properties.title = "Dialogue emotion report"
    wb.calculation.fullCalcOnLoad = True  # formulas are stored without values; Excel computes them on open
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=HERE / "build" / "warehouse.duckdb")
    ap.add_argument("--out", default=HERE / "results" / "emotion_report.xlsx")
    a = ap.parse_args()
    print(build(m.connect(a.db), Path(a.out)))


if __name__ == "__main__":
    main()


def recalculate(path: Path, subset: str = "all", soffice: str = "soffice") -> dict:
    """Set the drop-down, let LibreOffice recalculate every formula, and read the values back."""
    import shutil
    import subprocess
    import tempfile

    from openpyxl import load_workbook

    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        wb = load_workbook(path)
        wb["Overview"]["B3"] = SUBSET_LABELS[subset]
        src = d / "in" / "report.xlsx"
        src.parent.mkdir()
        wb.save(src)
        subprocess.run([shutil.which(soffice) or soffice, "--headless", f"-env:UserInstallation=file://{d}/profile",
                        "--convert-to", "xlsx", "--outdir", str(d / "out"), str(src)],
                       check=True, capture_output=True, timeout=300)
        v = load_workbook(d / "out" / "report.xlsx", data_only=True)
        o, e, c = v["Overview"], v["Per emotion"], v["Confusion"]
        return {
            "turns": o["B5"].value, "accuracy": o["B6"].value, "macro_f1_emotions": o["B7"].value,
            "gold_emotional_share": o["B8"].value, "pred_emotional_share": o["B9"].value,
            "mean_confidence": o["B10"].value,
            "per_emotion": {e.cell(row=i, column=1).value: [e.cell(row=i, column=k).value for k in range(2, 7)]
                            for i in range(3, 10)},
            "confusion": {c.cell(row=i, column=1).value: [c.cell(row=i, column=j).value for j in range(2, 9)]
                          for i in range(3, 10)},
        }

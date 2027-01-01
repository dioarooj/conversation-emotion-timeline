"""The Excel report's formulas, recalculated by LibreOffice, equal the SQL metrics."""
import shutil

import pytest
from openpyxl import load_workbook

from warehouse import excel_report as x
from warehouse import metrics as m
from warehouse.test_dashboard import built  # noqa: F401  (fixture)
from warehouse.test_warehouse import raw  # noqa: F401  (fixture)


@pytest.fixture
def report(built, tmp_path):  # noqa: F811
    con = built[0]
    return con, x.build(con, tmp_path / "r.xlsx")


def test_structure(report):
    con, path = report
    wb = load_workbook(path)
    assert wb.sheetnames == ["Overview", "Per emotion", "Confusion", "Turns"]
    turns = wb["Turns"]
    assert turns.max_row == con.execute("select count(*) from int_turns_scored").fetchone()[0] + 1
    assert "Turns" in turns.tables
    o = wb["Overview"]
    assert o["B5"].value.startswith("=COUNTIFS(") and o["B7"].value == "=AVERAGE('Per emotion'!F4:F9)"
    dv = o.data_validations.dataValidation[0]
    assert "B3" in str(dv.sqref) and "Also in training" in dv.formula1
    assert wb.properties.creator == "dioarooj"


@pytest.mark.skipif(shutil.which("soffice") is None, reason="needs LibreOffice")
@pytest.mark.parametrize("subset", ["all", "clean", "leaked"])
def test_formulas_match_sql(report, subset):
    con, path = report
    got = x.recalculate(path, subset)
    k = m.kpis(con, subset)
    for key in ("turns", "accuracy", "macro_f1_emotions", "gold_emotional_share", "pred_emotional_share"):
        assert got[key] == pytest.approx(k[key], abs=1e-9), key
    per = m.per_emotion(con, subset).set_index("label")
    for lab, (support, predicted, prec, rec, f1) in got["per_emotion"].items():
        assert [support, predicted] == [per.loc[lab, "support"], per.loc[lab, "predicted"]]
        assert [prec, rec, f1] == pytest.approx([per.loc[lab, c] for c in ("precision", "recall", "f1")], abs=1e-9)
    conf = m.confusion(con, subset).pivot(index="gold", columns="pred", values="n")
    for g, row in got["confusion"].items():
        assert row == [conf.loc[g, p] for p in m.LABELS]

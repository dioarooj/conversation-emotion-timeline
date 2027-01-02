"""BigQuery dialect: compilation and the engine-independent table comparison (no cloud access needed)."""
import numpy as np
import pandas as pd
import pytest

from warehouse.bigquery import BQ_MODELS, bigquery_models, compare, compile_bq, compile_test_bq
from warehouse.pipeline import build_order, compile_tests, dependencies, read_models


def test_overrides_keep_the_same_graph():
    duck, bq = read_models(), bigquery_models()
    assert set(bq) == set(duck)
    assert set(read_models(BQ_MODELS)) <= set(duck)
    assert build_order(dependencies(bq)) == build_order(dependencies(duck))


def test_compile():
    sql = compile_bq("select * from {{ ref('stg_turns') }} t join raw.predictions p on true", "proj.ds")
    assert sql == "select * from `proj.ds.stg_turns` t join `proj.ds.raw_predictions` p on true"
    assert "`proj.ds.stg_turns`" in compile_test_bq("select * from main.stg_turns where x", "proj.ds")
    assert compile_test_bq("select * from main.q offset 0", "p.d").endswith("limit 9223372036854775807 offset 0")


def test_every_model_and_test_parses_as_bigquery_sql():
    sqlglot = pytest.importorskip("sqlglot")
    import yaml
    from pathlib import Path
    for name, sql in bigquery_models().items():
        sqlglot.parse_one(compile_bq(sql, "p.d"), read="bigquery")
    for t in compile_tests(yaml.safe_load((Path(__file__).parent / "tests.yml").read_text())):
        sqlglot.parse_one(compile_test_bq(t["sql"], "p.d"), read="bigquery")


def test_compare_ignores_row_order_and_number_types():
    a = pd.DataFrame({"k": np.array([1, 2], dtype="int32"), "x": [0.1 + 0.2, 1.0],
                      "l": [np.array([1, 2], dtype="int32"), None], "b": [True, False]})
    b = pd.DataFrame({"b": pd.array([False, True], dtype="boolean"), "k": pd.array([2, 1], dtype="Int64"),
                      "x": [1.0, 0.3], "l": [np.array([], dtype="int64"), np.array([1, 2], dtype="int64")]})
    assert compare(a, b)["equal"]
    b.loc[0, "x"] = 1.001
    assert compare(a, b) == {"equal": False, "rows": 2, "columns_differ": ["x"]}
    assert not compare(a, b.iloc[:1])["equal"]

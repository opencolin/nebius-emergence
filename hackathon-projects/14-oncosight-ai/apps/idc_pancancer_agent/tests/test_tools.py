import asyncio

from apps.idc_pancancer_agent.config import make_target
from apps.idc_pancancer_agent.tools import ToolExecutor, _normalize_table_fqn


class FakeClient:
    def __init__(self):
        self.calls = []

    async def _call(self, tool, args):
        self.calls.append((tool, args))
        if tool == "generate_sql":
            return {"generate_sql": {"sql": "SELECT COUNT(*) AS n FROM IDC.IDC.TABLE"}}
        if tool == "execute_query":
            return {"execute_query": {"artifact_fqn": "artifact:1"}}
        if tool == "get_result_page":
            return {"preview": {"columns": ["n"], "rows": [[1]]}}
        if tool == "sample_data":
            return {"sample": {"columns": ["id"], "rows": [["p1"]]}}
        return {}


def _targets():
    return {
        "IDC": make_target(
            alias="IDC",
            connection="biomed",
            database="IDC",
            schema="IDC",
            table_schema="IDC_V17",
        )
    }


def test_generate_sql_injects_dataset_schema(tmp_path):
    client = FakeClient()
    executor = ToolExecutor(client, str(tmp_path), _targets())

    sql = asyncio.run(
        executor.run("generate_sql", {"dataset": "IDC", "question": "How many patients?"})
    )

    assert sql.startswith("SELECT COUNT")
    tool, args = client.calls[0]
    assert tool == "generate_sql"
    assert args["connection"] == "biomed"
    assert args["schema"] == {"schema_name": "IDC", "schema_fqn": "biomed.IDC"}
    assert executor.sql_log[0][0] == "IDC"


def test_sample_data_normalizes_table_name(tmp_path):
    client = FakeClient()
    executor = ToolExecutor(client, str(tmp_path), _targets())

    asyncio.run(executor.run("sample_data", {"dataset": "IDC", "table_fqn": "patients"}))

    assert client.calls[0][1]["table_fqn"] == "IDC.IDC_V17.patients"


def test_normalize_removes_connection_prefix():
    target = _targets()["IDC"]

    assert _normalize_table_fqn("biomed.IDC.IDC_V17.patients", target) == "IDC.IDC_V17.patients"

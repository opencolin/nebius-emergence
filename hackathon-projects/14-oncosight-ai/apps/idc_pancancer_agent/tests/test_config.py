from apps.idc_pancancer_agent import config


def test_default_targets_build_schema_fqn_from_connection():
    targets = config.default_targets("biomed-connection")

    assert targets["IDC"].schema_fqn == "biomed-connection.IDC"
    assert (
        targets["PANCANCER_ATLAS_1"].schema_fqn
        == "biomed-connection.PANCANCER_ATLAS_1"
    )


def test_make_target_allows_schema_fqn_override():
    target = config.make_target(
        alias="IDC",
        connection="ignored",
        database="IDC_DB",
        schema="PUBLIC",
        schema_fqn="custom.connection.IDC",
        table_schema="IDC_V17",
    )

    assert target.schema_arg == {"schema_name": "PUBLIC", "schema_fqn": "custom.connection.IDC"}
    assert target.table_fqn("patients") == "IDC_DB.IDC_V17.patients"

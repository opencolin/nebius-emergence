from apps.idc_pancancer_agent.discovery import (
    choose_connection_for_dataset,
    choose_connection_candidate,
    choose_schema_for_dataset,
    extract_connection_candidates,
    extract_schema_children,
    metadata_is_resolved,
)


def test_extract_connection_candidates_from_nested_payload():
    payload = {
        "list_data_connections": {
            "results": [
                {
                    "slug": "biomed-demo",
                    "display_name": "IDC and PanCancer datasets",
                    "type": "data_connection",
                }
            ]
        }
    }

    candidates = extract_connection_candidates(payload)

    assert candidates[0]["slug"] == "biomed-demo"
    assert choose_connection_candidate(candidates)["slug"] == "biomed-demo"


def test_choose_only_candidate_even_without_biomedical_terms():
    candidates = [{"slug": "single", "name": "Single", "description": "", "raw": "{}"}]

    assert choose_connection_candidate(candidates)["slug"] == "single"


def test_extract_connection_candidates_from_live_shape():
    payload = {
        "ok": True,
        "connections": [
            {
                "slug": "idc-1f7e14d8",
                "name": "IDC_1f7e14d8",
                "type": "snowflake",
                "description": "IDC",
                "status": "ACTIVE",
            },
            {
                "slug": "pancancer-atlas-1-1f7e14d8",
                "name": "PANCANCER_ATLAS_1_1f7e14d8",
                "type": "snowflake",
                "description": "PANCANCER_ATLAS_1",
                "status": "ACTIVE",
            },
        ],
    }

    candidates = extract_connection_candidates(payload)

    assert choose_connection_for_dataset(candidates, "IDC")["slug"] == "idc-1f7e14d8"
    assert (
        choose_connection_for_dataset(candidates, "PANCANCER_ATLAS_1")["slug"]
        == "pancancer-atlas-1-1f7e14d8"
    )


def test_extract_and_choose_schema_children_from_database_schema_payload():
    payload = {
        "metadata": {
            "name": "PANCANCER_ATLAS_1",
            "type": "database",
            "fully_qualified_name": "pancancer-atlas-1-1f7e14d8.PANCANCER_ATLAS_1",
            "children": [
                {
                    "name": "INFORMATION_SCHEMA",
                    "type": "schema",
                    "fully_qualified_name": "pancancer-atlas-1-1f7e14d8.PANCANCER_ATLAS_1.INFORMATION_SCHEMA",
                },
                {
                    "name": "PANCANCER_ATLAS_FILTERED",
                    "type": "schema",
                    "fully_qualified_name": "pancancer-atlas-1-1f7e14d8.PANCANCER_ATLAS_1.PANCANCER_ATLAS_FILTERED",
                },
            ],
        }
    }

    schemas = extract_schema_children(payload)

    assert metadata_is_resolved(payload)
    assert choose_schema_for_dataset(schemas, "PANCANCER_ATLAS_1")["name"] == "PANCANCER_ATLAS_FILTERED"


def test_empty_get_schema_payload_is_not_resolved():
    assert not metadata_is_resolved({"metadata": {"children": []}})

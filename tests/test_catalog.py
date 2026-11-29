import copy
import json
from dataclasses import FrozenInstanceError
from decimal import Decimal
from pathlib import Path
from typing import Any
import pytest
from sla_flow.catalog import CloudCatalog, NetworkProfile, ServiceProfile
from sla_flow.exceptions import SLACatalogError, SLAFlowException


def make_valid_catalog_dict() -> dict[str, Any]:
    return {
        "providers": {
            "aws": {
                "ec2-t3.small": {
                    "category": "compute",
                    "icon": "aws-ec2",
                    "monthly_base_cost": 15.18,
                    "storage_cost_per_gb": 0.08,
                    "cost_per_million_requests": 0.0,
                    "base_latency_p50": 8,
                    "base_latency_p95": 20,
                    "specs": "2 vCPU, 2GB RAM",
                }
            }
        },
        "networks": {
            "vpc-internal": {
                "latency_ms": 1,
                "description": "Same-AZ private VPC link",
            }
        },
    }


def test_default_catalog_loads_required_entries() -> None:
    catalog = CloudCatalog.default()

    expected_aws = [
        "api-gateway-http",
        "ec2-t3.small",
        "ec2-t3.medium",
        "elasticache-redis-cache.t3.micro",
        "rds-postgres-db.t3.micro",
        "rds-postgres-db.t3.small",
        "s3-standard",
        "lambda-standard",
    ]
    expected_azure = [
        "vm-b1s",
        "azure-sql-basic",
        "azure-blob-standard",
    ]
    expected_networks = [
        "vpc-internal",
        "aws-backbone",
        "public-to-vpc",
        "cross-region",
    ]

    assert catalog.has_provider("aws") is True
    assert catalog.has_provider("azure") is True

    for svc in expected_aws:
        profile = catalog.get_service("aws", svc)
        assert isinstance(profile, ServiceProfile)
        assert profile.provider == "aws"
        assert profile.service == svc

    for svc in expected_azure:
        profile = catalog.get_service("azure", svc)
        assert isinstance(profile, ServiceProfile)
        assert profile.provider == "azure"
        assert profile.service == svc

    for net in expected_networks:
        net_profile = catalog.get_network(net)
        assert isinstance(net_profile, NetworkProfile)
        assert net_profile.name == net


def test_default_catalog_exact_decimal_values_and_canonical_sum() -> None:
    catalog = CloudCatalog.default()

    api_gw = catalog.get_service("aws", "api-gateway-http")
    ec2 = catalog.get_service("aws", "ec2-t3.small")
    redis = catalog.get_service("aws", "elasticache-redis-cache.t3.micro")
    rds = catalog.get_service("aws", "rds-postgres-db.t3.micro")
    s3 = catalog.get_service("aws", "s3-standard")

    assert api_gw is not None
    assert ec2 is not None
    assert redis is not None
    assert rds is not None
    assert s3 is not None

    assert ec2.monthly_base_cost == Decimal("15.18")
    assert rds.monthly_base_cost == Decimal("13.14")
    assert rds.storage_cost_per_gb == Decimal("0.115")
    assert s3.storage_cost_per_gb == Decimal("0.023")

    total_monthly = (
        api_gw.monthly_base_cost
        + ec2.monthly_base_cost
        + redis.monthly_base_cost
        + rds.monthly_base_cost + (Decimal("50") * rds.storage_cost_per_gb)
        + s3.monthly_base_cost + (Decimal("200") * s3.storage_cost_per_gb)
    )
    assert total_monthly == Decimal("51.08")


def test_catalog_unknown_lookups_return_none() -> None:
    catalog = CloudCatalog.default()

    assert catalog.has_provider("gcp") is False
    assert catalog.get_service("gcp", "compute-engine") is None
    assert catalog.get_service("aws", "unknown-instance") is None
    assert catalog.get_network("satellite-link") is None


def test_catalog_profiles_are_immutable() -> None:
    catalog = CloudCatalog.default()
    service = catalog.get_service("aws", "ec2-t3.small")
    network = catalog.get_network("vpc-internal")

    assert service is not None
    assert network is not None

    with pytest.raises(FrozenInstanceError):
        service.monthly_base_cost = Decimal("0")  # type: ignore

    with pytest.raises(FrozenInstanceError):
        network.latency_ms = 999  # type: ignore


def test_catalog_to_dict_isolation_and_float_roundtrip_precision() -> None:
    catalog = CloudCatalog.default()
    exported = catalog.to_dict()

    serialized = json.dumps(exported)
    assert "rds-postgres-db.t3.micro" in serialized

    reloaded = CloudCatalog.from_dict(exported)
    reloaded_ec2 = reloaded.get_service("aws", "ec2-t3.small")
    reloaded_rds = reloaded.get_service("aws", "rds-postgres-db.t3.micro")

    assert reloaded_ec2 is not None
    assert reloaded_rds is not None
    assert reloaded_ec2.monthly_base_cost == Decimal("15.18")
    assert reloaded_rds.storage_cost_per_gb == Decimal("0.115")

    exported["providers"]["aws"]["ec2-t3.small"]["monthly_base_cost"] = 9999.0
    original_ec2 = catalog.get_service("aws", "ec2-t3.small")
    assert original_ec2 is not None
    assert original_ec2.monthly_base_cost == Decimal("15.18")


def test_catalog_optional_request_cost_defaults_to_zero() -> None:
    data = make_valid_catalog_dict()
    del data["providers"]["aws"]["ec2-t3.small"]["cost_per_million_requests"]

    catalog = CloudCatalog.from_dict(data)
    ec2 = catalog.get_service("aws", "ec2-t3.small")

    assert ec2 is not None
    assert ec2.cost_per_million_requests == Decimal("0")


def test_catalog_from_file_errors(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.json"
    with pytest.raises(SLACatalogError) as exc_missing:
        CloudCatalog.from_file(missing_path)
    assert isinstance(exc_missing.value, SLAFlowException)

    bad_json_path = tmp_path / "broken.json"
    bad_json_path.write_text("{ invalid json", encoding="utf-8")
    with pytest.raises(SLACatalogError) as exc_json:
        CloudCatalog.from_file(bad_json_path)
    assert "Invalid JSON" in str(exc_json.value)

    binary_path = tmp_path / "binary.json"
    binary_path.write_bytes(b"\xff\xfe\x00\x01")
    with pytest.raises(SLACatalogError) as exc_bin:
        CloudCatalog.from_file(binary_path)
    assert "Cannot read catalog file" in str(exc_bin.value)


@pytest.mark.parametrize(
    "invalid_root",
    [
        [],
        "not a dict",
        {"providers": {}},
        {"networks": {}},
        {"providers": [], "networks": {}},
        {"providers": {}, "networks": []},
    ]
)
def test_catalog_rejects_invalid_root_structure(invalid_root: Any) -> None:
    with pytest.raises(SLACatalogError):
        CloudCatalog.from_dict(invalid_root)


@pytest.mark.parametrize(
    "field, bad_value",
    [
        ("monthly_base_cost", -1.0),
        ("storage_cost_per_gb", -0.01),
        ("cost_per_million_requests", -0.5),
        ("base_latency_p50", -5),
        ("base_latency_p95", -1),
        ("monthly_base_cost", True),
        ("monthly_base_cost", False),
        ("base_latency_p50", True),
        ("monthly_base_cost", float("nan")),
        ("monthly_base_cost", float("inf")),
        ("monthly_base_cost", Decimal("NaN")),
        ("monthly_base_cost", Decimal("Infinity")),
        ("monthly_base_cost", "15.18"),
        ("base_latency_p50", 8.5),
        ("specs", ""),
    ]
)
def test_catalog_rejects_invalid_service_field_values(field: str, bad_value: Any) -> None:
    data = copy.deepcopy(make_valid_catalog_dict())
    data["providers"]["aws"]["ec2-t3.small"][field] = bad_value

    with pytest.raises(SLACatalogError):
        CloudCatalog.from_dict(data)


def test_catalog_rejects_inverted_percentiles() -> None:
    data = make_valid_catalog_dict()
    data["providers"]["aws"]["ec2-t3.small"]["base_latency_p50"] = 30
    data["providers"]["aws"]["ec2-t3.small"]["base_latency_p95"] = 20

    with pytest.raises(SLACatalogError) as exc_info:
        CloudCatalog.from_dict(data)

    assert "cannot be less than" in str(exc_info.value)


@pytest.mark.parametrize(
    "field, bad_value",
    [
        ("latency_ms", -1),
        ("latency_ms", True),
        ("latency_ms", 1.5),
        ("description", "   "),
    ]
)
def test_catalog_rejects_invalid_network_values(field: str, bad_value: Any) -> None:
    data = copy.deepcopy(make_valid_catalog_dict())
    data["networks"]["vpc-internal"][field] = bad_value

    with pytest.raises(SLACatalogError):
        CloudCatalog.from_dict(data)


def test_catalog_rejects_missing_required_fields() -> None:
    service_data = make_valid_catalog_dict()
    del service_data["providers"]["aws"]["ec2-t3.small"]["specs"]
    with pytest.raises(SLACatalogError) as exc_svc:
        CloudCatalog.from_dict(service_data)
    assert "Missing required field 'specs'" in str(exc_svc.value)

    network_data = make_valid_catalog_dict()
    del network_data["networks"]["vpc-internal"]["description"]
    with pytest.raises(SLACatalogError) as exc_net:
        CloudCatalog.from_dict(network_data)
    assert "Missing required field 'description'" in str(exc_net.value)
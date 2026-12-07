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
                    "availability_pct": 99.5,
                    "specs": "2 vCPU, 2GB RAM",
                }
            }
        },
        "networks": {
            "vpc-internal": {
                "latency_ms": 1,
                "egress_cost_per_gb": 0.0,
                "description": "Same-AZ private VPC link",
            }
        },
    }


def test_default_catalog_loads_required_entries() -> None:
    catalog = CloudCatalog.default()

    expected_aws = [
        "api-gateway-http",
        "alb",
        "cloudfront-cdn",
        "ec2-t3.small",
        "ec2-t3.medium",
        "ecs-fargate",
        "elasticache-redis-cache.t3.micro",
        "rds-postgres-db.t3.micro",
        "rds-postgres-db.t3.small",
        "s3-standard",
        "sqs-standard",
        "lambda-standard",
    ]
    expected_azure = [
        "azure-api-management",
        "azure-app-gateway",
        "azure-cdn",
        "vm-b1s",
        "vm-b2s",
        "azure-redis-basic",
        "azure-sql-basic",
        "azure-blob-standard",
        "azure-service-bus",
        "azure-functions",
    ]
    expected_gcp = [
        "cloud-load-balancer",
        "cloud-run",
        "cloud-functions",
        "cloud-sql-postgres",
        "memorystore-redis",
        "pubsub-topic",
        "cloud-storage",
    ]
    expected_networks = [
        "vpc-internal",
        "aws-backbone",
        "public-to-vpc",
        "cross-region",
        "cdn-edge",
        "queue-async-handoff",
    ]

    assert catalog.has_provider("aws") is True
    assert catalog.has_provider("azure") is True
    assert catalog.has_provider("gcp") is True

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

    for svc in expected_gcp:
        profile = catalog.get_service("gcp", svc)
        assert isinstance(profile, ServiceProfile)
        assert profile.provider == "gcp"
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


def test_catalog_v3_availability_and_egress_precision() -> None:
    catalog = CloudCatalog.default()

    s3 = catalog.get_service("aws", "s3-standard")
    alb = catalog.get_service("aws", "alb")
    gcp_lb = catalog.get_service("gcp", "cloud-load-balancer")

    assert s3 is not None
    assert alb is not None
    assert gcp_lb is not None

    assert s3.availability_pct == Decimal("99.99")
    assert alb.availability_pct == Decimal("99.99")
    assert gcp_lb.availability_pct == Decimal("99.99")

    cdn_edge = catalog.get_network("cdn-edge")
    public_vpc = catalog.get_network("public-to-vpc")
    assert cdn_edge is not None
    assert public_vpc is not None
    assert cdn_edge.egress_cost_per_gb == Decimal("0.085")
    assert public_vpc.egress_cost_per_gb == Decimal("0.09")


def test_catalog_unknown_lookups_return_none() -> None:
    catalog = CloudCatalog.default()

    assert catalog.has_provider("oracle") is False
    assert catalog.get_service("oracle", "compute") is None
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
    assert "cloud-load-balancer" in serialized

    reloaded = CloudCatalog.from_dict(exported)
    reloaded_ec2 = reloaded.get_service("aws", "ec2-t3.small")
    reloaded_rds = reloaded.get_service("aws", "rds-postgres-db.t3.micro")
    reloaded_cdn = reloaded.get_network("cdn-edge")

    assert reloaded_ec2 is not None
    assert reloaded_rds is not None
    assert reloaded_cdn is not None
    assert reloaded_ec2.monthly_base_cost == Decimal("15.18")
    assert reloaded_rds.storage_cost_per_gb == Decimal("0.115")
    assert reloaded_cdn.egress_cost_per_gb == Decimal("0.085")

    exported["providers"]["aws"]["ec2-t3.small"]["monthly_base_cost"] = 9999.0
    original_ec2 = catalog.get_service("aws", "ec2-t3.small")
    assert original_ec2 is not None
    assert original_ec2.monthly_base_cost == Decimal("15.18")


def test_catalog_optional_fields_default_cleanly_when_omitted() -> None:
    data = make_valid_catalog_dict()
    del data["providers"]["aws"]["ec2-t3.small"]["cost_per_million_requests"]
    del data["providers"]["aws"]["ec2-t3.small"]["availability_pct"]
    del data["networks"]["vpc-internal"]["egress_cost_per_gb"]

    catalog = CloudCatalog.from_dict(data)
    ec2 = catalog.get_service("aws", "ec2-t3.small")
    net = catalog.get_network("vpc-internal")

    assert ec2 is not None
    assert net is not None
    assert ec2.cost_per_million_requests == Decimal("0")
    assert ec2.availability_pct == Decimal("99.9")
    assert net.egress_cost_per_gb == Decimal("0")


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


@pytest.mark.parametrize(
    "bad_availability",
    [
        0,
        -1,
        100.01,
        True,
        False,
        float("nan"),
        Decimal("Infinity"),
        "99.9",
        None,
    ]
)
def test_catalog_rejects_invalid_availability(bad_availability: Any) -> None:
    data = copy.deepcopy(make_valid_catalog_dict())
    data["providers"]["aws"]["ec2-t3.small"]["availability_pct"] = bad_availability

    with pytest.raises(SLACatalogError):
        CloudCatalog.from_dict(data)


@pytest.mark.parametrize(
    "bad_egress",
    [
        -0.01,
        True,
        False,
        float("inf"),
        Decimal("NaN"),
        "0.05",
        None,
    ]
)
def test_catalog_rejects_invalid_egress(bad_egress: Any) -> None:
    data = copy.deepcopy(make_valid_catalog_dict())
    data["networks"]["vpc-internal"]["egress_cost_per_gb"] = bad_egress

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
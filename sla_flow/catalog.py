import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any
from sla_flow.exceptions import SLACatalogError


@dataclass(frozen=True)
class ServiceProfile:
    provider: str
    service: str
    category: str
    icon: str
    monthly_base_cost: Decimal
    storage_cost_per_gb: Decimal
    cost_per_million_requests: Decimal
    base_latency_p50: int
    base_latency_p95: int
    specs: str
    availability_pct: Decimal = Decimal("99.9")


@dataclass(frozen=True)
class NetworkProfile:
    name: str
    latency_ms: int
    description: str
    egress_cost_per_gb: Decimal = Decimal("0")


class CloudCatalog:
    DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent / "data" / "catalog.json"

    def __init__(
        self,
        providers: dict[str, dict[str, ServiceProfile]],
        networks: dict[str, NetworkProfile]
    ) -> None:
        self._providers = providers
        self._networks = networks

    @classmethod
    def default(cls) -> "CloudCatalog":
        """
        Load the bundled default cloud pricing and latency catalog.

        Returns:
            CloudCatalog: Validated default catalog instance.

        Raises:
            SLACatalogError: If the bundled catalog file is missing or invalid.
        """
        return cls.from_file(cls.DEFAULT_CATALOG_PATH)

    @classmethod
    def from_file(cls, file_path: Path) -> "CloudCatalog":
        """
        Read and validate a UTF-8 JSON cloud catalog file.

        Args:
            file_path (Path): Path to the catalog JSON file.

        Returns:
            CloudCatalog: Validated catalog instance populated from the file.

        Raises:
            SLACatalogError: If the file cannot be read, decoded, parsed, or fails validation.
        """
        try:
            raw_text = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as err:
            raise SLACatalogError(f"Cannot read catalog file '{file_path}': {err}") from err

        try:
            data = json.loads(raw_text, parse_float=Decimal)
        except json.JSONDecodeError as err:
            raise SLACatalogError(f"Invalid JSON in catalog file '{file_path}': {err}") from err

        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: Any) -> "CloudCatalog":
        """
        Validate a raw dictionary and construct an immutable-backed CloudCatalog.

        Args:
            data (Any): Parsed JSON dictionary containing 'providers' and 'networks'.

        Returns:
            CloudCatalog: Validated catalog instance.

        Raises:
            SLACatalogError: If schema structure, types, or numeric invariants are violated.
        """
        if not isinstance(data, dict):
            raise SLACatalogError("Catalog root must be a JSON object.")

        if "providers" not in data or not isinstance(data["providers"], dict):
            raise SLACatalogError("Catalog must contain a 'providers' object.")

        if "networks" not in data or not isinstance(data["networks"], dict):
            raise SLACatalogError("Catalog must contain a 'networks' object.")

        providers: dict[str, dict[str, ServiceProfile]] = {}
        for provider_name, raw_services in data["providers"].items():
            cls._require_non_empty_str(provider_name, "provider name")
            if not isinstance(raw_services, dict):
                raise SLACatalogError(f"Provider '{provider_name}' must map to an object of services.")

            service_map: dict[str, ServiceProfile] = {}
            for service_name, raw_service in raw_services.items():
                cls._require_non_empty_str(service_name, f"service name under '{provider_name}'")
                service_map[service_name] = cls._parse_service(provider_name, service_name, raw_service)

            providers[provider_name] = service_map

        networks: dict[str, NetworkProfile] = {}
        for network_name, raw_network in data["networks"].items():
            cls._require_non_empty_str(network_name, "network profile name")
            networks[network_name] = cls._parse_network(network_name, raw_network)

        return cls(providers=providers, networks=networks)

    def has_provider(self, provider: str) -> bool:
        """
        Check whether a cloud provider exists in the catalog.

        Args:
            provider (str): Cloud provider identifier (e.g., 'aws', 'azure', 'gcp').

        Returns:
            bool: True if the provider is registered, False otherwise.
        """
        return provider in self._providers

    def get_service(self, provider: str, service: str) -> ServiceProfile | None:
        """
        Retrieve a service profile by provider and service name in O(1) time.

        Args:
            provider (str): Cloud provider identifier.
            service (str): Service or instance tier identifier.

        Returns:
            ServiceProfile | None: Matching ServiceProfile, or None if not found.
        """
        provider_services = self._providers.get(provider)
        if provider_services is None:
            return None
        return provider_services.get(service)

    def get_network(self, profile_name: str) -> NetworkProfile | None:
        """
        Retrieve a network latency profile by name in O(1) time.

        Args:
            profile_name (str): Network profile identifier (e.g., 'vpc-internal').

        Returns:
            NetworkProfile | None: Matching NetworkProfile, or None if not found.
        """
        return self._networks.get(profile_name)

    def to_dict(self) -> dict[str, Any]:
        """
        Export the catalog as a fresh JSON-serializable dictionary.

        Returns:
            dict[str, Any]: Deep copy of providers and networks with float monetary values.
        """
        serialized_providers: dict[str, dict[str, dict[str, Any]]] = {}
        for provider_name, services in self._providers.items():
            serialized_providers[provider_name] = {
                service_name: {
                    "category": profile.category,
                    "icon": profile.icon,
                    "monthly_base_cost": float(profile.monthly_base_cost),
                    "storage_cost_per_gb": float(profile.storage_cost_per_gb),
                    "cost_per_million_requests": float(profile.cost_per_million_requests),
                    "base_latency_p50": profile.base_latency_p50,
                    "base_latency_p95": profile.base_latency_p95,
                    "availability_pct": float(profile.availability_pct),
                    "specs": profile.specs,
                }
                for service_name, profile in services.items()
            }

        serialized_networks: dict[str, dict[str, Any]] = {
            name: {
                "latency_ms": profile.latency_ms,
                "egress_cost_per_gb": float(profile.egress_cost_per_gb),
                "description": profile.description,
            }
            for name, profile in self._networks.items()
        }

        return {
            "providers": serialized_providers,
            "networks": serialized_networks,
        }

    @classmethod
    def _parse_service(cls, provider: str, service: str, raw: Any) -> ServiceProfile:
        """
        Validate and build a ServiceProfile from a raw dictionary entry.

        Args:
            provider (str): Provider identifier.
            service (str): Service identifier.
            raw (Any): Raw service metadata object.

        Returns:
            ServiceProfile: Validated immutable service profile.

        Raises:
            SLACatalogError: If required fields are missing or violate type/value invariants.
        """
        context = f"service '{provider}.{service}'"
        if not isinstance(raw, dict):
            raise SLACatalogError(f"Entry for {context} must be a JSON object.")

        required_fields = (
            "category",
            "icon",
            "monthly_base_cost",
            "storage_cost_per_gb",
            "base_latency_p50",
            "base_latency_p95",
            "specs",
        )
        for field in required_fields:
            if field not in raw:
                raise SLACatalogError(f"Missing required field '{field}' in {context}.")

        category = cls._require_non_empty_str(raw["category"], f"{context}.category")
        icon = cls._require_non_empty_str(raw["icon"], f"{context}.icon")
        specs = cls._require_non_empty_str(raw["specs"], f"{context}.specs")

        monthly_base_cost = cls._parse_non_negative_decimal(
            raw["monthly_base_cost"], f"{context}.monthly_base_cost"
        )
        storage_cost_per_gb = cls._parse_non_negative_decimal(
            raw["storage_cost_per_gb"], f"{context}.storage_cost_per_gb"
        )

        if "cost_per_million_requests" in raw:
            cost_per_million_requests = cls._parse_non_negative_decimal(
                raw["cost_per_million_requests"], f"{context}.cost_per_million_requests"
            )
        else:
            cost_per_million_requests = Decimal("0")

        base_latency_p50 = cls._parse_non_negative_int(
            raw["base_latency_p50"], f"{context}.base_latency_p50"
        )
        base_latency_p95 = cls._parse_non_negative_int(
            raw["base_latency_p95"], f"{context}.base_latency_p95"
        )

        if base_latency_p95 < base_latency_p50:
            raise SLACatalogError(
                f"Invalid latency bounds in {context}: "
                f"base_latency_p95 ({base_latency_p95}) cannot be less than "
                f"base_latency_p50 ({base_latency_p50})."
            )

        if "availability_pct" in raw:
            availability_pct = cls._parse_availability_pct(
                raw["availability_pct"], f"{context}.availability_pct"
            )
        else:
            availability_pct = Decimal("99.9")

        return ServiceProfile(
            provider=provider,
            service=service,
            category=category,
            icon=icon,
            monthly_base_cost=monthly_base_cost,
            storage_cost_per_gb=storage_cost_per_gb,
            cost_per_million_requests=cost_per_million_requests,
            base_latency_p50=base_latency_p50,
            base_latency_p95=base_latency_p95,
            specs=specs,
            availability_pct=availability_pct,
        )

    @classmethod
    def _parse_network(cls, name: str, raw: Any) -> NetworkProfile:
        """
        Validate and build a NetworkProfile from a raw dictionary entry.

        Args:
            name (str): Network profile identifier.
            raw (Any): Raw network metadata object.

        Returns:
            NetworkProfile: Validated immutable network profile.

        Raises:
            SLACatalogError: If required fields are missing or violate type/value invariants.
        """
        context = f"network '{name}'"
        if not isinstance(raw, dict):
            raise SLACatalogError(f"Entry for {context} must be a JSON object.")

        for field in ("latency_ms", "description"):
            if field not in raw:
                raise SLACatalogError(f"Missing required field '{field}' in {context}.")

        latency_ms = cls._parse_non_negative_int(raw["latency_ms"], f"{context}.latency_ms")
        description = cls._require_non_empty_str(raw["description"], f"{context}.description")

        if "egress_cost_per_gb" in raw:
            egress_cost_per_gb = cls._parse_non_negative_decimal(
                raw["egress_cost_per_gb"], f"{context}.egress_cost_per_gb"
            )
        else:
            egress_cost_per_gb = Decimal("0")

        return NetworkProfile(
            name=name,
            latency_ms=latency_ms,
            description=description,
            egress_cost_per_gb=egress_cost_per_gb,
        )

    @staticmethod
    def _require_non_empty_str(value: Any, field_name: str) -> str:
        """
        Validate that a value is a non-empty string.

        Args:
            value (Any): Value to validate.
            field_name (str): Field label used in error diagnostics.

        Returns:
            str: Validated string value.

        Raises:
            SLACatalogError: If value is not a non-empty string.
        """
        if not isinstance(value, str) or not value.strip():
            raise SLACatalogError(f"Field '{field_name}' must be a non-empty string.")
        return value

    @staticmethod
    def _parse_non_negative_int(value: Any, field_name: str) -> int:
        """
        Validate that a value is a non-negative integer and not a boolean.

        Args:
            value (Any): Value to validate.
            field_name (str): Field label used in error diagnostics.

        Returns:
            int: Validated non-negative integer.

        Raises:
            SLACatalogError: If value is a boolean, not an int, or negative.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise SLACatalogError(f"Field '{field_name}' must be an integer.")
        if value < 0:
            raise SLACatalogError(f"Field '{field_name}' cannot be negative ({value}).")
        return value

    @staticmethod
    def _parse_non_negative_decimal(value: Any, field_name: str) -> Decimal:
        """
        Validate and convert a numeric value to an exact finite non-negative Decimal.

        Args:
            value (Any): Numeric value (int, float, or Decimal) to convert.
            field_name (str): Field label used in error diagnostics.

        Returns:
            Decimal: Exact finite non-negative Decimal representation.

        Raises:
            SLACatalogError: If value is a boolean, non-numeric, non-finite, or negative.
        """
        if isinstance(value, bool):
            raise SLACatalogError(f"Field '{field_name}' must be numeric, not boolean.")

        if isinstance(value, float):
            decimal_val = Decimal(str(value))
        elif isinstance(value, (int, Decimal)):
            decimal_val = Decimal(value)
        else:
            raise SLACatalogError(f"Field '{field_name}' must be numeric.")

        if not decimal_val.is_finite():
            raise SLACatalogError(f"Field '{field_name}' must be a finite number.")

        if decimal_val < Decimal("0"):
            raise SLACatalogError(f"Field '{field_name}' cannot be negative ({decimal_val}).")

        return decimal_val

    @staticmethod
    def _parse_availability_pct(value: Any, field_name: str) -> Decimal:
        """
        Validate and convert an availability SLA value to an exact Decimal in (0, 100].

        Args:
            value (Any): Numeric value representing percentage.
            field_name (str): Field label used in error diagnostics.

        Returns:
            Decimal: Validated availability percentage.

        Raises:
            SLACatalogError: If value is boolean, non-numeric, non-finite, or not in (0, 100].
        """
        if isinstance(value, bool):
            raise SLACatalogError(f"Field '{field_name}' must be numeric, not boolean.")

        if isinstance(value, float):
            decimal_val = Decimal(str(value))
        elif isinstance(value, (int, Decimal)):
            decimal_val = Decimal(value)
        else:
            raise SLACatalogError(f"Field '{field_name}' must be numeric.")

        if not decimal_val.is_finite():
            raise SLACatalogError(f"Field '{field_name}' must be a finite number.")

        if decimal_val <= Decimal("0") or decimal_val > Decimal("100"):
            raise SLACatalogError(
                f"Field '{field_name}' must be greater than 0 and at most 100 ({decimal_val})."
            )

        return decimal_val
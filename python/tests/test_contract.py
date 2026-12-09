"""Fails when the spec moves ahead of the hand-written layer."""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path
from typing import Any, get_args, get_type_hints
from urllib.parse import unquote

import pytest

from votetracker import AsyncVoteTracker, VoteTracker, _client, _operations, types
from votetracker._operations import Operation

SPEC: dict[str, Any] = json.loads((Path(__file__).parents[2] / "spec" / "openapi.json").read_text())
SPEC_OPERATIONS: dict[str, tuple[str, str, dict[str, Any]]] = {
    re.sub(r"(?<!^)(?=[A-Z])", "_", operation["operationId"]).lower(): (
        method.upper(),
        path,
        operation,
    )
    for path, methods in SPEC["paths"].items()
    for method, operation in methods.items()
}
BUILDERS = {
    name: builder
    for name, builder in inspect.getmembers(_operations, inspect.isfunction)
    if builder.__module__ == _operations.__name__ and not name.startswith("_")
}
PLACEHOLDERS: dict[type | str, Any] = {
    "bool": True,
    "CreateGiveawayRequest": {},
    "UpdateGiveawayRequest": {},
}


def build(name: str) -> Operation[Any]:
    """Calls a builder with each path parameter set to its own ``{placeholder}``."""
    builder: Any = BUILDERS[name]
    parameters = inspect.signature(builder).parameters
    operation: Operation[Any] = builder(
        **{
            parameter: PLACEHOLDERS.get(spec.annotation, f"{{{parameter}}}")
            for parameter, spec in parameters.items()
        }
    )
    return operation


def test_every_operation_has_exactly_one_builder() -> None:
    assert BUILDERS.keys() == SPEC_OPERATIONS.keys()


@pytest.mark.parametrize("name", SPEC_OPERATIONS)
def test_builder_matches_the_spec(name: str) -> None:
    method, path, operation = SPEC_OPERATIONS[name]
    built = build(name)

    assert (built.method, unquote(built.path)) == (method, path)
    assert set(built.query or {}) == {
        parameter["name"]
        for parameter in operation.get("parameters", [])
        if parameter["in"] == "query"
    }
    assert set(built.headers or {}) == {
        parameter["name"]
        for parameter in operation.get("parameters", [])
        if parameter["in"] == "header"
    }
    assert (built.json is not None) == ("requestBody" in operation)
    if method == "GET":
        assert built.idempotent


def test_every_builder_is_used_by_both_clients() -> None:
    source = inspect.getsource(_client)

    for name in BUILDERS:
        assert source.count(f"ops.{name}(") == 2, name


def schema_enum(schema: str, *path: str) -> set[str]:
    node = SPEC["components"]["schemas"][schema]
    for key in path:
        node = node["properties"][key]
    return set(node["enum"])


@pytest.mark.parametrize(
    ("alias", "model", "field", "expected"),
    [
        (
            types.GiveawayStatus,
            types.Giveaway,
            "status",
            schema_enum("IntegrationEventView", "status"),
        ),
        (
            types.PurchaseStatus,
            types.Purchase,
            "status",
            schema_enum("IntegrationPurchaseView", "status"),
        ),
        (
            types.ShopItemKind,
            types.PurchaseItem,
            "kind",
            schema_enum("IntegrationPurchaseItemView", "kind"),
        ),
        (
            types.ErrorCode,
            types.ProblemResponse,
            "error_code",
            schema_enum("ProblemResponse", "error_code"),
        ),
    ],
)
def test_literal_aliases_equal_the_spec(
    alias: Any, model: type, field: str, expected: set[str]
) -> None:
    assert set(get_args(alias)) == expected
    assert get_type_hints(model)[field] == alias


def public_surface(client: type) -> dict[str, list[str]]:
    instance = client(api_key="k", integration_id="i")
    surface: dict[str, list[str]] = {}
    for owner in (instance, instance.giveaways, instance.votes, instance.purchases):
        for name, member in inspect.getmembers(owner, inspect.ismethod):
            if not name.startswith("_") and name not in {"close", "aclose"}:
                surface[f"{type(owner).__name__.removeprefix('Async')}.{name}"] = [
                    str(parameter) for parameter in inspect.signature(member).parameters.values()
                ]
    return surface


def test_sync_and_async_clients_expose_the_same_surface() -> None:
    assert public_surface(VoteTracker) == public_surface(AsyncVoteTracker)
    assert len(public_surface(VoteTracker)) == 21

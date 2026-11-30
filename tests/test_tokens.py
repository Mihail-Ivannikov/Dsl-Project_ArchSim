import pytest
from dataclasses import FrozenInstanceError
from sla_flow.tokens import TokenType, Token


def test_token_instantiation() -> None:
    token = Token(
        type_=TokenType.COMPONENT,
        lexeme="component",
        line=1,
        column=5
    )

    assert token.type_ == TokenType.COMPONENT
    assert token.lexeme == "component"
    assert token.line == 1
    assert token.column == 5


def test_token_immutability() -> None:
    token = Token(
        type_=TokenType.IDENTIFIER,
        lexeme="APIGateway",
        line=2,
        column=10
    )

    with pytest.raises(FrozenInstanceError):
        token.lexeme = "Database"  # type: ignore


def test_token_type_coverage() -> None:
    expected_types = {
        "COMPONENT", "NODE", "CONNECTION", "FLOW", "CONTRACT", "STEP",
        "SLA", "BUDGET", "MAX", "MONTH",
        "LBRACE", "RBRACE", "ARROW", "COLON", "DOLLAR", "SLASH",
        "IDENTIFIER", "NUMBER", "STRING", "EOF"
    }

    actual_types = {t.name for t in TokenType}

    assert expected_types.issubset(actual_types)
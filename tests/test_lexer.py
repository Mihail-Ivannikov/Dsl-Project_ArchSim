import pytest
from sla_flow.lexer import Lexer
from sla_flow.tokens import TokenType
from sla_flow.exceptions import SLAErrorCollection


def test_lexer_empty_string() -> None:
    lexer = Lexer()
    tokens = lexer.tokenize("")

    assert len(tokens) == 1
    assert tokens[0].type_ == TokenType.EOF


def test_lexer_basic_tokens() -> None:
    lexer = Lexer()
    tokens = lexer.tokenize("component APIGateway { latency: 15ms }")

    assert len(tokens) == 9
    assert tokens[0].type_ == TokenType.COMPONENT
    assert tokens[0].column == 1

    assert tokens[1].type_ == TokenType.IDENTIFIER
    assert tokens[1].lexeme == "APIGateway"

    assert tokens[2].type_ == TokenType.LBRACE
    assert tokens[3].type_ == TokenType.IDENTIFIER
    assert tokens[3].lexeme == "latency"

    assert tokens[4].type_ == TokenType.COLON

    assert tokens[5].type_ == TokenType.NUMBER
    assert tokens[5].lexeme == "15"
    assert tokens[5].column == 33

    assert tokens[6].type_ == TokenType.IDENTIFIER
    assert tokens[6].lexeme == "ms"
    assert tokens[6].column == 35

    assert tokens[7].type_ == TokenType.RBRACE
    assert tokens[7].lexeme == "}"

    assert tokens[8].type_ == TokenType.EOF


def test_lexer_crlf_and_comments() -> None:
    source = "// start of file\r\ncomponent\n// next line comment"
    lexer = Lexer()
    tokens = lexer.tokenize(source)

    assert len(tokens) == 2
    assert tokens[0].type_ == TokenType.COMPONENT
    assert tokens[0].line == 2
    assert tokens[0].column == 1
    assert tokens[1].type_ == TokenType.EOF
    assert tokens[1].line == 3


def test_lexer_arrow() -> None:
    lexer = Lexer()
    tokens = lexer.tokenize("A -> B")

    assert tokens[1].type_ == TokenType.ARROW
    assert tokens[1].column == 3


def test_lexer_keyword_case_sensitivity() -> None:
    lexer = Lexer()
    tokens = lexer.tokenize("contract SLA max MAX sla Budget budget month")

    assert tokens[0].type_ == TokenType.CONTRACT
    assert tokens[1].type_ == TokenType.SLA
    assert tokens[2].type_ == TokenType.MAX
    assert tokens[3].type_ == TokenType.IDENTIFIER
    assert tokens[3].lexeme == "MAX"
    assert tokens[4].type_ == TokenType.IDENTIFIER
    assert tokens[4].lexeme == "sla"
    assert tokens[5].type_ == TokenType.BUDGET
    assert tokens[6].type_ == TokenType.IDENTIFIER
    assert tokens[6].lexeme == "budget"
    assert tokens[7].type_ == TokenType.MONTH


def test_lexer_identifier_with_underscore() -> None:
    lexer = Lexer()
    tokens = lexer.tokenize("order_service_1")

    assert tokens[0].type_ == TokenType.IDENTIFIER
    assert tokens[0].lexeme == "order_service_1"


def test_lexer_error_accumulation() -> None:
    lexer = Lexer()

    with pytest.raises(SLAErrorCollection) as exc_info:
        lexer.tokenize("component A # B @")

    errors = exc_info.value.errors
    assert len(errors) == 2
    assert errors[0].column == 13
    assert errors[0].message == "Unexpected character '#'"
    assert errors[1].column == 17
    assert errors[1].message == "Unexpected character '@'"


def test_lexer_reentrancy() -> None:
    lexer = Lexer()
    lexer.tokenize("A -> B")

    tokens_second = lexer.tokenize("C -> D")
    assert len(tokens_second) == 4
    assert tokens_second[0].lexeme == "C"


def test_lexer_v2_strings_decimals_and_budget_symbols() -> None:
    source = 'node DB { provider: "aws" storage: 50GB cost: 25.50$/month } // trailing comment'
    lexer = Lexer()
    tokens = lexer.tokenize(source)

    expected = [
        (TokenType.NODE, "node"),
        (TokenType.IDENTIFIER, "DB"),
        (TokenType.LBRACE, "{"),
        (TokenType.IDENTIFIER, "provider"),
        (TokenType.COLON, ":"),
        (TokenType.STRING, "aws"),
        (TokenType.IDENTIFIER, "storage"),
        (TokenType.COLON, ":"),
        (TokenType.NUMBER, "50"),
        (TokenType.IDENTIFIER, "GB"),
        (TokenType.IDENTIFIER, "cost"),
        (TokenType.COLON, ":"),
        (TokenType.NUMBER, "25.50"),
        (TokenType.DOLLAR, "$"),
        (TokenType.SLASH, "/"),
        (TokenType.MONTH, "month"),
        (TokenType.RBRACE, "}"),
        (TokenType.EOF, ""),
    ]

    assert [(t.type_, t.lexeme) for t in tokens] == expected
    assert tokens[5].column == 21


def test_lexer_empty_string_literal() -> None:
    tokens = Lexer().tokenize('""')
    assert tokens[0].type_ == TokenType.STRING
    assert tokens[0].lexeme == ""
    assert tokens[0].column == 1


def test_lexer_unterminated_string_errors_preserve_line_tracking() -> None:
    source = 'node A {\n  provider: "aws\n  service: "ec2"\n}'
    with pytest.raises(SLAErrorCollection) as exc_info:
        Lexer().tokenize(source)

    errors = exc_info.value.errors
    assert len(errors) == 1
    assert errors[0].line == 2
    assert errors[0].column == 13
    assert "Unterminated string literal" in errors[0].message

    with pytest.raises(SLAErrorCollection) as exc_eof:
        Lexer().tokenize('provider: "unclosed')
    assert exc_eof.value.errors[0].line == 1
    assert exc_eof.value.errors[0].column == 11


@pytest.mark.parametrize("bad_number", ["12.3.4", "15.", "0..1"])
def test_lexer_rejects_malformed_decimal_numbers(bad_number: str) -> None:
    with pytest.raises(SLAErrorCollection) as exc_info:
        Lexer().tokenize(f"cost: {bad_number}$/month")

    errors = exc_info.value.errors
    assert len(errors) == 1
    assert f"Invalid numeric literal '{bad_number}'" in errors[0].message

def test_lexer_v3_keywords_percent_and_units() -> None:
    source = (
        "flow F { contract Availability min 99.95% traffic: 10M/month "
        "parallel { branch { async step A -> B { payload: 64KB } "
        "cached step A -> C -> D { cache_hit: 0.85 } } } }"
    )
    tokens = Lexer().tokenize(source)
    types = [t.type_ for t in tokens]

    assert TokenType.AVAILABILITY in types
    assert TokenType.MIN in types
    assert TokenType.PERCENT in types
    assert TokenType.PARALLEL in types
    assert TokenType.BRANCH in types
    assert TokenType.ASYNC in types
    assert TokenType.CACHED in types
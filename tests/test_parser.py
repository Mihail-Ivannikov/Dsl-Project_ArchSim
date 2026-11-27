import pytest
from sla_flow.lexer import Lexer
from sla_flow.parser import Parser
from sla_flow.exceptions import SLASyntaxError


def get_ast(source_text: str):
    """Helper method to tokenize and parse a source string."""
    lexer = Lexer()
    tokens = lexer.tokenize(source_text)
    parser = Parser()
    return parser.parse(tokens)


def test_parser_valid_architecture() -> None:
    source = """
    component Web { latency: 20ms }
    connection Web -> DB { latency: 5ms }
    flow Checkout {
        contract SLA max 100ms
        step Web -> DB
    }
    """
    ast = get_ast(source)
    
    assert len(ast.components) == 1
    assert ast.components[0].name == "Web"
    assert ast.components[0].latency == 20
    assert ast.components[0].line == 2
    assert ast.components[0].column == 5
    
    assert len(ast.connections) == 1
    assert ast.connections[0].source == "Web"
    assert ast.connections[0].target == "DB"
    assert ast.connections[0].latency == 5
    
    assert len(ast.flows) == 1
    assert ast.flows[0].name == "Checkout"
    assert ast.flows[0].contract.max_latency == 100
    assert len(ast.flows[0].steps) == 1
    assert ast.flows[0].steps[0].source == "Web"
    assert ast.flows[0].steps[0].target == "DB"


def test_parser_empty_input() -> None:
    ast = get_ast("")
    assert ast.line == 1
    assert ast.column == 1
    assert len(ast.components) == 0


def test_parser_rejects_bad_attribute_lexeme() -> None:
    source = "component Web { banana: 20ms }"
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Expected 'latency'" in exc_info.value.message


def test_parser_rejects_bad_unit_lexeme() -> None:
    source = "component Web { latency: 20seconds }"
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Expected time unit 'ms'" in exc_info.value.message

def test_parser_rejects_missing_step() -> None:
    source = """
    flow Checkout {
        contract SLA max 100ms
    }
    """
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Flow must contain at least one step" in exc_info.value.message


def test_parser_rejects_missing_brace() -> None:
    source = "component Web { latency: 20ms"
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Expected '}'" in exc_info.value.message


def test_parser_rejects_unexpected_root_token() -> None:
    source = "step Web -> DB"
    with pytest.raises(SLASyntaxError) as exc_info:
        get_ast(source)
    assert "Unexpected token" in exc_info.value.message
    assert "Expected 'component', 'connection', or 'flow'" in exc_info.value.message

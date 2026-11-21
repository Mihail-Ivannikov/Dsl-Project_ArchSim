import pytest
from sla_flow.exceptions import (
    SLAFlowException,
    SLAFlowError,
    SLALexicalError,
    SLASyntaxError,
    SLASemanticError,
    SLAErrorCollection
)


def test_slaflow_error_formatting() -> None:
    error = SLAFlowError("Unexpected symbol", 10, 5)
    expected = "Line 10, column 5: Unexpected symbol"
    
    assert str(error) == expected
    assert error.args[0] == expected


def test_error_hierarchy() -> None:
    lex_err = SLALexicalError("Lex error", 1, 1)
    syn_err = SLASyntaxError("Syn error", 2, 2)
    sem_err = SLASemanticError("Sem error", 3, 3)
    collection = SLAErrorCollection([lex_err])

    assert isinstance(lex_err, SLAFlowError)
    assert isinstance(syn_err, SLAFlowError)
    assert isinstance(sem_err, SLAFlowError)
    
    assert isinstance(lex_err, SLAFlowException)
    assert isinstance(collection, SLAFlowException)
    
    assert isinstance(lex_err, Exception)


def test_error_collection_formatting() -> None:
    err1 = SLALexicalError("First error", 1, 5)
    err2 = SLASyntaxError("Second error", 2, 10)
    
    collection = SLAErrorCollection([err1, err2])
    
    expected = "Line 1, column 5: First error\nLine 2, column 10: Second error"
    assert str(collection) == expected
    assert collection.args[0] == expected


def test_error_collection_can_be_raised() -> None:
    err = SLALexicalError("Bad token", 5, 2)
    collection = SLAErrorCollection([err])
    
    with pytest.raises(SLAErrorCollection) as exc_info:
        raise collection
        
    assert len(exc_info.value.errors) == 1
    assert isinstance(exc_info.value.errors[0], SLALexicalError)

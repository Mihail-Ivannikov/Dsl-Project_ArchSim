from enum import Enum, auto
from dataclasses import dataclass


class TokenType(Enum):
    COMPONENT = auto()
    NODE = auto()
    CONNECTION = auto()
    FLOW = auto()
    CONTRACT = auto()
    STEP = auto()
    SLA = auto()
    BUDGET = auto()
    MAX = auto()
    MONTH = auto()

    LBRACE = auto()
    RBRACE = auto()
    ARROW = auto()
    COLON = auto()
    DOLLAR = auto()
    SLASH = auto()

    IDENTIFIER = auto()
    NUMBER = auto()
    STRING = auto()

    EOF = auto()


@dataclass(frozen=True)
class Token:
    type_: TokenType
    lexeme: str
    line: int
    column: int
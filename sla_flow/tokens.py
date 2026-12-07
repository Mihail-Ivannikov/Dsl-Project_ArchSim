from enum import Enum, auto
from dataclasses import dataclass


class TokenType(Enum):
    COMPONENT = auto()
    NODE = auto()
    CONNECTION = auto()
    FLOW = auto()
    CONTRACT = auto()
    STEP = auto()
    PARALLEL = auto()
    BRANCH = auto()
    ASYNC = auto()
    CACHED = auto()
    SLA = auto()
    BUDGET = auto()
    AVAILABILITY = auto()
    MAX = auto()
    MIN = auto()
    MONTH = auto()

    LBRACE = auto()
    RBRACE = auto()
    ARROW = auto()
    COLON = auto()
    DOLLAR = auto()
    SLASH = auto()
    PERCENT = auto()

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
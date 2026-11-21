from enum import Enum, auto
from dataclasses import dataclass


class TokenType(Enum):
    COMPONENT = auto()
    CONNECTION = auto()
    FLOW = auto()
    CONTRACT = auto()
    STEP = auto()
    SLA = auto()
    MAX = auto()

    LBRACE = auto()
    RBRACE = auto()
    ARROW = auto()
    COLON = auto()

    IDENTIFIER = auto()
    NUMBER = auto()

    EOF = auto()


@dataclass(frozen=True)
class Token:
    type_: TokenType
    lexeme: str
    line: int
    column: int

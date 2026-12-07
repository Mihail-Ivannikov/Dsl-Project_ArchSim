from sla_flow.tokens import Token, TokenType
from sla_flow.exceptions import SLALexicalError, SLAErrorCollection


class Lexer:
    KEYWORDS = {
        "component": TokenType.COMPONENT,
        "node": TokenType.NODE,
        "connection": TokenType.CONNECTION,
        "flow": TokenType.FLOW,
        "contract": TokenType.CONTRACT,
        "step": TokenType.STEP,
        "parallel": TokenType.PARALLEL,
        "branch": TokenType.BRANCH,
        "async": TokenType.ASYNC,
        "cached": TokenType.CACHED,
        "SLA": TokenType.SLA,
        "Budget": TokenType.BUDGET,
        "Availability": TokenType.AVAILABILITY,
        "max": TokenType.MAX,
        "min": TokenType.MIN,
        "month": TokenType.MONTH,
    }

    SINGLE_CHAR_TOKENS = {
        "{": TokenType.LBRACE,
        "}": TokenType.RBRACE,
        ":": TokenType.COLON,
        "$": TokenType.DOLLAR,
        "/": TokenType.SLASH,
        "%": TokenType.PERCENT,
    }

    def __init__(self) -> None:
        self.source = ""
        self.pos = 0
        self.line = 1
        self.column = 1
        self.current_char: str | None = None
        self.errors: list[SLALexicalError] = []
        self.tokens: list[Token] = []

    def tokenize(self, source: str) -> list[Token]:
        """
        Scan source text character by character and emit a list of valid Tokens.

        Args:
            source (str): The SLA-Flow DSL source code.

        Returns:
            list[Token]: A list of verified Tokens representing the source code.

        Raises:
            SLAErrorCollection: If one or more lexical errors are encountered.
        """
        self.source = source
        self.pos = 0
        self.line = 1
        self.column = 1
        self.current_char = self.source[0] if len(source) > 0 else None
        self.errors = []
        self.tokens = []

        while self.current_char is not None:
            if self.current_char.isspace():
                self._skip_whitespace()
            elif self.current_char == "/" and self._peek() == "/":
                self._skip_comment()
            elif self.current_char == '"':
                self._scan_string()
            elif self.current_char.isalpha() or self.current_char == "_":
                self._scan_identifier()
            elif self.current_char.isdigit():
                self._scan_number()
            elif self.current_char in self.SINGLE_CHAR_TOKENS:
                token_type = self.SINGLE_CHAR_TOKENS[self.current_char]
                self.tokens.append(
                    Token(type_=token_type, lexeme=self.current_char, line=self.line, column=self.column)
                )
                self._advance()
            elif self.current_char == "-" and self._peek() == ">":
                self.tokens.append(Token(type_=TokenType.ARROW, lexeme="->", line=self.line, column=self.column))
                self._advance()
                self._advance()
            else:
                self.errors.append(
                    SLALexicalError(f"Unexpected character '{self.current_char}'", self.line, self.column)
                )
                self._advance()

        self.tokens.append(Token(type_=TokenType.EOF, lexeme="", line=self.line, column=self.column))

        if self.errors:
            raise SLAErrorCollection(self.errors)

        return self.tokens

    def _advance(self) -> None:
        """
        Advance the internal pointer to the next character and update line and column tracking.
        """
        if self.current_char == "\n":
            self.line += 1
            self.column = 0

        self.pos += 1
        self.column += 1

        if self.pos >= len(self.source):
            self.current_char = None
        else:
            self.current_char = self.source[self.pos]

    def _peek(self) -> str | None:
        """
        Return the next character in the source without consuming it.

        Returns:
            str | None: The next character, or None if at end of file.
        """
        peek_pos = self.pos + 1
        if peek_pos >= len(self.source):
            return None
        return self.source[peek_pos]

    def _skip_whitespace(self) -> None:
        """
        Advance past all consecutive whitespace characters.
        """
        while self.current_char is not None and self.current_char.isspace():
            self._advance()

    def _skip_comment(self) -> None:
        """
        Advance past a double-slash comment until a newline or EOF is reached.
        """
        while self.current_char is not None and self.current_char != "\n":
            self._advance()

    def _scan_string(self) -> None:
        """
        Consume a double-quoted string literal and emit a STRING token, or record an unterminated error.
        """
        start_line = self.line
        start_column = self.column
        self._advance()

        chars: list[str] = []
        while self.current_char is not None and self.current_char not in ('"', "\n", "\r"):
            chars.append(self.current_char)
            self._advance()

        if self.current_char == '"':
            self._advance()
            self.tokens.append(
                Token(type_=TokenType.STRING, lexeme="".join(chars), line=start_line, column=start_column)
            )
        else:
            self.errors.append(SLALexicalError("Unterminated string literal.", start_line, start_column))

    def _scan_identifier(self) -> None:
        """
        Consume alphanumeric characters and underscores, resolving them to a Keyword or Identifier.
        """
        start_column = self.column
        result: list[str] = []

        while self.current_char is not None and (self.current_char.isalnum() or self.current_char == "_"):
            result.append(self.current_char)
            self._advance()

        lexeme = "".join(result)
        token_type = self.KEYWORDS.get(lexeme, TokenType.IDENTIFIER)

        self.tokens.append(Token(type_=token_type, lexeme=lexeme, line=self.line, column=start_column))

    def _scan_number(self) -> None:
        """
        Consume integer or decimal numeric literals and emit a NUMBER token, rejecting malformed dots.
        """
        start_column = self.column
        result: list[str] = []
        dot_count = 0

        while self.current_char is not None and (self.current_char.isdigit() or self.current_char == "."):
            if self.current_char == ".":
                dot_count += 1
            result.append(self.current_char)
            self._advance()

        lexeme = "".join(result)
        if dot_count > 1 or lexeme.endswith("."):
            self.errors.append(SLALexicalError(f"Invalid numeric literal '{lexeme}'.", self.line, start_column))
            return

        self.tokens.append(Token(type_=TokenType.NUMBER, lexeme=lexeme, line=self.line, column=start_column))
from sla_flow.tokens import Token, TokenType
from sla_flow.exceptions import SLALexicalError, SLAErrorCollection


class Lexer:
    KEYWORDS = {
        "component": TokenType.COMPONENT,
        "connection": TokenType.CONNECTION,
        "flow": TokenType.FLOW,
        "contract": TokenType.CONTRACT,
        "step": TokenType.STEP,
        "SLA": TokenType.SLA,
        "max": TokenType.MAX,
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
        Function scans source text character by character and emits a list of valid Tokens
        Args:
            source (str): The SLA-Flow DSL source code
        Returns:
            list[Token]: A list of verified Tokens representing the source code
        Raises:
            SLAErrorCollection: Raised if one or more invalid characters are found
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
            elif self.current_char == '/' and self._peek() == '/':
                self._skip_comment()
            elif self.current_char.isalpha() or self.current_char == '_':
                self._scan_identifier()
            elif self.current_char.isdigit():
                self._scan_number()
            elif self.current_char == '{':
                self.tokens.append(Token(type_=TokenType.LBRACE, lexeme="{", line=self.line, column=self.column))
                self._advance()
            elif self.current_char == '}':
                self.tokens.append(Token(type_=TokenType.RBRACE, lexeme="}", line=self.line, column=self.column))
                self._advance()
            elif self.current_char == ':':
                self.tokens.append(Token(type_=TokenType.COLON, lexeme=":", line=self.line, column=self.column))
                self._advance()
            elif self.current_char == '-' and self._peek() == '>':
                self.tokens.append(Token(type_=TokenType.ARROW, lexeme="->", line=self.line, column=self.column))
                self._advance()
                self._advance()
            else:
                self.errors.append(SLALexicalError(f"Unexpected character '{self.current_char}'", self.line, self.column))
                self._advance()

        self.tokens.append(Token(type_=TokenType.EOF, lexeme="", line=self.line, column=self.column))

        if self.errors:
            raise SLAErrorCollection(self.errors)

        return self.tokens

    def _advance(self) -> None:
        """
        Function advances the internal pointer to the next character and updates line and column tracking
        """
        if self.current_char == '\n':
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
        Function returns the next character in the source without consuming it
        Returns:
            str | None: The next character, or None if at end of file
        """
        peek_pos = self.pos + 1
        if peek_pos >= len(self.source):
            return None
        return self.source[peek_pos]

    def _skip_whitespace(self) -> None:
        """
        Function advances past all consecutive whitespace characters
        """
        while self.current_char is not None and self.current_char.isspace():
            self._advance()

    def _skip_comment(self) -> None:
        """
        Function advances past a double-slash comment until a newline or EOF is reached
        """
        while self.current_char is not None and self.current_char != '\n':
            self._advance()

    def _scan_identifier(self) -> None:
        """
        Function consumes alphanumeric characters and underscores, resolving them to a Keyword or Identifier
        """
        start_column = self.column
        result = []
        
        while self.current_char is not None and (self.current_char.isalnum() or self.current_char == '_'):
            result.append(self.current_char)
            self._advance()
            
        lexeme = "".join(result)
        token_type = self.KEYWORDS.get(lexeme, TokenType.IDENTIFIER)
        
        self.tokens.append(Token(type_=token_type, lexeme=lexeme, line=self.line, column=start_column))

    def _scan_number(self) -> None:
        """
        Function consumes consecutive digits and emits a NUMBER token
        """
        start_column = self.column
        result = []
        
        while self.current_char is not None and self.current_char.isdigit():
            result.append(self.current_char)
            self._advance()
            
        lexeme = "".join(result)
        self.tokens.append(Token(type_=TokenType.NUMBER, lexeme=lexeme, line=self.line, column=start_column))

class SLAFlowException(Exception):
    pass


class SLAFlowError(SLAFlowException):
    def __init__(self, message: str, line: int, column: int) -> None:
        self.message = message
        self.line = line
        self.column = column
        super().__init__(f"Line {line}, column {column}: {message}")

    def __str__(self) -> str:
        """
        Function formats the error message for output
        Returns:
            str: Formatted error message with line and column
        """
        return f"Line {self.line}, column {self.column}: {self.message}"


class SLALexicalError(SLAFlowError):
    pass


class SLASyntaxError(SLAFlowError):
    pass


class SLASemanticError(SLAFlowError):
    pass


class SLAErrorCollection(SLAFlowException):
    def __init__(self, errors: list[SLAFlowError]) -> None:
        self.errors = errors
        super().__init__("\n".join(str(err) for err in errors))

    def __str__(self) -> str:
        """
        Function formats multiple accumulated errors
        Returns:
            str: Formatted string containing all accumulated errors separated by newlines
        """
        return "\n".join(str(err) for err in self.errors)

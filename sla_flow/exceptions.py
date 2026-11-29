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
        Format the error message with source coordinates.

        Returns:
            str: Formatted error message containing line and column.
        """
        return f"Line {self.line}, column {self.column}: {self.message}"


class SLALexicalError(SLAFlowError):
    pass


class SLASyntaxError(SLAFlowError):
    pass


class SLASemanticError(SLAFlowError):
    pass


class SLAExecutionError(SLAFlowException):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)

    def __str__(self) -> str:
        """
        Format the runtime execution error message.

        Returns:
            str: Execution error message.
        """
        return self.message


class SLACatalogError(SLAFlowException):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)

    def __str__(self) -> str:
        """
        Format the catalog loading or validation error message.

        Returns:
            str: Catalog error message.
        """
        return self.message


class SLAErrorCollection(SLAFlowException):
    def __init__(self, errors: list[SLAFlowError]) -> None:
        self.errors = errors
        super().__init__("\n".join(str(err) for err in errors))

    def __str__(self) -> str:
        """
        Format all accumulated errors separated by newlines.

        Returns:
            str: Combined string of all accumulated errors.
        """
        return "\n".join(str(err) for err in self.errors)
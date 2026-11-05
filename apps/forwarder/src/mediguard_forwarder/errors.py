class ForwarderError(Exception):
    """Only fixed internal codes; original errors/rows/credentials never escape."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class Retryable(ForwarderError):
    def __init__(self, code: str, retry_after: float = 0) -> None:
        super().__init__(code)
        self.retry_after = retry_after


class SplitBatch(ForwarderError):
    pass

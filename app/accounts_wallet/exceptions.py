class InsufficientFunds(Exception):
    pass


class InvalidOperation(Exception):
    pass


class LimitExceeded(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class AccountBlocked(Exception):
    pass


class PermissionDenied(Exception):
    pass

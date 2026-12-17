class BillerError(Exception):
    """Base class for biller communication errors."""


class BillerTimeout(BillerError):
    """No response arrived before the configured live-biller timeout."""


class BillerUnavailable(BillerError):
    """Connection failure or a biller-side server error."""


class BillerRejected(BillerError):
    """The biller explicitly refused the request."""


class BillerProtocolError(BillerError):
    """The biller's response did not match its documented contract."""

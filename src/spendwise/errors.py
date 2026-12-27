class SpendWiseError(Exception):
    """Safe, user-displayable base error."""


class DecryptionError(SpendWiseError):
    pass


class UnsupportedFormatError(SpendWiseError):
    pass


class ValidationError(SpendWiseError):
    pass


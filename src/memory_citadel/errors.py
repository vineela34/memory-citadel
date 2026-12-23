"""Exceptions raised by memory-citadel."""


class CitadelError(Exception):
    """Base class for all memory-citadel errors."""


class RegistryError(CitadelError):
    """The predicate registry is missing or malformed."""


class LogIntegrityError(CitadelError):
    """The Watch log was changed outside the citadel, or the wrong key was given."""


class LogFormatError(CitadelError):
    """The Watch log was written in a format that cannot be verified."""


class InvalidInputError(CitadelError, ValueError):
    """A claim or its provenance has a missing or malformed field."""


class UnknownMemoryError(CitadelError):
    """A memory ID was not found."""


class NotKeptError(CitadelError):
    """Retraction was requested for a memory that never passed the gate or is already gone."""


class NotQuarantinedError(CitadelError):
    """Release or dismissal was requested for a memory that is not in quarantine."""

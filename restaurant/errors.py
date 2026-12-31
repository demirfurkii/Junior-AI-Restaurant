"""What can go wrong in the kitchen. Every message is written for the user, in their language."""


class KitchenError(Exception):
    """Base of the errors whose text is shown to the user as it is."""


class Refused(KitchenError):
    """The request itself is not valid."""


class Postponed(KitchenError):
    """The work can't go on right now, but it can be tried again later."""


class Hopeless(Postponed):
    """Signing in again would not help: no subscription, an unverified program or a blocking setting."""


class SignedOut(Postponed):
    """Nobody is signed in to the service."""


class Billed(Postponed):
    """This sign-in is billed per use, and the user hasn't allowed that."""


class ContextExhausted(Postponed):
    """The request cannot fit. Repeating it on the same model cannot help."""


class QuotaExhausted(Postponed):
    """The member is out of quota. If the user picked a backup chef, the work goes to it."""


class Stopped(Postponed):
    """The user pressed Stop."""


class UnusableAnswer(ValueError):
    """The model's answer can't be used. The reason is part of the next attempt."""

"""Lets a worker call the same functions as a page, on behalf of a person."""


class ActingFor:
    """Stands where a request stands: it says who acts. There is no address to log."""

    META: dict = {}

    def __init__(self, user):
        self.user = user

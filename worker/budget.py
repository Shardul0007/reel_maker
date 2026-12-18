"""Shared by the job runner and the renderer."""


class BudgetExceeded(Exception):
    """The shop's monthly limit would be passed. The job fails at once; the app tells the owner."""

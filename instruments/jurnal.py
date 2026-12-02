"""Lab 7, task 4: what the logging settings (settings.LOGGING) need from the shop's code.

The levels, from the least to the most serious: DEBUG, INFO, WARNING, ERROR, CRITICAL. A handler
set to WARNING takes WARNING and everything above it; the files here are one per level, so each
file's handler also has this filter, which lets through its own level only.
"""
import logging


class DoarNivelul(logging.Filter):
    """Lets through the records of exactly one level: DoarNivelul("ERROR") keeps the errors and
    drops the critical ones, which have their own file."""

    def __init__(self, nivel):
        super().__init__()
        self.nivel = logging.getLevelNamesMapping()[nivel]

    def filter(self, record):
        return record.levelno == self.nivel

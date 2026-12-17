"""Local cryptic crossword solver."""

from .cli import main
from .solver import Thesaurus

__all__ = ["Thesaurus", "main"]

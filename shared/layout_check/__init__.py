"""Independent plan checker: plan + brief in, pass or fail per rule out. Imports nothing from the layout solver package;
it reads only the rule data files."""
from .check import check  # noqa: F401

"""evidence-flow: incident diagrams, timelines and postmortems where every fact names its source.

Standard library only. See README.md and evidence_flow/FORMATS.md.
"""

__version__ = "0.1.0"


class EvidenceError(ValueError):
    """Input breaks a rule. The message says which rule and where."""

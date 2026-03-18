"""Re-export SuppressionListPort from suppression_port for convenience."""

from leadforge.domain.ports.suppression_port import SuppressionListPort, SuppressionEntry

__all__ = ["SuppressionListPort", "SuppressionEntry"]

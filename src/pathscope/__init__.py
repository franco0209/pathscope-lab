"""PathScope: analysis of path loss measurement campaigns."""

from pathscope.fit import LogDistanceFit, fit_log_distance
from pathscope.models.free_space import FreeSpace

__version__ = "0.1.0"
__all__ = ["FreeSpace", "LogDistanceFit", "fit_log_distance", "__version__"]

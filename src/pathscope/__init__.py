"""PathScope: analysis of path loss measurement campaigns."""

from pathscope.fit import (
    CensoredFit,
    LogDistanceFit,
    censored_arrays,
    fit_censored_log_distance,
    fit_log_distance,
)
from pathscope.ingest import CampaignData, load_campaign
from pathscope.link import LinkBudget, add_max_path_loss, add_path_loss
from pathscope.models import (
    CostWalfischIkegami,
    FreeSpace,
    OkumuraHata,
    OutOfValidityRangeWarning,
    P1411SiteGeneral,
    P1411StreetCanyonLoS,
    PathLossModel,
    UMiStreetCanyon,
)
from pathscope.schema import Campaign, DataValidationError

__version__ = "0.1.0"
__all__ = [
    "Campaign",
    "CensoredFit",
    "CostWalfischIkegami",
    "CampaignData",
    "DataValidationError",
    "FreeSpace",
    "LinkBudget",
    "OkumuraHata",
    "OutOfValidityRangeWarning",
    "P1411SiteGeneral",
    "P1411StreetCanyonLoS",
    "PathLossModel",
    "UMiStreetCanyon",
    "LogDistanceFit",
    "__version__",
    "add_max_path_loss",
    "add_path_loss",
    "censored_arrays",
    "fit_censored_log_distance",
    "fit_log_distance",
    "load_campaign",
]

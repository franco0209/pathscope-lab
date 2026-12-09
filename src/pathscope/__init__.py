"""PathScope: analysis of path loss measurement campaigns."""

from pathscope.evaluate import (
    CrossValidationResult,
    Metrics,
    censored_bias_sigma,
    cross_validate_log_distance,
    evaluate_models,
    evaluate_packets,
    group_kfold,
    metrics,
    spatial_blocks,
)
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
    FittedLogDistance,
    FreeSpace,
    OkumuraHata,
    OutOfValidityRangeWarning,
    P1411SiteGeneral,
    P1411StreetCanyonLoS,
    PathLossModel,
    UMiStreetCanyon,
)
from pathscope.pdr import pdr_by_distance, pdr_range_m, wilson_interval
from pathscope.report import plot_path_loss, plot_pdr, save_figure, to_latex
from pathscope.schema import Campaign, DataValidationError

__version__ = "0.1.0"
__all__ = [
    "Campaign",
    "CensoredFit",
    "CostWalfischIkegami",
    "CrossValidationResult",
    "FittedLogDistance",
    "Metrics",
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
    "censored_bias_sigma",
    "cross_validate_log_distance",
    "evaluate_models",
    "evaluate_packets",
    "group_kfold",
    "metrics",
    "spatial_blocks",
    "censored_arrays",
    "fit_censored_log_distance",
    "fit_log_distance",
    "load_campaign",
    "pdr_by_distance",
    "plot_path_loss",
    "plot_pdr",
    "save_figure",
    "to_latex",
    "pdr_range_m",
    "wilson_interval",
]

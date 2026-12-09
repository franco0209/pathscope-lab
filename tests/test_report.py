from pathlib import Path

import numpy as np
import polars as pl
import pytest

from pathscope import (
    FittedLogDistance,
    FreeSpace,
    LinkBudget,
    add_max_path_loss,
    add_path_loss,
    fit_log_distance,
    load_campaign,
    pdr_by_distance,
    plot_path_loss,
    plot_pdr,
    save_figure,
    to_latex,
)
from pathscope.preprocess import correct_rssi
from pathscope.synthetic import generate_campaign


@pytest.fixture(scope="module")
def packets(tmp_path_factory: pytest.TempPathFactory) -> pl.DataFrame:
    path = tmp_path_factory.mktemp("rep")
    generate_campaign(path, seed=2, sigma_db=4.0)
    data = load_campaign(path / "campaign.yaml")
    budget = LinkBudget.from_campaign(data.campaign)
    p = add_path_loss(correct_rssi(data.packets, "power_subtraction"), budget,
                      rx_power_col="rx_power_dbm")  # fmt: skip
    return add_max_path_loss(p, budget)


def test_path_loss_figure_saved_as_pdf_and_png(packets: pl.DataFrame, tmp_path: Path) -> None:
    rec = packets.filter(pl.col("received"))
    fit = fit_log_distance(rec["distance_m"].to_numpy(), rec["path_loss_db"].to_numpy())
    models = {"Fitted": FittedLogDistance(fit), "Free space": FreeSpace(915.0)}
    fig = plot_path_loss(packets, models)
    assert len(fig.axes[0].lines) == 2
    assert save_figure(fig, tmp_path / "pl.pdf").stat().st_size > 1000
    assert save_figure(plot_path_loss(packets), tmp_path / "pl.png").exists()


def test_pdr_figure_has_one_line_per_sf(packets: pl.DataFrame, tmp_path: Path) -> None:
    table = pdr_by_distance(packets, bin_m=1000)
    fig = plot_pdr(table)
    assert len(fig.axes[0].lines) == table["sf"].n_unique()
    save_figure(fig, tmp_path / "pdr.pdf")


def test_to_latex_formats_and_escapes() -> None:
    t = pl.DataFrame({"model": ["Log_dist"], "rmse_db": [4.256], "mae_db": [np.nan], "n": [10]})
    tex = to_latex(t, caption="RMSE 50%", label="tab:r", decimals={"rmse_db": 1})
    assert r"Log\_dist & 4.3 & -- & 10 \\" in tex
    assert r"\caption{RMSE 50\%}" in tex
    assert tex.count(r"\begin{table}") == tex.count(r"\end{table}") == 1


def test_saved_figure_is_not_cropped(packets: pl.DataFrame, tmp_path: Path) -> None:
    # Regression: the x label was cut off when bbox "tight" was set only in the style context.
    import matplotlib.image as mpimg

    path = save_figure(plot_pdr(pdr_by_distance(packets, bin_m=1000)), tmp_path / "f.png", dpi=100)
    img = mpimg.imread(path)
    assert img.shape[1] > 300  # about 3.5 in at 100 dpi, cropped tight
    assert (img[-3:, :, :3] > 0.99).all()  # the bottom margin is blank, text is not touching it

#!/usr/bin/env python3
"""Write a kelp source that varies in time (README, method 1).

Example for "Your own kelp forcing" in README.md: storm-like pulses
of kelp detritus (Gaussian in time) on a small background, repeated
every run year, the same in all 16 cells (true 1D). Values are before
the data_table scale of ndet_addition, so 1.0 = 1e-4 mol N m-2 s-1.
Edit BACKGROUND and PULSES below.

Run from the experiment folder, after step 2d with the source on:

    python3 examples/make_my_source.py
    ln -sf "$PWD/forcing/my_source.nc" model/INPUT/mask_addition.nc

Relink after every rerun of step 2d, which rewrites the link.

Reads   config.sh          STATION, MODE, YEAR0, YEAR1
        model/INPUT/kelp/<STATION>/mask_addition.nc   (grid, step 2d)
Writes  forcing/my_source.nc
"""
import os

import numpy as np
import pandas as pd
import xarray as xr

BACKGROUND = 0.02          # before the data_table scale
PULSES = [                 # (month-day of the centre, peak, sigma [days])
    ("01-15", 0.3, 3.0),
    ("03-01", 1.0, 5.0),
    ("10-20", 0.5, 4.0),
]

SCALE = 1.0e-4             # data_table scale of ndet_addition
SECONDS_PER_DAY = 86400.0
FILL = 1.0e20
TIME_UNITS = "days since 1993-01-01"
OUTPUT = "forcing/my_source.nc"


def read_config(path="config.sh"):
    """Return the KEY=value lines of config.sh as a dict."""
    config = {}
    with open(path) as f:
        for line in f:
            line = line.split("#")[0].strip()
            if "=" in line and not line.startswith("export"):
                key, value = line.split("=", 1)
                config[key.strip()] = value.strip().strip('"')
    return config


def run_years(config):
    """Return the years the run simulates, as run.sh does."""
    year0 = int(config["YEAR0"])
    if config["MODE"] == "repeat":
        return range(year0, year0 + 1)
    return range(year0, int(config["YEAR1"]) + 1)


def pulse_series(times, years):
    """Return the background plus one set of PULSES per year."""
    series = np.full(times.size, BACKGROUND)
    for year in years:
        for monthday, peak, sigma in PULSES:
            centre = pd.Timestamp(f"{year}-{monthday}")
            offset = (times - centre) / pd.Timedelta(days=1)
            series += peak * np.exp(-0.5 * (offset.values / sigma) ** 2)
    return series


def forcing_dataset(grid, times, series):
    """Return the data_override fields on the grid of step 2d."""
    mask = xr.ones_like(grid.mask_addition_t)
    flux = xr.DataArray(series, coords={"time": times}, dims="time")
    ds = xr.Dataset({
        "mask_addition_t": mask,
        "ndet_addition": flux * mask.isel(z=0, drop=True),
    })
    ds = ds.transpose("time", "z", "y", "x", missing_dims="ignore")
    ds = ds.assign(lon=grid.lon, lat=grid.lat)
    ds.mask_addition_t.attrs = {
        "long_name": "kelp detritus source mask",
        "units": "1",
        "coordinates": "lat lon",
    }
    ds.ndet_addition.attrs = {
        "long_name": "kelp N detritus flux to the bottom layer (pulses)",
        "units": "mol N m-2 s-1 / data_table scale",
        "coordinates": "lat lon",
    }
    return ds


def write_netcdf(ds, path):
    """Write NETCDF3_CLASSIC with an unlimited time, as step 2d does."""
    fields = list(ds.data_vars)
    encoding = {name: {"_FillValue": None} for name in ds.coords}
    for name in ("lon", "lat"):
        encoding[name] = {"_FillValue": None}
    for name in fields:
        encoding[name] = {"dtype": "float32", "_FillValue": FILL}
    encoding["time"] = {
        "units": TIME_UNITS,
        "calendar": "gregorian",
        "dtype": "float64",
        "_FillValue": None,
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ds.to_netcdf(path, format="NETCDF3_CLASSIC",
                 unlimited_dims=["time"], encoding=encoding)


def main():
    config = read_config()
    years = run_years(config)
    grid_file = f"model/INPUT/kelp/{config['STATION']}/mask_addition.nc"
    with xr.open_dataset(grid_file) as grid:
        grid = grid.load()

    # The model stops if its clock leaves the axis: cover all run years.
    times = pd.date_range(f"{years[0]}-01-01", f"{years[-1] + 1}-01-01",
                          freq="D")
    series = pulse_series(times, years)
    write_netcdf(forcing_dataset(grid, times, series), OUTPUT)

    per_year = (series[:-1] * SCALE * SECONDS_PER_DAY).sum() / len(years)
    print(f"{OUTPUT}: {times.size} daily records "
          f"{times[0]:%F} .. {times[-1]:%F}, "
          f"peak {series.max():.2f} (x {SCALE:g} mol N m-2 s-1), "
          f"{per_year:.1f} mol N m-2 per year")
    print(f'next: ln -sf "$PWD/{OUTPUT}" model/INPUT/mask_addition.nc')


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Write a kelp sink that varies in time and depth (README, method 2).

Example for "Your own kelp forcing" in README.md: a growing season of
NO3 uptake (sin^2 between the two SEASON dates) times a depth profile
that decays with depth (e-folding EFOLD) in the layers above BASE,
repeated every run year, the same in all 16 cells (true 1D). Values
are before the data_table scale of e_juptake_no3: PEAK = 1e-4 is
1e-10 mol N kg-1 s-1, about 9 mmol N m-3 per day at the surface.

Run from the experiment folder, after step 2d with the sink on:

    python3 examples/make_my_sink.py

and, once, point the four kelp sink lines of model/data_table to the
new file:

    old='"./INPUT/mask_e_juptake.nc"'
    new='"./INPUT/my_sink.nc"      '
    sed -i "s|$old|$new|" model/data_table

Reads   config.sh          STATION, MODE, YEAR0, YEAR1
        model/INPUT/kelp/<STATION>/mask_e_juptake.nc   (grid, step 2d)
Writes  model/INPUT/my_sink.nc
"""
import numpy as np
import pandas as pd
import xarray as xr

PEAK = 1.0e-4              # surface rate, before the data_table scale
SEASON = ("03-01", "09-30")   # month-day of the start and end of uptake
EFOLD = 7.0                # e-folding depth of the profile [m]
BASE = 20.0                # deepest layer centre with uptake [m]

SCALE = 1.0e-6             # data_table scale of e_juptake_no3
SECONDS_PER_DAY = 86400.0
RHO = 1025.0               # sea water density [kg m-3]
FILL = 1.0e20
TIME_UNITS = "days since 1993-01-01"
OUTPUT = "model/INPUT/my_sink.nc"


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


def season_series(times, years):
    """Return 0..1: sin^2 inside SEASON in every year, 0 outside."""
    series = np.zeros(times.size)
    for year in years:
        start, end = (pd.Timestamp(f"{year}-{md}") for md in SEASON)
        phase = ((times - start) / (end - start)).values
        inside = (phase >= 0) & (phase <= 1)
        series += np.where(inside, np.sin(np.pi * phase) ** 2, 0.0)
    return series


def depth_profile(z):
    """Return exp(-z / EFOLD) in the layers above BASE, 0 below."""
    return xr.where(z <= BASE, np.exp(-z / EFOLD), 0.0)


def forcing_dataset(grid, times, season):
    """Return the data_override fields on the grid of step 2d."""
    ones = xr.ones_like(grid.mask_e_juptake.isel(z=0, drop=True))
    profile = depth_profile(grid.z)
    season = xr.DataArray(season, coords={"time": times}, dims="time")
    ds = xr.Dataset({
        "mask_e_juptake": (profile > 0).astype(float) * ones,
        "e_juptake_no3": PEAK * season * profile * ones,
    })
    ds = ds.transpose("time", "z", "y", "x", missing_dims="ignore")
    ds = ds.assign(lon=grid.lon, lat=grid.lat)
    ds.mask_e_juptake.attrs = {
        "long_name": "kelp nutrient uptake mask",
        "units": "1",
        "coordinates": "lat lon",
    }
    ds.e_juptake_no3.attrs = {
        "long_name": "kelp NO3 uptake rate (season x depth profile)",
        "units": "mol N kg-1 s-1 / data_table scale",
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
    ds.to_netcdf(path, format="NETCDF3_CLASSIC",
                 unlimited_dims=["time"], encoding=encoding)


def main():
    config = read_config()
    years = run_years(config)
    grid_file = f"model/INPUT/kelp/{config['STATION']}/mask_e_juptake.nc"
    with xr.open_dataset(grid_file) as grid:
        grid = grid.load()

    # The model stops if its clock leaves the axis: cover all run years.
    times = pd.date_range(f"{years[0]}-01-01", f"{years[-1] + 1}-01-01",
                          freq="D")
    ds = forcing_dataset(grid, times, season_series(times, years))
    write_netcdf(ds, OUTPUT)

    layers = grid.z.where(depth_profile(grid.z) > 0, drop=True).values
    surface = PEAK * SCALE * SECONDS_PER_DAY * RHO * 1e3
    print(f"{OUTPUT}: {times.size} daily records "
          f"{times[0]:%F} .. {times[-1]:%F}, {layers.size} layers "
          f"{layers[0]:.1f} .. {layers[-1]:.1f} m, peak {PEAK:g} "
          f"(x {SCALE:g}), {surface:.1f} mmol N m-3 d-1 at the surface")
    print("next (once): point the four kelp sink lines of "
          f"model/data_table to ./INPUT/{OUTPUT.split('/')[-1]}")


if __name__ == "__main__":
    main()

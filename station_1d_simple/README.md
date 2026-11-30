# station_1d_simple

A single-column MOM6 + SIS2 + COBALT + CBED experiment at one station: a 0.4° box of 4 × 4 ocean cells with a flat bottom, nudged toward GLORYS (T, S) and NEUS25 COBALT (O2, NO3, PO4, SiO4, DIC, Alk, Fe).

**This folder is the experiment.** Copy it, edit `config.sh`, and run the steps below in order. The scripts at the top prepare the model. `model/` is the model's run directory: everything MOM6 reads and writes, and nothing else.

## Contents

- [Building the experiment](#building-the-experiment)
- [What you edit in config.sh](#what-you-edit-in-configsh)
- [True 1D](#true-1d)
- [Starting from a spun-up column](#starting-from-a-spun-up-column)
- [Step 5: a CBED state in equilibrium with this column](#step-5-a-cbed-state-in-equilibrium-with-this-column-optional)
- [Run modes](#run-modes)
- [Templates of model files](#templates-of-model-files)
- [Installing the tools (pixi)](#installing-the-tools-pixi)
- [Limits](#limits)

```
my_experiment/
├── README.md
├── config.sh                 the settings
├── experiment.txt            summary of the settings (written by step 0)
├── 0_link_data.sh            preparation steps, run in order
├── 1_make_grid.sh
├── 2_make_cbed.py
├── 2b_make_glorys.py
├── 2c_make_bgc.py
├── 3_make_sponge.py
├── 4_make_jpoc.py
├── 5_spinup_cbed.py          optional, after a run: CBED in equilibrium with this column
├── cbed_spinup.toml          settings of step 5
├── run.sh                    runs the model inside model/
├── run_<jobid>.out           Slurm logs
└── model/                    the run directory
    ├── MOM_input, MOM_override, SIS_*, COBALT_*, field_table, data_table,
    │   diag_table*, input.nml.base, env.sh
    ├── mom6 -> the executable
    ├── INPUT/
    │   ├── grids/<STATION>/     grid files + make_*.log
    │   ├── cbed/<STATION>/      generic_CBED.res.nc, build.log, source.txt (+ fntot_btm_mean.nc)
    │   ├── glorys/<STATION>/    glorys_ic_station.nc (T, S, SSH), build.log, source.txt
    │   ├── bgc/<STATION>/       bgc_ic_station.nc (COBALT tracers), build.log, source.txt
    │   ├── sponge/<STATION>/    sponge_ts/bgc/damping.nc, build.log, build.txt
    │   └── *.nc                 links into the folders above, or to DATASETS
    ├── history/<segment>/       output of each segment
    └── RESTART_<segment>/       restarts at the end of each segment
```

## Building the experiment

```bash
# once per clone, in the repository folder (see the README there):
#   pixi install && pixi run install-fre-nctools

cp -r station_1d_simple /path/to/my_experiment
cd /path/to/my_experiment

# edit config.sh: station, executable, run mode, data paths,
# and PIXI_ROOT = the path of the clone (the copy is outside it)
source config.sh                # puts FRE-NCtools and python on PATH (once per shell)

./0_link_data.sh                # global inputs  -> model/INPUT/*.nc (links), model/mom6, experiment.txt
./1_make_grid.sh                # station grid   -> model/INPUT/grids/<STATION>/
python3 2_make_cbed.py          # CBED initial state -> model/INPUT/cbed/<STATION>/
python3 2b_make_glorys.py       # T, S, SSH initial state -> model/INPUT/glorys/<STATION>/
python3 2c_make_bgc.py          # COBALT tracer initial state -> model/INPUT/bgc/<STATION>/
python3 3_make_sponge.py        # nudging files  -> model/INPUT/sponge/<STATION>/   (a few minutes)
# python3 4_make_jpoc.py          # ONLY for the biot_bioi executable, see below

sbatch -J $(basename $PWD) run.sh    # run, as a job named after the experiment
```

All steps are run from the experiment folder (the top), not from `model/`.

| step | what it does | reads | writes |
|---|---|---|---|
| `0_link_data.sh` | links the files that are the same everywhere (initial conditions, deposition) and the executable; writes the summary | `IC_DIR`, `DEPOSITION_DIR`, `DATASETS`, `EXE` | `model/INPUT/*.nc`, `model/mom6`, `experiment.txt` |
| `1_make_grid.sh` | builds the grid with FRE-NCtools | `LAT`, `LON`, `DEPTH` | `model/INPUT/grids/<STATION>/` (+ one `.log` per program) |
| `2_make_cbed.py` | copies the wet column of a regional CBED solution nearest to `LAT/LON` into every cell | `CBED_IC` | `model/INPUT/cbed/<STATION>/generic_CBED.res.nc`, `build.log`, `source.txt` |
| `2b_make_glorys.py` | copies the nearest ocean cell of the regional GLORYS state into each cell (the regional file has no lon/lat, so MOM6 cannot interpolate it) | `IC_DIR`, `YEAR0` | `model/INPUT/glorys/<STATION>/glorys_ic_station.nc`, `build.log`, `source.txt` |
| `2c_make_bgc.py` | cuts the regional COBALT tracer state to the station with a finite `_FillValue` (a NaN fill makes MOM6 treat every point as missing) | `IC_DIR` | `model/INPUT/bgc/<STATION>/bgc_ic_station.nc`, `build.log`, `source.txt` |
| `3_make_sponge.py` | monthly means at the station → nudging files | `MODE`, `YEAR0/1`, `SPONGE_TAU`, `GLORYS_DIR`, `COBALT_DIR` | `model/INPUT/sponge/<STATION>/sponge_ts.nc`, `sponge_bgc.nc`, `sponge_damping.nc`, `build.log`, `build.txt` |
| `4_make_jpoc.py` | mean POC flux for the biot_bioi build | `COBALT_DIR`, `YEAR0` | `model/INPUT/cbed/<STATION>/fntot_btm_mean.nc` |
| `5_spinup_cbed.py` | optional, after a run: the CBED state in equilibrium with this column's forcing (offline Newton–Krylov, no first guess, one cell copied to all 16, about 5 min); replaces the step 2 state, which is kept as `generic_CBED.res.from_step2.nc`. Needs cbed_R2py; see "Step 5" below | `CBED_FORCING_RUN`, `CBED_TOOLS`, `DEPTH`, `cbed_spinup.toml` | `model/INPUT/cbed/<STATION>/generic_CBED.res.nc`, `build.log`, `source.txt` |
| `run.sh` | runs the segments in `model/`, `SEGS_PER_JOB` per job, then submits the next job | `MODE`, `YEAR0/1`, `NSEG`, `SEGS_PER_JOB`, `ERA5_DIR` | `model/history/<seg>/`, `model/RESTART_<seg>/` |

**Jobs.** This follows how the GofME experiments were run. Each job runs at most `SEGS_PER_JOB` new segments (default 10; a segment takes about 35–45 min, and the limit is 8 h). If segments remain, it submits the next job under the same name, until all are done. A failed segment stops the chain; fix the problem and `sbatch` again, which continues after the last finished segment. For a slow station (the slope runs took up to 46 min per segment), use `SEGS_PER_JOB=9`. To run everything in one long job instead, set `SEGS_PER_JOB` to `NSEG` and submit with a longer limit, e.g. `sbatch -J name --time=1-12:00:00 run.sh`.

## What you edit in config.sh

Only this file holds the settings. The groups, in the order to check them:

| group | settings | what to decide |
|---|---|---|
| station | `STATION`, `LAT`, `LON`, `DEPTH` | the point to simulate (see "True 1D") |
| model | `EXE`, `CBED_IC` | your MOM6-SIS2-COBALT-CBED executable, and the regional CBED solution whose column nearest to `LAT`/`LON` is copied by step 2 |
| run | `MODE`, `YEAR0`, `YEAR1`, `NSEG`, `IC_MODE`, `IC_RESTART`, `SEGS_PER_JOB` | `repeat` (one year repeated `NSEG` times, for a spin-up) or `sequential` (real years); cold start or restart (see "Run modes") |
| nudging | `SPONGE_TAU` | the nudging timescale of T, S and the BGC tracers |
| data | `IC_DIR`, `DATASETS`, `DEPOSITION_DIR`, `GLORYS_DIR`, `COBALT_DIR`, `ERA5_DIR` | where the input data are on your machine |
| tools | `PIXI_ROOT` | the path of the clone, if the experiment is outside it (see "Installing the tools") |
| step 5 only | `CBED_FORCING_RUN`, `CBED_TOOLS` | see "Step 5" |

The paths in the `model`, `data` and `step 5` groups are those of the author's system and must be replaced.

## True 1D

All 16 cells of the 4 × 4 are the same point. `LAT` and `LON` in `config.sh` (the box centre) are also the source: steps 2, 2b, 2c and 3 copy the regional column nearest to them (NWA25 i=300, j=331, 156.3 m) into every cell. `DEPTH` is that column's depth, and the `por` line of `model/data_table` holds its porosity (the `porosity_final.nc` value nearest to that point). For another column, change `LAT`, `LON`, `DEPTH` and that value.

## Starting from a spun-up column

Copy the last `RESTART_segNN` of an earlier run to a folder, set `IC_MODE=restart` and `IC_RESTART=<that folder>`. The CBED state still comes from `model/INPUT/cbed/<STATION>/` (step 2, or step 5 run before the restart). `IC_MODE=cold` (default) starts from the GLORYS and WOA/ESPER files.

Before a second run, move `model/history` and `model/RESTART_seg*` aside: `run.sh` skips segments whose `RESTART_segNN` exists.

## Step 5: a CBED state in equilibrium with this column (optional)

**Why.** Step 2 copies a regional CBED solution that was spun up under the regional bottom forcing (other POC flux, O2, temperature and depth). The 1D column delivers a different forcing, so CBED drifts for centuries. Step 5 spins CBED up under the forcing this column produces itself. It needs a first run, so it comes after `run.sh`, and the result is used by the next run.

```
steps 0-3, run.sh  ->  model/history/<seg>/  --(one year)-->  CBED_FORCING_RUN
                                                                   |
CBED_TOOLS (cbed_R2py)  ------------------------------->  5_spinup_cbed.py
                                                                   |
                       model/INPUT/cbed/<STATION>/generic_CBED.res.nc  (replaced)
                                                                   |
                                            next run: IC_MODE=cold or restart
```

Two settings in `config.sh` point to what step 5 needs. Both are empty by default, and only step 5 reads them.

| setting | what it is | what to put |
|---|---|---|
| `CBED_FORCING_RUN` | one year of **output of this experiment**: the forcing that step 5 turns into a periodic (repeat-year) forcing | the folder of one finished segment: `model/history/seg10` (`repeat` mode) or `model/history/2018` (`sequential`). A path relative to the experiment folder works, because the steps run from there. If you moved the first run aside (see "Starting from a spun-up column"), point to it there, e.g. `model/case_origIC/history/seg10` |
| `CBED_TOOLS` | the folder of **cbed_R2py**, an independent package (python, R, rpy2 and `cbed2py`) that holds the CBED solver. It is not installed by this repository's `pixi.toml` | the path of your clone of [cbed_R2py](https://github.com/dksasaki/cbed_R2py/tree/dev_new_methods), branch `dev_new_methods`, with its own pixi environment installed (`pixi install`, then `pixi run setup-r` for the R packages; see its README) |

**What `CBED_FORCING_RUN` must contain.** Exactly one file of each of these patterns, each from one year of the run (12 monthly records in the first two):

| file | content used |
|---|---|
| `*.ocean_cobalt_btm.nc` | monthly bottom fluxes, O2, NO3, DIC, alkalinity, temperature |
| `*.ocean_cobalt_tracers_month_z.nc` | monthly NH4, of which the bottom value is taken |
| `*.ocean_daily.nc` | daily salinity, of which the bottom value is taken |
| `*.ocean_cbed_day.nc` | porosity as the model reads it |

A segment folder in `model/history/` holds one year, which is what is needed. The default `model/diag_table` (`diag_table_no_daily`) writes all four files. **`diag_table_with_daily` does not write `ocean_cbed_day`** (checked in the two files), so a run made with it cannot be used for step 5.

**What `CBED_TOOLS` must contain.** The pixi environment `.pixi/` of cbed_R2py (python, R, rpy2, `cbed2py`) and `scripts/cbed_wrapper.py`. Step 5 imports `cbed_wrapper` and uses it for the point setup (forcing, sinking velocity, porosity, organic-matter fractions), so the solver is the same as for the regional solution. The settings of the solver are in `cbed_spinup.toml`, a copy of the `[cbed]` part of cbed_R2py's `config.toml`, so this experiment keeps its own settings. Only `method = "newton_krylov"` is supported by step 5.

**Run it** from the experiment folder, on a compute node (about 5 min, for one cell, which is then copied into all 16):

```bash
python3 5_spinup_cbed.py        # any python; reads CBED_FORCING_RUN and CBED_TOOLS from config.sh
```

The script puts `$CBED_TOOLS/scripts` on its import path (for `import cbed_wrapper`) and starts itself again with the python of the cbed_R2py environment (`$CBED_TOOLS/.pixi/envs/default/bin`), which is where rpy2 finds R. Nothing is exported in the shell, so steps 1–4 keep the python of `PIXI_ROOT`. It stops with a message if `CBED_TOOLS` is empty or is not a cbed_R2py clone with its `.pixi` environment.

**The two runs in order.** Run 1 is steps 0 to 4 and `run.sh`, as in "Building the experiment". Then, in the experiment folder (replace `<STATION>` with the `STATION` of `config.sh`):

```bash
# --- run 1 finished: seg01 ... seg10 are done

# --- move run 1 aside, with its logs, so run.sh does not skip its segments
#     (the Slurm logs are in the experiment folder, the MOM6 logs in model/)
mkdir model/case_origIC
mv model/history model/RESTART_seg* model/case_origIC/
mv run_*.out model/case_origIC/
mv model/logfile.*.out model/warnfile.*.out model/stocks.out model/time_stamp.out model/case_origIC/

# --- edit config.sh: the last year of run 1 is the forcing of step 5
#       CBED_FORCING_RUN=model/case_origIC/history/seg10
#       CBED_TOOLS=/path/to/cbed_R2py

python3 5_spinup_cbed.py        # on a compute node, about 5 min

# --- check that the spin-up converged (the build.log must say converged=True)
cat model/INPUT/cbed/<STATION>/build.log

# --- run 2: starts from the step 5 CBED state
sbatch -J $(basename $PWD) run.sh
```

**Example (measured, 2026-11-23, NWA25 column at 156.3 m, `repeat` mode).** Forcing: segment 10 of a 10-segment run that started from the step 2 state. Step 5 converged in 5 Newton steps (145 model years, 5.2 min wall) with an OM imbalance of -0.085 % of the annual-mean OM flux (tolerance 0.1 %). This is the `build.log` of that run; a different station or forcing year will differ.

**Result.** `model/INPUT/cbed/<STATION>/generic_CBED.res.nc` is replaced. The step 2 state is kept once as `generic_CBED.res.from_step2.nc`. `build.log` reports whether the Newton–Krylov iteration converged and its final OM imbalance (a fraction of the annual-mean OM flux). Check that line before the next run. Then start the next run as in "Starting from a spun-up column": the CBED state is read from this file in both modes.

## Run modes

`MODE` in `config.sh` selects the mode.

| mode | what runs | segments |
|---|---|---|
| `repeat` | year `YEAR0`, `NSEG` times. The state carries on; the clock goes back to Jan 1. | `seg01 … segNN` |
| `sequential` | the real years `YEAR0 … YEAR1` | `1993, 1994, …` |

Steps 3 and `run.sh` read `MODE`. If you change it, rerun step 3.

The value must be exactly `repeat` or `sequential`. `run.sh` and step 3 test only for `repeat`, so any other word (for example `repeated`) is run as `sequential`.

## Templates of model files

These are plain files. Nothing generates them.

| file | what to change |
|---|---|
| `model/MOM_override` | **nudging**: the block at the end. To run without it, set `SPONGE` and `DO_SPONGE_GENERIC_TRACER` to `False` |
| `model/data_table` | **porosity**: the `por` line is a constant (true 1D). **biot_bioi executable**: uncomment the `cbed_jpoc_mean` line (and run step 4). CO2 is a constant 360 ppm here |
| `model/diag_table` | output. `diag_table_no_daily` (default) or `diag_table_with_daily`: `ln -sf diag_table_with_daily model/diag_table` |
| `model/input.nml.base` | the namelist. `run.sh` fills in the `@...@` placeholders for each segment and writes `model/input.nml` |
| `model/MOM_input`, `model/SIS_*`, `model/field_table` | the physics and BGC setup, shared with the other station templates |

## Installing the tools (pixi)

Steps 1, 2, 2b, 2c, 3 and 4 need python (numpy, xarray, dask, netCDF4, cftime) and the FRE-NCtools programs (`make_hgrid`, `make_topog`, ...). The repository folder (the one that holds `pixi.toml`, `install_fre_nctools.sh` and `station_1d_simple/`) installs both, once per clone: see its README. It is called the clone below. Step 5 does not use this environment (see the end of this section).

**How the tools reach the steps.** `source config.sh` puts `$PIXI_ROOT/.pixi/envs/default/bin` and `$PIXI_ROOT/opt/fre-nctools/bin` on `PATH`, so `python3` and the FRE-NCtools programs are found without `pixi shell`. (`pixi shell` or `pixi run` in the clone also works, since `pixi.toml` adds the FRE-NCtools folder to `PATH`.) All experiments share this one installation. `config.sh` sets `PIXI_ROOT` to the folder above the current directory (`dirname "$PWD"`), so:

- **Source `config.sh` from inside the experiment folder.** Sourcing it from another directory gives a wrong `PIXI_ROOT`.
- **Inside the clone** (`station_1d_simple/` as it is), the default is correct.
- **For a copy elsewhere**, as in the build example above, the default is wrong. Set `PIXI_ROOT` in `config.sh` to the path of the clone.

To check the setup after `source config.sh`: `command -v python3 make_hgrid` should print paths under `$PIXI_ROOT`.

**What does not use this environment.**

- The model (`run.sh`) uses `model/env.sh`, which is specific to the cluster.
- Step 5 uses its own environment, the pixi env in `CBED_TOOLS` (python, R, rpy2, cbed2py). `5_spinup_cbed.py` starts itself with that environment's python, so nothing has to be put on `PATH`.

## Limits

- `COBALT_DIR` (202611_nocbed) has monthly means for 2018-01 to 2021-02, and GLORYS ends in 2019. Step 3 needs every month of the run years, so `sequential` runs stay within 2018–2019. `repeat` mode only needs `YEAR0` (2018 here, as in `config.sh`).
- Forcing is ERA5 (`ERA5_DIR`, 1993–2025); `run.sh` links the year being run. GLORYS monthly means exist for 1993–2019.
- The biot_bioi executable **stops** if the `cbed_jpoc_mean` line is commented. The sinksource executable ignores it.

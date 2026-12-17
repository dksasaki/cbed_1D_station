# station_1d_simple

A single-column MOM6 + SIS2 + COBALT + CBED experiment at one station: a 0.4° box of 4 × 4 ocean cells with a flat bottom (the 4 × 4 is inherited from the single-column setup this one is based on; all 16 cells are the same column, see [True 1D](#true-1d)), nudged toward GLORYS (T, S) and NEUS25 COBALT (O2, NO3, PO4, SiO4, DIC, Alk, Fe), with optional kelp sources and sinks.

**This folder is the experiment.** Copy it, edit `config.sh`, and run the steps below in order. The scripts at the top prepare the model. `model/` is the model's run directory: everything MOM6 reads and writes, and nothing else.

## Contents

- [Building the experiment](#building-the-experiment)
- [Adapting to your machine](#adapting-to-your-machine)
- [True 1D](#true-1d)
- [CBED on or off](#cbed-on-or-off)
- [Kelp](#kelp)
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
├── 2d_make_kelp.py           kelp sources and sinks (data_override files)
├── kelp.toml                 settings of step 2d
├── 2e_make_kelp_ic.py        kelp pools (zeros) in the CBED initial state
├── 3_make_sponge.py
├── 4_make_jpoc.py
├── 5_spinup_cbed.py          optional, after a run: CBED in equilibrium with this column
├── cbed_spinup.toml          settings of step 5
├── run.sh                    runs the model inside model/
├── run_<jobid>.out           Slurm logs
├── examples/                 not steps: kelp forcing that varies in time (see "Your own kelp forcing")
│   ├── make_my_source.py     source pulses -> forcing/my_source.nc
│   └── make_my_sink.py       seasonal, depth-dependent sink -> model/INPUT/my_sink.nc
├── forcing/                  written by examples/make_my_source.py
└── model/                    the run directory
    ├── MOM_input, MOM_override, SIS_*, COBALT_*, field_table, data_table,
    │   diag_table*, input.nml.base, env.sh
    ├── mom6 -> the executable
    ├── INPUT/
    │   ├── grids/<STATION>/     grid files + make_*.log
    │   ├── cbed/<STATION>/      generic_CBED.res.nc, build.log, source.txt (+ fntot_btm_mean.nc,
    │   │                        generic_CBED.res.kelp.nc from step 2e)
    │   ├── glorys/<STATION>/    glorys_ic_station.nc (T, S, SSH), build.log, source.txt
    │   ├── bgc/<STATION>/       bgc_ic_station.nc (COBALT tracers), build.log, source.txt
    │   ├── kelp/<STATION>/      mask_addition.nc, mask_e_juptake.nc, build.log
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

# edit config.sh: station, executable, run mode, data paths (see "Adapting to your machine")
pixi shell --manifest-path /path/to/clone/pixi.toml   # the clone's python and FRE-NCtools; installs nothing here

./0_link_data.sh                # global inputs  -> model/INPUT/*.nc (links), model/mom6, experiment.txt
./1_make_grid.sh                # station grid   -> model/INPUT/grids/<STATION>/
python3 2_make_cbed.py          # CBED initial state -> model/INPUT/cbed/<STATION>/
python3 2b_make_glorys.py       # T, S, SSH initial state -> model/INPUT/glorys/<STATION>/
python3 2c_make_bgc.py          # COBALT tracer initial state -> model/INPUT/bgc/<STATION>/
python3 2d_make_kelp.py         # kelp sources and sinks -> model/INPUT/kelp/<STATION>/, and the kelp switches (see "Kelp")
python3 2e_make_kelp_ic.py      # kelp pools in the CBED initial state, if needed (see "Kelp")
python3 3_make_sponge.py        # nudging files  -> model/INPUT/sponge/<STATION>/   (a few minutes)
python3 4_make_jpoc.py          # ONLY for the biot_bioi executable, see below

exit                            # leave the pixi shell: the job would inherit its PATH
sbatch -J $(basename $PWD) run.sh    # run, as a job named after the experiment
```

All steps are run from the experiment folder (the top), not from `model/`. Before a second run in the same folder, move `model/history` and `model/RESTART_seg*` aside: `run.sh` skips segments whose `RESTART_segNN` exists.

| step | what it does | reads | writes |
|---|---|---|---|
| `0_link_data.sh` | links the files that are the same everywhere (initial conditions, deposition) and the executable; writes the summary | `IC_DIR`, `DEPOSITION_DIR`, `DATASETS`, `EXE` | `model/INPUT/*.nc`, `model/mom6`, `experiment.txt` |
| `1_make_grid.sh` | builds the grid with FRE-NCtools | `LAT`, `LON`, `DEPTH` | `model/INPUT/grids/<STATION>/` (+ one `.log` per program) |
| `2_make_cbed.py` | copies the wet column of a regional CBED solution nearest to `LAT/LON` into every cell | `CBED_IC` | `model/INPUT/cbed/<STATION>/generic_CBED.res.nc`, `build.log`, `source.txt` |
| `2b_make_glorys.py` | copies the nearest ocean cell of the regional GLORYS state into each cell (the regional file has no lon/lat, so MOM6 cannot interpolate it) | `IC_DIR`, `YEAR0` | `model/INPUT/glorys/<STATION>/glorys_ic_station.nc`, `build.log`, `source.txt` |
| `2c_make_bgc.py` | cuts the regional COBALT tracer state to the station with a finite `_FillValue` (a NaN fill makes MOM6 treat every point as missing) | `IC_DIR` | `model/INPUT/bgc/<STATION>/bgc_ic_station.nc`, `build.log`, `source.txt` |
| `2d_make_kelp.py` | the kelp forcing that COBALT reads through data_override: a detritus source into the bottom layer and/or a nutrient sink in chosen layers, the same in every cell, on a time axis over the run years. Also writes the kelp switches from `kelp.toml` into `model/COBALT_input` and `model/input.nml.base`, and removes the file of a disabled case | `STATION`, `DEPTH`, `MODE`, `YEAR0/1`, `kelp.toml`, the step 1 grid | `model/INPUT/kelp/<STATION>/mask_addition.nc`, `mask_e_juptake.nc`, `build.log`; the switch lines in `model/COBALT_input`, `model/input.nml.base` |
| `2e_make_kelp_ic.py` | only with the kelp source and `CBED=on`: a copy of the CBED state with the kelp pools CBED reads then (`cbed_om1/2/3_kelp`, zeros laid out like `cbed_om1..3`); the step 2/5 file is not modified. In any other setting it makes nothing and deletes a leftover copy | `STATION`, `CBED`, `kelp.toml`, the step 2 (or 5) state | `model/INPUT/cbed/<STATION>/generic_CBED.res.kelp.nc`, + a line in `build.log` |
| `3_make_sponge.py` | monthly means at the station → nudging files | `MODE`, `YEAR0/1`, `SPONGE_TAU`, `GLORYS_DIR`, `COBALT_DIR` | `model/INPUT/sponge/<STATION>/sponge_ts.nc`, `sponge_bgc.nc`, `sponge_damping.nc`, `build.log`, `build.txt` |
| `4_make_jpoc.py` | mean POC flux for the biot_bioi build | `COBALT_DIR`, `YEAR0` | `model/INPUT/cbed/<STATION>/fntot_btm_mean.nc` |
| `5_spinup_cbed.py` | optional, after a run: the CBED state in equilibrium with this column's forcing (offline Newton–Krylov, no first guess, one cell copied to all 16, about 5 min); replaces the step 2 state, which is kept as `generic_CBED.res.from_step2.nc`. Needs cbed_R2py; see "Step 5" below. Rerun step 2e after it if the kelp CBED state is used | `CBED_FORCING_RUN`, `CBED_TOOLS`, `DEPTH`, `cbed_spinup.toml` | `model/INPUT/cbed/<STATION>/generic_CBED.res.nc`, `build.log`, `source.txt` |
| `run.sh` | runs the segments in `model/`, `SEGS_PER_JOB` per job, then submits the next job. Checks first that the kelp files and the CBED state the switches need are there | `MODE`, `YEAR0/1`, `NSEG`, `SEGS_PER_JOB`, `ERA5_DIR`, `CBED`, the switches in `model/COBALT_input` | `model/history/<seg>/`, `model/RESTART_<seg>/` |

**Jobs.** Each job runs at most `SEGS_PER_JOB` new segments (default 10; a segment takes roughly 35–50 min on one core, and the limit in `run.sh` is 8 h). If segments remain, it submits the next job under the same name, until all are done. A failed segment stops the chain; fix the problem and `sbatch` again, which continues after the last finished segment. If segments take about 50 min or more, 10 do not fit in 8 h: use `SEGS_PER_JOB=9`. To run everything in one long job instead, set `SEGS_PER_JOB` to `NSEG` and submit with a longer limit, e.g. `sbatch -J name --time=1-12:00:00 run.sh`.

## Adapting to your machine

The paths in `config.sh`, the job header of `run.sh` and `model/env.sh` are those of the machine this template was built on. Edit them before step 0. "Checked by" says which step stops with a message when a file is missing; a step that is not listed fails only when the model or a script opens the file.

| setting | what it points to | what it must contain | checked by |
|---|---|---|---|
| `pixi shell --manifest-path` | the repository clone | `pixi.toml`, with `pixi install` and `pixi run install-fre-nctools` done | step 1 fails if `make_hgrid` is not found |
| `EXE` (`config.sh`) | your MOM6SIS2 executable | the sinksource build (kelp), or the biot_bioi build (then step 4) | step 0 |
| `CBED_IC` | a regional CBED solution | the CBED state that step 2 takes the nearest wet column from | step 2, when it opens the file |
| `IC_DIR` | initial states and the regional grid | `glorys_ic_<YEAR0>-01-01.nc` (step 0 links the 2018 file), `bgc_woa_esper_ics_1993_2023-04_update2.nc`, `vgrid_75_2m.nc`, `diag_dz.nc`, `ocean_hgrid.nc`, `ocean_topog.nc` | step 0 (its links), steps 2b, 2c |
| `DATASETS` | other model inputs | `seawifs-clim-1997-2010.1440x1080.v20180328.nc`, `geothermal_davies2013_v1.nc`, `diag_rho2.nc` | step 0 |
| `DEPOSITION_DIR` | atmospheric deposition | `esm4_{dry,wet}{fe,dust,noy,nh4}_climo_1993-2014.nc` | step 0 |
| `GLORYS_DIR` | monthly GLORYS means (T, S nudging) | `<year>-<month>.nc` for every month of the run years | step 3 |
| `COBALT_DIR` | monthly means of a regional COBALT run (BGC nudging) | `*.cobalt_tracers_<year>_<month>.nc` for every month of the run years; `*.cobalt_btm_<YEAR0>_*.nc` for step 4 | steps 3, 4 |
| `ERA5_DIR` | atmospheric forcing | `ERA5_<var>_<year>_padded.nc` for every run year | `run.sh`, before each segment |
| `CBED_FORCING_RUN`, `CBED_TOOLS` | step 5 only | see [Step 5](#step-5-a-cbed-state-in-equilibrium-with-this-column-optional) | step 5 |
| `#SBATCH` lines of `run.sh` | Slurm: 1 node, 1 task, 8 h, partition `short`, `--constrain=ib,cascadelake` | the partition, constraint and time limit of your cluster | not checked |
| `model/env.sh` | the Intel 2025.0.4 modules, the library paths of the build, UCX/OpenMPI settings for Mellanox (mlx5) cards | the environment your `EXE` was built with; `run.sh` starts the model with `mpiexec -np 1 ./mom6` | not checked: the model fails to start |

Without Slurm, set `SEGS_PER_JOB` to `NSEG` and run `bash run.sh`: all segments then run in one go, and `sbatch` is never called.

## True 1D

All 16 cells of the 4 × 4 are the same point. `LAT` and `LON` in `config.sh` (the box centre) are also the source: steps 2, 2b, 2c and 3 copy the regional column nearest to them (NWA25 i=300, j=331, 156.3 m) into every cell. `DEPTH` is that column's depth, and the `por` line of `model/data_table` holds its porosity (the `porosity_final.nc` value nearest to that point). For another column, change `LAT`, `LON`, `DEPTH` and that value.

## CBED on or off

`CBED` in `config.sh` (`on` or `off`) switches the CBED sediment model. `run.sh` writes it into `do_cbed` of `model/input.nml.base` (the `@DO_CBED@` placeholder) for every segment. Do not set `do_cbed` by hand.

| | `CBED=on` | `CBED=off` |
|---|---|---|
| bottom fluxes | from CBED | from COBALT's own sediment scheme |
| CBED start state (`model/INPUT/generic_CBED.res.nc`) | linked by `run.sh`: the step 2/5 state, or the kelp copy from step 2e with the kelp source on | not linked |
| steps 2 and 5 | needed (2) / optional (5) | not needed; step 5 stops |
| end-of-segment check in `run.sh` | `RESTART/generic_CBED.res.nc` | `RESTART/MOM.res.nc` |
| CBED diagnostics in `model/diag_table` | written | not registered: FMS writes a warning for each and goes on |

The kelp source and sink work in both settings: with `CBED=off`, COBALT adds the kelp detritus to the bottom carbon rain of its own sediment scheme.

## Kelp

The sinksource executable can add kelp sources and sinks, read through FMS data_override (the kelp lines at the end of `model/data_table`):

| case | switch in `model/COBALT_input` | file | what COBALT does |
|---|---|---|---|
| source | `do_external_source` | `mask_addition.nc` | adds N detritus (and P, Fe from the same field) to the bottom layer: `ndet_addition` × 1e-4 = mol N m-2 s-1 |
| sink | `do_external_sink` | `mask_e_juptake.nc` | removes NO3 (and PO4, Fe) in the masked layers, capped by what is there: `e_juptake_no3` × 1e-6 = mol N kg-1 s-1 |

- **Settings.** The rate, the active windows and the time step of each case are in `kelp.toml`. For the sink, `depth` is a `[top, bottom]` range of nominal layer centres (from `vgrid_75_2m.nc`) above `DEPTH`. The forcing is the same in all 16 cells. The time axis runs from `YEAR0` to the last run year + 1; in `repeat` mode every segment replays `YEAR0`'s windows. For a time series, a map or a depth profile instead, see [Your own kelp forcing](#your-own-kelp-forcing-bypassing-the-defaults-of-step-2d).
- **Switches: set them in `kelp.toml` only.** `[source] enabled` and `[sink] enabled` are the switches. Step 2d writes them into `do_external_source` / `do_external_sink` of `model/COBALT_input` (the file COBALT reads them from) and of `model/input.nml.base` (`&generic_COBALT_nml`, read but not used), and logs it in `kelp/<STATION>/build.log`. Do not edit those lines by hand. Step 2d also deletes the file and link of a disabled case. Before the first segment, `run.sh` stops if a switch is on and its file is missing.
- **Kelp pools.** CBED has the kelp pools `cbed_om1/2/3_kelp` only with the source on **and** `CBED=on`; it then reads them from its initial state even on a cold start, and stops if they are missing. Step 2e makes them as zeros, in a copy of the step 2/5 state:

  | | `CBED=on` | `CBED=off` |
  |---|---|---|
  | **source on** | 2e writes `generic_CBED.res.kelp.nc`; `run.sh` links it and stops if it is missing or older than `generic_CBED.res.nc` | no pools; the kelp detritus joins COBALT's own bottom rain |
  | **source off** | no pools; 2e deletes any leftover kelp copy | no pools |

  COBALT's `ndet_kelp` starts at zero through `ndet_kelp_requires_restart = f` in `model/field_table`.
- **Rerun steps 2d and 2e** after changing `kelp.toml`, `YEAR0/1`, `MODE` or `CBED`, and step 2e after steps 2 or 5.
- **Diagnostics.** `model/diag_table*` keeps the kelp lines of CBED (`cbed_om1/2/3_kelp_conc`, `cbed_burial_om_kelp`) in every setting. Without the source (or with `CBED=off`) these fields are not registered, and FMS writes a warning for each in `model.err`; the run is not affected. There is no need to edit `diag_table` when the switches change.
- **The default rates are stress-test values**, not realistic kelp fluxes. The source puts 1.0 × 1e-4 = 1e-4 mol N m-2 s-1 into the bottom layer for 8 days (3–10 Jan), about 70 mol N m-2 in total. The data_table scales of the source (`ndet_addition` 1e-4, `pdet_addition` 1e-7, `fedet_addition` 1e-11) read the same field, so change them together to keep P:N and Fe:N, or change `rate` in `kelp.toml`. The sink takes 1e-6 mol N kg-1 s-1 (about 89 mol N m-3 per day: × 86400 s × 1025 kg m-3) from every layer in 0–20 m over Apr–Jun, capped by the NO3 there, so it empties those layers of NO3 within a time step. A kelp-like uptake of a few mmol N m-3 per day is a rate of about 1e-5 to 1e-4 in `kelp.toml`. Set `rate` and `active` in `kelp.toml` for a realistic case.

### Your own kelp forcing (bypassing the defaults of step 2d)

Step 2d writes one simple forcing per case: a constant `rate`, switched on inside the `active` windows, the same in all 16 cells and, for the sink, in all the layers of `depth`. The model is not limited to that. COBALT reads every kelp field through FMS data_override at every time step, interpolating linearly in time between the records of the file, so a file can hold any time series, a different value in each cell, and, for the sink, any depth profile.

**What the model reads** (the kelp lines of `model/data_table`; rates are before the data_table scale):

| data_table field | file variable now | dimensions | what it is |
|---|---|---|---|
| `ndet_addition` | `ndet_addition` | (time, y, x) | N detritus flux into the bottom layer; × 1e-4 = mol N m-2 s-1 |
| `pdet_addition`, `fedet_addition` | `ndet_addition` (scales 1e-7, 1e-11) | (time, y, x) | P and Fe fluxes; the same variable as N, so P:N and Fe:N are fixed |
| `mask_addition_t` | `mask_addition_t` | (z, y, x) | weight multiplied into the source; only its top level is used, as a 2-D map |
| `e_juptake_no3` | `e_juptake_no3` | (time, z, y, x) | NO3 uptake rate; × 1e-6 = mol N kg-1 s-1, capped each step by the NO3 there |
| `e_juptake_po4`, `e_juptake_fed` | `e_juptake_no3` (scales 1e-5, 1e-9) | (time, z, y, x) | PO4 and Fe uptake, the same variable as NO3 |
| `mask_e_juptake` | `mask_e_juptake` | (z, y, x) | weight multiplied into the sink, per cell |

**Two ways to use your own file.** In both, keep the switch on in `kelp.toml` and run step 2d once: it writes the switches into `COBALT_input`, and `run.sh` checks that `model/INPUT/mask_addition.nc` or `mask_e_juptake.nc` exists.

1. **Replace the link.** After step 2d, point the link to your file, for example `ln -sf /path/to/my_source.nc model/INPUT/mask_addition.nc`. Step 2d removes and rewrites this link every time it runs with the case enabled, so link your file again after each rerun of step 2d.
2. **Change `model/data_table`.** Put your file name in the file column of the kelp lines (for example `./INPUT/my_source.nc`), and the variable names in the field-in-file column. Step 2d does not touch this file, so your setting survives reruns. The default file that step 2d writes is still there but no longer read. `run.sh` checks only the default name; if your file is missing, FMS stops when the model starts. This is also the way to give P and Fe (or PO4 and Fe) their own variables, and so their own ratios to N, instead of the fixed scales.

**What your file must have** (the files of step 2d are examples: `ncdump -h model/INPUT/kelp/<STATION>/mask_addition.nc`):

- **The model grid.** The kelp lines use the interpolation `none`, so the file is not regridded: x, y are the 4 × 4 cell centres of `ocean_hgrid.nc`, and z is the 75 layers of `vgrid_75_2m.nc`, as in the files of step 2d. For a file on another grid, use `bilinear` in the interpolation column.
- **A time axis that covers the run.** The model stops if its clock leaves the file's time axis. In `repeat` mode the clock goes back to Jan 1 of `YEAR0` at every segment, so the axis must cover `YEAR0`-01-01 to `YEAR0`+1-01-01. In `sequential` mode it must cover every run year. Use a `units` and `calendar` attribute on time, as step 2d does (`days since 1993-01-01`, `gregorian`), and an unlimited time dimension.
- **Format and units.** NETCDF3_CLASSIC (what step 2d writes), with the rates before the data_table scale, or change the scale to match your units. A time step no coarser than the changes you want to resolve: between records the value is a linear ramp.
- **True 1D.** Steps 2–3 make the 16 cells the same column. A file with different values per cell makes them differ; give all cells the same values to keep the run 1D.

**Example scripts (`examples/`).** Two scripts write such files, one for each method. They read `STATION`, `MODE` and `YEAR0/1` from `config.sh`, take the grid from the file of step 2d, write a daily time axis that covers the run (`repeat`: `YEAR0`; `sequential`: `YEAR0 … YEAR1`, the pattern repeated every year), and give all 16 cells the same values. Run them from the experiment folder, after step 2d with the case enabled; the settings are constants at the top of each script.

| script | method | forcing | then |
|---|---|---|---|
| `examples/make_my_source.py` | 1, replace the link | three storm-like pulses of detritus (Gaussian in time; 15 Jan, 1 Mar, 20 Oct; peaks 0.3, 1.0, 0.5 × 1e-4 mol N m-2 s-1) on a background of 0.02, about 234 mol N m-2 per year; writes `forcing/my_source.nc` | `ln -sf "$PWD/forcing/my_source.nc" model/INPUT/mask_addition.nc`, again after every step 2d |
| `examples/make_my_sink.py` | 2, change `model/data_table` | a growing season (sin², 1 Mar – 30 Sep) times a depth profile (e-folding 7 m, layers above 20 m); surface peak 1e-4 × 1e-6 = 1e-10 mol N kg-1 s-1, about 9 mmol N m-3 per day; writes `model/INPUT/my_sink.nc` | once: `sed -i 's\|"./INPUT/mask_e_juptake.nc"\|"./INPUT/my_sink.nc"      \|' model/data_table` |

```bash
python3 2d_make_kelp.py                    # with [source] enabled = true
python3 examples/make_my_source.py
ln -sf "$PWD/forcing/my_source.nc" model/INPUT/mask_addition.nc
```

> [!note]- Not implemented: step 2d reading a series from kelp.toml
> A design note, not an option. To keep everything in `kelp.toml`, step 2d could read a series in place of `rate` and `active`: for example `series = "kelp_source.csv"` (columns `date,rate`), read with `pandas.read_csv(..., parse_dates=["date"])`, interpolated onto the time axis (`.set_index("date")["rate"].reindex(times).interpolate("time")`) and used in place of `case["rate"] * time_signal(...)` in `source_dataset` / `sink_dataset`, with a check that the series covers the axis.

## Starting from a spun-up column

Copy the last `RESTART_segNN` of an earlier run to a folder, set `IC_MODE=restart` and `IC_RESTART=<that folder>`. The CBED state still comes from `model/INPUT/cbed/<STATION>/` (step 2, or step 5 run before the restart). `IC_MODE=cold` (default) starts from the GLORYS and WOA/ESPER files.

## Step 5: a CBED state in equilibrium with this column (optional)

**Why.** Step 2 copies a regional CBED solution that was spun up under the regional bottom forcing (other POC flux, O2, temperature and depth). The 1D column delivers a different forcing, so CBED drifts for centuries. Step 5 spins CBED up under the forcing this column produces itself. It needs a first run, so it comes after `run.sh`, and the result is used by the next run.

Two settings in `config.sh` point to what step 5 needs. Both are empty by default, and only step 5 reads them.

| setting | what it is | what to put |
|---|---|---|
| `CBED_FORCING_RUN` | one year of **output of this experiment**: the forcing that step 5 turns into a periodic (repeat-year) forcing | the folder of one finished segment: `model/history/seg10` (`repeat` mode) or `model/history/2018` (`sequential`). A path relative to the experiment folder works, because the steps run from there. If you moved the first run aside, point to it there, e.g. `model/case_origIC/history/seg10` |
| `CBED_TOOLS` | the folder of **cbed_R2py**, an independent package (python, R, rpy2 and `cbed2py`) that holds the CBED solver. It is not installed by this repository's `pixi.toml` | the path of your clone of [cbed_R2py](https://github.com/dksasaki/cbed_R2py/tree/dev_new_methods), branch `dev_new_methods`, with its own pixi environment installed (`pixi install`, then `pixi run setup-r` for the R packages; see its README) |

**What `CBED_FORCING_RUN` must contain.** Exactly one file of each of these patterns, each from one year of the run (12 monthly records in the first two):

| file | content used |
|---|---|
| `*.ocean_cobalt_btm.nc` | monthly bottom fluxes, O2, NO3, DIC, alkalinity, temperature |
| `*.ocean_cobalt_tracers_month_z.nc` | monthly NH4, of which the bottom value is taken |
| `*.ocean_daily.nc` | daily salinity, of which the bottom value is taken |
| `*.ocean_cbed_day.nc` | porosity as the model reads it |

A segment folder in `model/history/` holds one year, which is what is needed. The default `model/diag_table` (`diag_table_no_daily`) writes all four files. **`diag_table_with_daily` does not write `ocean_cbed_day`**, so a run made with it cannot be used for step 5.

**What `CBED_TOOLS` must contain.** The pixi environment `.pixi/` of cbed_R2py (python, R, rpy2, `cbed2py`) and `scripts/cbed_wrapper.py`. Step 5 imports `cbed_wrapper` and uses it for the point setup (forcing, sinking velocity, porosity, organic-matter fractions), so the solver is the same as for the regional solution. The settings of the solver are in `cbed_spinup.toml`, a copy of the `[cbed]` part of cbed_R2py's `config.toml`, so this experiment keeps its own settings. Only `method = "newton_krylov"` is supported by step 5.

**Run it** from the experiment folder, on a compute node (about 5 min, for one cell, which is then copied into all 16). It needs no `PATH` or `PYTHONPATH` set by hand: it puts `$CBED_TOOLS/scripts` on its import path and starts itself again with the python of the cbed_R2py environment (`$CBED_TOOLS/.pixi/envs/default/bin`), which is where rpy2 finds R. It stops with a message if `CBED_TOOLS` is empty or has no `.pixi` environment.

```bash
python3 5_spinup_cbed.py        # any python; reads CBED_FORCING_RUN and CBED_TOOLS from config.sh
```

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

# --- with the kelp source on: the kelp CBED state is now older than the new state, and run.sh stops
python3 2e_make_kelp_ic.py      # with the source off it does nothing

# --- run 2: starts from the step 5 CBED state
sbatch -J $(basename $PWD) run.sh
```

**Result.** `model/INPUT/cbed/<STATION>/generic_CBED.res.nc` is replaced. The step 2 state is kept once as `generic_CBED.res.from_step2.nc`. `build.log` reports whether the Newton–Krylov iteration converged. Check that line before the next run. The step 2 state came from a regional solution; a first run with it drifts while CBED adjusts, which is why step 5 exists.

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
| `model/data_table` | **kelp**: the last block (see "Kelp"). **porosity**: the `por` line is a constant (true 1D). **biot_bioi executable**: uncomment the `cbed_jpoc_mean` line (and run step 4); without it the biot_bioi executable stops, and the sinksource executable ignores the line. CO2 is a constant 360 ppm here |
| `model/diag_table` | output. `diag_table_no_daily` (default) or `diag_table_with_daily`: `ln -sf diag_table_with_daily model/diag_table` |
| `model/input.nml.base` | the namelist. `run.sh` fills in the `@...@` placeholders for each segment and writes `model/input.nml` |
| `model/MOM_input`, `model/SIS_*`, `model/field_table` | the physics and BGC setup, shared with the other station templates |

## Installing the tools (pixi)

Steps 1–4 need python (numpy, xarray, dask, netCDF4, cftime) and the FRE-NCtools programs. The repository clone installs both, once: `pixi install && pixi run install-fre-nctools` in the clone (see its README).

All experiments use that one installation, wherever their folder is. `pixi shell --manifest-path /path/to/clone/pixi.toml`, run in the experiment folder, starts a shell with the clone's python and `opt/fre-nctools/bin` on PATH; it installs nothing in the experiment folder. Leave it with `exit` before `sbatch`, so that the job does not inherit its PATH. For one command without a shell: `pixi run --manifest-path /path/to/clone/pixi.toml python3 3_make_sponge.py`.

What does not use this environment: the model (`run.sh`) uses `model/env.sh`, and step 5 uses its own environment, the pixi env in `CBED_TOOLS`.

## Limits

- `COBALT_DIR` (202611_nocbed) has monthly means for 2018-01 to 2021-02, and GLORYS ends in 2019. Step 3 needs every month of the run years, so `sequential` runs stay within 2018–2019. `repeat` mode only needs `YEAR0` (2018 here, as in `config.sh`).
- Forcing is ERA5 (`ERA5_DIR`, 1993–2025); `run.sh` links the year being run. GLORYS monthly means exist for 1993–2019.

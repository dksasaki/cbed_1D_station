# Single-column MOM6 + SIS2 + COBALT + CBED at a station

A template and a set of numbered scripts to run the coupled MOM6 + SIS2 + COBALT + CBED model as a single water column at one station, with optional kelp sources and sinks. The scripts build the model's inputs (grid, initial states, nudging files, kelp forcing) from regional data sets; a second, optional pass replaces the CBED state with one that matches the column's own forcing. It needs your own MOM6-SIS2-COBALT-CBED executable (the sinksource build, for kelp) and the input data listed in `config.sh`; it produces the model's history and restart files.

> **Note.** This setup was built and run on a private HPC system. It does **not** include instructions to compile the MOM6-SIS2-COBALT-CBED executable: you need your own build (`EXE` in `config.sh`). Several configuration files hold paths, modules and job settings of that system: **edit them before running anything**, see [Configuration files to edit](#configuration-files-to-edit).

## Contents

1. [Get the code](#1-get-the-code)
2. [Install the tools](#2-install-the-tools-once-per-clone): [2.1 CBED solver, for step 5 only](#21-step-5-only-install-the-cbed-solver-separately)
3. [Make an experiment](#3-make-an-experiment)
4. [Configuration files to edit](#configuration-files-to-edit)

```
./
├── README.md
├── pixi.toml, pixi.lock      the tools for the preparation steps (python, nco, FRE-NCtools build)
├── install_fre_nctools.sh    builds FRE-NCtools into opt/  (pixi run install-fre-nctools)
├── .pixi/, opt/              the installed tools (not in git)
├── station_1d_simple/        the template: copy it to make an experiment. See its README.
├── legacy/                   the earlier template, kept for reference
└── make_experiments.sh       sets up several experiments at once; written for the legacy template, not for station_1d_simple
```

## 1. Get the code

```bash
git clone https://github.com/dksasaki/cbed_1D_station.git
cd cbed_1D_station
git checkout exp/NEUS25_kelp    # the branch with the kelp steps (2d, 2e)
```

## 2. Install the tools (once per clone)

Install [pixi](https://pixi.prefix.dev/latest/installation/), then, in this folder:

```bash
pixi install                    # python, nco, netCDF, compilers -> .pixi/
pixi run install-fre-nctools    # clones and builds FRE-NCtools  -> opt/fre-nctools/bin/
```

`install_fre_nctools.sh` does the build: it clones [FRE-NCtools](https://github.com/NOAA-GFDL/FRE-NCtools) into `opt/FRE-NCtools-src/`, then runs `autoreconf`, `configure`, `make` and `make install` with the compilers and netCDF from `.pixi/`. Run it through `pixi run`, not directly: it needs the compilers and `PIXI_PROJECT_ROOT` that pixi sets. It needs internet access (some clusters block it on compute nodes; use a login node). All experiments share this one installation: in an experiment folder, `pixi shell --manifest-path /path/to/clone/pixi.toml` puts its python and FRE-NCtools on PATH (leave it with `exit` before `sbatch`).

### 2.1 Step 5 only: install the CBED solver separately

Steps 0 to 4 and the model run do not need it. Only step 5 (the second run, see the "Step 5" section of the [experiment README](station_1d_simple/README.md)) does: it uses the CBED solver of [cbed_R2py](https://github.com/dksasaki/cbed_R2py/tree/dev_new_methods) (branch `dev_new_methods`). It is not installed by this repository's pixi: **install it separately**.

Install it once, in its own folder outside this clone, following its README:

```bash
git clone <url of cbed_R2py>
cd cbed_R2py
git checkout dev_new_methods
pixi install
pixi run setup-r                # R packages ReacTran and marelac, from CRAN
```

Then set `CBED_TOOLS` in `config.sh` to that folder. Nothing has to be activated by hand: `5_spinup_cbed.py` starts itself with the python of that environment. The commands were taken from the README of cbed_R2py on that branch; the install was not run for this README.

## 3. Make an experiment

```bash
cp -r station_1d_simple /path/to/my_experiment
```

In the copy, edit the configuration files listed below, then follow [station_1d_simple/README.md](station_1d_simple/README.md).

```mermaid
flowchart TD
    subgraph R1["Run 1: prepare and run with the regional CBED state"]
        direction TB
        A["cp -r station_1d_simple my_experiment<br>edit config.sh, pixi shell"] --> C["0_link_data.sh<br>global inputs, executable"]
        C --> D["1_make_grid.sh<br>station grid"]
        D --> E["2_make_cbed.py, 2b_make_glorys.py, 2c_make_bgc.py<br>initial states: CBED, T/S, BGC"]
        E --> K1["2d_make_kelp.py, 2e_make_kelp_ic.py<br>kelp forcing and pools (optional)"]
        K1 --> F["3_make_sponge.py<br>nudging files"]
        F --> G["4_make_jpoc.py<br>only for the biot_bioi executable"]
        G --> H["sbatch run.sh<br>model/history/seg01 ... seg10"]
    end
    subgraph R2["Run 2: rerun with the CBED state of this column"]
        direction TB
        K["move run 1 aside: model/case_origIC<br>set CBED_FORCING_RUN, CBED_TOOLS"] --> I["5_spinup_cbed.py<br>needs cbed_R2py, about 5 min"]
        I --> I2["2e_make_kelp_ic.py again<br>if the kelp source is on"]
        I2 --> J["sbatch run.sh<br>new model/history, same inputs"]
    end
    H -- "last year of run 1 is the forcing" --> K
```

Run 1 needs steps 0 to 4 once. Run 2 repeats only step 5 (and 2e) and the run: the grid, the initial states of T, S and BGC, the kelp forcing and the nudging files are reused, and step 5 replaces the CBED state (step 2's file is kept as `generic_CBED.res.from_step2.nc`).

The model run (`run.sh`) does not use the pixi tools. It loads the compilers and libraries the executable was built with, from `model/env.sh`, which is specific to the cluster.

## Configuration files to edit

All of them are plain text files in the experiment copy. Nothing generates them, and the values in git are those of the system this setup was built on.

**For your system (always):** the "Adapting to your machine" table of [station_1d_simple/README.md](station_1d_simple/README.md#adapting-to-your-machine) gives, for each setting, what it must contain and which step checks it.

| file | what to change |
|---|---|
| `config.sh` | `EXE` (your MOM6SIS2 build); the input data paths `CBED_IC`, `IC_DIR`, `DATASETS`, `DEPOSITION_DIR`, `GLORYS_DIR`, `COBALT_DIR`, `ERA5_DIR` |
| `model/env.sh` | the modules and library paths (compilers, MPI, netCDF) your executable was built with, and the MPI/UCX settings of your cluster |
| `run.sh` | the `#SBATCH` lines at the top (partition, constraint, time limit) for your scheduler. The script is written for Slurm: without it, set `SEGS_PER_JOB` to `NSEG` and run `bash run.sh` |

**For your station:**

| file | what to change |
|---|---|
| `config.sh` | `STATION`, `LAT`, `LON` and `DEPTH` (the depth of the regional column nearest to `LAT`/`LON`) |
| `model/data_table` | the `por` line: the CBED porosity of that column (the `porosity_final.nc` value nearest to it) |

**For your run (as needed):**

| file | what to change |
|---|---|
| `config.sh` | `MODE`, `YEAR0`/`YEAR1`, `NSEG`, `IC_MODE`/`IC_RESTART`, `SEGS_PER_JOB`, `SPONGE_TAU`, `CBED` (`on`/`off`, the CBED sediment model); for step 5 only, `CBED_FORCING_RUN` and `CBED_TOOLS` (the cbed_R2py clone, installed as in 2.1) |
| `model/MOM_override` | nudging on/off (the block at the end) |
| `model/diag_table` | the output (a link to `diag_table_no_daily` or `diag_table_with_daily`) |
| `cbed_spinup.toml` | settings of the optional CBED spin-up (step 5) |
| `kelp.toml` | the kelp switches and forcing (steps 2d, 2e): source and sink on/off, rates, active windows, sink depth range. Step 2d writes the switches into `model/COBALT_input` and `model/input.nml.base`: do not edit them there. The default rates are stress-test values |

[station_1d_simple/README.md](station_1d_simple/README.md) explains each setting where it is used.

## Disclaimer
The instructions, and parts of the code used for submission were written with Claude (Anthropic).

These experiments were originally created based on [Jessica Luo's OM5.single_column.COBALT.station](https://github.com/jessluo/CEFI-regional-MOM6/tree/add-relocatable-single-column-station/exps/OM4.single_column.COBALT.station) and [MOM6-COBALT-NEUS25](https://github.com/dksasaki/MOM6_COBALT_NEUS25)

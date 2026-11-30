# Single-column MOM6 + SIS2 + COBALT + CBED at a station

A template and a set of numbered scripts to run the coupled MOM6 + SIS2 + COBALT + CBED model as a single water column at one station. The scripts build the model's inputs (grid, initial states, nudging files) from regional data sets; a second, optional pass replaces the CBED state with one that matches the column's own forcing. It needs your own MOM6-SIS2-COBALT-CBED executable and the input data listed in `config.sh`; it produces the model's history and restart files.

> **Note.** This setup was built and run on a private HPC system. It does **not** include instructions to compile the MOM6-SIS2-COBALT-CBED executable: you need your own build (`EXE` in `config.sh`). The paths in `config.sh` (executable, input data), the modules and libraries in `model/env.sh` and the Slurm settings in `run.sh` are those of that system, and must be changed for yours (see 4).

## Contents

1. [Get the code](#1-get-the-code)
2. [Install the tools](#2-install-the-tools-once-per-clone): [2.1 CBED solver, for step 5 only](#21-step-5-only-install-the-cbed-solver-separately)
3. [How it is used](#3-how-it-is-used)
4. [Adapting to your machine](#4-adapting-to-your-machine)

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
```

## 2. Install the tools (once per clone)

Install [pixi](https://pixi.prefix.dev/latest/installation/), then, in this folder:

```bash
pixi install                    # python, nco, netCDF, compilers -> .pixi/
pixi run install-fre-nctools    # clones and builds FRE-NCtools  -> opt/fre-nctools/bin/
```

Run the build through `pixi run`, not as `bash install_fre_nctools.sh`: the script needs the compilers and `PIXI_PROJECT_ROOT` that pixi sets. It needs internet access to clone [FRE-NCtools](https://github.com/NOAA-GFDL/FRE-NCtools) into `opt/FRE-NCtools-src/` (some clusters block this on compute nodes; use a login node), then runs `autoreconf`, `configure`, `make -j 4` and `make install` with the compilers and netCDF from `.pixi/`. A second run reuses the existing clone. All experiments share this one installation.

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

## 3. How it is used

**One experiment = one copy of `station_1d_simple/`.** The template is never run in place. You copy it, edit one file (`config.sh`), run numbered scripts that build the model's inputs, and submit the run. Every script is run from the experiment folder, and everything the model reads and writes is in its `model/` subfolder.

```mermaid
flowchart TD
    subgraph R1["Run 1: prepare and run with the regional CBED state"]
        direction TB
        A["cp -r station_1d_simple my_experiment<br>edit config.sh, source config.sh"] --> C["0_link_data.sh<br>global inputs, executable"]
        C --> D["1_make_grid.sh<br>station grid"]
        D --> E["2_make_cbed.py, 2b_make_glorys.py, 2c_make_bgc.py<br>initial states: CBED, T/S, BGC"]
        E --> F["3_make_sponge.py<br>nudging files"]
        F --> G["4_make_jpoc.py<br>only for the biot_bioi executable"]
        G --> H["sbatch run.sh<br>model/history/seg01 ... seg10"]
    end
    subgraph R2["Run 2: rerun with the CBED state of this column"]
        direction TB
        K["move run 1 aside: model/case_origIC<br>set CBED_FORCING_RUN, CBED_TOOLS"] --> I["5_spinup_cbed.py<br>needs cbed_R2py, about 5 min"]
        I --> J["sbatch run.sh<br>new model/history, same inputs"]
    end
    H -- "last year of run 1 is the forcing" --> K
```

Run 1 needs steps 0 to 4 once. Run 2 repeats only step 5 and the run: the grid, the initial states of T, S and BGC, and the nudging files are reused, and step 5 replaces the CBED state (step 2's file is kept as `generic_CBED.res.from_step2.nc`).

The commands, the settings of `config.sh`, what each step reads and writes, and how to run step 5 are in [station_1d_simple/README.md](station_1d_simple/README.md), which is copied into every experiment.

## 4. Adapting to your machine

| file | what is the author's | what to change |
|---|---|---|
| `station_1d_simple/config.sh` | `EXE`, `CBED_IC`, `IC_DIR`, `DATASETS`, `DEPOSITION_DIR`, `GLORYS_DIR`, `COBALT_DIR`, `ERA5_DIR` (absolute paths) | point each to your copy of the executable and the data (the "What you edit in config.sh" section of the experiment README) |
| `station_1d_simple/run.sh` | the `#SBATCH` lines (for example `--partition=short`) and `mpiexec -np 1 ./mom6` | your partition, time and memory limits; your MPI launcher. The script is written for Slurm: without it, the segment loop must be run by hand |
| `station_1d_simple/model/env.sh` | the modules and libraries the executable was built with. The model run does not use the pixi tools | the ones of your build |
| `station_1d_simple/config.sh`, `CBED_TOOLS` | a clone of cbed_R2py with its own pixi environment | your clone, installed as in 2.1 (step 5 only) |

## Disclaimer
The instructions, and parts of the code used for submission were written with Claude (Anthropic).

These experiments were originally created based on [Jessica Luo's OM5.single_column.COBALT.station](https://github.com/jessluo/CEFI-regional-MOM6/tree/add-relocatable-single-column-station/exps/OM4.single_column.COBALT.station) and [MOM6-COBALT-NEUS25](https://github.com/dksasaki/MOM6_COBALT_NEUS25)

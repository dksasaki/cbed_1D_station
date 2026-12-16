#!/bin/bash
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --time=08:00:00
#SBATCH --partition=short
#SBATCH --constrain=ib,cascadelake
#SBATCH --job-name=1d_cbed
#SBATCH --output=run_%j.out
#
# Run the experiment, from this directory:
#
#   sbatch -J $(basename $PWD) run.sh
#
# MODE=repeat      segments seg01..segNN, each simulating YEAR0; the ocean, ice,
#                  BGC and sediment state carries on, the clock goes back to Jan 1
# MODE=sequential  segments YEAR0..YEAR1, each simulating its own year
#
# Jobs, as done for the GofME experiments: each job runs at most SEGS_PER_JOB
# new segments (a segment takes ~35-45 min, so 10 fit in the 8-hour limit),
# then submits the next job under the same name, until all segments are done.
# Finished segments (RESTART_<segment> exists) are always skipped, so
# "sbatch run.sh" by hand also continues where the last job stopped.
# A failed segment stops the chain; nothing is resubmitted.
#
# The model runs inside model/ (its run directory). Output, also in model/:
#          history/<segment>/    diagnostics, ocean.stats, model.out/.err
#          RESTART_<segment>/    restart files at the end of the segment
#
set -e
# go to the experiment folder: the folder of this script, or, under sbatch (which runs
# a copy of the script from Slurm's spool folder), the folder it was submitted from
here="$(cd "$(dirname "$0")" && pwd)"
if [ -e "$here/config.sh" ]; then
    cd "$here"
else
    cd "$SLURM_SUBMIT_DIR"
fi
source config.sh
experiment_dir="$PWD"
experiment=$(basename "$PWD")

# from here on, work in the model's run directory
cd model
source env.sh

# CBED on/off (config.sh) and the kelp switches (written into COBALT_input by step 2d from kelp.toml)
case "$CBED" in
    on)  do_cbed=.true. ;;
    off) do_cbed=.false. ;;
    *)   echo "ERROR: CBED in config.sh must be on or off, not '$CBED'" >&2; exit 1 ;;
esac
switch() {   # the value (True/False) of a switch in COBALT_input
    sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\([A-Za-z.]*\).*/\1/p" COBALT_input
}
kelp_source=$(switch do_external_source)
kelp_sink=$(switch do_external_sink)
for v in "do_external_source=$kelp_source" "do_external_sink=$kelp_sink"; do
    case "${v#*=}" in
        True|False) ;;
        *) echo "ERROR: model/COBALT_input: ${v%%=*} is '${v#*=}', expected True or False: rerun python3 2d_make_kelp.py" >&2; exit 1 ;;
    esac
done
if [ "$kelp_source" = True ] && [ ! -e INPUT/mask_addition.nc ]; then
    echo "ERROR: the kelp source is on but model/INPUT/mask_addition.nc is missing: run python3 2d_make_kelp.py" >&2
    exit 1
fi
if [ "$kelp_sink" = True ] && [ ! -e INPUT/mask_e_juptake.nc ]; then
    echo "ERROR: the kelp sink is on but model/INPUT/mask_e_juptake.nc is missing: run python3 2d_make_kelp.py" >&2
    exit 1
fi
echo "=== CBED=$CBED, kelp source=$kelp_source, kelp sink=$kelp_sink"

if [ "$MODE" = repeat ]; then
    SEGMENTS=$(seq -f "seg%02g" 1 "$NSEG")
else
    SEGMENTS=$(seq "$YEAR0" "$YEAR1")
fi

previous=""
done_in_this_job=0
for segment in $SEGMENTS; do

    # 1. a finished segment is skipped
    if [ -d "RESTART_$segment" ]; then
        previous=$segment
        continue
    fi

    # 1b. this job has done its share: submit the next job (same name) and stop
    if [ "$done_in_this_job" -ge "$SEGS_PER_JOB" ]; then
        echo "=== $done_in_this_job segments done in this job; submitting the next job"
        cd "$experiment_dir"
        sbatch -J "$experiment" run.sh
        exit 0
    fi

    # 2. the year this segment simulates
    if [ "$MODE" = repeat ]; then
        year=$YEAR0
    else
        year=$segment
    fi
    echo "=== $segment (year $year) started $(date '+%F %T')"

    # 3. leftovers of an earlier, failed attempt are moved to failed/
    if [ -e "history/$segment" ] || [ -e RESTART ]; then
        keep="failed/${segment}_$(date +%Y%m%d_%H%M%S)"
        mkdir -p "$keep"
        if [ -e "history/$segment" ]; then mv "history/$segment" "$keep/"; fi
        if [ -e RESTART ]; then mv RESTART "$keep/"; fi
        echo "    earlier attempt moved to model/$keep"
    fi

    # 4. the atmospheric forcing of that year (ERA5, as in 202611_nocbed)
    for v in msl t2m sphum u10 v10 strd ssrd lp sf; do
        ln -sf "$(readlink -f "$ERA5_DIR/ERA5_${v}_${year}_padded.nc")" "INPUT/ERA5_$v.nc"
        if [ ! -e "INPUT/ERA5_$v.nc" ]; then
            echo "ERROR: no ERA5 forcing for $v in $year" >&2
            exit 1
        fi
    done

    # 5. the initial state
    #    remove the restart links of the previous segment (and a stale coupler.res,
    #    which would otherwise set the start date), then, with CBED on, link the cold-start
    #    CBED state: the step 2/5 state, or, with the kelp source on, its copy with the kelp
    #    pools from step 2e (CBED stops without them)
    find INPUT -maxdepth 1 -type l -lname '../RESTART_*' -delete
    rm -f INPUT/coupler.res INPUT/generic_CBED.res.nc
    if [ "$CBED" = on ]; then
        cbed_state=generic_CBED.res.nc
        if [ "$kelp_source" = True ]; then
            cbed_state=generic_CBED.res.kelp.nc
            if [ ! -e "INPUT/cbed/$STATION/$cbed_state" ]; then
                echo "ERROR: the kelp source and CBED are on but cbed/$STATION/$cbed_state is missing: run python3 2e_make_kelp_ic.py" >&2
                exit 1
            fi
            if [ "INPUT/cbed/$STATION/generic_CBED.res.nc" -nt "INPUT/cbed/$STATION/$cbed_state" ]; then
                echo "ERROR: cbed/$STATION/$cbed_state is older than generic_CBED.res.nc: rerun python3 2e_make_kelp_ic.py" >&2
                exit 1
            fi
        fi
        ln -sf "cbed/$STATION/$cbed_state" INPUT/generic_CBED.res.nc
        if [ -z "$previous" ]; then echo "    CBED starts from model/INPUT/cbed/$STATION/$cbed_state"; fi
    elif [ -z "$previous" ]; then
        echo "    CBED is off"
    fi
    if [ -z "$previous" ] && [ "$IC_MODE" = restart ]; then
        # start from a spun-up water column and ice (IC_RESTART, e.g. the last restart of a
        # spin-up); CBED from cbed/$STATION/ (steps 2/5), not the restart's own CBED state
        for f in "$IC_RESTART"/*; do
            if [ "$(basename "$f")" != generic_CBED.res.nc ]; then ln -sf "$(readlink -f "$f")" INPUT/; fi
        done
        start=r
        force_date=.true.                           # set the clock to YEAR0-01-01
    elif [ -z "$previous" ]; then
        start=n                                     # cold start
        force_date=.false.
    else
        (cd INPUT && ln -sf ../RESTART_$previous/* .)      # continue from the previous segment
        start=r
        if [ "$MODE" = repeat ]; then
            force_date=.true.                       # reset the clock to YEAR0-01-01
        else
            force_date=.false.
        fi
    fi

    # 6. the namelist of this segment: input.nml.base with its @...@ placeholders filled in
    mkdir -p "history/$segment" RESTART
    sed -e "s|@OUTPUT_DIR@|history/$segment/|g" \
        -e "s|@INPUT_FILENAME@|$start|g" \
        -e "s|@START_YEAR@|$year|" \
        -e "s|@FORCE_DATE@|$force_date|" \
        -e "s|@MONTHS@|12|" \
        -e "s|@DAYS@|0|" \
        -e "s|@DO_CBED@|$do_cbed|" \
        input.nml.base > input.nml

    # 7. run the model; a finished segment leaves the ocean restart (and, with CBED on, CBED's)
    mpiexec -np 1 ./mom6 > "history/$segment/model.out" 2> "history/$segment/model.err"
    if [ "$CBED" = on ]; then restart=generic_CBED.res.nc; else restart=MOM.res.nc; fi
    if [ ! -f "RESTART/$restart" ]; then
        echo "ERROR: $segment wrote no RESTART/$restart, see model/history/$segment/model.err" >&2
        exit 1
    fi

    # 8. keep the output of this segment
    for f in [0-9]*.nc; do
        if [ -e "$f" ]; then mv "$f" "history/$segment/"; fi
    done
    mv RESTART "RESTART_$segment"
    previous=$segment
    done_in_this_job=$((done_in_this_job + 1))
    echo "=== $segment finished $(date '+%F %T')"
done

echo "All segments done."

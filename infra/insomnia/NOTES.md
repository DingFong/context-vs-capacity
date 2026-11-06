# Insomnia notes

- Login: `ssh xd2179@insomnia.rcs.columbia.edu` (Columbia VPN required)
- Account: `edu`; QOS: `burst`, `burst_interac+`
- GPU jobs: `--partition=burst --account=edu --gres=gpu:1`
- `edu1`: CPU-only, 12h limit. `short`: 12h limit, accepted a test submission. `burst`: 14-day max
- Confirmed GPU: 1x RTX A6000 48 GB (CUDA 12.9). No A100 on the cluster, so timed runs go on GCP A100 80GB.

## Additional access verification

- `bk2833` (Oct 23, 2026): Successfully connected via Columbia VPN. Login node: `2402-login-001`. Confirmed `sinfo -o "%P %G" | sort -u` output matches the existing GPU partition listing.
- `ct3316` (Victor, Nov 5, 2026): Successfully logged in to Insomnia. Login node: `2402-login-002`. Confirmed `sinfo -o "%P %G" | sort -u` output matches the existing GPU partition listing, including `burst`. Created and entered working directory `/insomnia001/depts/edu/users/ct3316`. GPU allocation has not been tested.

## Output of: sinfo -o "%P %G" | sort -u

    5sigma1 gpu:h100:2
    5sigma1 (null)
    asenjo1 (null)
    astro1 (null)
    astro1_quarter (null)
    berkelbach1 (null)
    burst gpu:A6000:4
    burst gpu:A6000:8
    burst gpu:h100:2
    burst gpu:l40:2
    burst gpu:l40s:2
    burst gpu:R6000:8
    burst (null)
    bus-sch1 gpu:h100:2
    bus-sch1 gpu:R6000:8
    cboyce1 (null)
    ciesin1 (null)
    cklab1 (null)
    crislab1 (null)
    db1 (null)
    delmore_lab1 (null)
    dr_beast1 (null)
    e3b1 (null)
    edu1 (null)
    esma1 (null)
    exposomics1 (null)
    free (null)
    friesner1 gpu:l40s:2
    friesner1 (null)
    hill1 (null)
    hilsha1 (null)
    houlab1 gpu:h100:2
    ieor_lam1 (null)
    ieortang1 (null)
    iicd1 gpu:l40:2
    iicd1 (null)
    intelseed11 (null)
    intelseedfree1 (null)
    jalab1 (null)
    javitchlab1 (null)
    kumar_group1 (null)
    loulab1 (null)
    mathemalab1 (null)
    mcilvain1 (null)
    mmsci1 (null)
    morpheus1 gpu:h100:2
    morpheus1 (null)
    msph1 (null)
    myers1 (null)
    neuralctrl1 (null)
    nlp1 gpu:A6000:4
    ntar_lab1 (null)
    PARTITION GRES
    pas_lab1 gpu:l40:2
    pas_lab1 (null)
    pmg1 gpu:A6000:8
    pmg1 gpu:R6000:8
    pmg1 (null)
    qmech1 (null)
    rcs1 gpu:A6000:4
    rcs1 gpu:A6000:8
    rcs1 gpu:h100:2
    rcs1 gpu:l40:2
    rcs1 gpu:l40s:2
    rcs1 gpu:R6000:8
    rcs1 (null)
    schwabelab1 (null)
    short gpu:A6000:4
    short gpu:A6000:8
    short gpu:h100:2
    short gpu:l40:2
    short gpu:l40s:2
    short gpu:R6000:8
    short (null)
    sscc1 (null)
    tekle_smith1 (null)
    tepolelab1 gpu:l40s:2
    tepolelab1 (null)
    ueil1 (null)
    urbangroup1 gpu:l40s:2
    williams_lab1 (null)
    wulab1 (null)
    xulab1 gpu:l40:2
    zgroup1 gpu:A6000:4

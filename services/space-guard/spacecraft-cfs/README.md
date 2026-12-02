# Astra-1 flight computer — NASA cFS

The satellite's onboard software is [NASA core Flight System (cFS)](https://github.com/nasa/cFS),
the open-source flight-software framework used on real missions. This container
runs its public demo build, pinned to commit `52d6b2b`.

- **Commands in:** UDP `1234` (CI_LAB command ingest)
- **Telemetry out:** UDP `2234` (TO_LAB, after an OUTPUT_ENABLE command)
- **Apps loaded:** CFE core + CI_LAB, TO_LAB, CS, DS, FM, HK, HS, LC, MD, SC, SCH_LAB, SBN, SAMPLE_APP

## Running

cFS creates POSIX message queues deeper than Linux's default
`fs.mqueue.msg_max` of 10, so the container **must** run with that limit raised.
`docker-compose.yml` sets `sysctls: { fs.mqueue.msg_max: "256" }`. Without it,
boot fails with `OS_QueueCreate Error. errno = 22`.

Astra-1 is commanded by `../mission-control`. The command port has no
authentication — a documented property of the cFS demo build, and the weakness
the command-link attack scenario exercises (see [docs/VISION.md](../../../docs/VISION.md)).

## Verified

Built (~45 s) and booted to `CFE_ES_Main entering OPERATIONAL state` headless
in a plain Linux container. The mission-control integration test (CI job
`spacecraft`) boots this software, enables telemetry, and confirms both
authorized and unauthorized commands are reflected in its telemetry.

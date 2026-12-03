# Astra-1 flight computer — NASA core Flight System (cFS).
#
# Pinned to the exact cFS bundle commit verified for this project (builds in
# ~45 s and boots to CFE_ES OPERATIONAL in a plain Linux container). cFS is
# NASA's open-source flight-software framework; this is its public demo build.
#
# Runtime note: cFS creates POSIX message queues deeper than Linux's default
# fs.mqueue.msg_max of 10, so the container MUST run with
#   sysctls: { fs.mqueue.msg_max: "256" }
# (set in docker-compose.yml). Without it, boot fails with
#   OS_QueueCreate Error. errno = 22 (Invalid argument)

# ---- build stage ----
FROM debian:bookworm-slim AS build

ARG CFS_COMMIT=52d6b2ba732efdebce99302cf99001bb2aae12d2

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
# Shallow-fetch only the pinned commit and shallow submodules — far less
# transient disk than a full clone with history (matters on small disks).
RUN git init -q . \
    && git remote add origin https://github.com/nasa/cFS.git \
    && git fetch -q --depth 1 origin "$CFS_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && git submodule update --init --recursive --depth 1

# native_std: the traditional Linux development build (the configuration
# verified for this project). Builds CFE + the lab apps — CI_LAB command ingest
# on UDP 1234, TO_LAB telemetry out on UDP 2234 — into build-native_std/.
RUN make native_std.prep \
    && make -j"$(nproc)" native_std.install

# ---- runtime stage ----
FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

# The built flight software image (binaries, shared-object apps, tables,
# startup script). cFE must run from this directory to find cf/ and the
# startup script.
COPY --from=build /src/build-native_std/exe/cpu1 /opt/cfs/cpu1

WORKDIR /opt/cfs/cpu1
EXPOSE 1234/udp 2234/udp

# core-cpu1 runs in the foreground; it logs to stdout and stays resident.
CMD ["./core-cpu1"]

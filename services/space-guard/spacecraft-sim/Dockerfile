# Astra-1 spacecraft simulator — lightweight stand-in for the cFS flight
# computer. Pure Python stdlib; no build step, tiny image. Use on a
# disk-constrained machine; the real `spacecraft` (cFS) service is one profile
# away for full flight-software fidelity.
FROM python:3.11-slim-bookworm
WORKDIR /app
COPY main.py .
EXPOSE 1234/udp 2234/udp
CMD ["python", "-u", "main.py"]

# RF ingest — receive-only RF pipeline

Brings real-world RF into the space picture. **Receive-only — nothing here ever
transmits.** All "interference" in exercises is simulated/replayed.

## Two sources, one format

RF observations are normalized (`decode.py`) into evidence events
(`GNSS_INTERFERENCE`, `SATELLITE_PASS_RF`, `RF_SIGNAL_CAPTURED`):

1. **Replay (default, no hardware).** `main.py` replays a recorded capture
   (`captures/*.jsonl`) on a timer, so the space domain works for anyone — the
   shipped sample includes a GPS-integrity degradation ("GNSS interference") and
   satellite passes. This is what runs in the `space`/`full` profiles.
2. **Real RTL-SDR (when the hardware arrives).** The ground-station Raspberry Pi
   decodes locally and pushes the same records; point `RF_SOURCE`/`RF_CAPTURE`
   at that feed.

## GPS-interference detection (ADS-B 1090 MHz)

Aircraft broadcast how much they trust their GPS position (NIC/NACp). When many
aircraft in an area report degraded integrity, something is interfering — the
method [GPSJam](https://gpsjam.org) uses. The Pi runs `readsb`/`dump1090`,
aggregates integrity per region, and posts `adsb_gps` records; `decode.py` flags
a region as interference below `GPS_INTEGRITY_THRESHOLD`.

## Satellite pass capture

The tracker predicts a pass; the Pi records the downlink on schedule
(`rtl_fm` at 137 MHz for Meteor-M2, 145.825 MHz for the ISS) and posts a `pass`
record with SNR and Doppler. The lab checks the signal appeared when and where
the orbital math predicted.

## Hardware (RTL-SDR Blog V4 + Raspberry Pi)

- Use the RTL-SDR Blog driver build (required for the V4). Receive-only; a simple
  outdoor antenna for 137 MHz / 1090 MHz.
- The Pi decodes and POSTs decoded records to the lab over outbound HTTPS — only
  small decoded events, never raw IQ (too heavy for a home uplink).
- Record once, replay anywhere: captures saved as `*.jsonl` run without the
  hardware, which keeps demos reproducible for reviewers.

## Env

| Var | Default | Meaning |
|---|---|---|
| `RF_CAPTURE` | `captures/sample_adsb_gps.jsonl` | Capture file to replay |
| `RF_INTERVAL` | `6` | Seconds between replayed records |
| `RF_LOOP` | `true` | Loop the capture |

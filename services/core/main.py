from fastapi import FastAPI, Depends, HTTPException, Header, Query
from pydantic import BaseModel
from typing import Optional
import secrets
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, delete
from contextlib import asynccontextmanager
import asyncio
import logging
import redis.asyncio as redis
import os
import json
from datetime import datetime, timedelta, timezone

# Import our internal modules
from db.database import get_db, AsyncSessionLocal
from db.models import EventModel
from schemas import UniversalEvent

# Setup Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("NebulaX-Core")

# Global Redis Client
redis_client = None
REDIS_URL = os.getenv("REDIS_URL", "redis://nebulax-bus:6379/0")

# Event retention: delete events older than EVENT_RETENTION_DAYS every 6 hours.
# Set EVENT_RETENTION_DAYS=0 to disable cleanup entirely (unbounded growth, original behavior).
EVENT_RETENTION_DAYS = int(os.getenv("EVENT_RETENTION_DAYS", "7"))
RETENTION_LOOP_SECONDS = 6 * 60 * 60  # 6 hours


async def prune_events_older_than(session: AsyncSession, days: int) -> int:
    """Delete events older than `days` days. Returns the number deleted.

    Uses a portable SQLAlchemy delete (works on Postgres and SQLite) with the
    cutoff computed in Python; events.timestamp is stored as naive UTC.
    """
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    result = await session.execute(
        delete(EventModel).where(EventModel.timestamp < cutoff)
    )
    await session.commit()
    return result.rowcount or 0


async def retention_loop():
    """Background task: prune old events on a schedule."""
    if EVENT_RETENTION_DAYS <= 0:
        logger.info("Event retention disabled (EVENT_RETENTION_DAYS=0).")
        return
    logger.info(f"Event retention enabled: keeping last {EVENT_RETENTION_DAYS} days.")
    while True:
        try:
            async with AsyncSessionLocal() as session:
                deleted = await prune_events_older_than(session, EVENT_RETENTION_DAYS)
                if deleted:
                    logger.info(f"Retention sweep: deleted {deleted} events older than {EVENT_RETENTION_DAYS} days.")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"Retention sweep failed (will retry): {e}")
        await asyncio.sleep(RETENTION_LOOP_SECONDS)

def _run_migrations():
    """Apply Alembic migrations to head (replaces the old create_all).

    Runs in a worker thread (asyncio.to_thread) because Alembic's async env.py
    calls asyncio.run(), which cannot execute inside the already-running loop.
    """
    from alembic import command
    from alembic.config import Config
    from pathlib import Path

    cfg = Config(str(Path(__file__).resolve().parent / "alembic.ini"))
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifecycle Manager:
    1. On Startup: Run DB migrations, connect to Redis, start retention task.
    2. On Shutdown: Cancel retention task and close connections.
    """
    # Apply schema migrations (Alembic). The baseline revision adopts
    # pre-Alembic databases that already have the events table.
    await asyncio.to_thread(_run_migrations)
    logger.info("NebulaX Core: Database migrations applied")

    # Connect to Redis (optional — it is only an orbit-path cache). If it is
    # unavailable, the API runs fine without caching instead of failing to start.
    global redis_client
    try:
        client = redis.from_url(REDIS_URL, encoding="utf-8", decode_responses=True)
        await client.ping()
        redis_client = client
        logger.info("NebulaX Core: Connected to Redis")
    except Exception as e:
        redis_client = None
        logger.warning(f"NebulaX Core: Redis unavailable, continuing without cache ({e})")

    # Start event-retention background task
    retention_task = asyncio.create_task(retention_loop())

    yield

    # Shutdown
    retention_task.cancel()
    try:
        await retention_task
    except asyncio.CancelledError:
        pass
    if redis_client:
        await redis_client.close()
    logger.info("NebulaX Core: Shutting Down")

app = FastAPI(title="NebulaX Core API", version="1.0.0", lifespan=lifespan)

# --- CORS MIDDLEWARE ---
# Default is the local dashboard origin only. Override with CORS_ORIGINS as a
# comma-separated list, e.g. CORS_ORIGINS="http://localhost:3000,https://demo.example.com".
# Use CORS_ORIGINS="*" to allow all (lab-only).
_cors_env = os.getenv("CORS_ORIGINS", "http://localhost:3000")
CORS_ORIGINS = ["*"] if _cors_env.strip() == "*" else [o.strip() for o in _cors_env.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def health_check():
    return {"status": "online", "system": "NebulaX Core"}

# --- EVENT CHANNELS ---
# The bus has two streams (docs/VISION.md, "what happened vs. what was seen"):
#   evidence      — POST /events/ingest, GET /events/recent. Anything a defender
#                   could observe: victim-side logs, sensor alerts, telemetry.
#   ground_truth  — POST /truth/ingest, GET /truth/recent, token-protected.
#                   What the adversary actually did. Defenders never see it;
#                   the director and scoring do.
EVIDENCE = "evidence"
GROUND_TRUTH = "ground_truth"
RED_ORIGIN_PREFIX = "red."


def require_truth_token(x_truth_token: Optional[str] = Header(default=None)):
    """Gate for the ground-truth stream. Token comes from GROUND_TRUTH_TOKEN
    (read per request so it can be rotated without a restart)."""
    expected = os.getenv("GROUND_TRUTH_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Ground-truth stream not configured (set GROUND_TRUTH_TOKEN)")
    if not x_truth_token or not secrets.compare_digest(x_truth_token, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Truth-Token")


async def _persist(event: UniversalEvent, channel: str, db: AsyncSession) -> dict:
    try:
        new_event = EventModel(
            id=event.event_meta.id,
            timestamp=event.event_meta.timestamp,
            origin_module=event.event_meta.origin_module,
            event_type=event.event_meta.event_type.value,
            severity=event.event_meta.severity.value,
            classification=event.event_meta.classification,
            context=event.context.model_dump(),
            payload=event.payload,
            channel=channel,
        )
        db.add(new_event)
        await db.commit()
        await db.refresh(new_event)
        logger.info(f"Persisted [{channel}] {new_event.id} | Type: {new_event.event_type}")
        return {"status": "persisted", "event_id": str(new_event.id),
                "db_record": "created", "channel": channel}
    except Exception as e:
        logger.error(f"Failed to persist event: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal Database Error")


@app.post("/events/ingest")
async def ingest_event(event: UniversalEvent, db: AsyncSession = Depends(get_db)):
    """Ingest an EVIDENCE event (victim logs, sensor alerts, telemetry).

    Red-team modules may not write here: an attacker does not announce itself
    to the defenders. Their actions go to /truth/ingest.
    """
    if event.event_meta.origin_module.startswith(RED_ORIGIN_PREFIX):
        raise HTTPException(
            status_code=403,
            detail="red.* modules report to /truth/ingest, not the evidence stream",
        )
    return await _persist(event, EVIDENCE, db)


@app.post("/truth/ingest", dependencies=[Depends(require_truth_token)])
async def ingest_truth(event: UniversalEvent, db: AsyncSession = Depends(get_db)):
    """Ingest a GROUND-TRUTH event: something the adversary actually did."""
    return await _persist(event, GROUND_TRUTH, db)


@app.get("/truth/recent", dependencies=[Depends(require_truth_token)])
async def get_recent_truth(
    limit: int = Query(50, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
):
    """Recent ground-truth events (director / scoring / red's own view)."""
    query = (
        select(EventModel)
        .filter(EventModel.channel == GROUND_TRUTH)
        .order_by(desc(EventModel.timestamp))
        .limit(limit)
    )
    result = await db.execute(query)
    return result.scalars().all()

# --- FOUR-ROLE SCOREBOARDS + DIRECTOR VIEW ---
from scoring import scoreboards  # noqa: E402
from director import timeline as director_timeline, after_action  # noqa: E402
import osint as osint_mod  # noqa: E402
import report as report_mod  # noqa: E402
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse  # noqa: E402
from frameworks import coverage as framework_coverage  # noqa: E402

# OSINT reads a wider window than the exercise scoreboards — it is reference
# situational-awareness data, not recent exercise activity.
OSINT_WINDOW = 6000

# How far back a scoreboard looks (recent exercise activity).
SCORE_WINDOW = 2000


def _row_to_dict(e: EventModel) -> dict:
    return {
        "timestamp": e.timestamp,
        "origin_module": e.origin_module,
        "event_type": e.event_type,
        "severity": e.severity,
        "context": e.context,
        "payload": e.payload,
        "channel": e.channel,
    }


async def _recent_split(db: AsyncSession, limit: int = SCORE_WINDOW):
    result = await db.execute(
        select(EventModel).order_by(desc(EventModel.timestamp)).limit(limit)
    )
    rows = [_row_to_dict(e) for e in result.scalars().all()]
    truth = [r for r in rows if r["channel"] == GROUND_TRUTH]
    evidence = [r for r in rows if r["channel"] == EVIDENCE]
    return truth, evidence


@app.get("/scores")
async def get_scores(db: AsyncSession = Depends(get_db)):
    """Red / Blue / Space Ops / Director scoreboards (docs/VISION.md).

    Computed over both channels — red from ground truth, defenders from
    evidence. The single fused DEFCON lives in the director scoreboard.
    """
    truth, evidence = await _recent_split(db)
    return scoreboards(truth, evidence)


@app.get("/director/timeline")
async def get_director_timeline(limit: int = Query(60, ge=1, le=300),
                                db: AsyncSession = Depends(get_db)):
    """Cross-domain chronological narrative (ground truth + evidence)."""
    truth, evidence = await _recent_split(db)
    return {"timeline": director_timeline(truth, evidence, limit=limit)}


@app.get("/director/afteraction")
async def get_director_afteraction(db: AsyncSession = Depends(get_db)):
    """Exercise verdict + recommendations from the scoreboards."""
    truth, evidence = await _recent_split(db)
    return after_action(scoreboards(truth, evidence))


# --- OSINT TOOL (distinct situational-awareness surface) ---
async def _osint_events(db: AsyncSession) -> list:
    """Recent evidence/intel events for OSINT aggregation."""
    result = await db.execute(
        select(EventModel).filter(EventModel.channel == EVIDENCE)
        .order_by(desc(EventModel.timestamp)).limit(OSINT_WINDOW)
    )
    return [_row_to_dict(e) for e in result.scalars().all()]


@app.get("/osint/overview")
async def osint_overview(db: AsyncSession = Depends(get_db)):
    """Headline space + cyber situational awareness."""
    return osint_mod.overview(await _osint_events(db))


@app.get("/osint/satellites")
async def osint_satellites(db: AsyncSession = Depends(get_db),
                           q: str = None, country: str = None,
                           limit: int = Query(500, ge=1, le=5000)):
    """Current tracked-satellite catalog, optionally filtered."""
    sats = osint_mod.satellites(await _osint_events(db))
    if q:
        ql = q.lower()
        sats = [s for s in sats if ql in str(s["sat_name"]).lower()
                or ql == str(s["norad_id"])]
    if country:
        sats = [s for s in sats if s["country"] == country.upper()]
    return {"count": len(sats), "satellites": sats[:limit]}


@app.get("/osint/cves")
async def osint_cves(db: AsyncSession = Depends(get_db),
                     kev_only: bool = False,
                     limit: int = Query(100, ge=1, le=1000)):
    """Current CVEs, prioritised (actively-exploited and high-EPSS first)."""
    items = osint_mod.cves(await _osint_events(db))
    if kev_only:
        items = [c for c in items if c["kev"]]
    return {"count": len(items), "cves": items[:limit]}


@app.get("/osint/iocs")
async def osint_iocs(db: AsyncSession = Depends(get_db),
                     limit: int = Query(200, ge=1, le=2000)):
    """Current threat indicators."""
    items = osint_mod.iocs(await _osint_events(db))
    return {"count": len(items), "iocs": items[:limit]}


@app.get("/osint/space")
async def osint_space(db: AsyncSession = Depends(get_db)):
    """Space situational awareness: conjunctions, launches, space weather."""
    return osint_mod.space_sa(await _osint_events(db))


@app.get("/osint/lookup")
async def osint_lookup(indicator: str = Query(..., min_length=1, max_length=256),
                       db: AsyncSession = Depends(get_db)):
    """Reputation check for an IP / domain / hash / satellite / CVE."""
    return osint_mod.lookup(await _osint_events(db), indicator)


@app.get("/osint/risk")
async def osint_risk(db: AsyncSession = Depends(get_db)):
    """Per-satellite operational risk (conjunctions fused with the environment)."""
    return osint_mod.risk(await _osint_events(db))


# Watchlist (in-memory, like the blocklist — a lab resets cleanly).
import itertools  # noqa: E402
from watchlist import evaluate as evaluate_watchlist  # noqa: E402

_watchlist: list = []
_watch_ids = itertools.count(1)
WATCH_TYPES = {"satellite", "ip", "cve", "keyword"}


class WatchItem(BaseModel):
    type: str
    value: str
    label: Optional[str] = None


@app.get("/osint/watchlist")
async def osint_watchlist():
    return {"watchlist": _watchlist}


@app.post("/osint/watchlist")
async def osint_watchlist_add(item: WatchItem):
    if item.type not in WATCH_TYPES:
        raise HTTPException(status_code=422, detail=f"type must be one of {sorted(WATCH_TYPES)}")
    entry = {"id": next(_watch_ids), "type": item.type, "value": item.value,
             "label": item.label or item.value}
    _watchlist.append(entry)
    return entry


@app.delete("/osint/watchlist/{watch_id}")
async def osint_watchlist_delete(watch_id: int):
    before = len(_watchlist)
    _watchlist[:] = [w for w in _watchlist if w["id"] != watch_id]
    return {"removed": before - len(_watchlist)}


@app.get("/osint/watchlist/hits")
async def osint_watchlist_hits(db: AsyncSession = Depends(get_db)):
    """Current OSINT that matches the watchlist — the alert view."""
    hits = evaluate_watchlist(_watchlist, await _osint_events(db))
    return {"count": len(hits), "hits": hits}


@app.get("/osint/briefing")
async def osint_briefing(db: AsyncSession = Depends(get_db)):
    """Analyst briefing: posture, ranked attention queue, feed health."""
    events = await _osint_events(db)
    return osint_mod.briefing(events, evaluate_watchlist(_watchlist, events))


@app.get("/osint/frameworks")
async def osint_frameworks(db: AsyncSession = Depends(get_db)):
    """SPARTA (space) × MITRE ATT&CK coverage from observed techniques.

    Reads both channels so it reflects what the adversary actually did (ground
    truth) as well as what defenders attributed.
    """
    truth, evidence = await _recent_split(db)
    return framework_coverage(truth + evidence)


@app.get("/osint/report")
async def osint_report(format: str = Query("html", pattern="^(html|md|json)$"),
                       db: AsyncSession = Depends(get_db)):
    """Exportable situational-awareness report — what makes the OSINT view a tool.

    format=html (default) renders a clean browser/print view; md gives Markdown
    for notes/tickets; json gives the structured payload for machines.
    """
    rpt = report_mod.build(await _osint_events(db))
    if format == "json":
        return JSONResponse(rpt)
    if format == "md":
        return PlainTextResponse(report_mod.render_markdown(rpt),
                                 media_type="text/markdown; charset=utf-8")
    return HTMLResponse(report_mod.render_html(rpt))

# --- DEFENSE / CONTAINMENT ---
# Blue's response actions change the lab for real: a blocked source IP is
# refused by the target services. The blocklist is kept in memory (a lab resets
# cleanly); every block is also an evidence event so the director timeline and
# scoring see it. Single source of truth stays the event bus; this is just the
# fast-path enforcement cache.
_blocklist: set = set()


class BlockRequest(BaseModel):
    ip: str
    reason: str = "containment"
    rule_id: Optional[str] = None
    by: str = "blue.responder"


@app.post("/defense/block")
async def defense_block(req: BlockRequest, db: AsyncSession = Depends(get_db)):
    """Blue contains a source IP. Idempotent; records a RESPONSE_ACTION."""
    first_time = req.ip not in _blocklist
    _blocklist.add(req.ip)
    if first_time:
        new_event = EventModel(
            timestamp=datetime.now(timezone.utc).replace(tzinfo=None),
            origin_module=req.by,
            event_type="RESPONSE_ACTION",
            severity="HIGH",
            classification="SIMULATION",
            context={"related_ip": req.ip},
            payload={"action": "IP_BLOCKED", "reason": req.reason, "rule_id": req.rule_id},
            channel=EVIDENCE,
        )
        db.add(new_event)
        await db.commit()
    return {"status": "blocked", "ip": req.ip, "newly_blocked": first_time,
            "blocklist_size": len(_blocklist)}


@app.post("/defense/unblock")
async def defense_unblock(req: BlockRequest):
    _blocklist.discard(req.ip)
    return {"status": "unblocked", "ip": req.ip, "blocklist_size": len(_blocklist)}


@app.get("/defense/blocklist")
async def defense_blocklist():
    """Current blocked source IPs. Polled by the target services to enforce."""
    return {"blocked": sorted(_blocklist)}


@app.get("/events/recent")
async def get_recent_events(
    limit: int = Query(20, ge=1, le=1000),
    team: str = None,
    exclude_type: str = None,
    db: AsyncSession = Depends(get_db)
):
    """
    Returns recent EVIDENCE events, optionally filtered by 'team' (red, blue,
    space, fusion) and excluding a specific event type (e.g., TLE_UPDATE).
    Ground-truth events are never returned here — see /truth/recent.
    """
    try:
        query = (
            select(EventModel)
            .filter(EventModel.channel == EVIDENCE)
            .order_by(desc(EventModel.timestamp))
            .limit(limit)
        )
        
        # Team Filtering Logic
        if team:
            if team == "red":
                # Evidence attributed to red.* origins. Normally empty: red's
                # own actions live in ground truth (see /truth/recent).
                query = query.filter(EventModel.origin_module.like("red.%"))
            elif team == "blue":
                # Blue Team sees defense + alerts
                query = query.filter(EventModel.origin_module.like("blue.%"))
            elif team == "space":
                # Space Command sees orbital data
                query = query.filter(EventModel.origin_module.like("space.%"))
            # 'fusion' sees everything (default)

        # Exclusion Logic
        if exclude_type:
            query = query.filter(EventModel.event_type != exclude_type)

        result = await db.execute(query)
        events = result.scalars().all()
        return events
    except Exception as e:
        logger.error(f"Read Error: {e}")
        raise HTTPException(status_code=500, detail="Database Read Error")


# --- ORBIT COMPUTATION (On-Demand) ---
from orbit_computer import compute_orbit_path

@app.get("/satellite/orbit")
async def get_satellite_orbit(
    sat_name: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Computes 90-minute orbit path for a satellite on-demand.
    Uses TLE data from the most recent TLE_UPDATE event for this satellite.
    """
    try:
        # 0. Check Cache First (Redis). 1-hour TTL keyed by sat name.
        cache_key = f"orbit:{sat_name}"
        if redis_client:
            cached_path = await redis_client.get(cache_key)
            if cached_path:
                path = json.loads(cached_path)
                logger.info(f"Orbit cache HIT  {sat_name} ({len(path)} pts)")
                return {
                    "sat_name": sat_name,
                    "orbit_path": path,
                    "points": len(path),
                    "duration_minutes": 90,
                    "source": "cache"
                }
            else:
                logger.info(f"Orbit cache MISS {sat_name}")

        # 1. Find most recent TLE_UPDATE for this satellite
        # .as_string() compiles to ->> on Postgres and JSON_EXTRACT on SQLite,
        # so this query is dialect-portable (the old .astext was Postgres-only).
        query = select(EventModel).filter(
            EventModel.event_type == "TLE_UPDATE",
            EventModel.payload["sat_name"].as_string() == sat_name
        ).order_by(desc(EventModel.timestamp)).limit(1)
        
        result = await db.execute(query)
        event = result.scalar_one_or_none()
        
        if not event:
            raise HTTPException(status_code=404, detail=f"No TLE data found for satellite: {sat_name}")
        
        # 2. Extract TLE from payload
        payload = event.payload
        tle = payload.get("tle", {})
        line1 = tle.get("line1")
        line2 = tle.get("line2")
        
        # Debug: Log which satellite's TLE we're using
        payload_sat_name = payload.get("sat_name", "UNKNOWN")
        norad_id = payload.get("norad_id", "UNKNOWN")
        logger.info(f"Orbit Request: '{sat_name}' -> Found TLE for '{payload_sat_name}' (NORAD: {norad_id})")
        logger.info(f"TLE Line1: {str(line1)[:30]}...")
        
        if not line1 or not line2 or line1 == "MISSING" or line2 == "MISSING":
            logger.error(f"Invalid TLE for {sat_name}: {tle}")
            raise HTTPException(status_code=400, detail="Invalid TLE data for satellite")
        
        # 3. Get the timestamp when this satellite's position was computed
        # This ensures the orbit path starts from the displayed position
        event_timestamp = event.timestamp
        logger.info(f"Using event timestamp: {event_timestamp}")
        
        # 4. Compute orbit path starting from the event timestamp
        orbit_path = compute_orbit_path(line1, line2, sat_name, start_time=event_timestamp)
        
        if not orbit_path:
            raise HTTPException(status_code=500, detail="Failed to compute orbit path")
        
        logger.info(f"Computed orbit path for {sat_name}: {len(orbit_path)} points")

        # Cache Result (1 Hour TTL).
        if redis_client:
            try:
                await redis_client.setex(cache_key, 3600, json.dumps(orbit_path))
            except Exception as cache_err:
                logger.warning(f"Orbit cache write failed for {sat_name}: {cache_err}")

        return {
            "sat_name": sat_name,
            "orbit_path": orbit_path,
            "points": len(orbit_path),
            "duration_minutes": 90,
            "source": "computed"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Orbit computation error: {e}")
        raise HTTPException(status_code=500, detail="Orbit computation failed")
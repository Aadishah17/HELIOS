"""Immutable snapshots, consent checks and short-lived read capabilities."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import zlib
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import MODEL_VERSION
from .district import district, validate_point
from .geo import AREA_ID
from .http import envelope, valid_origin
from .lens import estimate
from .models import (
    Candidate,
    Problem,
    Reply,
    Resolve,
    Saved,
    Share,
    ShareRequest,
    Snapshot,
    SnapshotInput,
    WinterInputs,
    WinterRequest,
)
from .routes import compare
from .storage import Record, Repository, boundary, store
from .winterverse import WINTER_VERSION, winterverse

REVISION = 1
SAVE_TTL_S = 7 * 86400
MAX_RECORD = 370_000
MAX_DECODED = 3_900_000
SCENARIO = "SCENARIO#"
SHARE = "SHARE#"
router = APIRouter(tags=["Scenarios"])
bearer = HTTPBearer(
    auto_error=False,
    scheme_name="OwnerKey",
    description="Use the owner key returned when saving. Never share this credential.",
)
ScenarioID = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$", description="Opaque saved scenario ID")]
ShareID = Annotated[
    str, Path(pattern=r"^[a-f0-9]{64}$", description="Non-secret revocation handle")
]


def now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def timestamp() -> int:
    return int(now().timestamp())


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def owner_hash(value: str) -> str:
    return digest(b"helios:owner:v1:" + value.encode())


def handle(value: str) -> str:
    return digest(b"helios:share:v1:" + value.encode())


def owner_key(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if credentials is None or not re.fullmatch(r"[a-zA-Z0-9_-]{43}", credentials.credentials):
        raise Problem(
            "OWNER_REQUIRED", "Use the owner key on the device where you saved this walk.", 401
        )
    return credentials.credentials


Owner = Annotated[str, Depends(owner_key)]


def web_origin() -> str:
    with boundary():
        origin = os.getenv("HELIOS_WEB_URL", "https://helios.example").rstrip("/")
        if not valid_origin(origin, https_only=True):
            raise Problem(
                "LINK_CONFIGURATION", "Configure a valid HTTPS web origin before sharing.", 503
            )
        return origin


def check_owner(row: Record, owner: str) -> None:
    if not hmac.compare_digest(row.owner, owner_hash(owner)):
        raise Problem("NOT_OWNER", "Use the original owner's device to manage this save.", 403)


def lookup(db: Repository, pk: str) -> Record:
    row = db.get(pk)
    if row is None:
        raise Problem(
            "MISSING_RECORD", "This save or link is unavailable. Request a fresh link.", 404
        )
    if row.expires <= timestamp():
        raise Problem("EXPIRED", "This save or link has expired. Request a new copy.", 410)
    if row.revision != REVISION:
        raise Problem(
            "REVISION_MISMATCH", "This save uses a different format. Open a compatible copy.", 409
        )
    return row


def decode(row: Record) -> Snapshot:
    with boundary():
        if len(row.payload) > MAX_RECORD or digest(row.payload) != row.digest:
            raise ValueError("Invalid record")
        decoder = zlib.decompressobj()
        raw = decoder.decompress(row.payload, MAX_DECODED + 1)
        if not decoder.eof or decoder.unused_data or len(raw) > MAX_DECODED:
            raise ValueError("Invalid snapshot size")
        snapshot = Snapshot.model_validate_json(raw)
        if SCENARIO + snapshot.id != row.pk or row.parent:
            raise ValueError("Snapshot key mismatch")
    from .delhi import dataset_id

    saved_area = snapshot.scenario.walk.area_id
    current_version = (
        district().area.dataset_version if saved_area == AREA_ID else dataset_id(saved_area)
    )
    if (
        snapshot.scenario_version != REVISION
        or (
            snapshot.winterverse is not None
            and snapshot.winterverse.model_version != WINTER_VERSION
        )
        or (snapshot.scenario.winter is None) != (snapshot.winterverse is None)
        or snapshot.model_version != MODEL_VERSION
        or snapshot.dataset_version != current_version
        or snapshot.scenario.walk.dataset_version != snapshot.dataset_version
    ):
        raise Problem(
            "VERSION_MISMATCH",
            "This save uses a different map or model. Open the current demo to start a new calculation.",
            409,
        )
    return snapshot


def agreed(a: Candidate, b: Candidate) -> bool:
    if (a.start, a.end, a.time) != (b.start, b.end, b.time):
        return False
    return all(
        x == y or (x is not None and y is not None and abs(x - y) < 1e-6)
        for x, y in (
            (a.shadow_bearing_deg, b.shadow_bearing_deg),
            (a.elevation_deg, b.elevation_deg),
            (a.altitude_residual_deg, b.altitude_residual_deg),
            (a.bearing_residual_deg, b.bearing_residual_deg),
        )
    )


def canonical(request: SnapshotInput) -> SnapshotInput:
    district().check(request.walk)
    validate_point(request.point)
    validate_point(request.camera.center)
    selection = request.lens
    if selection:
        result = estimate(selection.input)
        match = next((c for c in result.candidates if agreed(c, selection.candidate)), None)
        if match is None or match.time != request.walk.departure:
            raise Problem(
                "LENS_MISMATCH",
                "Select a matching Lens window again or clear Lens before saving the new time.",
            )
        request = request.model_copy(
            update={"lens": selection.model_copy(update={"candidate": match})}
        )
    return request


def demo_points(request: SnapshotInput) -> bool:
    if request.walk.area_id != AREA_ID:
        return False
    area = district().area
    demo = area.demo
    endpoints = {demo.origin, demo.destination}
    public = {*endpoints, area.center, area.inspection}
    return (
        {request.walk.origin, request.walk.destination} == endpoints
        and request.point in public
        and (request.lens is None or request.lens.input.location in public)
    )


@router.post("/scenarios", status_code=201)
def create_scenario(request: SnapshotInput) -> Reply[Saved]:
    """Save an immutable server calculation for seven days. Keep the owner key private."""
    request = canonical(request)
    # Earlier clients may omit study settings. Freeze an explicit default study
    # on every new record so a reverse handoff always includes the same report.
    settings = request.winter or WinterInputs()
    request = request.model_copy(update={"winter": settings})
    result = compare(request.walk)
    key = secrets.token_urlsafe(32)
    created = now()
    snapshot = Snapshot(
        id=secrets.token_hex(16),
        scenario=request,
        winterverse=winterverse(
            WinterRequest(walk=request.walk, point=request.point, winter=settings)
        ),
        comparison=result,
        model_version=MODEL_VERSION,
        dataset_version=request.walk.dataset_version,
        scenario_version=REVISION,
        created_at=created,
    )
    raw = snapshot.model_dump_json().encode()
    payload = zlib.compress(raw)
    if len(payload) > MAX_RECORD or len(raw) > MAX_DECODED:
        raise Problem(
            "SAVE_TOO_LARGE", "Choose a shorter walk or increase sample spacing before saving.", 413
        )
    at = int(created.timestamp())
    store().create(
        Record(
            SCENARIO + snapshot.id,
            REVISION,
            at + SAVE_TTL_S,
            digest(payload),
            payload,
            "",
            owner_hash(key),
        ),
        at,
    )
    return envelope(Saved(snapshot=snapshot, owner_key=key), scene=request.walk)


@router.get("/scenarios/{id}")
def open_scenario(id: ScenarioID, owner: Owner) -> Reply[Snapshot]:
    """Read a saved calculation with its owner credential, without recalculation."""
    row = lookup(store(), SCENARIO + id)
    check_owner(row, owner)
    snapshot = decode(row)
    return envelope(snapshot, scene=snapshot.scenario.walk)


@router.delete("/scenarios/{id}", status_code=204)
def delete_scenario(id: ScenarioID, owner: Owner) -> Response:
    """Delete the owner's snapshot and invalidate all associated links."""
    db = store()
    row = lookup(db, SCENARIO + id)
    check_owner(row, owner)
    db.remove(row, timestamp())
    return Response(status_code=204)


@router.post("/scenarios/{id}/shares", status_code=201)
def create_share(id: ScenarioID, request: ShareRequest, owner: Owner) -> Reply[Share]:
    """Create a read-only link for up to one day. Non-demo points require consent."""
    db = store()
    parent = lookup(db, SCENARIO + id)
    check_owner(parent, owner)
    snapshot = decode(parent)
    if not request.include_location and not demo_points(snapshot.scenario):
        raise Problem(
            "CONSENT_REQUIRED",
            "Confirm the selected locations before sharing, or switch to the demo points.",
        )
    origin = web_origin()
    token = secrets.token_urlsafe(32)
    share_id = handle(token)
    at = timestamp()
    expires = min(at + request.ttl_minutes * 60, parent.expires)
    row = Record(SHARE + share_id, REVISION, expires, parent.digest, b"", parent.pk, "")
    db.create(row, at, parent)
    return envelope(
        Share(
            share_id=share_id,
            token=token,
            url=origin + "/share#" + token,
            expires_at=datetime.fromtimestamp(expires, UTC),
        ),
        scene=snapshot.scenario.walk,
    )


def linked(db: Repository, key: str) -> tuple[Record, Record]:
    link = lookup(db, SHARE + key)
    if not link.parent.startswith(SCENARIO):
        raise Problem("INVALID_LINK", "Create a fresh link.", 409)
    parent = lookup(db, link.parent)
    if parent.digest != link.digest:
        raise Problem("SNAPSHOT_MISMATCH", "This link no longer matches its saved snapshot.", 409)
    return link, parent


@router.post("/shares/resolve")
def resolve_share(request: Resolve) -> Reply[Snapshot]:
    """Open the exact read-only result using the token from the link fragment."""
    _, parent = linked(store(), handle(request.token))
    snapshot = decode(parent)
    return envelope(snapshot, scene=snapshot.scenario.walk)


@router.delete("/shares/{shareId}", status_code=204)
def revoke_share(shareId: ShareID, owner: Owner) -> Response:
    """Revoke a single link using the original owner's credential."""
    db = store()
    link, parent = linked(db, shareId)
    check_owner(parent, owner)
    db.remove(link, timestamp())
    return Response(status_code=204)

"""Imports from the website (ADR-029): Dana uploads BlueTide's exports, checks them, then loads them.

GET    /imports                          recent imports (newest first)
POST   /imports                          start one ({"kind": "bluetide"}, the default)
GET    /imports/{id}
PUT    /imports/{id}/files/{slot}?name=  upload one file (the CSV as the raw request body)
POST   /imports/{id}/check               the dry run: what would change, blockers, warnings
POST   /imports/{id}/load                load it, with the check's one-time code
DELETE /imports/{id}                     discard it (its file bytes are deleted too)
GET    /loads/undo                       what "Undo the last load" would do, or why it can't (ADR-035)
POST   /loads/undo                       undo it ({"load_run_id": the latest load's id})

Each file goes in its own request (Vercel caps a request at 4.5 MB). See services/import_service.py.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.v1 import schemas as s
from app.db.session import get_db
from app.services import import_service as svc

router = APIRouter(tags=["Imports"])


@router.get("/imports", response_model=list[s.ImportOut])
def list_imports(db: Session = Depends(get_db)) -> list[s.ImportOut]:
    return svc.imports(db)


@router.post("/imports", response_model=s.ImportOut, status_code=201)
def start_import(body: s.ImportCreateIn, db: Session = Depends(get_db)) -> s.ImportOut:
    return svc.create_import(db, body.kind)


@router.get("/imports/{upload_id}", response_model=s.ImportOut)
def get_import(upload_id: int, db: Session = Depends(get_db)) -> s.ImportOut:
    return svc.import_detail(db, upload_id)


@router.put("/imports/{upload_id}/files/{slot}", response_model=s.ImportOut)
async def put_file(
    upload_id: int,
    slot: str,
    request: Request,
    name: str = Query(min_length=1, max_length=200),
    db: Session = Depends(get_db),
) -> s.ImportOut:
    """The file's bytes are the request body, exactly as on disk (so its SHA-256 matches)."""
    content = await request.body()
    return svc.put_file(db, upload_id, slot, name, content)


@router.post("/imports/{upload_id}/check", response_model=s.ImportOut)
def check_import(upload_id: int, db: Session = Depends(get_db)) -> s.ImportOut:
    """The dry run. "Today" for the check is the day after the uploaded files' stock count (ADR-032)."""
    return svc.check(db, upload_id)


@router.post("/imports/{upload_id}/load", response_model=s.ImportOut)
def load_import(
    upload_id: int,
    body: s.ImportLoadIn,
    db: Session = Depends(get_db),
) -> s.ImportOut:
    return svc.load(db, upload_id, body.confirm_code)


@router.delete("/imports/{upload_id}", response_model=s.ImportOut)
def discard_import(upload_id: int, db: Session = Depends(get_db)) -> s.ImportOut:
    return svc.discard(db, upload_id)


@router.get("/loads/undo", response_model=s.UndoPreviewOut)
def undo_preview(db: Session = Depends(get_db)) -> s.UndoPreviewOut:
    return svc.undo_preview(db)


@router.post("/loads/undo", response_model=s.UndoOut)
def undo_last_load(body: s.UndoIn, db: Session = Depends(get_db)) -> s.UndoOut:
    """Put back the previous load's files (a new load) and mark the latest one "undone" (ADR-035)."""
    return svc.undo_last_load(db, body.load_run_id)

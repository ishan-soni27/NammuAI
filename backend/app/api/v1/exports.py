"""Download to Excel (P0 #13; ADR-030).

GET /exports/{name}.csv   name: order-list | stuck-list | purchase-orders | data-notes | harbor-storage
                          (the shipments download went with the cut, ADR-032)

UTF-8 with a byte-order mark, dates as YYYY-MM-DD, numbers without units and a unit column, statuses
in Dana's words. Built from the same services as the screens (services/export_service.py).

Every download is recorded on the Activity page (ADR-036): who, which list, for which day. A plain download
link can't send the X-Actor header, so the website adds ?by=<name>.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import request_rules
from app.config.business_rules import BusinessRules
from app.db.session import get_db
from app.errors import AppError
from app.services.audit import record_change
from app.services.export_service import EXPORTS

router = APIRouter(tags=["Download to Excel"])


@router.get("/exports/{name}.csv", response_class=Response)
def export_csv(
    name: str,
    db: Session = Depends(get_db),
    rules: BusinessRules = Depends(request_rules),
    by: str | None = Query(default=None, max_length=100, include_in_schema=False),
) -> Response:
    build = EXPORTS.get(name)
    if build is None:
        raise AppError(404, "unknown_export", f"There's no download called {name!r}.")
    # Named with the business date, so a folder of weekly downloads sorts itself.
    file_name = f"kestrel-bay-{name}-{rules.as_of_date.isoformat()}.csv"
    content = build(db, rules)
    record_change(
        db,
        action="export.download",
        entity_type="export",
        entity_id=name,
        before=None,
        after={"list": name, "for": rules.as_of_date, "rows": max(0, len(content.splitlines()) - 1)},
        actor=by,
    )
    db.commit()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )

"""The same read, list, and delete behavior for all saved records."""

from fastapi import Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.dependencies import database_session, record_output
from app.core.security import require_owner
from app.schemas.api import SavedRecord


def add_record_routes(router, repository_type, response_type=SavedRecord):
    @router.get("", response_model=list[response_type])
    def list_records(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                     owner: str = Depends(require_owner), session: Session = Depends(database_session)):
        return [record_output(row) for row in repository_type(session, owner).list(limit, offset)]

    @router.get("/{identifier}", response_model=response_type)
    def get_record(identifier: str, owner: str = Depends(require_owner), session: Session = Depends(database_session)):
        record = repository_type(session, owner).get(identifier)
        if record is None:
            raise HTTPException(404, "Record not found.")
        return record_output(record)

    @router.delete("/{identifier}", status_code=204)
    def delete_record(identifier: str, owner: str = Depends(require_owner), session: Session = Depends(database_session)):
        if not repository_type(session, owner).delete(identifier):
            raise HTTPException(404, "Record not found.")
        return Response(status_code=204)

"""Bearer API keys for a small backend; keys also separate saved data."""

import hashlib
import secrets

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


bearer = HTTPBearer(auto_error=False)


def require_owner(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    supplied = credentials.credentials if credentials else ""
    valid = False
    for expected in request.app.state.settings.api_keys:
        valid = secrets.compare_digest(supplied.encode(), expected.encode()) or valid
    if not valid:
        raise HTTPException(401, "A valid bearer API key is required.", headers={"WWW-Authenticate": "Bearer"})
    return hashlib.sha256(supplied.encode()).hexdigest()

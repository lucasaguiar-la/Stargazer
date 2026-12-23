from fastapi import APIRouter, Depends

from api.security import require_admin

router = APIRouter(prefix="/admin", tags=["system"])


@router.get("/session", dependencies=[Depends(require_admin)])
def admin_session() -> dict:
    """Check an admin token without doing anything else.

    The frontend calls it when someone enters the token, to know whether to switch
    its admin mode on. It answers like any admin endpoint: 401 for a wrong token,
    429 past the per-IP limit and 503 when `ADMIN_TOKEN` is not configured.
    """
    return {"admin": True}

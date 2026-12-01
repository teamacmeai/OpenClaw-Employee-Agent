from fastapi import APIRouter, Request

from app.config import get_settings
from app.core.errors import AppException
from app.core.rate_limit import TokenBucketRateLimiter
from app.db.pool import connection
from app.schemas.enrollment_policy import EnrollRequest, EnrollResponse, NoticeResponse
from app.services.enrollment_service import redeem_enrollment_code
from app.services.policy_service import get_notice

router = APIRouter(prefix="/v1", tags=["enrollment"])
_enroll_rate_limiter = TokenBucketRateLimiter(
    rate_per_minute=get_settings().enroll_rate_limit_per_minute
)


@router.get("/notice", response_model=NoticeResponse)
def get_privacy_notice() -> NoticeResponse:
    notice = get_notice()
    return NoticeResponse(version=notice["version"], markdown=notice["markdown"])


@router.post("/enroll", response_model=EnrollResponse)
def enroll(
    payload: EnrollRequest,
    request: Request,
) -> EnrollResponse:
    client_ip = request.client.host if request.client else "unknown"
    allowed, _ = _enroll_rate_limiter.check(f"enroll:{client_ip}")
    if not allowed:
        raise AppException(
            status_code=429,
            code="rate_limit_exceeded",
            message="Too many enrollment attempts; please try again later",
        )

    with connection() as conn:
        result = redeem_enrollment_code(
            conn=conn,
            code=payload.code,
            hostname=payload.hostname,
            os=payload.os,
            collector_version=payload.collector_version,
            accepted_notice_version=payload.accepted_notice_version,
        )
    return EnrollResponse(**result)

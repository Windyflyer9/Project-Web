from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


# HEAD too, so uptime monitors that send HEAD see the service as up (issue #28).
# Kept out of the API docs: it is the same check without a body.
router.add_api_route("/health", health, methods=["HEAD"], include_in_schema=False)

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout

from app import (
    acme,
    auth,
    blocklists,
    check,
    crypto,
    devices,
    groups,
    health,
    inbox,
    inspections,
    invites,
    matrix_codes,
    network,
    passkeys,
    pickups,
    status,
)
from app.db import close_pool


@asynccontextmanager
async def lifespan(_: FastAPI):
    # the DNS page's lookup needs the blocklists; fetch them now rather than on the first visitor
    blocklists.refresh_in_background()
    network.refresh_in_background()
    yield
    close_pool()


# nginx forwards https://vessel.anoni.net/api/ here; /internal/ is for the host only (see app/health.py). No access log is kept for these requests (#433).
app = FastAPI(title="Vessel", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.include_router(auth.router)
app.include_router(passkeys.router)
app.include_router(invites.router)
app.include_router(matrix_codes.router)
app.include_router(pickups.router)
app.include_router(devices.router)
app.include_router(groups.router)
app.include_router(inspections.router)
app.include_router(inbox.router)
app.include_router(check.router)
app.include_router(network.router)
app.include_router(blocklists.router)
app.include_router(health.router)
app.include_router(status.router)
app.include_router(acme.router)


@app.exception_handler(HTTPException)
def http_error(_, exc: HTTPException) -> JSONResponse:
    # errors are {"error": "<code>"}; the frontend turns the code into text in the reader's language
    detail = exc.detail if isinstance(exc.detail, dict) else {"error": str(exc.detail)}
    return JSONResponse(detail, status_code=exc.status_code, headers={"Cache-Control": "no-store"})


@app.exception_handler(RequestValidationError)
def invalid_request(_, exc: RequestValidationError) -> JSONResponse:
    # the default answer repeats what was sent, and cannot be written at all when that holds half of a surrogate
    # pair: the request then failed with an unhandled error instead of a 422
    return JSONResponse({"detail": "invalid_request"}, status_code=422, headers={"Cache-Control": "no-store"})


@app.exception_handler(crypto.Busy)
def busy(_, exc: crypto.Busy) -> JSONResponse:
    # too many sign-ins at once (app/crypto.py): the same answer as too many from one address, try again in a minute
    return JSONResponse({"error": "too_many_attempts"}, status_code=429, headers={"Cache-Control": "no-store"})


@app.exception_handler(PoolTimeout)
def no_connection(_, exc: PoolTimeout) -> JSONResponse:
    # every database connection stayed in use for POOL_TIMEOUT_SECONDS (app/db.py): busy, try again later
    return JSONResponse({"error": "unavailable"}, status_code=503, headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}

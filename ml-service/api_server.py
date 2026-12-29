"""FastAPI server for the ML service.

Start it with:   python -m uvicorn api_server:app --host 127.0.0.1 --port 8001

It listens on 127.0.0.1 only, so nothing outside your computer can reach it.
The PHP relay (next step) is what the app talks to.
"""
from __future__ import annotations

from fastapi import Body, FastAPI
from fastapi.responses import JSONResponse

import service_api

app = FastAPI(title="House Planner ML service", docs_url=None, redoc_url=None, openapi_url=None)


def _run(handler, body):
    try:
        return handler(body)
    except service_api.RequestError as exc:
        return JSONResponse(status_code=422, content={"error": str(exc)})
    except Exception:  # never leak internals to the browser
        return JSONResponse(status_code=500, content={"error": "Internal error in the ML service"})


@app.get("/health")
def health():
    return service_api.handle_health()


@app.post("/materials")
def materials(body: dict = Body(...)):
    return _run(service_api.handle_materials, body)


@app.post("/cost")
def cost(body: dict = Body(...)):
    return _run(service_api.handle_cost, body)


@app.post("/contractors")
def contractors(body: dict = Body(...)):
    return _run(service_api.handle_contractors, body)


@app.post("/contractors/add")
def contractors_add(body: dict = Body(...)):
    return _run(service_api.handle_add_contractor, body)


@app.post("/contractors/list")
def contractors_list(body: dict = Body(default={})):
    return _run(service_api.handle_list_contractors, body)


@app.post("/contractors/remove")
def contractors_remove(body: dict = Body(...)):
    return _run(service_api.handle_remove_contractor, body)

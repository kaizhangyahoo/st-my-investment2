import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from backend.app.core.config import settings
from backend.app.core.errors import install_exception_handlers
from backend.app.core.logging_config import configure_logging
from backend.app.core.middleware import RequestContextMiddleware
from backend.app.core.otel_traces import instrument_app

# Before the app exists, so module-level logging in the routers below is already formatted.
configure_logging(settings)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Without this the browser cannot read the correlation id on a cross-origin response.
    expose_headers=["X-Request-ID"],
)

# add_middleware inserts at position 0, so the last call is the outermost layer. This has to
# wrap CORS for the request id to be bound before anything else can log.
app.add_middleware(RequestContextMiddleware)

install_exception_handlers(app)

# No-op unless OTEL_EXPORTER_OTLP_ENDPOINT is set. The request span wraps the whole middleware
# stack whatever the call order here: the instrumentation patches build_middleware_stack rather
# than calling add_middleware. So the access line and every app log land inside the span.
instrument_app(app, settings)

# API Routers, chosen by SERVICE_ROLE (P2/P4/P6). One image runs as the monolith or as any
# split service; routers are imported lazily so a role never loads another service's modules.
def _routers_for(role: str):
    from backend.app.api.v1 import auth, portfolio, trades, telemetry

    portfolio_routers = [auth.router, portfolio.router, trades.router, telemetry.router]

    if role == "portfolio":
        return portfolio_routers
    if role == "data":
        from backend.app.api.v1 import internal, market_data, tickers
        return [tickers.router, market_data.router, internal.router]
    if role == "trading212":
        from backend.app.api.v1 import trading212
        return [trading212.router]
    if role == "all":
        from backend.app.api.v1 import market_data, tickers, trading212
        return portfolio_routers + [tickers.router, market_data.router, trading212.router]
    raise ValueError(
        f"SERVICE_ROLE must be one of ['all', 'data', 'portfolio', 'trading212'], got {role!r}"
    )


for _router in _routers_for(settings.SERVICE_ROLE):
    app.include_router(_router, prefix=settings.API_V1_STR)

@app.get("/health")
def health_check():
    return {"status": "ok", "app": settings.PROJECT_NAME, "role": settings.SERVICE_ROLE}

# Mount static files in production if frontend build exists
frontend_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../frontend/dist"))
if settings.SERVICE_ROLE == "all" and os.path.exists(frontend_dist):
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="static")


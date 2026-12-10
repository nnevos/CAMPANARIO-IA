import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from campanario.config import get_settings

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    # 4.0.0-rc4: o runtime legado (chat/brains/agents/response/runtime) foi removido; a conversa e so o nucleo.
    from campanario.nucleo_integracao import core
    if os.environ.get("CAMPANARIO_NUCLEO_SEGUNDO_PLANO", "1") != "0":
        try:                                    # titulos automaticos de conversas antigas, sem bloquear a abertura
            core.get().start_background()
        except Exception:
            logging.getLogger(__name__).exception("Nucleo indisponivel; o restante do aplicativo continua acessivel")
    try:
        yield
    finally:
        core.close()


app = FastAPI(title="Campanario", version="0.8.0", lifespan=lifespan)


@app.exception_handler(Exception)
async def _erro_json(request, exc):  # sessao 12: erro inesperado sempre em JSON (a interface le `detail`)
    import logging
    from fastapi.responses import JSONResponse
    logging.getLogger("campanario").exception("erro nao tratado em %s", request.url.path)
    return JSONResponse({"detail": f"erro interno: {type(exc).__name__}: {str(exc)[:300]}"}, status_code=500)

from campanario.utilities.api import router as utilities_router
app.include_router(utilities_router)
from campanario.voice25 import router as voice25_router
app.include_router(voice25_router)
from campanario.app.api import router as app_router
from campanario.app.security import LocalOnlyBoundary
app.include_router(app_router)
app.add_middleware(LocalOnlyBoundary)
# Produto unificado: a interface oficial fica em web/app e conversa com o nucleo cognitivo.
from campanario.nucleo_integracao import core_router
from campanario.produto_api import router as produto_router
_core_router = core_router()
if _core_router is not None:
    app.include_router(_core_router)
app.include_router(produto_router)
_web_root = Path(__file__).with_name("web")
_web_app = _web_root / "app"
_web_assets = _web_root / "assets"


def _web_index_response(path: Path) -> FileResponse:
    return FileResponse(
        path,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/", include_in_schema=False)
def web_ui() -> FileResponse:
    return _web_index_response(_web_app / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(_web_app / "ds" / "sigil.svg", media_type="image/svg+xml")


@app.get("/ui-assets/{filename}", include_in_schema=False)
def web_asset(filename: str) -> FileResponse:
    allowed = {f"{agent}_{state}.svg" for agent in ("morgana", "todd", "campanario") for state in ("idle", "thinking", "speaking")}
    if filename not in allowed:
        from fastapi import HTTPException
        raise HTTPException(status_code=404)
    return FileResponse(_web_assets / filename, headers={"Cache-Control": "no-cache"})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

def _utilities_response(frame_ancestors: str) -> FileResponse:
    # R2.6: isolate the sensitive utilities UI from inline script execution and framing.
    # Styles remain inline-compatible because the existing Dark Matter UI uses style attrs.
    headers = {
        "Content-Security-Policy": (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; img-src 'self' data:; font-src 'self' data:; "
            f"base-uri 'none'; object-src 'none'; frame-ancestors {frame_ancestors}; form-action 'self'"
        ),
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }
    return FileResponse(Path(__file__).with_name("web") / "ferramentas.html", headers=headers)


@app.get("/ferramentas")
def utilities_page():
    return _utilities_response("'none'")


@app.get("/ferramentas/embutido")
def utilities_embedded_page():
    """Mesma central, embutida no shell do produto (somente pela propria origem: frame-ancestors 'self')."""
    return _utilities_response("'self'")

@app.get("/ferramentas.css", include_in_schema=False)
def utilities_css():
    return FileResponse(Path(__file__).with_name("web") / "ferramentas.css", media_type="text/css")

@app.get("/ferramentas.js", include_in_schema=False)
def utilities_js():
    return FileResponse(Path(__file__).with_name("web") / "ferramentas.js", media_type="application/javascript")


@app.get("/health/live")
def live():
    from campanario.nucleo_integracao import core
    return {"app": "campanario", "nucleo_carregado": core.loaded}

from fastapi.staticfiles import StaticFiles
app.mount("/static", StaticFiles(directory=Path(__file__).with_name("web") / "static"), name="frontend-static")
class _SemCacheHeuristico(StaticFiles):
    """M16.3.1: sem Cache-Control o navegador podia reaproveitar o JS de uma versao anterior (o `?v=` do index e
    fixo), e a interface rodava sem as correcoes da entrega. `no-cache` revalida a cada carga (ETag: 304 barato)."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


app.mount("/app", _SemCacheHeuristico(directory=_web_app), name="product-ui")

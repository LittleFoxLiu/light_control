"""Local-only HTTP API and static interface for the light controller."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from led_control.controller import LightController
from led_control.storage import SettingsStore

from .assets import render_index
from .schemas import PowerRequest, SettingsPatch
from .voice import register_voice
from .eq_presets import register_eq_presets
from .music_tuning import register_music_tuning
from led_control.voice.background import BackgroundVoice


def create_app(controller=None, voice=None, *, background_voice=True):
    production = controller is None
    controller = controller or LightController(
        store=SettingsStore(
            Path(__file__).resolve().parents[2] / "data" / "settings.json"
        )
    )

    @asynccontextmanager
    async def lifespan(app):
        restore = asyncio.create_task(controller.restore_saved_state()) if production else None
        try:
            if voice.enabled:
                await voice.start()
            yield
        finally:
            if restore:
                restore.cancel()
                try:
                    await restore
                except asyncio.CancelledError:
                    pass
            await voice.close()
            await controller.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.controller = controller
    voice = voice or BackgroundVoice(
        controller,
        auto_start=production and background_voice,
        path=Path(__file__).resolve().parents[2] / "data" / "voice-settings.json"
        if production and background_voice
        else None,
    )
    register_voice(app, controller, voice)
    register_music_tuning(app, controller)
    register_eq_presets(app, Path(__file__).resolve().parents[2] / "data/eq-presets.json" if production else None)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @app.middleware("http")
    async def local_commands(request: Request, call_next):
        if request.method in ("POST", "PATCH"):
            if request.headers.get("x-light-control") != "1":
                return JSONResponse(
                    {"detail": "Use the local light interface."}, status_code=403
                )
        response = await call_next(request)
        if request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    @app.get("/api/health")
    async def health():
        return {"app": "light-bar-controller", "version": 3}

    @app.post("/api/stop")
    async def stop_server(background: BackgroundTasks):
        callback = getattr(app.state, "stop_callback", None)
        if callback is None:
            raise HTTPException(503, "Stop is only available in the local server.")
        background.add_task(callback)
        return {"stopping": True}

    @app.get("/api/state")
    async def state():
        return controller.snapshot()

    @app.get("/api/outputs")
    async def audio_outputs():
        try:
            return [
                {"id": key, "name": name}
                for key, name in await asyncio.to_thread(controller.audio_outputs)
            ]
        except Exception as error:
            raise HTTPException(503, "Audio outputs are unavailable.") from error

    @app.post("/api/connect")
    async def connection():
        try:
            return await controller.reconnect()
        except Exception as error:
            raise HTTPException(
                503, "Cannot connect. Close the phone app, power the light, then retry."
            ) from error

    @app.post("/api/power")
    async def power(request: PowerRequest):
        try:
            return await controller.set_power(request.power)
        except Exception as error:
            raise HTTPException(
                503, "Power change failed. Check the light connection and retry."
            ) from error

    @app.patch("/api/settings")
    async def settings(patch: SettingsPatch):
        changes = patch.model_dump(exclude_unset=True)
        if any(value is None for key, value in changes.items() if key != "output"):
            raise HTTPException(422, "Settings cannot be empty.")
        try:
            return await controller.apply(changes)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except Exception as error:
            raise HTTPException(
                503, "Light did not respond. Check the connection and try again."
            ) from error

    assets = Path(__file__).resolve().parents[2] / "web"

    @app.get("/")
    async def home():
        return HTMLResponse(render_index(assets), headers={"Cache-Control": "no-store"})

    app.mount("/static", StaticFiles(directory=assets), name="static")
    return app

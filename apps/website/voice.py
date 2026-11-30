"""Control/monitor background voice; browser closure never stops listening."""

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool, Field
from led_control.voice.background import BackgroundVoice
from led_control.voice.commands import evaluate_command


class Toggle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


class CommandTest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=200)


class CustomCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keyword: str = Field(min_length=1, max_length=60)
    settings: dict


class CustomCommands(BaseModel):
    model_config = ConfigDict(extra="forbid")
    commands: list[CustomCommand] = Field(max_length=50)
    removed_defaults: list[str] = Field(default_factory=list, max_length=50)


def register_voice(app, controller, listener=None):
    listener = listener or BackgroundVoice(controller)
    app.state.voice = listener

    @app.get("/api/voice")
    async def info():
        return listener.snapshot()

    @app.post("/api/voice/listening")
    async def listening(request: Toggle):
        try:
            if request.enabled:
                await listener.start()
            else:
                await listener.pause()
            listener.save()
            return listener.snapshot()
        except Exception as error:
            raise HTTPException(503, str(error)) from error

    @app.post("/api/voice/test-mode")
    async def test_mode(request: Toggle):
        listener.test_only = request.enabled
        listener.save()
        return listener.snapshot()

    @app.post("/api/voice/test")
    async def command_test(request: CommandTest):
        decision = evaluate_command(request.text, listener.commands.aliases)
        return {**decision, "executed": False}

    @app.get("/api/voice/commands")
    async def custom_commands():
        return listener.commands.snapshot()

    @app.post("/api/voice/commands")
    async def save_commands(request: CustomCommands):
        try:
            return await listener.update_commands([row.model_dump() for row in request.commands], request.removed_defaults)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except Exception as error:
            raise HTTPException(503, "Commands could not be activated: " + str(error)) from error

    return listener

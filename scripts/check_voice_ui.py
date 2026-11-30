"""Check direct-command voice monitoring without audio capture or light writes."""

import json
import os
from playwright.sync_api import sync_playwright
from led_control.voice.commands import evaluate_command

URL = os.environ.get("LIGHTBAR_TEST_URL", "http://127.0.0.1:8765")


def main():
    state = {
        "enabled": True, "listening": True, "ready": True,
        "requires_prefix": False, "test_only": False,
        "microphone": "Test microphone", "transcript": "",
        "message": "Listening.", "phrases": ["light on", "red light"],
        "error": None,
    }
    events, errors = [], []

    def route_voice(route):
        path = route.request.url.split("/api/voice")[-1]
        if route.request.method == "GET":
            data = state
        else:
            body = route.request.post_data_json
            events.append(path)
            if path == "/test":
                data = {**evaluate_command(body["text"]), "executed": False}
            else:
                if path == "/listening":
                    state["listening"] = body["enabled"]
                if path == "/test-mode":
                    state["test_only"] = body["enabled"]
                data = state
        route.fulfill(content_type="application/json", body=json.dumps(data))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/api/voice**", route_voice)
        page.goto(URL)
        page.locator(".voice-panel > summary").click()
        page.get_by_role("button", name="Pause listening").wait_for()
        for text, expected in [
            ("light on", "Recognized: light on."),
            ("red light", "Recognized: red light."),
            ("command", "Unknown command."),
            ("command light on", "Unknown command."),
            ("please light on", "Unknown command."),
        ]:
            page.locator("#voice-test-input").fill(text)
            page.get_by_role("button", name="Test command", exact=True).click()
            page.wait_for_function("expected=>document.querySelector('#voice-test-result').textContent===expected", arg=expected)
        state["transcript"] = "light on"
        state["decision"] = evaluate_command("light on")
        page.wait_for_function("document.querySelector('#voice-test-result').textContent==='Recognized: light on.'")
        assert "Prefix" not in page.locator(".voice-panel").inner_text()
        page.locator("#voice-test-only").check()
        page.wait_for_function("document.querySelector('#voice-test-only').checked")
        for width, height in [(1366, 768), (1280, 720), (1024, 768)]:
            page.set_viewport_size({"width": width, "height": height})
            assert page.evaluate("document.documentElement.scrollHeight") <= height
        page.close()
        browser.close()
        assert state["listening"] and "/listening" not in events
        assert not errors, errors
    print("Direct-command text and microphone feedback, test-only, compact layout and browser-independent listening passed.")


if __name__ == "__main__":
    main()

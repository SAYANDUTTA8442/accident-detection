"""
Smart Accident Detection System — Hardware Simulator
======================================================

Simulates the combined behavior of Arduino.ino (UNO) + esp.ino (ESP32)
so a frontend app can be built and tested without physical hardware.

State machine mirrors the firmware exactly:

  IDLE
    -> vibration pulses (x3 confirm) -> COUNTDOWN (10s cancellable)
  COUNTDOWN
    -> cancel button pressed         -> IDLE (cancelled)
    -> timer expires                 -> ACCIDENT (confirmed)
  ACCIDENT
    -> Telegram alert "sent" (simulated, logged only)
    -> phone trigger pulsed (simulated)
    -> stays ACCIDENT until /api/clear is called (mirrors ESP32's
       accidentActive, which in the real firmware only clears on
       receiving "CLEAR" from the UNO)

Also simulates the two ultrasonic sensors (left/right) on a timer,
purely for dashboard/frontend realism — values can be overridden
via the API to simulate an object approaching.

Run:
    pip install -r requirements.txt
    uvicorn app:app --reload --port 8000

Endpoints (see README.md for full docs):
    GET  /api/status              -> same JSON shape as the real ESP32 /status
    GET  /api/state                -> full simulator state (extra debug fields)
    POST /api/vibration            -> simulate one vibration pulse
    POST /api/vibration/burst      -> simulate 3 pulses at once (instant trigger)
    POST /api/button               -> simulate the physical cancel button
    POST /api/clear                -> manually clear an active accident (dev-only helper)
    POST /api/ultrasonic            -> override left/right distance readings
    POST /api/reset                 -> reset simulator to a clean idle state
    WS   /ws                        -> live state push, ~1x/sec
"""

import asyncio
import time
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# =====================================================
# CONFIG (mirrors firmware constants)
# =====================================================

COUNTDOWN_TIME_S = 10
OBJECT_DISTANCE_CM = 100
VIBRATION_CONFIRM_COUNT = 3
PHONE_TRIGGER_TIME_S = 1

LOCATION_LATITUDE = "23.9395348"
LOCATION_LONGITUDE = "88.2535131"
GOOGLE_MAPS_URL = f"https://www.google.com/maps?q={LOCATION_LATITUDE},{LOCATION_LONGITUDE}"

# =====================================================
# STATE
# =====================================================


class SystemState:
    def __init__(self):
        self.reset()

    def reset(self):
        # --- UNO-side state ---
        self.countdown_active = False
        self.countdown_start: Optional[float] = None
        self.countdown_remaining = COUNTDOWN_TIME_S
        self.vibration_count = 0
        self.left_distance = 999
        self.right_distance = 999
        self.left_object = False
        self.right_object = False
        self.phone_triggering = False

        # --- ESP32-side state (this is what the real /status exposes) ---
        self.accident_active = False
        self.telegram_alert_sent = False
        self.wifi_connected = True  # always "connected" in sim

        # --- meta ---
        self.last_event: Optional[str] = None
        self.last_event_at: Optional[str] = None
        self.log: list[str] = []

    def push_log(self, msg: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        entry = f"[{stamp}] {msg}"
        self.log.append(entry)
        self.log = self.log[-100:]  # keep last 100 lines
        self.last_event = msg
        self.last_event_at = stamp
        print(entry)


state = SystemState()
state_lock = asyncio.Lock()

# =====================================================
# APP
# =====================================================

app = FastAPI(title="Smart Accident System Simulator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev only — tighten before shipping
    allow_methods=["*"],
    allow_headers=["*"],
)

connected_sockets: list[WebSocket] = []

# =====================================================
# CORE STATE TRANSITIONS (mirror firmware functions)
# =====================================================


async def start_countdown():
    """Mirrors Arduino.ino startCountdown()"""
    state.countdown_active = True
    state.countdown_start = time.time()
    state.countdown_remaining = COUNTDOWN_TIME_S
    state.push_log("POSSIBLE ACCIDENT DETECTED — 10s cancellation window started")


async def cancel_accident():
    """Mirrors Arduino.ino cancelAccident() + esp.ino handleClear()"""
    state.countdown_active = False
    state.countdown_start = None
    state.vibration_count = 0
    state.accident_active = False
    state.telegram_alert_sent = False
    state.push_log("ACCIDENT CANCELLED — CLEAR sent to ESP32, system safe")


async def trigger_accident():
    """Mirrors Arduino.ino triggerAccident() + esp.ino handleAccident()/sendTelegramAlert()"""
    state.countdown_active = False
    state.countdown_start = None
    state.accident_active = True
    state.push_log("!!! ACCIDENT CONFIRMED !!! — signal sent to ESP32")

    if not state.wifi_connected:
        state.push_log("WiFi unavailable — Telegram alert NOT sent")
        return

    # Simulate Telegram send
    await asyncio.sleep(0.3)
    state.telegram_alert_sent = True
    state.push_log(f"Telegram alert sent — location {LOCATION_LATITUDE},{LOCATION_LONGITUDE}")

    # Simulate phone trigger pulse
    state.phone_triggering = True
    await asyncio.sleep(PHONE_TRIGGER_TIME_S)
    state.phone_triggering = False
    state.push_log("Phone trigger pulse completed")


async def register_vibration_pulse():
    """Mirrors Arduino.ino checkVibration()"""
    if state.countdown_active or state.accident_active:
        return
    state.vibration_count += 1
    state.push_log(f"Vibration detected ({state.vibration_count}/{VIBRATION_CONFIRM_COUNT})")
    if state.vibration_count >= VIBRATION_CONFIRM_COUNT:
        state.vibration_count = 0
        await start_countdown()


# =====================================================
# BACKGROUND LOOP — countdown timer + broadcast
# =====================================================


async def background_loop():
    while True:
        async with state_lock:
            if state.countdown_active and state.countdown_start is not None:
                elapsed = time.time() - state.countdown_start
                remaining = max(0, COUNTDOWN_TIME_S - int(elapsed))
                if remaining != state.countdown_remaining:
                    state.countdown_remaining = remaining
                if elapsed >= COUNTDOWN_TIME_S:
                    await trigger_accident()

            # object detection flags stay in sync with distance overrides
            state.left_object = state.left_distance <= OBJECT_DISTANCE_CM
            state.right_object = state.right_distance <= OBJECT_DISTANCE_CM

        await broadcast_state()
        await asyncio.sleep(1)


async def broadcast_state():
    if not connected_sockets:
        return
    payload = build_full_state()
    dead = []
    for ws in connected_sockets:
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        connected_sockets.remove(ws)


def build_status_json():
    """Exact shape of the real ESP32's GET /status response."""
    return {
        "accident": state.accident_active,
        "telegram": state.telegram_alert_sent,
        "wifi": state.wifi_connected,
        "latitude": LOCATION_LATITUDE,
        "longitude": LOCATION_LONGITUDE,
        "maps": GOOGLE_MAPS_URL,
    }


def build_full_state():
    """Extra fields useful for frontend dev (not present on real ESP32, but
    handy while building the UI — e.g. countdown timer, sensor readings)."""
    return {
        **build_status_json(),
        "countdownActive": state.countdown_active,
        "countdownRemaining": state.countdown_remaining,
        "vibrationCount": state.vibration_count,
        "leftDistance": state.left_distance,
        "rightDistance": state.right_distance,
        "leftObject": state.left_object,
        "rightObject": state.right_object,
        "phoneTriggering": state.phone_triggering,
        "lastEvent": state.last_event,
        "lastEventAt": state.last_event_at,
    }


def get_lan_ip() -> str:
    """Best-effort detection of the machine's LAN IP (the one other devices
    on the same WiFi/network would use to reach this server), so we can
    print something more useful than '0.0.0.0' on startup."""
    import socket

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Doesn't actually send any traffic — just asks the OS which
        # local interface it would use to reach an external address.
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


@app.on_event("startup")
async def on_startup():
    state.push_log("Simulator started — system idle, monitoring...")
    lan_ip = get_lan_ip()
    print("=" * 50)
    print("  Smart Accident System Simulator is running")
    print(f"  Local:   http://127.0.0.1:8000")
    print(f"  Network: http://{lan_ip}:8000")
    print("  (use the Network URL to reach this from your")
    print("   phone or another device on the same WiFi)")
    print("=" * 50)
    asyncio.create_task(background_loop())


# =====================================================
# REQUEST MODELS
# =====================================================


class UltrasonicOverride(BaseModel):
    side: str = Field(..., description="'left' or 'right'")
    distance_cm: int = Field(..., ge=0, le=999)


class WifiOverride(BaseModel):
    connected: bool


# =====================================================
# ROUTES
# =====================================================


@app.get("/api/status")
async def get_status():
    """Matches the real ESP32's GET /status exactly — point your frontend
    here first, then repoint at the real device IP later with no changes."""
    return build_status_json()


@app.get("/api/state")
async def get_state():
    """Full simulator state, including fields only available in the sim."""
    async with state_lock:
        return build_full_state()


@app.get("/api/log")
async def get_log():
    return {"log": state.log}


@app.post("/api/vibration")
async def simulate_vibration():
    """Simulate a single vibration sensor pulse (call 3x to trigger countdown,
    or use /api/vibration/burst to do it in one call)."""
    async with state_lock:
        await register_vibration_pulse()
        result = build_full_state()
    await broadcast_state()
    return result


@app.post("/api/vibration/burst")
async def simulate_vibration_burst():
    """Simulate 3 confirmed vibration pulses at once -> immediately starts countdown."""
    async with state_lock:
        for _ in range(VIBRATION_CONFIRM_COUNT):
            await register_vibration_pulse()
        result = build_full_state()
    await broadcast_state()
    return result


@app.post("/api/button")
async def simulate_button():
    """Simulate pressing the physical RESET_BUTTON — only has an effect
    during an active countdown, exactly like the real firmware."""
    async with state_lock:
        if state.countdown_active:
            await cancel_accident()
        else:
            state.push_log("Cancel button pressed — no active countdown, ignored")
        result = build_full_state()
    await broadcast_state()
    return result


@app.post("/api/clear")
async def simulate_clear():
    """Dev-only convenience: manually clear an active/confirmed accident.
    (In the real firmware, ESP32's accidentActive only clears via a
    'CLEAR' serial message from the UNO, which only happens through the
    cancel button during countdown — there's no clear path after a fully
    confirmed accident. This endpoint exists purely so you can reset the
    simulator's UI state while developing, without restarting it.)"""
    async with state_lock:
        state.accident_active = False
        state.telegram_alert_sent = False
        state.push_log("Accident state manually cleared (simulator dev helper)")
        result = build_full_state()
    await broadcast_state()
    return result


@app.post("/api/ultrasonic")
async def set_ultrasonic(payload: UltrasonicOverride):
    """Override a distance reading to simulate an object approaching."""
    async with state_lock:
        if payload.side not in ("left", "right"):
            return {"error": "side must be 'left' or 'right'"}
        if payload.side == "left":
            state.left_distance = payload.distance_cm
            state.left_object = state.left_distance <= OBJECT_DISTANCE_CM
        else:
            state.right_distance = payload.distance_cm
            state.right_object = state.right_distance <= OBJECT_DISTANCE_CM
        state.push_log(f"{payload.side.upper()} distance set to {payload.distance_cm}cm")
        result = build_full_state()
    await broadcast_state()
    return result


@app.post("/api/wifi")
async def set_wifi(payload: WifiOverride):
    """Simulate WiFi dropping, to test frontend's offline handling."""
    async with state_lock:
        state.wifi_connected = payload.connected
        state.push_log(f"WiFi {'connected' if payload.connected else 'disconnected'} (simulated)")
        result = build_full_state()
    await broadcast_state()
    return result


@app.post("/api/reset")
async def reset_system():
    """Reset the whole simulator to a clean idle state."""
    async with state_lock:
        state.reset()
        state.push_log("Simulator reset — system idle")
        result = build_full_state()
    await broadcast_state()
    return result


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Live push of full state, ~1x/sec, plus immediately on any change."""
    await websocket.accept()
    connected_sockets.append(websocket)
    try:
        async with state_lock:
            await websocket.send_json(build_full_state())
        while True:
            # keep the connection open; we don't need incoming messages,
            # but reading keeps disconnects detectable
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        if websocket in connected_sockets:
            connected_sockets.remove(websocket)


# =====================================================
# ENTRYPOINT — run directly with `python app.py`
# =====================================================
#
# Binds to 0.0.0.0 so the simulator is reachable from other
# devices on the same network (e.g. testing a mobile frontend
# against your PC's LAN IP), not just localhost.
#
# Equivalent to running:
#   uvicorn app:app --host 0.0.0.0 --port 8000 --reload
#
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)

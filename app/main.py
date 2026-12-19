import asyncio
import os
import secrets
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup, WebAppInfo
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.security import validate_telegram_init_data

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
ALLOWED_ORIGINS = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "*").split(",") if x.strip()]
bot = Bot(BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()

# Single-process MVP state. Move this state to Redis before running multiple instances.
connections: dict[int, WebSocket] = {}
waiting: dict[int, dict[str, Any]] = {}
partners: dict[int, int] = {}
blocked: dict[int, set[int]] = defaultdict(set)
reports: list[dict[str, Any]] = []

COUNTRIES = {
    "Palestine", "Jordan", "Egypt", "Saudi Arabia", "United Arab Emirates",
    "Turkey", "Lebanon", "Morocco", "Algeria", "Tunisia", "Iraq",
    "United States", "United Kingdom", "Germany", "France", "Spain",
    "Italy", "Canada", "Brazil", "India", "Pakistan", "Indonesia", "Japan"
}


@dp.message(CommandStart())
async def start_handler(message):
    if not WEBAPP_URL:
        await message.answer("OmeLink is being prepared. Please try again soon.")
        return
    keyboard = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Open OmeLink", web_app=WebAppInfo(url=WEBAPP_URL))]],
        resize_keyboard=True,
    )
    await message.answer(
        "Welcome to OmeLink! Meet the World. One Tap Away.\n\n"
        "Tap below to start a random video chat. Be respectful and protect your privacy.",
        reply_markup=keyboard,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    polling_task = asyncio.create_task(dp.start_polling(bot)) if bot else None
    yield
    if polling_task:
        polling_task.cancel()
        try:
            await polling_task
        except asyncio.CancelledError:
            pass
    if bot:
        await bot.session.close()


app = FastAPI(title="OmeLink API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if "*" in ALLOWED_ORIGINS else ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


def authenticate(init_data: str) -> dict:
    if not BOT_TOKEN:
        raise ValueError("Server BOT_TOKEN is not configured")
    return validate_telegram_init_data(init_data, BOT_TOKEN)


@app.get("/")
async def index():
    return FileResponse("app/static/index.html")


@app.get("/health")
async def health():
    return {"ok": True, "service": "OmeLink", "version": "0.1.0"}


@app.post("/api/auth")
async def auth(payload: dict):
    try:
        user = authenticate(str(payload.get("initData", "")))
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=401)
    return {"ok": True, "user": {"id": user["id"], "first_name": user.get("first_name", "Guest")}}


def compatible(a: dict, b: dict) -> bool:
    if a["id"] == b["id"]:
        return False
    if b["id"] in blocked[a["id"]] or a["id"] in blocked[b["id"]]:
        return False
    if a["gender_pref"] not in ("any", b["gender"]):
        return False
    if b["gender_pref"] not in ("any", a["gender"]):
        return False
    if a["country_pref"] and a["country_pref"] != b["country"]:
        return False
    if b["country_pref"] and b["country_pref"] != a["country"]:
        return False
    return True


async def send_to(user_id: int, data: dict):
    socket = connections.get(user_id)
    if socket:
        try:
            await socket.send_json(data)
        except Exception:
            pass


async def end_pair(user_id: int, reason: str = "ended"):
    partner_id = partners.pop(user_id, None)
    if partner_id is not None:
        partners.pop(partner_id, None)
        await send_to(partner_id, {"type": "partner_left", "reason": reason})


async def find_match(user_id: int):
    own = waiting.get(user_id)
    if not own:
        return
    for candidate_id, candidate in list(waiting.items()):
        if candidate_id == user_id or not compatible(own, candidate):
            continue
        if candidate_id not in connections:
            waiting.pop(candidate_id, None)
            continue
        waiting.pop(user_id, None)
        waiting.pop(candidate_id, None)
        room = secrets.token_urlsafe(12)
        partners[user_id] = candidate_id
        partners[candidate_id] = user_id
        initiator = min(user_id, candidate_id)
        await send_to(user_id, {"type": "matched", "room": room, "initiator": user_id == initiator})
        await send_to(candidate_id, {"type": "matched", "room": room, "initiator": candidate_id == initiator})
        return


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    try:
        user = authenticate(ws.query_params.get("initData", ""))
    except Exception:
        await ws.close(code=4401)
        return
    user_id = int(user["id"])
    await ws.accept()
    old_socket = connections.get(user_id)
    if old_socket and old_socket is not ws:
        try:
            await old_socket.close(code=4001)
        except Exception:
            pass
    connections[user_id] = ws
    await ws.send_json({"type": "ready"})
    try:
        while True:
            message = await ws.receive_json()
            kind = message.get("type")
            if kind == "find":
                await end_pair(user_id, "next")
                waiting.pop(user_id, None)
                gender = message.get("gender")
                gender_pref = message.get("gender_pref", "any")
                country = str(message.get("country", ""))[:80]
                country_pref = str(message.get("country_pref", ""))[:80]
                if message.get("adult_confirmed") is not True:
                    await ws.send_json({"type": "error", "message": "You must confirm that you are 18 or older to use OmeLink."})
                    continue
                if gender not in ("male", "female") or gender_pref not in ("male", "female", "any"):
                    await ws.send_json({"type": "error", "message": "Choose your gender and matching preference."})
                    continue
                if country not in COUNTRIES or (country_pref and country_pref not in COUNTRIES):
                    await ws.send_json({"type": "error", "message": "Choose a valid country."})
                    continue
                waiting[user_id] = {
                    "id": user_id, "gender": gender, "gender_pref": gender_pref,
                    "country": country, "country_pref": country_pref, "since": time.time()
                }
                await ws.send_json({"type": "searching"})
                await find_match(user_id)
            elif kind in ("offer", "answer", "ice", "chat"):
                partner_id = partners.get(user_id)
                if partner_id is not None:
                    payload = {"type": kind, "from": user_id}
                    if kind == "chat":
                        payload["text"] = str(message.get("text", ""))[:1000]
                    else:
                        payload["data"] = message.get("data")
                    await send_to(partner_id, payload)
            elif kind == "next":
                await end_pair(user_id, "next")
                waiting.pop(user_id, None)
            elif kind == "end":
                await end_pair(user_id, "ended")
                waiting.pop(user_id, None)
                await ws.send_json({"type": "ended"})
            elif kind == "block":
                partner_id = partners.get(user_id)
                if partner_id is not None:
                    blocked[user_id].add(partner_id)
                    await end_pair(user_id, "blocked")
                waiting.pop(user_id, None)
                await ws.send_json({"type": "blocked"})
            elif kind == "report":
                partner_id = partners.get(user_id)
                if partner_id is not None:
                    reports.append({"reporter": user_id, "reported": partner_id, "created_at": time.time()})
                    await end_pair(user_id, "reported")
                waiting.pop(user_id, None)
                await ws.send_json({"type": "reported"})
    except WebSocketDisconnect:
        pass
    finally:
        if connections.get(user_id) is ws:
            connections.pop(user_id, None)
            waiting.pop(user_id, None)
            await end_pair(user_id, "disconnected")

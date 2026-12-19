# OmeLink

**Meet the World. One Tap Away.**

OmeLink is a Telegram Mini App for random one-to-one video conversations, instant rematching, text chat, and country/gender preferences.

## MVP features in this repository

- Telegram Mini App authentication using Telegram's signed `initData`.
- 18+ self-confirmation gate, checked by both the web client and matching server.
- Random one-to-one matchmaking with self-declared gender and mutual gender preferences.
- User country and preferred match country.
- WebRTC peer-to-peer audio/video with WebSocket signaling.
- Text chat, camera/microphone controls, Next, End, Block, and Report actions.
- Telegram bot `/start` button that opens the Mini App.

## Local development

Requires Python 3.11+.

1. Copy `.env.example` to `.env`.
2. Set `BOT_TOKEN` using the token from @BotFather.
3. Set `WEBAPP_URL` to the public HTTPS URL where this app is hosted.
4. Install and run:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The Mini App must be served over HTTPS and opened from the Telegram bot. Camera and microphone access require browser permission.

## Deploy with Render

This repository includes a `render.yaml` blueprint. Create a Render Blueprint from this repository, then set the service environment variables:

- `BOT_TOKEN`: token from @BotFather (keep it private).
- `WEBAPP_URL`: the deployed HTTPS service URL.

After deployment, set the bot's Mini App domain in @BotFather and test the `/start` button.

## Important MVP limitations — not ready for public launch yet

- WebRTC currently uses a public STUN server only. Add a properly configured TURN service for reliable connections across restrictive networks.
- Matchmaking, block lists, and reports are held in process memory. They are lost on restart and do not work across multiple server instances. Move state to Redis and persistent storage before scaling.
- Reports are recorded in memory only; a real moderation queue and review process are still required.
- Gender and age are self-declared. The 18+ checkbox is not identity or age verification.
- Add rate limits, abuse prevention, privacy/terms pages, data-retention rules, and operational monitoring before public release.
- The application server handles signaling, not the video stream. Video/audio is peer-to-peer unless a TURN relay is needed.


import os
import secrets
from urllib.parse import urlencode

import requests
from flask import Flask, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", secrets.token_hex(32))

CLIENT_ID = os.environ.get("DISCORD_CLIENT_ID")
CLIENT_SECRET = os.environ.get("DISCORD_CLIENT_SECRET")
REDIRECT_URI = os.environ.get("DISCORD_REDIRECT_URI")

API = "https://discord.com/api/v10"


@app.route("/")
def home():
    return render_template(
        "index.html",
        user=session.get("user"),
        guilds=session.get("guilds", [])
    )


@app.route("/login")
def login():
    if not all([CLIENT_ID, CLIENT_SECRET, REDIRECT_URI]):
        return "OAuth setup incomplete. Check Render environment variables.", 503

    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state

    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": "identify guilds",
        "state": state
    }

    return redirect(
        "https://discord.com/oauth2/authorize?" + urlencode(params)
    )


@app.route("/callback")
def callback():
    if request.args.get("state") != session.pop("oauth_state", None):
        return "Invalid login state. Please try again.", 400

    code = request.args.get("code")

    if not code:
        return "Discord login cancelled.", 400

    response = requests.post(
        f"{API}/oauth2/token",
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI
        },
        timeout=20
    )

    if not response.ok:
        return "Discord authentication failed.", 400

    access_token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    user_response = requests.get(
        f"{API}/users/@me",
        headers=headers,
        timeout=20
    )

    guild_response = requests.get(
        f"{API}/users/@me/guilds",
        headers=headers,
        timeout=20
    )

    if not user_response.ok or not guild_response.ok:
        return "Unable to load Discord account.", 400

    session["user"] = user_response.json()

    session["guilds"] = [
        guild for guild in guild_response.json()
        if (
            int(guild.get("permissions", "0")) & 0x20
            or int(guild.get("permissions", "0")) & 0x8
        )
    ]

    return redirect(url_for("home"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )

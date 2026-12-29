
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# ==============================
# BOT INFORMATION
# ==============================

BOT_NAME = "Nayoa 2.0 Premium"
VERSION = "2.0.0"

# ==============================
# BOT PREFIXES
# ==============================

PREFIX = ("$", "?")

# ==============================
# BOT TOKEN
# ==============================

TOKEN = os.getenv("DISCORD_TOKEN")

# ==============================
# OWNER INFORMATION
# ==============================

OWNER_ID = 1504060916575113307

# ==============================
# DATABASE
# ==============================

DATABASE_PATH = os.getenv(
    "DATABASE_PATH",
    "database/nayoa.db"
)

# ==============================
# ENVIRONMENT
# ==============================

ENVIRONMENT = os.getenv("ENVIRONMENT", "production")

# ==============================
# FEATURES
# ==============================

PREMIUM_ENABLED = True
AI_ENABLED = True
MUSIC_ENABLED = True
ECONOMY_ENABLED = True
SHOP_ENABLED = True
TICKETS_ENABLED = True
GAMES_ENABLED = True
MODERATION_ENABLED = True

# ==============================
# BOT STATUS
# ==============================

STATUS_TEXT = "Nayoa 2.0 Premium | $help | ?help"

# ==============================
# OWNER CHECK
# ==============================

def is_owner(user_id: int) -> bool:
    return user_id == OWNER_ID

# ==============================
# TOKEN VALIDATION
# ==============================

if not TOKEN:
    raise RuntimeError(
        "DISCORD_TOKEN is missing! "
        "Add your bot token to the hosting environment variables."
    )

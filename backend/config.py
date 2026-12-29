"""
Cognify — Configuration Module
Loads environment variables and defines app-wide constants.
"""

import os
from dotenv import load_dotenv

load_dotenv(override=True)

# --- Groq AI Settings ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
GROQ_TOKENS_PER_MINUTE = int(os.getenv("GROQ_TOKENS_PER_MINUTE", "8000"))      # free plan
GROQ_REQUESTS_PER_MINUTE = int(os.getenv("GROQ_REQUESTS_PER_MINUTE", "10"))    # free plan
GROQ_RETRY_ATTEMPTS = 3
GROQ_RETRY_DELAY = 2  # seconds

# --- Server Settings ---
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))

# --- File Upload Settings ---
MAX_FILE_SIZE_MB = 20
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

# --- Storage ---
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATABASE_PATH = os.path.join(_ROOT, "data", "cognify.db")
UPLOADS_PATH = os.path.join(_ROOT, "data", "uploads")

# --- Reading Settings (one part must fit in one minute of the free plan) ---
PART_CHARS = 18000      # paper text in one request
NOTES_CHARS = 14000     # notes sent to write the final result
CHAT_CHARS = 13000      # paper text sent with one question

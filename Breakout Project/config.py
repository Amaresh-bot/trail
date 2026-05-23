import os
from dotenv import load_dotenv

# Load environment variables from .env file if it exists
load_dotenv()

# API Keys
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# App settings
SOP_FILE_PATH = os.getenv("SOP_FILE_PATH", "sop.json")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Verify configurations
def verify_config():
    if not OPENAI_API_KEY and not GROQ_API_KEY:
        print("\n[WARNING] Neither OPENAI_API_KEY nor GROQ_API_KEY environment variables are set.")
        print("Please create a '.env' file in the root of the project and set your key:")
        print("OPENAI_API_KEY=your_openai_key_here")
        print("OR")
        print("GROQ_API_KEY=your_groq_key_here\n")
        return False
    return True

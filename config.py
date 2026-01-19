# --- LLM Configuration ---
# Set the base URL for your local LLM's OpenAI-compatible API.
# If you are using Ollama, this is typically "http://localhost:11434/v1".
LLM_API_BASE_URL = "http://localhost:11434/v1"

# Specify the model you want to use.
# Using the 8B model for faster responses, but 70B is an option for higher quality.
LLM_MODEL_NAME = "llama3.1:8b"


# --- SSH Configuration ---
# It is STRONGLY recommended to use SSH keys for better security.

# Set the username for the SSH connection.
SSH_USERNAME = "genaidevassetv1"

# OPTION 1: Using an SSH Key (Recommended)
# Provide the full path to your private SSH key file (e.g., "/home/user/.ssh/id_rsa").
# Set to None if using a password.
SSH_KEY_PATH = None

# OPTION 2: Using a Password (Less Secure)
# Set this to None if you are using an SSH key.
SSH_PASSWORD = "Genai@123456"


# --- MongoDB Configuration ---
# Connection details for the agent's memory database.
MONGO_URI = "mongodb://localhost:27017/"
MONGO_DATABASE = "MCP_DB"
ALARM_COLLECTION = "alarms"


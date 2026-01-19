# Autonomous AI Agent for System Alarm Resolution (AIOps)

This project implements a sophisticated, autonomous AI agent designed to proactively diagnose and resolve system alarms. The agent leverages local Large Language Models (LLMs), a flexible toolset, and a persistent memory to create an intelligent AIOps system capable of learning from past incidents.



---
## Architecture

The system is built on a robust, decoupled microservices architecture to ensure scalability and maintainability:

* **FastAPI Server (The Front Door):** A high-performance server running on port `8000` that exposes a single `/alarm` endpoint to receive incoming incident alerts. It uses background tasks to delegate work, ensuring it's always responsive.
* **FastMCP Server (The Toolbox):** A standalone server running on port `5004` that hosts the agent's tools. It uses the Model Context Protocol (MCP) to securely expose Python functions to the agent.
* **MongoDB (The Memory):** A NoSQL database that serves as the agent's long-term memory. The agent records every alarm and its resolution, allowing it to learn from history.
* **Ollama Server (The Brain):** Serves local Large Language Models (like Llama 3.1) on port `11434`. The agent consults the LLM for all high-level reasoning and decision-making.

---
## Features

* **Intelligent Tool Selection:** The agent analyzes incoming alarms and uses an LLM to reason about the situation, selecting the most appropriate tool from its arsenal.
* **Multi-Tool Capability:** Equipped with a versatile set of tools for both local and remote diagnostics, as well as database lookups.
* **Persistent Memory:** All alarms and their resolutions are stored in a MongoDB database, allowing the agent to recall past solutions for recurring problems, drastically increasing efficiency.
* **Stateful, Multi-Step Reasoning:** The agent can perform complex, multi-step investigations, such as looking up an alarm's history before deciding whether to perform a new, live investigation.
* **Code-Assisted LLM Interaction:** The system uses a robust hybrid model where Python code handles reliable data preparation, and the LLM focuses on high-level reasoning, minimizing errors and hallucinations.

---
## The Tools

The agent's capabilities are defined by its tools. New Python functions decorated with `@mcp.tool()` in `tools.py` will be automatically discovered and utilized.

| Tool Name | Parameters | Description |
| :--- | :--- | :--- |
| **`get_historical_same_alarm`** | `instance`, `summary` | Checks the MongoDB database for past, successfully resolved alarms that are identical to the current one. This is the agent's first step to see if a known solution already exists. |
| **`get_active_alarm_details`** | `alarmId` | Fetches the complete details of a specific alarm by its ID from the MongoDB database. Useful for enriching sparse alerts. |
| **`fetch_ssh_logs`** | `instance`, `startTime`, `service`| Connects to a **remote** server via SSH to fetch `journalctl` logs. Used for investigating issues on other machines. |
| **`fetch_local_logs`** | `startTime`, `service` | Fetches `journalctl` logs directly from the **local** machine. Used for investigating issues on the agent's own host. |

---
## Technology Stack

* **AI/ML:** Llama 3.1 (8B, 70B), Ollama, Prompt Engineering
* **Backend:** Python, FastAPI, Uvicorn, Asynchronous Programming (Asyncio)
* **Database:** MongoDB, Motor (Async Driver)
* **Protocols/Frameworks:** Model Context Protocol (MCP), FastMCP, REST APIs
* **DevOps & Tools:** SSH, Paramiko, Linux/Ubuntu, `journalctl`, Virtual Environments

---
## Setup and Installation

**1. Prerequisites:**
* Python 3.10+
* A running **MongoDB** instance.
* A running **Ollama** service with a model pulled (e.g., `ollama pull llama3.1:8b`).

**2. Install Dependencies:**
```bash
# Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate

# Install the required Python packages
pip install -r requirements.txt

3. Configure the Agent:
Open the config.py file and update the following settings:
LLM_MODEL_NAME: Set to the Ollama model you wish to use.
SSH_USERNAME & SSH_PASSWORD: The credentials for connecting to remote hosts.
MONGO_URI, MONGO_DATABASE, ALARM_COLLECTION: Ensure these match your MongoDB setup.

How to Run
The system requires two servers to be running simultaneously in separate terminals.
1. Start the Tool Server (Terminal 1):
# Make sure your virtual environment is active
python run_mcp_server.py

2. Start the Main App Server (Terminal 2):
# Make sure your virtual environment is active
uvicorn main:app --host 0.0.0.0 --port 8000

How to Test
Open a third terminal to send test alarms using curl.

1. Test a new, REMOTE alarm (First Run):
This will trigger a full investigation and save the result to the database.

curl -X POST "http://localhost:8000/alarm" \
-H "Content-Type: application/json" \
-d '{
    "alarmId": "ALM-REMOTE-TEST-002",
    "summary": "Failed login on remote production server",
    "description": "The system has detected 5 consecutive failed SSH login attempts from an unknown IP.",
    "severity": "High",
    "instance": "10.1.0.5",
    "raisedTime": "'$(date -u +"%Y-%m-%dT%H:%M:%SZ")'"
}'


2. Test the Agent's Memory (Second Run):
Run the exact same command again. This time, the agent should find the previous solution in its MongoDB memory and resolve the issue almost instantly.

curl -X POST "http://localhost:8000/alarm" \
-H "Content-Type: application/json" \
-d '{
    "alarmId": "ALM-REMOTE-TEST-002",
    "summary": "Failed login on remote production server",
    "description": "The system has detected 5 consecutive failed SSH login attempts from an unknown IP.",
    "severity": "High",
    "instance": "10.1.0.5",
    "raisedTime": "'$(date -u +"%Y-%m-%dT%H:%M:%SZ")'"
}'


3. Test a new, LOCAL Server (Third Run):

curl -X POST "http://localhost:8000/alarm" \
-H "Content-Type: application/json" \
-d '{
    "alarmId": "ALM-LOCAL-TEST-002",
    "summary": "Failed login on the local agent host",
    "description": "The system has detected 5 consecutive failed SSH login attempts from an unknown IP.",
    "severity": "High",
    "instance": "localhost",
    "raisedTime": "'$(date -u +"%Y-%m-%dT%H:%M:%SZ")'"
}'



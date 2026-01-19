import uvicorn
from fastapi import FastAPI, BackgroundTasks, HTTPException
from pydantic import BaseModel
import logging
from typing import Dict, Any

# MCP and tools imports are no longer needed here
from agent import process_alarm_event

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Pydantic Models ---
class Alarm(BaseModel):
    alarmId: str
    summary: str
    description: str
    severity: str
    instance: str
    raisedTime: str

# --- FastAPI Application Setup ---
app = FastAPI(
    title="Autonomous AI Agent for System Alarm Analysis",
    description="Receives system alarms and uses an AI agent to find resolutions.",
    version="1.0.0"
)

# The app.mount line for MCP has been removed.

# --- API Endpoints ---
@app.post("/alarm", status_code=202)
async def trigger_alarm_analysis(alarm: Alarm, background_tasks: BackgroundTasks):
    try:
        logger.info(f"Received alarm: {alarm.alarmId} for instance {alarm.instance}")
        background_tasks.add_task(process_alarm_event, alarm.model_dump())
        return {"message": "Alarm received. AI agent is analyzing the issue.", "alarmId": alarm.alarmId}
    except Exception as e:
        logger.error(f"Error processing alarm {alarm.alarmId}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to start alarm analysis.")

@app.get("/")
def read_root():
    return {"status": "Autonomous AI Agent is running."}

# --- Main Entry Point ---
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)



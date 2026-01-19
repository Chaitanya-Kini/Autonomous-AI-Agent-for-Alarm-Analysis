import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any
import httpx
import motor.motor_asyncio

from fastmcp import Client
from config import (
    LLM_API_BASE_URL, LLM_MODEL_NAME,
    MONGO_URI, MONGO_DATABASE, ALARM_COLLECTION
)

logger = logging.getLogger(__name__)
LLM_CHAT_ENDPOINT = f"{LLM_API_BASE_URL}/chat/completions"

# --- Main Agent Entry Point ---
async def process_alarm_event(alarm: Dict[str, Any]):
    logger.info(f"Agent starting analysis for alarm: {alarm.get('alarmId')}")

    # Step 1: Save initial alarm to DB
    try:
        db_client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URI)
        collection = db_client[MONGO_DATABASE][ALARM_COLLECTION]
        alarm_document = {
            **alarm, "status": "investigating", "createdAt": datetime.now(timezone.utc),
            "updatedAt": datetime.now(timezone.utc), "resolutionPlan": None
        }
        await collection.replace_one({"alarmId": alarm.get("alarmId")}, alarm_document, upsert=True)
        logger.info(f"Saved alarm {alarm.get('alarmId')} to MongoDB.")
        db_client.close()
    except Exception as e:
        logger.error(f"MongoDB save failed: {e}", exc_info=True)

    mcp_client = Client("http://localhost:5004/mcp")
    resolution_plan = "Error: Resolution plan was not generated."

    async with mcp_client:
        try:
            # Step 2: Get available tools
            tools = await mcp_client.list_tools()
            tool_list = [{"name": tool.name, "description": tool.description} for tool in tools]

            # Step 3: Ask LLM to choose strategy
            strategy = await choose_tool_strategy(alarm, tool_list)
            if not strategy:
                logger.warning("LLM did not return a valid strategy.")
                return

            # Step 4: Execute selected tools
            tool_outputs = {}
            for step in strategy:
                tool_name = step.get("tool_name")
                args = step.get("args", {})
                logger.info(f"Executing tool '{tool_name}' with args: {args}")
                result = await mcp_client.call_tool(tool_name, args)
                tool_outputs[tool_name] = result.content[0].text if result and not result.is_error and result.content else "No output."

            # Step 5: Ask LLM to generate resolution plan
            resolution_plan = await generate_resolution_plan(alarm, tool_outputs)

            # Step 6: Save final resolution to DB
            db_client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URI)
            collection = db_client[MONGO_DATABASE][ALARM_COLLECTION]
            await collection.update_one(
                {"alarmId": alarm.get("alarmId")},
                {"$set": {
                    "status": "resolved",
                    "resolutionPlan": resolution_plan,
                    "updatedAt": datetime.now(timezone.utc)
                }}
            )
            logger.info(f"Updated alarm {alarm.get('alarmId')} with resolution plan.")
            db_client.close()

            # Print final plan
            print("\n" + "="*80)
            print(f"✅ Final Resolution Plan for Alarm ID: {alarm.get('alarmId')}")
            print("="*80)
            print(resolution_plan)
            print("="*80 + "\n")

        except Exception as e:
            logger.error(f"Agent processing failed: {e}", exc_info=True)

# --- LLM Strategy Selection ---
async def choose_tool_strategy(alarm: Dict[str, Any], tool_list: list) -> list | None:
    system_prompt = (
        "You are an autonomous AI system administrator. You have access to diagnostic tools via MCP. "
        "Your task is to analyze the incoming alarm and decide which tools to invoke and in what order. "
        "Each tool requires specific arguments. You must include all required arguments for each tool. "
        "If any argument is missing from the alarm, infer or construct it.\n\n"
        "CRITICAL INSTRUCTIONS:\n"
        "1. Analyze the alarm's 'instance' field to select the single best tool from the provided list based on the tool's description.\n"
        "2. If you choose the 'fetch_ssh_logs' tool, you MUST include the 'instance' argument, copying its value directly from the alarm's 'instance' field.\n"
        "3. If you choose the 'fetch_local_logs' tool, you MUST omit the 'instance' argument.\n"
        "4. For any tool that requires it, you MUST calculate a 'startTime' argument by subtracting exactly 3 minutes from the alarm's 'raisedTime'.\n"
        "5. Do NOT invent or add any extra arguments that are not listed in the tool's schema.\n"
        "6. Your response must be a JSON array of tool calls, each containing 'tool_name' and 'args'."
    )

    prompt = (
        f"Alarm Details:\n{json.dumps(alarm, indent=2)}\n\n"
        f"Available Tools:\n{json.dumps(tool_list, indent=2)}\n\n"
        f"Your response must be a JSON array like this:\n"
        f"[{{\"tool_name\": \"fetch_local_logs\", \"args\": {{\"startTime\": \"2025-09-19T09:57:00Z\"}}}}, ...]"
    )

    payload = {
        "model": LLM_MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.3,
    }

    try:
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(LLM_CHAT_ENDPOINT, json=payload)
            response.raise_for_status()
            raw_content = response.json()['choices'][0]['message']['content']
            logger.debug(f"Raw LLM strategy response: {raw_content}")
            print("\n[DEBUG] Raw LLM Strategy Output:\n", raw_content, "\n")

            parsed = json.loads(raw_content)

            if isinstance(parsed, dict) and "tools" in parsed and isinstance(parsed["tools"], list):
                parsed = parsed["tools"]
            if isinstance(parsed, dict):
                parsed = [parsed]

            if isinstance(parsed, list) and all(isinstance(step, dict) and "tool_name" in step for step in parsed):
                return parsed
            else:
                logger.error("Parsed strategy is not a valid list of tool call dicts.")
                return None

    except (httpx.RequestError, json.JSONDecodeError, IndexError, KeyError) as e:
        logger.error(f"LLM strategy selection failed: {e}", exc_info=True)
        return None

# --- LLM Resolution Plan Generation ---
async def generate_resolution_plan(alarm: Dict[str, Any], tool_outputs: Dict[str, str]) -> str:
    system_prompt = (
        "You are an expert Linux System Administrator and SRE. You have received an alarm and run diagnostic tools. "
        "Your task is to synthesize a resolution plan using markdown with three sections:\n\n"
        "**1. Root Cause Analysis (Brief Summary)**\n"
        "**2. Step-by-Step Resolution Plan**\n"
        "**3. Key Resolution Commands**"
    )

    prompt = (
        f"Alarm Details:\n{json.dumps(alarm, indent=2)}\n\n"
        f"Tool Outputs:\n{json.dumps(tool_outputs, indent=2)}\n\n"
        f"Your Resolution Plan:"
    )

    payload = {
        "model": LLM_MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.5,
    }

    try:
        async with httpx.AsyncClient(timeout=600.0) as client:
            response = await client.post(LLM_CHAT_ENDPOINT, json=payload)
            response.raise_for_status()
            return response.json()['choices'][0]['message']['content']
    except (httpx.RequestError, IndexError, KeyError) as e:
        logger.error(f"LLM resolution generation failed: {e}", exc_info=True)
        return "Error: Could not generate a resolution plan."


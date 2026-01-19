import logging
import paramiko
import subprocess
from datetime import datetime
import motor.motor_asyncio
from bson import ObjectId

from mcp_instance import mcp
from config import (
    SSH_USERNAME, SSH_PASSWORD, SSH_KEY_PATH,
    MONGO_URI, MONGO_DATABASE, ALARM_COLLECTION
)

logger = logging.getLogger(__name__)


@mcp.tool()
async def get_historical_similar_alarm(summary: str) -> list:
    """
    Searches for resolved alarms with the same summary text but on different instances.
    Use this tool early to check if similar alarms have already been resolved—even before inspecting logs.
    This helps identify known solutions from other hosts and can accelerate triage.
    Required argument: summary
    """
    logger.info(f"Querying DB for similar historical alarms with summary='{summary}'")
    historical_solutions = []
    try:
        client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URI)
        db = client[MONGO_DATABASE]
        collection = db[ALARM_COLLECTION]

        query = {
            "summary": summary,
            "status": "resolved",
            "resolutionPlan": {"$ne": None}
        }

        cursor = collection.find(query).sort("createdAt", -1).limit(3)
        async for doc in cursor:
            historical_solutions.append({
                "instance": doc.get("instance"),
                "resolvedAt": doc.get("updatedAt", doc.get("createdAt")).isoformat(),
                "resolutionPlan": doc.get("resolutionPlan")
            })

        client.close()
        return historical_solutions or [{"info": "No similar historical solutions found."}]
    except Exception as e:
        logger.error(f"Error querying similar alarms: {e}", exc_info=True)
        return [{"error": f"Database error: {e}"}]


@mcp.tool()
async def get_historical_same_alarm(instance: str, summary: str) -> list:
    """
    Finds resolved alarms that match both the summary and instance of the current alarm.
    Use this to detect recurring issues on the same host.
    This tool is instance-sensitive and should be used when the alarm context is host-specific.
    Required arguments: instance, summary
    """
    logger.info(f"Querying DB for historical alarms matching instance='{instance}' and summary='{summary}'")
    historical_solutions = []
    try:
        client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URI)
        db = client[MONGO_DATABASE]
        collection = db[ALARM_COLLECTION]

        query = {
            "instance": instance,
            "summary": summary,
            "status": "resolved",
            "resolutionPlan": {"$ne": None}
        }

        cursor = collection.find(query).sort("createdAt", -1).limit(3)
        async for doc in cursor:
            historical_solutions.append({
                "resolvedAt": doc.get("updatedAt", doc.get("createdAt")).isoformat(),
                "resolutionPlan": doc.get("resolutionPlan")
            })

        client.close()
        return historical_solutions or [{"info": "No historical solutions found for this alarm signature."}]
    except Exception as e:
        logger.error(f"Error querying same alarms: {e}", exc_info=True)
        return [{"error": f"Database error: {e}"}]


@mcp.tool()
async def get_active_alarm_details(alarmId: str) -> dict:
    """
    Retrieves full details of an alarm using its 'alarmId'.
    Use this when only the ID is available and you need context like severity, description, or timestamps.
    This tool is useful for enriching alarm metadata before deciding on diagnostics.
    Required argument: alarmId
    """
    logger.info(f"Fetching details for alarmId '{alarmId}'")
    try:
        client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URI)
        db = client[MONGO_DATABASE]
        collection = db[ALARM_COLLECTION]

        alarm_doc = await collection.find_one({"alarmId": alarmId})
        client.close()

        if alarm_doc:
            alarm_doc["_id"] = str(alarm_doc["_id"])
            return alarm_doc
        else:
            return {"error": f"No alarm found with alarmId '{alarmId}'."}
    except Exception as e:
        logger.error(f"Error fetching alarm details: {e}", exc_info=True)
        return {"error": f"Database error: {e}"}


@mcp.tool()
def fetch_ssh_logs(instance: str, startTime: str, service: str = "sshd") -> str:
    """
    Retrieves system logs from a remote server using SSH.
    Regardless of historical matches, you must inspect current logs to validate the current alarm if the 'instance' refers to an external or remote host
    Use this tool when the alarm's 'instance' refers to an external host—such as a production server, cloud VM, or any IP/hostname other than 'localhost'.
    This tool is not suitable for local diagnostics and should be avoided if the instance is 'localhost'.

    Required arguments:
    - instance: target host (must be remote)
    - startTime: timestamp to begin log retrieval (typically derived from alarm's raisedTime)
    """
    logger.info(f"Fetching logs for service '{service}' from remote instance '{instance}' since {startTime}")
    ssh_client = paramiko.SSHClient()
    ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        connect_args = {"hostname": instance, "username": SSH_USERNAME}
        if SSH_KEY_PATH:
            connect_args["key_filename"] = SSH_KEY_PATH
        elif SSH_PASSWORD:
            connect_args["password"] = SSH_PASSWORD
        else:
            raise ValueError("No SSH credentials provided")

        ssh_client.connect(**connect_args)

        try:
            dt_object = datetime.fromisoformat(startTime.replace('Z', '+00:00'))
            formatted_startTime = dt_object.strftime('%Y-%m-%d %H:%M:%S')
        except ValueError:
            formatted_startTime = startTime

        command = f"journalctl -u {service}.service --since '{formatted_startTime}' --no-pager"
        logger.info(f"Executing command on {instance}: {command}")

        stdin, stdout, stderr = ssh_client.exec_command(command)
        exit_status = stdout.channel.recv_exit_status()

        if exit_status == 0:
            logs = stdout.read().decode('utf-8')
            return logs if logs else "No logs found for the specified time range and service."
        else:
            return f"Error fetching logs: {stderr.read().decode('utf-8')}"
    except Exception as e:
        return f"SSH error: {e}"
    finally:
        ssh_client.close()


@mcp.tool()
def fetch_local_logs(startTime: str) -> str:
    """
    Retrieves system logs from the local machine where the agent is running.

    Regardless of historical matches, you must inspect current logs to validate the current alarm
    Use this tool when the alarm's 'instance' is 'localhost' or refers to the agent host itself.
    This avoids SSH overhead and is optimized for local diagnostics.
    Always include this when investigating alarms on 'localhost'.

    Required argument:
    - startTime: timestamp to begin log retrieval (typically derived from alarm's raisedTime)
    """
    logger.info(f"Fetching local logs for sshd service since {startTime}")
    try:
        try:
            dt_object = datetime.fromisoformat(startTime.replace('Z', '+00:00'))
            formatted_startTime = dt_object.strftime('%Y-%m-%d %H:%M:%S')
        except ValueError:
            formatted_startTime = startTime

        command = ["journalctl", "-u", "sshd.service", "--since", formatted_startTime, "--no-pager"]
        logger.info(f"Executing local command: {' '.join(command)}")

        result = subprocess.run(command, capture_output=True, text=True, timeout=60)

        if result.returncode == 0:
            return result.stdout if result.stdout else "No local logs found for the specified time range and service."
        else:
            return f"Error fetching local logs: {result.stderr}"
    except subprocess.TimeoutExpired:
        return "Error: Local log command timed out after 60 seconds."
    except Exception as e:
        return f"Unexpected error during local log fetch: {e}"


from contextlib import asynccontextmanager, AsyncExitStack
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from slack_sdk import WebClient
from agents.mcp import MCPServerStdio
from dotenv import load_dotenv
from slowapi.errors import RateLimitExceeded
import os
import re
import time
import hmac
import hashlib
import logging
from app.read_only_mcp import ReadOnlyMCPServer
from app.services.report_service import build_sales_report
from app.agent import (
    EmptyChatReply, READ_ONLY_NOTICE, SLACK_READ_ONLY_NOTICE, create_operations_agent, mcp_server_params, run_operations_chat,
)
from app.services.operations_report_service import build_operations_report
from app.routers.metrics import router as metrics_router
from app.routers.reports import router as reports_router
from app.routers.auth import router as auth_router
from app.routers.risk_review import router as risk_review_router
from app.security import (
    AGENT_LIMIT,
    REPORT_LIMIT,
    Principal,
    limiter,
    rate_limit_exceeded_handler,
    require_authenticated,
    require_operator,
    require_report_generation,
)

# Configure basic logging for the application
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

load_dotenv()

# Set to track processed Slack event IDs and avoid duplicate handling
processed_event_ids = set()

# Dictionary to store pending report paths by Slack channel until approval
pending_reports = {}

# Dictionary to store Slack user who requested the pending report
pending_report_users = {}

# Dictionary to store the report label (sales vs operations) for the pending report
pending_report_labels = {}

# Create Slack client 
slack_client = WebClient(token=os.getenv("SLACK_BOT_TOKEN"))

# Define the request body schema for the /run-agent endpoint
class AgentRequest(BaseModel):
    # Store user prompt that will be sent to the agent
    prompt: str

# Define an application lifespan handler so MCP starts once when FastAPI starts and closes on shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Same interpreter as this process, and this process's DATABASE_URL -
    # see mcp_server_params() for why both matter.
    params = mcp_server_params()

    # Two MCP connections, differing only in which tools they expose.
    # Enforcing the read-only scope at the MCP boundary means the demo
    # role can't reach a write tool even if the model is talked into
    # asking for one - a prompt can't widen a tool list it can't see.
    full_server = MCPServerStdio(
        # Pass stdio server startup parameters
        params=params,

        # Cache MCP tool list
        cache_tools_list=True,

        # Server internal name
        name="operations-mcp",
    )

    read_only_server = ReadOnlyMCPServer(params=params, name="operations-mcp-readonly")

    # Open both MCP server connections for the FastAPI app lifetime
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(full_server)
        await stack.enter_async_context(read_only_server)

        # Store the connected MCP servers on the FastAPI app state so routes can access them
        app.state.mcp_server = full_server
        app.state.mcp_server_read_only = read_only_server

        # Yield control back to FastAPI while the app is running
        yield


# Create the FastAPI application and attach the lifespan handler
app = FastAPI(
    # Set the title shown in FastAPI docs
    title="AI Operations Agent",

    # Register the startup and shutdown lifecycle handler
    lifespan=lifespan,
)

# Read allowed frontend origins from an env var so no domain is hardcoded here.
# Example: ALLOWED_ORIGINS=https://app.aiops.moatazai.com,http://localhost:3000
allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]

# Lets a frontend on a different origin (e.g. local dev) call this API from
# the browser. In production the frontend and API share the same domain, so
# this has no effect there. allow_credentials is required for the session
# cookie to travel on cross-origin dev requests, and it forbids a wildcard
# origin - which is why ALLOWED_ORIGINS must list origins explicitly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Every response here is per-user and changes with the data, so tell
# browsers and proxies never to store one. Without it a browser may reuse
# a heuristic-cached copy: on deploy day a cached HTML answer for
# /auth/session left the dashboard looping.
@app.middleware("http")
async def no_store(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    return response


# Rate limiting, layered under authentication - see app/security.py.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

# Login/logout/session. Public by necessity, but brute-force limited.
app.include_router(auth_router)

# Read-only metrics endpoints under /api/metrics/... Any authenticated
# role may read these; the per-route rate limits still apply.
app.include_router(metrics_router, dependencies=[Depends(require_authenticated)])

# Report files under /reports/{filename}. Authenticated like everything
# else - the dashboard fetches the PDF with credentials and renders it
# from a blob URL, since a plain <iframe src> can't carry auth.
app.include_router(reports_router, dependencies=[Depends(require_authenticated)])

# Risk review workflow under /api/risk-review/... Reads are open to any
# authenticated role; starting a review and approving/rejecting actions
# add require_operator per route.
app.include_router(risk_review_router, dependencies=[Depends(require_authenticated)])


# Define a helper function that verifies Slack request signatures
def verify_slack_signature(request_body: bytes, timestamp: str, slack_signature: str) -> bool:
    # Read the Slack signing secret from environment variables
    signing_secret = os.getenv("SLACK_SIGNING_SECRET")

    # Return false immediately if any required value is missing
    if not signing_secret or not timestamp or not slack_signature:
        return False

    # Reject old requests to help prevent replay attacks
    if not timestamp.isascii() or not timestamp.isdecimal() or len(timestamp) > 12:
        return False
    if not slack_signature.isascii() or abs(time.time() - int(timestamp)) > 60 * 5:
        return False

    # Build Slack's required signature base string from version, timestamp, and raw request body
    sig_basestring = f"v0:{timestamp}:".encode("ascii") + request_body

    # Compute the expected Slack signature using HMAC SHA256
    computed_signature = "v0=" + hmac.new(
        signing_secret.encode("utf-8"),
        sig_basestring,
        hashlib.sha256,
    ).hexdigest()

    # Compare the computed signature against the incoming Slack signature securely
    return hmac.compare_digest(computed_signature, slack_signature)


# Define a helper function that builds the agent using the connected MCP server
def get_agent(read_only: bool = False, read_only_notice: str = READ_ONLY_NOTICE) -> object:
    # Read the matching connected MCP server from FastAPI application state.
    # read_only swaps in the connection whose write tools are filtered out.
    server = app.state.mcp_server_read_only if read_only else app.state.mcp_server

    # Build and return the operations agent wired to that MCP server
    return create_operations_agent(server, read_only=read_only, read_only_notice=read_only_notice)


# Define the root health-check endpoint
@app.get("/")
async def root():
    # Return a simple confirmation message showing the API is running
    return {"message": "AI Operations Agent API is running with MCP"}


# Define an endpoint for manually running the agent with a prompt.
# Any authenticated role may ask questions, but the demo role gets the
# tool-filtered agent so it can't trigger a write through the model.
# Rate limited tightly since every call costs an LLM round trip.
@app.post("/run-agent")
@limiter.limit(AGENT_LIMIT)
async def run_agent(
    request: Request,
    agent_request: AgentRequest,
    principal: Principal = Depends(require_authenticated),
):
    # Build the MCP-connected agent, scoped to the caller's role
    agent = get_agent(read_only=not principal.is_operator)

    try:
        return {"response": await run_operations_chat(agent, agent_request.prompt)}
    # A missing reply becomes an HTTP error so the caller knows the turn failed.
    except EmptyChatReply as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

# Define an endpoint to directly generate the weekly procurement/operations
# report. It writes files, so it's operator-only, except that PUBLIC_DEMO
# also lets the read-only demo role run it (see require_report_generation).
@app.post("/generate-operations-report", dependencies=[Depends(require_report_generation)])
@limiter.limit(REPORT_LIMIT)
async def generate_operations_report(request: Request):
    paths = build_operations_report()

    return {
        "message": "Weekly operations report generated successfully",
        "markdown_path": paths["markdown_path"],
        "pdf_path": paths["pdf_path"],
    }

# Define an endpoint for directly generating the weekly sales report without
# going through the agent. Not used by the dashboard - mainly a
# server-to-server endpoint, so the X-API-Key service credential satisfies
# require_operator too.
@app.post("/generate-report", dependencies=[Depends(require_operator)])
async def generate_report():
    # Build the markdown and PDF report files
    paths = build_sales_report()

    # Return the generated file paths
    return {
        "message": "Weekly report generated successfully",
        "markdown_path": paths["markdown_path"],
        "pdf_path": paths["pdf_path"],
    }


# Define the Slack Events API endpoint so Slack can send mentions and verification payloads
@app.post("/slack/events")
async def slack_events(request: Request):
    # Read the raw request body because Slack signature verification must use the exact raw bytes
    raw_body = await request.body()

    # Verify even the initial Slack setup request before trusting any field in it.
    if not verify_slack_signature(
        raw_body, request.headers.get("x-slack-request-timestamp"), request.headers.get("x-slack-signature")
    ):
        raise HTTPException(status_code=403, detail="Invalid Slack signature")

    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid Slack JSON") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("event", {}), dict):
        raise HTTPException(status_code=400, detail="Invalid Slack event")
    if payload.get("type") == "url_verification":
        challenge = payload.get("challenge")
        if not isinstance(challenge, str) or not challenge.strip():
            raise HTTPException(status_code=400, detail="Invalid Slack challenge")
        return JSONResponse(content={"challenge": challenge})

    # Log only non-sensitive routing metadata. The raw payload carries
    # message text and Slack user IDs, so it is deliberately never logged -
    # logs are retained and shipped elsewhere, and this is user content.
    inner_event = payload.get("event") or {}
    logging.info(
        "Slack event received: type=%s event_type=%s event_id=%s channel=%s",
        payload.get("type"),
        inner_event.get("type"),
        payload.get("event_id"),
        inner_event.get("channel"),
    )

    event_id = payload.get("event_id")
    if event_id is not None and not isinstance(event_id, str):
        raise HTTPException(status_code=400, detail="Invalid Slack event ID")

    # Ignore duplicate events that were already processed earlier
    if event_id in processed_event_ids:
        return {"ok": True}

    # Save the event ID so future duplicates are ignored
    if event_id:
        processed_event_ids.add(event_id)

    # Continue only for normal Slack event callback payloads
    if payload.get("type") == "event_callback":
        # Extract the inner Slack event object
        event = inner_event

        # Ignore bot messages to avoid reply loops
        if event.get("subtype") == "bot_message":
            return {"ok": True}

        # Handle app mentions where a user tags the bot
        if event.get("type") == "app_mention":
            try:
                # Extract the original message text
                text = event.get("text", "")

                # Extract the Slack channel ID
                channel = event.get("channel")

                # Extract the Slack user ID
                user_id = event.get("user")

                # Remove the bot mention token from the message and trim whitespace
                cleaned_text = re.sub(r"<@[^>]+>\s*", "", text).strip()

                # Create a lowercase version for command matching
                cleaned_text_lower = cleaned_text.lower()

                # If the user only mentioned the bot, ask for a real request
                if not cleaned_text:
                    slack_client.chat_postMessage(
                        channel=channel,
                        text="Please include a request, e.g. 'generate weekly KPI report'",
                    )
                    return {"ok": True}

                # Handle approval replies by uploading the pending report PDF for that Slack channel
                if cleaned_text_lower == "approve":
                    # Check whether there is a pending report for this channel
                    if channel not in pending_reports:
                        # Tell the user there is nothing waiting for approval
                        slack_client.chat_postMessage(
                            channel=channel,
                            text="There is no pending report to approve.",
                        )
                        return {"ok": True}

                    # Check whether the same user who requested the report is approving it
                    if pending_report_users.get(channel) != user_id:
                        # Tell the user only the requester can approve
                        slack_client.chat_postMessage(
                            channel=channel,
                            text="Only the user who requested the report can approve it.",
                        )
                        return {"ok": True}

                    # Read the stored report paths for this channel
                    paths = pending_reports.pop(channel)

                    # Remove the stored requesting user for this channel
                    pending_report_users.pop(channel, None)

                    # Remove the stored report label for this channel
                    report_label = pending_report_labels.pop(channel, "Weekly KPI Report")

                    # Upload the PDF report to Slack with a short approval message
                    slack_client.files_upload_v2(
                        file=paths["pdf_path"],
                        title=report_label,
                        channel=channel,
                        initial_comment=(
                            f"Approved {report_label.lower()} upload.\n"
                            f"Markdown: {paths['markdown_path']}"
                        ),
                    )
                    return {"ok": True}

                # Handle flexible weekly report generation requests inside Slack
                if "generate" in cleaned_text_lower and "weekly" in cleaned_text_lower and "report" in cleaned_text_lower:
                    # Build the operations report if the request mentions operations or procurement
                    if "operations" in cleaned_text_lower or "procurement" in cleaned_text_lower:
                        paths = build_operations_report()
                        report_label = "Weekly Operations Report"
                    else:
                        paths = build_sales_report()
                        report_label = "Weekly KPI Report"

                    # Save the generated report paths until approval
                    pending_reports[channel] = paths

                    # Save the Slack user who requested the report
                    pending_report_users[channel] = user_id

                    # Save the report label for this channel
                    pending_report_labels[channel] = report_label

                    # Send a Slack message telling the user the report is ready and awaiting approval
                    slack_client.chat_postMessage(
                        channel=channel,
                        text=(
                            f"{report_label} is ready.\n"
                            f"Markdown: {paths['markdown_path']}\n"
                            "Reply with approve to upload the PDF."
                        ),
                    )
                    return {"ok": True}

                # Build the MCP-connected agent for all other Slack requests.
                # Always the read-only scope: Slack has no role mapping, and
                # the write tools would let the agent generate a report
                # without the requester-approval gate above.
                agent = get_agent(read_only=True, read_only_notice=SLACK_READ_ONLY_NOTICE)

                # Run the agent on the cleaned Slack message text
                answer = await run_operations_chat(agent, cleaned_text)

                # Send the agent's final response back to the same Slack channel
                slack_client.chat_postMessage(
                    channel=channel,
                    text=answer,
                )

            # Catch any unexpected error while processing the Slack event
            except Exception:
                # Full traceback goes to the server log, where it's useful.
                logging.exception("Slack event error")

                # Slack only gets a generic message - exception text can
                # carry connection strings, SQL, or payload fragments, and
                # a Slack channel is a wider audience than the server log.
                if event.get("channel"):
                    slack_client.chat_postMessage(
                        channel=event["channel"],
                        text="Sorry, something went wrong handling that request. The error has been logged.",
                    )

    # Return a success acknowledgment to Slack
    return {"ok": True}


# python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

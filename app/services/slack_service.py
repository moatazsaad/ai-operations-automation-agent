import os

from slack_sdk import WebClient


# Function that builds a Slack notification message for a generated report
def build_slack_report_notification(report_path: str) -> str:
    # Build and return the Slack message text including the report path
    return f"""
Weekly Sales Report Generated

Report:
{report_path}
""".strip()


def ops_channel() -> str | None:
    """Channel for risk review notifications. Read at call time, so an
    unset value simply means "notifications are off"."""
    return os.getenv("SLACK_OPS_CHANNEL") or None


def escape_slack_text(text: str) -> str:
    """Escape the three characters Slack treats as control syntax.

    Without this, text that came from a model or from database values could
    carry `<!channel>` (ping everyone), `<@U123>` (ping a person) or
    `<https://evil|innocent>` (a disguised link). Slack's documented escaping
    turns all of them into literal text.
    """
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_review_notification(run_id: int, risk_count: int, critical_count: int, proposed_count: int) -> str:
    """Counts only - no supplier, item, or model text leaves for Slack.
    The detail stays in the dashboard, behind authentication."""
    critical = f" ({critical_count} critical)" if critical_count else ""
    noun = "action" if proposed_count == 1 else "actions"
    return (
        f"*Risk review #{int(run_id)} completed:* {int(risk_count)} risks{critical}. "
        f"{int(proposed_count)} proposed {noun} awaiting operator approval in the dashboard."
    )


def post_message(channel: str, text: str) -> None:
    """Send one message. The client is built per call so a missing token
    fails this call, not module import."""
    WebClient(token=os.getenv("SLACK_BOT_TOKEN")).chat_postMessage(channel=channel, text=text)

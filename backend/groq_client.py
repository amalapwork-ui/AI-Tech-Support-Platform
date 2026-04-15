"""Groq LLM client for ticket classification and RAG response generation."""
import os
import json
import logging
from groq import Groq

logger = logging.getLogger(__name__)
_client = None

GROQ_TIMEOUT = 20  # seconds — must be < pipeline timeout (28 s) so Groq finishes before the pipeline deadline fires


def get_client():
    global _client
    if _client is None:
        api_key = os.environ.get("GROQ_API_KEY")
        if api_key:
            _client = Groq(api_key=api_key, timeout=GROQ_TIMEOUT)
            logger.info("Groq client initialised")
        else:
            logger.warning("GROQ_API_KEY not set — AI features disabled")
    return _client


def generate_rag_response(query: str, context: str) -> str:
    """Generate an AI response using RAG context via Groq LLM."""
    logger.info("[LLM] generate_rag_response called")
    client = get_client()
    if not client:
        return "AI service not configured. Please add GROQ_API_KEY to environment."

    prompt = f"""You are a helpful IT support assistant. Use ONLY the following context to answer the user's question.
If the provided context doesn't contain enough information, say: "I don't have enough information in my knowledge base to answer this. Please contact your support team."

Context from Knowledge Base:
{context}

User Question: {query}

Provide a clear, helpful, and professional response:"""

    try:
        logger.info("[LLM] Sending request to Groq (model: llama-3.1-8b-instant)")
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=600,
            timeout=GROQ_TIMEOUT,
        )
        answer = response.choices[0].message.content
        logger.info(f"[LLM] Groq response received ({len(answer)} chars)")
        return answer
    except Exception as e:
        logger.error(f"[LLM] Groq RAG error: {e}")
        return "AI response generation failed. Please try again."


def classify_ticket(title: str, description: str) -> dict:
    """AI-powered ticket classification using Groq."""
    client = get_client()
    if not client:
        return _fallback_classify(title, description)

    prompt = f"""Analyze this IT support ticket and classify it. Return ONLY a valid JSON object with no extra text.

Ticket Title: {title}
Ticket Description: {description}

Required JSON format:
{{
    "priority": "low|medium|high|critical",
    "category": "bug|billing|infrastructure|account|general",
    "is_critical": true|false,
    "suggested_assignment": "tier1|tier2|tier3",
    "confidence": 0.0-1.0
}}

Rules:
- priority "critical" for: production down, outage, emergency, all users affected
- priority "high" for: significant impact, cannot work, urgent
- priority "medium" for: workaround available, partial impact
- priority "low" for: minor, cosmetic, general questions
- is_critical true for: production outages, security incidents, service-wide failures
- category: bug=software defects, billing=payment/invoice/charge, infrastructure=servers/network/VPN/DB, account=login/password/access/email, general=other

Return ONLY the JSON object."""

    try:
        logger.info("[LLM] Sending classification request to Groq (model: llama-3.1-8b-instant)")
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=200,
            timeout=GROQ_TIMEOUT,
        )
        content = response.choices[0].message.content.strip()
        if "```" in content:
            parts = content.split("```")
            content = parts[1] if len(parts) > 1 else parts[0]
            if content.startswith("json"):
                content = content[4:]
        result = json.loads(content.strip())
        logger.info(f"[LLM] Classification result: {result}")
        return result
    except Exception as e:
        logger.error(f"[LLM] Groq classification error: {e}")
        return _fallback_classify(title, description)


def generate_suggested_reply(
    ticket_title: str,
    ticket_description: str,
    context: str,
    previous_messages: list = None,
) -> str:
    """Generate a suggested agent reply using ticket context and RAG knowledge."""
    client = get_client()
    if not client:
        return "AI service not configured."

    msg_history = ""
    if previous_messages:
        recent = previous_messages[-5:]
        msg_history = "\n".join(
            [f"{m['sender_role'].upper()}: {m['message']}" for m in recent]
        )

    history_section = f"Conversation History:\n{msg_history}" if msg_history else ""
    context_section = f"Relevant Knowledge Base Information:\n{context}" if context and context != "No context available." else ""

    prompt = f"""You are an expert IT support agent. Generate a professional, helpful reply to this support ticket.

Ticket Title: {ticket_title}
Ticket Description: {ticket_description}

{history_section}

{context_section}

Generate a professional, empathetic, and actionable reply. Be specific and helpful. Keep it concise (2-4 sentences)."""

    try:
        logger.info("[LLM] Sending reply suggestion request to Groq")
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=400,
            timeout=GROQ_TIMEOUT,
        )
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"[LLM] Groq suggested reply error: {e}")
        return "Unable to generate a suggestion at this time. Please try again."


def _fallback_classify(title: str, description: str) -> dict:
    """Rule-based fallback classification when Groq is unavailable."""
    text = (title + " " + description).lower()

    critical_words = ["down", "outage", "emergency", "urgent", "critical", "production", "not working", "all users"]
    high_words = ["error", "fail", "broken", "cannot", "can't", "unable", "stopped", "crash"]

    if any(w in text for w in critical_words):
        priority, is_critical = "critical", True
    elif any(w in text for w in high_words):
        priority, is_critical = "high", False
    else:
        priority, is_critical = "medium", False

    if any(w in text for w in ["billing", "invoice", "charge", "payment", "refund", "subscription"]):
        category = "billing"
    elif any(w in text for w in ["server", "vpn", "network", "infrastructure", "database", "deploy"]):
        category = "infrastructure"
    elif any(w in text for w in ["login", "password", "account", "access", "email", "locked"]):
        category = "account"
    elif any(w in text for w in ["bug", "error", "crash", "install", "update", "software"]):
        category = "bug"
    else:
        category = "general"

    return {
        "priority": priority,
        "category": category,
        "is_critical": is_critical,
        "suggested_assignment": "tier1" if priority in ["critical", "high"] else "tier2",
        "confidence": 0.7,
    }

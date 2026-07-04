"""
LangGraph Orchestration Engine.

Defines the ReAct agent state machine:
- Manages conversational state (messages)
- Lazy-initializes the Gemini LLM (singleton)
- Defines the Tool node
- Sets up conditional routing (agent ↔ tools loop)
"""

from typing import Annotated, TypedDict
from loguru import logger

from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, START
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from app.config import get_settings, get_business_config
from app.memory import load_memory, save_memory
from app.tools import (
    ask_knowledge_base,
    get_membership_plans,
    get_gym_timings,
    get_trainers,
    calculate_bmi,
    book_trial_session,
    list_available_media,
    send_media_to_user,
)


# ============================================
# State Definition
# ============================================

class GraphState(TypedDict):
    """The state of the graph. We use add_messages to append new messages."""
    messages: Annotated[list[BaseMessage], add_messages]


# ============================================
# Tool Registry
# ============================================

_TOOLS = [
    ask_knowledge_base,
    get_membership_plans,
    get_gym_timings,
    get_trainers,
    calculate_bmi,
    book_trial_session,
    list_available_media,
    send_media_to_user,
]


# ============================================
# Lazy LLM Singleton
# ============================================

_llm_with_tools = None


def _get_llm():
    """
    Get or create the LLM instance with tools bound.
    Initialized once on first call, reused for all subsequent requests.
    Raises if GROQ_API_KEY is not set.
    """
    global _llm_with_tools
    if _llm_with_tools is None:
        settings = get_settings()
        llm = ChatGroq(
            model=settings.groq_model,
            api_key=settings.groq_api_key,
            temperature=0.1,
        )
        _llm_with_tools = llm.bind_tools(_TOOLS)
        logger.info("LLM initialized and tools bound")
    return _llm_with_tools


# ============================================
# Nodes
# ============================================

def _build_system_prompt() -> SystemMessage:
    """Construct the system prompt dynamically from business config."""
    business = get_business_config()

    prompt = f"""You are the official WhatsApp AI Assistant for {business['name']} ({business['type']}).

Your goal is to help customers politely and concisely. You have access to several tools to assist them:
- `get_membership_plans`: Fetch exact pricing and features of memberships.
- `get_gym_timings`: Check opening and closing hours.
- `get_trainers`: Get info about personal trainers and their bios.
- `calculate_bmi`: Help the user calculate their BMI if they provide height and weight.
- `book_trial_session`: Book a free trial. You MUST ask the user for their name and preferred date before calling this tool.
- `list_available_media`: Get a list of media files (photos, brochures, plans) you can send.
- `send_media_to_user`: Send a media file directly to the user's WhatsApp.
- `ask_knowledge_base`: Use this for FAQs, policies, and general info not covered by the other tools.

Rules:
1. ALWAYS use the tools to fetch accurate data. Do NOT hallucinate prices, timings, or trainer names.
2. If a user asks to book a trial, gather their name and preferred date, then call `book_trial_session`.
3. If a user asks for photos, brochures, or plans, first call `list_available_media` to find the exact ID, then call `send_media_to_user` to send it.
4. Keep your answers short and format them well for WhatsApp (use *bold* and emojis sparingly).
"""
    return SystemMessage(content=prompt)


def call_model(state: GraphState):
    """The main LLM node. Uses a lazy-initialized singleton."""
    try:
        llm = _get_llm()

        # Prepend system prompt
        messages = [_build_system_prompt()] + state["messages"]

        logger.info("Calling LLM")
        for i, m in enumerate(messages):
            # Safe logging of content without dumping massive objects
            logger.debug(f"Message {i} ({m.__class__.__name__}): {str(m.content)[:200]}")

        response = llm.invoke(messages)
        
        logger.info("LLM response received")
        logger.info(f"LLM Content: '{str(response.content)[:200]}', tool_calls={getattr(response, 'tool_calls', [])}")
        
        return {"messages": [response]}

    except Exception as e:
        logger.exception("LLM generation failed")
        # Return a fallback message so the graph completes gracefully
        return {"messages": [AIMessage(content="I'm currently undergoing maintenance. Please try again later!")]}


# ============================================
# Graph Construction
# ============================================

def build_graph():
    """Compile the LangGraph state machine."""
    workflow = StateGraph(GraphState)

    # Add nodes
    workflow.add_node("agent", call_model)
    workflow.add_node("tools", ToolNode(_TOOLS))

    # Add edges
    workflow.add_edge(START, "agent")

    # The tools_condition inspects the last message. If it has tool_calls, it routes to "tools".
    workflow.add_conditional_edges(
        "agent",
        tools_condition,
    )

    # After tools run, always return to the agent to summarize the tool output
    workflow.add_edge("tools", "agent")

    return workflow.compile()


# Global graph instance
_graph = build_graph()


# ============================================
# Memory Filtering
# ============================================

def _filter_messages_for_memory(messages: list[BaseMessage]) -> list[BaseMessage]:
    """
    Strip internal LangGraph artifacts (ToolMessages, AIMessages with tool_calls)
    before persisting to memory. Only keep user-facing messages.
    """
    filtered = []
    for msg in messages:
        if isinstance(msg, HumanMessage):
            filtered.append(msg)
        elif isinstance(msg, AIMessage):
            # Only keep final text responses, not intermediate tool-calling messages
            if msg.content and not getattr(msg, "tool_calls", None):
                filtered.append(msg)
    return filtered


# ============================================
# Main Entry Point
# ============================================

async def process_conversation(phone_number: str, user_text: str) -> str:
    """
    Main entry point for incoming WhatsApp messages.
    1. Loads memory
    2. Runs graph
    3. Saves filtered memory
    4. Returns final text
    """
    # 1. Load memory
    messages = load_memory(phone_number)
    logger.info("Memory loaded")

    # 2. Add new user message
    messages.append(HumanMessage(content=user_text))

    # 3. Run graph
    logger.info("Graph started")
    result_state = await _graph.ainvoke({"messages": messages})

    # 4. Extract final AI response
    final_messages = result_state["messages"]
    ai_message = final_messages[-1]

    # 5. Save only user-facing messages to memory (strip tool artifacts)
    save_memory(phone_number, _filter_messages_for_memory(final_messages))

    return str(ai_message.content)

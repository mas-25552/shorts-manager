from __future__ import annotations

import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from src.config import CHECKPOINT_DB
from src.graph.nodes import (
    chat_reply_node,
    export_bundle_node,
    gate_clips_node,
    gate_export_approval_node,
    gate_script_approval_node,
    intent_router_node,
    prepare_audio_and_captions_node,
    render_video_node,
    script_and_scenes_node,
)
from src.graph.state import ShortsState


def _route_after_intent(state: ShortsState) -> str:
    intent = state.get("intent", "chat")
    if intent in ("create", "revise"):
        return "script_and_scenes"
    return "chat_reply"


def _route_after_script_gate(state: ShortsState) -> str:
    if state.get("intent") == "revise":
        return "script_and_scenes"
    return "prepare_audio_and_captions"


def _route_after_export_gate(state: ShortsState) -> str:
    if state.get("intent") == "rerender":
        return "render_video"
    return "export_bundle"


def build_shorts_graph():
    """Compile the LangGraph workflow with SQLite persistence and 3 chat approval gates."""
    conn = sqlite3.connect(str(CHECKPOINT_DB), check_same_thread=False)
    checkpointer = SqliteSaver(conn)

    graph = StateGraph(ShortsState)
    graph.add_node("intent_router", intent_router_node)
    graph.add_node("chat_reply", chat_reply_node)
    graph.add_node("script_and_scenes", script_and_scenes_node)
    graph.add_node("gate_script_approval", gate_script_approval_node)
    graph.add_node("prepare_audio_and_captions", prepare_audio_and_captions_node)
    graph.add_node("gate_clips", gate_clips_node)
    graph.add_node("render_video", render_video_node)
    graph.add_node("gate_export_approval", gate_export_approval_node)
    graph.add_node("export_bundle", export_bundle_node)

    graph.add_edge(START, "intent_router")
    graph.add_conditional_edges(
        "intent_router",
        _route_after_intent,
        {
            "script_and_scenes": "script_and_scenes",
            "chat_reply": "chat_reply",
        },
    )
    graph.add_edge("chat_reply", END)

    graph.add_edge("script_and_scenes", "gate_script_approval")
    graph.add_conditional_edges(
        "gate_script_approval",
        _route_after_script_gate,
        {
            "script_and_scenes": "script_and_scenes",
            "prepare_audio_and_captions": "prepare_audio_and_captions",
        },
    )

    graph.add_edge("prepare_audio_and_captions", "gate_clips")
    graph.add_edge("gate_clips", "render_video")
    graph.add_edge("render_video", "gate_export_approval")
    graph.add_conditional_edges(
        "gate_export_approval",
        _route_after_export_gate,
        {
            "render_video": "render_video",
            "export_bundle": "export_bundle",
        },
    )
    graph.add_edge("export_bundle", END)

    return graph.compile(checkpointer=checkpointer)

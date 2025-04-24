from fastapi import APIRouter, Depends
from pydantic import BaseModel, ValidationError
from pydantic_ai import Agent
from pydantic_ai.messages import (
    FinalResultEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartDeltaEvent,
    PartStartEvent,
    TextPartDelta,
    ToolCallPartDelta,
)
from typing import Dict, Any
from site_finder.pydantic_agent.agent import clinical_trial_specialist, Message
from fastapi.responses import StreamingResponse
from typing import AsyncGenerator
import json

# from common.auth.dependencies import get_current_user_id


# from website_util.contact_us.handler_website_util_contact_us import handler as handler_website_util_contact_us, ContactUsForm


def message_streamer(message: str):
    return json.dumps({"message": message})


site_finder_router = APIRouter()


# Contact US Route
@site_finder_router.post("/", summary="Site-finder Agent")
async def site_finder_agent(
    message: Message,
) -> Dict[str, Any]:
    """Generates the full response from the agent at once."""
    print("Received request for non-streaming endpoint.")
    result = await clinical_trial_specialist.run(
        message.msg,
    )
    print("Agent run completed.")
    return {"message": result.output}


# --- New Streaming Endpoint ---


async def stream_agent_response(prompt: str) -> AsyncGenerator[str, None]:
    """
    An async generator that yields chunks from the agent's stream.
    It extracts the text content from each chunk.
    """
    # print(f"Starting agent stream for prompt: {prompt[:50]}...")
    try:
        # Use the stream method of your agent
        yield "Agent is thinking...\n"
        async with clinical_trial_specialist.iter(prompt) as run:

            async for node in run:
                if Agent.is_call_tools_node(node):
                    yield f"Calling tools...\n"

                    async with node.stream(run.ctx) as handle_stream:
                        async for event in handle_stream:
                            if isinstance(event, FunctionToolCallEvent):
                                yield f"{event.part.tool_name}\n"
                            elif isinstance(event, FunctionToolResultEvent):
                                # yield f"Tool call {event.tool_call_id!r} returned => {event.result.content}\n"
                                continue
                elif Agent.is_model_request_node(node):
                    # yield f"Generating response...\n"
                    async with node.stream(run.ctx) as request_stream:
                        # yield f"Generating response...\n"
                        async for event in request_stream:
                            if isinstance(event, PartDeltaEvent):
                                if isinstance(event.delta, TextPartDelta):
                                    yield f"{event.delta.content_delta}"
                                # elif isinstance(event.delta, ToolCallPartDelta):
                                #     yield f"{event.delta.args_delta!r}"
                elif Agent.is_end_node(node):
                    yield f"End node reached, finalizing...\n"
        print("Agent stream finished.")
    except Exception as e:
        # Handle potential errors during streaming
        print(f"Error during agent streaming: {e}")
        yield f"\n\n[Error during streaming: {e}]"  # Optionally send error info to client


@site_finder_router.post("/stream", summary="Site-finder Agent (Streaming)")
async def site_finder_agent_stream(
    message: Message,
) -> StreamingResponse:
    """
    Streams the response from the agent chunk by chunk.
    """
    print("Received request for streaming endpoint.")
    # Return the StreamingResponse, passing our async generator function
    # and setting the media type (e.g., text/plain for simple text)
    return StreamingResponse(
        stream_agent_response(message.msg),
        media_type="text/event-stream",  # Use text/event-stream for Server-Sent Events structure
    )

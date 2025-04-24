from pydantic_ai import Agent, RunContext
import os
import logfire
from dotenv import load_dotenv
from typing_extensions import TypedDict
from site_finder.pydantic_agent.utils import extract_sql_query
from pydantic import BaseModel, ValidationError
from pydantic_ai.messages import (
    FinalResultEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartDeltaEvent,
    PartStartEvent,
    TextPartDelta,
    ToolCallPartDelta,
)

load_dotenv()

os.environ["GEMINI_API_KEY"] = os.getenv("GOOGLE_API_KEY")
logfire_api_key = os.getenv("LOGFIRE_API_KEY")
if not logfire_api_key:
    raise ValueError("LOGFIRE_API_KEY is not set in the environment variables.")

# configure logfire
logfire.configure(token=logfire_api_key)

logfire.instrument_pydantic_ai()


tool_prompt = open(
    os.path.join(
        os.getcwd(),
        "site_finder",
        "pydantic_agent",
        "prompts",
        "tool_prompt.txt",
    )
).read()

agent_prompt = open(
    os.path.join(
        os.getcwd(),
        "site_finder",
        "pydantic_agent",
        "prompts",
        "agent_prompt.txt",
    )
).read()


class Message(BaseModel):
    msg: str
    sql_query: str
    explanation: str


clinical_trial_specialist = Agent(
    "openai:gpt-4o",
    # output_type=Message,
    system_prompt=agent_prompt,
)
query_agent = Agent("openai:gpt-4o", output_type=str)


@clinical_trial_specialist.tool
async def query_generator(ctx: RunContext[str], query: str) -> str:
    """Generate a SQL query from the given text."""
    r = await query_agent.run(tool_prompt.format(topic=query))
    return r.output


# output_messages: list[str] = []


async def main():
    # async with clinical_trial_specialist.run_stream(
    #     "show all facilities recruiting for SLE in New York"
    # ) as result:
    #     async for message, last in result.stream_structured(debounce_by=0.01):
    #         try:
    #             profile = await result.validate_structured_output(
    #                 message,
    #                 allow_partial=not lastprint    #             )
    #         except ValidationError:
    #             continue
    #         print(profile)
    async with clinical_trial_specialist.iter(
        "show all facilities recruiting for SLE in New York"
    ) as run:
        async for node in run:
            if Agent.is_call_tools_node(node):
                # A handle-response node => The model returned some data, potentially calls a tool
                print("=== CallToolsNode: streaming partial response & tool usage ===")
                async with node.stream(run.ctx) as handle_stream:
                    async for event in handle_stream:
                        if isinstance(event, FunctionToolCallEvent):
                            print(
                                f"[Tools] The LLM calls tool={event.part.tool_name!r} with args={event.part.args} (tool_call_id={event.part.tool_call_id!r})"
                            )
                        elif isinstance(event, FunctionToolResultEvent):
                            print(
                                f"[Tools] Tool call {event.tool_call_id!r} returned => {event.result.content}"
                            )
            elif Agent.is_end_node(node):
                assert run.result.output == node.data.output
                # Once an End node is reached, the agent run is complete
                # print(f"=== Final Agent Output: {run.result.output} ===")
            elif Agent.is_model_request_node(node):
                # A model request node => We can stream tokens from the model's request
                print("=== ModelRequestNode: streaming partial request tokens ===")
                async with node.stream(run.ctx) as request_stream:
                    async for event in request_stream:
                        if isinstance(event, PartStartEvent):
                            print(
                                f"[Request] Starting part {event.index}: {event.part!r}"
                            )
                        elif isinstance(event, PartDeltaEvent):
                            if isinstance(event.delta, TextPartDelta):
                                print(event.delta.content_delta, end="")
                            elif isinstance(event.delta, ToolCallPartDelta):
                                print(
                                    f"[Request] Part {event.index} args_delta={event.delta.args_delta}"
                                )
                        elif isinstance(event, FinalResultEvent):
                            print(
                                f"[Result] The model produced a final output (tool_name={event.tool_name})"
                            )


if __name__ == "__main__":
    # Run the agent
    # result = clinical_trial_specialist.run_sync(
    #     "show all facilities recruiting for SLE in New York",
    # )
    # print(extract_sql_query(result.output))
    # print(result.usage())
    import asyncio

    asyncio.run(main())
    #

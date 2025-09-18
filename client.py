import os
import json
import asyncio
import nest_asyncio
from textwrap import dedent
from dotenv import load_dotenv
from agno.agent import Agent
from agno.tools.mcp import MCPTools
from agno.models.google import Gemini
from agno.playground import Playground, serve_playground_app

# -----------------------------
# Apply nest_asyncio for interactive loops
# -----------------------------
nest_asyncio.apply()
load_dotenv()

# -----------------------------
# Load MCP server config from JSON
# -----------------------------
def load_server_params():
    with open("config.json", "r") as f:
        config = json.load(f)
    server_conf = config["mcpServers"]["orchestrator-assistant"]
    return server_conf

# -----------------------------
# Create FastAPI app asynchronously
# -----------------------------
async def create_app():
    try:
        server_conf = load_server_params()
        url = server_conf["host"]

        # Initialize MCPTools asynchronously
        mcp_tools = await MCPTools(
            transport=server_conf["transport"],
            url=url,
            timeout_seconds=60
        ).__aenter__()

        # Initialize Gemini LLM
        llm = Gemini(api_key=os.getenv("GEMINI_API_KEY"))

        # Build CNC/Six Sigma/Web Agent
        agent = Agent(
            name="Orchestrator Assistant",
            tools=[mcp_tools],
            model=llm,
            instructions=dedent("""
                You are an assistant for CNC, Six Sigma, and Web Scraper queries.
                Always use the MCP tools to answer user questions.
                Provide structured, clear, and complete answers.
            """),
            markdown=True,
            add_history_to_messages=True,
            show_tool_calls=True
        )

        # Create Playground with the agent
        playground = Playground(
            agents=[agent],
            name="CNC/SixSigma/Web Playground",
            description="Agno Playground Demo with FastMCP Tools",
            app_id="fastmcp-demo"
        )

        return playground.get_app()

    except Exception as e:
        print(f"❌ Error creating app: {e}")
        raise

# -----------------------------
# Initialize the app
# -----------------------------
def initialize_app():
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            nest_asyncio.apply()
            app = loop.run_until_complete(create_app())
        else:
            app = loop.run_until_complete(create_app())
        print("✅ FastAPI application initialized successfully")
        return app
    except Exception as e:
        print(f"❌ Error initializing app: {e}")
        raise

# -----------------------------
# Create app instance
# -----------------------------
app = initialize_app()

if __name__ == "__main__":
    serve_playground_app("client:app", reload=True)

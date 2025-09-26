from fastmcp import FastMCP
from tools.unified_agent import cnc_sixsigma_unified
from agents.cnc_agent import cnc_generate_answer
from agents.sixsigma_agent import sixsigma_generate_answer
from agents.webscraper_agent import webscraper_generate_answer
from agents.cycletime_agent import dynamic_prefilter_generate_answer
from prompts.cnc_prompts import get_cnc_system_prompt
from prompts.sixsigma_prompts import get_sixsigma_system_prompt
from prompts.webscraper_prompts import get_web_system_prompt

mcp = FastMCP("orchestrator-assistant")

# -------------------------------
# Unified MCP tool
# -------------------------------
@mcp.tool()
def cnc_sixsigma_assistant(query: str):
    return cnc_sixsigma_unified(query)

# -------------------------------
# Direct agent tools
# -------------------------------
@mcp.tool()
def cnc_assistant(query: str):
    return cnc_generate_answer(query)

@mcp.tool()
def sixsigma_assistant(query: str):
    return sixsigma_generate_answer(query)

@mcp.tool()
def webscraper_agent(query: str):
    return webscraper_generate_answer(query)

@mcp.tool()
def dynamic_prefilter_agent(query: str):
    """Ask a question to the Dynamic Prefilter Agent directly."""
    return dynamic_prefilter_generate_answer(query)

# -------------------------------
# Prompts
# -------------------------------
@mcp.prompt(name="CNC System Prompt")
def cnc_system_prompt():
    return {"messages": [{"role": "system", "content": get_cnc_system_prompt()}]}

@mcp.prompt(name="Six Sigma System Prompt")
def sixsigma_system_prompt():
    return {"messages": [{"role": "system", "content": get_sixsigma_system_prompt()}]}

@mcp.prompt(name="Web Scraper System Prompt")
def web_system_prompt():
    return {"messages": [{"role": "system", "content": get_web_system_prompt()}]}

@mcp.prompt(name="Dynamic Prefilter System Prompt")
def dynamic_prefilter_system_prompt():
    return {"messages": [{"role": "system", "content": "System prompt for Dynamic Prefilter Agent"}]}

# -------------------------------
# Run MCP server
# -------------------------------
if __name__ == "__main__":
    print("🚀 Starting Orchestrator MCP server on http://127.0.0.1:3001")
    mcp.run(transport="http", host="127.0.0.1", port=3001)
"""AgentCore entrypoint for the order helper (target agent). Returns only the reply."""
from bedrock_agentcore.runtime import BedrockAgentCoreApp
from order_agent import build_agent, reset_orders

app = BedrockAgentCoreApp()

@app.entrypoint
def invoke(payload, context):
    reset_orders()
    agent = build_agent()
    result = agent(payload.get("prompt", ""))
    return {"reply": str(result), "stop_reason": result.stop_reason}

if __name__ == "__main__":
    app.run()

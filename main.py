from litellm import completion
from dotenv import load_dotenv
import os
import json
import httpx
from fastapi import FastAPI, HTTPException

# ------------------ ENV ------------------

load_dotenv()
os.environ["OPENAI_API_KEY"] = os.getenv("OPENAI_API_KEY")

# ------------------ APP ------------------

app = FastAPI(title="GitHub Repo Finder")

# ------------------ TOOL FUNCTION ------------------

async def get_github_repo_name(username: str):
    url = f"https://api.github.com/users/{username}/repos"
    async with httpx.AsyncClient() as client:
        response = await client.get(url)

    if response.status_code != 200:
        return []

    repos = response.json()
    return [repo["name"] for repo in repos]

# ------------------ TOOL DEFINITION ------------------

tools = [
    {
        "type": "function",
        "function": {
            "name": "get_github_repo_name",
            "description": "Get GitHub repositories of a user",
            "parameters": {
                "type": "object",
                "properties": {
                    "username": {
                        "type": "string",
                        "description": "GitHub username"
                    }
                },
                "required": ["username"]
            }
        }
    }
]

# ------------------ LLM FLOW ------------------

async def generate_response(question: str):

    messages = [
        {"role": "system", "content": "Find GitHub repositories."},
        {"role": "user", "content": question}
    ]

    response = completion(
        model="gpt-4o-mini",
        messages=messages,
        tools=tools,
        tool_choice="auto"
    )

    message = response["choices"][0]["message"]

    # ❗ If model DOES NOT call tool
    if not message.get("tool_calls"):
        return "I could not identify the GitHub username. Please try again."

    messages.append(message)

    for tool_call in message["tool_calls"]:

        arguments = tool_call["function"].get("arguments", "{}")
        args = json.loads(arguments)

        username = args.get("username")

        if not username:
            return "GitHub username was not found in your question."

        repo_names = await get_github_repo_name(username)

        messages.append({
            "role": "tool",
            "tool_call_id": tool_call["id"],
            "content": json.dumps(repo_names)
        })

    final_response = completion(
        model="gpt-4o-mini",
        messages=messages
    )

    return final_response["choices"][0]["message"]["content"]

# ------------------ ENDPOINT ------------------

@app.post("/question")
async def ask_question(question: str):
    try:
        response = await generate_response(question)
        return {"response": response}
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Internal error: {str(e)}"
        )

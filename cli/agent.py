import os

from dotenv import load_dotenv

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langchain_ollama import ChatOllama
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv()


def createOpenRouteModel(api_key: str = None, model: str = "openrouter/free"):
    key = api_key or os.getenv("OPEN_ROUTE_API_KEY")
    if not key:
        raise ValueError(
            "openrouter apy key is not set. Add it to your .env file or environment."
        )
    return ChatOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=key,
        model=model,
        max_retries=3,
        timeout=15.0,
    )


def createGeminiModel(api_key: str = None, model: str = "gemini-3.6-flash"):
    key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        raise ValueError(
            "gemini api key is not set. Add it to your .env file or environment."
        )
    return ChatGoogleGenerativeAI(
        api_key=key,
        model=model,
        max_retries=3,
        timeout=15.0,
    )

def createFreeAIModel(api_key: str = None, model: str = "auto/coding:free"):
    key = api_key or os.getenv("FREEAI_API_KEY")
    if not key:
        raise ValueError(
            "freeai api key is not set. Add it to your .env file or environment."
        )
    return ChatOpenAI(
        base_url="https://www.freeai.com/api/v1",
        api_key=key,
        model=model,
        max_retries=3,
        timeout=15.0,
    )


def createOllamaModel(model: str = "qwen3-vl:4b"):
    return ChatOllama(
        model=model,
    )


def build_agent(model, tools: list, system_prompt: str):

    check_pointer = InMemorySaver()

    # Using the standard modern LangGraph react engine
    return create_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        checkpointer=check_pointer,
    )

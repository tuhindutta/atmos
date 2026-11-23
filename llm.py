import os
from pathlib import Path
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")



llm = ChatOpenAI(model=os.environ.get("OPENAI_MODEL", "gpt-6-luna"))



__all__ = ["llm"]
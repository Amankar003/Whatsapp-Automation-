import asyncio
from app.config import get_settings
from app.graph import process_conversation

async def main():
    settings = get_settings()
    print("Testing LangGraph with Groq...")
    try:
        response = await process_conversation("1234567890", "Hello! Who are you?")
        print(f"Final Response: {response}")
    except Exception as e:
        print(f"FAILED: {e}")

if __name__ == "__main__":
    asyncio.run(main())

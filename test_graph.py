import asyncio
import os
import sys

# Add project root to Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.graph import process_conversation

async def test():
    print("Testing process_conversation...")
    response = await process_conversation("+1234567890", "Hello! Who are you?")
    print(f"Response: {response}")

if __name__ == "__main__":
    asyncio.run(test())

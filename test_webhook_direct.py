import asyncio
from app.webhook import _process_message

class MockMessage:
    def __init__(self):
        self.id = "wamid.mock.123456"
        self.body = "Hello! Who are you?"
        self.type = "text"
        self.from_ = "1234567890"

from app.whatsapp import init_client, close_client

async def main():
    await init_client()
    message = MockMessage()
    await _process_message("Test User", "1234567890", message)
    await close_client()

if __name__ == "__main__":
    asyncio.run(main())

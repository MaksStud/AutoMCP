from app.auto_mcp import AutoMCP
from core.config import settings

if __name__ == "__main__":
    mcp = AutoMCP(is_server=False, openapi_file=settings.openapi_path)
    mcp.run()

from auto_mcp import AutoMCP

if __name__ == "__main__":
    mcp = AutoMCP(is_server=False, openapi_file="openapi.json")
    mcp.run()

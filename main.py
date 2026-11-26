from auto_mcp import AutoMCP

if __name__ == "__main__":
    mcp = AutoMCP(
        is_server=False,
        openapi_file="petstore.json",
        base_url="https://petstore3.swagger.io/api/v3",
    )
    mcp.run()

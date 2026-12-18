import sys

try:
    from auto_mcp.enrich.cli import app
except ImportError as error:
    sys.exit(f"{error}\nInstall the extra: pip install 'auto-mcp[enrich]'")

app()

"""Entry point to launch EDULERT locally or in production containers."""

import os
import uvicorn

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    trust_proxy = os.environ.get("EDULERT_TRUST_PROXY", "").strip().lower() in ("1", "true", "yes")
    print("\n" + "=" * 60)
    print("  EDULERT — Education + Alert")
    print("  Predict Early. Identify Gaps. Improve Learning.")
    print(f"  Listening on: http://{host}:{port}")
    print("=" * 60 + "\n")
    uvicorn.run("backend.main:app", host=host, port=port, reload=False, workers=1, proxy_headers=trust_proxy)

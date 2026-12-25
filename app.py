import os
import uvicorn

if __name__ == "__main__":
    port = int(os.getenv("SERVER_PORT") or os.getenv("PORT") or "8000")
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)

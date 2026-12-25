import os
import uvicorn

if __name__ == "__main__":
    port = int(os.getenv("SERVER_PORT") or os.getenv("PORT") or "25601")
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)

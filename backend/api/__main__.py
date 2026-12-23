import uvicorn

if __name__ == "__main__":
    # This computer only, because there is no sign-in yet.
    uvicorn.run("backend.api.app:app", host="127.0.0.1", port=8000)

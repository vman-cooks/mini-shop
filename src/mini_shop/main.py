from fastapi import FastAPI
app = FastAPI(title = "Mini Shop API")
@app.get("/health")
def health() -> dict[str,str]:
    return {"status": "ok"}

@app.get("/")
def root() -> str:
    return "Welcome to Mini Shop API!"


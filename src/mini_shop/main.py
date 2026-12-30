from fastapi import FastAPI
app = FastAPI(title = "Mini Shop API")
@app.get("/health")
def health() -> dict[str,str]:
    return {"status": "ok"}
 
@app.get("/")
def root() -> dict[str,str]:
    return {
        "message": "Welcome to Mini Shop API!",
        "context": "My name is Vasilis Manolakas, and I currently work at Hack the Box as a Software Engineering Intern.",
        "test": "Test message"
    }
 
 
 
 
 
 
 
from fastapi import FastAPI
from website_util.routes import router as website_util_router


app = FastAPI()

# Include all routers
app.include_router(website_util_router)



if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
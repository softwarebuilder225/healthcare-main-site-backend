from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


from website_util.website_util_routes import website_util_router


app = FastAPI(
    title="Kitsa Main Site Backend",
    description="Backend API for Kitsa.com Main Website",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins       = ["*"],  # Allows all origins
    allow_credentials   = True,
    allow_methods       = ["*"],  # Allows all methods
    allow_headers       = ["*"],  # Allows all headers
)

# ------------------------------------
# INCLUDE ALL ROUTERS HERE
# ------------------------------------
app.include_router(website_util_router, prefix="/website_util")


# ------------------------------------

# Root endpoint
@app.get("/")
async def root():
    return {"message": "Welcome to Kitsa.com Main Website Backend API"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
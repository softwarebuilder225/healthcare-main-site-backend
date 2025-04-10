from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging

# Import routers
from website_util.website_util_routes import website_util_router
from auth.auth_routes import auth_router
# Import other routers as needed

# Import database lifecycle management
from common.db.lifecycle import lifespan

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create FastAPI application with lifespan
app = FastAPI(
    title="Kitsa Main Site Backend",
    description="Backend API for Kitsa.com Main Website",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows all origins
    allow_credentials=True,
    allow_methods=["*"],  # Allows all methods
    allow_headers=["*"],  # Allows all headers
)

# ------------------------------------
# INCLUDE ALL ROUTERS HERE
# ------------------------------------
app.include_router(website_util_router, prefix="/website_util")
app.include_router(auth_router, prefix="/auth", tags=["authentication"])
# Include other routers as needed

# Root endpoint
@app.get("/")
async def root():
    return {"message": "Welcome to Kitsa.com Main Website Backend API"}

# Health check endpoint
@app.get("/health")
async def health_check():
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
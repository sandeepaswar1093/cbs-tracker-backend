from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import auth, tickets, dashboard

app = FastAPI(
    title="Parbhani Zilha Sahakari Bank - CBS Tracker API",
    description="Backend for the CBS bug/requirement tracker with WhatsApp auto-notifications.",
    version="1.0.0",
)

# Allow the React frontend to call this API. Restrict allow_origins in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "http://localhost:5173",
    "https://your-domain.com",
    "https://review-remind-recorders-prozac.trycloudflare.com/"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
app.include_router(tickets.router, prefix="/api/tickets", tags=["Tickets"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["Dashboard"])


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "cbs-tracker-api"}

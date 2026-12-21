"""API v1 router aggregation"""

from fastapi import APIRouter

from app.api.v1 import (
    auth, branches, players, parents, coaches, teams,
    training, trials, bookings, finance, scoring, audit, staff, notifications, users,
)

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(branches.router)
api_router.include_router(players.router)
api_router.include_router(parents.router)
api_router.include_router(coaches.router)
api_router.include_router(teams.router)
api_router.include_router(training.router)
api_router.include_router(trials.router)
api_router.include_router(bookings.router)
api_router.include_router(finance.router)
api_router.include_router(scoring.router)
api_router.include_router(audit.router)
api_router.include_router(staff.router)
api_router.include_router(notifications.router)
api_router.include_router(users.router)

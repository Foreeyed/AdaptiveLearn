from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    analytics,
    attempts,
    auth,
    content,
    courses,
    enrollments,
    health,
    learning,
    notifications,
    passwords,
    questions,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(admin.router)
api_router.include_router(passwords.router)
api_router.include_router(users.router)
api_router.include_router(courses.router)
api_router.include_router(enrollments.router)
api_router.include_router(content.router)
api_router.include_router(questions.router)
api_router.include_router(attempts.router)
api_router.include_router(learning.router)
api_router.include_router(analytics.router)
api_router.include_router(notifications.router)

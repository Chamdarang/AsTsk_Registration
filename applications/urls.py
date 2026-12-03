from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ApplicationViewSet, CourseViewSet

router = DefaultRouter()
router.register("courses", CourseViewSet, basename="course")
router.register("applications", ApplicationViewSet, basename="application")

urlpatterns = [
    path("", include(router.urls)),
]

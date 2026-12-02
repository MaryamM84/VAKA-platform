from django.urls import path
from .landing_views import LandingRecommendationView, LandingStatsView

urlpatterns = [
    path("stats/", LandingStatsView.as_view(), name="landing-stats"),
    path("recommendations/", LandingRecommendationView.as_view(), name="landing-recommendations"),
]

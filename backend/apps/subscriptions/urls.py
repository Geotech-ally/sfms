from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.subscriptions.views import SchoolSubscriptionViewSet, SubscriptionPlanViewSet

app_name = "subscriptions"

router = DefaultRouter()
router.register("plans", SubscriptionPlanViewSet, basename="subscription-plan")
router.register("school-subscriptions", SchoolSubscriptionViewSet, basename="school-subscription")

urlpatterns = [path("", include(router.urls))]

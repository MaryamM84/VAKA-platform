from django.urls import path

from .employer_views import (
    EmployerAssignedExecutorView,
    EmployerApproveDeliveryView,
    EmployerTaskDeliveryView,
    EmployerTaskProgressReportsView,
)

urlpatterns = [
    path("tasks/<uuid:task_id>/delivery/", EmployerTaskDeliveryView.as_view(), name="employer-task-delivery"),
    path("tasks/<uuid:task_id>/approve-delivery/", EmployerApproveDeliveryView.as_view(), name="employer-approve-delivery"),
    path(
        "tasks/<uuid:task_id>/executor/",
        EmployerAssignedExecutorView.as_view(),
        name="employer-assigned-executor",
    ),
    path(
        "tasks/<uuid:task_id>/progress-reports/",
        EmployerTaskProgressReportsView.as_view(),
        name="employer-task-progress-reports",
    ),
]

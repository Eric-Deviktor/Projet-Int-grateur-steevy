from django.urls import path
from apps.alerts.views import AlertListView, AlertAcknowledgeView, AlertBulkAcknowledgeView, AlertStatsView

urlpatterns = [
    path('',                                    AlertListView.as_view(),              name='alert-list'),
    path('stats/',                              AlertStatsView.as_view(),             name='alert-stats'),
    path('acknowledge-all/',                     AlertBulkAcknowledgeView.as_view(),   name='alert-bulk-acknowledge'),
    path('<uuid:alert_id>/acknowledge/',         AlertAcknowledgeView.as_view(),       name='alert-acknowledge'),
]

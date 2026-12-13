from django.urls import path
from apps.actuators.views import ActuatorListView, ActuatorActionView, ActuatorActionsView, FanSpeedView, AutoModeView, ActuatorModeView

urlpatterns = [
    path('',                          ActuatorListView.as_view(),    name='actuator-list'),
    path('actions/',                  ActuatorActionsView.as_view(), name='actuator-actions'),
    path('<uuid:actuator_id>/action/', ActuatorActionView.as_view(), name='actuator-action'),
    path('fan/speed/',                FanSpeedView.as_view(),        name='fan-speed'),
    path('auto/',                     AutoModeView.as_view(),        name='auto-mode'),
    path('mode/',                     ActuatorModeView.as_view(),    name='actuator-mode'),
]

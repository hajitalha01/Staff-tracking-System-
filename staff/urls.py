from django.urls import path
from . import views

urlpatterns = [
    path('home/', views.home, name='staff_home'),
    path('dashboard/', views.dashboard, name='staff_dashboard'),
    path('attendance/verify-location/', views.verify_location, name='staff_verify_location'),
    path('attendance/verify-face/', views.verify_face, name='staff_verify_face'),
    path('attendance/checkin/', views.check_in, name='staff_checkin'),
    path('attendance/checkout/', views.check_out, name='staff_checkout'),
    path('setup-center-location/', views.setup_center_location, name='staff_setup_center_location'),
    path('emergency/', views.send_emergency_alert, name='staff_emergency'),
    path('history/', views.history, name='staff_history'),
    path('location-change-request/', views.location_change_request, name='staff_location_change_request'),
    path('ai-assistant/api/', views.ai_assistant_api, name='staff_ai_assistant_api'),
    path('admin-ai/api/', views.admin_ai_api, name='staff_admin_ai_api'),
]

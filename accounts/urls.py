from django.urls import path
from . import views

urlpatterns = [
    path('', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('verify-identity/', views.verify_identity, name='verify_identity'),
    path('reset-password/', views.reset_password, name='reset_password'),
]

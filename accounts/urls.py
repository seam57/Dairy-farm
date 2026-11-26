from django.urls import path
from . import views

urlpatterns = [
    path('', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.farmer_dashboard, name='farmer_dashboard'),
    path('doctor/', views.doctor_dashboard, name='doctor_dashboard'),
    path('diary/', views.daily_diary_view, name='daily_diary'),
    path('feed-stock/', views.feed_stock_view, name='feed_stock'),
    path('farm-ai/', views.farm_ai_doctor, name='farm_ai_doctor'),
    path('update-vaccine/<int:animal_id>/', views.update_vaccine, name='update_vaccine'),
    path('delete-animal/<int:animal_id>/', views.delete_animal_view, name='delete_animal'),
    path('profile/', views.profile_view, name='profile_view'),
    path('animal-analysis/', views.animal_analysis_view, name='animal_analysis'),
    path('ai-prediction/', views.ai_prediction_view, name='ai_prediction'),  # নতুন AI prediction
    path('ai-debug/', views.ai_debug_view, name='ai_debug'),
    path('disease-news/', views.disease_news_view, name='disease_news'),
    path('production/', views.production_view, name='production_forecast'),  # দুধ ও ডিম পূর্বাভাস (ML)
]
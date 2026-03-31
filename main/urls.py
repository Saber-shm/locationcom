from django.urls import path
from .views import *

urlpatterns = [
   path("", homepage, name="homepage"),
path("reserve/public/", reserve_public_vehicle, name="reserve_public_vehicle"),
    path("login/", login_page, name = "login_page"),
    path("logout/" , logout_page, name = "logout" ),
    path("make_reservation/<vehicle_id>", make_reservation, name = "make_reservation"),
    path('ajax/create_client/', create_client_ajax, name='create_client_ajax'),
path('reserve/<int:vehicle_id>/', make_reservation, name='reserve_vehicle')

]
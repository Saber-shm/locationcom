from django.urls import *
from .views import *
from django.conf import settings
from django.conf.urls.static import static
urlpatterns = [
    path("acceuil/", home_page, name="boss_homepage"),
    path("flotte/", flotte, name="admin_flotte"),

    path('clients/', clients, name="admin_clients"),
    path("clients/delete/<int:client_id>/", delete_client, name="delete_client"),
    path("clients/add/", add_client, name="add_client"),
    path("clients/history/pdf/<int:client_id>/", client_history_pdf, name="client_history_pdf"),

    path("flotte/add/", add_vehicle, name="add_vehicle"),
    path("flotte/delete/<int:vehicle_id>/", delete_vehicle, name="delete_vehicle"),

    path("reservations/", reservations, name="admin_reservations"),
    path('reservations/cancel/<int:reservation_id>/', cancel_reservation, name='cancel_reservation'),
    path('flotte/reserve/<int:vehicle_id>/', reserve_vehicle, name='reserve_vehicle'),

    # ✅ NEW routes
    path('reservations/confirm/<int:reservation_id>/', confirm_reservation, name='confirm_reservation'),
    path('reservations/pickup/<int:reservation_id>/', pickup_reservation, name='pickup_reservation'),
    path('reservations/close/<int:reservation_id>/', close_reservation, name='close_reservation'),

    path("maintenance/", maintenance_page, name="admin_maintenance"),
    path("maintenance/update/<int:vehicle_id>/", update_maintenance, name="update_maintenance"),

    path("alerts/", alerts_page, name="admin_alerts"),
    path("alerts/done/<int:alert_id>/", mark_alert_done, name="mark_alert_done"),
    path("clients/license/<int:client_id>/", update_client_license, name="update_client_license"),


] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


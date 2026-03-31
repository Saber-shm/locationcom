from django.contrib import admin
from .models import *

# --- Boss ---
admin.site.register(Boss)

# --- Client ---
admin.site.register(Client)

# --- VehicleImage ---
admin.site.register(VehicleImage)

# --- Vehicle ---
admin.site.register(Vehicle)

# --- Reservation ---
admin.site.register(Reservation)

# --- Payment ---
admin.site.register(Payment)

# --- MaintenanceAlert ---
admin.site.register(MaintenanceAlert)

admin.site.register(MaintenanceInfo)
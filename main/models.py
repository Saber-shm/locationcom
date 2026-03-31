from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta


# =========================
# Utilisateur principal / Patron
# =========================
class Boss(models.Model):
    name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone_number = models.CharField(max_length=120)
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    def __str__(self):
        return f"{self.name} {self.last_name}"


# =========================
# Client
# =========================
class Client(models.Model):
    name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120)
    email = models.EmailField(null=True, blank=True)
    phone_number = models.CharField(max_length=120)

    # ✅ make license optional
    front_pic_of_license = models.ImageField(upload_to="licenses/", null=True, blank=True)
    back_pic_of_license = models.ImageField(upload_to="licenses/", null=True, blank=True)

    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)

    def __str__(self):
        return f"{self.name} {self.last_name}"



# =========================
# Véhicule
# =========================
class Vehicle(models.Model):
    STATUS_CHOICES = (
        ('disponible', 'Disponible'),
        ('loué', 'Loué'),
        ('réservé', 'Réservé'),
    )

    make = models.CharField(max_length=120)
    model = models.CharField(max_length=120)
    year = models.IntegerField()
    color = models.CharField(max_length=50)
    registration_number = models.CharField(max_length=50, unique=True)
    daily_rate = models.DecimalField(max_digits=10, decimal_places=2)
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2)
    transmition = models.CharField(max_length=120, choices= (("manuel","Manuel"), ("automatique","automatique)")), blank = True, default = 'manuel')
    gas_type = models.CharField(max_length=120, choices=(("diesel","Diesel"),("essence","Essence")), default="diesel")
    # 🚗 Mileage
    mileage = models.PositiveIntegerField(default=0)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='disponible'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.make} {self.model} ({self.registration_number})"


# =========================
# Images des véhicules
# =========================
class VehicleImage(models.Model):
    vehicle = models.ForeignKey(
        Vehicle,
        related_name='images',
        on_delete=models.CASCADE
    )
    image = models.ImageField(upload_to="vehicles/")
    description = models.CharField(max_length=255, blank=True, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Image {self.id} - {self.vehicle.registration_number}"


# =========================
# Réservation
# =========================
class Reservation(models.Model):
    STATUS_CHOICES = (
        ('active', 'Active'),
        ('annulée', 'Annulée'),
        ('terminée', 'Terminée'),
        ('en attente', "En Attente")
    )

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE)
    client = models.ForeignKey(Client, on_delete=models.CASCADE)

    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='active'
    )
    confirmed = models.BooleanField(default=False)
    # ✅ NEW — Mileage tracking
    pickup_mileage = models.PositiveIntegerField(null=True, blank=True)
    return_mileage = models.PositiveIntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Réservation {self.id} - {self.client} - {self.vehicle}"


# =========================
# Paiement
# =========================
class Payment(models.Model):
    PAYMENT_METHOD_CHOICES = (
        ('telecommerce', 'Maroc Telecommerce'),
        ('paypal', 'PayPal'),
        ('cash', 'Cash'),
    )

    STATUS_CHOICES = (
        ('payé', 'Payé'),
        ('partiel', 'Partiel'),
        ('en attente', 'En attente'),
    )

    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Paiement {self.id} - {self.reservation}"


# =========================
# Maintenance Info (1 per vehicle)
# =========================

class MaintenanceInfo(models.Model):
    INSURANCE_DURATION_CHOICES = (
        ('3m', '3 mois'),
        ('6m', '6 mois'),
        ('1y', '1 an'),
    )

    vehicle = models.OneToOneField(
        Vehicle,
        on_delete=models.CASCADE,
        related_name='maintenance'
    )

    # 🛡️ Assurance
    insurance_start_date = models.DateField(null=True, blank=True)
    insurance_duration = models.CharField(
        max_length=2,
        choices=INSURANCE_DURATION_CHOICES,
        null=True,
        blank=True
    )

    # 🔧 Visite technique (always 1 year)
    visite_start_date = models.DateField(null=True, blank=True)

    # 🏷️ Vignette / Taxe (always 1 year)
    vignette_start_date = models.DateField(null=True, blank=True)

    # 🛢️ Vidange
    last_vidange_mileage = models.PositiveIntegerField(default=0)
    vidange_interval_km = models.PositiveIntegerField(default=10000)

    created_at = models.DateTimeField(auto_now_add=True)

    # =====================
    # Expiry helpers
    # =====================
    def insurance_end_date(self):
        if not self.insurance_start_date or not self.insurance_duration:
            return None

        if self.insurance_duration == '3m':
            return self.insurance_start_date + timedelta(days=90)
        if self.insurance_duration == '6m':
            return self.insurance_start_date + timedelta(days=180)
        if self.insurance_duration == '1y':
            return self.insurance_start_date + timedelta(days=365)

        return None

    def visite_end_date(self):
        if self.visite_start_date:
            return self.visite_start_date + timedelta(days=365)
        return None

    def vignette_end_date(self):
        if self.vignette_start_date:
            return self.vignette_start_date + timedelta(days=365)
        return None

    def __str__(self):
        return f"Maintenance - {self.vehicle}"


# =========================
# Alertes maintenance
# =========================
class MaintenanceAlert(models.Model):
    ALERT_TYPE_CHOICES = (
        ('vidange', 'Vidange'),
        ('assurance', 'Assurance'),
        ('vignette', 'Vignette'),
        ('visite', 'Visite technique'),
    )

    STATUS_CHOICES = (
    ('en attente', 'En attente'),
    ('effectuée', 'Effectuée'),
)


    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE)
    type = models.CharField(max_length=20, choices=ALERT_TYPE_CHOICES)
    alert_date = models.DateField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='en attente'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Alerte {self.type} - {self.vehicle}"

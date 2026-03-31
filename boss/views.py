from django.shortcuts import render, redirect, get_object_or_404
from main.models import *
from datetime import timedelta
from django.utils import timezone
from django.contrib import messages
from datetime import datetime
import json
from django.core.serializers.json import DjangoJSONEncoder

from django.http import HttpResponse
from reportlab.pdfgen import canvas


# =========================
# Helpers
# =========================
def update_expired_reservations():
    now = timezone.now() + timedelta(hours=1)

    reservations = Reservation.objects.filter(
        status__in=["active", "en attente de confirmation"]
    )

    for r in reservations:
        if r.end_date <= now:
            if r.status == "active":
                r.status = "terminée"
            else:
                # pending confirmation expired -> cancel
                r.status = "annulée"
            r.save()


def get_or_create_maintenance(vehicle):
    """
    Ensures each vehicle has a MaintenanceInfo.
    If missing: creates with defaults.
    """
    maintenance, created = MaintenanceInfo.objects.get_or_create(
        vehicle=vehicle,
        defaults={
            "vidange_interval_km": 10000,
            "last_vidange_mileage": vehicle.mileage
        }
    )
    return maintenance


def create_or_update_alert(vehicle, alert_type, alert_date):
    """
    Creates alert if missing, otherwise updates existing pending one.
    """
    alert, created = MaintenanceAlert.objects.get_or_create(
        vehicle=vehicle,
        type=alert_type,
        status="en attente",
        defaults={"alert_date": alert_date}
    )

    if not created:
        # update date if needed
        if alert.alert_date != alert_date:
            alert.alert_date = alert_date
            alert.save()

    return alert


def run_maintenance_checks(vehicle):
    """
    Checks insurance/visite/vignette expiry + vidange mileage
    and creates pending alerts if they are close/expired.
    """
    maintenance = get_or_create_maintenance(vehicle)
    today = timezone.now().date()

    NOTICE_DAYS = 10
    URGENT_DAYS = 5

    # ✅ Insurance alert
    insurance_end = maintenance.insurance_end_date()
    if insurance_end:
        days_left = (insurance_end - today).days
        if days_left <= NOTICE_DAYS:
            create_or_update_alert(vehicle, "assurance", insurance_end)

    # ✅ Visite alert (always 1 year)
    visite_end = maintenance.visite_end_date()
    if visite_end:
        days_left = (visite_end - today).days
        if days_left <= NOTICE_DAYS:
            create_or_update_alert(vehicle, "visite", visite_end)

    # ✅ Vignette alert (always 1 year)
    vignette_end = maintenance.vignette_end_date()
    if vignette_end:
        days_left = (vignette_end - today).days
        if days_left <= NOTICE_DAYS:
            create_or_update_alert(vehicle, "vignette", vignette_end)

    # ✅ Vidange alert (mileage-based)
    due_mileage = maintenance.last_vidange_mileage + maintenance.vidange_interval_km
    km_left = due_mileage - vehicle.mileage

    # if already due OR close soon, create a vidange alert dated today
    NOTICE_KM = 1000  # you can tune: 500 or 1500
    if km_left <= NOTICE_KM:
        create_or_update_alert(vehicle, "vidange", today)


# =========================
# Pages
# =========================
def home_page(request):
    vehicles_available = Vehicle.objects.filter(status='disponible').count()
    vehicles_rented = Vehicle.objects.filter(status='loué').count()
    maintenance_alerts = MaintenanceAlert.objects.filter(status='en attente').count()

    # Revenus du mois courant
    today = timezone.now()
    first_day_of_month = today.replace(day=1)
    monthly_reservations = Reservation.objects.filter(
        start_date__gte=first_day_of_month, status='active'
    )
    monthly_revenue = sum([res.total_price for res in monthly_reservations])

    # Réservations récentes (5 dernières)
    recent_reservations = Reservation.objects.order_by('-created_at')[:5]

    # Alertes critiques (dans les 7 prochains jours)
    alert_threshold_date = today + timedelta(days=7)
    critical_alerts_qs = MaintenanceAlert.objects.filter(
        alert_date__lte=alert_threshold_date.date(),
        status='en attente'
    ).order_by('alert_date')

    critical_alerts = []
    for alert in critical_alerts_qs:
        days_left = (alert.alert_date - today.date()).days
        alert.days_left = days_left if days_left > 0 else 0
        critical_alerts.append(alert)

    # ✅ CALENDAR EVENTS (NEW)
    calendar_events = []

    # show next 30 days reservations
    res_qs = Reservation.objects.select_related("vehicle", "client").filter(
        end_date__gte=today,
        start_date__lte=today + timedelta(days=30)
    )

    for r in res_qs:
        is_confirmed = getattr(r, "confirmed", False)

        # ✅ Colors
        # green = confirmed, orange = not confirmed
        event_color = "#29d47d" if is_confirmed else "#ffb446"

        # ✅ Pickup event
        calendar_events.append({
            "title": f"🚗 Pickup - {r.vehicle.make} {r.vehicle.model}",
            "start": r.start_date.isoformat(),
            "end": (r.start_date + timedelta(minutes=30)).isoformat(),  # just to render better
            "backgroundColor": event_color,
            "borderColor": event_color,
            "extendedProps": {
                "type": "pickup",
                "vehicle": f"{r.vehicle.make} {r.vehicle.model} ({r.vehicle.registration_number})",
                "client": f"{r.client.name} {r.client.last_name}" if r.client else "—",
                "phone": r.client.phone_number if r.client else "—",
                "start": r.start_date.strftime("%d/%m/%Y %H:%M"),
                "end": r.end_date.strftime("%d/%m/%Y %H:%M"),
                "price": f"{r.total_price} MAD" if r.total_price else "—",
                "confirmed": "✅ Confirmée" if is_confirmed else "⏳ Non confirmée",
                "status": r.status
            }
        })

        # ✅ Return event
        calendar_events.append({
            "title": f"🏁 Retour - {r.vehicle.make} {r.vehicle.model}",
            "start": r.end_date.isoformat(),
            "end": (r.end_date + timedelta(minutes=30)).isoformat(),
            "backgroundColor": event_color,
            "borderColor": event_color,
            "extendedProps": {
                "type": "return",
                "vehicle": f"{r.vehicle.make} {r.vehicle.model} ({r.vehicle.registration_number})",
                "client": f"{r.client.name} {r.client.last_name}" if r.client else "—",
                "phone": r.client.phone_number if r.client else "—",
                "start": r.start_date.strftime("%d/%m/%Y %H:%M"),
                "end": r.end_date.strftime("%d/%m/%Y %H:%M"),
                "price": f"{r.total_price} MAD" if r.total_price else "—",
                "confirmed": "✅ Confirmée" if is_confirmed else "⏳ Non confirmée",
                "status": r.status
            }
        })

    # ✅ Maintenance alerts = red
    alerts_qs = MaintenanceAlert.objects.select_related("vehicle").filter(
        status="en attente",
        alert_date__lte=(today + timedelta(days=30)).date()
    ).order_by("alert_date")

    for a in alerts_qs:
        calendar_events.append({
            "title": f"🛠️ Alerte - {a.get_type_display()}",
            "start": a.alert_date.isoformat(),
            "allDay": True,
            "backgroundColor": "#ff5454",
            "borderColor": "#ff5454",
            "extendedProps": {
                "type": "maintenance",
                "vehicle": f"{a.vehicle.make} {a.vehicle.model} ({a.vehicle.registration_number})",
                "alert_type": a.get_type_display(),
                "date": a.alert_date.strftime("%d/%m/%Y"),
                "status": a.status
            }
        })

    context = {
        'vehicles_available': vehicles_available,
        'vehicles_rented': vehicles_rented,
        'maintenance_alerts': maintenance_alerts,
        'monthly_revenue': monthly_revenue,
        'recent_reservations': recent_reservations,
        'critical_alerts': critical_alerts,

        # ✅ NEW
        "calendar_events_json": json.dumps(calendar_events, cls=DjangoJSONEncoder)
    }

    return render(request, "admin_homepage.html", context)


def flotte(request):
    update_expired_reservations()

    vehicles = Vehicle.objects.prefetch_related('images')

    for v in vehicles:
        # if vehicle currently is rented (picked up but not returned), keep it loué
        has_rented = Reservation.objects.filter(
            vehicle=v,
            status="active",
            pickup_mileage__isnull=False,
            return_mileage__isnull=True
        ).exists()

        if has_rented:
            if v.status != "loué":
                v.status = "loué"
                v.save()
            continue

        # otherwise check if reserved (active OR pending confirmation reservation exists)
        has_active = Reservation.objects.filter(
            vehicle=v,
            status__in=["active", "en attente de confirmation"]
        ).exists()

        new_status = "réservé" if has_active else "disponible"
        if v.status != new_status:
            v.status = new_status
            v.save()

    clients = Client.objects.all()

    return render(request, "admin_flotte.html", {
        "vehicles": vehicles,
        "clients": clients,
    })


def clients(request):
    clients = Client.objects.prefetch_related(
        'reservation_set__vehicle'
    )
    return render(request, "admin_clients.html", {
        "clients": clients
    })

def update_client_license(request, client_id):
    if request.method != "POST":
        return redirect("admin_clients")

    client = get_object_or_404(Client, id=client_id)

    # ✅ update only if file was provided
    front = request.FILES.get("front_pic_of_license")
    back = request.FILES.get("back_pic_of_license")

    if not front and not back:
        messages.error(request, "Veuillez sélectionner au moins une photo (recto ou verso).")
        return redirect("admin_clients")

    if front:
        client.front_pic_of_license = front
    if back:
        client.back_pic_of_license = back

    client.save()
    messages.success(request, "Permis mis à jour ✅")
    return redirect("admin_clients")

def reservations(request):
    update_expired_reservations()
    reservations = Reservation.objects.select_related('vehicle', 'client').all().order_by('-created_at')
    context = {'reservations': reservations}
    return render(request, 'admin_reservations.html', context)



# =========================
# Client actions
# =========================
def add_client(request):
    if request.method == "POST":
        Client.objects.create(
            name=request.POST.get("name"),
            last_name=request.POST.get("last_name"),
            email=request.POST.get("email"),
            phone_number=request.POST.get("phone_number"),
            front_pic_of_license=request.FILES.get("front_pic_of_license"),
            back_pic_of_license=request.FILES.get("back_pic_of_license"),
            user=request.user
        )
        messages.success(request, "Client ajouté avec succès.")
    return redirect("admin_clients")


def delete_client(request, client_id):
    client = get_object_or_404(Client, id=client_id)
    client.delete()
    messages.success(request, "Client supprimé.")
    return redirect("admin_clients")


def client_history_pdf(request, client_id):
    client = get_object_or_404(Client, id=client_id)
    reservations = Reservation.objects.filter(client=client).select_related("vehicle")

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="historique_{client.id}.pdf"'

    p = canvas.Canvas(response)
    y = 800

    p.setFont("Helvetica-Bold", 14)
    p.drawString(40, y, f"Historique client – {client.name} {client.last_name}")
    y -= 40

    p.setFont("Helvetica", 10)
    for r in reservations:
        p.drawString(40, y, f"{r.vehicle.make} {r.vehicle.model}")
        y -= 14
        p.drawString(
            60, y,
            f"{r.start_date} → {r.end_date} | {r.total_price} MAD | {r.status}"
        )
        y -= 22
        if y < 60:
            p.showPage()
            y = 800

    p.save()
    return response


# =========================
# Vehicle actions
# =========================
from django.urls import reverse

def add_vehicle(request):
    if request.method == "POST":
        vehicle = Vehicle.objects.create(
            make=request.POST["make"],
            model=request.POST["model"],
            year=request.POST["year"],
            registration_number=request.POST["registration_number"],
            color=request.POST.get("color", ""),
            daily_rate=request.POST.get("daily_rate", 0),
            hourly_rate=request.POST.get("hourly_rate", 0),
            status="disponible",
        )

        # ✅ create maintenance info automatically
        get_or_create_maintenance(vehicle)

        for img in request.FILES.getlist("images"):
            VehicleImage.objects.create(vehicle=vehicle, image=img)

        messages.success(request, "Véhicule ajouté ✅ Maintenant ajoute la maintenance (ou skip).")

        # ✅ open step2 popup automatically
        return redirect(reverse("admin_flotte") + f"#addVehicleMaint-{vehicle.id}")

    return redirect("admin_flotte")



def delete_vehicle(request, vehicle_id):
    vehicle = get_object_or_404(Vehicle, id=vehicle_id)
    vehicle.delete()
    return redirect("admin_flotte")


# =========================
# Reservation actions
# =========================
def cancel_reservation(request, reservation_id):
    reservation = get_object_or_404(Reservation, id=reservation_id)

    if reservation.status != "annulée":
        reservation.status = "annulée"
        reservation.save()

        vehicle = reservation.vehicle

        still_active = Reservation.objects.filter(
            vehicle=vehicle,
            status__in=["active", "en attente de confirmation"]
        ).exists()

        vehicle.status = "réservé" if still_active else "disponible"
        vehicle.save()

        messages.success(request, "Réservation annulée.")

    return redirect("admin_reservations")


def reserve_vehicle(request, vehicle_id):
    if request.method != "POST":
        messages.error(request, "Méthode non autorisée.")
        return redirect("admin_flotte")

    update_expired_reservations()

    vehicle = get_object_or_404(Vehicle, id=vehicle_id)

    client_id = request.POST.get("client_id")
    start_date_str = request.POST.get("start_date")
    end_date_str = request.POST.get("end_date")

    if not client_id or not start_date_str or not end_date_str:
        messages.error(request, "Tous les champs sont obligatoires.")
        return redirect("admin_flotte")

    client = get_object_or_404(Client, id=client_id)

    # ✅ BLOCK reservation if license is missing
    if not client.front_pic_of_license or not client.back_pic_of_license:
        messages.error(request, "Le client doit avoir les photos du permis (recto + verso).")
        return redirect("admin_flotte")

    try:
        start_date = timezone.make_aware(datetime.fromisoformat(start_date_str))
        end_date = timezone.make_aware(datetime.fromisoformat(end_date_str))
    except ValueError:
        messages.error(request, "Format de date invalide.")
        return redirect("admin_flotte")

    now = timezone.now()

    if start_date < now or end_date < now:
        messages.error(request, "Impossible de réserver dans le passé.")
        return redirect("admin_flotte")

    if end_date <= start_date:
        messages.error(request, "La date de fin doit être après la date de début.")
        return redirect("admin_flotte")

    # ❌ overlap protection (active OR pending)
    if Reservation.objects.filter(
        vehicle=vehicle,
        status__in=["active", "en attente de confirmation"],
        start_date__lt=end_date,
        end_date__gt=start_date,
    ).exists():
        messages.error(request, "Ce véhicule est déjà réservé sur cette période.")
        return redirect("admin_flotte")

    days = max(1, (end_date.date() - start_date.date()).days)
    total_price = days * vehicle.daily_rate

    Reservation.objects.create(
        vehicle=vehicle,
        client=client,
        start_date=start_date,
        end_date=end_date,
        total_price=total_price,
        status="en attente de confirmation",
        confirmed=False,
    )

    vehicle.status = "réservé"
    vehicle.save()

    messages.success(
        request,
        f"Réservation créée ({days} jour(s) – {total_price} MAD). En attente de confirmation WhatsApp."
    )

    return redirect("admin_flotte")


# ✅ WhatsApp confirm
def confirm_reservation(request, reservation_id):
    reservation = get_object_or_404(Reservation, id=reservation_id)

    if request.method == "POST":
        if reservation.status != "en attente de confirmation":
            messages.error(request, "Cette réservation n’est pas en attente de confirmation.")
            return redirect("admin_reservations")

        reservation.confirmed = True
        reservation.confirmed_at = timezone.now()
        reservation.confirmed_by = request.user
        reservation.status = "active"
        reservation.save()

        messages.success(request, "Réservation confirmée via WhatsApp ✅")

    return redirect("admin_reservations")


# ✅ Pickup (enter pickup mileage)
def pickup_reservation(request, reservation_id):
    reservation = get_object_or_404(Reservation, id=reservation_id)
    vehicle = reservation.vehicle

    if request.method == "POST":
        if reservation.status != "active":
            messages.error(request, "Réservation non active.")
            return redirect("admin_reservations")

        if not reservation.confirmed:
            messages.error(request, "Cette réservation n’est pas encore confirmée via WhatsApp.")
            return redirect("admin_reservations")

        pickup_mileage = request.POST.get("pickup_mileage")

        if not pickup_mileage:
            messages.error(request, "Veuillez entrer le kilométrage de départ.")
            return redirect("admin_reservations")

        try:
            pickup_mileage = int(pickup_mileage)
        except ValueError:
            messages.error(request, "Kilométrage invalide.")
            return redirect("admin_reservations")

        if pickup_mileage < vehicle.mileage:
            messages.error(request, "Le kilométrage de départ ne peut pas être inférieur au kilométrage du véhicule.")
            return redirect("admin_reservations")

        reservation.pickup_mileage = pickup_mileage
        reservation.save()

        vehicle.status = "loué"
        vehicle.save()

        messages.success(request, "Pickup enregistré ✅ Véhicule en location (loué).")
        return redirect("admin_reservations")

    return redirect("admin_reservations")


# ✅ Return / Close (enter return mileage)
def close_reservation(request, reservation_id):
    reservation = get_object_or_404(Reservation, id=reservation_id)
    vehicle = reservation.vehicle

    if request.method == "POST":
        if reservation.status != "active":
            messages.error(request, "Réservation non active.")
            return redirect("admin_reservations")

        if reservation.pickup_mileage is None:
            messages.error(request, "Pickup non enregistré. Vous devez enregistrer le pickup d'abord.")
            return redirect("admin_reservations")

        return_mileage = request.POST.get("return_mileage")

        if not return_mileage:
            messages.error(request, "Veuillez entrer le kilométrage de retour.")
            return redirect("admin_reservations")

        try:
            return_mileage = int(return_mileage)
        except ValueError:
            messages.error(request, "Kilométrage invalide.")
            return redirect("admin_reservations")

        if return_mileage < reservation.pickup_mileage:
            messages.error(request, "Le kilométrage de retour ne peut pas être inférieur au kilométrage de départ.")
            return redirect("admin_reservations")

        # ✅ Save return mileage
        reservation.return_mileage = return_mileage

        # ✅ Update vehicle mileage to "latest"
        vehicle.mileage = return_mileage
        vehicle.save()

        # ✅ Close reservation
        reservation.status = "terminée"
        reservation.save()

        # ✅ Update vehicle status (available unless another active OR pending reservation exists)
        still_active = Reservation.objects.filter(
            vehicle=vehicle,
            status__in=["active", "en attente de confirmation"]
        ).exists()

        vehicle.status = "réservé" if still_active else "disponible"
        vehicle.save()

        # ✅ Run maintenance checks + alerts creation
        run_maintenance_checks(vehicle)

        messages.success(request, "Réservation clôturée ✅ Kilométrage mis à jour + maintenance vérifiée.")
        return redirect("admin_reservations")

    return redirect("admin_reservations")


def maintenance_page(request):
    update_expired_reservations()

    vehicles = Vehicle.objects.prefetch_related("images").all()

    # ensure every vehicle has MaintenanceInfo + compute indicators
    today = timezone.now().date()

    for v in vehicles:
        m = get_or_create_maintenance(v)

        # computed end dates
        v.insurance_end = m.insurance_end_date()
        v.visite_end = m.visite_end_date()
        v.vignette_end = m.vignette_end_date()

        # days left
        v.insurance_days_left = (v.insurance_end - today).days if v.insurance_end else None
        v.visite_days_left = (v.visite_end - today).days if v.visite_end else None
        v.vignette_days_left = (v.vignette_end - today).days if v.vignette_end else None

        # km left for vidange
        due_mileage = m.last_vidange_mileage + m.vidange_interval_km
        v.vidange_km_left = due_mileage - v.mileage

        # attach maintenance object for template
        v.m = m

    return render(request, "admin_maintenance.html", {
        "vehicles": vehicles
    })


def update_maintenance(request, vehicle_id):
    if request.method != "POST":
        return redirect("admin_maintenance")

    vehicle = get_object_or_404(Vehicle, id=vehicle_id)
    m = get_or_create_maintenance(vehicle)

    # insurance
    insurance_start = request.POST.get("insurance_start_date") or None
    insurance_duration = request.POST.get("insurance_duration") or None

    # visite/vignette
    visite_start = request.POST.get("visite_start_date") or None
    vignette_start = request.POST.get("vignette_start_date") or None

    # vidange
    last_vidange_mileage = request.POST.get("last_vidange_mileage")
    vidange_interval_km = request.POST.get("vidange_interval_km")

    # parse dates safely
    def parse_date(d):
        if not d:
            return None
        try:
            return datetime.strptime(d, "%Y-%m-%d").date()
        except ValueError:
            return None

    m.insurance_start_date = parse_date(insurance_start)
    m.insurance_duration = insurance_duration

    m.visite_start_date = parse_date(visite_start)
    m.vignette_start_date = parse_date(vignette_start)

    if last_vidange_mileage:
        try:
            m.last_vidange_mileage = int(last_vidange_mileage)
        except ValueError:
            messages.error(request, "Kilométrage vidange invalide.")
            return redirect("admin_maintenance")

    if vidange_interval_km:
        try:
            m.vidange_interval_km = int(vidange_interval_km)
        except ValueError:
            messages.error(request, "Intervalle vidange invalide.")
            return redirect("admin_maintenance")

    m.save()

    # ✅ optional: when you update maintenance, we mark related alerts as done
    # because you just fixed it
    # Insurance
    MaintenanceAlert.objects.filter(vehicle=vehicle, type="assurance", status="en attente").update(status="effectuée")
    MaintenanceAlert.objects.filter(vehicle=vehicle, type="visite", status="en attente").update(status="effectuée")
    MaintenanceAlert.objects.filter(vehicle=vehicle, type="vignette", status="en attente").update(status="effectuée")
    MaintenanceAlert.objects.filter(vehicle=vehicle, type="vidange", status="en attente").update(status="effectuée")

    # ✅ re-check if it still needs alerts (if expiry is soon, it will recreate/update)
    run_maintenance_checks(vehicle)

    messages.success(request, "Maintenance mise à jour ✅")
    return redirect("admin_maintenance")


def alerts_page(request):
    update_expired_reservations()

    alerts_pending = MaintenanceAlert.objects.select_related("vehicle").filter(status="en attente").order_by("alert_date")
    alerts_done = MaintenanceAlert.objects.select_related("vehicle").filter(status="effectuée").order_by("-updated_at")

    today = timezone.now().date()
    for a in alerts_pending:
        a.days_left = (a.alert_date - today).days if a.alert_date else None
        if a.days_left is not None and a.days_left < 0:
            a.days_left = 0

    return render(request, "admin_alerts.html", {
        "alerts_pending": alerts_pending,
        "alerts_done": alerts_done,
    })


def mark_alert_done(request, alert_id):
    if request.method != "POST":
        return redirect("admin_alerts")

    alert = get_object_or_404(MaintenanceAlert, id=alert_id)
    vehicle = alert.vehicle

    # ✅ Mark alert done
    alert.status = "effectuée"
    alert.save()

    # ✅ If it's a vidange alert -> store current vehicle mileage
    if alert.type == "vidange":
        maintenance, created = MaintenanceInfo.objects.get_or_create(
            vehicle=vehicle,
            defaults={
                "vidange_interval_km": 10000,
                "last_vidange_mileage": vehicle.mileage
            }
        )

        maintenance.last_vidange_mileage = vehicle.mileage
        maintenance.save()

        # (optional but recommended) refresh maintenance alerts after update
        run_maintenance_checks(vehicle)

    messages.success(request, "Alerte marquée comme effectuée ✅")
    return redirect("admin_alerts")

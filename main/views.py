from django.shortcuts import render, redirect, get_object_or_404
from main.models import Vehicle, Reservation
from django.utils import timezone
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from .models import *
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
# Create your views here.
import json
from django.db.models import Prefetch
from datetime import datetime


def login_page(request):
    if request.user.is_authenticated:
        if Boss.objects.filter(user = request.user):
            boss = Boss.objects.get(user = request.user.id)
            return redirect("boss_homepage")
        else:
            return redirect("homepage")
    else:
        if request.method == "POST":
            username = request.POST["username"]
            password = request.POST["password"]
            user = authenticate(request, username = username, password= password)
            if user is not None:
                login(request,user)
                return redirect("login_page")
            else:
                return redirect("login_page")
                

        # else:
        #     return redirect("home_page")
        return render(request, "sign-in.html")
    
def logout_page(request):
    logout(request)
    return redirect("login_page")
    
@csrf_exempt
def create_client_ajax(request):
    if request.method == "POST":
        try:
            client = Client.objects.create(
                name=request.POST['client_name'],
                last_name=request.POST['client_last_name'],
                email=request.POST['client_email'],
                phone_number=request.POST['client_phone'],
                    user=request.user if request.user.is_authenticated else None,
                front_pic_of_license=request.FILES.get('client_front_license'),
                back_pic_of_license=request.FILES.get('client_back_license')
            )
            return JsonResponse({'success': True, 'client_id': client.id})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})


def homepage(request):
    vehicles = Vehicle.objects.prefetch_related("images").all()

    # ✅ group by model: make + model + year + daily_rate
    grouped = {}
    for v in vehicles:
        key = (v.make, v.model, v.year, str(v.daily_rate))

        if key not in grouped:
            grouped[key] = {
                "make": v.make,
                "model": v.model,
                "year": v.year,
                "daily_rate": v.daily_rate,
                "hourly_rate": v.hourly_rate,
                "gas_type": v.gas_type,
                "transmition": v.transmition,
                "variants": []
            }

        img = v.images.first().image.url if v.images.first() else None
        grouped[key]["variants"].append({
            "id": v.id,
            "color": v.color,
            "registration_number": v.registration_number,
            "image": img,
        })

    vehicle_groups = list(grouped.values())

    # ✅ availability map per vehicle_id (disable these ranges in date picker)
    now = timezone.now()
    availability_map = {}

    for v in vehicles:
        reservations = Reservation.objects.filter(
            vehicle=v,
            status__in=["active", "en attente de confirmation"],
            end_date__gte=now
        ).order_by("start_date")

        disabled_ranges = []
        for r in reservations:
            disabled_ranges.append({
                "from": r.start_date.strftime("%Y-%m-%d"),
                "to": r.end_date.strftime("%Y-%m-%d"),
            })

        availability_map[str(v.id)] = disabled_ranges

    return render(request, "homepage.html", {
        "vehicle_groups": vehicle_groups,
        "availability_map_json": json.dumps(availability_map),
    })

def make_reservation(request, vehicle_id):
    if request.method == "POST":
        vehicle = get_object_or_404(Vehicle, pk=vehicle_id)
        start_date = request.POST['start_date']
        end_date = request.POST['end_date']
        client_name = request.POST['client_name']
        client_email = request.POST['client_email']
        client_phone = request.POST['client_phone']

        Reservation.objects.create(
            vehicle=vehicle,
            start_date=start_date,
            end_date=end_date,
            total_price=vehicle.daily_rate,  # You could calculate days * rate
            status='réservé',
        )
        messages.success(request, f'Réservation de {vehicle.make} {vehicle.model} réussie !')
        return redirect('landing')

def reserve_public_vehicle(request):
    if request.method != "POST":
        return redirect("homepage")

    vehicle_id = request.POST.get("vehicle_id")
    start_date_str = request.POST.get("start_date")
    end_date_str = request.POST.get("end_date")

    # ✅ client info
    name = request.POST.get("name", "").strip()
    last_name = request.POST.get("last_name", "").strip()
    phone = request.POST.get("phone_number", "").strip()
    email = request.POST.get("email", "").strip()

    front_license = request.FILES.get("front_pic_of_license")
    back_license = request.FILES.get("back_pic_of_license")

    if not vehicle_id or not start_date_str or not end_date_str:
        messages.error(request, "Veuillez remplir les dates + choisir la couleur.")
        return redirect("homepage")

    if not name or not last_name or not phone:
        messages.error(request, "Veuillez remplir votre nom + prénom + téléphone.")
        return redirect("homepage")

    vehicle = get_object_or_404(Vehicle, id=vehicle_id)

    try:
        start_date = timezone.make_aware(datetime.fromisoformat(start_date_str))
        end_date = timezone.make_aware(datetime.fromisoformat(end_date_str))
    except ValueError:
        messages.error(request, "Format de date invalide.")
        return redirect("homepage")

    now = timezone.now()
    if start_date < now or end_date < now:
        messages.error(request, "Impossible de réserver dans le passé.")
        return redirect("homepage")

    if end_date <= start_date:
        messages.error(request, "La date de fin doit être après la date de début.")
        return redirect("homepage")

    # ✅ block double booking (active + pending)
    conflict = Reservation.objects.filter(
        vehicle=vehicle,
        status__in=["active", "en attente de confirmation"],
        start_date__lt=end_date,
        end_date__gt=start_date,
    ).exists()

    if conflict:
        messages.error(request, "Ce véhicule est déjà réservé sur ces dates.")
        return redirect("homepage")

    # ✅ calculate real price (server-side = secure)
    days = max(1, (end_date.date() - start_date.date()).days)
    total_price = days * vehicle.daily_rate

    # ✅ create client
    client = Client.objects.create(
        name=name,
        last_name=last_name,
        phone_number=phone,
        email=email if email else None,
        front_pic_of_license=front_license,
        back_pic_of_license=back_license,
        user=None
    )

    # ✅ create reservation (pending whatsapp)
    Reservation.objects.create(
        vehicle=vehicle,
        client=client,
        start_date=start_date,
        end_date=end_date,
        total_price=total_price,
        status="en attente de confirmation",
        confirmed=False,
    )

    messages.success(
        request,
        f"✅ Demande envoyée ({days} jour(s) – {total_price} MAD). Confirmation WhatsApp bientôt."
    )

    return redirect("homepage")

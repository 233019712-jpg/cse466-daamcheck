from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render

from predictor.models import RetailPrediction
from .forms import UserRegisterForm


def register_view(request):
    if request.user.is_authenticated:
        return redirect("analysis:home")
    form = UserRegisterForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            profile = user.userprofile
            profile.role = form.cleaned_data["role"]
            profile.organization = form.cleaned_data["organization"]
            profile.save(update_fields=["role", "organization"])
        login(request, user)
        messages.success(request, "Your DaamCheck account is ready.")
        return redirect("analysis:home")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile_view(request):
    count = RetailPrediction.objects.filter(user=request.user).count()
    return render(request, "accounts/profile.html", {"prediction_count": count})

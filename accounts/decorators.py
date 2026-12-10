from functools import wraps

from django.shortcuts import render


def analyst_required(view):
    """Apply below login_required on analyst views."""
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        # UserProfile.user has no related_name, so the reverse accessor is "userprofile".
        profile = getattr(request.user, "userprofile", None)
        if request.user.is_superuser or (profile is not None and profile.role == "analyst"):
            return view(request, *args, **kwargs)
        return render(request, "403_role.html", status=403)

    return wrapped

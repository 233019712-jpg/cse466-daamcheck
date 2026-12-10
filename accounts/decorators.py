from functools import wraps

from django.shortcuts import render


def analyst_required(view):
    """Apply below login_required on analyst views."""
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.user.is_superuser or request.user.userprofile.role == "analyst":
            return view(request, *args, **kwargs)
        return render(request, "403_role.html", status=403)

    return wrapped

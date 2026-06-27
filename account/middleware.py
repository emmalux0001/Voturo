from django.utils.deprecation import MiddlewareMixin
from django.urls import reverse
from django.shortcuts import redirect
from django.contrib import messages


class AccountCheckMiddleWare(MiddlewareMixin):

    def process_view(self, request, view_func, view_args, view_kwargs):

        modulename = view_func.__module__
        user = request.user

        if not user.is_authenticated:

            allowed = [
                reverse("account_login"),
                reverse("account_register"),
            ]

            if (
                request.path in allowed
                or modulename == "django.contrib.auth.views"
            ):
                return None

            if modulename in [
                "administrator.views",
                "voting.views",
            ]:
                messages.error(
                    request,
                    "You need to login first."
                )

            return redirect(reverse("account_login"))

        if user.user_type == "1":

            if (
                modulename == "voting.views"
                and request.path != reverse("fetch_ballot")
            ):

                messages.error(
                    request,
                    "You do not have permission to access this page."
                )

                return redirect(reverse("adminDashboard"))

        elif user.user_type == "2":

            if modulename == "administrator.views":

                messages.error(
                    request,
                    "You do not have permission to access this page."
                )

                return redirect(reverse("voterDashboard"))

        else:

            return redirect(reverse("account_login"))

        return None
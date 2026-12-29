# accounts/views.py
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView

from core.seo.utils import absolute_url, get_og_image
from core.views import SeoMixin
from prompt_studio.encryption import is_available
from prompt_studio.models import AccountStorage

from .forms import UserAccountForm


class AccountDashboardView(LoginRequiredMixin, SeoMixin, TemplateView):
    template_name = "account/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        canonical = absolute_url(self.request.path)
        title = _("My account")
        description = _(
            "Manage your MentoroAI profile, settings and editorial access."
        )
        context["seo"] = self.build_seo(
            self.request,
            title=title,
            description=description,
            canonical=canonical,
            og_image=get_og_image(),
            alternates=None,
            robots="noindex,nofollow",
        )

        context["user_account_form"] = UserAccountForm(instance=self.request.user)
        context["prompt_storage_available"] = is_available()
        # Shown without a key on the server, too: the projects are still there.
        context["prompt_storage"] = AccountStorage.objects.filter(user=self.request.user).first()
        return context

    def post(self, request, *args, **kwargs):
        form = UserAccountForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, _("Your profile has been updated."))
            return redirect("account_dashboard")

        context = self.get_context_data()
        context["user_account_form"] = form
        return self.render_to_response(context)

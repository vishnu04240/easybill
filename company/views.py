from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from .models import Company
from .forms import CompanyForm


@login_required
def company_profile(request):
    company = Company.objects.first()

    if request.method == 'POST':
        if company:
            form = CompanyForm(request.POST, request.FILES, instance=company)
        else:
            form = CompanyForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            request.session['profile_saved'] = True
            return redirect('company_profile')
    else:
        form = CompanyForm(instance=company) if company else CompanyForm()

    profile_saved = request.session.pop('profile_saved', False)

    return render(request, 'company/company_profile.html', {
        'form': form,
        'company': company,
        'profile_saved': profile_saved
    })
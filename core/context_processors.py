from audit.models import ChangeRequest, ChangeRequestStatus

def pending_changes(request):
    count = 0
    currency = 'RWF'
    hospital_logo_url = ''
    hospital_name = 'Hospital'
    if request.user.is_authenticated:
        if request.user.role == 'admin':
            count = ChangeRequest.objects.filter(status=ChangeRequestStatus.PENDING).count()
        try:
            from core.models import HospitalSettings
            s = HospitalSettings.get()
            currency = s.currency or 'RWF'
            hospital_name = s.hospital_name or 'Hospital'
            if s.logo:
                hospital_logo_url = s.logo.url
        except Exception:
            pass
    return {
        'pending_change_count': count,
        'currency': currency,
        'hospital_logo_url': hospital_logo_url,
        'hospital_name': hospital_name,
    }

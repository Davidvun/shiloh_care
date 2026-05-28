from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from core.models import Role
from core.decorators import role_required
from audit.models import AuditLog
from patients.models import Visit, VisitStatus
from .models import Triage, Consultation


@role_required('nurse', 'admin')
def triage_create(request, visit_pk):
    visit = get_object_or_404(Visit, pk=visit_pk, is_deleted=False)
    if hasattr(visit, 'triage'):
        messages.warning(request, "Triage already recorded for this visit.")
        return redirect('visit_detail', pk=visit_pk)
    if request.method == 'POST':
        d = request.POST
        try:
            triage = Triage.objects.create(
                visit=visit,
                temperature=d.get('temperature') or None,
                blood_pressure=d.get('blood_pressure', ''),
                pulse_rate=d.get('pulse_rate') or None,
                respiratory_rate=d.get('respiratory_rate') or None,
                weight=d.get('weight') or None,
                height=d.get('height') or None,
                oxygen_saturation=d.get('oxygen_saturation') or None,
                chief_complaint=d['chief_complaint'],
                notes=d.get('notes', ''),
                recorded_by=request.user
            )
            visit.status = VisitStatus.IN_PROGRESS
            visit.save()
            AuditLog.objects.create(
                user=request.user, action='CREATE_TRIAGE', model_name='Triage',
                object_id=str(triage.id), description=f"Triage recorded for visit {visit_pk}",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            messages.success(request, "Triage recorded.")
            return redirect('visit_detail', pk=visit_pk)
        except Exception as e:
            messages.error(request, f"Error: {e}")
    return render(request, 'clinical/triage_form.html', {'visit': visit})


@role_required('doctor', 'admin')
def consultation_create(request, visit_pk):
    """Step 1 — Initial Assessment: complaint, history, examination findings."""
    visit = get_object_or_404(Visit, pk=visit_pk, is_deleted=False)
    if request.user.role == Role.DOCTOR and visit.doctor != request.user:
        messages.error(request, "You are not assigned to this patient.")
        return redirect('dashboard')

    # If step 1 is already done (consultation exists with a complaint), send to step 2
    existing = getattr(visit, 'consultation', None)
    if existing and existing.presenting_complaint and existing.diagnosis:
        return redirect('consultation_edit', visit_pk=visit_pk)

    if request.method == 'POST':
        d = request.POST
        if existing:
            # Update existing step-1 data
            existing.presenting_complaint = d.get('presenting_complaint', existing.presenting_complaint)
            existing.history = d.get('history', existing.history)
            existing.examination_findings = d.get('examination_findings', existing.examination_findings)
            existing.save()
            AuditLog.objects.create(
                user=request.user, action='UPDATE_CONSULTATION_STEP1', model_name='Consultation',
                object_id=str(existing.id), description=f"Assessment updated for visit {visit_pk}",
                ip_address=request.META.get('REMOTE_ADDR')
            )
        else:
            existing = Consultation.objects.create(
                visit=visit,
                presenting_complaint=d.get('presenting_complaint', ''),
                history=d.get('history', ''),
                examination_findings=d.get('examination_findings', ''),
                doctor=request.user
            )
            AuditLog.objects.create(
                user=request.user, action='CREATE_CONSULTATION_STEP1', model_name='Consultation',
                object_id=str(existing.id), description=f"Assessment recorded for visit {visit_pk}",
                ip_address=request.META.get('REMOTE_ADDR')
            )
        messages.success(request, "Assessment saved. Now complete the diagnosis and plan.")
        return redirect('consultation_step2', visit_pk=visit_pk)

    return render(request, 'clinical/consultation_form.html', {
        'visit': visit,
        'consultation': existing,
    })


@role_required('doctor', 'admin')
def consultation_step2(request, visit_pk):
    """Step 2 — Diagnosis & Plan: diagnosis, treatment, prescription, follow-up, admit/discharge."""
    visit = get_object_or_404(Visit, pk=visit_pk, is_deleted=False)
    if request.user.role == Role.DOCTOR and visit.doctor != request.user:
        messages.error(request, "Access denied.")
        return redirect('dashboard')

    consultation = getattr(visit, 'consultation', None)
    if not consultation:
        messages.warning(request, "Please complete the initial assessment first.")
        return redirect('consultation_create', visit_pk=visit_pk)

    if request.method == 'POST':
        d = request.POST
        patient_next = d.get('patient_next', 'none')
        consultation.diagnosis = d.get('diagnosis', '')
        consultation.treatment_plan = d.get('treatment_plan', '')
        consultation.prescription = d.get('prescription', '')
        consultation.follow_up_notes = d.get('follow_up_notes', '')
        consultation.admit_patient = (patient_next == 'admit')
        consultation.discharge_patient = (patient_next == 'discharge')
        consultation.save()

        if consultation.discharge_patient:
            visit.status = VisitStatus.COMPLETED
            visit.save()

        AuditLog.objects.create(
            user=request.user, action='UPDATE_CONSULTATION_STEP2', model_name='Consultation',
            object_id=str(consultation.id), description=f"Diagnosis & plan saved for visit {visit_pk}",
            ip_address=request.META.get('REMOTE_ADDR')
        )
        messages.success(request, "Consultation completed.")
        return redirect('visit_detail', pk=visit_pk)

    return render(request, 'clinical/consultation_step2.html', {
        'visit': visit,
        'consultation': consultation,
    })


@role_required('doctor', 'admin')
def consultation_edit(request, visit_pk):
    """Edit a fully-completed consultation (both steps done)."""
    visit = get_object_or_404(Visit, pk=visit_pk, is_deleted=False)
    if request.user.role == Role.DOCTOR and visit.doctor != request.user:
        messages.error(request, "Access denied.")
        return redirect('dashboard')
    consultation = get_object_or_404(Consultation, visit=visit)
    if request.method == 'POST':
        d = request.POST
        consultation.presenting_complaint = d.get('presenting_complaint', consultation.presenting_complaint)
        consultation.history = d.get('history', consultation.history)
        consultation.examination_findings = d.get('examination_findings', consultation.examination_findings)
        consultation.diagnosis = d.get('diagnosis', consultation.diagnosis)
        consultation.treatment_plan = d.get('treatment_plan', consultation.treatment_plan)
        consultation.prescription = d.get('prescription', consultation.prescription)
        consultation.follow_up_notes = d.get('follow_up_notes', consultation.follow_up_notes)
        patient_next = d.get('patient_next', 'none')
        consultation.admit_patient = (patient_next == 'admit')
        consultation.discharge_patient = (patient_next == 'discharge')
        consultation.save()
        if consultation.discharge_patient:
            visit.status = VisitStatus.COMPLETED
            visit.save()
        AuditLog.objects.create(
            user=request.user, action='EDIT_CONSULTATION', model_name='Consultation',
            object_id=str(consultation.id), description=f"Consultation edited for visit {visit_pk}",
            ip_address=request.META.get('REMOTE_ADDR')
        )
        messages.success(request, "Consultation updated.")
        return redirect('visit_detail', pk=visit_pk)

    # Show full edit form (both steps merged)
    return render(request, 'clinical/consultation_edit.html', {
        'visit': visit,
        'consultation': consultation,
    })


@role_required('doctor', 'admin')
def doctor_records(request):
    """Completed consultations for the logged-in doctor, with search and pagination."""
    PER_PAGE_OPTS = [5, 25, 50, 100]
    q = request.GET.get('q', '').strip()
    per_page = int(request.GET.get('per_page', 25))
    if per_page not in PER_PAGE_OPTS:
        per_page = 25

    qs = Visit.objects.filter(
        is_deleted=False,
        consultation__diagnosis__gt='',
    ).select_related('patient', 'doctor', 'consultation').order_by('-consultation__updated_at')

    if request.user.role == Role.DOCTOR:
        qs = qs.filter(doctor=request.user)

    if q:
        qs = qs.filter(
            Q(patient__full_name__icontains=q) |
            Q(patient__patient_id__icontains=q) |
            Q(consultation__diagnosis__icontains=q)
        )

    paginator = Paginator(qs, per_page)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)

    return render(request, 'clinical/doctor_records.html', {
        'page_obj': page_obj,
        'q': q,
        'total': paginator.count,
        'per_page': per_page,
        'per_page_options': PER_PAGE_OPTS,
        'base_qs': params.urlencode(),
    })

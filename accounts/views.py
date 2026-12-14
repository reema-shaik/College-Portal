
from django.shortcuts import render
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Avg
from django.utils import timezone

from students.models import (
    Student,
    StudentFace,
    Department,
    Course,
    Attendance,
    AttendanceSession,
    FeePayment,
    StudentFee,
    QuestionPaper,
    ExamResult,
    CollegeFeedback
)


def home(request):
    return render(request, 'home.html')


@staff_member_required
def admin_dashboard(request):
    today = timezone.localdate()

    total_students = Student.objects.count()
    total_departments = Department.objects.count()
    total_courses = Course.objects.count()

    today_sessions = AttendanceSession.objects.filter(session_date=today)
    today_attendance = Attendance.objects.filter(session__in=today_sessions).count()

    total_pending = StudentFee.objects.aggregate(total=Sum('total_fee'))['total'] or 0
    total_paid = StudentFee.objects.aggregate(total=Sum('paid_amount'))['total'] or 0

    total_fee_collection = total_paid
    pending_fee_amount = total_pending - total_paid

    total_question_papers = QuestionPaper.objects.count()
    pass_count = ExamResult.objects.filter(result='Pass').count()
    fail_count = ExamResult.objects.filter(result='Fail').count()

    average_rating = CollegeFeedback.objects.aggregate(average=Avg('rating'))['average'] or 0
    feedback_records = CollegeFeedback.objects.select_related('student').order_by('-submitted_date')

    context = {
        'total_students': total_students,
        'total_departments': total_departments,
        'total_courses': total_courses,
        'today_attendance': today_attendance,
        'total_fee_collection': total_fee_collection,
        'pending_fee_amount': pending_fee_amount,
        'total_question_papers': total_question_papers,
        'pass_count': pass_count,
        'fail_count': fail_count,
        'chart_pass_count': pass_count,
        'chart_fail_count': fail_count,
        'total_paid': total_paid,
        'average_rating': round(average_rating, 2),
        'feedback_records': feedback_records,
    }

    return render(request, 'accounts/admin_dashboard.html', context)


@login_required
def student_dashboard(request):
    try:
        student = Student.objects.get(user=request.user)
    except Student.DoesNotExist:
        return render(request, 'accounts/student_not_linked.html')

    attendance_records = Attendance.objects.filter(
        student=student
    ).select_related('session').order_by('-recorded_date')

    total_attendance = attendance_records.count()
    present_count = attendance_records.filter(
        attendance_status='Present'
    ).count()

    attendance_percentage = (
        round((present_count / total_attendance) * 100, 2)
        if total_attendance else 0
    )

    attendance_shortage = attendance_percentage < 75
    
    try:
        face_record = StudentFace.objects.get(student=student)
        face_registered = face_record.status and bool(face_record.face_image)
    except StudentFace.DoesNotExist:
        face_record = None
        face_registered = False
    
     

    face_consent_given = bool(
        face_record and face_record.consent_given and face_record.consent_date
    )

    subject_attendance = {}
    for record in attendance_records:
        subject = record.session.subject
        key = subject.id
        if key not in subject_attendance:
            subject_attendance[key] = {
                "subject_name": subject.subject_name,
                "total": 0,
                "present": 0
            }
        subject_attendance[key]["total"] += 1
        if record.attendance_status == "Present":
            subject_attendance[key]["present"] += 1

    subject_attendance_list = []
    for item in subject_attendance.values():
        total = item["total"]
        present = item["present"]
        percentage = round((present / total) * 100, 2) if total else 0
        item["percentage"] = percentage
        item["shortage"] = percentage < 75
        subject_attendance_list.append(item)

    fee_records = StudentFee.objects.filter(
        student=student
    ).select_related('fee_structure')

    fee_payments = FeePayment.objects.filter(
        student_fee__student=student
    ).select_related('student_fee', 'student_fee__fee_structure').order_by('-payment_date')

    total_fee = sum(f.total_fee for f in fee_records)
    paid_fee = sum(f.paid_amount for f in fee_records)
    pending_fee = total_fee - paid_fee

    exam_results = ExamResult.objects.filter(
        student=student
    ).select_related('subject').order_by('-semester')

    semester_summaries = []

    semesters = sorted(
        set(exam_results.values_list('semester', flat=True)),
        reverse=True
    )

    for semester in semesters:
        records = exam_results.filter(semester=semester)
        total_subjects = records.count()
        total_marks = sum(r.total_marks for r in records)
        passed_subjects = records.filter(result='Pass').count()
        failed_subjects = records.filter(result='Fail').count()

        average_marks = (
            round(total_marks / total_subjects, 2)
            if total_subjects else 0
        )

        semester_summaries.append({
            'semester': semester,
            'total_subjects': total_subjects,
            'total_marks': total_marks,
            'passed_subjects': passed_subjects,
            'failed_subjects': failed_subjects,
            'average_marks': average_marks,
        })

    context = {
        'student': student,
        'attendance_records': attendance_records,
        'subject_attendance_list': subject_attendance_list,
        'face_registered': face_registered,
        'face_record': face_record,
        'face_consent_given': face_consent_given,
        'total_attendance': total_attendance,
        'present_count': present_count,
        'attendance_percentage': attendance_percentage,
        'attendance_shortage': attendance_shortage,
        'fee_records': fee_records,
        'fee_payments': fee_payments,
        'total_fee': total_fee,
        'paid_fee': paid_fee,
        'pending_fee': pending_fee,
        'exam_results': exam_results,
        'semester_summaries': semester_summaries,
    }

    return render(
        request,
        'accounts/student_dashboard.html',
        context
    )

from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect


def student_login(request):
    error = ''

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None and Student.objects.filter(user=user).exists():
            login(request, user)
            return redirect('student_dashboard')

        error = 'Invalid student username or password.'

    return render(
        request,
        'accounts/student_login.html',
        {'error': error}
    )


def student_logout(request):
    logout(request)
    return redirect('student_login')



@login_required
def student_update_profile(request):
    try:
        student = Student.objects.get(user=request.user, status=True)
    except Student.DoesNotExist:
        return render(request, 'accounts/student_not_linked.html')

    message = ''

    if request.method == 'POST':
        email = request.POST.get('email', '').strip()

        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError

        try:
            validate_email(email)
            student.email = email
            student.save(update_fields=['email'])
            message = 'Email updated successfully!'
        except ValidationError:
            message = 'Please enter a valid email address.'

    return render(
        request,
        'accounts/student_update_profile.html',
        {'student': student, 'message': message}
    )



@login_required
def student_change_password(request):
    from django.contrib.auth.forms import PasswordChangeForm
    from django.contrib.auth import update_session_auth_hash

    form = PasswordChangeForm(request.user, request.POST or None)

    if request.method == 'POST' and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        return redirect('student_dashboard')

    return render(
        request,
        'accounts/student_change_password.html',
        {'form': form}
    )



@login_required
def student_feedback(request):
    try:
        student = Student.objects.get(user=request.user)
    except Student.DoesNotExist:
        return render(request, 'accounts/student_not_linked.html')

    error = ''
    success = ''

    if request.method == 'POST':
        rating = request.POST.get('rating', '')
        feedback_text = request.POST.get('feedback_text', '').strip()

        if rating not in ['1', '2', '3', '4', '5']:
            error = 'Please select a rating from 1 to 5.'
        elif not feedback_text:
            error = 'Please enter your feedback.'
        else:
            CollegeFeedback.objects.create(
                student=student,
                rating=int(rating),
                feedback_text=feedback_text
            )
            success = 'Your feedback was submitted successfully.'

    return render(request, 'accounts/student_feedback.html', {
        'student': student,
        'error': error,
        'success': success
    })

@login_required
def student_face_consent(request):
    try:
        student = Student.objects.get(
            user=request.user,
            status=True
        )
    except Student.DoesNotExist:
        return render(
            request,
            'accounts/student_not_linked.html'
        )

    face_record, created = StudentFace.objects.get_or_create(
        student=student
    )

    message = ''

    if request.method == 'POST':
        consent = request.POST.get('consent')

        if consent == 'yes':
            face_record.consent_given = True
            face_record.consent_date = timezone.now()
            face_record.save(
                update_fields=['consent_given', 'consent_date']
            )
            message = 'Your face recognition consent has been saved.'

        elif consent == 'no':
            if face_record.face_image:
                face_record.face_image.delete(save=False)

            if face_record.face_embedding_path:
                from pathlib import Path
                from django.conf import settings

                media_root = Path(settings.MEDIA_ROOT).resolve()
                embedding_file = (
                    media_root / face_record.face_embedding_path
                ).resolve()

                if embedding_file.is_relative_to(media_root):
                    if embedding_file.is_file():
                        embedding_file.unlink()

            face_record.face_image = None
            face_record.face_embedding_path = ''
            face_record.consent_given = False
            face_record.consent_date = None

            face_record.save(
                update_fields=[
                    'face_image',
                    'face_embedding_path',
                    'consent_given',
                    'consent_date'
                ]
            )

            message = (
                'Consent withdrawn. Biometric data deleted. '
                'You can use manual attendance.'
            )
    return render(
        request,
        'accounts/student_face_consent.html',
        {
            'student': student,
            'face_record': face_record,
            'message': message
        }
    )
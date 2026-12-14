from datetime import date, datetime
 
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.http import JsonResponse
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.http import require_POST
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
import base64
import json
import math
from pathlib import Path
from Crypto.Cipher import AES
import random
from django.db import transaction
from .models import QuestionBank, QuestionPaperItem
from django.contrib import messages
from openpyxl import load_workbook
from io import BytesIO
from xml.sax.saxutils import escape
from django.http import HttpResponse
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from .models import FeePayment, StudentFee

from .models import (
    Student,
    Department,
    Course,
    Attendance,
    AttendanceSession,
    Subject,
    QuestionPaper,
    StudentFace,
    ExamResult
)


# Secure Face Embedding Encryption

def get_face_encryption_key():
    key_path = Path.home() / 'college_portal_face_key.bin'
    if not key_path.exists():
        raise RuntimeError('Face encryption key is missing.')
    key = key_path.read_bytes()
    if len(key) != 32:
        raise RuntimeError('Invalid face encryption key.')
    return key


def encrypt_face_embedding(descriptor):
    if not isinstance(descriptor, list) or len(descriptor) != 128:
        raise ValueError('Invalid face descriptor.')
    values = [float(value) for value in descriptor]
    if not all(math.isfinite(value) for value in values):
        raise ValueError('Invalid descriptor values.')
    data = json.dumps(values).encode('utf-8')
    nonce = __import__('Crypto.Random', fromlist=['get_random_bytes']).get_random_bytes(12)
    cipher = AES.new(get_face_encryption_key(), AES.MODE_GCM, nonce=nonce)
    ciphertext, tag = cipher.encrypt_and_digest(data)
    return nonce + tag + ciphertext


def decrypt_face_embedding(encrypted_data):
    if len(encrypted_data) < 28:
        raise ValueError('Encrypted face data is invalid.')
    nonce = encrypted_data[:12]
    tag = encrypted_data[12:28]
    ciphertext = encrypted_data[28:]
    cipher = AES.new(get_face_encryption_key(), AES.MODE_GCM, nonce=nonce)
    data = cipher.decrypt_and_verify(ciphertext, tag)
    values = json.loads(data.decode('utf-8'))
    if not isinstance(values, list) or len(values) != 128:
        raise ValueError('Stored face descriptor is invalid.')
    values = [float(value) for value in values]
    if not all(math.isfinite(value) for value in values):
        raise ValueError('Stored descriptor contains invalid values.')
    return values


# 1. Attendance Report
@login_required
def attendance_report(request, student_id):

    if request.user.is_staff:
        student = get_object_or_404(Student, id=student_id)
    else:
        student = get_object_or_404(
            Student,
            id=student_id,
            user=request.user
        )

    subjects = Subject.objects.filter(
        course=student.course,
        semester=student.semester
    )

    report = []

    for subject in subjects:
        total_sessions = AttendanceSession.objects.filter(
            subject=subject,
            semester=student.semester,
            section=student.section
        ).count()

        present_count = Attendance.objects.filter(
            student=student,
            session__subject=subject,
            session__semester=student.semester,
            session__section=student.section,
            attendance_status='Present'
        ).count()

        absent_count = Attendance.objects.filter(
            student=student,
            session__subject=subject,
            session__semester=student.semester,
            session__section=student.section,
            attendance_status='Absent'
        ).count()

        percentage = (
            (present_count / total_sessions) * 100
            if total_sessions > 0 else 0
        )

        report.append({
            'subject': subject.subject_name,
            'total_sessions': total_sessions,
            'present_count': present_count,
            'absent_count': absent_count,
            'percentage': round(percentage, 2),
            'status': 'Eligible' if percentage >= 75 else 'Low Attendance'
        })

    return render(
        request,
        'students/attendance_report.html',
        {
            'student': student,
            'report': report
        }
    )

# 2. Question Paper Display
@login_required
def question_paper_view(request, paper_id):
    paper = get_object_or_404(
        QuestionPaper.objects.select_related('subject__course'),
        id=paper_id
    )

    # Students can view only approved papers.
    if not request.user.is_staff:

        if paper.approval_status != 'Approved':
            return HttpResponse(
                'Question paper is not approved.',
                status=403
            )

        student = get_object_or_404(
            Student,
            user=request.user,
            status=True
        )

        # Check student's course and semester.
        if (
            student.course_id != paper.subject.course_id
            or student.semester != paper.subject.semester
        ):
            return HttpResponse(
                'You cannot access this question paper.',
                status=403
            )

    questions = paper.items.select_related(
        'question'
    ).order_by('question_number')

    return render(
        request,
        'students/question_paper.html',
        {
            'paper': paper,
            'questions': questions
        }
    )
  
# 3. Automatic Question Paper Generation

@staff_member_required
def generate_question_paper(request):
    courses = Course.objects.filter(status=True)
    subjects = Subject.objects.select_related('course').all()
    context = {'courses': courses, 'subjects': subjects}

    if request.method == 'POST':
        try:
            title = request.POST.get('paper_title', '').strip()
            course_id = int(request.POST.get('course'))
            semester = int(request.POST.get('semester'))
            subject_id = int(request.POST.get('subject'))
            unit = int(request.POST.get('unit'))
            difficulty = request.POST.get('difficulty')
            total_marks = int(request.POST.get('total_marks'))
            duration = int(request.POST.get('duration'))

            if not title or total_marks <= 0 or duration <= 0:
                raise ValueError

            course = get_object_or_404(Course, id=course_id)
            subject = get_object_or_404(Subject, id=subject_id)

            if subject.course_id != course.id or subject.semester != semester:
                messages.error(request, 'Selected course, semester and subject do not match.')
                return render(request, 'students/generate_question_paper.html', context)

            if semester < 1 or semester > course.total_semesters or unit < 1 or unit > 5:
                raise ValueError

            if difficulty not in ('All', 'Easy', 'Medium', 'Hard'):
                raise ValueError

            question_set = QuestionBank.objects.filter(
                subject=subject,
                unit=unit,
                status=True
            )

            if difficulty != 'All':
                question_set = question_set.filter(difficulty=difficulty)

            questions = list(question_set)
            random.shuffle(questions)

            selected = {0: []}
            for question in questions:
                for current_sum in sorted(selected.keys(), reverse=True):
                    new_sum = current_sum + question.marks
                    if new_sum <= total_marks and new_sum not in selected:
                        selected[new_sum] = selected[current_sum] + [question]

            if total_marks not in selected:
                messages.error(request, 'Not enough active questions for these filters and total marks.')
                return render(request, 'students/generate_question_paper.html', context)

            selected_questions = selected[total_marks]

            with transaction.atomic():
                paper = QuestionPaper.objects.create(
                    subject=subject,
                    paper_title=title,
                    total_marks=total_marks,
                    duration_minutes=duration
                )
                for number, question in enumerate(selected_questions, start=1):
                    QuestionPaperItem.objects.create(
                        question_paper=paper,
                        question=question,
                        question_number=number
                    )

            return render(request, 'students/question_paper.html', {
                'paper': paper,
                'questions': paper.items.select_related('question').order_by('question_number')
            })

        except (ValueError, TypeError):
            messages.error(request, 'Please enter valid generation details.')

    return render(request, 'students/generate_question_paper.html', context)


# Question Paper Approval
@staff_member_required
def question_paper_approval_list(request):
    papers = QuestionPaper.objects.select_related('subject').order_by('-created_at')
    return render(request, 'students/question_paper_approval.html', {'papers': papers})


@staff_member_required
@require_POST
def update_question_paper_approval(request, paper_id):
    paper = get_object_or_404(QuestionPaper, id=paper_id)
    status = request.POST.get('approval_status')
    if status not in ('Approved', 'Rejected'):
        messages.error(request, 'Invalid approval status.')
    else:
        paper.approval_status = status
        paper.save(update_fields=['approval_status'])
        messages.success(request, 'Question paper status updated.')
    return redirect('question_paper_approval_list')



# Approved Question Paper PDF

@login_required
def question_paper_pdf(request, paper_id):
    paper = get_object_or_404(
        QuestionPaper.objects.select_related('subject__course'),
        id=paper_id
    )

    # Only approved papers can be downloaded.
    if paper.approval_status != 'Approved':
        return HttpResponse(
            'Question paper is not approved.',
            status=403
        )

    # Students can download only papers for their own course and semester.
    if not request.user.is_staff:
        student = get_object_or_404(
            Student,
            user=request.user,
            status=True
        )

        if (
            student.course_id != paper.subject.course_id
            or student.semester != paper.subject.semester
        ):
            return HttpResponse(
                'You cannot access this question paper.',
                status=403
            )

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = (
        f'attachment; filename="question_paper_{paper.id}.pdf"'
    )

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()

    story = [
        Paragraph(escape(paper.paper_title), styles['Title']),
        Paragraph(
            'Subject: ' + escape(paper.subject.subject_name),
            styles['Normal']
        ),
        Paragraph(f'Total Marks: {paper.total_marks}', styles['Normal']),
        Paragraph(
            f'Duration: {paper.duration_minutes} minutes',
            styles['Normal']
        ),
        Spacer(1, 12)
    ]

    for item in paper.items.select_related('question').order_by('question_number'):
        story.append(
            Paragraph(
                f"{item.question_number}. "
                f"{escape(item.question.question_text)}",
                styles['BodyText']
            )
        )
        story.append(
            Paragraph(
                f'Marks: {item.question.marks}',
                styles['Italic']
            )
        )
        story.append(Spacer(1, 8))

    doc.build(story)
    return response


# 3. Student Excel Upload
@staff_member_required
def student_excel_upload(request):
    if request.method == 'POST':
        excel_file = request.FILES.get('excel_file')

        if not excel_file:
            messages.error(request, 'Please select an Excel file.')
            return render(request, 'students/student_excel_upload.html')

        workbook = None
        created_count = 0
        skipped_count = 0
        seen_roll_numbers = set()

        try:
            workbook = load_workbook(
                excel_file,
                read_only=True,
                data_only=True
            )
            sheet = workbook.active

            first_row = next(
                sheet.iter_rows(min_row=1, max_row=1, values_only=True),
                None
            )

            if not first_row:
                raise ValueError('Excel file is empty.')

            headers = [
                str(value).strip().lower() if value is not None else ''
                for value in first_row
            ]

            while headers and not headers[-1]:
                headers.pop()

            required = [
                'roll number', 'name', 'email', 'department',
                'course', 'semester', 'section'
            ]
            allowed = required + ['academic year', 'admission year']

            if len(headers) != len(set(headers)):
                raise ValueError('Duplicate or blank column headings found.')

            if any(header not in headers for header in required):
                raise ValueError(
                    'Required columns: Roll Number, Name, Email, '
                    'Department, Course, Semester, Section.'
                )

            if any(header not in allowed for header in headers):
                raise ValueError('Unexpected Excel column heading found.')

            positions = {
                header: headers.index(header)
                for header in headers
            }

            for row_number, row in enumerate(
                sheet.iter_rows(min_row=2, values_only=True),
                start=2
            ):
                if not row or all(
                    value is None or str(value).strip() == ''
                    for value in row
                ):
                    continue

                try:
                    def cell(key):
                        index = positions[key]
                        return row[index] if index < len(row) else None

                    roll = str(cell('roll number') or '').strip()
                    name = str(cell('name') or '').strip()
                    email = str(cell('email') or '').strip()
                    dept = str(cell('department') or '').strip()
                    course_name = str(cell('course') or '').strip()
                    section = str(cell('section') or '').strip()
                    semester_value = cell('semester')

                    if not all([
                        roll, name, email, dept,
                        course_name, section
                    ]) or semester_value is None:
                        raise ValueError('Required details are missing.')

                    if '@' not in email or '.' not in email.split('@')[-1]:
                        raise ValueError('Invalid email address.')

                    if roll in seen_roll_numbers:
                        raise ValueError('Duplicate roll number in this file.')

                    seen_roll_numbers.add(roll)

                    if Student.objects.filter(roll_number=roll).exists():
                        raise ValueError('Roll number already exists.')

                    semester = int(semester_value)

                    if float(semester_value) != semester:
                        raise ValueError('Semester must be a whole number.')

                    department_obj = Department.objects.filter(
                        department_name__iexact=dept
                    ).first()

                    if department_obj is None:
                        raise ValueError('Department not found.')

                    course_obj = Course.objects.filter(
                        course_name__iexact=course_name,
                        department=department_obj,
                        status=True
                    ).first()

                    if course_obj is None:
                        raise ValueError('Active course not found.')

                    if semester < 1 or semester > course_obj.total_semesters:
                        raise ValueError('Invalid semester for this course.')

                    academic_year = ''
                    admission_year = None

                    if 'academic year' in positions:
                        value = cell('academic year')
                        if value is not None:
                            academic_year = str(value).strip()

                    if 'admission year' in positions:
                        value = cell('admission year')
                        if value not in (None, ''):
                            admission_year = int(value)
                            if admission_year < 1:
                                raise ValueError('Invalid admission year.')

                    Student.objects.create(
                        name=name,
                        roll_number=roll,
                        email=email,
                        department=dept,
                        department_ref=department_obj,
                        course=course_obj,
                        semester=semester,
                        year=((semester - 1) // 2) + 1,
                        section=section,
                        academic_year=academic_year,
                        admission_year=admission_year
                    )

                    created_count += 1

                except (ValueError, TypeError, OverflowError) as error:
                    skipped_count += 1
                    messages.warning(
                        request,
                        f'Excel row {row_number}: {error}'
                    )

            messages.success(
                request,
                f'{created_count} students uploaded; '
                f'{skipped_count} rows skipped.'
            )

        except Exception as error:
            messages.error(request, f'Excel upload error: {error}')

        finally:
            if workbook is not None:
                workbook.close()

    return render(request, 'students/student_excel_upload.html')

# Face Attendance Page

@staff_member_required
def face_attendance_page(request):

    students = Student.objects.filter(
    status=True,
    face_record__status=True
).select_related('course').distinct().order_by('name')

    selected_roll_number = request.GET.get('roll_number')

    student = None
    face_record = None
    sessions = AttendanceSession.objects.none()

    if selected_roll_number:
        student = get_object_or_404(
            students,
            roll_number=selected_roll_number
        )

        face_record = get_object_or_404(
            StudentFace,
            student=student,
            status=True
        )

        
        sessions = AttendanceSession.objects.filter(
            subject__course=student.course,
            semester=student.semester,
            section=student.section,
            status='Open'
        ).order_by('-id')

    return render(
        request,
        'students/face_attendance.html/face_attendance.html',
        {
            'students': students,
            'student': student,
            'face_record': face_record,
            'sessions': sessions
        }
    )


    
 # Save Captured Face Photo
@staff_member_required
def upload_face_photo(request):

    if request.method != 'POST':
        return JsonResponse({
            'success': False,
            'message': 'POST request required.'
        }, status=405)

    image_data = request.POST.get('image')

    if not image_data or ',' not in image_data:
        return JsonResponse({
            'success': False,
            'message': 'No photo received.'
        }, status=400)

    try:
        image_format, image_string = image_data.split(',', 1)

        image_bytes = base64.b64decode(
            image_string,
            validate=True
        )

        if len(image_bytes) > 5 * 1024 * 1024:
            return JsonResponse({
                'success': False,
                'message': 'Photo is too large.'
            }, status=400)

        student = Student.objects.get(
            roll_number='STU001'
        )

        face_record, created = StudentFace.objects.get_or_create(
            student=student
        )

        face_record.face_image.save(
            'captured.jpg',
            ContentFile(image_bytes),
            save=True
        )

        return JsonResponse({
            'success': True,
            'message': 'Photo saved to Reema StudentFace successfully!'
        })

    except Student.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': 'Student STU001 not found.'
        }, status=404)

    except Exception as error:
        return JsonResponse({
            'success': False,
            'message': str(error)
        }, status=400)
        
# Save Encrypted Face Embedding

@staff_member_required
@require_POST
def save_face_embedding(request):
    roll_number = request.POST.get('roll_number')
    descriptor_data = request.POST.get('descriptor')

    if not roll_number or not descriptor_data:
        return JsonResponse({
            'success': False,
            'message': 'Student or face descriptor is missing.'
        }, status=400)

    try:
        student = get_object_or_404(
            Student,
            roll_number=roll_number,
            status=True
        )

        face_record = get_object_or_404(
            StudentFace,
            student=student,
            status=True
        )
        if not face_record.consent_given or not face_record.consent_date:
            return JsonResponse({
                'success': False,
                'message': 'Student consent is required before face registration.'
            }, status=403)

        if not face_record.face_image:
            return JsonResponse({
                'success': False,
                'message': 'Register a student face photo first.'
            }, status=400)

        descriptor = json.loads(descriptor_data)
        encrypted_data = encrypt_face_embedding(descriptor)

        embedding_dir = Path(settings.MEDIA_ROOT) / 'face_embeddings'
        embedding_dir.mkdir(parents=True, exist_ok=True)

        file_name = f'student_{student.id}.bin'
        file_path = embedding_dir / file_name
        file_path.write_bytes(encrypted_data)

        face_record.face_embedding_path = (
            f'face_embeddings/{file_name}'
        )
        face_record.save(update_fields=['face_embedding_path'])

        return JsonResponse({
            'success': True,
            'message': 'Encrypted face embedding saved successfully.'
        })

    except (ValueError, TypeError, RuntimeError, OSError):
        return JsonResponse({
            'success': False,
            'message': 'Could not save the face embedding. Please check the registered photo and encryption setup.'
        }, status=400)


# Save Face Recognition Attendance

@staff_member_required
@require_POST
def save_face_attendance(request):

    roll_number = request.POST.get('roll_number')
    session_id = request.POST.get('session_id')
    descriptor_data = request.POST.get('descriptor')

    if not roll_number or not session_id or not descriptor_data:
        return JsonResponse({
            'success': False,
            'message': 'Required attendance or face details are missing.'
        }, status=400)

    try:
        student = get_object_or_404(
            Student,
            roll_number=roll_number,
            status=True
        )

        session = get_object_or_404(
            AttendanceSession,
            id=session_id,
            status='Open'
        )

        if (
            student.semester != session.semester
            or student.section != session.section
            or student.course != session.subject.course
        ):
            return JsonResponse({
                'success': False,
                'message': 'Student does not belong to this session.'
            }, status=403)

        face_record = get_object_or_404(
            StudentFace,
            student=student,
            status=True
        )
        if not face_record.consent_given or not face_record.consent_date:
            return JsonResponse({
                'success': False,
                'message': 'Student consent is required for face attendance. Please use manual attendance.'
            }, status=403)

        if not face_record.face_embedding_path:
            return JsonResponse({
                'success': False,
                'message': 'Please register the encrypted face embedding first.'
            }, status=400)

        descriptor = json.loads(descriptor_data)

        if not isinstance(descriptor, list) or len(descriptor) != 128:
            raise ValueError('Invalid face descriptor.')

        captured = [float(value) for value in descriptor]

        if not all(math.isfinite(value) for value in captured):
            raise ValueError('Invalid descriptor values.')

        embedding_path = (
            Path(settings.MEDIA_ROOT) / face_record.face_embedding_path
        )

        if not embedding_path.is_file():
            return JsonResponse({
                'success': False,
                'message': 'Registered encrypted face embedding was not found.'
            }, status=400)

        encrypted_data = embedding_path.read_bytes()
        registered = decrypt_face_embedding(encrypted_data)

        distance = math.sqrt(sum(
            (a - b) ** 2
            for a, b in zip(registered, captured)
        ))

        if distance >= 0.6:
            return JsonResponse({
                'success': False,
                'message': 'Face does not match the registered student.'
            }, status=403)

        confidence = max(0.0, 1.0 - distance)

        attendance, created = Attendance.objects.get_or_create(
            student=student,
            session=session,
            defaults={
                'attendance_status': 'Present',
                'recognition_method': 'Face',
                'confidence_score': confidence
            }
        )

        if not created:
            return JsonResponse({
                'success': False,
                'message': 'Attendance already recorded for this session.'
            }, status=409)

        return JsonResponse({
            'success': True,
            'message': 'Face attendance recorded successfully!'
        })

    except (ValueError, TypeError, RuntimeError, OSError):
        return JsonResponse({
            'success': False,
            'message': 'Face verification failed. Please register the face again or use manual verification.'
        }, status=400)


@login_required
def fee_payment_receipt(request, payment_id):

    payment = get_object_or_404(
        FeePayment.objects.select_related(
            'student_fee__student',
            'student_fee__fee_structure__course'
     ),
        id=payment_id
    )

    if not request.user.is_staff:
        if payment.student_fee.student.user_id != request.user.id:
            from django.http import HttpResponseForbidden
            return HttpResponseForbidden(
                'You cannot access another student receipt.'
            )
    

    fee = payment.student_fee
    student = fee.student
    structure = fee.fee_structure

    buffer = BytesIO()

    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4
    )

    styles = getSampleStyleSheet()
    elements = []

    elements.append(
        Paragraph("COLLEGE FEE PAYMENT RECEIPT", styles['Title'])
    )
    elements.append(Spacer(1, 20))

    data = [
        ['Receipt Detail', 'Information'],
        ['Payment ID', str(payment.id)],
        ['Student Name', student.name],
        ['Roll Number', student.roll_number],
        ['Course', structure.course.course_name],
        ['Semester', str(structure.semester)],
        ['Academic Year', structure.academic_year],
        ['Payment Date', str(payment.payment_date)],
        ['Payment Method', payment.payment_method],
        ['Transaction ID', payment.transaction_id or '-'],
        ['Total Fee', f"INR {fee.total_fee:,.2f}"],
        ['Concession', f"INR {fee.concession_amount:,.2f}"],
        ['Payable Fee', f"INR {fee.payable_fee:,.2f}"],
        ['This Payment', f"INR {payment.paid_amount:,.2f}"],
        ['Total Paid', f"INR {fee.paid_amount:,.2f}"],
        ['Balance Amount', f"INR {fee.balance_amount:,.2f}"],
        ['Payment Status', fee.payment_status],
    ]

    table = Table(data, colWidths=[160, 300])

    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('PADDING', (0, 0), (-1, -1), 8),
    ]))

    elements.append(table)
    elements.append(Spacer(1, 20))
    elements.append(
        Paragraph("Thank you.", styles['Normal'])
    )

    pdf.build(elements)

    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/pdf'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="fee_receipt_{payment.id}.pdf"'
    )

    return response


@staff_member_required
@require_POST
def record_fee_payment(request):

    fee_id = request.POST.get('fee_id')
    amount = request.POST.get('paid_amount')
    method = request.POST.get('payment_method')
    transaction_id = request.POST.get('transaction_id', '').strip()

    try:
        fee = get_object_or_404(StudentFee, id=fee_id)

        payment_amount = Decimal(amount)

        if not payment_amount.is_finite() or payment_amount <= 0:
            messages.error(request, 'Enter a valid payment amount.')
            return redirect('/admin/')

        if payment_amount > fee.balance_amount:
            messages.error(request, 'Payment cannot exceed the remaining balance.')
            return redirect('/admin/')

        if method not in ['Cash', 'UPI', 'Online', 'Card']:
            messages.error(request, 'Invalid payment method.')
            return redirect('/admin/')

        with transaction.atomic():
            payment = FeePayment.objects.create(
                student_fee=fee,
                paid_amount=payment_amount,
                payment_date=timezone.localdate(),
                payment_method=method,
                transaction_id=transaction_id
         )

        return redirect(
            'fee_payment_receipt',
            payment_id=payment.id
        )

    except (ValueError, TypeError, InvalidOperation):
        messages.error(request, 'Please enter a valid payment amount.')
        return redirect('/admin/')
   
                                                                                         
@staff_member_required
def fee_payment_page(request):

    fees = StudentFee.objects.select_related(
        'student',
        'fee_structure__course'
    ).order_by('student__name')

    return render(
        request,
        'students/fee_payment.html',
        {
            'fees': fees
        }
    )
        
# Attendance Excel Upload
@staff_member_required
def exam_result_excel_upload(request):
    if request.method == 'POST':
        excel_file = request.FILES.get('excel_file')

        if not excel_file:
            messages.error(request, 'Please select an Excel file.')
            return render(request, 'students/exam_result_excel_upload.html')

        workbook = None
        created_count = 0
        skipped_count = 0
        seen_records = set()
        row_errors = []

        try:
            workbook = load_workbook(
                excel_file,
                read_only=True,
                data_only=True
            )
            sheet = workbook.active

            header_row = next(
                sheet.iter_rows(min_row=1, max_row=1, values_only=True),
                None
            )

            if not header_row:
                raise ValueError('The Excel file is empty.')

            headers = [
                str(value).strip().lower().replace('_', ' ')
                if value is not None else ''
                for value in header_row
            ]

            while headers and headers[-1] == '':
                headers.pop()

            required_headers = [
                'roll number',
                'subject code',
                'semester',
                'internal marks',
                'external marks'
            ]

            if len(headers) != len(set(headers)):
                raise ValueError('Duplicate column headings found.')

            if set(headers) != set(required_headers):
                raise ValueError(
                    'Required columns: Roll Number, Subject Code, '
                    'Semester, Internal Marks, External Marks.'
                )

            column_index = {
                name: headers.index(name)
                for name in required_headers
            }

            for row in sheet.iter_rows(min_row=2, values_only=True):
                if not row or all(
                    value is None or str(value).strip() == ''
                    for value in row
                ):
                    continue

                try:
                    values = {
                        name: row[index] if index < len(row) else None
                        for name, index in column_index.items()
                    }

                    roll_number = str(
                        values['roll number'] or ''
                    ).strip()

                    subject_code = str(
                        values['subject code'] or ''
                    ).strip()

                    if not roll_number or not subject_code:
                        raise ValueError('Missing student or subject.')

                    semester_value = values['semester']
                    semester = int(semester_value)

                    if isinstance(semester_value, bool) or float(semester_value) != semester:
                        raise ValueError('Invalid semester.')

                    internal_value = values['internal marks']
                    external_value = values['external marks']

                    if isinstance(internal_value, bool) or isinstance(external_value, bool):
                        raise ValueError('Invalid marks.')

                    internal_marks = float(internal_value)
                    external_marks = float(external_value)

                    if not math.isfinite(internal_marks) or not math.isfinite(external_marks):
                        raise ValueError('Marks must be finite numbers.')

                    if not 0 <= internal_marks <= 40:
                        raise ValueError('Internal marks must be between 0 and 40.')

                    if not 0 <= external_marks <= 60:
                        raise ValueError('External marks must be between 0 and 60.')

                    student = Student.objects.get(
                        roll_number=roll_number
                    )

                    if student.semester != semester:
                        raise ValueError('Semester does not match student.')

                    subject = Subject.objects.get(
                        subject_code=subject_code,
                        course_id=student.course_id,
                        semester=semester
                    )

                    record_key = (student.pk, subject.pk, semester)

                    if record_key in seen_records:
                        skipped_count += 1
                        continue

                    seen_records.add(record_key)

                    if ExamResult.objects.filter(
                        student=student,
                        subject=subject,
                        semester=semester
                    ).exists():
                        skipped_count += 1
                        continue

                    ExamResult.objects.create(
                        student=student,
                        subject=subject,
                        semester=semester,
                        internal_marks=internal_marks,
                        external_marks=external_marks
                    )

                    created_count += 1

                except (
                    Student.DoesNotExist,
                    Subject.DoesNotExist,
                    ValueError,
                    TypeError,
                    OverflowError
                ):
                    skipped_count += 1

            messages.success(
                request,
                f'{created_count} examination results uploaded. '
                f'{skipped_count} rows skipped.'
            )

        except Exception as e:
            messages.error(request, f'Excel upload error: {e}')

        finally:
            if workbook is not None:
                workbook.close()

    return render(request, 'students/exam_result_excel_upload.html')

@staff_member_required
def attendance_excel_upload(request):
    if request.method == 'POST':
        excel_file = request.FILES.get('excel_file')

        if not excel_file:
            messages.error(request, 'Please select an Excel file.')
            return render(request, 'students/attendance_excel_upload.html')

        workbook = None
        created_count = 0
        skipped_count = 0
        seen_records = set()
        row_errors = []

        try:
            workbook = load_workbook(
                excel_file,
                read_only=True,
                data_only=True
            )
            sheet = workbook.active

            header_row = next(
                sheet.iter_rows(min_row=1, max_row=1, values_only=True),
                None
            )

            if not header_row:
                raise ValueError('The Excel file is empty.')

            headers = [
                str(value).strip().lower().replace('_', ' ')
                if value is not None else ''
                for value in header_row
            ]

            while headers and headers[-1] == '':
                headers.pop()

            required_headers = [
                'roll number',
                'subject code',
                'date',
                'attendance status'
            ]

            if len(headers) != len(set(headers)):
                raise ValueError('Duplicate column headings found.')

            if set(headers) != set(required_headers):
                raise ValueError(
                    'Required columns: Roll Number, Subject Code, '
                    'Date, Attendance Status.'
                )

            column_index = {
                name: headers.index(name)
                for name in required_headers
            }

            for row_number, row in enumerate(
    sheet.iter_rows(min_row=2, values_only=True),
    start=2
):
                if not row or all(
                    value is None or str(value).strip() == ''
                    for value in row
                ):
                    continue

                try:
                    values = {
                        name: row[index] if index < len(row) else None
                        for name, index in column_index.items()
                    }

                    roll_number = str(
                        values['roll number'] or ''
                    ).strip()

                    subject_code = str(
                        values['subject code'] or ''
                    ).strip()

                    if not roll_number or not subject_code:
                        raise ValueError('Missing roll number or subject code.')

                    raw_date = values['date']

                    if isinstance(raw_date, datetime):
                        attendance_date = raw_date.date()
                    elif isinstance(raw_date, date):
                        attendance_date = raw_date
                    else:
                        date_text = str(raw_date).strip()
                        attendance_date = None

                        for date_format in (
                            '%Y-%m-%d',
                            '%d-%m-%Y',
                            '%d/%m/%Y'
                        ):
                            try:
                                attendance_date = datetime.strptime(
                                    date_text,
                                    date_format
                                ).date()
                                break
                            except ValueError:
                                continue

                        if attendance_date is None:
                            raise ValueError('Invalid date format.')

                    attendance_status = str(
                        values['attendance status'] or ''
                    ).strip().title()
                    
                    if attendance_status not in ['Present', 'Absent']:
                        raise ValueError(
                            f"Invalid attendance status '{attendance_status}'. "
                            "Allowed values are Present or Absent."
                        )
                    
                    student = Student.objects.get(
                        roll_number=roll_number
                    )

                    subject = Subject.objects.get(
                        subject_code=subject_code,
                        course_id=student.course_id,
                        semester=student.semester
                    )

                    sessions = AttendanceSession.objects.filter(
                        subject=subject,
                        session_date=attendance_date,
                        semester=student.semester,
                        section=student.section
                    )

                    if sessions.count() != 1:
                        raise ValueError(
                            'No unique matching attendance session found.'
                        )

                    session = sessions.first()
                    record_key = (student.pk, session.pk)

                    if record_key in seen_records:
                        skipped_count += 1
                        continue

                    seen_records.add(record_key)

                    attendance, created = Attendance.objects.get_or_create(
                        student=student,
                        session=session,
                        defaults={
                            'attendance_status': attendance_status,
                            'recognition_method': 'Excel'
                        }
                    )

                    if created:
                        created_count += 1
                    else:
                        skipped_count += 1
                                     
                except (
                    Student.DoesNotExist,
                    Subject.DoesNotExist,
                    ValueError,
                    TypeError,
                    OverflowError
                ) as error:
                    skipped_count += 1
                    row_errors.append(
                        f'Row {row_number}: {error}'
                    )

            messages.success(
                request,
                f'{created_count} attendance records uploaded. '
                f'{skipped_count} rows skipped.'
            )
            for error in row_errors:
                messages.warning(request, error)

        except Exception as e:
            messages.error(request, f'Excel upload error: {e}')

        finally:
            if workbook is not None:
                workbook.close()
    return render(request, 'students/attendance_excel_upload.html')




@staff_member_required
def low_attendance_report(request):
    report = []
    students = Student.objects.filter(status=True).select_related("course").order_by("name")

    for student in students:
        if not student.course_id or student.semester is None:
            continue

        subjects = Subject.objects.filter(
            course_id=student.course_id,
            semester=student.semester
        )

        for subject in subjects:
            sessions = AttendanceSession.objects.filter(
                subject=subject,
                semester=student.semester,
                section=student.section
            )

            total_sessions = sessions.count()
            if total_sessions == 0:
                continue

            present_count = Attendance.objects.filter(
                student=student,
                session__in=sessions,
                attendance_status="Present"
            ).count()

            percentage = round(present_count * 100 / total_sessions, 2)

            if percentage < 75:
                report.append({
                    "student": student.name,
                    "roll_number": student.roll_number,
                    "subject": subject.subject_name,
                    "semester": student.semester,
                    "present_count": present_count,
                    "total_sessions": total_sessions,
                    "percentage": percentage
                })

    return render(
        request, 
        "students/low_attendance_report.html",
        {"report": report}
    )

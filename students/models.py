from django.db import models
from django.contrib.auth.models import User
from django.db.models import Sum
from django.core.exceptions import ValidationError

class Department(models.Model):
    department_name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    status = models.BooleanField(default=True)

    def __str__(self):
        return self.department_name
        
        
class Course(models.Model):
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name='courses'
    )
    course_name = models.CharField(max_length=100)
    duration = models.IntegerField()
    total_semesters = models.IntegerField()
    status = models.BooleanField(default=True)

    def __str__(self):
        return self.course_name  
        
class Subject(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='subjects'
    )
    semester = models.IntegerField()
    subject_code = models.CharField(max_length=20, unique=True)
    subject_name = models.CharField(max_length=100)
    credits = models.IntegerField()
    maximum_marks = models.IntegerField()
    pass_marks = models.IntegerField()

    def __str__(self):
        return self.subject_name 
        
class QuestionBank(models.Model):
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='questions'
    )
    question_text = models.TextField()
    marks = models.IntegerField()
    unit = models.IntegerField(default=1)
    difficulty = models.CharField(
        max_length=10,
        choices=[
            ('Easy', 'Easy'),
            ('Medium', 'Medium'),
            ('Hard', 'Hard')
        ]
    )
    question_type = models.CharField(
        max_length=20,
        choices=[
            ('Short', 'Short Answer'),
            ('Long', 'Long Answer'),
            ('MCQ', 'Multiple Choice')
        ]
    )
    status = models.BooleanField(default=True)

    def __str__(self):
        return self.question_text[:50]   
        
                  

class QuestionPaper(models.Model):
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='question_papers'
    )
    paper_title = models.CharField(max_length=200)
    total_marks = models.IntegerField()
    duration_minutes = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    approval_status = models.CharField(max_length=10, choices=[('Pending', 'Pending'), ('Approved', 'Approved'), ('Rejected', 'Rejected')], default='Pending')

    def __str__(self):
        return self.paper_title
                                   
        
class Student(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )
    name = models.CharField(max_length=100)
    roll_number = models.CharField(max_length=20, unique=True)
    email = models.EmailField()

    department_ref = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    semester = models.IntegerField(null=True, blank=True)
    section = models.CharField(max_length=10, blank=True)
    academic_year = models.CharField(max_length=20, blank=True)
    admission_year = models.IntegerField(null=True, blank=True)
    status = models.BooleanField(default=True)

    department = models.CharField(max_length=50)
    year = models.IntegerField()

    def __str__(self):
        return self.name    
        
        
class ExamResult(models.Model):
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE
    )
    semester = models.IntegerField()
    internal_marks = models.FloatField()
    external_marks = models.FloatField()
    total_marks = models.FloatField()
    grade = models.CharField(max_length=5)
    grade_points = models.FloatField()
    credits_earned = models.FloatField()
    result = models.CharField(
        max_length=10,
        choices=[
            ('Pass', 'Pass'),
            ('Fail', 'Fail')
        ]
    )
    
    
    def save(self, *args, **kwargs):
        self.total_marks = (
            self.internal_marks + self.external_marks
        )

        # Pass criteria: Internal 16/40, External 24/60
        passed = (
            self.internal_marks >= 16
            and self.external_marks >= 24
            and self.total_marks >= self.subject.pass_marks
        )

        if passed:
            self.result = 'Pass'
            self.credits_earned = self.subject.credits

            if self.total_marks >= 90:
                self.grade = 'A+'
                self.grade_points = 10
            elif self.total_marks >= 80:
                self.grade = 'A'
                self.grade_points = 9
            elif self.total_marks >= 70:
                self.grade = 'B+'
                self.grade_points = 8
            elif self.total_marks >= 60:
                self.grade = 'B'
                self.grade_points = 7
            elif self.total_marks >= 50:
                self.grade = 'C'
                self.grade_points = 6
            else:
                self.grade = 'D'
                self.grade_points = 5
        else:
            self.result = 'Fail'
            self.grade = 'F'
            self.grade_points = 0
            self.credits_earned = 0

        super().save(*args, **kwargs)



    def __str__(self):
        return f"{self.student} - {self.subject}"        
  
class QuestionPaperItem(models.Model):
    question_paper = models.ForeignKey(
        QuestionPaper,
        on_delete=models.CASCADE,
        related_name='items'
    )
    question = models.ForeignKey(
        QuestionBank,
        on_delete=models.CASCADE,
        related_name='paper_items'
    )
    question_number = models.IntegerField()

    def __str__(self):
        return f"Question {self.question_number}"
             

class StudentFace(models.Model):
    student = models.OneToOneField(
    Student,
    on_delete=models.CASCADE,
    related_name='face_record'
)
    face_embedding_path = models.CharField(
        max_length=255,
        blank=True
    )

    face_image = models.ImageField(
        upload_to='student_faces/',
        null=True,
        blank=True
    )
    consent_given = models.BooleanField(default=False)
    consent_date = models.DateTimeField(null=True, blank=True)

    registered_date = models.DateTimeField(auto_now_add=True)
    status = models.BooleanField(default=True)

    def __str__(self):
        return self.student.name
        
class AttendanceSession(models.Model):
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='attendance_sessions'
    )
    semester = models.IntegerField()
    section = models.CharField(max_length=10)
    session_date = models.DateField()
    start_time = models.TimeField(auto_now_add=True)
    status = models.CharField(
        max_length=10,
        choices=[
            ('Open', 'Open'),
            ('Closed', 'Closed')
        ],
        default='Open'
    )

    def __str__(self):
        return f"{self.subject.subject_name} - {self.session_date}"        
              
class Attendance(models.Model):
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='attendance_records'
    )
    session = models.ForeignKey(
        AttendanceSession,
        on_delete=models.CASCADE,
        related_name='attendance_records'
    )
    attendance_status = models.CharField(
        max_length=10,
        choices=[
            ('Present', 'Present'),
            ('Absent', 'Absent')
        ]
    )
    recognition_method = models.CharField(
        max_length=10,
        choices=[
            ('Face', 'Face'),
            ('Manual', 'Manual'),
            ('Excel', 'Excel')
        ]
    )
    confidence_score = models.FloatField(null=True, blank=True)
    recorded_date = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'session'],
                name='unique_student_attendance_per_session'
            )
        ]    


class FeeStructure(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='fee_structures'
    )
    semester = models.IntegerField()
    tuition_fee = models.DecimalField(max_digits=10, decimal_places=2)
    exam_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    other_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_fee = models.DecimalField(max_digits=10, decimal_places=2)
    academic_year = models.CharField(max_length=20)

    def __str__(self):
        return f"{self.course.course_name} - Semester {self.semester}"


class StudentFee(models.Model):
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='fee_records'
    )
    fee_structure = models.ForeignKey(
        FeeStructure,
        on_delete=models.CASCADE,
        related_name='student_fees'
    )
    
    total_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )
    
    concession_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )
    concession_reason = models.CharField(
        max_length=255,
        blank=True
    )
    paid_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )
    opening_paid_amount = models.DecimalField(
    max_digits=10,
    decimal_places=2,
    default=0
)
    due_date = models.DateField(
        null=True,
        blank=True
    )
    
    payment_status = models.CharField(
        max_length=20,
        choices=[
            ('Pending', 'Pending'),
            ('Partial', 'Partial'),
            ('Paid', 'Paid')
        ],
        default='Pending'
    )

    @property
    def payable_fee(self):
        return max(self.total_fee - self.concession_amount, 0)

    @property
    def balance_amount(self):
        return max(self.payable_fee - self.paid_amount, 0)

    @property
    def is_overdue(self):
        from django.utils import timezone

        return (
            self.due_date is not None
            and self.due_date < timezone.localdate()
            and self.balance_amount > 0
        )

    def __str__(self):
        return f"{self.student.name} - {self.payment_status}"

        
class FeePayment(models.Model):
    student_fee = models.ForeignKey(
        StudentFee,
        on_delete=models.CASCADE,
        related_name='payments'
    )
    receipt_number = models.CharField(
    max_length=30,
    unique=True,
    null=True,
    blank=True
   )
    paid_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )
    payment_date = models.DateField(auto_now_add=True)
    payment_method = models.CharField(
        max_length=20,
        choices=[
            ('Cash', 'Cash'),
            ('Online', 'Online'),
            ('Card', 'Card'),
            ('UPI', 'UPI')
        ]
    )
    transaction_id = models.CharField(
        max_length=100,
        blank=True
    )

    def update_student_fee(self):
        fee = self.student_fee

        new_payments = fee.payments.aggregate(
            total=Sum('paid_amount')
        )['total'] or 0

        total_paid = fee.opening_paid_amount + new_payments
        fee.paid_amount = total_paid

        if total_paid == 0:
            fee.payment_status = 'Pending'
        elif total_paid < fee.payable_fee:
            fee.payment_status = 'Partial'
        else:
            fee.payment_status = 'Paid'

        fee.save(update_fields=['paid_amount', 'payment_status'])

    def clean(self):
        from decimal import Decimal

        super().clean()

        if self.paid_amount is None or self.paid_amount <= Decimal('0.00'):
            raise ValidationError({
                'paid_amount': 'Payment amount must be greater than zero.'
            })

        if self.student_fee_id:
            fee = self.student_fee

            existing_payments = fee.payments.exclude(
                pk=self.pk
            ).aggregate(
                total=Sum('paid_amount')
            )['total'] or Decimal('0.00')

            total_paid = (
                fee.opening_paid_amount
                + existing_payments
                + self.paid_amount
            )

            if total_paid > fee.payable_fee:
                raise ValidationError({
                    'paid_amount': 'Payment exceeds the remaining balance.'
                })

    def save(self, *args, **kwargs):
        from decimal import Decimal

        if self.paid_amount <= Decimal('0.00'):
            raise ValidationError(
                "Payment amount must be greater than zero."
            )

        fee = self.student_fee

        existing_payments = fee.payments.exclude(
            pk=self.pk
        ).aggregate(total=Sum('paid_amount'))['total'] or Decimal('0.00')

        total_paid = (
            fee.opening_paid_amount
            + existing_payments
            + self.paid_amount
        )

        if total_paid > fee.payable_fee:
            raise ValidationError(
                "Payment exceeds the remaining balance."
            )

        super().save(*args, **kwargs)
        if not self.receipt_number:
            self.receipt_number = f"RCPT-{self.pk:06d}"
            type(self).objects.filter(pk=self.pk).update(
                receipt_number=self.receipt_number
            )
        self.update_student_fee()

    def delete(self, *args, **kwargs):
        fee = self.student_fee
        super().delete(*args, **kwargs)

        new_payments = fee.payments.aggregate(
            total=Sum('paid_amount')
        )['total'] or 0

        total_paid = fee.opening_paid_amount + new_payments
        fee.paid_amount = total_paid

        if total_paid == 0:
            fee.payment_status = 'Pending'
        elif total_paid < fee.payable_fee:
            fee.payment_status = 'Partial'
        else:
            fee.payment_status = 'Paid'

        fee.save(update_fields=['paid_amount', 'payment_status'])

    def __str__(self):
        return f"{self.student_fee.student.name} - {self.paid_amount}"        
        
class CollegeFeedback(models.Model):
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='feedbacks'
    )
    rating = models.IntegerField(
        choices=[
            (1, '1 Star'),
            (2, '2 Stars'),
            (3, '3 Stars'),
            (4, '4 Stars'),
            (5, '5 Stars')
        ]
    )
    feedback_text = models.TextField()
    submitted_date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student.name} - {self.rating} Stars"    
        

class AttendanceAuditLog(models.Model):
    attendance = models.ForeignKey(
        Attendance,
        on_delete=models.CASCADE,
        related_name='audit_logs'
    )
    previous_status = models.CharField(max_length=20)
    new_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )
    reason = models.TextField()
    changed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Attendance {self.attendance.id}: {self.previous_status} to {self.new_status}"
                    
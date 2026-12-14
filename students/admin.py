
from django.contrib import admin
from django import forms
from .models import (
    Student,
    Department,
    Course,
    Subject,
    StudentFace,
    AttendanceSession,
    Attendance,
    AttendanceAuditLog,
    FeeStructure,
    StudentFee,
    FeePayment,
    QuestionBank,
    QuestionPaper,
    QuestionPaperItem,
    ExamResult,
    CollegeFeedback,
)


class AttendanceCorrectionForm(forms.ModelForm):
    audit_reason = forms.CharField(
        label='Reason for attendance correction',
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
        help_text='Enter a reason whenever attendance status is changed.'
    )

    class Meta:
        model = Attendance
        fields = '__all__'

    def clean(self):
        cleaned_data = super().clean()
        new_status = cleaned_data.get('attendance_status')

        if self.instance and self.instance.pk:
            old_obj = Attendance.objects.get(pk=self.instance.pk)

            if old_obj.attendance_status != new_status:
                reason = cleaned_data.get('audit_reason', '').strip()

                if not reason:
                    self.add_error(
                        'audit_reason',
                        'Please enter a reason for changing attendance.'
                    )

        return cleaned_data



@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = (
    'name',
    'roll_number',
    'email',
    'course',
    'semester',
    'academic_year',
    'admission_year'
)
    search_fields = ('name', 'roll_number', 'email')


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('department_name', 'status')
    search_fields = ('department_name',)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('course_name', 'department', 'duration', 'total_semesters', 'status')
    search_fields = ('course_name',)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('subject_code', 'subject_name', 'course', 'semester')
    search_fields = ('subject_code', 'subject_name')

@admin.register(QuestionBank)
class QuestionBankAdmin(admin.ModelAdmin):
    list_display = (
        'subject',
        'question_text',
        'marks',
        'difficulty',
        'question_type',
        'status'
    )
    list_filter = ('subject', 'difficulty', 'question_type', 'status')
    search_fields = ('question_text',)
    
    
@admin.register(StudentFace)
class StudentFaceAdmin(admin.ModelAdmin):
    list_display = (
        'student',
        'face_embedding_path',
        'registered_date',
        'status'
    )

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(AttendanceSession)
class AttendanceSessionAdmin(admin.ModelAdmin):
    list_display = ('subject', 'semester', 'section', 'session_date', 'status')
    list_filter = ('semester', 'section', 'status')



@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    form = AttendanceCorrectionForm
    list_display = (
        'student',
        'session',
        'attendance_status',
        'recognition_method',
        'confidence_score',
        'recorded_date'
    )
    list_filter = ('attendance_status', 'recognition_method', 'recorded_date')
    search_fields = ('student__name', 'student__roll_number')


    def save_model(self, request, obj, form, change):
        old_status = None

        if change:
            old_status = Attendance.objects.get(pk=obj.pk).attendance_status

        super().save_model(request, obj, form, change)

        if change and old_status != obj.attendance_status:
            AttendanceAuditLog.objects.create(
                attendance=obj,
                previous_status=old_status,
                new_status=obj.attendance_status,
                changed_by=request.user,
                reason=form.cleaned_data['audit_reason'].strip()
            )


@admin.register(AttendanceAuditLog)
class AttendanceAuditLogAdmin(admin.ModelAdmin):
    list_display = (
        'attendance',
        'previous_status',
        'new_status',
        'changed_by',
        'reason',
        'changed_at'
    )

    list_filter = ('previous_status', 'new_status', 'changed_at')
    search_fields = ('attendance__student__name', 'reason')

    readonly_fields = (
        'attendance',
        'previous_status',
        'new_status',
        'changed_by',
        'reason',
        'changed_at'
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
    


@admin.register(FeeStructure)
class FeeStructureAdmin(admin.ModelAdmin):
    list_display = (
        'course',
        'semester',
        'tuition_fee',
        'exam_fee',
        'other_fee',
        'total_fee',
        'academic_year'
    )
    list_filter = ('course', 'semester', 'academic_year')
    search_fields = ('course__course_name', 'academic_year')
    
    

@admin.register(StudentFee)
class StudentFeeAdmin(admin.ModelAdmin):
    list_display = (
        'student',
        'fee_structure',
        'total_fee',
        'concession_amount',
        'payable_fee',
        'paid_amount',
        'balance_amount',
        'due_date',
        'is_overdue',
        'payment_status',
    )
    list_filter = ('payment_status', 'due_date')
    search_fields = ('student__name', 'student__roll_number')

@admin.register(FeePayment)
class FeePaymentAdmin(admin.ModelAdmin):
    list_display = (
        'student_fee',
       'receipt_number',
        'paid_amount',
        'payment_date',
        'payment_method',
        'transaction_id'
    )
    list_filter = ('payment_method', 'payment_date')
    search_fields = (
        'student_fee__student__name',
        'transaction_id'
    )    
    

@admin.register(QuestionPaper)
class QuestionPaperAdmin(admin.ModelAdmin):
    list_display = (
        'paper_title',
        'subject',
        'total_marks',
        'duration_minutes',
        'created_at'
    )
    list_filter = ('subject', 'created_at')
    search_fields = ('paper_title',)
  
@admin.register(QuestionPaperItem)
class QuestionPaperItemAdmin(admin.ModelAdmin):
    list_display = (
        'question_paper',
        'question',
        'question_number'
    )
    list_filter = ('question_paper',)   
    
@admin.register(ExamResult)
class ExamResultAdmin(admin.ModelAdmin):
    list_display = (
        'student',
        'subject',
        'semester',
        'internal_marks',
        'external_marks',
        'total_marks',
        'grade',
        'result'
    )
    list_filter = ('semester', 'grade', 'result')
    search_fields = (
        'student__name',
        'student__roll_number',
        'subject__subject_name'
    )     
    
@admin.register(CollegeFeedback)
class CollegeFeedbackAdmin(admin.ModelAdmin):
    list_display = (
        'student',
        'rating',
        'feedback_text',
        'submitted_date'
    )
    list_filter = ('rating', 'submitted_date')
    search_fields = ('student__name', 'feedback_text')              
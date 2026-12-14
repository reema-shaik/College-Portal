"""
URL configuration for college_portal project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""


from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from accounts import views
from students import views as student_views

urlpatterns = [

path('face-attendance/', student_views.face_attendance_page, name='face_attendance_page'),

path('upload-face-photo/', student_views.upload_face_photo, name='upload_face_photo'),

path('save-face-attendance/', student_views.save_face_attendance, name='save_face_attendance'),

path('save-face-embedding/', student_views.save_face_embedding, name='save_face_embedding'),

    # Admin page
    path('admin/', admin.site.urls),

    # Home page
    path('', views.home, name='home'),
    
       # Admin Dashboard
    path(
        'admin-dashboard/',
        views.admin_dashboard,
        name='admin_dashboard'
    ),
    
    # Fee Payment and Receipt
path(
    'fee-receipt/<int:payment_id>/',
    student_views.fee_payment_receipt,
    name='fee_payment_receipt'
),

path(
    'record-fee-payment/',
    student_views.record_fee_payment,
    name='record_fee_payment'
),

path(
    'fee-payment/',
    student_views.fee_payment_page,
    name='fee_payment_page'
),

        path('student-dashboard/', views.student_dashboard, name='student_dashboard'),
    path('student-feedback/', views.student_feedback, name='student_feedback'),
    path('student-update-profile/', views.student_update_profile, name='student_update_profile'),
    path('student-change-password/', views.student_change_password, name='student_change_password'),
    path('student-face-consent/', views.student_face_consent, name='student_face_consent'),

    path('student-login/', views.student_login, name='student_login'),

    path('student-logout/', views.student_logout, name='student_logout'),
    
    # Student attendance report
    path(
        'attendance/<int:student_id>/',
        student_views.attendance_report,
        name='attendance_report'
    ),

    # Dynamic question paper
    path(
        'question-paper/<int:paper_id>/',
        student_views.question_paper_view,
        name='question_paper'
    ),
    
    path(
    'generate-question-paper/',
    student_views.generate_question_paper,
    name='generate_question_paper'
),

    path('attendance-excel-upload/', student_views.attendance_excel_upload, name='attendance_excel_upload'),
    
    path(
    'exam-result-excel-upload/',
    student_views.exam_result_excel_upload,
    name='exam_result_excel_upload'
),

    path('low-attendance-report/', student_views.low_attendance_report, name='low_attendance_report'),

    # Student Excel upload
    path(
        'student-excel-upload/',
        student_views.student_excel_upload,
        name='student_excel_upload'
    ),#
    path('question-paper-approval/', student_views.question_paper_approval_list, name='question_paper_approval_list'),
    path('question-paper-approval/<int:paper_id>/', student_views.update_question_paper_approval, name='update_question_paper_approval'),
    path('question-paper/<int:paper_id>/pdf/', student_views.question_paper_pdf, name='question_paper_pdf'),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
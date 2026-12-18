from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import generic

from .models import Choice, Course, Enrollment, Submission


def registration_request(request):
    context = {}
    if request.method == 'GET':
        return render(request, 'onlinecourse/user_registration_bootstrap.html', context)
    username = request.POST['username']
    if User.objects.filter(username=username).exists():
        context['message'] = "User already exists."
        return render(request, 'onlinecourse/user_registration_bootstrap.html', context)
    user = User.objects.create_user(username=username, first_name=request.POST['firstname'], last_name=request.POST['lastname'], password=request.POST['psw'])
    login(request, user)
    return redirect("onlinecourse:index")


def login_request(request):
    context = {}
    if request.method == "POST":
        user = authenticate(username=request.POST['username'], password=request.POST['psw'])
        if user is not None:
            login(request, user)
            return redirect('onlinecourse:index')
        context['message'] = "Invalid username or password."
    return render(request, 'onlinecourse/user_login_bootstrap.html', context)


def logout_request(request):
    logout(request)
    return redirect('onlinecourse:index')


def check_if_enrolled(user, course):
    return bool(user.is_authenticated and Enrollment.objects.filter(user=user, course=course).exists())


class CourseListView(generic.ListView):
    template_name = 'onlinecourse/course_list_bootstrap.html'
    context_object_name = 'course_list'

    def get_queryset(self):
        user = self.request.user
        courses = Course.objects.order_by('-total_enrollment')[:10]
        for course in courses:
            course.is_enrolled = check_if_enrolled(user, course)
        return courses


class CourseDetailView(generic.DetailView):
    model = Course
    template_name = 'onlinecourse/course_details_bootstrap.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['is_enrolled'] = check_if_enrolled(self.request.user, self.object)
        return context


def enroll(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    if request.user.is_authenticated and not check_if_enrolled(request.user, course):
        Enrollment.objects.create(user=request.user, course=course, mode='honor')
        course.total_enrollment += 1
        course.save(update_fields=['total_enrollment'])
    return HttpResponseRedirect(reverse('onlinecourse:course_details', args=(course.id,)))


def extract_answers(request):
    submitted_answers = []
    for key, values in request.POST.lists():
        if key.startswith('choice'):
            for value in values:
                try:
                    submitted_answers.append(int(value))
                except (TypeError, ValueError):
                    pass
    return submitted_answers


@login_required
def submit(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    enrollment = get_object_or_404(Enrollment, user=request.user, course=course)
    submission = Submission.objects.create(enrollment=enrollment)
    selected_ids = extract_answers(request)
    submission.choices.set(Choice.objects.filter(id__in=selected_ids, question__course=course))
    return redirect('onlinecourse:show_exam_result', course_id=course.id, submission_id=submission.id)


@login_required
def show_exam_result(request, course_id, submission_id):
    course = get_object_or_404(Course, pk=course_id)
    submission = get_object_or_404(Submission, pk=submission_id, enrollment__user=request.user, enrollment__course=course)
    selected_ids = set(submission.choices.values_list('id', flat=True))
    question_results = []
    for question in course.question_set.prefetch_related('choice_set').all():
        selected_for_question = {choice.id for choice in question.choice_set.all() if choice.id in selected_ids}
        is_correct = question.is_get_score(selected_for_question)
        question_results.append({'question': question, 'choices': question.choice_set.all(), 'selected_ids': selected_for_question, 'is_correct': is_correct, 'grade': question.grade if is_correct else 0})
    return render(request, 'onlinecourse/exam_result_bootstrap.html', {'course': course, 'submission': submission, 'question_results': question_results, 'grade': submission.grade_percentage(), 'score': submission.score(), 'total_grade': submission.total_grade()})
